"""Pluggable retrieval engines and multi-engine fusion."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_list_engines():
    with TestClient(app) as c:
        r = c.get("/api/search/engines")
        assert r.status_code == 200
        engines = {e["id"]: e for e in r.json()}
    assert set(engines) == {"keyword", "semantic", "metric", "entity", "knowledge", "api", "module", "external", "web"}
    assert all(e["status"] == "ready" for k, e in engines.items() if k != "web")
    assert engines["web"]["status"] == "offline" and engines["web"]["entries"] == 0
    assert engines["keyword"]["entries"] > 4000
    assert engines["semantic"]["entries"] == engines["keyword"]["entries"]
    assert engines["entity"]["entries"] >= 3800
    assert engines["external"]["entries"] >= 30
    assert engines["metric"]["entries"] >= 280


def test_multi_engine_entity_fusion():
    with TestClient(app) as c:
        r = c.get("/api/search/multi", params={"q": "西安市第一医院", "engines": "keyword,semantic"})
        assert r.status_code == 200
        data = r.json()
    assert data["engines"] == ["keyword", "semantic"]
    assert data["total"] >= 1
    top = data["results"][0]
    assert top["kind"] == "entity" and top["title"] == "西安市第一医院"
    assert top["link"] == "/#/sub/hospital/H01"
    assert "keyword" in top["matched_engines"] and "semantic" in top["matched_engines"]
    assert top["engine_scores"]["keyword"] > 0 and top["engine_scores"]["semantic"] > 0
    assert data["engine_stats"]["keyword"]["matched"] >= 1


def test_multi_engine_metric_dynamic_question():
    with TestClient(app) as c:
        r = c.get("/api/search/multi", params={"q": "2026年各年级的平均分", "engines": "metric,semantic"})
        assert r.status_code == 200
        data = r.json()
    metric = next(x for x in data["results"] if x["kind"] == "metric" and x["title"] == "平均分")
    assert metric["pack_id"] == "pack-education"
    assert metric["question"] == "2026年各年级的平均分"
    assert metric["link"] == "/#/chat"


def test_multi_engine_knowledge_and_external():
    with TestClient(app) as c:
        knowledge = c.get("/api/search/multi", params={"q": "药占比", "engines": "knowledge"})
        assert knowledge.status_code == 200
        kinds = {x["kind"] for x in knowledge.json()["results"]}
        assert {"knowledge", "faq"} <= kinds
        external = c.get("/api/search/multi", params={"q": "外部", "engines": "external"})
        assert external.status_code == 200
        items = external.json()["results"]
        assert len(items) >= 30
        assert all(x["kind"] == "external" and x["link"].startswith("https://") for x in items)


def test_multi_engine_role_filter_and_validation():
    with TestClient(app) as c:
        r = c.get("/api/search/multi", params={"q": "医院", "engines": "entity", "role_id": "hospital1", "limit": 100})
        assert r.status_code == 200
        titles = [x["title"] for x in r.json()["results"] if x["kind"] == "entity"]
        assert "西安市第一医院" in titles
        assert "宝鸡市中心医院" not in titles
        bad = c.get("/api/search/multi", params={"q": "医院", "engines": "no-such-engine"})
        assert bad.status_code == 400
        empty = c.get("/api/search/multi", params={"q": ""})
        assert empty.status_code == 200 and empty.json()["total"] == 0


def test_capabilities_lists_search_engines():
    with TestClient(app) as c:
        r = c.get("/api/engine/capabilities")
        assert r.status_code == 200
        engines = r.json().get("search_engines") or []
        assert len(engines) == 9
        assert any(e["id"] == "semantic" for e in engines)
