"""实装记录领域服务：部件真正装到哪台泵的哪个位置，以实装记录为准。

通用资源动作（/api/install/{id}/actions）里的“确认替换/登记替换”会转交
DiagnosisService 走完整替换核对（新建在装记录、旧件去向、委托联动）；
其余状态动作沿用基类骨架。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService

REPLACE_ACTIONS = {"确认替换", "登记替换", "部件替换", "替换部件"}


class InstallService(BaseModuleService):
    MODULE = "install"
    ENTITY = "实装记录"
    OPERATION_TERM = "实装核对"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "安装记录编号", "设备编号", "设备名称", "安装位置", "部件编号", "部件名称",
        "型号", "部件实例号", "失效类别", "安装日期", "拆卸日期", "拆后去向",
        "替换为", "替换自", "状态", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["安装记录编号", "设备编号", "安装位置", "部件编号"]
    STATUS_ORDER = ["待安装", "在装", "已拆卸", "已撤回"]
    ACTION_RULES = {
        "确认安装": "在装",
        "登记拆卸": "已拆卸",
        "确认替换": "已拆卸",
        "登记替换": "已拆卸",
        "撤回记录": "已撤回",
    }
    NEGATIVE_ACTIONS = ["撤回记录"]

    def run_action(
        self,
        entry_id: int,
        action: str,
        payload: Any | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if action in REPLACE_ACTIONS:
            # 延迟导入避免服务注册表初始化时的循环导入。
            from app.services.diagnosis import diagnosis_service

            remark = getattr(payload, "remark", None) or ""
            body: dict[str, Any] = {"操作人": "通用工作台替换动作"}
            if remark:
                body["备注"] = remark
            result, message = diagnosis_service.replace_component(entry_id, body)
            if result is None:
                return None, message
            # 保持通用动作回执的 entry 为被操作的实装记录行。
            return result["old_install"], message
        return super().run_action(entry_id, action, payload)
