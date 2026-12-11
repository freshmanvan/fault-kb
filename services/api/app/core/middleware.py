"""请求上下文中间件：trace_id 贯穿全链路（方案 9.1 / 13.2）。

- 优先使用客户端传入的 `X-Request-ID`（便于前端/网关串联），否则生成短 uuid；
- 写入 `request.state.trace_id`，错误响应体与日志都用它；
- 回写响应头 `X-Request-ID`，前端可在报错弹窗里带上这个 id。
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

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

        response = await call_next(request)
        response.headers[TRACE_HEADER] = trace_id
        return response
