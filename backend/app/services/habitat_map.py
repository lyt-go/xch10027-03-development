"""栖息地制图领域服务：基于各调查数据绘制海底栖息地分布图。

发布图层必须先通过底栖调查深度段覆盖核验（见 :mod:`app.services.coverage`）：
审核员凭图层验收凭据发布已证实连续覆盖的图层，存在深度缺口时拒绝发布。
"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.coverage import coverage_service
from app.services.cross_module import CrossModule
from app.store import store


class HabitatMapService(BaseModuleService):
    MODULE = "habitat_map"
    ENTITY = "栖息地图层"
    OPERATION_TERM = "提交图层"
    ACTION_HOLD = None
    LIST_FIELDS = ["图层名称", "覆盖海域", "底质类型", "边界深度区间", "植被分布",
                   "地形特征", "制图人", "更新日期", "备注说明"]
    REQUIRED_FIELDS = ["图层名称", "覆盖海域", "底质类型"]
    STATUS_ORDER = ["待绘制", "已绘制", "已发布", "待更新"]
    ACTION_RULES = {"提交图层": "已绘制", "发布图层": "已发布", "更新图层": "待更新"}
    NEGATIVE_ACTIONS = []

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            area = item.get("覆盖海域", "")
            plankton = [r for r in store.rows("plankton_survey") if area in r.get("调查站点", "")]
            benthos = [r for r in store.rows("benthos_survey") if area in r.get("调查站点", "")]
            sediment = [r for r in store.rows("sediment_analysis") if area in r.get("采样站点", "")]
            item["_link_plankton"] = len(plankton)
            item["_link_benthos"] = len(benthos)
            item["_link_sediment"] = len(sediment)
            item["_survey_basis"] = "充足" if len(plankton) + len(benthos) + len(sediment) > 3 else "数据不足"
            self._annotate_coverage(item)
        return items, total

    @staticmethod
    def _annotate_coverage(item: dict) -> None:
        """附加深度段覆盖核验摘要，供工作台直接展示验收结论。"""
        if not item.get("边界深度区间"):
            item["_coverage_status"] = "未设边界深度段"
            item["_coverage_detail"] = "—"
            item["_coverage_credentials"] = 0
            return
        try:
            report = coverage_service.coverage_report(int(item["id"]))
        except (ValueError, LookupError):
            item["_coverage_status"] = "无法核验"
            item["_coverage_detail"] = "—"
            item["_coverage_credentials"] = 0
            return
        item["_coverage_credentials"] = report["已签收凭据数"]
        if report["连续覆盖"]:
            item["_coverage_status"] = "连续覆盖已证实"
            item["_coverage_detail"] = "、".join(report["凭据覆盖区间"])
        else:
            item["_coverage_status"] = "存在深度缺口"
            item["_coverage_detail"] = "缺口：" + "、".join(report["缺口深度区间"])

    def _run_action(self, entry_id: int, action: str):
        if action == "发布图层":
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            try:
                readiness = coverage_service.publication_readiness(entry_id)
            except (ValueError, LookupError) as exc:
                return None, f"覆盖核验未通过：{exc}"
            if not readiness["可按原完整边界发布"]:
                return None, "覆盖核验未通过，禁止发布：" + "；".join(readiness["阻断原因"])
        return super()._run_action(entry_id, action)

    def cross_module_snapshot(self) -> dict:
        return CrossModule.habitat_overview(store)
