"""Plugin platform, generic submodules, and CSV/JSON data ingestion."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app import engine, evaluation, pack as pack_mod
from app.main import app


def test_plugin_registry_has_builtin_and_directory_plugin():
    with TestClient(app) as c:
        r = c.get("/api/plugins")
        assert r.status_code == 200
        plugins = {p["id"]: p for p in r.json()}
    expected = {
        "plugin-transport", "plugin-retail", "plugin-maintenance", "plugin-gov",
        "plugin-energy", "plugin-healthcare", "plugin-education", "plugin-tourism",
        "plugin-agriculture", "plugin-logistics", "plugin-community", "plugin-restaurant", "plugin-ecommerce",
    }
    assert expected <= set(plugins)
    assert len(plugins) >= 13
    assert plugins["plugin-energy"]["source"] == "directory"
    assert plugins["plugin-energy"]["pack_id"] == "pack-energy"
    assert plugins["plugin-energy"]["pack_exists"] is True
    assert any(s["id"] == "park" for s in plugins["plugin-energy"]["submodules"])
    assert plugins["plugin-transport"]["source"] == "builtin"


def test_plugin_schema_and_reload():
    with TestClient(app) as c:
        schema = c.get("/api/plugins/schema")
        assert schema.status_code == 200
        data = schema.json()
        assert "schema" in data and "fields" in data and "endpoints" in data
        assert data["schema"]["id"] == "plugin-example"
        reloaded = c.post("/api/plugins/reload")
        assert reloaded.status_code == 200
        assert reloaded.json()["errors"] == []
        assert any(p["id"] == "plugin-energy" for p in reloaded.json()["plugins"])


def test_energy_plugin_benchmark_and_features():
    r = evaluation.run_eval(mode="local", pack_id="pack-energy")
    assert r["total"] == 9 and r["passed"] == 9
    assert r["accuracy"] == 100.0 and r["routing_accuracy"] == 100.0

    ent = engine.ask("西安高新能源园", role_id="all", pack_id="pack-energy", persist=False)
    assert ent["result_type"] == "search"
    assert any(b["result_type"] == "entity" and "西安高新能源园" in b["title"] for b in ent["trace"]["blocks"])

    api = engine.ask("西安高新能源园现在负荷如何？", role_id="all", pack_id="pack-energy", persist=False)
    assert api["status"] == "ok" and api["path"] == "api" and api["result_type"] == "api"
    assert any(r[0] == "当前负荷(kWh)" for r in api["rows"])

    faq = engine.ask("什么是清洁能源占比？", role_id="all", pack_id="pack-energy", persist=False)
    assert faq["status"] == "ok" and faq["path"] == "faq"

    role = engine.ask("2026年各园区的总能耗", role_id="park1", pack_id="pack-energy", persist=False)
    assert role["status"] == "ok" and role["row_count"] == 1
    assert role["rows"][0][0] == "西安高新能源园"
    assert "p.park_name = '西安高新能源园'" in role["sql"]


def test_generic_submodule_registry_and_detail():
    with TestClient(app) as c:
        subs = c.get("/api/submodules?pack_id=pack-energy")
        assert subs.status_code == 200
        park = next(s for s in subs.json() if s["id"] == "park")
        assert park["type"] == "entity" and park["entity_type"] == "园区"

        entities = c.get("/api/submodules/park/entities?pack_id=pack-energy")
        assert entities.status_code == 200
        assert any(e["id"] == "P01" and e["label"] == "西安高新能源园" for e in entities.json())

        detail = c.get("/api/submodules/park/P01?pack_id=pack-energy")
        assert detail.status_code == 200
        data = detail.json()
        assert data["entity"]["label"] == "西安高新能源园"
        assert any(f["label"] == "区域" and f["value"] == "西安" for f in data["entity"]["fields"])
        assert data["related"] and data["related"][0]["label"] == "月度能耗记录"
        assert len(data["related"][0]["rows"]) >= 1

        missing = c.get("/api/submodules/park/NOPE?pack_id=pack-energy")
        assert missing.status_code == 404


def _declarative_payload(plugin_id: str = "plugin-test-api", pack_id: str = "pack-test-api"):
    return {
        "plugin": {
            "id": plugin_id, "name": "测试声明式插件", "version": "1.0.0", "kind": "business-pack",
            "description": "API 安装测试", "submodules": [
                {"id": "city", "name": "城市档案", "type": "entity", "entity_type": "城市", "route": "/sub/city/{id}"}
            ],
        },
        "pack": {
            "id": pack_id, "name": "测试业务包", "version": "1.0.0", "description": "测试", "datasource_id": "ds-test-api",
            "metrics": [{"name": "金额合计", "aliases": ["金额合计", "金额"], "expression": "SUM(t.amount)", "base_table": "fact_test", "format": "number", "unit": "元"}],
            "dimensions": [{"name": "城市", "aliases": ["城市"], "column_ref": "t.city", "kind": "entity", "values": ["西安", "宝鸡"]}],
            "routing": {
                "base_aliases": {"fact_test": "t"}, "default_metric": "金额合计",
                "entities": [{"name": "城市", "table": "fact_test", "id_column": "city", "label_column": "city", "param_key": "city", "search_columns": ["city"], "filter_column_ref": "t.city", "detail_route": "/sub/city/{id}", "display_columns": [{"column": "amount", "label": "金额"}]}],
            },
            "roles": [{"id": "all", "name": "全部", "row_rules": [], "col_rules": []}],
        },
        "seed": {
            "datasource": {"id": "ds-test-api", "name": "测试数据源", "file": "plugin-test-api.db"},
            "tables": [{"name": "fact_test", "csv": "city,amount\n西安,100\n宝鸡,200"}],
        },
    }


def test_plugin_install_enable_disable_delete():
    with TestClient(app) as c:
        payload = _declarative_payload()
        r = c.post("/api/plugins/install", json=payload)
        assert r.status_code == 200, r.text
        assert r.json()["plugin"]["id"] == "plugin-test-api"
        assert r.json()["plugin"]["source"] == "api"

        ask = c.post("/api/ask", json={"question": "金额合计是多少", "role_id": "all", "pack_id": "pack-test-api"})
        assert ask.status_code == 200 and ask.json()["status"] == "ok"

        subs = c.get("/api/submodules?pack_id=pack-test-api")
        assert subs.status_code == 200 and any(s["id"] == "city" for s in subs.json())
        detail = c.get("/api/submodules/city/西安?pack_id=pack-test-api")
        assert detail.status_code == 200 and detail.json()["entity"]["label"] == "西安"

        assert c.post("/api/plugins/plugin-test-api/disable").status_code == 200
        assert c.get("/api/plugins/plugin-test-api").json()["enabled"] is False
        assert "pack-test-api" not in {p["id"] for p in c.get("/api/packs").json()}
        assert c.post("/api/plugins/plugin-test-api/enable").status_code == 200
        assert c.get("/api/plugins/plugin-test-api").json()["enabled"] is True
        assert "pack-test-api" in {p["id"] for p in c.get("/api/packs").json()}

        assert c.delete("/api/plugins/plugin-test-api").status_code == 200
        assert c.get("/api/plugins/plugin-test-api").status_code == 404
        assert c.get("/api/packs/pack-test-api/export").status_code == 404


def test_plugin_install_validation_and_builtin_protection():
    with TestClient(app) as c:
        bad = c.post("/api/plugins/install", json={"plugin": {"id": "Bad ID", "name": ""}, "pack": {}})
        assert bad.status_code == 400
        assert c.delete("/api/plugins/plugin-transport").status_code == 400
        assert c.get("/api/plugins/no-such-plugin").status_code == 404


def test_ingest_csv_generates_working_pack():
    csv = "region,amount,order_date\n西安,100,2026-01-05\n宝鸡,200,2026-01-06\n西安,150,2026-02-07\n"
    with TestClient(app) as c:
        r = c.post("/api/datasources/ingest", json={"name": "测试上传数据", "content": csv, "format": "csv", "activate": False})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["pack_id"].startswith("pack-upload-")
        assert data["row_count"] == 3
        assert any(m["name"] == "amount合计" for m in data["pack"]["metrics"])
        assert any(d["name"] == "region" for d in data["pack"]["dimensions"])
        assert data["pack"]["routing"]["submodules"]

        pid = data["pack_id"]
        for q in ("按region统计记录数", "amount合计是多少", "2026年各region的amount合计"):
            ask = c.post("/api/ask", json={"question": q, "role_id": "all", "pack_id": pid})
            assert ask.status_code == 200 and ask.json()["status"] == "ok", (q, ask.text[:200])

        bad = c.post("/api/datasources/ingest", json={"name": "空数据", "content": "", "format": "csv"})
        assert bad.status_code == 400


def test_ingest_json_generates_pack():
    payload = [{"city": "西安", "sales": 120}, {"city": "宝鸡", "sales": 80}, {"city": "西安", "sales": 60}]
    with TestClient(app) as c:
        r = c.post("/api/datasources/ingest", json={"name": "JSON 上传数据", "content": __import__("json").dumps(payload, ensure_ascii=False), "format": "json"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["row_count"] == 3
        assert any(m["name"] == "sales合计" for m in data["pack"]["metrics"])
        ask = c.post("/api/ask", json={"question": "sales合计是多少", "role_id": "all", "pack_id": data["pack_id"]})
        assert ask.status_code == 200 and ask.json()["status"] == "ok"


def test_tenant_clones_directory_plugin_pack():
    with TestClient(app) as c:
        h = {"X-Tenant-Id": "acme_energy"}
        packs = c.get("/api/packs", headers=h).json()
        ids = {p["id"] for p in packs}
        assert "t-acme_energy-pack-energy" in ids
        ask = c.post("/api/ask", json={"question": "2026年各园区的总能耗", "role_id": "all", "pack_id": "pack-energy"}, headers=h)
        assert ask.status_code == 200 and ask.json()["status"] == "ok"


DIRECTORY_PACKS = [
    "pack-energy", "pack-healthcare", "pack-education", "pack-tourism", "pack-agriculture",
    "pack-logistics", "pack-community", "pack-restaurant", "pack-ecommerce",
]


def test_scenario_gallery_lists_all_scenarios():
    with TestClient(app) as c:
        r = c.get("/api/scenarios")
        assert r.status_code == 200
        scenarios = r.json()
        caps = c.get("/api/engine/capabilities").json()
    assert len(scenarios) == 13
    assert caps["scenario_count"] == 13
    assert len(caps["scenarios"]) == 13
    by_id = {s["id"]: s for s in scenarios}
    assert set(DIRECTORY_PACKS) <= set(by_id)
    for pid in DIRECTORY_PACKS:
        s = by_id[pid]
        assert s["source"] == "directory"
        assert s["metrics"] >= 8 and s["dimensions"] >= 4
        assert s["submodules"] and s["benchmark_total"] == 9
        assert s["category"] and s["home_examples"]
    assert by_id["pack-energy"]["category"] == "能源园区"
    assert by_id["pack-healthcare"]["category"] == "医疗健康"
    assert by_id["pack-ecommerce"]["category"] == "直播电商"


def test_all_directory_plugins_benchmark_api_faq_and_submodule():
    with TestClient(app) as c:
        for pid in DIRECTORY_PACKS:
            r = evaluation.run_eval(mode="local", pack_id=pid)
            assert r["total"] == 9 and r["passed"] == 9, (pid, r["details"])
            assert r["accuracy"] == 100.0 and r["routing_accuracy"] == 100.0
            cases = c.get(f"/api/eval/cases?pack_id={pid}").json()
            api_q = next(x["question"] for x in cases if x["expected_path"] == "api")
            faq_q = next(x["question"] for x in cases if x["expected_path"] == "faq")
            api = c.post("/api/ask", json={"question": api_q, "role_id": "all", "pack_id": pid})
            assert api.status_code == 200 and api.json()["status"] == "ok" and api.json()["path"] == "api", (pid, api_q, api.text[:200])
            faq = c.post("/api/ask", json={"question": faq_q, "role_id": "all", "pack_id": pid})
            assert faq.status_code == 200 and faq.json()["status"] == "ok" and faq.json()["path"] == "faq", (pid, faq_q, faq.text[:200])
            subs = c.get(f"/api/submodules?pack_id={pid}").json()
            assert subs, pid
            sub = subs[0]
            entities = c.get(f"/api/submodules/{sub['id']}/entities?pack_id={pid}").json()
            assert entities, (pid, sub["id"])
            detail = c.get(f"/api/submodules/{sub['id']}/{entities[0]['id']}?pack_id={pid}")
            assert detail.status_code == 200 and detail.json()["entity"]["label"], (pid, sub["id"], detail.text[:200])

def test_education_grade_dimension_not_parsed_as_year():
    msg = engine.ask("2026年各年级的学生人次", role_id="all", pack_id="pack-education", persist=False)
    assert msg["status"] == "ok" and msg["row_count"] == 6
    assert "GROUP BY 1" in msg["sql"] and "c.grade" in msg["sql"]
