"""图层覆盖核验接口测试：直接调用路由函数（环境无 httpx，不用 ASGI TestClient）。

路由函数的签名与 HTTP 层一致，请求体使用相同的 Pydantic 模型，
业务判断全部在领域服务内，因此可以脱离网络栈验证完整工作流。
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path


class CoverageApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        os.environ["WORKBENCH_DB"] = str(Path(self.temp_dir.name) / "api-test.sqlite3")
        from app.routers import coverage as coverage_router
        from app.routers.resource import run_action, create_entry
        from app.schemas import ActionPayload, EntryPayload

        self.router = coverage_router
        self.run_action = run_action
        self.create_entry = create_entry
        self.ActionPayload = ActionPayload
        self.EntryPayload = EntryPayload

    def tearDown(self) -> None:
        self.temp_dir.cleanup()
        os.environ.pop("WORKBENCH_DB", None)

    def test_full_workflow_through_router(self):
        router = self.router

        # 1. 初始覆盖报告：本站两段合并为 10-16，真实缺口 16-18；邻站材料不可用。
        report = router.coverage_report(5)
        self.assertEqual(report["缺口深度区间"], ["16-18米"])
        self.assertEqual(report["凭据覆盖区间"], ["10-16米"])
        self.assertIn("D08站位", {x["调查站点"] for x in report["邻站同深度材料"]})

        # 2. 邻站记录签收必须被拒。
        blocked = router.sign_credential(router.SignCredentialPayload(
            layer_id=5, benthos_id=8, depth="16-18米", reviewer="周复核",
        ))
        self.assertFalse(blocked["ok"])
        self.assertIn("邻站同深度不能作为覆盖", blocked["message"])

        # 3. 缺口未补齐时发布图层被覆盖核验拦截。
        publish = self.run_action("habitat_map", 5, self.ActionPayload(action="发布图层"))
        self.assertFalse(publish.ok)
        self.assertIn("覆盖核验未通过", publish.message)

        # 4. 下发并领取复测任务。
        tasks = router.issue_resurveys(5)
        self.assertEqual(tasks["items"][0]["缺口深度区间"], "16-18米")
        task_id = tasks["items"][0]["id"]
        self.assertTrue(router.claim_resurvey(
            task_id, router.ClaimPayload(surveyor="杨底栖"))["ok"])

        # 5. 录入本站 16-18 米复测底栖记录并回填任务。
        created = self.create_entry("benthos_survey", self.EntryPayload(values={
            "调查站点": "C17站位", "底质类型": "砂质泥", "采样工具": "箱式采样器0.1m²",
            "采样深度段": "16-18米", "物种组成": "多毛类5种", "生物量": "31.2g/m²",
            "调查人": "杨底栖", "调查日期": "2026-11-20",
            "备注说明": "16-18米现场复测",
        }))
        self.assertTrue(created.ok)
        new_id = created.entry["id"]
        complete = router.complete_resurvey(
            task_id, router.CompleteResurveyPayload(benthos_id=new_id))
        self.assertTrue(complete["ok"])

        # 6. 用本站复测记录签收 16-18 米凭据。
        signed = router.sign_credential(router.SignCredentialPayload(
            layer_id=5, benthos_id=new_id, depth="16-18米", reviewer="周复核"))
        self.assertTrue(signed["ok"])

        # 7. 连续覆盖成立，沿原完整边界 10-18 米发布 map_c17；待核定更正不阻断。
        report2 = router.coverage_report(5)
        self.assertTrue(report2["连续覆盖"])
        readiness = router.publication_readiness(5)
        self.assertTrue(readiness["可按原完整边界发布"])
        self.assertEqual(len(readiness["范围冲突"]), 1)
        self.assertEqual(len(readiness["现有签条"]), 3)
        published = self.run_action("habitat_map", 5, self.ActionPayload(action="发布图层"))
        self.assertTrue(published.ok)
        self.assertEqual(published.entry["status"], "已发布")

        # 8. 复核员驳回更正，原边界保持，冲突解除。
        review = router.review_correction(1, router.ReviewPayload(
            approve=False, reviewer="周复核", opinion="维持原边界"))
        self.assertTrue(review["ok"])
        self.assertEqual(review["entry"]["status"], "已驳回")
        self.assertEqual(router.boundary_conflicts(5)["conflicts"], [])

        # 9. 凭据快照可复原；各清单接口可读。
        restored = router.restore_credential(1)
        self.assertEqual(restored["快照深度区间"], "10-14米")
        self.assertTrue(restored["可复原"])
        self.assertEqual(router.list_credentials()["total"], 3)
        self.assertEqual(router.list_resurveys()["total"], 1)
        self.assertEqual(router.list_corrections()["total"], 1)

    def test_habitat_list_carries_coverage_annotation(self):
        from app.services.habitat_map import HabitatMapService

        items, total = HabitatMapService().list_entries(page=1, size=200)
        self.assertEqual(total, len(items))
        c17 = next(row for row in items if row["图层名称"] == "map_c17")
        self.assertEqual(c17["_coverage_status"], "存在深度缺口")
        self.assertIn("16-18米", c17["_coverage_detail"])
        d08 = next(row for row in items if row["图层名称"] == "map_d08")
        self.assertEqual(d08["_coverage_status"], "存在深度缺口")

    def test_unknown_layer_lookup_error(self):
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as context:
            self.router.coverage_report(999)
        self.assertEqual(context.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
