"""离机检验结果记录：只有引用委托实际检验对象的结果才能办理委托。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class InspectionService(BaseModuleService):
    MODULE = "inspection"
    ENTITY = "离机检验结果"
    OPERATION_TERM = "结果确认"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "结果编号", "委托编号", "预测编号", "检验对象安装记录编号",
        "结论", "检验人", "检验时间", "对象一致", "备注",
    ]
    REQUIRED_FIELDS = ["结果编号", "委托编号", "检验对象安装记录编号", "结论"]
    STATUS_ORDER = ["已提交", "已确认", "已退回"]
    ACTION_RULES = {"确认结果": "已确认", "退回结果": "已退回"}
    NEGATIVE_ACTIONS = ["退回结果"]
