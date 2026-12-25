"""Built-in business packs beyond transport/retail: manufacturing maintenance and 12345 hotline."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app import engine, evaluation, pack as pack_mod
from app.main import app


def test_four_builtin_packs_seeded():
    with TestClient(app) as c:
        packs = {p["id"]: p for p in c.get("/api/packs").json()}
    assert {"pack-demo", "pack-retail", "pack-maintenance", "pack-gov"} <= set(packs)
    assert packs["pack-maintenance"]["metric_count"] >= 12
    assert packs["pack-gov"]["metric_count"] >= 12
    assert packs["pack-maintenance"]["api_count"] >= 2
    assert packs["pack-gov"]["api_count"] >= 2


def test_maintenance_benchmark_100():
    r = evaluation.run_eval(mode="local", pack_id="pack-maintenance")
    assert r["total"] == 15 and r["passed"] == 15
    assert r["accuracy"] == 100.0 and r["routing_accuracy"] == 100.0


def test_gov_benchmark_100():
    r = evaluation.run_eval(mode="local", pack_id="pack-gov")
    assert r["total"] == 16 and r["passed"] == 16
    assert r["accuracy"] == 100.0 and r["routing_accuracy"] == 100.0


def test_maintenance_pack_features():
    ent = engine.ask("冲压机A", role_id="all", pack_id="pack-maintenance", persist=False)
    assert ent["result_type"] == "search"
    assert any(b["result_type"] == "entity" and "冲压机A" in b["title"] for b in ent["trace"]["blocks"])

    api = engine.ask("冲压机A现在状态如何？", role_id="all", pack_id="pack-maintenance", persist=False)
    assert api["status"] == "ok" and api["path"] == "api" and api["result_type"] == "api"
    assert any(r[0] == "运行状态" for r in api["rows"])

    faq = engine.ask("什么是维修完成率？", role_id="all", pack_id="pack-maintenance", persist=False)
    assert faq["status"] == "ok" and faq["path"] == "faq"

    role = engine.ask("2026年各车间的维修费用", role_id="workshop1", pack_id="pack-maintenance", persist=False)
    assert role["status"] == "ok" and role["row_count"] == 1
    assert role["rows"][0][0] == "一号车间"
    assert "w.workshop_name = '一号车间'" in role["sql"]

    why = engine.ask("为什么2026年维修费用下降？", role_id="all", pack_id="pack-maintenance", persist=False)
    assert why["status"] == "ok" and why["path"] == "analysis"

    first = engine.ask("冲压机A", role_id="all", pack_id="pack-maintenance", persist=True)
    second = engine.ask("它2026年的维修费用", session_id=first["session_id"], role_id="all", pack_id="pack-maintenance", persist=True)
    assert second["status"] == "ok" and second["path"] == "metric"
    assert "d.device_name = '冲压机A'" in second["sql"]

    multi = engine.ask("查一下冲压机A现在状态如何，顺便看看它今年的维修费用", role_id="all", pack_id="pack-maintenance", persist=False)
    assert multi["status"] == "ok" and multi["path"] == "multi"


def test_gov_pack_features():
    ent = engine.ask("雁塔区", role_id="all", pack_id="pack-gov", persist=False)
    assert ent["result_type"] == "search"
    assert any(b["result_type"] == "entity" and "雁塔区" in b["title"] for b in ent["trace"]["blocks"])

    api = engine.ask("查一下工单 T20260001 的进度", role_id="all", pack_id="pack-gov", persist=False)
    assert api["status"] == "ok" and api["path"] == "api" and api["result_type"] == "api"
    assert any(r[0] == "办理状态" for r in api["rows"])

    faq = engine.ask("什么是按时办结率？", role_id="all", pack_id="pack-gov", persist=False)
    assert faq["status"] == "ok" and faq["path"] == "faq"

    role = engine.ask("2026年各区县的工单数", role_id="yanta", pack_id="pack-gov", persist=False)
    assert role["status"] == "ok" and role["row_count"] == 1
    assert role["rows"][0][0] == "雁塔区"
    assert "d.district_name = '雁塔区'" in role["sql"]

    why = engine.ask("为什么2026年工单数变化？", role_id="all", pack_id="pack-gov", persist=False)
    assert why["status"] == "ok" and why["path"] == "analysis"

    first = engine.ask("雁塔区", role_id="all", pack_id="pack-gov", persist=True)
    second = engine.ask("它2026年的工单数", session_id=first["session_id"], role_id="all", pack_id="pack-gov", persist=True)
    assert second["status"] == "ok" and second["path"] == "metric"
    assert "d.district_name = '雁塔区'" in second["sql"]

    multi = engine.ask("查一下工单 T20260001 的进度，顺便看看雁塔区今年的工单数", role_id="all", pack_id="pack-gov", persist=False)
    assert multi["status"] == "ok" and multi["path"] == "multi"


def test_new_packs_cross_channel_suggestion():
    m1 = engine.ask("什么是维修完成率？", role_id="province", pack_id="pack-demo", force="search", persist=False)
    assert m1["result_type"] == "search"
    assert any(b["kind"] == "pack" and b["trace"]["pack"]["id"] == "pack-maintenance" for b in m1["blocks"])
    m2 = engine.ask("什么是按时办结率？", role_id="province", pack_id="pack-demo", force="search", persist=False)
    assert any(b["kind"] == "pack" and b["trace"]["pack"]["id"] == "pack-gov" for b in m2["blocks"])


def test_search_eval_includes_new_packs():
    r = evaluation.run_search_eval()
    assert r["total"] >= 16 and r["passed"] == r["total"] and r["accuracy"] == 100.0
    questions = {d["question"] for d in r["details"]}
    assert "2026年各车间的维修费用" in questions and "2026年各区县的工单数" in questions


def test_tenant_clones_all_builtin_packs():
    with TestClient(app) as c:
        h = {"X-Tenant-Id": "acme_packs"}
        packs = c.get("/api/packs", headers=h).json()
        ids = {p["id"] for p in packs}
        assert {"t-acme_packs-pack-demo", "t-acme_packs-pack-retail", "t-acme_packs-pack-maintenance", "t-acme_packs-pack-gov"} <= ids
        assert all(p["tenant_id"] == "acme_packs" for p in packs)
        active = c.get("/api/packs/active", headers=h).json()
        assert active["id"] == "t-acme_packs-pack-demo"
        ask = c.post("/api/ask", json={"question": "2026年各车间的维修费用", "role_id": "all", "pack_id": "pack-maintenance"}, headers=h)
        assert ask.status_code == 200 and ask.json()["status"] == "ok"
