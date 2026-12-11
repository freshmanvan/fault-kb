"""静态托管（单机同源部署）测试：`/api/*` 优先，其余回退 index.html。"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.core.static_site import mount_static
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture()
def dist() -> Iterator[Path]:
    root = Path(__file__).parent / "_dist_tmp"
    shutil.rmtree(root, ignore_errors=True)
    (root / "assets").mkdir(parents=True, exist_ok=True)
    (root / "index.html").write_text("<html>kb</html>", encoding="utf-8")
    (root / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    yield root
    shutil.rmtree(root, ignore_errors=True)


def test_mount_specific_missing_dir_returns_false() -> None:
    app = FastAPI()
    assert mount_static(app, Path(__file__).parent / "_no_such_dist") is False


def test_static_serves_index_assets_and_spa_fallback(dist: Path) -> None:
    app = FastAPI()

    @app.get("/api/v1/ping")
    def ping() -> dict:
        return {"ok": True}

    assert mount_static(app, dist) is True

    with TestClient(app) as client:
        assert client.get("/api/v1/ping").json() == {"ok": True}, "API 路由必须优先于静态挂载"
        index = client.get("/")
        assert index.status_code == 200 and "kb" in index.text
        asset = client.get("/assets/app.js")
        assert asset.status_code == 200 and "console.log" in asset.text
        deep_link = client.get("/diagnosis/session/123")
        assert deep_link.status_code == 200 and "kb" in deep_link.text, "SPA 深链应回退 index.html"
