"""测试夹具：每个用例使用独立的临时 sqlite 数据仓库，互不污染。"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path


class IsolatedStoreTestCase(unittest.TestCase):
    """在导入应用前把 WORKBENCH_DB 指向临时文件，保证种子数据独立。"""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "workbench-test.sqlite3"
        os.environ["WORKBENCH_DB"] = str(self.db_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()
        os.environ.pop("WORKBENCH_DB", None)
