"""能力探测（方案 2.4 分级降级矩阵）。

设计要点：
1. **轻量**：只做 TCP 连通性 + 配置检查，不调用模型、不查大表（探测必须快）；
2. **降级不抛错**：任何探测失败都返回 False 并往 `messages` 里写一句人话原因；
3. **缓存**：结果按 TTL 缓存，避免每个请求都探一遍；
4. **与前端契约一致**：字段严格对应 `apps/src/api/types.ts` 的 `Capabilities`。
"""

from __future__ import annotations

import socket
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from urllib.parse import urlparse

from app.core.config import settings

DEFAULT_TTL_SECONDS: Final = 30.0


@dataclass(slots=True)
class CapabilityReport:
    """对前端的 `/capabilities` 契约（字段顺序与 types.ts 保持一致）。"""

    llm: bool
    vlm: bool
    embedding: bool
    internet: bool
    search_mode: str
    storage_mode: str
    queue_mode: str
    messages: list[str] = field(default_factory=list)


_cache_lock = threading.Lock()
_cache_value: CapabilityReport | None = None
_cache_at: float = 0.0


def tcp_reachable(url: str, timeout: float) -> bool:
    """探测 host:port 是否可连（不建 HTTP 连接，避免依赖 httpx）。"""
    try:
        parsed = urlparse(url if "://" in url else f"http://{url}")
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        return False

    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _resolve_search_mode(embedding_ok: bool, messages: list[str]) -> str:
    configured = settings.search_mode
    if configured == "AUTO":
        if embedding_ok:
            return "VECTOR"
        messages.append("向量服务不可用，已降级为关键词检索（KEYWORD_ONLY）")
        return "KEYWORD_ONLY"

    if configured == "KEYWORD_ONLY":
        return "KEYWORD_ONLY"

    # 显式要求向量/混合检索，但探测不到向量服务 → 降级
    if not embedding_ok:
        messages.append(f"已配置 {configured}，但向量服务不可用，本次降级为关键词检索")
        return "KEYWORD_ONLY"

    if configured == "HYBRID":
        # 混合检索需要 OpenSearch（L3 形态），MVP 尚未接入 → 退到 VECTOR
        messages.append("混合检索（OpenSearch）未启用，已降级为纯向量检索（VECTOR）")
        return "VECTOR"

    return "VECTOR"


def _resolve_storage_mode(messages: list[str]) -> str:
    if settings.storage_mode == "MINIO":
        if not tcp_reachable(settings.s3_endpoint, settings.probe_timeout_seconds):
            messages.append("对象存储（MinIO）不可用，已降级为本地文件存储（LOCAL）")
            return "LOCAL"
        # TCP 通了不代表桶就绪/凭据正确，再打一次 HEAD 桶（毫秒级）
        try:
            from app.storage.factory import build_storage

            backend = build_storage("MINIO")
            ok, detail = backend.healthz()  # type: ignore[attr-defined]
            if not ok:
                messages.append(f"对象存储（MinIO）健康检查失败，已降级为本地存储：{detail}")
                return "LOCAL"
            return "MINIO"
        except Exception as exc:
            messages.append(f"对象存储（MinIO）初始化失败，已降级为本地存储：{str(exc)[:120]}")
            return "LOCAL"

        # 本地存储：仅做目录检查，不阻断
    target = Path(settings.local_storage_dir)
    if not target.is_absolute():
        from app.core.config import SERVICE_DIR

        target = SERVICE_DIR / target
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        messages.append(f"本地存储目录不可写（{target}），请检查磁盘与权限")
    return "LOCAL"


def probe_capabilities(force: bool = False) -> CapabilityReport:
    """返回当前可用能力；异常一律降级为 False 并记录原因。"""
    global _cache_value, _cache_at

    ttl = settings.capability_cache_ttl_seconds
    now = time.monotonic()
    if not force and _cache_value is not None and (now - _cache_at) < ttl:
        return _cache_value

    with _cache_lock:
        now = time.monotonic()
        if not force and _cache_value is not None and (now - _cache_at) < ttl:
            return _cache_value

        messages: list[str] = []

        llm_ok = bool(settings.llm_api_key)
        if not llm_ok:
            messages.append("生成模型未配置（KB_LLM_API_KEY 为空），当前只能返回检索证据")

        vlm_ok = llm_ok and settings.llm_supports_vision
        if llm_ok and not vlm_ok:
            if settings.vision_fallback_mode == "off":
                messages.append("未启用图像理解（视觉兜底关闭），截图将仅按 OCR 文本处理")
            else:
                messages.append("统一模型无视觉能力，截图将尝试本地 VLM 兜底")

        embedding_ok = tcp_reachable(settings.embed_base_url, settings.probe_timeout_seconds)

        search_mode = _resolve_search_mode(embedding_ok, messages)
        storage_mode = _resolve_storage_mode(messages)
        queue_mode = settings.queue_mode
        if queue_mode == "QUEUE":
            messages.append("异步队列已启用（queue_mode=QUEUE）")

        internet_ok = bool(settings.internet_enabled)
        if not internet_ok:
            messages.append("受控联网检索未启用，仅使用内部知识")

        report = CapabilityReport(
            llm=llm_ok,
            vlm=vlm_ok,
            embedding=embedding_ok,
            internet=internet_ok,
            search_mode=search_mode,
            storage_mode=storage_mode,
            queue_mode=queue_mode,
            messages=messages,
        )
        _cache_value = report
        _cache_at = now
        return report


def reset_capability_cache() -> None:
    """测试/配置热更新后清空缓存。"""
    global _cache_value, _cache_at
    with _cache_lock:
        _cache_value = None
        _cache_at = 0.0
