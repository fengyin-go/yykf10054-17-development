"""诊断测点台账：分类实际使用的测点必须能对应到实装记录的设备与位置。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MeasurePointService(BaseModuleService):
    MODULE = "measure_point"
    ENTITY = "诊断测点"
    OPERATION_TERM = "测点核对"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "测点编号", "测点名称", "设备编号", "安装位置", "测点类型", "测量方向",
        "传感器编号", "关注特征", "对应安装记录编号", "状态", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["测点编号", "设备编号", "安装位置"]
    STATUS_ORDER = ["待启用", "在用", "停用", "已撤回"]
    ACTION_RULES = {"启用测点": "在用", "停用测点": "停用", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]
