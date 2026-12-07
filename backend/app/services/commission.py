"""离机检验委托领域服务：委托对象必须是诊断保存的实际疑似部件。

复杂的受理/替换核对/结果办理编排位于 app.services.diagnosis.DiagnosisService；
这里保留通用资源路由所需的字段、状态与动作配置，并把“退回委托”动作转交
富服务以写入退回原因、补诊标记与时间线。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService

RETURN_ACTIONS = {"退回委托"}


class CommissionService(BaseModuleService):
    MODULE = "commission"
    ENTITY = "离机检验委托"
    OPERATION_TERM = "委托办理"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "委托编号", "委托类型", "预测编号", "设备编号", "设备名称", "安装位置",
        "受理人", "受理时间", "退回时间", "退回人", "退回原因",
        "需要补诊", "补诊安装记录编号", "实际检验对象安装记录编号",
        "状态", "备注",
    ]
    REQUIRED_FIELDS = ["委托编号", "委托类型", "设备编号"]
    STATUS_ORDER = ["已受理", "待执行", "检验中", "已完成", "已退回", "已取消"]
    ACTION_RULES = {
        "受理委托": "已受理",
        "开始检验": "检验中",
        "完成检验": "已完成",
        "退回委托": "已退回",
        "取消委托": "已取消",
    }
    NEGATIVE_ACTIONS = ["退回委托", "取消委托"]

    def run_action(
        self,
        entry_id: int,
        action: str,
        payload: Any | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if action in RETURN_ACTIONS:
            from app.services.diagnosis import diagnosis_service

            reason = getattr(payload, "remark", None) or ""
            result, message = diagnosis_service.return_commission(
                entry_id, {"退回原因": reason, "退回人": "通用工作台"}
            )
            return result, message
        return super().run_action(entry_id, action, payload)
