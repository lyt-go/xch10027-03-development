"""图层覆盖核验端到端场景测试，覆盖任务叙述的完整业务链路。"""
from __future__ import annotations

from tests.support import IsolatedStoreTestCase


class CoverageScenarioTest(IsolatedStoreTestCase):
    def setUp(self) -> None:
        super().setUp()
        # 延迟导入：确保 store 使用本用例的临时数据库。
        from app.services.coverage import coverage_service
        from app.services.habitat_map import HabitatMapService
        from app.store import store

        self.coverage = coverage_service
        self.habitat = HabitatMapService()
        self.store = store
        self.map_c17 = 5
        self.map_d08 = 6
        self.benthos_c17_shallow = 6   # C17 站位 10-14米
        self.benthos_c17_middle = 7    # C17 站位 13-16米
        self.benthos_d08 = 8           # D08 站位 16-18米（邻站）

    # ── 第一步：用本站 10–14、13–16 与邻站 16–18 检查真实缺口 ──
    def test_gap_report_uses_only_layer_station_and_counts_overlap_once(self):
        report = self.coverage.coverage_report(self.map_c17)
        self.assertEqual(report["划定站位"], "C17站位")
        self.assertEqual(report["边界深度区间"], "10-18米")
        self.assertEqual(report["已签收凭据数"], 2)
        # 10-14 与 13-16 重叠段只算一次，合并为连续的 10-16。
        self.assertEqual(report["凭据覆盖区间"], ["10-16米"])
        self.assertFalse(report["连续覆盖"])
        # 真实缺口只有 16-18 米。
        self.assertEqual(report["缺口深度区间"], ["16-18米"])
        gap = report["缺口明细"][0]
        self.assertEqual(gap["深度区间"], "16-18米")
        # 缺口必须能关联到底栖调查原样详情页。
        self.assertIn("/api/benthos_survey", gap["关联详情页"])
        # 邻站恰好达到同一深度，只能列为不可用材料，不能计入覆盖。
        neighbor_stations = {item["调查站点"] for item in report["邻站同深度材料"]}
        self.assertIn("D08站位", neighbor_stations)
        self.assertNotIn("C17站位", neighbor_stations)
        for item in report["邻站同深度材料"]:
            self.assertIn("不能作为覆盖凭据", item["说明"])

    def test_neighbor_station_same_depth_cannot_sign_credential(self):
        entry, message = self.coverage.sign_credential(
            layer_id=self.map_c17,
            benthos_id=self.benthos_d08,
            depth_text="16-18米",
            reviewer="周复核",
        )
        self.assertIsNone(entry)
        self.assertIn("不属于图层划定站位", message)
        self.assertIn("邻站同深度不能作为覆盖", message)

    def test_credential_cannot_exceed_source_benthos_depth(self):
        entry, message = self.coverage.sign_credential(
            layer_id=self.map_c17,
            benthos_id=self.benthos_c17_shallow,
            depth_text="10-16米",
            reviewer="周复核",
        )
        self.assertIsNone(entry)
        self.assertIn("超出底栖记录", message)

    def test_duplicate_credential_rejected_overlap_counted_once(self):
        entry, message = self.coverage.sign_credential(
            layer_id=self.map_c17,
            benthos_id=self.benthos_c17_shallow,
            depth_text="10-14米",
            reviewer="周复核",
        )
        self.assertIsNone(entry)
        self.assertIn("重叠深度只能算一次", message)

    # ── 已签收凭据可复原当时的深度区间与勘验记录 ──
    def test_signed_credential_snapshot_is_restorable(self):
        restored = self.coverage.restore_credential(1)
        self.assertEqual(restored["凭据编号"], "COV-c17-0001")
        self.assertEqual(restored["快照深度区间"], "10-14米")
        self.assertIn("箱式采样器", restored["快照勘验记录"])
        self.assertEqual(restored["原样详情页"], "/api/benthos_survey/6")
        self.assertTrue(restored["可复原"])

    # ── 底栖调查人员凭验收凭据领取仍缺的现场复测 ──
    def test_issue_claim_and_complete_resurvey_for_real_gap(self):
        tasks, message = self.coverage.issue_resurveys(self.map_c17)
        self.assertEqual(len(tasks), 1)
        task = tasks[0]
        self.assertEqual(task["划定站位"], "C17站位")
        self.assertEqual(task["缺口深度区间"], "16-18米")
        self.assertEqual(task["status"], "待领取")
        self.assertTrue(task["关联凭据编号"].startswith("COV-"))
        # 重复下发不会产生重复任务。
        again, _ = self.coverage.issue_resurveys(self.map_c17)
        self.assertEqual(again, [])

        claimed, claim_msg = self.coverage.claim_resurvey(task["id"], "杨底栖")
        self.assertEqual(claimed["status"], "已领取")
        self.assertIn("杨底栖", claim_msg)
        # 不能重复领取。
        duplicate, _ = self.coverage.claim_resurvey(task["id"], "李比目")
        self.assertIsNone(duplicate)

    def test_resurvey_rejects_neighbor_station_result(self):
        tasks, _ = self.coverage.issue_resurveys(self.map_c17)
        task = tasks[0]
        self.coverage.claim_resurvey(task["id"], "杨底栖")
        entry, message = self.coverage.complete_resurvey(task["id"], self.benthos_d08)
        self.assertIsNone(entry)
        self.assertIn("不属于任务划定站位", message)

    # ── 补入本站 16–18 米、签收凭据、送审 map_c17 ──
    def test_fill_gap_sign_credential_then_publish_along_original_boundary(self):
        tasks, _ = self.coverage.issue_resurveys(self.map_c17)
        task = tasks[0]
        self.coverage.claim_resurvey(task["id"], "杨底栖")

        # 复测产出本站 16-18 米底栖记录（制图员随后只能发布可核实覆盖的图层）。
        benthos_rows = self.store.rows("benthos_survey")
        new_benthos = {
            "id": max(row["id"] for row in benthos_rows) + 1,
            "status": "已分析", "pending": False, "abnormal": False,
            "调查站点": "C17站位", "底质类型": "砂质泥", "采样工具": "箱式采样器0.1m²",
            "物种组成": "多毛类5种", "生物量": "31.2g/m²", "调查人": "杨底栖",
            "调查日期": "2026-11-20", "采样深度段": "16-18米",
            "备注说明": "map_c17缺口16-18米现场复测原样记录",
        }
        with self.store.edit("benthos_survey"):
            self.store.rows("benthos_survey").append(new_benthos)

        completed, complete_msg = self.coverage.complete_resurvey(task["id"], new_benthos["id"])
        self.assertEqual(completed["status"], "已完成")
        self.assertEqual(completed["底栖详情页"], f"/api/benthos_survey/{new_benthos['id']}")
        self.assertIn(str(new_benthos["id"]), complete_msg)

        # 用复测记录签收 16-18 米凭据。
        credential, sign_msg = self.coverage.sign_credential(
            layer_id=self.map_c17,
            benthos_id=new_benthos["id"],
            depth_text="16-18米",
            reviewer="周复核",
        )
        self.assertIsNotNone(credential, sign_msg)
        self.assertEqual(credential["底栖详情页"], f"/api/benthos_survey/{new_benthos['id']}")

        report = self.coverage.coverage_report(self.map_c17)
        self.assertTrue(report["连续覆盖"])
        self.assertEqual(report["凭据覆盖区间"], ["10-18米"])
        self.assertEqual(report["缺口深度区间"], [])

        # 发布前核对：原完整边界可发布，记录现有签条；无未闭合复测。
        readiness = self.coverage.publication_readiness(self.map_c17)
        self.assertTrue(readiness["可按原完整边界发布"])
        self.assertEqual(len(readiness["现有签条"]), 3)
        self.assertIsNone(readiness["下一笔复测"])
        self.assertEqual(readiness["边界深度区间"], "10-18米")

        # 发布动作经覆盖核验放行，map_c17 沿原完整边界发布。
        entry, action_msg = self.habitat.run_action(self.map_c17, "发布图层")
        self.assertIsNotNone(entry, action_msg)
        self.assertEqual(entry["status"], "已发布")

    def test_publish_blocked_while_gap_remains(self):
        entry, message = self.habitat.run_action(self.map_c17, "发布图层")
        self.assertIsNone(entry)
        self.assertIn("覆盖核验未通过", message)
        self.assertIn("16-18米", message)

    # ── 14 米边界更正：未生效前两图层都要求使用，冲突不阻断原边界发布 ──
    def test_pending_correction_keeps_original_boundary_and_conflict(self):
        conflicts = self.coverage.boundary_conflicts(self.map_c17)
        self.assertEqual(len(conflicts), 1)
        conflict = conflicts[0]
        self.assertEqual(conflict["申请编号"], "COR-d08-0001")
        self.assertEqual(conflict["争议深度区间"], "14-16米")
        self.assertEqual(conflict["申请状态"], "待核定")
        self.assertIn("都要求使用该深度段", conflict["冲突说明"])

        layer = self.store.find("habitat_map", self.map_c17)
        self.assertEqual(layer["边界深度区间"], "10-18米")

        readiness = self.coverage.publication_readiness(self.map_c17)
        # 范围冲突存在，但题目要求 map_c17 仍可沿原完整边界发布（缺口补齐后）。
        self.assertEqual(len(readiness["范围冲突"]), 1)

    def test_reviewer_rejects_correction_original_boundary_remains(self):
        entry, message = self.coverage.review_boundary_correction(
            1, approve=False, reviewer="周复核", opinion="证据不足，维持原边界",
        )
        self.assertEqual(entry["status"], "已驳回")
        self.assertIn("驳回", message)
        layer = self.store.find("habitat_map", self.map_c17)
        self.assertEqual(layer["边界深度区间"], "10-18米")
        self.assertEqual(self.coverage.boundary_conflicts(self.map_c17), [])
        # 已核定申请不能重复处理。
        again, again_msg = self.coverage.review_boundary_correction(
            1, approve=True, reviewer="周复核", opinion="x",
        )
        self.assertIsNone(again)
        self.assertIn("已核定", again_msg)

    def test_reviewer_approves_correction_boundary_is_reassigned_only_then(self):
        entry, _ = self.coverage.review_boundary_correction(
            1, approve=True, reviewer="周复核", opinion="核定通过，14米附近改划D08",
        )
        self.assertEqual(entry["status"], "已通过")
        c17 = self.store.find("habitat_map", self.map_c17)
        d08 = self.store.find("habitat_map", self.map_d08)
        # 核定通过才改划：map_c17 截去 14-16，map_d08 纳入该段。
        self.assertEqual(c17["边界深度区间"], "16-18米")
        self.assertEqual(c17["原边界深度区间"], "10-18米")
        self.assertEqual(d08["边界深度区间"], "14-18米")
        self.assertEqual(self.coverage.boundary_conflicts(self.map_c17), [])

    def test_repeated_correction_application_rejected_while_pending(self):
        entry, message = self.coverage.apply_boundary_correction(
            applicant_layer_id=self.map_d08,
            affected_layer_id=self.map_c17,
            disputed_text="14-16米",
            applicant="孙地貌",
            reason="重复申请",
        )
        self.assertIsNone(entry)
        self.assertIn("待核定", message)

    # ── 复核员一屏核对：原边界可否发布、现有签条、下一笔复测的站和深度 ──
    def test_reviewer_readiness_shows_credentials_and_next_resurvey(self):
        self.coverage.issue_resurveys(self.map_c17)
        readiness = self.coverage.publication_readiness(self.map_c17)
        self.assertFalse(readiness["可按原完整边界发布"])
        self.assertIn("16-18米", readiness["阻断原因"][0])
        self.assertEqual(len(readiness["现有签条"]), 2)
        self.assertEqual(readiness["现有签条"][0]["底栖详情页"], "/api/benthos_survey/6")
        self.assertEqual(readiness["下一笔复测"]["站位"], "C17站位")
        self.assertEqual(readiness["下一笔复测"]["深度区间"], "16-18米")
        self.assertEqual(readiness["下一笔复测"]["状态"], "待领取")


if __name__ == "__main__":
    import unittest
    unittest.main()
