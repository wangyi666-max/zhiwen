import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["active_pack"]["name"]
    assert data["version"] == "2.12.0"
    assert data["online_search"]["providers_total"] == 7
    assert data["online_search"]["providers_ready"] >= 3


def test_security_headers(client):
    r = client.get("/api/health")
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert "camera=()" in r.headers.get("permissions-policy", "")
    assert r.headers.get("x-request-id")


def test_gzip_large_response(client):
    r = client.get("/api/catalog", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers.get("content-encoding") == "gzip"


def test_cors_default_wildcard(client):
    r = client.get("/api/health", headers={"Origin": "https://example.com"})
    assert r.headers.get("access-control-allow-origin") == "*"


def test_engine_capabilities(client):
    r = client.get("/api/engine/capabilities")
    assert r.status_code == 200
    data = r.json()
    groups = {g["group"]: g["items"] for g in data["capabilities"]}
    assert "理解与对话" in groups and "搜索与检索" in groups
    assert any(i["name"] == "综合搜索" for i in groups["搜索与检索"])
    assert any(i["name"] == "归因分析" for i in groups["理解与对话"])
    assert data["pack"]["metrics"] >= 10 and data["pack"]["entities"] >= 1
    assert len(data["packs"]) >= 2
    assert any(s["name"] == "智能搜索工作台" for s in data["systems"])
    assert any(m["name"] == "业务配置包" for m in data["integration_modes"])


def test_ask_and_session_flow(client):
    r = client.post("/api/ask", json={"question": "2026年各市的报警总数", "role_id": "province"})
    assert r.status_code == 200
    msg = r.json()
    assert msg["status"] == "ok" and msg["row_count"] == 10
    sid = msg["session_id"]
    r2 = client.get(f"/api/sessions/{sid}")
    assert r2.status_code == 200
    assert len(r2.json()["messages"]) == 1
    r3 = client.post("/api/ask", json={"question": "那按月看呢", "session_id": sid, "role_id": "province"})
    assert r3.json()["trace"]["plan"]["followup"] is True
    assert client.get("/api/sessions").json()


def test_feedback_and_export(client):
    msg = client.post("/api/ask", json={"question": "2026年各报警类型的占比", "role_id": "province"}).json()
    r = client.post(f"/api/messages/{msg['id']}/feedback", json={"rating": 1, "comment": "不错"})
    assert r.status_code == 200 and r.json()["ok"]
    csv_resp = client.get(f"/api/messages/{msg['id']}/export")
    assert csv_resp.status_code == 200
    assert "报警类型" in csv_resp.text


def test_sql_run_guard(client):
    bad = client.post("/api/sql/run", json={"sql": "DELETE FROM fact_alarm"})
    assert bad.status_code == 400
    good = client.post("/api/sql/run", json={"sql": "SELECT COUNT(*) AS c FROM dim_vehicle"})
    assert good.status_code == 200
    assert good.json()["rows"][0][0] == 1500


def test_pack_export_validate_import(client):
    packs = client.get("/api/packs").json()
    assert packs and packs[0]["is_active"]
    active = client.get("/api/packs/active").json()
    assert active["metrics"] and active["dimensions"] and active["apis"]
    pid = active["id"]
    v = client.post(f"/api/packs/{pid}/validate").json()
    assert v["ok"] is True
    # invalid pack rejected
    bad = client.post("/api/packs/import", json={"pack": {"name": "坏配置", "metrics": [], "dimensions": []}})
    assert bad.status_code == 400
    # valid minimal pack
    minimal = {
        "name": "最小测试包", "version": "0.1.0", "datasource_id": active["datasource_id"],
        "metrics": [{"name": "车辆数", "aliases": ["车辆数"], "expression": "COUNT(DISTINCT m.vehicle_id)", "base_table": "fact_vehicle_monthly", "format": "integer", "unit": "辆"}],
        "dimensions": [{"name": "地市", "aliases": ["地市"], "column_ref": "r.region_name", "values": ["西安市"], "value_aliases": {}}],
        "joins": active["joins"],
        "routing": {"base_aliases": {"fact_vehicle_monthly": "m"}, "time_columns": {"fact_vehicle_monthly": {"column": "m.stat_month", "type": "month"}}},
    }
    imp = client.post("/api/packs/import", json={"pack": minimal, "activate": False})
    assert imp.status_code == 200, imp.text
    new_id = imp.json()["pack_id"]
    # switch back to demo pack
    client.post(f"/api/packs/{pid}/activate")
    assert client.get("/api/health").json()["active_pack"]["id"] == pid


def test_metric_crud(client):
    pid = client.get("/api/packs/active").json()["id"]
    body = {"name": "测试指标", "aliases": ["测试指标"], "description": "d", "expression": "COUNT(a.alarm_id)", "base_table": "fact_alarm", "format": "integer", "unit": "起", "sort_no": 99}
    r = client.post(f"/api/packs/{pid}/metrics", json=body)
    assert r.status_code == 200
    mid = r.json()["id"]
    body["description"] = "updated"
    assert client.put(f"/api/metrics/{mid}", json=body).status_code == 200
    assert client.delete(f"/api/metrics/{mid}").status_code == 200


def test_routing_and_schema(client):
    pid = client.get("/api/packs/active").json()["id"]
    routing = client.get(f"/api/packs/{pid}/routing").json()
    assert "thresholds" in routing
    r = client.put(f"/api/packs/{pid}/routing", json={"config": routing})
    assert r.status_code == 200
    schema = client.get(f"/api/packs/{pid}/schema").json()
    names = [t["table_name"] for t in schema["tables"]]
    assert "fact_alarm" in names and "dim_enterprise" in names


def test_eval_run(client):
    r = client.post("/api/eval/run", json={})
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 30
    assert data["accuracy"] >= 90.0
    last = client.get("/api/eval/last").json()
    assert last["id"] == data["id"]


def test_dashboard_and_sub_pages(client):
    d = client.get("/api/dashboard").json()
    assert d["kpis"]["vehicle_total"] == 1500
    assert len(d["region_ranking"]) == 10
    v = client.get("/api/sub/vehicle/V00002").json()
    assert v["vehicle"]["plate_no"] == "陕A00001"
    e = client.get("/api/sub/enterprise/E001").json()
    assert e["enterprise"]["enterprise_name"] == "西安长安客运有限公司"


def test_mock_api(client):
    r = client.get("/mock-api/vehicle_location", params={"plate": "陕A00001"})
    assert r.status_code == 200 and r.json()["ok"] is True


def test_overview_logs_gaps(client):
    ov = client.get("/api/overview").json()
    assert ov["total_queries"] >= 1
    logs = client.get("/api/logs").json()
    assert logs
    gaps = client.get("/api/gaps").json()
    assert isinstance(gaps, list)


def test_settings(client):
    s = client.get("/api/settings").json()
    assert "mode" in s and "api_key_masked" in s
    r = client.put("/api/settings", json={"mode": "auto"})
    assert r.status_code == 200
    bad = client.put("/api/settings", json={"mode": "xxx"})
    assert bad.status_code == 400
