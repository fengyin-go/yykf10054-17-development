"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.device import DeviceService
from app.services.parameter import ParameterService
from app.services.model import ModelService
from app.services.prediction import PredictionService
from app.services.review import ReviewService
from app.services.repair_log import RepairLogService
from app.services.sensor import SensorService
from app.services.trend import TrendService
from app.services.vibration import VibrationService
from app.services.thermal import ThermalService
from app.services.lubrication import LubricationService
from app.services.component import ComponentService
from app.services.install import InstallService
from app.services.measure_point import MeasurePointService
from app.services.sample import SampleService
from app.services.commission import CommissionService
from app.services.inspection import InspectionService
from app.services.training import TrainingService
from app.services.feedback import FeedbackService
from app.services.downtime import DowntimeService
from app.services.rule import RuleService
from app.services.alarm import AlarmService
from app.services.plan import PlanService
from app.services.mtbf import MtbfService
from app.services.audit import AuditService

SERVICES: dict[str, BaseModuleService] = {
    "device": DeviceService(),
    "parameter": ParameterService(),
    "model": ModelService(),
    "prediction": PredictionService(),
    "review": ReviewService(),
    "repair_log": RepairLogService(),
    "sensor": SensorService(),
    "trend": TrendService(),
    "vibration": VibrationService(),
    "thermal": ThermalService(),
    "lubrication": LubricationService(),
    "component": ComponentService(),
    "install": InstallService(),
    "measure_point": MeasurePointService(),
    "sample": SampleService(),
    "commission": CommissionService(),
    "inspection": InspectionService(),
    "training": TrainingService(),
    "feedback": FeedbackService(),
    "downtime": DowntimeService(),
    "rule": RuleService(),
    "alarm": AlarmService(),
    "plan": PlanService(),
    "mtbf": MtbfService(),
    "audit": AuditService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
