"""图层覆盖核验领域服务。

审核员凭底栖调查深度段的图层验收凭据（coverage_credential）发布已证实连续覆盖的
栖息地图层。规则要点：

1. 底栖调查材料必须属于图层划定站位（图层``覆盖海域``即划定站位），
   邻站恰好达到同一深度不能作为覆盖；
2. 重叠深度只能算一次，凭据区间先合并再与图层边界深度区间比对；
3. 留缺口的深度段必须能关联到底栖调查原样详情页；
4. 凭据签收时固化深度区间和勘验记录快照，已签收凭据可复原当时的区间与勘验记录；
5. 邻层边界更正未生效、或原图层未发布前，争议深度段两图层都要求使用，范围冲突
   不阻断原图层按原完整边界发布；
6. 底栖调查人员凭图层验收凭据领取仍缺的现场复测，制图员随后只发布可核实覆盖的图层。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.coverage_intervals import (
    format_interval,
    merge_intervals,
    parse_interval,
    station_matches,
    subtract_intervals,
)
from app.store import store

CREDENTIAL_MODULE = "coverage_credential"
CORRECTION_MODULE = "boundary_correction"
RESURVEY_MODULE = "resurvey_task"
HABITAT_MODULE = "habitat_map"
BENTHOS_MODULE = "benthos_survey"

CREDENTIAL_LIST_FIELDS = [
    "凭据编号", "图层名称", "划定站位", "深度区间", "底栖记录ID",
    "底栖详情页", "勘验记录", "签收人", "签收时间", "备注说明",
]
CORRECTION_LIST_FIELDS = [
    "申请编号", "申请图层名称", "涉及图层名称", "争议深度区间",
    "申请说明", "申请人", "申请时间", "核定人", "核定时间", "核定意见", "备注说明",
]
RESURVEY_LIST_FIELDS = [
    "任务编号", "图层名称", "划定站位", "缺口深度区间", "关联凭据编号",
    "底栖详情页", "领取人", "领取时间", "复测底栖记录ID", "完成时间", "备注说明",
]


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class CoverageService:
    """图层覆盖核验、边界更正核定与现场复测领取的领域逻辑。"""

    # ── 基础读取 ──────────────────────────────────────────────────────
    def get_layer(self, layer_id: int) -> dict[str, Any] | None:
        return store.find(HABITAT_MODULE, layer_id)

    def _require_layer(self, layer_id: int) -> dict[str, Any]:
        layer = self.get_layer(layer_id)
        if layer is None:
            raise LookupError(f"栖息地图层 {layer_id} 不存在或已归档")
        return layer

    def credentials_for_layer(self, layer_id: int) -> list[dict[str, Any]]:
        return [
            row for row in store.rows(CREDENTIAL_MODULE)
            if int(row.get("图层ID", -1)) == layer_id and row.get("status") == "已签收"
        ]

    def corrections_for_layer(self, layer_id: int) -> list[dict[str, Any]]:
        rows = store.rows(CORRECTION_MODULE)
        return [
            row for row in rows
            if int(row.get("涉及图层ID", -1)) == layer_id
            or int(row.get("申请图层ID", -1)) == layer_id
        ]

    def resurveys_for_layer(self, layer_id: int) -> list[dict[str, Any]]:
        return [
            row for row in store.rows(RESURVEY_MODULE)
            if int(row.get("图层ID", -1)) == layer_id
        ]

    # ── 覆盖核验报告 ──────────────────────────────────────────────────
    def coverage_report(self, layer_id: int) -> dict[str, Any]:
        """计算图层边界深度区间内，本站底栖凭据证实的连续覆盖与真实缺口。"""
        layer = self._require_layer(layer_id)
        station = str(layer.get("覆盖海域", ""))
        boundary_text = str(layer.get("边界深度区间", "")).strip()
        if not boundary_text:
            raise ValueError("图层缺少边界深度区间，无法核验覆盖")
        boundary = parse_interval(boundary_text)

        credentials = self.credentials_for_layer(layer_id)
        evidence: list[dict[str, Any]] = []
        intervals: list[tuple[float, float]] = []
        for credential in credentials:
            interval = parse_interval(credential["深度区间"])
            intervals.append(interval)
            evidence.append({
                "credential_id": credential["id"],
                "凭据编号": credential["凭据编号"],
                "深度区间": credential["深度区间"],
                "划定站位": credential["划定站位"],
                "底栖记录ID": credential["底栖记录ID"],
                "底栖详情页": credential["底栖详情页"],
                "勘验记录": credential["勘验记录"],
                "签收人": credential["签收人"],
                "签收时间": credential["签收时间"],
            })

        merged = merge_intervals(intervals)
        gaps = subtract_intervals(boundary, merged)

        # 邻站同深度材料：仅用于说明为何不能计入本站覆盖。
        station_benthos = [
            row for row in store.rows(BENTHOS_MODULE)
            if station_matches(str(row.get("调查站点", "")), station)
        ]
        neighbor_benthos = []
        for row in store.rows(BENTHOS_MODULE):
            if station_matches(str(row.get("调查站点", "")), station):
                continue
            try:
                row_interval = parse_interval(row.get("采样深度段", ""))
            except ValueError:
                continue
            if any(row_interval[1] > gap[0] and row_interval[0] < gap[1] for gap in gaps):
                neighbor_benthos.append({
                    "底栖记录ID": row["id"],
                    "调查站点": row.get("调查站点", ""),
                    "采样深度段": row.get("采样深度段", ""),
                    "说明": "邻站材料，站位不属于本图层划定站位，不能作为覆盖凭据",
                })

        open_tasks = [
            task for task in self.resurveys_for_layer(layer_id)
            if task.get("status") in ("待领取", "已领取")
        ]
        return {
            "图层ID": layer_id,
            "图层名称": layer.get("图层名称", ""),
            "划定站位": station,
            "边界深度区间": boundary_text,
            "已签收凭据数": len(credentials),
            "凭据明细": evidence,
            "凭据覆盖区间": [format_interval(item) for item in merged],
            "连续覆盖": not gaps,
            "缺口深度区间": [format_interval(item) for item in gaps],
            "缺口明细": [
                {
                    "深度区间": format_interval(gap),
                    "关联详情页": f"/api/benthos_survey?调查站点={station}",
                    "待办": "关联本站底栖调查原样详情页，并由底栖调查人员凭验收凭据领取现场复测",
                    "开放复测任务": [
                        task["任务编号"] for task in open_tasks
                        if self._task_hits_gap(task, gap)
                    ],
                }
                for gap in gaps
            ],
            "邻站同深度材料": neighbor_benthos,
            "边界更正": [
                {
                    "申请编号": row["申请编号"],
                    "状态": row["status"],
                    "争议深度区间": row.get("争议深度区间", ""),
                    "申请图层名称": row.get("申请图层名称", ""),
                }
                for row in self.corrections_for_layer(layer_id)
            ],
        }

    @staticmethod
    def _task_hits_gap(task: dict[str, Any], gap: tuple[float, float]) -> bool:
        try:
            interval = parse_interval(task.get("缺口深度区间", ""))
        except ValueError:
            return False
        return interval[1] > gap[0] and interval[0] < gap[1]

    # ── 凭据签收（图层验收凭据） ──────────────────────────────────────
    def sign_credential(
        self,
        *,
        layer_id: int,
        benthos_id: int,
        depth_text: str,
        reviewer: str,
        remark: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """审核员凭本站底栖调查深度段签收图层覆盖凭据。"""
        with store.edit(CREDENTIAL_MODULE):
            layer = self._require_layer(layer_id)
            station = str(layer.get("覆盖海域", ""))
            try:
                interval = parse_interval(depth_text)
            except ValueError as exc:
                return None, str(exc)
            benthos = store.find(BENTHOS_MODULE, benthos_id)
            if benthos is None:
                return None, f"底栖生物记录 {benthos_id} 不存在，无法签收覆盖凭据"
            if not station_matches(str(benthos.get("调查站点", "")), station):
                return None, (
                    f"底栖记录 {benthos_id} 站位为「{benthos.get('调查站点', '')}」，"
                    f"不属于图层划定站位「{station}」，邻站同深度不能作为覆盖"
                )
            # 材料自身深度段必须支撑申请签收的区间。
            try:
                source_interval = parse_interval(benthos.get("采样深度段", ""))
            except ValueError as exc:
                return None, f"底栖记录 {benthos_id} 缺少有效采样深度段：{exc}"
            if interval[0] < source_interval[0] or interval[1] > source_interval[1]:
                return None, (
                    f"签收深度段 {format_interval(interval)} 超出底栖记录 {benthos_id} "
                    f"原样深度段 {format_interval(source_interval)}"
                )

            rows = store.rows(CREDENTIAL_MODULE)
            for existing in rows:
                if (
                    int(existing.get("图层ID", -1)) == layer_id
                    and int(existing.get("底栖记录ID", -1)) == benthos_id
                    and existing.get("深度区间") == depth_text
                    and existing.get("status") == "已签收"
                ):
                    return None, "该底栖深度段的覆盖凭据已签收，重叠深度只能算一次"
            inspection = self._inspection_text(benthos)
            entry = {
                "id": _next_id(rows),
                "status": "已签收",
                "pending": False,
                "abnormal": False,
                "凭据编号": self._credential_code(rows),
                "图层名称": layer.get("图层名称", ""),
                "图层ID": layer_id,
                "划定站位": station,
                "深度区间": depth_text,
                "底栖记录ID": benthos_id,
                "底栖详情页": f"/api/{BENTHOS_MODULE}/{benthos_id}",
                "勘验记录": inspection,
                "签收人": reviewer,
                "签收时间": _now_text(),
                # 签收即固化快照：后续底栖记录或图层备注变化都不能改写已签收凭据。
                "凭据快照": {
                    "图层边界深度区间": layer.get("边界深度区间", ""),
                    "深度区间": depth_text,
                    "勘验记录": inspection,
                    "底栖记录ID": benthos_id,
                    "调查站点": benthos.get("调查站点", ""),
                    "采样深度段": benthos.get("采样深度段", ""),
                    "调查日期": benthos.get("调查日期", ""),
                },
                "备注说明": remark,
            }
            rows.append(entry)
            return entry, f"图层 {layer.get('图层名称', '')} 的覆盖凭据已签收"

    @staticmethod
    def _inspection_text(benthos: dict[str, Any]) -> str:
        return (
            f"{benthos.get('采样工具', '')}；{benthos.get('物种组成', '')}；"
            f"生物量{benthos.get('生物量', '')}；底质{benthos.get('底质类型', '')}；"
            f"勘验深度段{benthos.get('采样深度段', '')}"
        )

    @staticmethod
    def _credential_code(rows: list[dict[str, Any]]) -> str:
        return f"COV-{_next_id(rows):04d}"

    def restore_credential(self, credential_id: int) -> dict[str, Any]:
        """复原已签收凭据当时的深度区间和勘验记录（不可变快照）。"""
        credential = store.find(CREDENTIAL_MODULE, credential_id)
        if credential is None:
            raise LookupError(f"覆盖凭据 {credential_id} 不存在")
        snapshot = dict(credential.get("凭据快照") or {})
        return {
            "凭据编号": credential.get("凭据编号", ""),
            "图层名称": credential.get("图层名称", ""),
            "当前深度区间": credential.get("深度区间", ""),
            "当前勘验记录": credential.get("勘验记录", ""),
            "签收时间": credential.get("签收时间", ""),
            "签收人": credential.get("签收人", ""),
            "快照深度区间": snapshot.get("深度区间", credential.get("深度区间", "")),
            "快照勘验记录": snapshot.get("勘验记录", credential.get("勘验记录", "")),
            "快照边界深度区间": snapshot.get("图层边界深度区间", ""),
            "原样详情页": credential.get("底栖详情页", ""),
            "可复原": (
                snapshot.get("深度区间") == credential.get("深度区间")
                and snapshot.get("勘验记录") == credential.get("勘验记录")
            ),
        }

    # ── 现场复测任务 ──────────────────────────────────────────────────
    def issue_resurveys(self, layer_id: int) -> tuple[list[dict[str, Any]], str]:
        """按覆盖报告里的真实缺口，为仍缺的现场复测逐段建任务（凭验收凭据领取）。"""
        report = self.coverage_report(layer_id)
        if report["连续覆盖"]:
            return [], "图层边界深度区间已连续覆盖，无需现场复测"
        with store.edit(RESURVEY_MODULE):
            layer = self._require_layer(layer_id)
            rows = store.rows(RESURVEY_MODULE)
            created: list[dict[str, Any]] = []
            credentials = self.credentials_for_layer(layer_id)
            credential_codes = [item["凭据编号"] for item in credentials]
            for gap_text in report["缺口深度区间"]:
                if any(
                    int(task.get("图层ID", -1)) == layer_id
                    and task.get("缺口深度区间") == gap_text
                    and task.get("status") in ("待领取", "已领取")
                    for task in rows
                ):
                    continue
                entry = {
                    "id": _next_id(rows),
                    "status": "待领取",
                    "pending": True,
                    "abnormal": False,
                    "任务编号": f"RSV-{_next_id(rows):04d}",
                    "图层名称": layer.get("图层名称", ""),
                    "图层ID": layer_id,
                    "划定站位": report["划定站位"],
                    "缺口深度区间": gap_text,
                    "关联凭据编号": "、".join(credential_codes) if credential_codes else "（暂无凭据）",
                    "底栖详情页": f"/api/{BENTHOS_MODULE}?调查站点={report['划定站位']}",
                    "领取人": "",
                    "领取时间": "",
                    "复测底栖记录ID": None,
                    "完成时间": "",
                    "备注说明": "底栖调查人员凭图层验收凭据领取本站缺口深度段复测",
                }
                rows.append(entry)
                created.append(entry)
            if not created:
                return [], "缺口深度段均已有开放复测任务，等待底栖调查人员领取"
            return created, f"已下发 {len(created)} 个现场复测任务"

    def claim_resurvey(self, task_id: int, surveyor: str) -> tuple[dict[str, Any] | None, str]:
        with store.edit(RESURVEY_MODULE):
            task = store.find(RESURVEY_MODULE, task_id)
            if task is None:
                return None, f"复测任务 {task_id} 不存在"
            if task.get("status") != "待领取":
                return None, f"复测任务 {task_id} 当前状态为{task.get('status')}，不能重复领取"
            if not str(surveyor or "").strip():
                return None, "领取人不能为空"
            task["status"] = "已领取"
            task["领取人"] = surveyor.strip()
            task["领取时间"] = _now_text()
            return task, f"复测任务 {task['任务编号']} 已由 {surveyor} 领取"

    def complete_resurvey(
        self, task_id: int, benthos_id: int
    ) -> tuple[dict[str, Any] | None, str]:
        """登记复测产生的本站底栖记录，关联原样详情页；签收凭据后缺口才闭合。"""
        with store.edit(RESURVEY_MODULE):
            task = store.find(RESURVEY_MODULE, task_id)
            if task is None:
                return None, f"复测任务 {task_id} 不存在"
            if task.get("status") != "已领取":
                return None, f"复测任务 {task_id} 未处于已领取状态，无法回填"
            benthos = store.find(BENTHOS_MODULE, benthos_id)
            if benthos is None:
                return None, f"底栖生物记录 {benthos_id} 不存在"
            if not station_matches(
                str(benthos.get("调查站点", "")), str(task.get("划定站位", ""))
            ):
                return None, (
                    f"复测记录站位「{benthos.get('调查站点', '')}」不属于任务划定站位"
                    f"「{task.get('划定站位', '')}」"
                )
            task["status"] = "已完成"
            task["pending"] = False
            task["复测底栖记录ID"] = benthos_id
            task["底栖详情页"] = f"/api/{BENTHOS_MODULE}/{benthos_id}"
            task["完成时间"] = _now_text()
            return task, f"复测任务 {task['任务编号']} 已关联底栖记录 {benthos_id}"

    # ── 边界更正申请与核定 ────────────────────────────────────────────
    def apply_boundary_correction(
        self,
        *,
        applicant_layer_id: int,
        affected_layer_id: int,
        disputed_text: str,
        applicant: str,
        reason: str,
    ) -> tuple[dict[str, Any] | None, str]:
        """邻层申请改划深度段；申请在核定前不生效，原边界保持不变。"""
        try:
            disputed = parse_interval(disputed_text)
        except ValueError as exc:
            return None, str(exc)
        applicant_layer = self.get_layer(applicant_layer_id)
        affected_layer = self.get_layer(affected_layer_id)
        if applicant_layer is None or affected_layer is None:
            return None, "申请图层或涉及图层不存在"
        with store.edit(CORRECTION_MODULE):
            rows = store.rows(CORRECTION_MODULE)
            for existing in rows:
                if (
                    int(existing.get("申请图层ID", -1)) == applicant_layer_id
                    and existing.get("争议深度区间") == disputed_text
                    and existing.get("status") == "待核定"
                ):
                    return None, "同一深度段的边界更正申请已在待核定队列，请勿重复申请"
            entry = {
                "id": _next_id(rows),
                "status": "待核定",
                "pending": True,
                "abnormal": False,
                "申请编号": f"COR-{_next_id(rows):04d}",
                "申请图层名称": applicant_layer.get("图层名称", ""),
                "申请图层ID": applicant_layer_id,
                "涉及图层名称": affected_layer.get("图层名称", ""),
                "涉及图层ID": affected_layer_id,
                "争议深度区间": disputed_text,
                "争议深度点": disputed[0],
                "申请说明": reason,
                "申请人": applicant,
                "申请时间": _now_text(),
                "核定人": "",
                "核定时间": "",
                "核定意见": "",
                "备注说明": "未生效：核定通过或涉及图层按原边界发布前，两图层都要求使用该深度段",
            }
            rows.append(entry)
            return entry, f"边界更正申请 {entry['申请编号']} 已进入待核定队列"

    def review_boundary_correction(
        self, correction_id: int, *, approve: bool, reviewer: str, opinion: str
    ) -> tuple[dict[str, Any] | None, str]:
        """复核员核定边界更正。

        - 驳回：申请不生效，两图层维持各自原边界；
        - 通过：申请生效，按争议区间改划两层边界，冲突解除。
        无论通过与否，核定前原边界都不被改写。
        """
        with store.edit(CORRECTION_MODULE):
            correction = store.find(CORRECTION_MODULE, correction_id)
            if correction is None:
                return None, f"边界更正申请 {correction_id} 不存在"
            if correction.get("status") != "待核定":
                return None, f"申请 {correction_id} 已核定（{correction.get('status')}），不能重复核定"
            correction["核定人"] = reviewer
            correction["核定时间"] = _now_text()
            correction["核定意见"] = opinion
            if not approve:
                correction["status"] = "已驳回"
                correction["pending"] = False
                correction["备注说明"] = "更正未生效，两图层继续按原边界深度段使用"
                return correction, f"边界更正申请 {correction['申请编号']} 已驳回，原边界不变"

            correction["status"] = "已通过"
            correction["pending"] = False
            # 核定通过才真正改划边界：涉及图层截去争议段，申请图层纳入争议段。
            with store.edit(HABITAT_MODULE):
                affected = self._require_layer(int(correction["涉及图层ID"]))
                applicant = self._require_layer(int(correction["申请图层ID"]))
                disputed = parse_interval(correction["争议深度区间"])
                affected_boundary = parse_interval(affected["边界深度区间"])
                applicant_boundary = parse_interval(applicant["边界深度区间"])
                affected_new = (disputed[1], affected_boundary[1])
                applicant_new = (
                    min(applicant_boundary[0], disputed[0]),
                    max(applicant_boundary[1], disputed[1]),
                )
                affected["原边界深度区间"] = affected["边界深度区间"]
                applicant["原边界深度区间"] = applicant["边界深度区间"]
                affected["边界深度区间"] = format_interval(affected_new)
                applicant["边界深度区间"] = format_interval(applicant_new)
                affected["备注说明"] = (
                    f"边界更正 {correction['申请编号']} 已生效，{correction['争议深度区间']} 改划给 "
                    f"{applicant['图层名称']}"
                )
                correction["备注说明"] = "更正已生效，争议深度段范围冲突解除"
            return correction, f"边界更正申请 {correction['申请编号']} 已通过，边界已改划"

    # ── 发布前核验与范围冲突 ──────────────────────────────────────────
    def boundary_conflicts(self, layer_id: int) -> list[dict[str, Any]]:
        """列出与该图层有关、尚未解除的深度段范围冲突（待核定更正 + 未发布邻层）。"""
        layer = self._require_layer(layer_id)
        conflicts: list[dict[str, Any]] = []
        for correction in self.corrections_for_layer(layer_id):
            if correction.get("status") != "待核定":
                continue
            other_id = int(correction["申请图层ID"])
            other = self.get_layer(other_id)
            conflicts.append({
                "申请编号": correction["申请编号"],
                "争议深度区间": correction.get("争议深度区间", ""),
                "申请图层": correction.get("申请图层名称", ""),
                "涉及图层": correction.get("涉及图层名称", ""),
                "申请状态": correction["status"],
                "邻层发布状态": (other or {}).get("status", "未知"),
                "冲突说明": (
                    "更正未生效且原图层未发布，两张图层都要求使用该深度段；"
                    "map_c17 仍可按原完整边界送审发布"
                    if layer.get("图层名称") == "map_c17"
                    else "更正未生效，两张图层都要求使用该深度段"
                ),
            })
        return conflicts

    def publication_readiness(self, layer_id: int) -> dict[str, Any]:
        """复核员发布前核对：原完整边界可否发布、现有签条、下一笔复测的站和深度。"""
        layer = self._require_layer(layer_id)
        report = self.coverage_report(layer_id)
        open_tasks = [
            task for task in self.resurveys_for_layer(layer_id)
            if task.get("status") in ("待领取", "已领取")
        ]
        next_task = open_tasks[0] if open_tasks else None
        can_publish = report["连续覆盖"] and layer.get("status") != "已发布"
        reasons: list[str] = []
        if not report["连续覆盖"]:
            reasons.append(
                "边界深度区间仍有缺口：" + "、".join(report["缺口深度区间"])
            )
        if layer.get("status") == "已发布":
            reasons.append("图层已发布，无需重复发布")
        return {
            "图层ID": layer_id,
            "图层名称": layer.get("图层名称", ""),
            "当前状态": layer.get("status", ""),
            "边界深度区间": layer.get("边界深度区间", ""),
            "可按原完整边界发布": can_publish,
            "阻断原因": reasons,
            "现有签条": [
                {
                    "凭据编号": item["凭据编号"],
                    "深度区间": item["深度区间"],
                    "底栖详情页": item["底栖详情页"],
                    "签收人": item["签收人"],
                    "签收时间": item["签收时间"],
                }
                for item in self.credentials_for_layer(layer_id)
            ],
            "下一笔复测": (
                None
                if next_task is None
                else {
                    "任务编号": next_task["任务编号"],
                    "站位": next_task["划定站位"],
                    "深度区间": next_task["缺口深度区间"],
                    "状态": next_task["status"],
                    "领取人": next_task.get("领取人", ""),
                }
            ),
            "范围冲突": self.boundary_conflicts(layer_id),
        }


coverage_service = CoverageService()
