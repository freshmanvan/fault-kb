"""应用入口。

分层出口约定（设计 4.1）：业务代码访问模型**只能**经 `llm/gateway`，
P0-1 阶段尚未落地网关，先用最小骨架把装配关系固定下来。
"""

from __future__ import annotations

from fastapi import FastAPI

from app.api import api_router
from app.core.config import settings


def create_app() -> FastAPI:
    app = FastAPI(
        title="故障分析知识库系统 · API",
        version=settings.app_version,
        docs_url="/docs" if settings.app_env != "prod" else None,
        redoc_url=None,
    )
    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
