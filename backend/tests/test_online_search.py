"""Online search providers, LLM helpers and business API connectors."""
from __future__ import annotations

import os

from fastapi.testclient import TestClient

from app import connections, online_search
from app.main import app


def test_public_providers_and_masking(monkeypatch):
    monkeypatch.setenv("ZHIWEN_ONLINE_SEARCH", "0")
    providers = {p["id"]: p for p in online_search.public_providers()}
    assert set(providers) == {"wikipedia", "github", "duckduckgo", "searxng", "tavily", "brave", "serper"}
    assert providers["wikipedia"]["status"] == "ready"
    assert providers["github"]["status"] == "ready"
    assert providers["tavily"]["status"] == "needs_key"
    assert providers["searxng"]["status"] == "needs_base_url"
    online_search.save_provider("tavily", api_key="tvly-secret-123456789", enabled=True)
    pub = {p["id"]: p for p in online_search.public_providers()}["tavily"]
    assert pub["status"] == "ready" and pub["api_key_set"] and "secret" not in pub["api_key_masked"]
    online_search.save_provider("tavily", api_key="__clear__", enabled=False)
    assert {p["id"]: p for p in online_search.public_providers()}["tavily"]["status"] == "needs_key"


def test_online_search_disabled(monkeypatch):
    monkeypatch.setenv("ZHIWEN_ONLINE_SEARCH", "0")
    data = online_search.search_web("西安 人工智能")
    assert data["enabled"] is False and data["results"] == []


def test_online_search_interleaves_and_dedupes(monkeypatch):
    monkeypatch.setenv("ZHIWEN_ONLINE_SEARCH", "1")
    def fake(pid, query, limit, timeout):
        if pid == "wikipedia":
            return ([{"title": "A", "snippet": "a", "link": "https://example.com/a", "source": "Wikipedia"},
                     {"title": "B", "snippet": "b", "link": "https://example.com/b", "source": "Wikipedia"}], "", 10.0)
        return ([{"title": "C", "snippet": "c", "link": "https://example.com/c", "source": "GitHub"},
                 {"title": "A dup", "snippet": "dup", "link": "https://example.com/a", "source": "GitHub"}], "", 20.0)
    monkeypatch.setattr(online_search, "_search_provider", fake)
    data = online_search.search_web("example", providers="wikipedia,github", limit=5)
    assert [r["title"] for r in data["results"]] == ["A", "C", "B"]
    assert data["results"][0]["kind"] == "web" and data["results"][0]["link_type"] == "external"
    assert data["providers"]["wikipedia"]["count"] == 2 and data["providers"]["github"]["count"] == 1 and data["providers"]["github"]["raw_count"] == 2
    hits, meta = online_search.search_web_hits("example", limit=3)
    assert hits and meta["enabled"] is True


def test_online_search_api_and_multi_web_engine(monkeypatch):
    monkeypatch.setenv("ZHIWEN_ONLINE_SEARCH", "1")
    monkeypatch.setattr(online_search, "_search_provider", lambda pid, q, limit, timeout: (
        [{"title": "西安在线结果", "snippet": "来自互联网的西安结果", "link": "https://example.com/online", "source": "Wikipedia"}], "", 5.0))
    with TestClient(app) as c:
        r = c.get("/api/search/online", params={"q": "西安", "providers": "wikipedia", "limit": 3})
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 1 and data["results"][0]["provider"] == "wikipedia"
        m = c.get("/api/search/multi", params={"q": "西安", "engines": "web", "limit": 5})
        assert m.status_code == 200
        md = m.json()
        assert md["results"][0]["kind"] == "web" and "web" in md["results"][0]["matched_engines"]
        assert md["engine_stats"]["web"]["providers"]["wikipedia"]["count"] == 1


def test_business_connection_crud_and_api_engine(monkeypatch):
    saved = connections.save_connection({
        "name": "向南科技车辆接口", "base_url": "https://api.xiangnan.example.com", "path": "/v1/vehicles",
        "auth_type": "bearer", "api_key": "xn-secret-123456789", "description": "向南科技车辆实时状态接口",
        "tags": ["向南科技", "车辆"], "enabled": True,
    })
    assert saved["api_key_set"] and "secret" not in saved["api_key_masked"]
    assert any(x["id"] == saved["id"] for x in connections.public_connections())
    entries = connections.business_entries()
    assert any(e["title"] == "向南科技车辆接口" and e["link"].endswith("/v1/vehicles") for e in entries)
    with TestClient(app) as c:
        r = c.get("/api/search/multi", params={"q": "向南科技", "engines": "api", "limit": 10})
        assert r.status_code == 200
        assert any(x["title"] == "向南科技车辆接口" and x["link_type"] == "external" for x in r.json()["results"])
        ov = c.get("/api/connections/overview")
        assert ov.status_code == 200 and ov.json()["business"]["total"] >= 1
    assert connections.delete_connection(saved["id"]) is True
    assert all(x["id"] != saved["id"] for x in connections.public_connections())


def test_connections_overview_and_provider_update(monkeypatch):
    monkeypatch.setenv("ZHIWEN_ONLINE_SEARCH", "0")
    with TestClient(app) as c:
        ov = c.get("/api/connections/overview")
        assert ov.status_code == 200
        data = ov.json()
        assert len(data["online"]["providers"]) == 7
        assert "llm" in data and "endpoints" in data
        r = c.put("/api/connections/online/wikipedia", json={"enabled": False})
        assert r.status_code == 200
        assert {p["id"]: p for p in r.json()["providers"]}["wikipedia"]["enabled"] is False
        r = c.put("/api/connections/online/wikipedia", json={"enabled": True})
        assert {p["id"]: p for p in r.json()["providers"]}["wikipedia"]["enabled"] is True
        bad = c.put("/api/connections/online/nope", json={"enabled": True})
        assert bad.status_code == 400


class _FakeResp:
    def __init__(self, data, status=200, text=""):
        self._data = data
        self.status_code = status
        self.text = text or str(data)
        self.headers = {"content-type": "application/json"}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._data


class _FakeClient:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url, **kwargs):
        if "wikipedia" in url or "custom.example" in url:
            return _FakeResp({"query": {"search": [{"title": "西安", "snippet": "<b>西安</b> 人工智能"}]}})
        if "github" in url:
            return _FakeResp({"items": [{"full_name": "x/y", "stargazers_count": 5, "language": "Python", "description": "demo", "html_url": "https://github.com/x/y"}]})
        if "duckduckgo" in url:
            return _FakeResp({"AbstractText": "西安简介", "AbstractURL": "https://example.com/xa", "Heading": "西安", "AbstractSource": "Wikipedia", "Results": [], "RelatedTopics": []})
        if "searx" in url:
            return _FakeResp({"results": [{"url": "https://example.com/s", "title": "S", "content": "<b>内容</b>", "engine": "google"}]})
        if "brave" in url:
            return _FakeResp({"web": {"results": [{"url": "https://example.com/b", "title": "B", "description": "brave"}]}})
        return _FakeResp({})

    def post(self, url, **kwargs):
        if "tavily" in url:
            return _FakeResp({"results": [{"url": "https://example.com/t", "title": "T", "content": "tavily"}]})
        if "serper" in url:
            return _FakeResp({"organic": [{"link": "https://example.com/ser", "title": "Ser", "snippet": "serper"}]})
        return _FakeResp({})


def test_provider_parsers_and_test_provider(monkeypatch):
    monkeypatch.setenv("ZHIWEN_ONLINE_SEARCH", "1")
    monkeypatch.setattr(online_search, "_client", lambda timeout: _FakeClient())
    assert online_search._search_wikipedia("西安", 3, 5, "https://custom.example/api")[0]["title"] == "西安"
    assert online_search._search_github("python", 3, 5, "token")[0]["title"] == "x/y"
    assert online_search._search_duckduckgo("西安", 3, 5)[0]["link"] == "https://example.com/xa"
    assert online_search._search_searxng("西安", 3, 5, "https://searx.example")[0]["title"] == "S"
    assert online_search._search_tavily("西安", 3, 5, "key")[0]["title"] == "T"
    assert online_search._search_brave("西安", 3, 5, "key")[0]["title"] == "B"
    assert online_search._search_serper("西安", 3, 5, "key")[0]["title"] == "Ser"
    assert online_search._search_provider("github", "西安市第一医院", 3, 5)[0] == []
    assert online_search.test_provider("wikipedia")["ok"] is True
    monkeypatch.setattr(online_search, "_provider_config", lambda pid: {"base_url": "", "api_key": "", "enabled": True})
    assert online_search._search_provider("tavily", "西安", 3, 5)[1]
    try:
        online_search._search_searxng("西安", 3, 5, "")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    try:
        online_search._search_tavily("西安", 3, 5, "")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_llm_rewrite_and_summarize(monkeypatch):
    monkeypatch.setattr(online_search.llm, "get_llm_settings", lambda: {"available": False})
    assert online_search.rewrite_queries("西安 人工智能") == ["西安 人工智能"]
    assert online_search.summarize_results("q", [{"title": "t", "snippet": "s", "link": "l"}]) == ""
    monkeypatch.setattr(online_search.llm, "get_llm_settings", lambda: {"available": True})
    monkeypatch.setattr(online_search.llm, "chat", lambda *a, **k: '["西安 人工智能", "西安 AI"]')
    assert online_search.rewrite_queries("西安人工智能") == ["西安 人工智能", "西安 AI"]
    monkeypatch.setattr(online_search.llm, "chat", lambda *a, **k: "摘要 [1]")
    assert "摘要" in online_search.summarize_results("q", [{"title": "t", "snippet": "s", "link": "l"}])


def test_business_connection_test_endpoint(monkeypatch):
    saved = connections.save_connection({
        "name": "E2E 测试连接", "base_url": "https://api.example.com", "path": "/v1/health",
        "auth_type": "bearer", "api_key": "test-secret-123456", "enabled": True,
    })
    monkeypatch.setattr(connections.httpx, "Client", lambda *a, **k: _FakeClient())
    res = connections.test_connection(saved["id"])
    assert res["ok"] is True and res["status_code"] == 200
    class _BoomClient(_FakeClient):
        def get(self, url, **kwargs):
            raise RuntimeError("network down")
    monkeypatch.setattr(connections.httpx, "Client", lambda *a, **k: _BoomClient())
    bad = connections.test_connection(saved["id"])
    assert bad["ok"] is False and "network down" in bad["error"]
    assert connections.delete_connection(saved["id"]) is True
