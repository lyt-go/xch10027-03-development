"""Durable module records; a write transaction holds its snapshot through validation."""

from contextlib import closing, contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import sqlite3

from app.seed import SEED_ROWS


class Store:
    def __init__(self):
        # 事务栈：顶层 edit 持有连接，嵌套 edit 复用同一连接，
        # 顶层提交时统一写回事务中触及的全部模块。
        self.active = ContextVar("workbench_transaction", default=None)
        self.stack = ContextVar("workbench_transaction_stack", default=[])
        self._initialized: set[str] = set()

    @property
    def path(self) -> Path:
        # 每次连接都读取环境变量，便于测试用独立数据库隔离数据。
        return Path(os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))

    def _ensure_seed(self, db, path: Path) -> None:
        key = str(path)
        if key in self._initialized:
            return
        db.execute(
            "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
        )
        db.executemany(
            "INSERT OR IGNORE INTO modules VALUES (?,?)",
            [
                (name, json.dumps(rows, ensure_ascii=False))
                for name, rows in SEED_ROWS.items()
            ],
        )
        # 显式提交种子数据，避免隐式事务与 edit() 的 BEGIN IMMEDIATE 冲突。
        db.commit()
        self._initialized.add(key)

    def connect(self):
        path = self.path
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path, timeout=10)
        self._ensure_seed(db, path)
        return db

    @contextmanager
    def edit(self, module):
        stack = self.stack.get()
        if stack:
            # 嵌套事务：复用顶层连接，不另开写事务（SQLite 同库只允许一个写事务）。
            db = stack[0]["db"]
            frame = next((item for item in stack if item["module"] == module), None)
            if frame is None:
                frame = {"db": db, "module": module, "records": self.read(db, module)}
                stack.append(frame)
            records = frame["records"]
            token_stack = self.stack.set(stack)
            token_active = self.active.set((db, module, records))
            try:
                yield
            finally:
                self.active.reset(token_active)
                self.stack.reset(token_stack)
            return

        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            frames = [{"db": db, "module": module, "records": self.read(db, module)}]
            token_stack = self.stack.set(frames)
            token_active = self.active.set((db, module, frames[0]["records"]))
            try:
                yield
                # 统一写回本事务触及的全部模块（含嵌套 edit 登记的模块）。
                for frame in frames:
                    db.execute(
                        "UPDATE modules SET records=? WHERE name=?",
                        (json.dumps(frame["records"], ensure_ascii=False), frame["module"]),
                    )
            finally:
                self.active.reset(token_active)
                self.stack.reset(token_stack)

    @staticmethod
    def read(db, module):
        row = db.execute(
            "SELECT records FROM modules WHERE name=?", (module,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self):
        return sorted(SEED_ROWS)

    def rows(self, module):
        active = self.active.get()
        if active:
            db, current, records = active
            return records if module == current else self.read(db, module)
        with closing(self.connect()) as db:
            return self.read(db, module)

    def find(self, module, entry_id):
        return next((row for row in self.rows(module) if row["id"] == entry_id), None)

    def overview(self):
        with closing(self.connect()) as db:
            modules = []
            for key, encoded in db.execute(
                "SELECT name, records FROM modules ORDER BY name"
            ):
                rows = json.loads(encoded)
                modules.append(
                    dict(
                        name=key,
                        created=len(rows),
                        pending=sum(bool(r.get("pending")) for r in rows),
                        abnormal=sum(bool(r.get("abnormal")) for r in rows),
                    )
                )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
