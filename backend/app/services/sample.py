"""采样特征记录：特征值按采样归属的实装记录参与故障得分计算。

通用登记接口默认只拷贝 LIST_FIELDS；这里额外保留 ``特征`` 指标字典（或平铺的
已知指标键），使通过统一资源 API 登记的采样也能被诊断引擎评分。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService

FEATURE_KEYS = {
    "RMS", "峭度", "峰值因子", "BPFO幅值", "BPFI幅值",
    "高频包络能量", "密封腔温度", "泄漏量",
}


class SampleService(BaseModuleService):
    MODULE = "sample"
    ENTITY = "采样记录"
    OPERATION_TERM = "采样确认"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "采样编号", "测点编号", "设备编号", "安装位置", "安装记录编号",
        "采样时间", "采样批次", "采样方式", "现场现象", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["采样编号", "测点编号", "采样时间"]
    STATUS_ORDER = ["草稿", "已采样", "已确认", "已撤回"]
    ACTION_RULES = {"提交采样": "已采样", "确认采样": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(
        self, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, list[str]]:
        entry, missing = super()._create_entry(values)
        if entry is None:
            return entry, missing
        features = values.get("特征") or values.get("features")
        if isinstance(features, dict) and features:
            entry["特征"] = features
        else:
            flat = {key: values[key] for key in FEATURE_KEYS if key in values}
            if flat:
                entry["特征"] = flat
        return entry, missing
