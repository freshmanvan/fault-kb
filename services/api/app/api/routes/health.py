"""健康检查与版本端点。

P0-1 的验收口径：`GET /healthz` 能返回运行环境、版本与视觉兜底开关的当前值。
后续阶段在此扩展：DB 连通性、推理服务可用性、GPU 健康门（设计 3.4(5)）。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/healthz", summary="健康检查")
def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "env": settings.app_env,
        "version": settings.app_version,
        "vision_fallback_mode": settings.vision_fallback_mode,
    }
