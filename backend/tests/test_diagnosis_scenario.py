"""S11 验收场景回归：按在装部件筛选诊断、附依据疑似部件持久化、
替换后委托按被拆件/退回补诊两条分支，以及“只有引用实际检验对象的结果可办理”。

这些用例直接走领域服务（与仓外验收材料同一套业务契约），每个用例使用
独立临时数据库，不污染默认 runtime 库。
"""
from __future__ import annotations

import pytest

from app.store import store
from app.services.diagnosis import diagnosis_service as diag
from app.services import SERVICES


@pytest.fixture
def fresh_store(tmp_path):
    db_path = tmp_path / "s11-workbench.sqlite3"
    old_path = store.path
    store.path = db_path
    store.bootstrap()
    yield store
    store.path = old_path


# ---------------------------------------------------------------- 种子场景
class TestScenarioSeed:
    def test_all_modules_present(self, fresh_store):
        for name in ["install", "measure_point", "sample", "commission", "inspection"]:
            assert name in store.module_names()
        assert len(store.rows("install")) >= 7
        assert len(store.rows("commission")) == 3

    def test_star_prediction_persisted_with_basis(self, fresh_store):
        detail = diag.prediction_detail("PRED-20261206-01")
        assert detail is not None
        pred = detail["prediction"]
        assert pred["设备编号"] == "PUMP-101"
        cand = pred["疑似部件"][0]
        assert cand["安装记录编号"] == "INST-1001"
        assert cand["型号"] == "6314/C3"
        assert cand["故障得分"] >= 0.9
        assert cand["命中"] is True
        assert len(cand["判定依据"]) >= 3
        assert all(e["测点编号"] for e in cand["证据"])
        assert pred["使用测点"] == ["MP-101-DE-H", "MP-101-DE-V"]
        assert detail["correspondence_ok"] is True

    def test_two_components_different_failure_categories(self, fresh_store):
        detail = diag.prediction_detail("PRED-20261206-02")
        codes = [c["安装记录编号"] for c in detail["prediction"]["疑似部件"]]
        assert codes == ["INST-1001", "INST-1002"]  # 按真实得分降序
        categories = {c["安装记录编号"]: c["失效类别"] for c in detail["prediction"]["疑似部件"]}
        assert "外圈" in categories["INST-1001"]
        assert "内圈" in categories["INST-1002"]
        scores = [c["故障得分"] for c in detail["prediction"]["疑似部件"]]
        assert scores == sorted(scores, reverse=True)
        assert scores[0] > scores[1]


# ---------------------------------------------------------------- 检索筛选
class TestInstalledCandidateQuery:
    def test_locate_by_device_and_position(self, fresh_store):
        bundle = diag.query(device="PUMP-101", position="驱动端轴承位")
        assert bundle["matched"] is True
        assert [c["安装记录编号"] for c in bundle["疑似部件"]] == ["INST-1001"]
        assert bundle["模型故障"]["故障类型"] == "轴承外圈故障"
        assert bundle["correspondence"]["ok"] is True

    def test_device_wide_ranking_by_real_score(self, fresh_store):
        bundle = diag.query(device="PUMP-101")
        ranked = bundle["部件排名"]
        assert [c["安装记录编号"] for c in ranked] == ["INST-1001", "INST-1002"]
        assert all(
            c["证据"] and c["故障得分"] > 0 for c in ranked
        )
        # 每条依据都落在与实装记录同设备、同位置的测点上。
        for check in bundle["correspondence"]["checks"]:
            assert check["匹配"] is True

    def test_same_model_on_another_pump_is_excluded(self, fresh_store):
        # INST-2001 与 INST-1001 同为 6314/C3，但实装在 PUMP-202。
        p101 = diag.query(device="PUMP-101")
        p101_codes = {c["安装记录编号"] for c in p101["部件排名"]}
        assert "INST-2001" not in p101_codes
        assert "COMP-BRG-6314C3" in {c["部件编号"] for c in p101["部件排名"]}
        p202 = diag.query(device="PUMP-202")
        assert [c["安装记录编号"] for c in p202["部件排名"]] == ["INST-2001"]
        assert p202["疑似部件"] == []  # 运行正常，真实得分 0
        assert p202["换件建议"] == []

    def test_no_candidate_keeps_model_fault_and_no_suggestion(self, fresh_store):
        # PUMP-103 驱动端当前是未采样的新型号 INST-1032。
        bundle = diag.query(device="PUMP-103", position="驱动端轴承位")
        assert bundle["疑似部件"] == []
        assert bundle["换件建议"] == []
        assert bundle["matched"] is False
        assert bundle["模型故障"]["可用"] is False
        # 原模型故障在旧预测详情里仍可查询。
        detail = diag.prediction_detail("PRED-20261204-02")
        assert detail["prediction"]["模型故障"]["故障类型"] == "轴承外圈故障"
        assert detail["prediction"]["疑似部件"][0]["安装记录编号"] == "INST-1031"

    def test_devices_tree(self, fresh_store):
        tree = diag.devices()
        by_code = {d["设备编号"]: d for d in tree}
        assert "PUMP-101" in by_code
        assert "驱动端轴承位" in by_code["PUMP-101"]["安装位置列表"]


# ---------------------------------------------------------------- 保存预测
class TestSavePrediction:
    def test_save_persists_suspected_components_with_basis(self, fresh_store):
        result, message = diag.save_prediction({
            "设备编号": "PUMP-101", "安装位置": "驱动端轴承位", "负责人": "测试值班员",
        })
        assert result is not None, message
        pred = result["prediction"]
        assert pred["预测编号"]
        assert pred["疑似部件"][0]["安装记录编号"] == "INST-1001"
        assert pred["换件建议"][0]["安装记录编号"] == "INST-1001"
        again = diag.prediction_detail(pred["预测编号"])
        assert again is not None
        assert again["correspondence_ok"] is True
        # 通用预测模块列表也能读到这条富记录。
        items, total = SERVICES["prediction"].list_entries(page=1, size=50)
        assert any(row["预测编号"] == pred["预测编号"] for row in items)
        assert total >= 5

    def test_save_no_candidate_has_empty_suggestions(self, fresh_store):
        result, message = diag.save_prediction({
            "设备编号": "PUMP-103", "安装位置": "驱动端轴承位",
        })
        assert result is not None, message
        pred = result["prediction"]
        assert pred["疑似部件"] == []
        assert pred["换件建议"] == []
        assert "未命中" in pred["诊断说明"]


# ---------------------------------------------------------------- 委托受理
class TestCommissionAcceptance:
    def test_accept_commission_locks_object_to_saved_candidate(self, fresh_store):
        commission, message = diag.create_commission({
            "预测编号": "PRED-20261206-01", "受理人": "周敏",
        })
        assert commission is not None, message
        assert commission["status"] == "已受理"
        assert commission["实际检验对象安装记录编号"] == "INST-1001"
        assert commission["检验对象"]["型号"] == "6314/C3"
        assert commission["引用测点"] == ["MP-101-DE-H", "MP-101-DE-V"]

    def test_commission_object_must_come_from_prediction(self, fresh_store):
        # INST-2001 属于 PUMP-202，不在 PRED-20261206-01 的疑似部件中。
        commission, message = diag.create_commission({
            "预测编号": "PRED-20261206-01", "安装记录编号": "INST-2001",
        })
        assert commission is None
        assert "不在预测" in message

    def test_commission_requires_prediction(self, fresh_store):
        commission, message = diag.create_commission({})
        assert commission is None
        assert "预测" in message


# ---------------------------------------------------------------- 分支 A
class TestBranchARemovedPartInspection:
    def _replace_star_with_retained_old(self, disposition="留存待检"):
        result, message = diag.replace_component("INST-1001", {
            "新部件编号": "COMP-BRG-6314-2ZC4",
            "拆后去向": disposition,
            "操作人": "陈工",
        })
        assert result is not None, message
        return result

    def test_replacement_reconciles_commission_to_removed_part(self, fresh_store):
        result = self._replace_star_with_retained_old()
        old = result["old_install"]
        new = result["new_install"]
        assert old["status"] == "已拆卸"
        assert old["拆后去向"] == "留存待检"
        assert new["status"] == "在装"
        assert new["型号"] == "6314-2Z/C4"
        assert new["替换自"] == "INST-1001"
        rec = result["reconciled"][0]
        assert rec["委托编号"] == "COMM-20261206-01"
        assert "可按被拆件" in rec["处置结论"]

        detail = diag.prediction_detail("PRED-20261206-01")
        view = detail["commission"]
        assert view["status"] == "已受理"
        assert view["处置去向"] == "可按被拆件做离机检验"
        assert view["期望检验对象编号"] == "INST-1001"
        assert detail["disposition"].startswith("委托仍可按被拆件")

    def test_result_must_reference_actual_object(self, fresh_store):
        self._replace_star_with_retained_old()
        # 引用同泵另一个部件 INST-1002（不同失效类别）→ 拒绝。
        ok, msg = diag.submit_inspection_result("COMM-20261206-01", {
            "检验对象安装记录编号": "INST-1002", "结论": "误引用", "检验人": "陈工",
        })
        assert ok is None
        assert "实际检验对象" in msg and "INST-1001" in msg
        # 引用换装后的新件 → 拒绝。
        detail = diag.prediction_detail("PRED-20261206-01")
        new_code = detail["install_states"]["INST-1001"]["替换为"]
        ok, msg = diag.submit_inspection_result("COMM-20261206-01", {
            "检验对象安装记录编号": new_code, "结论": "引用新件",
        })
        assert ok is None and "实际检验对象" in msg
        # 引用另一台泵的同型号部件 → 拒绝。
        ok, msg = diag.submit_inspection_result("COMM-20261206-01", {
            "检验对象安装记录编号": "INST-2001", "结论": "跨泵引用",
        })
        assert ok is None

    def test_valid_result_on_removed_part_completes_commission(self, fresh_store):
        self._replace_star_with_retained_old()
        result, message = diag.submit_inspection_result("COMM-20261206-01", {
            "检验对象安装记录编号": "INST-1001",
            "结论": "旧轴承外圈可见疲劳剥落，包络 BPFO 异常与异响诊断一致，判定故障成立",
            "检验意见": "被拆件离机检验合格性核对：建议按新型号 6314-2Z/C4 换件",
            "检验人": "陈工（检修方）",
        })
        assert result is not None, message
        assert result["commission"]["status"] == "已完成"
        assert result["result"]["对象一致"] is True
        assert result["result"]["检验对象安装记录编号"] == "INST-1001"
        inspections = store.rows("inspection")
        assert len(inspections) == 1
        assert inspections[0]["委托编号"] == "COMM-20261206-01"
        # 重复办理被拒。
        again, msg = diag.submit_inspection_result("COMM-20261206-01", {
            "检验对象安装记录编号": "INST-1001", "结论": "重复",
        })
        assert again is None


# ---------------------------------------------------------------- 分支 B
class TestBranchBReturnAndSupplement:
    def test_sc_seeded_returned_commission_blocks_result(self, fresh_store):
        detail = diag.prediction_detail("PRED-20261204-02")
        commission = detail["commission"]
        assert commission["status"] == "已退回"
        assert commission["需要补诊"] is True
        assert commission["补诊安装记录编号"] == "INST-1032"
        assert "已退回" in detail["disposition"]
        ok, msg = diag.submit_inspection_result("COMM-20261204-02", {
            "检验对象安装记录编号": "INST-1031", "结论": "旧件检验",
        })
        assert ok is None and "已退回" in msg

    def test_supplement_diagnosis_on_unsampled_new_part(self, fresh_store):
        result, message = diag.supplement({"委托编号": "COMM-20261204-02"})
        assert result is not None, message
        supp = result["supplement_prediction"]
        assert supp["诊断类型"] == "在装新件补诊"
        assert supp["补充自预测编号"] == "PRED-20261204-02"
        assert supp["疑似部件"] == []
        assert supp["换件建议"] == []
        assert supp["原模型故障"]["故障类型"] == "轴承外圈故障"
        commission = next(c for c in store.rows("commission") if c["委托编号"] == "COMM-20261204-02")
        assert commission["补诊预测编号"] == supp["预测编号"]
        detail = diag.prediction_detail("PRED-20261204-02")
        assert any(p["预测编号"] == supp["预测编号"] for p in detail["supplements"])

    def test_replace_scrapped_returns_commission_then_supplement(self, fresh_store):
        # 主线 PUMP-101 在“旧件报废”口径下替换 → 委托自动退回。
        result, message = diag.replace_component("INST-1001", {
            "新部件编号": "COMP-BRG-6314-2ZC4", "拆后去向": "报废", "操作人": "陈工",
        })
        assert result is not None, message
        rec = result["reconciled"][0]
        assert rec["状态"] == "已退回" and rec["需要补诊"] is True
        detail = diag.prediction_detail("PRED-20261206-01")
        assert detail["commission"]["status"] == "已退回"
        assert detail["commission"]["补诊安装记录编号"] == result["new_install"]["安装记录编号"]
        # 退回状态下不能用旧对象办理。
        ok, _ = diag.submit_inspection_result("COMM-20261206-01", {
            "检验对象安装记录编号": "INST-1001", "结论": "尝试办理",
        })
        assert ok is None
        # 按在装新件补诊（新件无采样 → 无候选、无建议，原模型故障保留）。
        supp, smsg = diag.supplement({"预测编号": "PRED-20261206-01"})
        assert supp is not None, smsg
        assert supp["supplement_prediction"]["疑似部件"] == []
        assert supp["supplement_prediction"]["换件建议"] == []


# ---------------------------------------------------------------- 预置分支 A 泵
class TestSeededBranchAPump104:
    def test_seeded_removed_part_commission_flow(self, fresh_store):
        detail = diag.prediction_detail("PRED-20261207-01")
        view = detail["commission"]
        assert view["委托编号"] == "COMM-20261207-01"
        assert view["处置去向"] == "可按被拆件做离机检验"
        assert view["期望检验对象编号"] == "INST-1041"
        # 新件 INST-1042 与跨泵同型号对象都不能办理。
        for wrong in ["INST-1042", "INST-1001"]:
            ok, msg = diag.submit_inspection_result("COMM-20261207-01", {
                "检验对象安装记录编号": wrong, "结论": "错误对象",
            })
            assert ok is None, (wrong, msg)
        ok, msg = diag.submit_inspection_result("COMM-20261207-01", {
            "检验对象安装记录编号": "INST-1041",
            "结论": "被拆 6311/C3 轴承外圈剥落确认，与异响诊断一致",
            "检验人": "陈工",
        })
        assert ok is not None, msg
        assert ok["commission"]["status"] == "已完成"


# ---------------------------------------------------------------- 通用模块契约
class TestGenericModules:
    def test_new_modules_registered(self, fresh_store):
        for key in ["install", "measure_point", "sample", "commission", "inspection"]:
            svc = SERVICES.get(key)
            assert svc is not None
            items, total = svc.list_entries(page=1, size=10)
            assert total >= 0 and isinstance(items, list)

    def test_install_filter_by_device_field(self, fresh_store):
        svc = SERVICES["install"]
        items, total = svc.list_entries(filters={"设备编号": "PUMP-101"}, page=1, size=50)
        assert total == 2
        assert all(r["设备编号"] == "PUMP-101" for r in items)

    def test_commission_generic_action_return(self, fresh_store):
        svc = SERVICES["commission"]
        entry, message = svc.run_action(1, "退回委托")
        assert entry is not None
        assert entry["status"] == "已退回"


class TestApiDrivenSetup:
    """验收方也可能只通过统一资源登记接口造数：登记实装/测点/采样后即可诊断。"""

    def test_create_chain_via_generic_api_then_diagnose(self, fresh_store):
        install_svc = SERVICES["install"]
        install, missing = install_svc.create_entry({
            "安装记录编号": "INST-API-1", "设备编号": "PUMP-API", "设备名称": "接口造数泵",
            "安装位置": "驱动端轴承位", "部件编号": "COMP-API-BRG",
            "部件名称": "接口测试轴承", "型号": "6308/C3",
            "部件实例号": "SN-API-1", "失效类别": "轴承外圈故障（异响）",
        })
        assert install is not None, missing
        # 登记后为“待安装”，执行确认安装进入在装。
        moved, msg = install_svc.run_action(install["id"], "确认安装")
        assert moved is not None, msg
        assert moved["status"] == "在装"

        point_svc = SERVICES["measure_point"]
        point, missing = point_svc.create_entry({
            "测点编号": "MP-API-1", "测点名称": "接口振动测点",
            "设备编号": "PUMP-API", "安装位置": "驱动端轴承位", "测点类型": "振动",
        })
        assert point is not None, missing

        sample_svc = SERVICES["sample"]
        sample, missing = sample_svc.create_entry({
            "采样编号": "SMP-API-1", "测点编号": "MP-API-1",
            "设备编号": "PUMP-API", "安装位置": "驱动端轴承位",
            "安装记录编号": "INST-API-1", "采样时间": "2026-12-07 10:00",
            "特征": {"RMS": 7.1, "峭度": 6.3, "峰值因子": 5.0, "BPFO幅值": 4.2},
        })
        assert sample is not None, missing
        assert sample["特征"]["峭度"] == 6.3

        bundle = diag.query(device="PUMP-API", position="驱动端轴承位")
        assert [c["安装记录编号"] for c in bundle["疑似部件"]] == ["INST-API-1"]
        cand = bundle["疑似部件"][0]
        assert cand["故障得分"] >= 0.6
        assert cand["证据"][0]["测点编号"] == "MP-API-1"
        assert bundle["correspondence"]["ok"] is True
        # 同设备但不同位置没有部件时，不影响按位置精确检索。
        other = diag.query(device="PUMP-API", position="非驱动端轴承位")
        assert other["疑似部件"] == []
        assert other["换件建议"] == []


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
