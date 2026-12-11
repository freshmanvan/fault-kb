"""能力探测接口（方案 9.2）。

前端 `apps/src/api/index.ts` 在应用启动时调用 `GET /capabilities`，
用返回的 `messages[]` 渲染能力告警条、用 `search_mode` 显示检索引擎状态
（见 `src/stores/capabilities.ts`）。因此字段与语义必须严格对齐。
"""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.capabilities.probe import probe_capabilities

router = APIRouter(tags=["capabilities"])


class CapabilitiesResponse(BaseModel):
    llm: bool
    vlm: bool
    embedding: bool
    internet: bool
    search_mode: str
    storage_mode: str
    queue_mode: str
    messages: list[str]


@router.get("/capabilities", summary="当前可用能力与降级状态")
def get_capabilities(refresh: bool = False) -> CapabilitiesResponse:
    """返回能力矩阵；`?refresh=true` 跳过缓存强制重探（管理端调试用）。"""
    report = probe_capabilities(force=refresh)
    return CapabilitiesResponse(
        llm=report.llm,
        vlm=report.vlm,
        embedding=report.embedding,
        internet=report.internet,
        search_mode=report.search_mode,
        storage_mode=report.storage_mode,
        queue_mode=report.queue_mode,
        messages=list(report.messages),
    )
