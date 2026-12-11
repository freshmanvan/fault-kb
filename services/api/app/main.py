"""应用入口。

分层出口约定（方案 2.1）：业务代码访问模型**只能**经 `llm/gateway`；
访问检索只经 `retrieval/`。当前阶段先把装配关系与横切能力固定下来。
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI

from app.api import api_router
from app.api.routes import scaffold
from app.core.config import SERVICE_DIR, settings
from app.core.errors import register_exception_handlers
from app.core.middleware import RequestContextMiddleware
from app.core.static_site import mount_static

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(
        title="智能诊断故障知识库系统 · API",
        version=settings.app_version,
        docs_url="/docs" if settings.app_env != "prod" else None,
        redoc_url=None,
    )

    # 生产环境的安全哨兵：默认密钥/占位密码必须被替换
    if settings.app_env == "prod":
        if settings.jwt_secret.startswith("dev-only"):
            logger.warning("生产环境仍在使用默认 JWT 密钥，请在 .env 设置 KB_JWT_SECRET")
        if "kb:kb@" in settings.database_url:
            logger.warning("生产环境数据库连接串仍是占位密码，请用 scripts/set-db-password.ps1")

    # 横切：trace_id 贯穿 + 统一错误响应（方案 9.1）
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    app.include_router(api_router, prefix="/api/v1")

    # 仅开发/测试环境挂载"空数据占位"接口，让前端页面能正常渲染。
    # 生产环境不挂载：这些路径保持 404，直到对应迭代真正实现（见 scaffold.py 说明）。
    if settings.app_env != "prod":
        app.include_router(scaffold.router, prefix="/api/v1")

    # 单机同源部署：API 进程顺带托管前端产物（KB_SERVE_STATIC=true 时生效）
    if settings.serve_static:
        root = Path(settings.static_root)
        if not root.is_absolute():
            root = (SERVICE_DIR / ".." / ".." / root).resolve()
        if mount_static(app, root):
            logger.info("已托管前端静态资源：%s", root)
        else:
            logger.warning("KB_SERVE_STATIC=true 但前端产物不存在：%s", root)

    return app


app = create_app()
