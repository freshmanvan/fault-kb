"""能力探测用例（I0-5）。"""

from __future__ import annotations

from app.capabilities import probe as probe_module
from app.capabilities.probe import probe_capabilities, reset_capability_cache
from app.core.config import settings
from fastapi.testclient import TestClient


def test_capabilities_contract_shape(client: TestClient) -> None:
    """字段必须与前端 apps/src/api/types.ts 的 Capabilities 完全一致。"""
    resp = client.get("/api/v1/capabilities")
    assert resp.status_code == 200

    body = resp.json()
    assert set(body) == {
        "llm",
        "vlm",
        "embedding",
        "internet",
        "search_mode",
        "storage_mode",
        "queue_mode",
        "messages",
    }
    assert isinstance(body["messages"], list)
    assert body["search_mode"] in {"HYBRID", "VECTOR", "KEYWORD_ONLY"}
    assert body["storage_mode"] in {"LOCAL", "MINIO"}
    assert body["queue_mode"] in {"SYNC", "QUEUE"}


def test_degrades_to_keyword_only_without_embedding(monkeypatch) -> None:
    """向量服务不可达 → search_mode 必须降级为 KEYWORD_ONLY，并给出人话说明。"""
    monkeypatch.setattr(probe_module, "tcp_reachable", lambda url, timeout: False)
    reset_capability_cache()

    report = probe_capabilities(force=True)
    assert report.embedding is False
    assert report.search_mode == "KEYWORD_ONLY"
    assert any("关键词检索" in m for m in report.messages)

    reset_capability_cache()


def test_vector_mode_when_embedding_reachable(monkeypatch) -> None:
    """向量服务可达且 search_mode=AUTO → VECTOR。"""
    monkeypatch.setattr(probe_module, "tcp_reachable", lambda url, timeout: True)
    reset_capability_cache()

    report = probe_capabilities(force=True)
    assert report.embedding is True
    assert report.search_mode == "VECTOR"

    reset_capability_cache()


def test_no_llm_key_reports_degraded(monkeypatch) -> None:
    """未配置模型密钥时 llm=False、vlm=False，并提示只能返回检索证据。"""
    monkeypatch.setattr(settings, "llm_api_key", "")
    reset_capability_cache()

    report = probe_capabilities(force=True)
    assert report.llm is False
    assert report.vlm is False
    assert any("生成模型未配置" in m for m in report.messages)

    reset_capability_cache()


def test_refresh_query_bypasses_cache(client: TestClient) -> None:
    """?refresh=true 应强制重探（这里只验证接口可用且不报错）。"""
    resp = client.get("/api/v1/capabilities?refresh=true")
    assert resp.status_code == 200
    assert "search_mode" in resp.json()
