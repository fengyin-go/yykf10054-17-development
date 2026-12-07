"""业务路由汇总：在装部件诊断专用路由优先注册，避免被通用 ``/{module}/{id}`` 抢先匹配。"""
from __future__ import annotations

from app.routers import diagnosis, resource

ROUTERS = [diagnosis, resource]
