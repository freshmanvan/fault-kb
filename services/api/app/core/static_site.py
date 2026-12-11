"""前端静态托管（单机同源部署用）。

为什么需要它：目标机器是 Windows 单机，**能少装一个程序就少装一个**。
打开 `KB_SERVE_STATIC=true` 后，uvicorn（8000）同时提供：

- `/api/*`  → 后端接口
- 其余路径 → `apps/dist` 里的前端文件；找不到文件时回退 `index.html`（Vue history 路由）

需要 HTTPS、gzip 之外的更多能力（多站点、证书自动管理）时，再上 Caddy
（`deploy/Caddyfile`），此时把本开关关掉即可。
"""

from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

INDEX = "index.html"


class SPAStaticFiles(StaticFiles):
    """静态文件 + SPA 回退：未命中的路径返回 index.html 而不是 404。"""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except Exception:
            index = Path(self.directory) / INDEX  # type: ignore[arg-type]
            if index.exists():
                return FileResponse(index)
            return Response(
                "前端产物不存在：请先 npm --prefix apps run build，或关闭 KB_SERVE_STATIC",
                status_code=404,
                media_type="text/plain; charset=utf-8",
            )


def mount_static(app: FastAPI, root: Path) -> bool:
    """把前端产物挂到 `/`（必须在 API 路由注册之后调用）。返回是否真的挂载。"""
    if not root.exists() or not (root / INDEX).exists():
        return False
    mimetypes.add_type("application/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    app.mount("/", SPAStaticFiles(directory=str(root), html=True), name="spa")
    return True
