"""业务路由汇总：固定更签路径先于通用动态资源路由注册，避免被抢占。"""
from __future__ import annotations

from app.routers import relabel, resource

ROUTERS = [relabel, resource]
