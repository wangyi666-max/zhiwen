"""Business-agnostic decision engine API (2.14.0)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_engine_manifest_is_business_agnostic():
    with TestClient(app) as c:
        r = c.get("/api/engine/manifest")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["business_agnostic"] is True
        assert data["no_business_ui_required"] is True
        assert data["version"] == "2.14.0"
        paths = {e["path"] for e in data["endpoints"]}
        assert "/api/engine/decide" in paths and "/api/engine/manifest" in paths
        assert "query" in data["input_schema"]["properties"]
        assert "decision" in data["output_schema"]["properties"]


def test_engine_decide_search_returns_links():
    with TestClient(app) as c:
        r = c.post("/api/engine/decide", json={"query": "西安市第一医院", "role_id": "province"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["decision"] == "search"
        assert data["total"] >= 1
        assert data["results"] and data["links"]
        assert data["engine"]["business_agnostic"] is True
        assert data["trace"]["business_pack_required"] is False
        assert any(item.get("link") for item in data["results"])


def test_engine_decide_refuses_transaction():
    with TestClient(app) as c:
        r = c.post("/api/engine/decide", json={"query": "帮我订一张去北京的机票"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["decision"] == "refuse"
        assert data["reason"] == "out_of_scope"
        assert data["results"] == [] and data["links"] == []
        assert data["trace"]["transaction"]["matched"]


def test_engine_decide_empty_has_recovery():
    with TestClient(app) as c:
        r = c.post("/api/engine/decide", json={"query": "zzzzqqqxyz", "include_web": False})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["decision"] == "empty"
        assert data["results"] == []
        assert "broaden_query" in data["recovery"]


def test_engine_decide_requires_query():
    with TestClient(app) as c:
        r = c.post("/api/engine/decide", json={"query": "   "})
        assert r.status_code == 400


def test_mcp_exposes_decide_tool():
    with TestClient(app) as c:
        info = c.get("/mcp").json()
        assert "zhiwen_decide" in info["tools"]
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "zhiwen_decide", "arguments": {"query": "西安市第一医院"}}})
        assert r.status_code == 200, r.text
        payload = r.json()["result"]["content"][0]["text"]
        assert "西安市第一医院" in payload and "search" in payload
