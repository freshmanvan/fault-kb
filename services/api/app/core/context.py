"""请求上下文（trace_id / 客户端 IP / UA）——用 contextvar 贯穿，避免逐层传参。

为什么需要：审计、日志、错误体都要 trace_id 和来源 IP。
用 `contextvar` 让 `audit()` 之类的工具函数**不用**把 `Request` 一路传下去，
路由里就只写业务，横切信息自动带上。

注意：`BaseHTTPMiddleware` 的 async 上下文里 set/reset 是安全的（每个请求一个 task）。
"""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass, replace

_MAX_UA = 255
_MAX_IP = 64


@dataclass(frozen=True, slots=True)
class RequestContext:
    trace_id: str = ""
    client_ip: str = ""
    user_agent: str = ""
    method: str = ""
    path: str = ""


_EMPTY = RequestContext()
_current: ContextVar[RequestContext] = ContextVar("kb_request_context", default=_EMPTY)


def set_context(ctx: RequestContext) -> Token[RequestContext]:
    return _current.set(
        replace(
            ctx,
            client_ip=ctx.client_ip[:_MAX_IP],
            user_agent=ctx.user_agent[:_MAX_UA],
        )
    )


def reset_context(token: Token[RequestContext]) -> None:
    _current.reset(token)


def get_context() -> RequestContext:
    return _current.get()


def client_ip_of(headers_forwarded_for: str | None, direct_host: str | None) -> str:
    """优先取反代链的第一跳（Caddy/Nginx），否则用直连地址。"""
    if headers_forwarded_for:
        first = headers_forwarded_for.split(",")[0].strip()
        if first:
            return first
    return direct_host or ""
