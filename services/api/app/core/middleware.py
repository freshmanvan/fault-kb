"""请求上下文中间件：trace_id + 来源信息贯穿全链路（方案 9.1 / 13.2 / 11）。

- trace_id：优先用客户端传入的 `X-Request-ID`（便于前端/网关串联），否则生成短 uuid；
  同时写 `request.state.trace_id`（错误体与日志用）和请求上下文（审计用）；
- 客户端 IP：反代场景取 `X-Forwarded-For` 第一跳；
- 回写响应头 `X-Request-ID`，前端报错弹窗可以带上这个 id。
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.context import RequestContext, client_ip_of, reset_context, set_context

TRACE_HEADER = "X-Request-ID"
_MAX_LEN = 64


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming = request.headers.get(TRACE_HEADER, "").strip()
        trace_id = incoming[:_MAX_LEN] if incoming else uuid.uuid4().hex[:16]
        request.state.trace_id = trace_id

        token = set_context(
            RequestContext(
                trace_id=trace_id,
                client_ip=client_ip_of(
                    request.headers.get("X-Forwarded-For"),
                    request.client.host if request.client else None,
                ),
                user_agent=request.headers.get("User-Agent", ""),
                method=request.method,
                path=request.url.path,
            )
        )
        try:
            response = await call_next(request)
        finally:
            reset_context(token)

        response.headers[TRACE_HEADER] = trace_id
        return response
