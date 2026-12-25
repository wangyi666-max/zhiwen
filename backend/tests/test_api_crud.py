import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import appdb, main


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        packs = c.get("/api/packs").json()
        demo = next((p for p in packs if p["id"] == "pack-demo"), packs[0])
        c.post(f"/api/packs/{demo['id']}/activate")
        yield c
        c.post(f"/api/packs/{demo['id']}/activate")


def test_settings_roundtrip(client):
    original = client.get("/api/settings").json()
    r = client.put("/api/settings", json={"base_url": "https://example.invalid/v1", "model": "m-test", "mode": "local", "api_key": "sk-test"})
    assert r.status_code == 200
    s = r.json()
    assert s["base_url"] == "https://example.invalid/v1" and s["model"] == "m-test" and s["mode"] == "local"
    assert s["api_key_set"] is True
    assert client.put("/api/settings", json={"mode": "bad"}).status_code == 400
    cleared = client.put("/api/settings", json={"api_key": "__clear__"}).json()
    assert cleared["api_key_set"] is False
    t = client.post("/api/settings/test")
    assert t.status_code == 200 and t.json()["ok"] is False
    client.put("/api/settings", json={"base_url": original["base_url"], "model": original["model"], "mode": original["mode"]})


def test_sessions_feedback_and_errors(client):
    msg = client.post("/api/ask", json={"question": "2026年各市的报警总数", "role_id": "province"}).json()
    sid = msg["session_id"]
    assert client.get(f"/api/sessions/{sid}").status_code == 200
    assert client.post("/api/messages/no-such/feedback", json={"rating": 1}).status_code == 404
    assert client.get("/api/messages/no-such/export").status_code == 404
    bad = client.post(f"/api/messages/{msg['id']}/feedback", json={"rating": -1, "comment": "x", "corrected_sql": "DELETE FROM fact_alarm"})
    assert bad.status_code == 400
    assert client.delete(f"/api/sessions/{sid}").status_code == 200
    assert client.get(f"/api/sessions/{sid}").status_code == 404
    assert client.get("/api/sessions/no-such").status_code == 404
    assert client.post("/api/ask", json={"question": "x", "pack_id": "pack-missing"}).status_code == 404
    assert client.post("/api/ask", json={"question": "   "}).status_code == 400


def test_pack_meta_snapshot_restore(client):
    active = client.get("/api/packs/active").json()
    pid = active["id"]
    assert client.get("/api/packs/pack-missing/export").status_code == 404
    assert client.post("/api/packs/pack-missing/activate").status_code == 404
    assert client.put("/api/packs/pack-missing", json={"name": "x"}).status_code == 404
    assert client.post("/api/packs/pack-missing/snapshot", json={"note": "x"}).status_code == 404
    assert client.post(f"/api/packs/{pid}/restore", json={"version_id": 999999}).status_code == 404
    r = client.put(f"/api/packs/{pid}", json={"description": "临时描述"})
    assert r.status_code == 200
    assert client.get("/api/packs/active").json()["description"] == "临时描述"
    snap = client.post(f"/api/packs/{pid}/snapshot", json={"note": "测试快照"})
    assert snap.status_code == 200 and snap.json()["version_id"] > 0
    snaps = client.get(f"/api/packs/{pid}/snapshots").json()
    assert any(s["note"] == "测试快照" for s in snaps)
    assert client.post(f"/api/packs/{pid}/restore", json={"version_id": snap.json()["version_id"]}).status_code == 200
    client.put(f"/api/packs/{pid}", json={"name": active["name"], "version": active["version"], "description": active["description"]})
    assert client.post(f"/api/packs/{pid}/validate").json()["ok"] is True


def test_dimension_term_example_faq_crud(client):
    pid = client.get("/api/packs/active").json()["id"]
    dim = {"name": "测试维度", "aliases": ["测试维度"], "column_ref": "r.region_name", "kind": "category", "values": ["西安市"], "value_aliases": {}, "description": "d", "sort_no": 99}
    r = client.post(f"/api/packs/{pid}/dimensions", json=dim)
    assert r.status_code == 200
    did = r.json()["id"]
    dim["description"] = "updated"
    assert client.put(f"/api/dimensions/{did}", json=dim).status_code == 200
    assert any(d["id"] == did for d in client.get(f"/api/packs/{pid}/dimensions").json())
    assert client.delete(f"/api/dimensions/{did}").status_code == 200
    assert client.put("/api/dimensions/999999", json=dim).status_code == 404
    assert client.delete("/api/dimensions/999999").status_code == 404

    term = {"name": "测试术语", "aliases": ["测试术语"], "description": "d", "apply_kind": "none", "apply_value": "", "sort_no": 99}
    r = client.post(f"/api/packs/{pid}/terms", json=term)
    tid = r.json()["id"]
    term["description"] = "updated"
    assert client.put(f"/api/terms/{tid}", json=term).status_code == 200
    assert any(t["id"] == tid for t in client.get(f"/api/packs/{pid}/terms").json())
    assert client.delete(f"/api/terms/{tid}").status_code == 200
    assert client.put("/api/terms/999999", json=term).status_code == 404
    assert client.delete("/api/terms/999999").status_code == 404

    ex = {"question": "测试示例问题", "sql": "SELECT COUNT(*) AS c FROM fact_alarm", "path": "sql", "verified": True}
    assert client.post(f"/api/packs/{pid}/examples", json={**ex, "sql": "DELETE FROM fact_alarm"}).status_code == 400
    r = client.post(f"/api/packs/{pid}/examples", json=ex)
    eid = r.json()["id"]
    ex["question"] = "测试示例问题2"
    assert client.put(f"/api/examples/{eid}", json=ex).status_code == 200
    assert any(e["id"] == eid for e in client.get(f"/api/packs/{pid}/examples").json())
    assert client.delete(f"/api/examples/{eid}").status_code == 200
    assert client.put("/api/examples/999999", json=ex).status_code == 404
    assert client.delete("/api/examples/999999").status_code == 404

    faq = {"question": "测试FAQ", "answer": "答案", "aliases": ["测试FAQ"], "sort_no": 99}
    r = client.post(f"/api/packs/{pid}/faqs", json=faq)
    fid = r.json()["id"]
    faq["answer"] = "新答案"
    assert client.put(f"/api/faqs/{fid}", json=faq).status_code == 200
    assert any(f["id"] == fid for f in client.get(f"/api/packs/{pid}/faqs").json())
    assert client.delete(f"/api/faqs/{fid}").status_code == 200

    assert client.put("/api/faqs/999999", json=faq).status_code == 404
    assert client.delete("/api/faqs/999999").status_code == 404


def test_api_crud_and_test_endpoint(client):
    pid = client.get("/api/packs/active").json()["id"]
    body = {"name": "测试接口", "aliases": ["测试接口"], "description": "d", "method": "GET", "url": "mock://vehicle_location", "params": [{"name": "plate", "source": "plate"}], "response_fields": [{"name": "address", "label": "位置"}], "deep_link_template": "/sub/vehicle/{vehicle_id}", "enabled": True, "sort_no": 99}
    r = client.post(f"/api/packs/{pid}/apis", json=body)
    aid = r.json()["id"]
    body["description"] = "updated"
    assert client.put(f"/api/apis/{aid}", json=body).status_code == 200
    assert any(a["id"] == aid for a in client.get(f"/api/packs/{pid}/apis").json())
    assert client.post(f"/api/apis/{aid}/test", json={"params": {"plate": "陕A00123"}}).json()["ok"] is True
    assert client.post(f"/api/apis/{aid}/test", json={}).json()["ok"] is True
    assert client.post("/api/apis/999999/test", json={}).status_code == 404
    assert client.delete(f"/api/apis/{aid}").status_code == 200
    assert client.put("/api/apis/999999", json=body).status_code == 404
    assert client.delete("/api/apis/999999").status_code == 404


def test_roles_and_schema_notes(client):
    pid = client.get("/api/packs/active").json()["id"]
    roles = client.get(f"/api/packs/{pid}/roles").json()
    assert roles
    role = {"name": "测试角色", "description": "d", "row_rules": [{"column_ref": "r.region_name", "value": "西安市", "label": "西安市"}], "col_rules": []}
    assert client.put(f"/api/packs/{pid}/roles/test_role", json=role).status_code == 200
    assert any(r["id"] == "test_role" for r in client.get(f"/api/packs/{pid}/roles").json())
    with appdb.db() as conn:
        conn.execute("DELETE FROM pack_roles WHERE id = ?", (f"{pid}:test_role",))

    schema = client.get(f"/api/packs/{pid}/schema").json()
    table = next(t for t in schema["tables"] if t["table_name"] == "fact_alarm")
    col = next(c for c in table["columns"] if c["name"] == "alarm_id")
    assert client.put(f"/api/packs/{pid}/tables/fact_alarm", json={"description": "测试表说明", "aliases": ["报警表"]}).status_code == 200
    assert client.put(f"/api/packs/{pid}/columns/fact_alarm/alarm_id", json={"description": "测试列说明", "aliases": ["报警编号"]}).status_code == 200
    schema2 = client.get(f"/api/packs/{pid}/schema").json()
    table2 = next(t for t in schema2["tables"] if t["table_name"] == "fact_alarm")
    col2 = next(c for c in table2["columns"] if c["name"] == "alarm_id")
    assert table2["description"] == "测试表说明" and table2["aliases"] == ["报警表"]
    assert col2["description"] == "测试列说明" and col2["aliases"] == ["报警编号"]
    client.put(f"/api/packs/{pid}/tables/fact_alarm", json={"description": table["description"], "aliases": table["aliases"]})
    client.put(f"/api/packs/{pid}/columns/fact_alarm/alarm_id", json={"description": col["description"], "aliases": col["aliases"]})


def test_datasources_api(client, tmp_path):
    assert client.get("/api/datasources").status_code == 200
    assert client.post("/api/datasources", json={"name": "bad", "kind": "mysql", "location": "x"}).status_code == 400
    assert client.post("/api/datasources", json={"name": "missing", "kind": "sqlite", "location": str(tmp_path / "nope.db")}).status_code == 400
    db = tmp_path / "api_ds.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
    conn.execute("INSERT INTO t(v) VALUES ('a')")
    conn.commit()
    conn.close()
    r = client.post("/api/datasources", json={"name": "API临时库", "kind": "sqlite", "location": str(db), "description": "d"})
    assert r.status_code == 200 and r.json()["tables"] == ["t"]
    ds_id = r.json()["id"]
    assert client.get(f"/api/datasources/{ds_id}/schema").json()["tables"][0]["table_name"] == "t"
    assert client.get("/api/datasources/ds-missing/schema").status_code == 404
    assert client.delete("/api/datasources/ds-missing").status_code == 404
    assert client.delete("/api/datasources/ds-demo").status_code == 400
    assert client.delete(f"/api/datasources/{ds_id}").status_code == 200
    # URL datasource via SQLAlchemy fallback
    r2 = client.post("/api/datasources", json={"name": "URL临时库", "kind": "url", "location": f"sqlite:///{db.as_posix()}"})
    assert r2.status_code == 200 and r2.json()["tables"] == ["t"]
    client.delete(f"/api/datasources/{r2.json()['id']}")


def test_overview_logs_gaps_feedback_eval(client):
    assert client.get("/api/overview").status_code == 200
    assert client.get("/api/logs?limit=5&path=metric&status=ok").status_code == 200
    assert client.get("/api/feedback").status_code == 200
    assert client.get("/api/eval/cases").status_code == 200
    assert client.get("/api/eval/last").status_code == 200
    assert client.get("/api/eval/history").status_code == 200
    # create a gap via out-of-scope question
    client.post("/api/ask", json={"question": "火星基地的销售额是多少", "role_id": "province"})
    gaps = client.get("/api/gaps?status=open").json()
    assert gaps
    gap = gaps[0]
    assert client.post("/api/gaps/999999/to-example", json={"sql": "SELECT COUNT(*) FROM fact_alarm"}).status_code == 404
    assert client.post(f"/api/gaps/{gap['id']}/to-example", json={"sql": "DELETE FROM fact_alarm"}).status_code == 400
    assert client.post(f"/api/gaps/{gap['id']}/to-example", json={"sql": "SELECT COUNT(*) AS c FROM fact_alarm"}).status_code == 200
    pid = client.get("/api/packs/active").json()["id"]
    examples = client.get(f"/api/packs/{pid}/examples").json()
    for e in examples:
        if e["question"] == gap["question"] and e["source"] == "gap":
            client.delete(f"/api/examples/{e['id']}")
    assert client.post(f"/api/gaps/{gap['id']}/dismiss").status_code == 200


def test_dashboard_subpages_and_mock_apis(client):
    assert client.get("/api/dashboard").status_code == 200
    v = client.get("/api/sub/vehicle/V00002")
    assert v.status_code == 200 and v.json()["vehicle"]["vehicle_id"] == "V00002"
    assert client.get("/api/sub/vehicle/NOPE").status_code == 404
    e = client.get("/api/sub/enterprise/E001")
    assert e.status_code == 200 and e.json()["enterprise"]["enterprise_id"] == "E001"
    assert client.get("/api/sub/enterprise/NOPE").status_code == 404

    loc = client.get("/mock-api/vehicle_location?plate=陕A00123").json()
    assert loc["ok"] is True and loc["data"]["plate_no"]
    assert client.get("/mock-api/vehicle_location?plate=不存在").json()["ok"] is False
    assert client.get("/mock-api/vehicle_profile?plate=陕A00123").json()["ok"] is True
    assert client.get("/mock-api/vehicle_profile?plate=不存在").json()["ok"] is False
    assert client.get("/mock-api/enterprise_profile?enterprise_id=E001").json()["ok"] is True
    assert client.get("/mock-api/enterprise_profile?enterprise_id=不存在").json()["ok"] is False
    assert client.get("/mock-api/driver_profile?plate=陕A00123").json()["ok"] is True
    assert client.get("/mock-api/driver_profile?plate=不存在").json()["ok"] is False
    assert client.get("/mock-api/not_exists").status_code == 404


def test_retail_mock_apis_and_pack_switch(client):
    pid = client.get("/api/packs/active").json()["id"]
    try:
        assert client.post("/api/packs/pack-retail/activate").status_code == 200
        traffic = client.get("/mock-api/store_traffic?store=钟楼店").json()
        assert traffic["ok"] is True and traffic["data"]["store_name"] == "钟楼店"
        assert client.get("/mock-api/store_traffic?store=不存在").json()["ok"] is False
        profile = client.get("/mock-api/store_profile?store=钟楼店").json()
        assert profile["ok"] is True and profile["data"]["orders_2026"] > 0
        assert client.get("/mock-api/store_profile?store=不存在").json()["ok"] is False
        r = client.post("/api/ask", json={"question": "2026年各门店的销售额", "role_id": "province"})
        assert r.status_code == 200 and r.json()["status"] == "ok"
    finally:
        client.post(f"/api/packs/{pid}/activate")
