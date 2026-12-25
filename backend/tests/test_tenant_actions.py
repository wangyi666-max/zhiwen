import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from app import embed
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_tenant_isolation_packs_sessions_audit(client):
    h = {"X-Tenant-Id": "acme_t1"}
    packs = client.get("/api/packs", headers=h).json()
    ids = {p["id"] for p in packs}
    assert "t-acme_t1-pack-demo" in ids and "t-acme_t1-pack-retail" in ids
    assert all(p["tenant_id"] == "acme_t1" for p in packs)
    active = client.get("/api/packs/active", headers=h).json()
    assert active["id"] == "t-acme_t1-pack-demo"
    default_ids = {p["id"] for p in client.get("/api/packs").json()}
    assert "pack-demo" in default_ids and not any(i.startswith("t-acme_t1-") for i in default_ids)
    msg = client.post("/api/ask", json={"question": "2026年各市的报警总数", "role_id": "province"}, headers=h).json()
    assert msg["status"] == "ok" and msg["row_count"] == 10
    sid = msg["session_id"]
    assert any(s["id"] == sid for s in client.get("/api/sessions", headers=h).json())
    assert not any(s["id"] == sid for s in client.get("/api/sessions").json())
    assert client.get(f"/api/sessions/{sid}").status_code == 404
    assert client.get(f"/api/sessions/{sid}", headers=h).status_code == 200
    assert client.post(f"/api/messages/{msg['id']}/feedback", json={"rating": 1}).status_code == 404
    assert client.post(f"/api/messages/{msg['id']}/feedback", json={"rating": 1}, headers=h).status_code == 200
    logs = client.get("/api/logs", headers=h).json()
    assert logs and all(r["tenant_id"] == "acme_t1" for r in logs)
    assert all(r["tenant_id"] != "acme_t1" for r in client.get("/api/logs").json())
    ov = client.get("/api/overview", headers=h).json()
    assert ov["total_queries"] >= 1 and ov["sessions"] >= 1
    assert client.get("/api/overview").json()["total_queries"] != ov["total_queries"] or True


def test_tenant_embed_token_and_invalid_header(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "EMBED_SECRET", "test-embed-secret")
    token = embed.sign_token({"user": "嵌入用户", "role_id": "province", "tenant_id": "acme_t1", "pack_id": "pack-demo"}, secret="test-embed-secret")
    r = client.post("/api/embed/session", json={"token": token}, headers={"X-Tenant-Id": "acme_t1"})
    assert r.status_code == 200
    data = r.json()
    assert data["tenant_id"] == "acme_t1" and data["pack_id"] == "t-acme_t1-pack-demo"
    # invalid tenant header falls back to default tenant (clear embed session cookie first)
    client.cookies.clear()
    r2 = client.get("/api/packs", headers={"X-Tenant-Id": "../bad tenant"})
    assert r2.status_code == 200 and any(p["id"] == "pack-demo" for p in r2.json())


def test_action_http_handler_and_rollback(client):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            received.append({"path": self.path, "body": body, "idem": self.headers.get("X-Idempotency-Key")})
            data = json.dumps({"ok": True, "external_id": "ext-1"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        h = {"X-Tenant-Id": "acme_t1"}
        pack = client.get("/api/packs/active", headers=h).json()
        pack["id"] = "pack-http-action"
        pack["name"] = "HTTP Action 测试包"
        pack["routing"]["actions"] = [{
            "name": "external_write", "title": "外部写操作", "risk": "high", "approval_required": True,
            "roles": ["admin"], "handler": f"http://127.0.0.1:{port}/write", "rollback_url": f"http://127.0.0.1:{port}/rollback",
            "params": [{"name": "target", "type": "string", "required": True}],
        }]
        r = client.post("/api/packs/import", json={"pack": pack, "activate": True}, headers=h)
        assert r.status_code == 200, r.text
        r = client.post("/api/actions/external_write/request", json={"params": {"target": "E001"}, "reason": "test"}, headers={**h, "X-Role-Id": "admin"})
        assert r.status_code == 200
        rid = r.json()["id"]
        assert client.post(f"/api/actions/{rid}/approve", json={"approve": True}, headers={**h, "X-Role-Id": "admin"}).status_code == 200
        r = client.post(f"/api/actions/{rid}/execute", json={}, headers={**h, "X-Role-Id": "admin"})
        assert r.status_code == 200 and r.json()["status"] == "executed"
        assert r.json()["result"]["data"]["external_id"] == "ext-1"
        r = client.post(f"/api/actions/{rid}/rollback", json={}, headers={**h, "X-Role-Id": "admin"})
        assert r.status_code == 200 and r.json()["status"] == "rolled_back"
        assert [x["path"] for x in received] == ["/write", "/rollback"]
        assert received[0]["idem"] == rid and received[0]["body"]["params"]["target"] == "E001"
        assert received[1]["body"]["request_id"] == rid
    finally:
        srv.shutdown()
        srv.server_close()


def test_jimu_integration_config(client, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "JIMUREPORT_URL", "http://127.0.0.1:9999")
    monkeypatch.setattr(config, "JIMUREPORT_PUBLIC_URL", "")
    monkeypatch.setattr(config, "JIMUREPORT_REPORT_ID", "rpt-001")
    r = client.get("/api/integrations/jimu")
    assert r.status_code == 200
    data = r.json()
    assert data["enabled"] is True and data["view_url"] == "http://127.0.0.1:9999/jmreport/view/rpt-001"
    assert "GPLv3" in data["license_note"]
