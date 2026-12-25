"""Universal catalog and search index across all business scenarios."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_catalog_overview_and_kinds():
    with TestClient(app) as c:
        r = c.get("/api/catalog")
        assert r.status_code == 200
        data = r.json()
    stats = data["stats"]
    assert stats["scenarios"] == 13
    assert stats["total_entries"] > 1000
    assert stats["metrics"] >= 131
    assert stats["external"] >= 10
    kinds = {k["id"]: k["count"] for k in data["kinds"]}
    for kind in ("scenario", "metric", "entity", "knowledge", "faq", "api", "module", "submodule", "external"):
        assert kinds.get(kind, 0) > 0
    assert len(data["hot_queries"]) >= 6
    assert any("各年级" in q for q in data["hot_queries"])
    assert len(data["external_sources"]) >= 10
    assert all(e["link"].startswith("https://") for e in data["external_sources"])


def test_universal_search_entity_link():
    with TestClient(app) as c:
        r = c.get("/api/search/universal", params={"q": "西安市第一医院"})
        assert r.status_code == 200
        data = r.json()
    assert data["total"] >= 1
    top = data["results"][0]
    assert top["kind"] == "entity"
    assert top["pack_id"] == "pack-healthcare"
    assert top["link"] == "/#/sub/hospital/H01"
    assert top["action"] == "open"
    assert top["scenario"]


def test_universal_search_metric_question_and_education_grade():
    with TestClient(app) as c:
        r = c.get("/api/search/universal", params={"q": "2026年各年级的平均分"})
        assert r.status_code == 200
        data = r.json()
    assert data["total"] >= 1
    metric = next(x for x in data["results"] if x["kind"] == "metric" and x["title"] == "平均分")
    assert metric["pack_id"] == "pack-education"
    assert metric["question"] == "2026年各年级的平均分"
    assert metric["link"] == "/#/chat"
    assert metric["action"] == "ask"


def test_universal_search_knowledge_and_external():
    with TestClient(app) as c:
        r = c.get("/api/search/universal", params={"q": "药占比"})
        assert r.status_code == 200
        kinds = {x["kind"] for x in r.json()["results"]}
        assert {"metric", "knowledge", "faq"} <= kinds
        ext = c.get("/api/search/universal", params={"q": "外部", "kind": "external"})
        assert ext.status_code == 200
        items = ext.json()["results"]
        assert len(items) >= 10
        assert all(x["kind"] == "external" and x["link"].startswith("https://") for x in items)


def test_universal_search_filter_and_suggest():
    with TestClient(app) as c:
        r = c.get("/api/search/universal", params={"q": "华山"})
        assert r.status_code == 200
        titles = [x["title"] for x in r.json()["results"]]
        assert "华山风景名胜区" in titles
        filtered = c.get("/api/search/universal", params={"q": "2026年各门店的营业额", "kind": "example"})
        assert filtered.status_code == 200
        assert all(x["kind"] == "example" for x in filtered.json()["results"])
        sug = c.get("/api/search/suggest", params={"q": "西安"})
        assert sug.status_code == 200
        assert len(sug.json()["suggestions"]) >= 1
        assert all("text" in s and "link" in s for s in sug.json()["suggestions"])


def test_catalog_entries_and_reindex_and_capabilities():
    with TestClient(app) as c:
        entries = c.get("/api/catalog/entries", params={"kind": "scenario", "limit": 50})
        assert entries.status_code == 200
        assert entries.json()["total"] == 13
        assert all(e["kind"] == "scenario" for e in entries.json()["entries"])
        reindex = c.post("/api/catalog/reindex")
        assert reindex.status_code == 200
        assert reindex.json()["ok"] is True
        assert reindex.json()["stats"]["scenarios"] == 13
        caps = c.get("/api/engine/capabilities")
        assert caps.status_code == 200
        data = caps.json()
        assert data["catalog"]["total_entries"] > 1000
        assert any(s["route"] == "/search" for s in data["systems"])


def test_catalog_role_filter_on_entity_values():
    with TestClient(app) as c:
        r = c.get("/api/search/universal", params={"q": "医院", "role_id": "hospital1", "limit": 100})
        assert r.status_code == 200
        entity_titles = [x["title"] for x in r.json()["results"] if x["kind"] == "entity"]
    assert "西安市第一医院" in entity_titles
    assert "宝鸡市中心医院" not in entity_titles


def test_catalog_invalidates_when_plugin_disabled():
    with TestClient(app) as c:
        try:
            disabled = c.post("/api/plugins/plugin-energy/disable")
            assert disabled.status_code == 200
            r = c.get("/api/search/universal", params={"q": "总能耗", "limit": 50})
            assert r.status_code == 200
            assert all(x["pack_id"] != "pack-energy" for x in r.json()["results"])
        finally:
            enabled = c.post("/api/plugins/plugin-energy/enable")
            assert enabled.status_code == 200
        r = c.get("/api/search/universal", params={"q": "总能耗", "limit": 50})
        assert any(x["pack_id"] == "pack-energy" for x in r.json()["results"])


def test_universal_search_empty_query():
    with TestClient(app) as c:
        r = c.get("/api/search/universal", params={"q": ""})
        assert r.status_code == 200
        data = r.json()
        assert data["total"] == 0 and data["results"] == []
