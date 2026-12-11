"""统一错误响应（方案 9.1）。

前端 `apps/src/api/client.ts` 取错信息的顺序是：
    data.detail（字符串 / 数组） → data.error.message → data.message
所以这里的响应体同时给出 `code` / `message` / `detail` / `trace_id`，四种读法都能拿到可用文案。
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


def _trace_id(request: Request) -> str:
    trace_id = getattr(request.state, "trace_id", None)
    return trace_id if isinstance(trace_id, str) else ""


def error_body(
    request: Request,
    *,
    code: int,
    message: str,
    detail: Any = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "detail": message if detail is None else detail,
        "trace_id": _trace_id(request),
    }


def register_exception_handlers(app: FastAPI) -> None:
    """注册统一异常处理：HTTPException / 参数校验失败 / 未捕获异常。"""

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail
        message = detail if isinstance(detail, str) else "请求失败"
        if not message:
            message = "请求失败"
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(request, code=exc.status_code, message=message, detail=detail),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        items = [
            {
                "loc": ".".join(str(part) for part in err.get("loc", ())),
                "msg": err.get("msg", ""),
                "type": err.get("type", ""),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_body(
                request,
                code=422,
                message="参数校验失败",
                detail=items,
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error, trace_id=%s", _trace_id(request), exc_info=exc)
        return JSONResponse(
            status_code=500,
            content=error_body(request, code=500, message="服务内部错误，请稍后重试"),
        )
