import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def oauth_config(monkeypatch):
    monkeypatch.setattr(config, "MCP_OAUTH_CLIENT_ID", "mcp-client")
    monkeypatch.setattr(config, "MCP_OAUTH_CLIENT_SECRET", "mcp-secret")
    monkeypatch.setattr(config, "MCP_REQUIRE_AUTH", True)
    monkeypatch.setattr(config, "MCP_OAUTH_TOKEN_TTL", 3600)


def _token(c, **extra):
    data = {"grant_type": "client_credentials", "client_id": "mcp-client", "client_secret": "mcp-secret", **extra}
    r = c.post("/api/oauth/token", data=data)
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_mcp_oauth_metadata_token_and_tenant(oauth_config):
    with TestClient(app) as c:
        assert c.get("/mcp").status_code == 401
        assert c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}).status_code == 401
        pr = c.get("/.well-known/oauth-protected-resource").json()
        assert pr["resource"].endswith("/mcp") and "mcp:read" in pr["scopes_supported"]
        asm = c.get("/.well-known/oauth-authorization-server").json()
        assert asm["token_endpoint"].endswith("/api/oauth/token") and "client_credentials" in asm["grant_types_supported"]
        assert c.post("/api/oauth/token", data={"grant_type": "client_credentials", "client_id": "mcp-client", "client_secret": "bad"}).status_code == 401
        assert c.post("/api/oauth/token", data={"grant_type": "password", "client_id": "mcp-client", "client_secret": "mcp-secret"}).status_code == 400
        tok = _token(c, tenant_id="acme_mcp")
        h = {"Authorization": f"Bearer {tok}"}
        info = c.get("/mcp", headers=h)
        assert info.status_code == 200
        data = info.json()
        assert data["auth_required"] is True and data["tenant_id"] == "acme_mcp" and data["read_only"] is True
        assert "sse" in data["transports"] and "stdio-bridge" in data["transports"]
        r = c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "zhiwen_get_pack", "arguments": {}}}, headers=h)
        payload = json.loads(r.json()["result"]["content"][0]["text"])
        assert payload["id"] == "t-acme_mcp-pack-demo"
        # Basic auth client credentials also supported
        import base64
        basic = base64.b64encode(b"mcp-client:mcp-secret").decode()
        r2 = c.post("/api/oauth/token", data={"grant_type": "client_credentials"}, headers={"Authorization": f"Basic {basic}"})
        assert r2.status_code == 200
        # scope check
        from app import mcp_oauth
        bad_scope = mcp_oauth.sign_token({"sub": "mcp-client", "scope": "other", "tenant_id": "default"})
        assert c.get("/mcp", headers={"Authorization": f"Bearer {bad_scope}"}).status_code == 403
        assert c.get("/mcp", headers={"Authorization": "Bearer bad.token"}).status_code == 401


def test_mcp_sse_transport_roundtrip(oauth_config):
    with TestClient(app) as c:
        tok = _token(c)
        h = {"Authorization": f"Bearer {tok}"}
        with c.stream("GET", "/mcp/sse", headers=h) as resp:
            assert resp.status_code == 200
            assert resp.headers["content-type"].startswith("text/event-stream")
            lines = resp.iter_lines()
            endpoint = None
            for line in lines:
                if line.startswith("data:"):
                    endpoint = line.split("data:", 1)[1].strip()
                    break
            assert endpoint and endpoint.startswith("/mcp/messages?session_id=")
            r = c.post(endpoint, json={"jsonrpc": "2.0", "id": 7, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, headers=h)
            assert r.status_code == 202
            got = None
            for line in lines:
                if line.startswith("data:"):
                    got = json.loads(line.split("data:", 1)[1])
                    break
            assert got and got["id"] == 7 and got["result"]["serverInfo"]["name"] == "zhiwen"
            r2 = c.post(endpoint, json={"jsonrpc": "2.0", "id": 8, "method": "tools/list"}, headers=h)
            assert r2.status_code == 202
            got2 = None
            for line in lines:
                if line.startswith("data:"):
                    got2 = json.loads(line.split("data:", 1)[1])
                    break
            assert got2 and len(got2["result"]["tools"]) == 4
        # session is cleaned up after stream closes
        assert c.post(endpoint, json={"jsonrpc": "2.0", "id": 9, "method": "ping"}, headers=h).status_code == 404


def test_mcp_stdio_bridge():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            seen.append({"auth": self.headers.get("Authorization"), "method": payload.get("method")})
            if payload.get("method", "").startswith("notifications/"):
                self.send_response(202)
                self.end_headers()
                return
            body = json.dumps({"jsonrpc": "2.0", "id": payload.get("id"), "result": {"echo": payload.get("method")}}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        lines = [
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
        ]
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "mcp_stdio.py"), "--url", f"http://127.0.0.1:{port}/mcp", "--token", "stdio-token"],
            input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=30, cwd=str(ROOT),
        )
        assert proc.returncode == 0, proc.stderr
        out = [json.loads(x) for x in proc.stdout.strip().splitlines() if x.strip()]
        assert [o["id"] for o in out] == [1, 2]
        assert out[0]["result"]["echo"] == "initialize" and out[1]["result"]["echo"] == "tools/list"
        assert seen[0]["auth"] == "Bearer stdio-token"
        assert [s["method"] for s in seen] == ["initialize", "notifications/initialized", "tools/list"]
    finally:
        srv.shutdown()
        srv.server_close()
