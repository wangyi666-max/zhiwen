import pytest
from fastapi.testclient import TestClient

from app import appdb, conversation, engine, llm, pack as pack_mod
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        packs = c.get("/api/packs").json()
        demo = next((p for p in packs if p["id"] == "pack-demo"), packs[0])
        c.post(f"/api/packs/{demo['id']}/activate")
        yield c
        c.post(f"/api/packs/{demo['id']}/activate")


def test_transaction_boundary_rule(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("LLM should not be called for transaction requests")
    monkeypatch.setattr(llm, "generate_sql", boom)
    msg = engine.ask("帮我订一张去北京的机票", role_id="province", persist=False)
    assert msg["status"] == "refused"
    assert msg["path"] == "refuse" and msg["engine"] == "rule"
    assert msg["trace"]["decision"] == "out_of_scope"
    assert msg["trace"]["transaction"]["matched"]
    assert "不执行" in msg["insight"]


def test_transaction_boundary_records_gap():
    q = "帮我支付一笔费用"
    msg = engine.ask(q, role_id="province", persist=True)
    assert msg["status"] == "refused"
    with appdb.db() as conn:
        row = conn.execute("SELECT * FROM gaps WHERE question = ? ORDER BY id DESC LIMIT 1", (q,)).fetchone()
    assert row is not None and row["reason"] == "transaction"


def test_transaction_boundary_does_not_block_data_questions():
    p = pack_mod.active_pack()
    assert conversation.detect_transaction(p, "2026年各市的报警总数") is None
    retail = pack_mod.load_pack("pack-retail")
    assert conversation.detect_transaction(retail, "2026年各门店的订单数") is None
    msg = engine.ask("2026年各市的报警总数", role_id="province", persist=False)
    assert msg["status"] == "ok" and msg["path"] == "metric"


def test_search_only_mode():
    msg = engine.ask("西安长安客运有限公司", role_id="province", force="search", persist=False)
    assert msg["path"] == "search" and msg["result_type"] == "search"
    assert msg["trace"]["search"]["forced"] is True
    assert any(b["kind"] == "entity" for b in msg["blocks"])
    mod = engine.ask("哪里看监管大屏？", role_id="province", force="search", persist=False)
    assert any(b["kind"] == "module" for b in mod["blocks"])
    empty = engine.ask("完全不存在的东西xyz", role_id="province", force="search", persist=False)
    assert empty["status"] == "ok" and empty["blocks"] == [] and "没有找到" in empty["insight"]


def test_search_api(client):
    r = client.post("/api/search", json={"query": "西安长安客运有限公司", "role_id": "province"})
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 1 and any(b["kind"] == "entity" for b in data["blocks"])
    r2 = client.post("/api/search", json={"query": "两客一危", "role_id": "province"})
    kinds = [b["kind"] for b in r2.json()["blocks"]]
    assert "knowledge" in kinds and "metric" in kinds
    r3 = client.post("/api/search", json={"query": "哪里看监管大屏？", "role_id": "province"})
    assert any(b["kind"] == "module" for b in r3.json()["blocks"])
    assert client.post("/api/search", json={"query": "   "}).status_code == 400
    assert client.post("/api/search", json={"query": "x", "pack_id": "pack-missing"}).status_code == 404
    r4 = client.post("/api/search", json={"query": "宝鸡延运危运有限公司", "role_id": "city"})
    assert r4.status_code == 200 and not any(b["kind"] == "entity" for b in r4.json()["blocks"])
    r5 = client.post("/api/search", json={"query": "帮我订一张去北京的机票", "role_id": "province"})
    assert r5.status_code == 200
    d5 = r5.json()
    assert d5["status"] == "refused" and d5["total"] == 0 and "不执行" in d5["lead"]


def test_eval_restores_engine_mode():
    from app import evaluation
    before = appdb.get_setting("engine_mode", "auto")
    try:
        appdb.set_setting("engine_mode", "auto")
        evaluation.run_eval(mode="local")
        assert appdb.get_setting("engine_mode", "auto") == "auto"
    finally:
        appdb.set_setting("engine_mode", before)


def test_search_eval_and_endpoints(client):
    r = client.post("/api/eval/search", json={})
    assert r.status_code == 200
    data = r.json()
    assert data["total"] >= 10 and data["accuracy"] == 100.0
    last = client.get("/api/eval/search/last").json()
    assert last["total"] == data["total"] and last["passed"] == data["passed"]
    cross = client.post("/api/search", json={"query": "什么是客单价？", "role_id": "province"}).json()
    assert any(b["kind"] == "pack" for b in cross["blocks"])


def test_transaction_boundary_cannot_be_bypassed_by_force(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("LLM should not be called for forced transaction requests")
    monkeypatch.setattr(llm, "generate_sql", boom)
    for force in ("llm_sql", "metric", "api", "faq", "example"):
        msg = engine.ask("帮我订一张去北京的机票", role_id="province", force=force, persist=False)
        assert msg["status"] == "refused" and msg["path"] == "refuse"
        assert msg["trace"]["decision"] == "out_of_scope"


def test_eval_run_accepts_pack_id_and_rejects_unknown(client):
    r = client.post("/api/eval/run", json={"mode": "local", "pack_id": "pack-retail"})
    assert r.status_code == 200
    data = r.json()
    assert data["pack_id"] == "pack-retail" and data["total"] == 13 and data["accuracy"] == 100.0
    assert client.post("/api/eval/run", json={"mode": "local", "pack_id": "pack-missing"}).status_code == 404
    assert client.post("/api/eval/search", json={"pack_id": "pack-missing"}).status_code == 404
    cases = client.get("/api/eval/cases?pack_id=pack-retail").json()
    assert len(cases) == 13 and all(c["pack_id"] == "pack-retail" for c in cases)
    assert client.get("/api/eval/cases?pack_id=pack-missing").status_code == 404


def test_unknown_role_is_rejected(client):
    assert client.post("/api/ask", json={"question": "2026年各市的报警总数", "role_id": "no-such-role"}).status_code == 400
    assert client.post("/api/search", json={"query": "两客一危", "role_id": "no-such-role"}).status_code == 400
    assert client.post("/api/ask", json={"question": "2026年各市的报警总数", "role_id": "province", "pack_id": "pack-retail"}).status_code == 400
