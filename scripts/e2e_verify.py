#!/usr/bin/env python3
"""End-to-end verification for ZhiWen (isolated temp data + real HTTP + headless Chrome).

Usage (from repo root, using backend venv python):
    backend/.venv/Scripts/python.exe scripts/e2e_verify.py
    backend/.venv/bin/python scripts/e2e_verify.py

The script never touches data/app.db or the real LLM key: it creates a temp
ZHIWEN_DATA_DIR, starts uvicorn on a free port, runs HTTP + browser checks,
then starts a second server with ZHIWEN_EMBED_SECRET for signed-token checks.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.client
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mock_oidc import MockOIDCServer  # noqa: E402
from mock_saml_idp import MockSAMLIdP  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
DEFAULT_SCREENSHOTS = ROOT / "data" / "e2e-screenshots"
DIRECTORY_PACKS = [
    "pack-energy", "pack-healthcare", "pack-education", "pack-tourism", "pack-agriculture",
    "pack-logistics", "pack-community", "pack-restaurant", "pack-ecommerce",
]
SCENARIO_CASES = [
    ("pack-healthcare", "2026年各医院的门诊人次", "门诊人次", "24-scenario-healthcare"),
    ("pack-education", "2026年各学校的平均分", "平均分", "25-scenario-education"),
    ("pack-tourism", "2026年各景区的游客人次", "游客人次", "26-scenario-tourism"),
    ("pack-agriculture", "2026年各农场的总产量", "总产量", "27-scenario-agriculture"),
    ("pack-logistics", "2026年各分拨中心的运单量", "运单量", "28-scenario-logistics"),
    ("pack-community", "2026年各小区的物业费收入", "物业费收入", "29-scenario-community"),
    ("pack-restaurant", "2026年各门店的营业额", "营业额", "30-scenario-restaurant"),
    ("pack-ecommerce", "2026年各主播的成交额", "成交额", "31-scenario-ecommerce"),
]


class Checker:
    def __init__(self) -> None:
        self.passed = 0
        self.failed: list[tuple[str, str]] = []
        self.skipped: list[str] = []

    def section(self, title: str) -> None:
        print(f"\n== {title} ==")

    def check(self, name: str, cond: bool, detail: str = "") -> bool:
        if cond:
            self.passed += 1
            print(f"  PASS  {name}")
            return True
        self.failed.append((name, detail))
        print(f"  FAIL  {name}  {detail}")
        return False

    def eq(self, name: str, actual, expected) -> bool:
        return self.check(name, actual == expected, f"expected={expected!r} actual={actual!r}")

    def skip(self, name: str, reason: str) -> None:
        self.skipped.append(f"{name}: {reason}")
        print(f"  SKIP  {name}  ({reason})")


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def sign_embed_token(payload: dict, secret: str, ttl: int = 3600) -> str:
    body = dict(payload)
    now = int(time.time())
    body.setdefault("iat", now)
    body["exp"] = int(body.get("exp") or now + ttl)
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


class HttpClient:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")

    def request(self, method: str, path: str, body=None, timeout: int = 90):
        data = None
        headers = {}
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def json(self, method: str, path: str, body=None, timeout: int = 90):
        status, headers, raw = self.request(method, path, body, timeout)
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except Exception:
            data = raw.decode("utf-8", errors="replace")
        return status, data

    def text(self, method: str, path: str, body=None, timeout: int = 90):
        status, headers, raw = self.request(method, path, body, timeout)
        return status, headers, raw.decode("utf-8", errors="replace")


class Server:
    def __init__(self, data_dir: str, secret: str | None = None, env_extra: dict | None = None) -> None:
        self.data_dir = data_dir
        self.secret = secret
        self.env_extra = env_extra or {}
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.proc: subprocess.Popen | None = None
        self.log_path = Path(data_dir) / f"server_{self.port}.log"

    def start(self) -> "Server":
        env = os.environ.copy()
        env["ZHIWEN_DATA_DIR"] = self.data_dir
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUTF8"] = "1"
        if self.secret:
            env["ZHIWEN_EMBED_SECRET"] = self.secret
        else:
            env.pop("ZHIWEN_EMBED_SECRET", None)
        env.update({str(k): str(v) for k, v in self.env_extra.items()})
        self._log = open(self.log_path, "w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(self.port)],
            cwd=str(BACKEND), env=env, stdout=self._log, stderr=subprocess.STDOUT,
        )
        deadline = time.time() + 90
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"server exited early:\n{self.log_tail()}")
            try:
                with urllib.request.urlopen(self.base + "/api/health", timeout=2) as resp:
                    if resp.status == 200:
                        return self
            except Exception:
                time.sleep(0.4)
        raise RuntimeError(f"server not ready:\n{self.log_tail()}")

    def log_tail(self, n: int = 3000) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")[-n:]
        except Exception:
            return ""

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except Exception:
                self.proc.kill()
        try:
            self._log.close()
        except Exception:
            pass


def find_chrome() -> str | None:
    candidates = [
        os.environ.get("CHROME_PATH", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
        shutil.which("microsoft-edge") or "",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


class Browser:
    def __init__(self, screenshots_dir: Path | None = None) -> None:
        self.screenshots_dir = screenshots_dir
        self.chrome_path = find_chrome()
        if not self.chrome_path:
            raise RuntimeError("Chrome/Edge not found; set CHROME_PATH or pass --no-browser")
        self.port = free_port()
        self.user_dir = tempfile.mkdtemp(prefix="zhiwen_chrome_")
        self.proc = subprocess.Popen(
            [self.chrome_path, "--headless=new", f"--remote-debugging-port={self.port}", f"--user-data-dir={self.user_dir}",
             "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--disable-extensions", "--disable-component-extensions-with-background-pages", "--window-size=1440,1000", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.ws = None
        self.events: list[dict] = []
        self._mid = 0
        self._connect()

    def _connect(self) -> None:
        from websockets.sync.client import connect
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/list", timeout=2) as resp:
                    targets = json.load(resp)
                page = next(t for t in targets if t.get("type") == "page")
                self.ws = connect(page["webSocketDebuggerUrl"], max_size=40_000_000, legacy=True)
                break
            except Exception:
                time.sleep(0.25)
        if self.ws is None:
            raise RuntimeError("Chrome DevTools endpoint not ready")
        self.send("Page.enable")
        self.send("Runtime.enable")
        self.send("Log.enable")

    def send(self, method: str, params: dict | None = None) -> dict:
        self._mid += 1
        mid = self._mid
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            self.events.append(msg)

    def eval_js(self, expr: str, await_promise: bool = True):
        try:
            res = self.send("Runtime.evaluate", {"expression": expr, "awaitPromise": await_promise, "returnByValue": True})
        except Exception as exc:
            if "close frame" in str(exc).lower() or "connection closed" in str(exc).lower():
                self._connect()
                res = self.send("Runtime.evaluate", {"expression": expr, "awaitPromise": await_promise, "returnByValue": True})
            else:
                raise
        if "exceptionDetails" in res:
            desc = res["exceptionDetails"].get("exception", {}).get("description") or res["exceptionDetails"].get("text")
            raise RuntimeError(f"JS error: {desc}")
        return res.get("result", {}).get("value")

    def wait_for(self, expr: str, timeout: float = 20, interval: float = 0.25):
        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            try:
                val = self.eval_js(expr)
                if val:
                    return val
                last = val
            except Exception as exc:
                last = str(exc)
            time.sleep(interval)
        raise TimeoutError(f"wait_for timeout: {expr} (last={last})")

    def goto(self, url: str, settle: float = 0.8) -> None:
        self.events.clear()
        self.send("Page.navigate", {"url": url})
        self.wait_for("document.readyState === 'complete'", 30)
        time.sleep(0.3)
        try:
            if self.eval_js("location.href") != url:
                self.eval_js("location.href = " + json.dumps(url))
                time.sleep(0.3)
        except Exception:
            pass
        time.sleep(settle)

    def errors(self) -> list[str]:
        out: list[str] = []
        for ev in self.events:
            method = ev.get("method")
            if method == "Runtime.exceptionThrown":
                d = ev["params"]["exceptionDetails"]
                out.append("exception: " + str(d.get("exception", {}).get("description") or d.get("text"))[:300])
            elif method == "Runtime.consoleAPICalled" and ev["params"].get("type") in ("error", "warning"):
                args = [a.get("value", a.get("description", "")) for a in ev["params"].get("args", [])]
                out.append(f"console.{ev['params']['type']}: " + " ".join(str(a) for a in args)[:300])
            elif method == "Log.entryAdded" and ev["params"]["entry"].get("level") == "error":
                out.append("log: " + str(ev["params"]["entry"].get("text", ""))[:300])
        return out

    def set_viewport(self, width: int, height: int, mobile: bool = False, scale: float = 1.0) -> None:
        self.send("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": scale, "mobile": mobile})
        self.send("Emulation.setTouchEmulationEnabled", {"enabled": mobile, "maxTouchPoints": 5 if mobile else 1})

    def clear_viewport(self) -> None:
        self.send("Emulation.clearDeviceMetricsOverride")
        self.send("Emulation.setTouchEmulationEnabled", {"enabled": False})

    def screenshot(self, name: str, full: bool = False) -> None:
        if not self.screenshots_dir:
            return
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        restore = None
        if full:
            info = self.eval_js("(() => { const p = document.querySelector('.page'); const w = window.innerWidth; const h = window.innerHeight; const sh = Math.max(p ? p.scrollHeight : 0, document.documentElement.scrollHeight); return {w, h, sh}; })()") or {}
            width = int(info.get("w") or 1440)
            height = int(info.get("h") or 1000)
            target = max(height, int(info.get("sh") or height) + 20)
            if target > height:
                restore = (width, height)
                self.set_viewport(width, target)
                time.sleep(1.2)
        res = self.send("Page.captureScreenshot", {"format": "png"})
        (self.screenshots_dir / f"{name}.png").write_bytes(base64.b64decode(res["data"]))
        if restore:
            self.set_viewport(restore[0], restore[1])
            time.sleep(0.4)

    def close(self) -> None:
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.kill()
        shutil.rmtree(self.user_dir, ignore_errors=True)


class StaticHtmlServer:
    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def do_GET(self):
                path = urllib.parse.urlparse(self.path).path
                body = outer.pages.get(path) or outer.pages.get("/") or "<html><body>ok</body></html>"
                data = body.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def cross_origin_host_html(zhiwen_base: str) -> str:
    return f"""<!doctype html><html><head><meta charset="utf-8"><title>Cross-Origin Host</title>
<style>body{{font-family:system-ui;margin:16px;background:#f8fafc}}#host-status{{padding:8px 12px;background:#eef2ff;border-radius:8px;margin-bottom:10px}}</style></head>
<body><h2>跨域宿主系统（不同 origin）</h2><div id="host-status">loading</div><div id="mount"></div>
<script src="{zhiwen_base}/zhiwen-embed.js"></script>
<script>
window.__ready = false; window.__result = null;
var embed = ZhiWenEmbed.mount({{
  container: '#mount', baseUrl: '{zhiwen_base}', hostOrigin: window.location.origin,
  packId: 'pack-demo', roleId: 'province', height: '640px',
  onReady: function (d) {{ window.__ready = true; document.getElementById('host-status').textContent = 'ready:' + d.packId + ':' + d.roleId; }},
  onResult: function (m) {{ window.__result = m; document.getElementById('host-status').textContent = 'result:' + m.status + ':' + m.row_count; }},
  onNavigate: function (p) {{ document.getElementById('host-status').textContent = 'navigate:' + p; }}
}});
window.__embed = embed;
</script></body></html>"""


def _req_json(base: str, method: str, path: str, body=None, headers=None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs["Content-Type"] = "application/json"
    r = urllib.request.Request(base + path, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(r, timeout=90) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw.decode("utf-8")) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw.decode("utf-8"))
        except Exception:
            return exc.code, raw.decode("utf-8", errors="replace")


def run_enterprise_http_checks(c: Checker, client: HttpClient) -> None:
    c.section("HTTP: multi-tenant isolation")
    h = {"X-Tenant-Id": "e2e-tenant"}
    status, packs = _req_json(client.base, "GET", "/api/packs", headers=h)
    ids = {p["id"] for p in (packs or [])}
    c.check("tenant packs cloned", status == 200 and {"t-e2e-tenant-pack-demo", "t-e2e-tenant-pack-retail", "t-e2e-tenant-pack-maintenance", "t-e2e-tenant-pack-gov"} <= ids and all(p.get("tenant_id") == "e2e-tenant" for p in packs or []), str(ids))
    status, active = _req_json(client.base, "GET", "/api/packs/active", headers=h)
    c.eq("tenant active pack", (active or {}).get("id"), "t-e2e-tenant-pack-demo")
    status, msg = _req_json(client.base, "POST", "/api/ask", {"question": "2026年各市的报警总数", "role_id": "province"}, headers=h)
    c.check("tenant ask ok", status == 200 and (msg or {}).get("status") == "ok" and (msg or {}).get("row_count") == 10)
    sid = (msg or {}).get("session_id")
    status, sessions = _req_json(client.base, "GET", "/api/sessions", headers=h)
    c.check("tenant session visible", status == 200 and any(x["id"] == sid for x in sessions or []))
    status, _ = _req_json(client.base, "GET", f"/api/sessions/{sid}")
    c.eq("tenant session isolated from default", status, 404)
    status, logs = _req_json(client.base, "GET", "/api/logs", headers=h)
    c.check("tenant audit isolated", status == 200 and bool(logs) and all(x.get("tenant_id") == "e2e-tenant" for x in logs))

    c.section("HTTP: Action Gateway")
    status, cat = _req_json(client.base, "GET", "/api/actions", headers=h)
    names = {a["name"] for a in (cat or {}).get("catalog", [])}
    c.check("action catalog", status == 200 and {"notify_enterprise", "create_followup_task"} <= names, str(names))
    status, act = _req_json(client.base, "POST", "/api/actions/notify_enterprise/request", {"params": {"enterprise": "西安长安客运有限公司", "message": "E2E 督办"}, "reason": "E2E"}, headers={**h, "X-Role-Id": "province"})
    c.check("action request pending", status == 200 and (act or {}).get("status") == "pending")
    rid = (act or {}).get("id")
    status, _ = _req_json(client.base, "POST", f"/api/actions/{rid}/approve", {"approve": True}, headers={**h, "X-Role-Id": "province"})
    c.eq("action approve requires admin", status, 403)
    status, act = _req_json(client.base, "POST", f"/api/actions/{rid}/approve", {"approve": True, "comment": "同意"}, headers={**h, "X-Role-Id": "admin"})
    c.check("action approved", status == 200 and (act or {}).get("status") == "approved")
    status, act = _req_json(client.base, "POST", f"/api/actions/{rid}/execute", {}, headers={**h, "X-Role-Id": "admin"})
    c.check("action executed", status == 200 and (act or {}).get("status") == "executed" and (act or {}).get("result", {}).get("ok") is True)
    status, act = _req_json(client.base, "POST", f"/api/actions/{rid}/rollback", {}, headers={**h, "X-Role-Id": "admin"})
    c.check("action rolled back", status == 200 and (act or {}).get("status") == "rolled_back")
    status, tx = _req_json(client.base, "POST", "/api/ask", {"question": "帮我订一张去北京的机票", "role_id": "province"}, headers=h)
    c.check("transaction still refused", status == 200 and (tx or {}).get("status") == "refused" and (tx or {}).get("trace", {}).get("decision") == "out_of_scope")
    status, jimu = client.json("GET", "/api/integrations/jimu")
    c.check("jimu config enabled", status == 200 and jimu.get("enabled") is True and jimu.get("report_id") == "rpt-e2e", str(jimu))


def _sse_roundtrip(base: str, token: str) -> tuple[str, dict]:
    parsed = urllib.parse.urlparse(base)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=20)
    conn.request("GET", "/mcp/sse", headers={"Authorization": f"Bearer {token}", "Accept": "text/event-stream"})
    resp = conn.getresponse()
    endpoint = ""
    while True:
        line = resp.readline().decode("utf-8", errors="replace").strip()
        if line.startswith("data:"):
            endpoint = line.split("data:", 1)[1].strip()
            break
    status, _ = _req_json(base, "POST", endpoint, {"jsonrpc": "2.0", "id": 77, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, headers={"Authorization": f"Bearer {token}"})
    got = {}
    while True:
        line = resp.readline().decode("utf-8", errors="replace").strip()
        if line.startswith("data:"):
            got = json.loads(line.split("data:", 1)[1])
            break
    conn.close()
    return endpoint, {"post_status": status, "response": got}


def run_mcp_oauth_checks(c: Checker, client: HttpClient) -> None:
    c.section("HTTP: MCP OAuth / SSE / stdio bridge")
    status, _ = client.json("GET", "/mcp")
    c.eq("mcp requires bearer", status, 401)
    status, meta = client.json("GET", "/.well-known/oauth-protected-resource")
    c.check("oauth protected resource metadata", status == 200 and meta.get("resource", "").endswith("/mcp"))
    status, tok = client.json("POST", "/api/oauth/token", {"grant_type": "client_credentials", "client_id": "e2e-mcp", "client_secret": "e2e-mcp-secret", "tenant_id": "e2e-tenant"})
    c.check("oauth token issued", status == 200 and tok.get("token_type") == "Bearer" and tok.get("tenant_id") == "e2e-tenant")
    token = (tok or {}).get("access_token", "")
    h = {"Authorization": f"Bearer {token}"}
    status, info = _req_json(client.base, "GET", "/mcp", headers=h)
    c.check("mcp info with bearer", status == 200 and (info or {}).get("tenant_id") == "e2e-tenant" and (info or {}).get("auth_required") is True)
    status, rpc = _req_json(client.base, "POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers=h)
    c.check("mcp tools list with bearer", status == 200 and len((rpc or {}).get("result", {}).get("tools", [])) == 5)
    status, rpc = _req_json(client.base, "POST", "/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "zhiwen_get_pack", "arguments": {}}}, headers=h)
    payload = json.loads(rpc["result"]["content"][0]["text"]) if status == 200 else {}
    c.check("mcp token tenant isolation", payload.get("id") == "t-e2e-tenant-pack-demo", str(payload.get("id")))
    endpoint, sse = _sse_roundtrip(client.base, token)
    c.check("mcp sse endpoint event", endpoint.startswith("/mcp/messages?session_id="), endpoint)
    c.check("mcp sse message roundtrip", sse["post_status"] == 202 and sse["response"].get("id") == 77 and sse["response"].get("result", {}).get("serverInfo", {}).get("name") == "zhiwen", str(sse)[:200])
    lines = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
    ]
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "mcp_stdio.py"), "--url", client.base + "/mcp", "--token", token],
        input="\n".join(lines) + "\n", capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40, cwd=str(ROOT), env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    out = []
    try:
        out = [json.loads(x) for x in proc.stdout.strip().splitlines() if x.strip()]
    except Exception:
        out = []
    c.check("mcp stdio bridge real server", proc.returncode == 0 and len(out) == 2 and out[0].get("result", {}).get("serverInfo", {}).get("name") == "zhiwen" and len(out[1].get("result", {}).get("tools", [])) == 5, (proc.stderr or proc.stdout or "")[:200])


def run_real_llm_checks(c: Checker, client: HttpClient, local_db: Path) -> None:
    c.section("HTTP: real LLM E2E (key read from local app.db, never printed)")
    if not local_db.exists():
        c.skip("real LLM", "local data/app.db not found")
        return
    import sqlite3
    conn = sqlite3.connect(f"file:{local_db.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM settings").fetchall()}
    finally:
        conn.close()
    base_url = (rows.get("llm_base_url") or "").strip()
    model = (rows.get("llm_model") or "").strip()
    api_key = (rows.get("llm_api_key") or "").strip()
    if not (base_url and model and api_key):
        c.skip("real LLM", "local app.db has no complete LLM configuration")
        return
    try:
        status, _ = client.json("PUT", "/api/settings", {"base_url": base_url, "model": model, "api_key": api_key, "mode": "auto"})
        c.eq("real LLM settings saved", status, 200)
        status, test = client.json("POST", "/api/settings/test")
        c.check("real LLM connection test", status == 200 and test.get("ok") is True, str(test)[:160])
        status, msg = client.json("POST", "/api/ask", {"question": "各月报警总数环比增长率", "role_id": "province", "force": "llm_sql"})
        c.check("real LLM llm_sql answer", status == 200 and msg.get("status") == "ok" and msg.get("row_count", 0) >= 1 and (msg.get("engine") in ("llm", "llm_sql") or msg.get("path") == "llm_sql"), f"status={msg.get('status')} path={msg.get('path')} engine={msg.get('engine')} rows={msg.get('row_count')} err={str(msg.get('error'))[:120]}")
        status, tx = client.json("POST", "/api/ask", {"question": "帮我订一张去北京的机票", "role_id": "province"})
        c.check("real LLM transaction refused", status == 200 and tx.get("status") == "refused" and tx.get("trace", {}).get("decision") == "out_of_scope")
    finally:
        client.json("PUT", "/api/settings", {"api_key": "__clear__", "mode": "local"})


def run_search_ops_http_checks(c: Checker, client: HttpClient) -> None:
    c.section("HTTP: document knowledge base / search ops")
    status, doc = client.json("POST", "/api/documents", {
        "title": "E2E 知识文档",
        "filename": "e2e-knowledge.md",
        "content_type": "text/markdown",
        "content": "# E2E 知识文档\n\nE2E 文档全文检索关键词：西安市第一医院 2026 年门诊人次持续增长。\n\n第二段：药占比口径说明与文档直达验证。",
        "category": "E2E 测试文档",
        "tags": "E2E,知识库",
    })
    c.check("document upload", status == 200 and doc.get("id", "").startswith("doc-") and doc.get("chunk_count", 0) >= 1, str(doc)[:200])
    doc_id = doc.get("id", "")
    status, docs = client.json("GET", "/api/documents?q=" + urllib.parse.quote("E2E 知识文档"))
    c.check("document list", status == 200 and any(d.get("id") == doc_id for d in docs.get("documents", [])), str(docs)[:200])
    status, detail = client.json("GET", f"/api/documents/{doc_id}")
    c.check("document detail", status == 200 and "E2E 文档全文检索关键词" in detail.get("text", "") and len(detail.get("chunks", [])) >= 1, str(detail)[:200])
    status, uni = client.json("GET", "/api/search/universal?q=" + urllib.parse.quote("E2E 文档全文检索关键词") + "&kind=document")
    hit = next((x for x in uni.get("results", []) if x.get("title") == "E2E 知识文档"), {})
    c.check("document universal search", status == 200 and hit.get("kind") == "document" and hit.get("link", "").startswith(f"/#/doc/{doc_id}?q="), str(uni)[:240])
    status, multi = client.json("GET", "/api/search/multi?q=" + urllib.parse.quote("E2E 文档全文检索关键词") + "&engines=knowledge&kind=document")
    c.check("document multi search", status == 200 and any(x.get("title") == "E2E 知识文档" for x in multi.get("results", [])), str(multi)[:240])
    status, cat = client.json("GET", "/api/catalog")
    c.check("catalog documents stats", status == 200 and cat.get("stats", {}).get("documents", 0) >= 1 and any(k.get("id") == "document" for k in cat.get("kinds", [])), str(cat.get("stats"))[:200])
    status, tmp = client.json("POST", "/api/documents", {"title": "E2E 临时文档", "filename": "tmp.txt", "content": "临时文档删除测试"})
    tmp_id = tmp.get("id", "")
    status_del, _ = client.json("DELETE", f"/api/documents/{tmp_id}")
    status_gone, _ = client.json("GET", f"/api/documents/{tmp_id}")
    c.check("document delete", status == 200 and status_del == 200 and status_gone == 404, f"{status} {status_del} {status_gone}")

    status, syn = client.json("POST", "/api/search/synonyms", {"term": "医院", "synonyms": ["医疗机构", "卫生院"]})
    syn_id = syn.get("id")
    status, syn_search = client.json("GET", "/api/search/universal?q=" + urllib.parse.quote("医疗机构") + "&limit=100")
    c.check("synonym expands search", status == 200 and any(x.get("title") == "西安市第一医院" and x.get("kind") == "entity" for x in syn_search.get("results", [])), str(syn_search)[:240])
    status_del, _ = client.json("DELETE", f"/api/search/synonyms/{syn_id}")
    c.check("synonym delete", status == 200 and status_del == 200)

    status, extra = client.json("POST", "/api/search/extras", {"title": "E2E 自定义收录", "url": "https://example.com/e2e-extra", "category": "E2E 分类", "description": "自定义收录测试", "tags": "E2E,测试"})
    extra_id = extra.get("id", "")
    status, extra_search = client.json("GET", "/api/search/universal?q=" + urllib.parse.quote("E2E 自定义收录") + "&kind=external")
    c.check("custom external source searchable", status == 200 and any(x.get("title") == "E2E 自定义收录" and x.get("link") == "https://example.com/e2e-extra" for x in extra_search.get("results", [])), str(extra_search)[:240])
    status_del, _ = client.json("DELETE", f"/api/search/extras/{extra_id}")
    c.check("custom external source delete", status == 200 and status_del == 200)

    status, pin = client.json("POST", "/api/search/pins", {"query": "E2E 置顶词", "title": "E2E 置顶结果", "url": "https://example.com/e2e-pin", "description": "置顶测试"})
    pin_id = pin.get("id")
    status, pinned = client.json("GET", "/api/search/multi?q=" + urllib.parse.quote("E2E 置顶词") + "&engines=keyword")
    first = (pinned.get("results") or [{}])[0]
    c.check("pinned result first", status == 200 and first.get("title") == "E2E 置顶结果" and first.get("pinned") is True, str(pinned)[:240])
    status_del, _ = client.json("DELETE", f"/api/search/pins/{pin_id}")
    c.check("pinned result delete", status == 200 and status_del == 200)

    status, click = client.json("POST", "/api/search/click", {"query": "E2E 知识文档", "entry_id": f"document:{doc_id}:1", "kind": "document", "title": "E2E 知识文档", "link": f"/#/doc/{doc_id}"})
    c.check("search click recorded", status == 200 and click.get("ok") is True)
    status, zero = client.json("GET", "/api/search/multi?q=" + urllib.parse.quote("zzzz-no-such-e2e-query-xyz") + "&engines=keyword")
    status, analytics = client.json("GET", "/api/search/analytics?days=7")
    c.check("search analytics totals", status == 200 and analytics.get("total_searches", 0) >= 1 and analytics.get("clicks", 0) >= 1, str(analytics)[:240])
    c.check("search analytics top queries", any(x.get("query") == "E2E 文档全文检索关键词" for x in analytics.get("top_queries", [])), str(analytics.get("top_queries"))[:240])
    c.check("search analytics zero result", any(x.get("query") == "zzzz-no-such-e2e-query-xyz" for x in analytics.get("zero_result_queries", [])), str(analytics.get("zero_result_queries"))[:240])
    c.check("search analytics top clicked", any(x.get("title") == "E2E 知识文档" for x in analytics.get("top_clicked", [])), str(analytics.get("top_clicked"))[:240])


def run_delivery_http_checks(c: Checker, client: HttpClient) -> None:
    c.section("HTTP: project delivery center")
    st, ov = client.json("GET", "/api/delivery/overview")
    c.check("delivery overview api", st == 200 and "向南科技" in ov.get("project", {}).get("name", "") and len(ov.get("stages", [])) == 5 and len(ov.get("deliverables", [])) >= 8, str(ov)[:240])
    c.check("delivery overview metrics", st == 200 and ov.get("metrics", {}).get("engines") == 9 and ov.get("metrics", {}).get("scenarios") == 13 and ov.get("metrics", {}).get("admin_modules") == 18, str(ov.get("metrics"))[:200])
    c.check("delivery overview quick start and demo", st == 200 and len(ov.get("quick_start", [])) == 3 and len(ov.get("demo_script", [])) == 5)
    c.check("delivery overview human checks", st == 200 and len(ov.get("human_checks", [])) == 11 and sum(1 for h in ov.get("human_checks", []) if h.get("status") == "passed") == 10, str(ov.get("human_checks", []))[:240])
    c.check("delivery overview engine independent", st == 200 and len(ov.get("engine_delivery", [])) >= 4 and ov.get("engine", {}).get("business_agnostic") is True and any(e.get("where") == "/api/engine/decide" for e in ov.get("engine_delivery", [])), str(ov.get("engine_delivery", []))[:240])
    st, headers, raw = client.request("GET", "/api/delivery/package")
    content_type = headers.get("Content-Type") or headers.get("content-type") or ""
    disposition = headers.get("Content-Disposition") or headers.get("content-disposition") or ""
    c.check("delivery package api", st == 200 and content_type.startswith("application/zip") and "zhiwen-delivery-4.0.0.zip" in disposition, str(headers)[:200])
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = set(zf.namelist())
            expected = {"README.md", "01-项目计划.md", "02-验收清单.md", "03-演示脚本.md", "04-上线检查清单.md", "05-真人验收脚本.md", "06-企业级决策引擎.md", "config-pack.json", "manifest.json"}
            c.check("delivery package contents", expected.issubset(names), str(names))
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            c.check("delivery package manifest", manifest.get("version") == "4.0.0" and len(manifest.get("files", [])) == 8, str(manifest)[:200])
            all_text = "\n".join(zf.read(n).decode("utf-8", errors="ignore") for n in names)
            c.check("delivery package no secrets", "sk-" not in all_text and "api_key" not in all_text and "password=" not in all_text)
    except Exception as exc:
        c.check("delivery package zip readable", False, repr(exc))


def run_http_checks(c: Checker, client: HttpClient, secret_mode: bool = False) -> None:
    c.section("HTTP: health / capabilities / settings")
    status, health = client.json("GET", "/api/health")
    c.eq("health 200", status, 200)
    c.eq("health status ok", health.get("status"), "ok")
    c.eq("active pack is pack-demo", health.get("active_pack", {}).get("id"), "pack-demo")
    c.check("temp env has no LLM key", health.get("llm", {}).get("available") is False)
    status, caps = client.json("GET", "/api/engine/capabilities")
    c.eq("capabilities 200", status, 200)
    c.check("capabilities 5 groups", len(caps.get("capabilities", [])) == 5)
    c.check("capabilities >=6 systems", len(caps.get("systems", [])) >= 6)
    c.check("capabilities >=5 integration modes", len(caps.get("integration_modes", [])) >= 5)
    c.check("capabilities pack metrics >=24", caps.get("pack", {}).get("metrics", 0) >= 24)
    c.check("capabilities plugins >=13", len(caps.get("plugins", [])) >= 13)
    c.check("capabilities scenarios ==13", caps.get("scenario_count") == 13 and len(caps.get("scenarios", [])) == 13)
    c.check("capabilities submodules >=2", len(caps.get("submodules", [])) >= 2)
    c.check("capabilities catalog", caps.get("catalog", {}).get("total_entries", 0) > 1000 and any(s.get("route") == "/search" for s in caps.get("systems", [])))

    c.section("HTTP: business-agnostic decision engine")
    status, manifest = client.json("GET", "/api/engine/manifest")
    c.check("engine manifest 200", status == 200 and manifest.get("business_agnostic") is True and manifest.get("no_business_ui_required") is True, str(manifest)[:240])
    c.check("engine manifest endpoints", any(e.get("path") == "/api/engine/decide" for e in manifest.get("endpoints", [])) and "query" in manifest.get("input_schema", {}).get("properties", {}))
    status, decided = client.json("POST", "/api/engine/decide", {"query": "西安市第一医院", "role_id": "province"})
    c.check("engine decide search", status == 200 and decided.get("decision") == "search" and decided.get("total", 0) >= 1 and len(decided.get("links", [])) >= 1 and decided.get("trace", {}).get("business_pack_required") is False, str(decided)[:240])
    status, refused = client.json("POST", "/api/engine/decide", {"query": "帮我订一张去北京的机票"})
    c.check("engine decide refuses transaction", status == 200 and refused.get("decision") == "refuse" and refused.get("reason") == "out_of_scope" and refused.get("results") == [], str(refused)[:240])
    status, empty = client.json("POST", "/api/engine/decide", {"query": "zzzzqqqxyz", "include_web": False})
    c.check("engine decide empty recovery", status == 200 and empty.get("decision") == "empty" and "broaden_query" in empty.get("recovery", []), str(empty)[:240])

    c.section("HTTP: universal catalog / search / link")
    status, cat = client.json("GET", "/api/catalog")
    c.check("catalog 200", status == 200 and cat.get("stats", {}).get("scenarios") == 13 and cat.get("stats", {}).get("total_entries", 0) > 1000, str(cat.get("stats"))[:200])
    kinds = {k["id"]: k["count"] for k in cat.get("kinds", [])}
    c.check("catalog kinds", all(kinds.get(k, 0) > 0 for k in ("scenario", "metric", "entity", "knowledge", "faq", "api", "module", "submodule", "external")), str(kinds))
    c.check("catalog hot queries", len(cat.get("hot_queries", [])) >= 6 and any("各年级" in q for q in cat.get("hot_queries", [])))
    status, sr = client.json("GET", "/api/search/universal?q=" + urllib.parse.quote("西安市第一医院"))
    top = (sr.get("results") or [{}])[0]
    c.check("universal search entity link", status == 200 and top.get("kind") == "entity" and top.get("pack_id") == "pack-healthcare" and top.get("link") == "/#/sub/hospital/H01", str(top)[:200])
    status, sr2 = client.json("GET", "/api/search/universal?q=" + urllib.parse.quote("2026年各年级的平均分"))
    metric = next((x for x in (sr2.get("results") or []) if x.get("kind") == "metric" and x.get("title") == "平均分"), {})
    c.check("universal search metric question", status == 200 and metric.get("pack_id") == "pack-education" and metric.get("question") == "2026年各年级的平均分", str(metric)[:200])
    status, ext = client.json("GET", "/api/search/universal?q=" + urllib.parse.quote("外部") + "&kind=external")
    c.check("universal search external links", status == 200 and len(ext.get("results", [])) >= 10 and all(x.get("link", "").startswith("https://") for x in ext.get("results", [])))
    status, sug = client.json("GET", "/api/search/suggest?q=" + urllib.parse.quote("西安"))
    c.check("universal suggest", status == 200 and len(sug.get("suggestions", [])) >= 1)
    status, reindex = client.json("POST", "/api/catalog/reindex")
    c.check("catalog reindex", status == 200 and reindex.get("ok") is True and reindex.get("stats", {}).get("scenarios") == 13)
    status, settings = client.json("GET", "/api/settings")
    c.eq("settings 200", status, 200)
    status, updated = client.json("PUT", "/api/settings", {"mode": "local"})
    c.eq("settings mode local", updated.get("mode"), "local")
    status, updated = client.json("PUT", "/api/settings", {"api_key": "sk-e2e-temp-key"})
    c.check("settings api key masked", updated.get("api_key_set") is True and "sk-e2e-temp-key" not in json.dumps(updated))
    status, updated = client.json("PUT", "/api/settings", {"api_key": "__clear__"})
    c.check("settings api key cleared", updated.get("api_key_set") is False)

    c.section("HTTP: ask / session / report / CSV / feedback")
    status, msg = client.json("POST", "/api/ask", {"question": "2026年各市的报警总数", "role_id": "province"})
    c.eq("ask metric 200", status, 200)
    c.check("ask metric ok", msg.get("status") == "ok" and msg.get("path") == "metric", str(msg)[:200])
    c.eq("ask metric rows 10", msg.get("row_count"), 10)
    c.check("ask metric has SQL/insight", "SELECT" in (msg.get("sql") or "").upper() and bool(msg.get("insight")))
    sid = msg.get("session_id")
    mid = msg.get("id")
    status, sess = client.json("GET", f"/api/sessions/{sid}")
    c.check("session persisted", status == 200 and len(sess.get("messages", [])) == 1)
    status, follow = client.json("POST", "/api/ask", {"question": "那按报警类型看呢", "session_id": sid, "role_id": "province"})
    c.check("follow-up ok", status == 200 and follow.get("status") == "ok" and follow.get("path") == "metric" and follow.get("row_count", 0) >= 5)
    c.eq("follow-up same session", follow.get("session_id"), sid)
    status, headers, report = client.text("GET", f"/api/messages/{mid}/report")
    c.check("message report 200 markdown", status == 200 and "text/markdown" in headers.get("content-type", ""))
    c.check("message report content", "智问问数报告" in report and "2026年各市的报警总数" in report and "## 数据" in report and "西安市" in report and "```sql" in report and "## 溯源" in report)
    status, headers, sreport = client.text("GET", f"/api/sessions/{sid}/report")
    c.check("session report content", status == 200 and "智问会话报告" in sreport and "那按报警类型看呢" in sreport)
    status, headers, csv_text = client.text("GET", f"/api/messages/{mid}/export")
    c.check("CSV export BOM + data", status == 200 and csv_text.startswith("\ufeff") and "西安市" in csv_text)
    status, fb = client.json("POST", f"/api/messages/{mid}/feedback", {"rating": 1, "comment": "e2e"})
    c.check("feedback rating ok", status == 200 and fb.get("ok") is True)
    status, missing = client.json("GET", "/api/messages/no-such/report")
    c.eq("missing report 404", status, 404)

    c.section("HTTP: transaction boundary / gaps")
    status, tx = client.json("POST", "/api/ask", {"question": "帮我订一张去北京的机票", "role_id": "province"})
    c.check("transaction refused", status == 200 and tx.get("status") == "refused" and tx.get("path") == "refuse" and tx.get("trace", {}).get("decision") == "out_of_scope")
    c.check("transaction matched", bool(tx.get("trace", {}).get("transaction", {}).get("matched")))
    status, gaps = client.json("GET", "/api/gaps?status=open")
    gap = next((g for g in gaps if g.get("question") == "帮我订一张去北京的机票"), None)
    c.check("transaction gap recorded", gap is not None and gap.get("reason") == "transaction")
    if gap:
        status, dismissed = client.json("POST", f"/api/gaps/{gap['id']}/dismiss")
        c.check("gap dismiss ok", status == 200 and dismissed.get("ok") is True)

    c.section("HTTP: roles / row-level / masking / retail")
    status, city = client.json("POST", "/api/ask", {"question": "2026年各市的报警总数", "role_id": "city"})
    c.check("city role row-level", status == 200 and city.get("row_count") == 1 and city.get("rows", [[None]])[0][0] == "西安市")
    status, ent = client.json("POST", "/api/ask", {"question": "2026年各市的报警总数", "role_id": "enterprise"})
    ent_total = sum(row[1] for row in ent.get("rows", []) if len(row) > 1)
    prov_total = sum(row[1] for row in msg.get("rows", []) if len(row) > 1)
    c.check("enterprise role row-level", status == 200 and 0 < ent.get("row_count", 0) < 10 and ent_total < prov_total and "enterprise_name" in (ent.get("sql") or ""), f"rows={ent.get('row_count')} total={ent_total}/{prov_total}")
    status, detail = client.json("POST", "/api/ask", {"question": "2026年11月西安市的疲劳驾驶报警明细", "role_id": "enterprise"})
    masked = detail.get("trace", {}).get("masked_columns") or []
    c.check("enterprise plate masked", status == 200 and detail.get("status") == "ok" and "车牌号" in masked and any("****" in str(cell) for row in detail.get("rows", []) for cell in row), str(masked))
    status, denied = client.json("POST", "/api/ask", {"question": "查询企业档案：西安秦川危运有限公司", "role_id": "enterprise"})
    c.check("cross-enterprise API denied", status == 200 and denied.get("status") == "refused")
    status, retail_hq = client.json("POST", "/api/ask", {"question": "2026年各品类的销售额", "role_id": "hq", "pack_id": "pack-retail"})
    c.check("retail hq metric", status == 200 and retail_hq.get("status") == "ok" and retail_hq.get("row_count") == 5)
    status, retail_store = client.json("POST", "/api/ask", {"question": "2026年各门店的销售额", "role_id": "store", "pack_id": "pack-retail"})
    c.check("retail store row-level", status == 200 and retail_store.get("row_count") == 1 and retail_store.get("rows", [[None]])[0][0] == "钟楼店")
    status, maint = client.json("POST", "/api/ask", {"question": "2026年各车间的维修费用", "role_id": "all", "pack_id": "pack-maintenance"})
    c.check("maintenance metric", status == 200 and maint.get("status") == "ok" and maint.get("row_count") == 4)
    status, maint_role = client.json("POST", "/api/ask", {"question": "2026年各车间的维修费用", "role_id": "workshop1", "pack_id": "pack-maintenance"})
    c.check("maintenance row-level", status == 200 and maint_role.get("row_count") == 1 and maint_role.get("rows", [[None]])[0][0] == "一号车间")
    status, maint_api = client.json("POST", "/api/ask", {"question": "冲压机A现在状态如何？", "role_id": "all", "pack_id": "pack-maintenance"})
    c.check("maintenance API", status == 200 and maint_api.get("path") == "api" and maint_api.get("status") == "ok")
    status, gov = client.json("POST", "/api/ask", {"question": "2026年各区县的工单数", "role_id": "all", "pack_id": "pack-gov"})
    c.check("gov metric", status == 200 and gov.get("status") == "ok" and gov.get("row_count") == 10)
    status, gov_role = client.json("POST", "/api/ask", {"question": "2026年各区县的工单数", "role_id": "yanta", "pack_id": "pack-gov"})
    c.check("gov row-level", status == 200 and gov_role.get("row_count") == 1 and gov_role.get("rows", [[None]])[0][0] == "雁塔区")
    status, gov_api = client.json("POST", "/api/ask", {"question": "查一下工单 T20260001 的进度", "role_id": "all", "pack_id": "pack-gov"})
    c.check("gov API", status == 200 and gov_api.get("path") == "api" and gov_api.get("status") == "ok")
    status, bad_role = client.json("POST", "/api/ask", {"question": "2026年各市的报警总数", "role_id": "no-such-role"})
    c.eq("unknown role 400", status, 400)
    status, bad_role2 = client.json("POST", "/api/ask", {"question": "2026年各市的报警总数", "role_id": "province", "pack_id": "pack-retail"})
    c.eq("role not in pack 400", status, 400)

    c.section("HTTP: search API / search boundary")
    status, s1 = client.json("POST", "/api/search", {"query": "西安长安客运有限公司", "role_id": "province"})
    c.check("search entity", status == 200 and s1.get("total", 0) >= 1 and any(b.get("kind") == "entity" for b in s1.get("blocks", [])))
    status, s2 = client.json("POST", "/api/search", {"query": "两客一危", "role_id": "province"})
    kinds2 = [b.get("kind") for b in s2.get("blocks", [])]
    c.check("search knowledge+metric", status == 200 and "knowledge" in kinds2 and "metric" in kinds2)
    status, s3 = client.json("POST", "/api/search", {"query": "哪里看监管大屏？", "role_id": "province"})
    c.check("search module", status == 200 and any(b.get("kind") == "module" for b in s3.get("blocks", [])))
    status, s4 = client.json("POST", "/api/search", {"query": "帮我订一张去北京的机票", "role_id": "province"})
    c.check("search transaction refused", status == 200 and s4.get("status") == "refused" and s4.get("total") == 0)
    status, s5 = client.json("POST", "/api/search", {"query": "什么是客单价？", "role_id": "province"})
    c.check("search cross-pack suggestion", status == 200 and any(b.get("kind") == "pack" for b in s5.get("blocks", [])))
    status, s6 = client.json("POST", "/api/search", {"query": "宝鸡延运危运有限公司", "role_id": "city"})
    c.check("search role filter", status == 200 and not any(b.get("kind") == "entity" for b in s6.get("blocks", [])))
    status, s7 = client.json("POST", "/api/search", {"query": "   "})
    c.eq("search empty 400", status, 400)

    c.section("HTTP: evaluation (traffic / retail / search)")
    status, ev1 = client.json("POST", "/api/eval/run", {"mode": "local", "pack_id": "pack-demo"}, timeout=180)
    c.check("eval traffic 35/35", status == 200 and ev1.get("total") == 35 and ev1.get("passed") == 35 and ev1.get("accuracy") == 100.0 and ev1.get("pack_id") == "pack-demo", str(ev1)[:200])
    status, ev2 = client.json("POST", "/api/eval/run", {"mode": "local", "pack_id": "pack-retail"}, timeout=180)
    c.check("eval retail 13/13", status == 200 and ev2.get("total") == 13 and ev2.get("passed") == 13 and ev2.get("accuracy") == 100.0 and ev2.get("pack_id") == "pack-retail", str(ev2)[:200])
    status, ev3 = client.json("POST", "/api/eval/run", {"mode": "local", "pack_id": "pack-maintenance"}, timeout=180)
    c.check("eval maintenance 15/15", status == 200 and ev3.get("total") == 15 and ev3.get("passed") == 15 and ev3.get("accuracy") == 100.0 and ev3.get("pack_id") == "pack-maintenance", str(ev3)[:200])
    status, ev4 = client.json("POST", "/api/eval/run", {"mode": "local", "pack_id": "pack-gov"}, timeout=180)
    c.check("eval gov 16/16", status == 200 and ev4.get("total") == 16 and ev4.get("passed") == 16 and ev4.get("accuracy") == 100.0 and ev4.get("pack_id") == "pack-gov", str(ev4)[:200])
    status, last_retail = client.json("GET", "/api/eval/last?pack_id=pack-retail")
    c.check("eval last filtered by pack", status == 200 and last_retail.get("pack_id") == "pack-retail" and last_retail.get("passed") == 13)
    status, hist_retail = client.json("GET", "/api/eval/history?pack_id=pack-retail")
    c.check("eval history filtered by pack", status == 200 and len(hist_retail) >= 1 and all(h.get("pack_id") == "pack-retail" for h in hist_retail))
    status, cases_retail = client.json("GET", "/api/eval/cases?pack_id=pack-retail")
    c.check("eval cases filtered by pack", status == 200 and len(cases_retail) == 13)
    status, ev_missing = client.json("POST", "/api/eval/run", {"mode": "local", "pack_id": "pack-missing"})
    c.eq("eval unknown pack 404", status, 404)
    status, sev = client.json("POST", "/api/eval/search", {}, timeout=180)
    c.check("search eval 16/16", status == 200 and sev.get("total") == 16 and sev.get("passed") == 16 and sev.get("accuracy") == 100.0, str(sev)[:200])
    status, sev_last = client.json("GET", "/api/eval/search/last")
    c.check("search eval last", status == 200 and sev_last.get("total") == 16 and sev_last.get("passed") == 16)

    c.section("HTTP: pack lifecycle / dashboard / submodules / mock APIs")
    status, exported = client.json("GET", "/api/packs/pack-demo/export")
    c.check("pack export", status == 200 and exported.get("id") == "pack-demo" and len(exported.get("metrics", [])) >= 24)
    status, validated = client.json("POST", "/api/packs/pack-demo/validate")
    c.check("pack validate", status == 200 and validated.get("ok") is True)
    status, snap = client.json("POST", "/api/packs/pack-demo/snapshot", {"note": "e2e snapshot"})
    c.check("pack snapshot", status == 200 and snap.get("version_id"))
    status, snaps = client.json("GET", "/api/packs/pack-demo/snapshots")
    c.check("pack snapshots list", status == 200 and any(s.get("id") == snap.get("version_id") for s in snaps))
    status, restored = client.json("POST", "/api/packs/pack-demo/restore", {"version_id": snap.get("version_id")})
    c.check("pack restore", status == 200 and restored.get("ok") is True)
    status, imported = client.json("POST", "/api/packs/import", {"pack": exported, "activate": False, "name": "E2E 复制包"})
    new_pack_id = imported.get("pack_id") if isinstance(imported, dict) else None
    c.check("pack import", status == 200 and bool(new_pack_id) and new_pack_id != "pack-demo", str(imported)[:200])
    if new_pack_id:
        status, _ = client.json("POST", f"/api/packs/{new_pack_id}/activate")
        c.eq("pack activate imported", status, 200)
        status, copied_ask = client.json("POST", "/api/ask", {"question": "2026年各市的报警总数", "role_id": "province"})
        c.check("imported pack answers", status == 200 and copied_ask.get("status") == "ok" and copied_ask.get("row_count") == 10)
        status, _ = client.json("POST", "/api/packs/pack-demo/activate")
        c.eq("restore active pack-demo", status, 200)
    status, dash = client.json("GET", "/api/dashboard")
    c.check("dashboard data", status == 200 and bool(dash.get("kpis")) and len(dash.get("monthly_trend", [])) > 0 and len(dash.get("region_ranking", [])) > 0)
    status, veh = client.json("GET", "/api/sub/vehicle/V00002")
    c.check("vehicle submodule", status == 200 and bool(veh.get("vehicle")))
    status, ent_sub = client.json("GET", "/api/sub/enterprise/E001")
    c.check("enterprise submodule", status == 200 and bool(ent_sub.get("enterprise")))
    status, mock = client.json("GET", "/mock-api/vehicle_location?plate=" + urllib.parse.quote("陕A00001"))
    c.check("mock API vehicle_location", status == 200 and mock.get("ok") is True)
    status, mock404 = client.json("GET", "/mock-api/not_exists")
    c.eq("mock API unknown 404", status, 404)

    c.section("HTTP: plugins / generic submodules / data ingestion")
    status, plist = client.json("GET", "/api/plugins")
    pids = {p.get("id") for p in plist or []}
    expected_plugins = {"plugin-transport", "plugin-retail", "plugin-maintenance", "plugin-gov", "plugin-energy", "plugin-healthcare", "plugin-education", "plugin-tourism", "plugin-agriculture", "plugin-logistics", "plugin-community", "plugin-restaurant", "plugin-ecommerce"}
    c.check("plugins list includes 13 builtin + directory", status == 200 and expected_plugins <= pids, str(pids))
    status, pschema = client.json("GET", "/api/plugins/schema")
    c.check("plugin schema", status == 200 and "schema" in (pschema or {}) and "endpoints" in (pschema or {}))
    status, energy_metric = client.json("POST", "/api/ask", {"question": "2026年各园区的总能耗", "role_id": "all", "pack_id": "pack-energy"})
    c.check("energy plugin metric", status == 200 and energy_metric.get("status") == "ok" and energy_metric.get("row_count") == 4, str(energy_metric)[:160])
    status, energy_api = client.json("POST", "/api/ask", {"question": "西安高新能源园现在负荷如何？", "role_id": "all", "pack_id": "pack-energy"})
    c.check("energy plugin API", status == 200 and energy_api.get("path") == "api" and energy_api.get("status") == "ok")
    status, ev_energy = client.json("POST", "/api/eval/run", {"mode": "local", "pack_id": "pack-energy"}, timeout=180)
    c.check("eval energy 9/9", status == 200 and ev_energy.get("total") == 9 and ev_energy.get("passed") == 9 and ev_energy.get("accuracy") == 100.0, str(ev_energy)[:160])
    status, subs = client.json("GET", "/api/submodules?pack_id=pack-energy")
    c.check("generic submodule registry", status == 200 and any(s.get("id") == "park" and s.get("type") == "entity" for s in subs or []), str(subs)[:160])
    status, sub_entities = client.json("GET", "/api/submodules/park/entities?pack_id=pack-energy")
    c.check("generic submodule entities", status == 200 and any(e.get("id") == "P01" for e in sub_entities or []))
    status, sub_detail = client.json("GET", "/api/submodules/park/P01?pack_id=pack-energy")
    c.check("generic submodule detail", status == 200 and sub_detail.get("entity", {}).get("label") == "西安高新能源园" and bool(sub_detail.get("related")))
    c.section("HTTP: scenario gallery / 13 scenarios")
    status, scenarios = client.json("GET", "/api/scenarios")
    c.check("scenario gallery 13", status == 200 and len(scenarios or []) == 13, str(scenarios)[:200])
    cats = {s.get("category") for s in scenarios or []}
    c.check("scenario categories cover life+industry", {"交通监管", "零售经营", "设备维保", "政务服务", "能源园区", "医疗健康", "教育校园", "文旅景区", "农业种植", "物流配送", "社区物业", "餐饮连锁", "直播电商"} <= cats, str(cats))
    for pid in DIRECTORY_PACKS:
        sc = next((s for s in scenarios or [] if s.get("id") == pid), {})
        c.check(f"scenario {pid} metadata", sc.get("metrics", 0) >= 8 and sc.get("dimensions", 0) >= 4 and sc.get("benchmark_total") == 9 and bool(sc.get("submodules")), str(sc)[:160])
        status, ev = client.json("POST", "/api/eval/run", {"mode": "local", "pack_id": pid}, timeout=180)
        c.check(f"eval {pid} 9/9", status == 200 and ev.get("total") == 9 and ev.get("passed") == 9 and ev.get("accuracy") == 100.0, str(ev)[:160])
        status, cases = client.json("GET", f"/api/eval/cases?pack_id={pid}")
        api_q = next((x["question"] for x in cases or [] if x.get("expected_path") == "api"), "")
        faq_q = next((x["question"] for x in cases or [] if x.get("expected_path") == "faq"), "")
        status, api_msg = client.json("POST", "/api/ask", {"question": api_q, "role_id": "all", "pack_id": pid})
        c.check(f"{pid} API route", status == 200 and api_msg.get("status") == "ok" and api_msg.get("path") == "api", str(api_msg)[:160])
        status, faq_msg = client.json("POST", "/api/ask", {"question": faq_q, "role_id": "all", "pack_id": pid})
        c.check(f"{pid} FAQ route", status == 200 and faq_msg.get("status") == "ok" and faq_msg.get("path") == "faq", str(faq_msg)[:160])
        status, subs_p = client.json("GET", f"/api/submodules?pack_id={pid}")
        sub = (subs_p or [{}])[0]
        status, ents = client.json("GET", f"/api/submodules/{sub.get('id')}/entities?pack_id={pid}")
        eid = (ents or [{}])[0].get("id")
        status, detail = client.json("GET", f"/api/submodules/{sub.get('id')}/{eid}?pack_id={pid}")
        c.check(f"{pid} submodule detail", status == 200 and bool(detail.get("entity", {}).get("label")), str(detail)[:160])
    csv_text = "region,amount,order_date\n西安,100,2026-01-05\n宝鸡,200,2026-01-06\n西安,150,2026-02-07\n"
    status, ingested = client.json("POST", "/api/datasources/ingest", {"name": "E2E 上传数据", "content": csv_text, "format": "csv", "activate": False})
    ingest_pid = ingested.get("pack_id") if isinstance(ingested, dict) else None
    c.check("data ingestion creates pack", status == 200 and bool(ingest_pid) and ingested.get("row_count") == 3, str(ingested)[:160])
    if ingest_pid:
        status, ing_ask = client.json("POST", "/api/ask", {"question": "按region统计记录数", "role_id": "all", "pack_id": ingest_pid})
        c.check("ingested pack answers", status == 200 and ing_ask.get("status") == "ok" and ing_ask.get("row_count") == 2)
    e2e_plugin = {
        "plugin": {"id": "plugin-e2e", "name": "E2E 声明式插件", "version": "1.0.0", "kind": "business-pack", "description": "e2e", "submodules": [{"id": "city", "name": "城市档案", "type": "entity", "entity_type": "城市", "route": "/sub/city/{id}"}]},
        "pack": {"id": "pack-e2e-plugin", "name": "E2E 插件业务包", "version": "1.0.0", "description": "e2e", "datasource_id": "ds-e2e-plugin",
                 "metrics": [{"name": "金额合计", "aliases": ["金额合计", "金额"], "expression": "SUM(t.amount)", "base_table": "fact_e2e", "format": "number", "unit": "元"}],
                 "dimensions": [{"name": "城市", "aliases": ["城市"], "column_ref": "t.city", "kind": "entity", "values": ["西安", "宝鸡"]}],
                 "routing": {"base_aliases": {"fact_e2e": "t"}, "default_metric": "金额合计", "entities": [{"name": "城市", "table": "fact_e2e", "id_column": "city", "label_column": "city", "param_key": "city", "search_columns": ["city"], "filter_column_ref": "t.city", "detail_route": "/sub/city/{id}", "display_columns": [{"column": "amount", "label": "金额"}]}]},
                 "roles": [{"id": "all", "name": "全部", "row_rules": [], "col_rules": []}]},
        "seed": {"datasource": {"id": "ds-e2e-plugin", "name": "E2E 插件数据源", "file": "plugin-e2e.db"}, "tables": [{"name": "fact_e2e", "csv": "city,amount\n西安,100\n宝鸡,200"}]},
    }
    status, installed = client.json("POST", "/api/plugins/install", e2e_plugin)
    c.check("plugin install API", status == 200 and installed.get("plugin", {}).get("id") == "plugin-e2e", str(installed)[:160])
    status, plug_ask = client.json("POST", "/api/ask", {"question": "金额合计是多少", "role_id": "all", "pack_id": "pack-e2e-plugin"})
    c.check("installed plugin answers", status == 200 and plug_ask.get("status") == "ok")
    status, _ = client.json("POST", "/api/plugins/plugin-e2e/disable")
    c.check("plugin disable", status == 200)
    status, _ = client.json("POST", "/api/plugins/plugin-e2e/enable")
    c.check("plugin enable", status == 200)
    status, _ = client.json("DELETE", "/api/plugins/plugin-e2e")
    c.check("plugin uninstall", status == 200)
    status, _ = client.json("GET", "/api/packs/pack-e2e-plugin/export")
    c.eq("uninstalled plugin pack removed", status, 404)

    c.section("HTTP: read-only MCP")
    status, info = client.json("GET", "/mcp")
    c.check("MCP info", status == 200 and info.get("read_only") is True and set(info.get("tools", [])) >= {"zhiwen_decide", "zhiwen_search", "zhiwen_ask", "zhiwen_list_metrics", "zhiwen_get_pack"})
    def rpc(method, params=None, req_id=1):
        return client.json("POST", "/mcp", {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
    status, init = rpc("initialize", {"protocolVersion": "2025-06-18"})
    c.check("MCP initialize", status == 200 and init.get("result", {}).get("serverInfo", {}).get("name") == "zhiwen")
    status, tools = rpc("tools/list")
    c.check("MCP tools/list", status == 200 and len(tools.get("result", {}).get("tools", [])) == 5)
    status, msearch = rpc("tools/call", {"name": "zhiwen_search", "arguments": {"query": "西安长安客运有限公司", "role_id": "province"}})
    msearch_payload = json.loads(msearch["result"]["content"][0]["text"]) if status == 200 else {}
    c.check("MCP zhiwen_search", msearch_payload.get("total", 0) >= 1 and any(b.get("kind") == "entity" for b in msearch_payload.get("blocks", [])))
    status, mask = rpc("tools/call", {"name": "zhiwen_ask", "arguments": {"question": "2026年各市的报警总数", "role_id": "province"}})
    mask_payload = json.loads(mask["result"]["content"][0]["text"]) if status == 200 else {}
    c.check("MCP zhiwen_ask", mask_payload.get("status") == "ok" and mask_payload.get("path") == "metric" and mask_payload.get("row_count") == 10)
    status, mtx = rpc("tools/call", {"name": "zhiwen_ask", "arguments": {"question": "帮我订一张去北京的机票"}})
    mtx_payload = json.loads(mtx["result"]["content"][0]["text"]) if status == 200 else {}
    c.check("MCP transaction refused", mtx_payload.get("status") == "refused" and mtx_payload.get("trace", {}).get("decision") == "out_of_scope")
    status, mmetrics = rpc("tools/call", {"name": "zhiwen_list_metrics", "arguments": {}})
    mmetrics_payload = json.loads(mmetrics["result"]["content"][0]["text"]) if status == 200 else {}
    c.check("MCP list metrics", len(mmetrics_payload.get("metrics", [])) >= 24)
    status, mpack = rpc("tools/call", {"name": "zhiwen_get_pack", "arguments": {"pack_id": "pack-retail"}})
    mpack_payload = json.loads(mpack["result"]["content"][0]["text"]) if status == 200 else {}
    c.check("MCP get pack", mpack_payload.get("id") == "pack-retail" and mpack_payload.get("counts", {}).get("metrics", 0) >= 10)
    status, _ = client.json("POST", "/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"})
    c.eq("MCP notification 202", status, 202)
    status, batch = client.json("POST", "/mcp", [{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}])
    c.check("MCP batch", status == 200 and isinstance(batch, list) and len(batch) == 2)
    status, err = rpc("unknown/method")
    c.check("MCP unknown method", status == 200 and err.get("error", {}).get("code") == -32601)
    status, headers, raw = client.request("POST", "/mcp", None)
    c.eq("MCP invalid JSON 400", status, 400)

    c.section("HTTP: embed config / static assets")
    status, cfg = client.json("GET", "/api/embed/config")
    if secret_mode:
        c.check("embed config secret mode", status == 200 and cfg.get("secret_configured") is True and cfg.get("demo_mode") is False)
    else:
        c.check("embed config demo mode", status == 200 and cfg.get("secret_configured") is False and cfg.get("demo_mode") is True)
        status, _ = client.json("POST", "/api/embed/session", {"token": "bad"})
        c.eq("embed session rejects without secret", status, 401)
    status, _, sdk = client.text("GET", "/zhiwen-embed.js")
    c.check("embed SDK served", status == 200 and "ZhiWenEmbed" in sdk and "allowedOrigins" in sdk)
    status, _, host = client.text("GET", "/embed-demo.html")
    c.check("embed demo host served", status == 200 and "向南科技" in host and "ZhiWenEmbed.mount" in host)
    status, _, index = client.text("GET", "/")
    c.check("SPA index served", status == 200 and "智问" in index)


def js_set_input(selector: str, value: str) -> str:
    return f"""(() => {{
      const el = document.querySelector({json.dumps(selector)});
      if (!el) return false;
      const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
      setter.call(el, {json.dumps(value)});
      el.dispatchEvent(new Event('input', {{ bubbles: true }}));
      el.dispatchEvent(new Event('change', {{ bubbles: true }}));
      return true;
    }})()"""


def js_click_button(text: str, scope: str = "document") -> str:
    return f"""(() => {{
      const root = {scope};
      const btn = Array.from(root.querySelectorAll('button')).find(b => (b.innerText || '').includes({json.dumps(text)}));
      if (!btn) return false;
      btn.click();
      return true;
    }})()"""


def show_table(browser: Browser) -> None:
    browser.eval_js("""(() => {
      const cards = document.querySelectorAll('.ai-card');
      const card = cards[cards.length - 1];
      if (!card) return false;
      const btn = Array.from(card.querySelectorAll('button')).find(b => (b.innerText || '').includes('数据表'));
      if (btn) btn.click();
      return !!btn;
    })()""")
    browser.wait_for("!!document.querySelector('.result-table tbody')", 15)


def ask_in_page(browser: Browser, question: str, expect_count: int = 1, timeout: float = 40) -> None:
    ok = browser.eval_js(js_set_input(".composer textarea", question))
    if not ok:
        raise RuntimeError("composer textarea not found")
    browser.wait_for("!document.querySelector('.send-btn').disabled", 10)
    browser.eval_js("document.querySelector('.send-btn').click()")
    browser.wait_for(f"document.querySelectorAll('.msg-ai .ai-card').length >= {expect_count}", timeout)
    browser.wait_for("!document.querySelector('.typing')", timeout)


def run_browser_universal_search(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: universal search / catalog / link jump")
    st, online = _req_json(base, "GET", "/api/search/online?q=" + urllib.parse.quote("西安 人工智能") + "&providers=wikipedia&limit=3")
    c.check("online search api", st == 200 and online.get("enabled") is True and online.get("total", 0) >= 1 and online.get("results", [{}])[0].get("kind") == "web", str(online)[:240])
    st, overview = _req_json(base, "GET", "/api/connections/overview")
    c.check("connections overview api", st == 200 and len(overview.get("online", {}).get("providers", [])) == 7 and "llm" in overview, str(overview)[:200])
    st, biz = _req_json(base, "POST", "/api/connections/business", {"name": "E2E 业务 API", "base_url": "https://example.com", "path": "/api/health", "auth_type": "none", "description": "E2E 业务接口", "tags": ["E2E", "业务API"], "enabled": True})
    biz_id = biz.get("id") if isinstance(biz, dict) else None
    c.check("business connection create", st == 200 and bool(biz_id), str(biz)[:200])
    st, multi_biz = _req_json(base, "GET", "/api/search/multi?q=" + urllib.parse.quote("E2E 业务 API") + "&engines=api&limit=5")
    c.check("business connection searchable", st == 200 and any(x.get("title") == "E2E 业务 API" for x in multi_biz.get("results", [])), str(multi_biz)[:200])
    if biz_id:
        _req_json(base, "DELETE", f"/api/connections/business/{biz_id}")
    st, engines = _req_json(base, "GET", "/api/search/engines")
    c.check("search engines api", st == 200 and isinstance(engines, list) and len(engines) == 9, f"{st} {type(engines)}")
    st, multi = _req_json(base, "GET", "/api/search/multi?q=" + urllib.parse.quote("西安市第一医院") + "&engines=keyword,semantic&limit=5")
    c.check("multi search api", st == 200 and multi.get("total", 0) >= 1 and any("keyword" in (x.get("matched_engines") or []) for x in multi.get("results", [])), str(multi)[:200])
    browser.goto(base + "/")
    browser.wait_for("!!document.querySelector('[data-testid=decision-page]') && !!document.querySelector('#dec-query')", 30)
    c.check("decision page renders", browser.eval_js("document.body.innerText.includes('Jev-native Decision OS') && document.querySelectorAll('.dec-nav button').length === 3"))
    c.check("decision page pipeline", browser.eval_js("document.querySelectorAll('.dec-pipe-step').length === 7"))
    browser.eval_js(js_set_input("#dec-query", "2025年各季度报警总数"))
    browser.eval_js("document.querySelector('.dec-form button[type=submit]').click()")
    browser.wait_for("!!document.querySelector('[data-testid=decision-result]') && document.querySelector('[data-testid=decision-result]').innerText.includes('智能问数')", 30)
    c.check("decision run ask_data", browser.eval_js("document.querySelector('[data-testid=decision-result]').innerText.includes('route_ask_data') && document.querySelectorAll('[data-testid=decision-result] table tbody tr').length >= 1 && !!document.querySelector('[data-testid=answer-intent]') && !!document.querySelector('[data-testid=answer-risk]')"))
    c.check("decision page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("33-decision-page")
    browser.goto(base + "/#/search")
    browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
    browser.wait_for("document.querySelectorAll('.search-scenario-card').length >= 13", 30)
    browser.wait_for("document.querySelectorAll('.search-engine-card').length === 9", 30)
    c.check("search home renders", browser.eval_js("document.body.innerText.includes('通用搜索') && document.querySelectorAll('.search-scenario-card').length >= 13"))
    c.check("search engine chips render", browser.eval_js("document.querySelectorAll('.search-engine-chip').length >= 10"))
    c.check("search engine cards render", browser.eval_js("document.querySelectorAll('.search-engine-card').length === 9"))
    c.check("search engine grid 3 columns", browser.eval_js("getComputedStyle(document.querySelector('.search-engine-grid')).gridTemplateColumns.split(' ').length === 3"))
    c.check("search hot queries render", browser.eval_js("document.querySelectorAll('.hot-chip:not(.hot-skeleton)').length >= 1"))
    c.check("search stats render", browser.eval_js("document.body.innerText.includes('业务场景') && document.body.innerText.includes('收录条目') && document.body.innerText.includes('检索引擎')"))
    c.check("search home no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("34-search-home")
    browser.eval_js(js_set_input(".search-box input", "西安市第一医院"))
    browser.wait_for("!document.querySelector('.search-submit').disabled", 10)
    browser.eval_js("document.querySelector('.search-submit').click()")
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1", 30)
    c.check("search entity result", browser.eval_js("Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('西安市第一医院') && x.innerText.includes('/#/sub/hospital/H01'))"))
    c.check("search result matched engines", browser.eval_js("Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('西安市第一医院') && x.querySelectorAll('.search-engine-badge').length >= 1)"))
    c.check("search result tags deduped", browser.eval_js("Array.from(document.querySelectorAll('.search-result-card')).every(card => { const tags = Array.from(card.querySelectorAll('.tag.gray')).map(x => x.innerText.trim()); return new Set(tags).size === tags.length; })"))
    c.check("search ask button visible", browser.eval_js("!!document.querySelector('[data-testid=search-ask-btn]') && document.querySelector('[data-testid=search-ask-btn]').innerText.includes('用这句话问数')"))
    c.check("search results no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("35-search-results")
    browser.eval_js("document.querySelector('.search-engine-chip[data-engine-id=\"semantic\"]')?.click()")
    browser.wait_for("!!document.querySelector('.search-engine-note') && document.querySelectorAll('.search-result-card').length >= 1 && !document.body.innerText.includes('正在搜索收录索引')", 30)
    c.check("search engine filter works", browser.eval_js("document.querySelector('.search-engine-note').innerText.includes('语义相似度') && Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('西安市第一医院'))"))
    time.sleep(0.3)
    browser.screenshot("38-search-engine-filter")
    browser.eval_js("document.querySelector('.search-engine-chip')?.click()")
    browser.wait_for("!document.querySelector('.search-engine-note') && document.querySelectorAll('.search-result-card').length >= 1 && !document.body.innerText.includes('正在搜索收录索引')", 30)
    browser.eval_js("document.querySelector('.search-result-card').click()")
    browser.wait_for("location.hash.includes('/sub/hospital/H01') && !!document.querySelector('.sub-page') && document.body.innerText.includes('档案信息')", 45)
    c.check("search entity link opens submodule", browser.eval_js("location.hash.includes('/sub/hospital/H01') && !!document.querySelector('.sub-page') && document.body.innerText.includes('档案信息') && document.body.innerText.includes('西安市第一医院')"))
    c.check("search link jump no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("36-search-link-hospital")
    browser.goto(base + "/#/search")
    browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
    browser.eval_js(js_set_input(".search-box input", "2026年各年级的平均分"))
    browser.eval_js("document.querySelector('.search-submit').click()")
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1", 30)
    c.check("search education metric result", browser.eval_js("Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('平均分') && x.innerText.includes('教育校园'))"))
    browser.eval_js("document.querySelector('.search-result-card').click()")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-education' && Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('平均分'))", 60)
    c.check("search metric opens chat with education pack", browser.eval_js("document.querySelector('.pack-select').value === 'pack-education' && Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('平均分'))"))
    c.check("search chat jump no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("37-search-link-education")
    _req_json(base, "POST", "/api/packs/pack-demo/activate", {})
    browser.goto(base + "/?reset=1#/engines")
    browser.wait_for("document.querySelectorAll('.eng-card').length === 9", 30)
    browser.wait_for("document.querySelectorAll('.eng-result').length >= 1", 30)
    c.check("engines page renders", browser.eval_js("document.querySelectorAll('.eng-step').length === 5 && document.querySelectorAll('.eng-card').length === 9 && document.body.innerText.includes('可插拔检索架构')"))
    c.check("engines live try renders", browser.eval_js("document.querySelectorAll('.eng-result').length >= 1 && document.querySelectorAll('.eng-stat-row').length >= 9"))
    c.check("engines page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("39-engines-architecture")
    browser.eval_js("document.querySelector('.eng-card[data-engine-id=\"metric\"] .search-link-btn')?.click()")
    browser.wait_for("Array.from(document.querySelectorAll('.eng-result')).some(x => x.innerText.includes('平均分'))", 30)
    c.check("engines metric try works", browser.eval_js("Array.from(document.querySelectorAll('.eng-result')).some(x => x.innerText.includes('平均分')) && !!document.querySelector('.search-engine-chip[data-engine-id=\"metric\"].active')"))
    time.sleep(0.8)
    browser.screenshot("40-engines-metric")
    _req_json(base, "POST", "/api/packs/pack-demo/activate", {})
    browser.goto(base + "/?reset=1#/search")
    browser.wait_for("document.body.innerText.includes('外部收录')", 30)
    browser.wait_for("document.querySelectorAll('.search-external-card').length >= 30", 30)
    c.check("search external sources render", browser.eval_js("document.querySelectorAll('.search-external-card').length >= 30"))
    c.check("search integration cards render", browser.eval_js("document.querySelectorAll('.search-integration-card').length >= 4"))
    c.check("search home external no console errors", not browser.errors(), str(browser.errors())[:300])


    c.section("Browser: document knowledge base / deep link")
    browser.goto(base + "/#/search")
    browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
    browser.eval_js(js_set_input(".search-box input", "E2E 知识文档"))
    browser.eval_js("document.querySelector('.search-submit').click()")
    browser.wait_for("document.querySelectorAll('.search-result-card[data-kind=\"document\"]').length >= 1 && !document.body.innerText.includes('正在搜索收录索引')", 30)
    c.check("document search result renders", browser.eval_js("Array.from(document.querySelectorAll('.search-result-card[data-kind=\"document\"]')).some(x => x.innerText.includes('E2E 知识文档') && x.innerText.includes('查看文档'))"))
    c.check("search hash deep link", browser.eval_js("location.hash.includes('/search?q=') && location.hash.includes('E2E')"))
    browser.screenshot("44-document-search")
    browser.eval_js("document.querySelector('.search-result-card[data-kind=\"document\"]').click()")
    browser.wait_for("!!document.querySelector('.doc-page') && document.body.innerText.includes('E2E 知识文档') && document.querySelectorAll('.doc-chunk').length >= 1", 30)
    c.check("document viewer renders", browser.eval_js("document.querySelector('.doc-page').innerText.includes('E2E 知识文档') && document.querySelector('.doc-page').innerText.includes('片段')"))
    c.check("document viewer highlights query", browser.eval_js("document.querySelectorAll('.doc-chunk-text mark').length >= 1 && document.querySelectorAll('.doc-chunk.hit').length >= 1"))
    c.check("document viewer no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("45-document-viewer")
    browser.goto(base + "/#/search")
    browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
    c.check("recent searches render", browser.eval_js("document.querySelectorAll('.search-recent .hot-chip').length >= 1 && document.querySelector('.search-recent').innerText.includes('E2E 知识文档')"))


def run_browser_online_and_api_hub(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: online search / API hub")
    st, biz = _req_json(base, "POST", "/api/connections/business", {"name": "E2E 业务 API", "base_url": "https://example.com", "path": "/api/health", "auth_type": "none", "description": "E2E 业务接口", "tags": ["E2E", "业务API"], "enabled": True})
    biz_id = biz.get("id") if isinstance(biz, dict) else None
    browser.goto(base + "/#/search")
    browser.wait_for("document.querySelectorAll('.search-engine-card').length === 9", 30)
    browser.eval_js(js_set_input(".search-box input", "西安 人工智能"))
    browser.eval_js("document.querySelector('.search-submit').click()")
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1 && !document.body.innerText.includes('正在搜索收录索引')", 30)
    browser.wait_for("document.querySelectorAll('.search-kind-badge.kind-web').length >= 1", 30)
    c.check("online web results render", browser.eval_js("document.querySelectorAll('.search-kind-badge.kind-web').length >= 1 && document.body.innerText.includes('互联网')"))
    c.check("online search pill enabled", browser.eval_js("Array.from(document.querySelectorAll('.search-top-right .pill')).some(x => x.innerText.includes('在线搜索已启用'))"))
    browser.screenshot("41-online-search")
    browser.eval_js("Array.from(document.querySelectorAll('.search-kind-tabs button')).find(x => x.innerText.includes('互联网'))?.click()")
    browser.wait_for("document.querySelectorAll('.search-kind-badge.kind-web').length >= 1 && document.querySelectorAll('.search-result-card').length >= 1", 30)
    c.check("online web tab filter", browser.eval_js("document.querySelectorAll('.search-kind-badge.kind-web').length >= 1 && document.querySelectorAll('.search-result-card').length >= 1"))
    time.sleep(0.8)
    browser.screenshot("43-online-web-results")
    browser.goto(base + "/#/apis")
    browser.wait_for("document.querySelectorAll('.api-provider-card').length === 7", 30)
    c.check("api hub renders", browser.eval_js("document.querySelectorAll('.api-provider-card').length === 7 && document.querySelectorAll('.api-endpoint-card').length === 4 && document.body.innerText.includes('API 接入窗口')"))
    c.check("api hub status strip", browser.eval_js("Array.from(document.querySelectorAll('.api-hub-status')).some(x => x.innerText.includes('在线搜索')) && Array.from(document.querySelectorAll('.api-hub-status')).some(x => x.innerText.includes('大模型 API'))"))
    c.check("api hub llm unconfigured hint", browser.eval_js("Array.from(document.querySelectorAll('.api-hub-status')).some(x => x.innerText.includes('未设置模型'))"))
    c.check("api hub llm card", browser.eval_js("!!document.querySelector('.api-llm-card') && document.querySelector('.api-llm-card').innerText.includes('大模型 API')"))
    c.check("api hub business card", browser.eval_js("Array.from(document.querySelectorAll('.api-biz-card')).some(x => x.innerText.includes('E2E 业务 API'))"))
    browser.eval_js("document.querySelector('.api-provider-card[data-provider-id=wikipedia] .btn')?.click()")
    browser.wait_for("!!document.querySelector('.api-provider-card[data-provider-id=wikipedia] .api-test-result.ok')", 30)
    c.check("api hub provider test works", browser.eval_js("document.querySelector('.api-provider-card[data-provider-id=wikipedia] .api-test-result.ok').innerText.includes('通过')"))
    c.check("api hub no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("42-api-hub")
    _req_json(base, "DELETE", f"/api/connections/business/{biz_id}")


def run_browser_demo_chat(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: chat / follow-up / trace / report link")
    browser.goto(base + "/#/chat")
    browser.wait_for("document.body.innerText.includes('通用搜索与问数引擎')")
    c.check("home renders", browser.eval_js("document.querySelectorAll('.example-card').length") >= 6)
    c.check("home no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("01-chat-home")
    ask_in_page(browser, "2026年各市的报警总数", 1)
    c.check("chat answer rendered", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))"))
    c.check("chat report link present", browser.eval_js("!!document.querySelector('a[href*=\"/report\"]')"))
    browser.eval_js(js_click_button("溯源与依据"))
    browser.wait_for("!!document.querySelector('.trace-panel')")
    c.check("trace panel opens", browser.eval_js("document.querySelector('.trace-panel').innerText.includes('溯源与依据')"))
    browser.eval_js(js_click_button("查看 SQL"))
    browser.wait_for("!!document.querySelector('.sql-panel')")
    c.check("SQL panel opens", browser.eval_js("document.querySelector('.sql-panel').innerText.includes('SELECT')"))
    browser.screenshot("02-chat-answer")
    ask_in_page(browser, "那按报警类型看呢", 2)
    c.check("follow-up rendered", browser.eval_js("document.querySelectorAll('.msg-ai .ai-card').length >= 2 && Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('报警类型'))"))
    c.check("chat interactions no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()

    c.section("Browser: role switch / pack switch")
    browser.eval_js("document.querySelector('.new-btn').click()")
    browser.wait_for("!!document.querySelector('.role-select')")
    browser.eval_js("""(() => { const el = document.querySelector('.role-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'city'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.body.innerText.includes('地市监管员')")
    ask_in_page(browser, "2026年各市的报警总数", 1)
    show_table(browser)
    c.check("city role restricts table", browser.eval_js("(() => { const t = document.querySelector('.result-table tbody'); return !!t && t.innerText.includes('西安市') && !t.innerText.includes('宝鸡市'); })()"))
    browser.screenshot("03-role-city")
    browser.eval_js("""(() => { const el = document.querySelector('.pack-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'pack-retail'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-retail' && document.body.innerText.includes('零售经营分析')", 30)
    ask_in_page(browser, "2026年各品类的销售额", 1)
    c.check("retail pack answers in UI", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('销售额'))"))
    browser.screenshot("04-retail-pack")
    browser.eval_js("""(() => { const el = document.querySelector('.pack-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'pack-maintenance'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-maintenance' && document.body.innerText.includes('设备维保分析')", 30)
    ask_in_page(browser, "2026年各车间的维修费用", 1)
    c.check("maintenance pack answers in UI", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('维修费用'))"))
    browser.screenshot("18-maintenance-pack")
    browser.eval_js("""(() => { const el = document.querySelector('.pack-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'pack-gov'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-gov' && document.body.innerText.includes('政务服务热线分析')", 30)
    ask_in_page(browser, "2026年各区县的工单数", 1)
    c.check("gov pack answers in UI", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('工单数'))"))
    browser.screenshot("19-gov-pack")
    browser.eval_js("""(() => { const el = document.querySelector('.pack-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'pack-energy'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-energy' && document.body.innerText.includes('能源园区')", 30)
    ask_in_page(browser, "2026年各园区的总能耗", 1)
    c.check("energy plugin answers in UI", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('总能耗'))"))
    browser.screenshot("20-energy-plugin")
    browser.goto(base + "/#/submodules")
    browser.wait_for("document.body.innerText.includes('子模块中心') && document.body.innerText.includes('园区能源档案')", 30)
    c.check("submodule center lists plugin submodule", browser.eval_js("document.body.innerText.includes('园区能源档案') && document.body.innerText.includes('西安高新能源园')"))
    browser.screenshot("21-submodules")
    browser.goto(base + "/#/sub/park/P01")
    browser.wait_for("document.body.innerText.includes('西安高新能源园') && document.body.innerText.includes('月度能耗记录')", 30)
    c.check("generic submodule page renders", browser.eval_js("document.body.innerText.includes('档案信息') && document.body.innerText.includes('月度能耗记录')"))
    c.check("generic submodule no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.screenshot("22-generic-submodule")
    browser.eval_js("""(() => { const el = document.querySelector('.pack-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'pack-demo'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-demo'", 30)
    browser.goto(base + "/#/chat")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-demo' && document.body.innerText.includes('企业车辆')", 30)
    c.check("pack switch back to traffic", browser.eval_js("document.querySelector('.pack-select').value === 'pack-demo'"))
    c.check("role/pack switch no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()


def run_browser_scenarios(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: scenario gallery / 13 scenarios")
    browser.goto(base + "/#/scenarios")
    browser.wait_for("document.body.innerText.includes('场景中心 · 13 个业务场景')", 30)
    browser.wait_for("document.querySelectorAll('.card').length >= 13", 20)
    c.check("scenario gallery renders 13", browser.eval_js("document.body.innerText.includes('场景中心 · 13 个业务场景') && document.body.innerText.includes('医疗健康') && document.body.innerText.includes('直播电商')"))
    c.check("scenario gallery no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("23-scenarios", full=True)
    browser.events.clear()
    browser.eval_js(js_click_button("2026年各医院的门诊人次"))
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-healthcare' && Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('门诊人次'))", 60)
    c.check("scenario gallery sample question opens healthcare", browser.eval_js("document.querySelector('.pack-select').value === 'pack-healthcare' && Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('门诊人次'))"))
    c.check("healthcare scenario no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("24-scenario-healthcare")
    browser.events.clear()
    for pid, q, expect, shot in SCENARIO_CASES[1:]:
        browser.eval_js(f"""(() => {{ const el = document.querySelector('.pack-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, {json.dumps(pid)}); el.dispatchEvent(new Event('change', {{ bubbles: true }})); return true; }})()""")
        browser.wait_for(f"document.querySelector('.pack-select')?.value === {json.dumps(pid)}", 40)
        browser.wait_for("document.querySelectorAll('.example-card').length >= 6", 30)
        ask_in_page(browser, q, 1)
        c.check(f"scenario {pid} answers in UI", browser.eval_js(f"Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes({json.dumps(expect)}))"))
        c.check(f"scenario {pid} no console errors", not browser.errors(), str(browser.errors())[:300])
        browser.screenshot(shot)
        browser.events.clear()
    browser.eval_js("""(() => { const el = document.querySelector('.pack-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'pack-demo'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-demo'", 40)
    browser.goto(base + "/#/chat")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-demo'", 30)
    c.check("scenario loop back to traffic", browser.eval_js("document.querySelector('.pack-select').value === 'pack-demo'"))


def run_browser_host_pages(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: dashboard / submodules / architecture")
    browser.goto(base + "/#/dashboard")
    browser.wait_for("document.body.innerText.includes('在管重点车辆')", 30)
    browser.wait_for("document.querySelectorAll('canvas').length >= 3", 20)
    c.check("dashboard renders charts", browser.eval_js("document.querySelectorAll('canvas').length >= 3"))
    c.check("dashboard no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.screenshot("05-dashboard")
    browser.goto(base + "/#/sub/vehicle/V00002")
    browser.wait_for("document.body.innerText.includes('车辆档案')", 30)
    c.check("vehicle submodule renders", browser.eval_js("document.body.innerText.includes('车辆档案') && document.body.innerText.includes('返回问数')"))
    c.check("vehicle submodule no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.goto(base + "/#/sub/enterprise/E001")
    browser.wait_for("document.body.innerText.includes('企业档案')", 30)
    c.check("enterprise submodule renders", browser.eval_js("document.body.innerText.includes('企业档案')"))
    c.check("enterprise submodule no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.goto(base + "/#/arch")
    browser.wait_for("document.body.innerText.includes('通用引擎能力地图') && document.body.innerText.includes('已加载业务包')", 30)
    c.check("architecture capability map", browser.eval_js("document.body.innerText.includes('已加载业务包') && document.body.innerText.includes('接入与交互层')"))
    c.check("architecture scenario matrix", browser.eval_js("document.body.innerText.includes('场景矩阵') && document.body.innerText.includes('13 个业务场景')"))
    c.check("architecture no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.screenshot("06-architecture", full=True)


def run_browser_admin(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: admin 14 modules + eval UI")
    browser.goto(base + "/#/admin")
    browser.wait_for("document.body.innerText.includes('累计问数')", 30)
    nav = browser.eval_js("Array.from(document.querySelectorAll('.subnav-item')).map(x => x.innerText.trim())")
    c.eq("admin nav count 18", len(nav), 18)
    c.check("admin overview no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("07-admin-overview")
    sections = [
        ("搜索运营", "搜索运营"),
        ("效果评测", "效果评测（闭卷基准集）"),
        ("审计与缺口", "审计日志"),
        ("业务配置包", "业务配置包"),
        ("数据接入", "数据接入"),
        ("文档知识库", "文档知识库"),
        ("插件与子模块", "插件与子模块"),
        ("数据字典", "数据源与数据字典"),
        ("指标管理", "指标管理（语义层）"),
        ("维度管理", "维度管理"),
        ("术语与规则", "术语与业务规则"),
        ("示例问答", "示例问答（已验证 Q→SQL）"),
        ("API 工具", "业务 API 工具"),
        ("知识问答", "知识问答（FAQ）"),
        ("路由配置", "路由与决策引擎配置"),
        ("角色权限", "角色与数据权限"),
        ("模型设置", "引擎与大模型设置"),
    ]
    for label, heading in sections:
        browser.eval_js(js_click_button(label, "document.querySelector('.subnav')"))
        browser.wait_for(f"document.body.innerText.includes({json.dumps(heading)})", 25)
        c.check(f"admin section {label}", True)
        errs = browser.errors()
        c.check(f"admin section {label} no console errors", not errs, str(errs)[:300])
        browser.events.clear()
    browser.eval_js(js_click_button("插件与子模块", "document.querySelector('.subnav')"))
    browser.wait_for("document.body.innerText.includes('13 个业务场景') && document.body.innerText.includes('plugin-healthcare') && document.body.innerText.includes('plugin-ecommerce')", 30)
    c.check("admin plugins lists 13 scenarios", browser.eval_js("document.body.innerText.includes('plugin-healthcare') && document.body.innerText.includes('plugin-ecommerce')"))
    browser.screenshot("32-admin-plugins")
    browser.eval_js(js_click_button("数据接入", "document.querySelector('.subnav')"))
    browser.wait_for("document.body.innerText.includes('数据接入')", 20)
    browser.screenshot("33-admin-ingest")
    browser.eval_js(js_click_button("搜索运营", "document.querySelector('.subnav')"))
    browser.wait_for("document.body.innerText.includes('搜索分析') && document.body.innerText.includes('高频搜索词')", 25)
    c.check("admin search ops analytics renders", browser.eval_js("document.body.innerText.includes('零结果率') && document.body.innerText.includes('高频搜索词') && document.body.innerText.includes('最近搜索')"))
    browser.eval_js(js_click_button("自定义收录", "document.querySelector('.admin-content')"))
    browser.wait_for("document.body.innerText.includes('保存自定义收录')", 20)
    c.check("admin search ops extras tab", browser.eval_js("document.body.innerText.includes('保存自定义收录') && document.body.innerText.includes('自定义收录')"))
    browser.eval_js(js_click_button("收录索引", "document.querySelector('.admin-content')"))
    browser.wait_for("document.body.innerText.includes('重建索引')", 20)
    c.check("admin search ops catalog tab", browser.eval_js("document.body.innerText.includes('重建索引') && document.body.innerText.includes('总收录')"))
    browser.screenshot("46-search-ops")
    browser.eval_js(js_click_button("文档知识库", "document.querySelector('.subnav')"))
    browser.wait_for("document.body.innerText.includes('上传并收录') && document.body.innerText.includes('E2E 知识文档')", 25)
    c.check("admin documents lists uploaded doc", browser.eval_js("document.body.innerText.includes('E2E 知识文档') && document.body.innerText.includes('上传并收录')"))
    browser.screenshot("47-admin-documents")
    browser.eval_js(js_click_button("效果评测", "document.querySelector('.subnav')"))
    browser.wait_for("document.body.innerText.includes('效果评测（闭卷基准集）')", 20)
    browser.wait_for("document.body.innerText.includes('共 35 题')", 20)
    browser.eval_js(js_click_button("运行评测", "document.querySelector('.admin-content')"))
    browser.wait_for("document.body.innerText.includes('35 / 35')", 90)
    c.check("admin eval UI runs traffic 35/35", browser.eval_js("document.body.innerText.includes('35 / 35') && document.body.innerText.includes('100')"))
    browser.eval_js("""(() => { const el = document.querySelector('.admin-content select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'pack-retail'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.body.innerText.includes('共 13 题')", 20)
    browser.eval_js(js_click_button("运行评测", "document.querySelector('.admin-content')"))
    browser.wait_for("document.body.innerText.includes('13 / 13')", 90)
    c.check("admin eval UI runs retail 13/13", browser.eval_js("document.body.innerText.includes('13 / 13')"))
    c.check("admin eval no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.screenshot("08-admin-eval")


def run_browser_embed_demo(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: Xiangnan demo host (iframe + postMessage)")
    browser.goto(base + "/embed-demo.html")
    browser.wait_for("document.querySelector('iframe')?.contentDocument?.body?.innerText?.includes('通用搜索与问数引擎')", 30)
    browser.wait_for("document.getElementById('host-toast').innerText.includes('智问已就绪')", 20)
    c.check("demo host iframe ready", browser.eval_js("document.querySelector('iframe').src.includes('embed=1') && document.querySelector('iframe').src.includes('pack=pack-demo')"))
    c.check("demo host ready toast", browser.eval_js("document.getElementById('host-toast').innerText.includes('智问已就绪')"))
    c.check("demo host no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.eval_js(js_click_button("问：2026年各市的报警总数", "document.querySelector('.host-actions')"))
    browser.wait_for("Array.from(document.querySelector('iframe').contentDocument.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))", 40)
    browser.wait_for("document.getElementById('host-toast').innerText.includes('宿主收到结果')", 20)
    c.check("host ask -> iframe result -> host callback", browser.eval_js("document.getElementById('host-toast').innerText.includes('宿主收到结果')"))
    browser.eval_js(js_click_button("切换企业安全员", "document.querySelector('.host-actions')"))
    browser.wait_for("document.querySelector('iframe').contentDocument.querySelector('.role-select')?.value === 'enterprise'", 20)
    browser.wait_for("document.getElementById('host-toast').innerText.includes('角色已切换：enterprise')", 20)
    c.check("host setRole -> iframe role + callback", browser.eval_js("document.querySelector('iframe').contentDocument.querySelector('.role-select').value === 'enterprise'"))
    browser.eval_js(js_click_button("测试交易边界", "document.querySelector('.host-actions')"))
    browser.wait_for("Array.from(document.querySelector('iframe').contentDocument.querySelectorAll('.ai-card')).some(x => x.innerText.includes('不执行订票'))", 40)
    c.check("host transaction boundary in iframe", browser.eval_js("Array.from(document.querySelector('iframe').contentDocument.querySelectorAll('.ai-card')).some(x => x.innerText.includes('不执行订票'))"))
    browser.eval_js(js_click_button("跳转监管大屏", "document.querySelector('.host-actions')"))
    browser.wait_for("document.querySelector('iframe').contentWindow.location.hash === '#/dashboard'", 20)
    browser.wait_for("document.getElementById('host-toast').innerText.includes('宿主收到跳转请求：/dashboard')", 20)
    c.check("host navigate -> iframe route + callback", browser.eval_js("document.querySelector('iframe').contentWindow.location.hash === '#/dashboard'"))
    c.check("embed demo no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.screenshot("09-embed-demo-host")

    c.section("Browser: embed mode retail pack + cross-pack suggestion")
    browser.goto(base + "/?embed=1&pack=pack-retail&role=store#/chat")
    browser.wait_for("document.body.innerText.includes('零售经营分析') && document.body.innerText.includes('嵌入模式')", 30)
    c.check("embed mode hides sidebar", browser.eval_js("!document.querySelector('.sidebar')"))
    c.check("embed mode hides session rail", browser.eval_js("getComputedStyle(document.querySelector('.session-rail')).display === 'none'"))
    c.check("embed mode topbar visible", browser.eval_js("!!document.querySelector('.embed-topbar')"))
    ask_in_page(browser, "2026年各门店的销售额", 1)
    show_table(browser)
    c.check("embed retail store row-level", browser.eval_js("(() => { const t = document.querySelector('.result-table tbody'); return !!t && t.innerText.includes('钟楼店') && !t.innerText.includes('高新店'); })()"))
    browser.screenshot("10-embed-retail")
    c.check("embed retail no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()

    browser.goto(base + "/?embed=1&pack=pack-demo&role=province#/chat")
    browser.wait_for("document.body.innerText.includes('嵌入模式')", 30)
    ask_in_page(browser, "什么是客单价？", 1)
    browser.wait_for("!!document.querySelector('.pack-card button')", 20)
    c.check("cross-pack suggestion card in embed", browser.eval_js("document.querySelector('.pack-card').innerText.includes('零售经营分析')"))
    browser.eval_js("document.querySelector('.pack-card button').click()")
    browser.wait_for("document.querySelector('.embed-topbar')?.innerText.includes('零售经营分析') && document.querySelectorAll('.msg-ai .ai-card').length >= 1", 40)
    browser.wait_for("!document.querySelector('.typing')", 40)
    c.check("embed cross-pack switch auto-asks", browser.eval_js("document.querySelectorAll('.msg-ai .ai-card').length >= 1 && document.querySelector('.embed-topbar').innerText.includes('零售经营分析') && Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('客单价') || x.innerText.includes('销售额'))"))
    c.check("embed cross-pack no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()


def run_token_http_checks(c: Checker, client: HttpClient, secret: str) -> None:
    c.section("HTTP: signed embed token mode")
    status, cfg = client.json("GET", "/api/embed/config")
    c.check("embed config secret mode", status == 200 and cfg.get("secret_configured") is True and cfg.get("demo_mode") is False)
    token = sign_embed_token({"sub": "e2e-user", "role_id": "city", "pack_id": "pack-demo", "name": "E2E"}, secret)
    status, sess = client.json("POST", "/api/embed/session", {"token": token})
    c.check("embed session valid token", status == 200 and sess.get("ok") is True and sess.get("user") == "e2e-user" and sess.get("role_id") == "city" and sess.get("pack_id") == "pack-demo")
    status, _ = client.json("POST", "/api/embed/session", {"token": token + "x"})
    c.eq("embed session tampered 401", status, 401)
    expired = sign_embed_token({"sub": "e2e-user", "role_id": "city", "pack_id": "pack-demo", "exp": int(time.time()) - 10}, secret)
    status, _ = client.json("POST", "/api/embed/session", {"token": expired})
    c.eq("embed session expired 401", status, 401)
    bad_pack = sign_embed_token({"sub": "e2e-user", "role_id": "city", "pack_id": "pack-missing"}, secret)
    status, _ = client.json("POST", "/api/embed/session", {"token": bad_pack})
    c.eq("embed session unknown pack 401", status, 401)
    bad_role = sign_embed_token({"sub": "e2e-user", "role_id": "no-such-role", "pack_id": "pack-demo"}, secret)
    status, _ = client.json("POST", "/api/embed/session", {"token": bad_role})
    c.eq("embed session unknown role 401", status, 401)


def run_browser_token_mode(c: Checker, browser: Browser, base: str, secret: str) -> None:
    c.section("Browser: signed token embed mode")
    token = sign_embed_token({"sub": "e2e-user", "role_id": "city", "pack_id": "pack-demo", "name": "E2E"}, secret)
    browser.goto(base + "/?embed=1&pack=pack-demo&role=province&token=" + urllib.parse.quote(token))
    browser.wait_for("document.body.innerText.includes('嵌入模式') && document.body.innerText.includes('e2e-user')", 30)
    c.check("token overrides query role", browser.eval_js("document.querySelector('.embed-topbar .role-select')?.value === 'city'"))
    c.check("token user shown in topbar", browser.eval_js("document.querySelector('.embed-topbar').innerText.includes('e2e-user')"))
    ask_in_page(browser, "2026年各市的报警总数", 1)
    show_table(browser)
    c.check("token city role restricts result", browser.eval_js("(() => { const t = document.querySelector('.result-table tbody'); return !!t && t.innerText.includes('西安市') && !t.innerText.includes('宝鸡市'); })()"))
    c.check("token embed no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.screenshot("11-embed-token")

    browser.goto(base + "/?embed=1&pack=pack-demo&role=province&token=bad.token")
    browser.wait_for("document.body.innerText.includes('无法进入嵌入工作台')", 20)
    c.check("invalid token blocks workbench", browser.eval_js("!document.querySelector('.chat-layout') && document.body.innerText.includes('无法进入嵌入工作台')"))
    browser.goto(base + "/?embed=1&pack=pack-demo&role=province")
    browser.wait_for("document.body.innerText.includes('无法进入嵌入工作台') && document.body.innerText.includes('生产嵌入模式')", 20)
    c.check("secret mode blocks tokenless embed", browser.eval_js("!document.querySelector('.chat-layout') && document.body.innerText.includes('ZHIWEN_EMBED_SECRET')"))
    browser.goto(base + "/embed-demo.html")
    browser.wait_for("document.body.innerText.includes('生产嵌入模式')", 20)
    c.check("demo host explains production token requirement", browser.eval_js("!document.querySelector('iframe') && document.body.innerText.includes('ZHIWEN_EMBED_SECRET')"))
    browser.goto(base + "/embed-demo.html?token=" + urllib.parse.quote(token))
    browser.wait_for("document.querySelector('iframe')?.contentDocument?.body?.innerText?.includes('通用搜索与问数引擎')", 30)
    browser.wait_for("document.getElementById('host-toast').innerText.includes('e2e-user')", 20)
    c.check("demo host accepts signed token", browser.eval_js("document.querySelector('iframe').contentDocument.querySelector('.role-select')?.value === 'city'"))
    browser.eval_js(js_click_button("问：2026年各市的报警总数", "document.querySelector('.host-actions')"))
    browser.wait_for("Array.from(document.querySelector('iframe').contentDocument.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))", 40)
    c.check("token host ask works", browser.eval_js("document.getElementById('host-toast').innerText.includes('宿主收到结果')"))
    c.check("token host no console errors", not browser.errors(), str(browser.errors())[:300])


def run_browser_cross_origin(c: Checker, browser: Browser, host_base: str, zhiwen_base: str) -> None:
    c.section("Browser: cross-origin iframe host")
    browser.goto(host_base + "/")
    browser.wait_for("window.__ready === true", 40)
    c.check("cross-origin host ready", browser.eval_js("window.__ready === true"))
    c.check("cross-origin iframe src", browser.eval_js("document.querySelector('iframe').src.startsWith(" + json.dumps(zhiwen_base) + ")"))
    c.check("cross-origin origins differ", browser.eval_js("new URL(document.querySelector('iframe').src).origin !== window.location.origin"))
    browser.eval_js("window.__embed.ask('2026年各市的报警总数')")
    browser.wait_for("window.__result && window.__result.status === 'ok'", 45)
    c.check("cross-origin ask result", browser.eval_js("window.__result.row_count === 10"))
    c.check("cross-origin host status updated", browser.eval_js("document.getElementById('host-status').innerText.includes('result:ok:10')"))
    c.check("cross-origin result payload", browser.eval_js("JSON.stringify(window.__result).includes('西安市')"))
    c.check("cross-origin no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("12-cross-origin-host")


def run_browser_jimu(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: JimuReport side-by-side")
    browser.goto(base + "/#/jimu")
    browser.wait_for("!!document.querySelector('[data-testid=jimu-iframe]')", 30)
    browser.wait_for("document.querySelector('[data-testid=jimu-iframe]').src.includes('/jmreport/view/rpt-e2e')", 30)
    c.check("jimu iframe src", browser.eval_js("document.querySelector('[data-testid=jimu-iframe]').src.includes('/jmreport/view/rpt-e2e')"))
    c.check("jimu iframe visible", browser.eval_js("(() => { const r = document.querySelector('[data-testid=jimu-iframe]').getBoundingClientRect(); return r.width > 300 && r.height > 300; })()"))
    tree = browser.send("Page.getFrameTree")
    frame_urls = []
    def walk(node):
        frame_urls.append(node.get("frame", {}).get("url", ""))
        for child in node.get("childFrames", []) or []:
            walk(child)
    walk(tree.get("frameTree", {}))
    c.check("jimu child frame loaded", any("/jmreport/view/rpt-e2e" in u for u in frame_urls), str(frame_urls))
    src = browser.eval_js("document.querySelector('[data-testid=jimu-iframe]').src")
    try:
        with urllib.request.urlopen(src, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="replace")
        c.check("jimu mock report served", "JimuReport Mock" in html and "rpt-e2e" in html)
    except Exception as exc:
        c.check("jimu mock report served", False, str(exc))
    c.check("jimu page note", browser.eval_js("document.body.innerText.includes('不修改 JimuReport 源码')"))
    c.check("jimu no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("13-jimu-side-by-side")


def run_browser_actions(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: Action Gateway page")
    browser.goto(base + "/#/chat")
    browser.wait_for("!!document.querySelector('.role-select')", 20)
    browser.eval_js("""(() => { const el = document.querySelector('.role-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'admin'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.querySelector('.role-select')?.value === 'admin'", 10)
    browser.goto(base + "/#/actions")
    browser.wait_for("!!document.querySelector('[data-testid=action-requests-table]')", 25)
    browser.wait_for("!!document.querySelector('input[placeholder=enterprise]')", 15)
    browser.eval_js(js_set_input("input[placeholder=enterprise]", "西安长安客运有限公司"))
    browser.eval_js(js_set_input("input[placeholder=message]", "浏览器 E2E 预警通知"))
    browser.eval_js(js_set_input("textarea", "浏览器 E2E 申请"))
    browser.eval_js("document.querySelector('[data-testid=action-request-submit]').click()")
    browser.wait_for("document.querySelector('[data-testid=action-requests-table]').innerText.includes('待审批')", 20)
    c.check("action request visible", browser.eval_js("document.querySelector('[data-testid=action-requests-table]').innerText.includes('待审批')"))
    c.check("actions table styled", browser.eval_js("document.querySelector('[data-testid=action-requests-table]')?.classList.contains('data-table')"))
    browser.eval_js(js_click_button("批准", "document.querySelector('[data-testid=action-requests-table]')"))
    browser.wait_for("document.querySelector('[data-testid=action-requests-table]').innerText.includes('已批准')", 20)
    browser.eval_js(js_click_button("执行", "document.querySelector('[data-testid=action-requests-table]')"))
    browser.wait_for("document.querySelector('[data-testid=action-requests-table]').innerText.includes('已执行')", 20)
    c.check("action executed in UI", browser.eval_js("document.querySelector('[data-testid=action-requests-table]').innerText.includes('msg-')"))
    browser.eval_js(js_click_button("回滚", "document.querySelector('[data-testid=action-requests-table]')"))
    browser.wait_for("document.querySelector('[data-testid=action-requests-table]').innerText.includes('已回滚')", 20)
    c.check("action rolled back in UI", browser.eval_js("document.querySelector('[data-testid=action-requests-table]').innerText.includes('已回滚')"))
    c.check("actions page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("14-actions-gateway")


def run_browser_engine_page(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: business-agnostic decision engine page")
    browser.goto(base + "/#/engine")
    browser.wait_for("!!document.querySelector('[data-testid=engine-page]') && !!document.querySelector('[data-testid=engine-decision]')", 40)
    c.check("engine page renders", browser.eval_js("document.body.innerText.includes('企业级决策引擎') && document.body.innerText.includes('业务系统在上层')"))
    c.check("engine page auto decision", browser.eval_js("document.querySelector('[data-testid=engine-decision]')?.getAttribute('data-decision') === 'search' && document.querySelectorAll('[data-testid=engine-results] .engine-result-item').length >= 1"))
    c.check("engine page manifest", browser.eval_js("document.querySelector('[data-testid=engine-manifest]')?.innerText.includes('/api/engine/decide') && document.querySelector('[data-testid=engine-manifest]')?.innerText.includes('REST API')"))
    c.check("engine page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("55-engine-page")
    browser.eval_js(js_set_input("[data-testid=engine-query]", "帮我订一张去北京的机票"))
    browser.eval_js("document.querySelector('[data-testid=engine-run]').click()")
    browser.wait_for("document.querySelector('[data-testid=engine-decision]')?.getAttribute('data-decision') === 'refuse'", 30)
    c.check("engine page refuses transaction", browser.eval_js("document.querySelector('[data-testid=engine-decision]').innerText.includes('边界拒答') && document.querySelector('[data-testid=engine-decision]').innerText.includes('不执行')"))
    c.check("engine page refuse no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("56-engine-refuse")


def run_browser_decision_os(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: 4.0 Jev-native Decision OS / runs / connect")
    browser.goto(base + "/#/runs")
    browser.wait_for("!!document.querySelector('[data-testid=runs-page]') && document.querySelectorAll('.dec-run-item').length >= 1", 30)
    c.check("runs page renders", browser.eval_js("document.body.innerText.includes('运行与校准') && document.querySelectorAll('.dec-stat').length === 4 && Array.from(document.querySelectorAll('.dec-run-item')).some(x => x.innerText.includes('2025年各季度报警总数'))"))
    browser.eval_js("(() => { const item = Array.from(document.querySelectorAll('.dec-run-item')).find(x => x.innerText.includes('2025年各季度报警总数')); item.querySelector('.dec-outcome-btn.good').click(); return true; })()")
    browser.wait_for("document.querySelector('[data-testid=runs-page]').innerText.includes('100.0%')", 15)
    c.check("runs outcome updates calibration", browser.eval_js("document.querySelector('.dec-cal-table').innerText.includes('100.0%')"))
    browser.eval_js("(() => { const item = Array.from(document.querySelectorAll('.dec-run-item')).find(x => x.innerText.includes('2025年各季度报警总数')); item.querySelector('.dec-btn.ghost').click(); return true; })()")
    browser.wait_for("!!document.querySelector('[data-testid=run-detail]') && document.querySelector('[data-testid=run-detail]').innerText.includes('route_ask_data')", 15)
    c.check("runs detail shows policy and trace", browser.eval_js("document.querySelector('[data-testid=run-detail]').innerText.includes('完整轨迹 JSON') && document.querySelector('[data-testid=run-detail]').innerText.includes('route_ask_data')"))
    browser.eval_js("document.querySelector('[data-testid=run-detail] .dec-btn.ghost').click()")
    browser.wait_for("!!document.querySelector('[data-testid=runs-replay-result]')", 15)
    c.check("runs replay consistent", browser.eval_js("document.querySelector('[data-testid=runs-replay-result]').innerText.includes('回放一致')"))
    c.check("runs page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("67-runs-calibration")

    browser.goto(base + "/#/connect")
    browser.wait_for("!!document.querySelector('[data-testid=connect-page]')", 30)
    c.check("connect page renders architecture", browser.eval_js("document.querySelectorAll('.dec-pipe-card').length === 7 && document.querySelectorAll('.dec-three-card').length === 3 && document.querySelectorAll('.dec-prim-card').length === 3"))
    c.check("connect page api and model", browser.eval_js("document.querySelector('.dec-api-table').innerText.includes('/api/decision/run') && document.querySelector('.dec-api-table').innerText.includes('/api/decision/calibration') && document.querySelector('.dec-model-grid').innerText.includes('intent') && document.body.innerText.includes('本地 readout 是离线特征模型')"))
    c.check("connect page references and legacy links", browser.eval_js("document.querySelectorAll('.dec-ref-col').length === 3 && document.querySelectorAll('.dec-ref-col a').length >= 10 && Array.from(document.querySelectorAll('.dec-links .dec-chip')).some(x => x.innerText.includes('管理后台'))"))
    c.check("connect page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("68-connect-architecture")

    browser.set_viewport(390, 844, mobile=True, scale=2)
    try:
        for route, marker in [("/", "决策台"), ("/#/runs", "运行与校准"), ("/#/connect", "架构与接入")]:
            browser.goto(base + route)
            browser.wait_for("document.body.innerText.includes(" + json.dumps(marker) + ")", 20)
            time.sleep(0.3)
            c.check("mobile decision os no overflow " + route, browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("mobile decision nav 3 items", browser.eval_js("document.querySelectorAll('.dec-nav button').length === 3"))
        browser.screenshot("69-mobile-connect")
    finally:
        browser.clear_viewport()


def run_browser_judge_page(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: 3.0 judge console / 问 → 判 → 办")
    browser.goto(base + "/#/judge")
    browser.wait_for("!!document.querySelector('[data-testid=judge-page]') && !!document.querySelector('[data-testid=judge-preset-project_review]')", 30)
    c.check("judge page renders 3.0", browser.eval_js("document.body.innerText.includes('判断台') && document.body.innerText.includes('问 → 判 → 办')"))
    c.check("judge presets render 4", browser.eval_js("document.querySelectorAll('.judge-preset-card').length === 4"))
    c.check("judge page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.eval_js("document.querySelector('[data-testid=judge-run]').click()")
    browser.wait_for("!!document.querySelector('[data-testid=judge-result]')", 30)
    c.check("judge result verdict", browser.eval_js("document.querySelector('[data-testid=judge-verdict]').innerText.includes('保持精简')"))
    c.check("judge typed answers", browser.eval_js("!!document.querySelector('[data-testid=judge-answer-docs_concise]') && !!document.querySelector('[data-testid=judge-answer-architecture_clarity]') && !!document.querySelector('[data-testid=judge-answer-next_improvement]')"))
    c.check("judge code policy actions", browser.eval_js("!!document.querySelector('[data-testid=judge-policy-ship_v3]') && !!document.querySelector('[data-testid=judge-policy-enable_auth_https]')"))
    browser.screenshot("66-judge-result")
    browser.goto(base + "/#/search")
    browser.wait_for("!!document.querySelector('.zw3-flow') && document.body.innerText.includes('智问搜索')", 30)
    c.check("home 3.0 pillars and quick links", browser.eval_js("!!document.querySelector('[data-testid=pillar-judge]') && document.querySelectorAll('.quick-link-card').length === 4 && Array.from(document.querySelectorAll('.quick-link-card')).some(x => x.innerText.includes('判断台'))"))


def run_browser_design_system(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: 3.0.0 design system + command palette")
    browser.goto(base + "/#/search")
    browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
    c.check("design system search topbar dark", browser.eval_js("getComputedStyle(document.querySelector('.search-topbar')).backgroundImage.includes('linear-gradient')"))
    c.check("design system search hero dark panel", browser.eval_js("getComputedStyle(document.querySelector('.search-hero')).backgroundImage.includes('linear-gradient') && getComputedStyle(document.querySelector('.search-hero')).borderRadius === '24px'"))
    c.check("design system hero title white", browser.eval_js("getComputedStyle(document.querySelector('.search-hero h1')).color === 'rgb(248, 250, 252)'"))
    c.check("design system quick link card radius", browser.eval_js("getComputedStyle(document.querySelector('.quick-link-card')).borderRadius === '14px'"))
    browser.screenshot("57-design-system-search")
    c.check("demo tour trigger visible", browser.eval_js("!!document.querySelector('[data-testid=demo-tour-open]')"))
    browser.eval_js("document.querySelector('[data-testid=demo-tour-open]').click()")
    browser.wait_for("!!document.querySelector('[data-testid=demo-tour]')", 10)
    c.check("demo tour five steps", browser.eval_js("document.querySelectorAll('.demo-tour-step').length === 5 && document.querySelector('[data-testid=demo-tour]').innerText.includes('通用搜索') && document.querySelector('[data-testid=demo-tour]').innerText.includes('企业级决策引擎')"))
    browser.screenshot("65-demo-tour")
    browser.eval_js("Array.from(document.querySelectorAll('.demo-tour-step button')).find(x => x.innerText.includes('去引擎')).click()")
    browser.wait_for("!!document.querySelector('[data-testid=engine-page]')", 30)
    c.check("demo tour navigates to engine", browser.eval_js("location.hash === '#/engine'"))
    browser.goto(base + "/#/search")
    browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
    c.check("command trigger visible", browser.eval_js("!!document.querySelector('[data-testid=command-trigger]')"))
    browser.eval_js("document.querySelector('[data-testid=command-trigger]').click()")
    browser.wait_for("!!document.querySelector('[data-testid=command-palette]')", 10)
    c.check("command palette opens", browser.eval_js("document.querySelector('[data-testid=command-palette]').innerText.includes('工作区') && document.querySelector('[data-testid=command-palette]').innerText.includes('管理后台')"))
    browser.wait_for("document.activeElement === document.querySelector('[data-testid=command-input]')", 5)
    c.check("command palette input focused", browser.eval_js("document.activeElement === document.querySelector('[data-testid=command-input]')"))
    browser.screenshot("58-command-palette")
    browser.eval_js(js_set_input("[data-testid=command-input]", "决策引擎"))
    browser.wait_for("document.querySelectorAll('.cmdk-item').length >= 1 && document.querySelector('.cmdk-item').innerText.includes('决策引擎')", 10)
    browser.eval_js("document.querySelector('.cmdk-item').click()")
    browser.wait_for("!!document.querySelector('[data-testid=engine-page]')", 30)
    c.check("command palette navigates to engine", browser.eval_js("location.hash === '#/engine'"))
    browser.eval_js("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'k', ctrlKey: true, bubbles: true}))")
    browser.wait_for("!!document.querySelector('[data-testid=command-palette]')", 10)
    browser.eval_js("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
    browser.wait_for("!document.querySelector('[data-testid=command-palette]')", 10)
    c.check("command palette ctrl+k and escape", browser.eval_js("!document.querySelector('[data-testid=command-palette]')"))
    browser.goto(base + "/#/chat")
    browser.wait_for("document.body.innerText.includes('通用搜索与问数引擎')", 30)
    c.check("design system sidebar dark", browser.eval_js("getComputedStyle(document.querySelector('.sidebar')).backgroundImage.includes('linear-gradient')"))
    c.check("design system topbar dark", browser.eval_js("getComputedStyle(document.querySelector('.topbar')).backgroundImage.includes('linear-gradient')"))
    c.check("sidebar admin entry", browser.eval_js("Array.from(document.querySelectorAll('.sidebar .nav-item')).some(x => x.innerText.includes('管理后台'))"))
    c.check("chat title formal", browser.eval_js("document.querySelector('.topbar h1')?.innerText.includes('智能问数')"))
    browser.screenshot("59-design-system-chat")
    browser.goto(base + "/#/engine")
    browser.wait_for("!!document.querySelector('[data-testid=engine-page]') && !!document.querySelector('[data-testid=engine-snippets]')", 30)
    browser.wait_for("document.querySelectorAll('.engine-code-tab').length === 4", 10)
    c.check("engine snippets curl default", browser.eval_js("document.querySelector('.engine-code-tab.active').innerText === 'cURL' && document.querySelector('[data-testid=engine-code]').innerText.includes('curl -s') && document.querySelector('[data-testid=engine-code]').innerText.includes('/api/engine/decide')"))
    browser.eval_js("Array.from(document.querySelectorAll('.engine-code-tab')).find(x => x.innerText === 'JavaScript').click()")
    browser.wait_for("document.querySelector('[data-testid=engine-code]').innerText.includes('fetch(')", 10)
    c.check("engine snippets javascript tab", browser.eval_js("document.querySelector('.engine-code-tab.active').innerText === 'JavaScript' && document.querySelector('[data-testid=engine-code]').innerText.includes('fetch(') && document.querySelector('[data-testid=engine-code]').innerText.includes('window.location.href')"))
    browser.eval_js("Array.from(document.querySelectorAll('.engine-code-tab')).find(x => x.innerText === 'Python').click()")
    browser.wait_for("document.querySelector('[data-testid=engine-code]').innerText.includes('requests.post')", 10)
    c.check("engine snippets python tab", browser.eval_js("document.querySelector('[data-testid=engine-code]').innerText.includes('import requests') && document.querySelector('[data-testid=engine-code]').innerText.includes('requests.post')"))
    browser.eval_js("Array.from(document.querySelectorAll('.engine-code-tab')).find(x => x.innerText === 'MCP').click()")
    browser.wait_for("document.querySelector('[data-testid=engine-code]').innerText.includes('zhiwen_decide')", 10)
    c.check("engine snippets mcp tab", browser.eval_js("document.querySelector('[data-testid=engine-code]').innerText.includes('tools/call') && document.querySelector('[data-testid=engine-code]').innerText.includes('zhiwen_decide')"))
    c.check("engine snippets foot notes", browser.eval_js("document.querySelector('.engine-code-foot').innerText.includes('只读检索与决策') && document.querySelector('.engine-code-foot').innerText.includes('role_id')"))
    browser.eval_js("document.querySelector('.engine-code-bar .btn').click()")
    browser.wait_for("!!document.querySelector('.toast') || document.body.innerText.includes('复制失败')", 6)
    c.check("engine copy button toasts", browser.eval_js("document.body.innerText.includes('已复制接入代码') || document.body.innerText.includes('复制失败')"))
    browser.screenshot("60-engine-snippets")
    c.check("engine snippets no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.goto(base + "/#/admin")
    browser.wait_for("!!document.querySelector('[data-testid=admin-mobile-nav]')", 30)
    c.check("admin desktop subnav visible", browser.eval_js("getComputedStyle(document.querySelector('.subnav')).display !== 'none' && document.querySelectorAll('.subnav-item').length === 18"))
    browser.screenshot("61-admin-desktop")
    browser.set_viewport(390, 844, mobile=True, scale=2)
    browser.goto(base + "/#/search")
    browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
    c.check("mobile command trigger shown as icon", browser.eval_js("(() => { const b = document.querySelector('.command-trigger'); const r = b.getBoundingClientRect(); return getComputedStyle(b).display !== 'none' && r.width > 0 && r.height >= 30 && document.documentElement.scrollWidth <= window.innerWidth + 2; })()"))
    browser.eval_js("document.querySelector('[data-testid=command-trigger]').click()")
    browser.wait_for("!!document.querySelector('[data-testid=command-palette]')", 10)
    browser.wait_for("document.activeElement === document.querySelector('[data-testid=command-input]')", 10)
    c.check("mobile command palette opens", browser.eval_js("document.querySelector('[data-testid=command-palette]').innerText.includes('工作区') && document.activeElement === document.querySelector('[data-testid=command-input]')"))
    browser.eval_js("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
    browser.wait_for("!document.querySelector('[data-testid=command-palette]')", 10)
    c.check("mobile command palette closes", browser.eval_js("!document.querySelector('[data-testid=command-palette]')"))
    c.check("mobile design system no overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"))
    browser.eval_js(js_set_input(".search-box input", "西安市第一医院"))
    browser.wait_for("!document.querySelector('.search-submit').disabled", 10)
    browser.eval_js("document.querySelector('.search-submit').click()")
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1 && document.querySelectorAll('.search-result-card mark.zw-hl').length >= 1", 30)
    c.check("search results highlight query", browser.eval_js("document.querySelectorAll('.search-result-title mark.zw-hl').length >= 1 && Array.from(document.querySelectorAll('.search-result-title mark.zw-hl')).some(x => x.innerText === '西安市第一医院')"))
    c.check("mobile search results sticky search", browser.eval_js("getComputedStyle(document.querySelector('.search-results-search')).position === 'sticky' && document.querySelector('.search-results-search .search-box input').value === '西安市第一医院'"))
    c.check("mobile search results actions in viewport", browser.eval_js("(() => { const btns = Array.from(document.querySelectorAll('.search-result-actions button')); if (!btns.length) return false; return btns.every(b => { const r = b.getBoundingClientRect(); return r.width > 0 && r.left >= 0 && r.right <= window.innerWidth + 1; }); })()"))
    c.check("mobile search results no overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
    browser.screenshot("62-mobile-search-results")
    browser.goto(base + "/#/engine")
    browser.wait_for("!!document.querySelector('[data-testid=engine-snippets]')", 30)
    c.check("mobile engine snippets no overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2 && document.querySelector('.engine-code').getBoundingClientRect().right <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
    browser.screenshot("63-mobile-engine")
    browser.goto(base + "/#/admin")
    browser.wait_for("!!document.querySelector('[data-testid=admin-mobile-nav]')", 30)
    c.check("admin mobile picker replaces subnav", browser.eval_js("getComputedStyle(document.querySelector('.admin-mobile-picker')).display !== 'none' && getComputedStyle(document.querySelector('.subnav')).display === 'none'"))
    c.check("admin mobile picker groups 18 modules", browser.eval_js("document.querySelectorAll('[data-testid=admin-mobile-nav] option').length === 18 && document.querySelectorAll('[data-testid=admin-mobile-nav] optgroup').length === 3 && document.querySelector('[data-testid=admin-mobile-nav]').value === 'overview'"))
    browser.eval_js("(() => { const sel = document.querySelector('[data-testid=admin-mobile-nav]'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(sel, 'documents'); sel.dispatchEvent(new Event('change', { bubbles: true })); })()")
    browser.wait_for("document.querySelector('[data-testid=admin-mobile-nav]').value === 'documents' && document.body.innerText.includes('文档知识库')", 20)
    c.check("admin mobile picker switches module", browser.eval_js("document.querySelector('[data-testid=admin-mobile-nav]').value === 'documents' && !document.body.innerText.includes('运营概览') || document.querySelector('.admin-content').innerText.includes('文档')"))
    c.check("mobile admin no overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
    browser.screenshot("64-mobile-admin")
    browser.goto(base + "/#/chat")
    browser.wait_for("document.body.innerText.includes('通用搜索与问数引擎')", 30)
    c.check("mobile chat hint compact", browser.eval_js("getComputedStyle(document.querySelector('.composer-hint .hint-mobile')).display !== 'none' && getComputedStyle(document.querySelector('.composer-hint .hint-desktop')).display === 'none'"))
    c.check("sidebar version 4.0.0", browser.eval_js("document.querySelector('.sidebar-version')?.innerText.includes('4.0.0')"))
    browser.clear_viewport()
    c.check("design system no console errors", not browser.errors(), str(browser.errors())[:300])


def run_browser_simple_and_delivery(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: simple entry / voice / PWA / more / delivery")
    browser.goto(base + "/#/search")
    browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
    browser.wait_for("document.querySelectorAll('.search-engine-card').length === 9", 30)
    c.check("simple home voice button", browser.eval_js("!!document.querySelector('[data-testid=voice-search-btn]')"))
    c.check("simple home onboarding", browser.eval_js("!!document.querySelector('[data-testid=search-onboarding]') && document.body.innerText.includes('30 秒上手')"))
    c.check("simple home quick links", browser.eval_js("document.querySelectorAll('.quick-link-card').length === 4"))
    c.check("simple home advanced collapsed", browser.eval_js("document.querySelector('.search-advanced').getBoundingClientRect().height <= 2"))
    c.check("pwa manifest linked", browser.eval_js("!!document.querySelector('link[rel=manifest]') && document.querySelector('link[rel=manifest]').getAttribute('href').includes('manifest.webmanifest')"))
    browser.wait_for("!!navigator.serviceWorker && navigator.serviceWorker.getRegistrations().then(r => r.length >= 1)", 12)
    c.check("pwa service worker registered", browser.eval_js("navigator.serviceWorker.getRegistrations().then(r => r.length >= 1)"))
    browser.eval_js("document.querySelector('.search-advanced-toggle').click()")
    browser.wait_for("document.querySelector('.search-advanced').getBoundingClientRect().height > 100", 10)
    c.check("simple home advanced expands", browser.eval_js("document.querySelector('.search-advanced').getBoundingClientRect().height > 100 && document.querySelectorAll('.search-engine-card').length === 9"))
    browser.eval_js("document.querySelector('.search-advanced-toggle').click()")
    browser.wait_for("document.querySelector('.search-advanced').getBoundingClientRect().height <= 2", 10)
    c.check("simple home no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("48-simple-search-home")

    browser.eval_js("""(() => {
      window.SpeechRecognition = class {
        constructor() { this.lang = ''; this.interimResults = false; this.continuous = false; this.maxAlternatives = 1; }
        start() {
          setTimeout(() => { this.onstart && this.onstart(); }, 5);
          setTimeout(() => {
            const results = [[{ transcript: '西安市第一医院' }]];
            results[0].isFinal = true;
            this.onresult && this.onresult({ resultIndex: 0, results });
            this.onend && this.onend();
          }, 30);
        }
        stop() {}
        abort() {}
      };
      return true;
    })()""")
    browser.eval_js("document.querySelector('[data-testid=voice-search-btn]').click()")
    browser.wait_for("document.querySelectorAll('.search-result-card').length >= 1", 30)
    c.check("voice search fills query and searches", browser.eval_js("document.querySelector('.search-box input').value === '西安市第一医院' && Array.from(document.querySelectorAll('.search-result-card')).some(x => x.innerText.includes('西安市第一医院'))"))
    c.check("voice search no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("49-voice-search")

    browser.goto(base + "/#/more")
    browser.wait_for("!!document.querySelector('[data-testid=more-page]')", 30)
    c.check("more page renders grouped entries", browser.eval_js("document.querySelectorAll('.more-card').length >= 15 && document.body.innerText.includes('安装到手机 / 电脑') && document.body.innerText.includes('30 秒上手')"))
    c.check("more page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("50-more-page")

    browser.goto(base + "/#/delivery")
    browser.wait_for("!!document.querySelector('[data-testid=delivery-page]') && document.body.innerText.includes('企业级项目交付')", 30)
    browser.wait_for("document.querySelectorAll('.delivery-stage').length === 5 && document.querySelectorAll('.delivery-check-row').length >= 6", 30)
    c.check("delivery page renders stages and checklist", browser.eval_js("document.querySelectorAll('.delivery-stage').length === 5 && document.querySelectorAll('.delivery-check-row').length >= 6 && document.body.innerText.includes('向南科技')"))
    c.check("delivery page download button", browser.eval_js("!!document.querySelector('[data-testid=delivery-download]') && document.body.innerText.includes('下载项目交付包')"))
    c.check("delivery page no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("51-delivery-center")

    browser.set_viewport(390, 844, mobile=True, scale=2)
    try:
        browser.goto(base + "/#/search")
        browser.wait_for("document.body.innerText.includes('智问搜索')", 30)
        browser.wait_for("!!document.querySelector('.hot-label + .hot-chip:not(.hot-skeleton)')", 30)
        c.check("mobile search no horizontal overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("mobile search bottom tabbar", browser.eval_js("getComputedStyle(document.querySelector('.mobile-tabbar')).display === 'flex' && document.querySelectorAll('.mobile-tabbar button').length === 5"))
        c.check("mobile search voice and quick links", browser.eval_js("!!document.querySelector('[data-testid=voice-search-btn]') && document.querySelectorAll('.quick-link-card').length === 4"))
        c.check("mobile search no console errors", not browser.errors(), str(browser.errors())[:300])
        browser.screenshot("52-mobile-search")
        browser.goto(base + "/#/delivery")
        browser.wait_for("!!document.querySelector('[data-testid=delivery-page]')", 30)
        browser.wait_for("document.querySelectorAll('.delivery-stage').length === 5", 30)
        c.check("mobile delivery no horizontal overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("mobile delivery tabbar active", browser.eval_js("document.querySelector('.mobile-tabbar button.active')?.innerText.includes('交付')"))
        browser.screenshot("53-mobile-delivery")
        browser.goto(base + "/#/chat")
        browser.wait_for("document.body.innerText.includes('通用搜索与问数引擎')", 30)
        c.check("mobile chat composer above tabbar", browser.eval_js("(() => { const c = document.querySelector('.composer'); const t = document.querySelector('.mobile-tabbar'); return !!c && !!t && c.getBoundingClientRect().bottom <= t.getBoundingClientRect().top + 2; })()"))
        c.check("mobile chat no horizontal overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        browser.screenshot("54-mobile-chat")
    finally:
        browser.clear_viewport()


def run_browser_mobile(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: mobile viewport (390x844)")
    browser.set_viewport(390, 844, mobile=True, scale=2)
    try:
        browser.goto(base + "/#/chat")
        browser.wait_for("document.body.innerText.includes('通用搜索与问数引擎')", 25)
        c.check("mobile no horizontal overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
        c.check("mobile sidebar collapsed", browser.eval_js("document.querySelector('.sidebar')?.getBoundingClientRect().width <= 70"))
        c.check("mobile topbar role select visible", browser.eval_js("!!document.querySelector('.topbar-role-select') && getComputedStyle(document.querySelector('.topbar-role-select')).display !== 'none'"))
        c.check("mobile chat home scroll top", browser.eval_js("(document.querySelector('.chat-scroll')?.scrollTop || 0) <= 2"))
        ask_in_page(browser, "2026年各市的报警总数", 1)
        show_table(browser)
        c.check("mobile result table visible", browser.eval_js("(() => { const t = document.querySelector('.result-table tbody'); return !!t && t.innerText.includes('西安市'); })()"))
        c.check("mobile no console errors", not browser.errors(), str(browser.errors())[:300])
        browser.screenshot("15-mobile-chat")
        browser.goto(base + "/#/admin")
        browser.wait_for("document.body.innerText.includes('运营概览')", 25)
        c.check("mobile admin subnav compact", browser.eval_js("document.querySelector('.subnav')?.getBoundingClientRect().height <= 80"))
        c.check("mobile admin no horizontal overflow", browser.eval_js("(() => { const p = document.querySelector('.page'); return !p || p.scrollWidth <= p.clientWidth + 2; })()"))
        browser.goto(base + "/#/submodules")
        browser.wait_for("document.body.innerText.includes('子模块中心')", 25)
        c.check("mobile submodule title readable", browser.eval_js("(() => { const t = document.querySelector('.card-title'); return !!t && t.getBoundingClientRect().height <= 90; })()"))
        st_docs, docs_data = _req_json(base, "GET", "/api/documents?q=" + urllib.parse.quote("E2E 知识文档"))
        doc_items = docs_data.get("documents", []) if st_docs == 200 else []
        if doc_items:
            browser.goto(base + "/#/doc/" + doc_items[0]["id"] + "?q=" + urllib.parse.quote("E2E 知识文档"))
            browser.wait_for("!!document.querySelector('.doc-page') && document.querySelectorAll('.doc-chunk').length >= 1", 25)
            c.check("mobile document viewer no horizontal overflow", browser.eval_js("document.documentElement.scrollWidth <= window.innerWidth + 2"), browser.eval_js("document.documentElement.scrollWidth + '/' + window.innerWidth"))
            c.check("mobile document viewer highlights", browser.eval_js("document.querySelectorAll('.doc-chunk-text mark').length >= 1"))
        c.check("mobile admin no console errors", not browser.errors(), str(browser.errors())[:300])
    finally:
        browser.clear_viewport()


def run_browser_sso_oidc(c: Checker, browser: Browser, base: str, email: str) -> None:
    c.section("Browser: OIDC SSO login flow")
    browser.goto(base + "/")
    browser.wait_for("!!document.querySelector('[data-testid=auth-login]')", 30)
    c.check("oidc login gate shown", browser.eval_js("document.body.innerText.includes('使用 OIDC 登录')"))
    browser.eval_js(js_click_button("使用 OIDC 登录", "document.querySelector('[data-testid=auth-login]')"))
    browser.wait_for("document.body.innerText.includes('智问搜索') || !!document.querySelector('[data-testid=auth-user-card]') || !!document.querySelector('[data-testid=decision-page]')", 40)
    browser.goto(base + "/#/chat")
    browser.wait_for("!!document.querySelector('[data-testid=auth-user-card]')", 40)
    c.check("oidc user card", browser.eval_js("document.querySelector('[data-testid=auth-user-card]').innerText.includes(" + json.dumps(email) + ")"))
    c.check("oidc sso role locked", browser.eval_js("!document.querySelector('.sidebar .role-select')"))
    browser.goto(base + "/#/chat")
    browser.wait_for("document.body.innerText.includes('通用搜索与问数引擎')", 30)
    ask_in_page(browser, "2026年各市的报警总数", 1)
    c.check("oidc ask works", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))"))
    c.check("oidc no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("16-sso-oidc")
    browser.eval_js(js_click_button("退出登录", "document.querySelector('[data-testid=auth-user-card]')"))
    browser.wait_for("!!document.querySelector('[data-testid=auth-login]')", 30)
    c.check("oidc logout returns to login", browser.eval_js("!!document.querySelector('[data-testid=auth-login]')"))


def run_browser_sso_saml(c: Checker, browser: Browser, base: str, email: str) -> None:
    c.section("Browser: SAML 2.0 SSO login flow")
    browser.goto(base + "/")
    browser.wait_for("!!document.querySelector('[data-testid=auth-login]')", 30)
    c.check("saml login gate shown", browser.eval_js("document.body.innerText.includes('使用 SAML 2.0 登录')"))
    browser.eval_js(js_click_button("使用 SAML 2.0 登录", "document.querySelector('[data-testid=auth-login]')"))
    browser.wait_for("document.body.innerText.includes('智问搜索') || !!document.querySelector('[data-testid=auth-user-card]') || !!document.querySelector('[data-testid=decision-page]')", 45)
    browser.goto(base + "/#/chat")
    browser.wait_for("!!document.querySelector('[data-testid=auth-user-card]')", 45)
    c.check("saml user card", browser.eval_js("document.querySelector('[data-testid=auth-user-card]').innerText.includes(" + json.dumps(email) + ")"))
    c.check("saml sso role locked", browser.eval_js("!document.querySelector('.sidebar .role-select')"))
    browser.goto(base + "/#/chat")
    browser.wait_for("document.body.innerText.includes('通用搜索与问数引擎')", 30)
    ask_in_page(browser, "2026年各市的报警总数", 1)
    c.check("saml ask works", browser.eval_js("Array.from(document.querySelectorAll('.ai-card')).some(x => x.innerText.includes('西安市'))"))
    c.check("saml no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("17-sso-saml")


def main() -> int:
    parser = argparse.ArgumentParser(description="ZhiWen end-to-end verification")
    parser.add_argument("--no-browser", action="store_true", help="skip headless Chrome checks")
    parser.add_argument("--keep-temp", action="store_true", help="keep temp data directory")
    parser.add_argument("--screenshots-dir", default=str(DEFAULT_SCREENSHOTS), help="where to save E2E screenshots")
    parser.add_argument("--with-real-llm", action="store_true", help="run real LLM checks using local data/app.db key (never printed)")
    args = parser.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    data_dir = tempfile.mkdtemp(prefix="zhiwen_e2e_")
    c = Checker()
    browser: Browser | None = None
    server1: Server | None = None
    server2: Server | None = None
    server3: Server | None = None
    server4: Server | None = None
    server5: Server | None = None
    jimu_server: StaticHtmlServer | None = None
    host_server: StaticHtmlServer | None = None
    oidc_idp: MockOIDCServer | None = None
    saml_idp: MockSAMLIdP | None = None
    secret = "e2e-embed-secret-change-me"
    try:
        jimu_server = StaticHtmlServer({
            "/": "<!doctype html><html><head><meta charset='utf-8'><title>JimuReport Mock</title></head><body><h1>JimuReport Mock</h1><p>积木报表并排集成模拟服务</p></body></html>",
            "/jmreport/view/rpt-e2e": "<!doctype html><html><head><meta charset='utf-8'><title>JimuReport Mock</title></head><body><h1>JimuReport Mock</h1><p>报表 rpt-e2e 并排渲染成功</p></body></html>",
        })
        server1 = Server(data_dir, env_extra={"ZHIWEN_JIMUREPORT_URL": jimu_server.base, "ZHIWEN_JIMUREPORT_REPORT_ID": "rpt-e2e", "ZHIWEN_ONLINE_SEARCH": "1"}).start()
        run_http_checks(c, HttpClient(server1.base), secret_mode=False)
        run_search_ops_http_checks(c, HttpClient(server1.base))
        run_delivery_http_checks(c, HttpClient(server1.base))
        run_enterprise_http_checks(c, HttpClient(server1.base))
        if args.with_real_llm:
            run_real_llm_checks(c, HttpClient(server1.base), ROOT / "data" / "app.db")
        if not args.no_browser:
            try:
                browser = Browser(Path(args.screenshots_dir))
            except Exception as exc:
                c.skip("browser checks", str(exc))
        if browser:
            run_browser_universal_search(c, browser, server1.base)
            run_browser_engine_page(c, browser, server1.base)
            run_browser_judge_page(c, browser, server1.base)
            run_browser_decision_os(c, browser, server1.base)
            run_browser_design_system(c, browser, server1.base)
            run_browser_simple_and_delivery(c, browser, server1.base)
            run_browser_online_and_api_hub(c, browser, server1.base)
            run_browser_demo_chat(c, browser, server1.base)
            run_browser_scenarios(c, browser, server1.base)
            run_browser_host_pages(c, browser, server1.base)
            run_browser_admin(c, browser, server1.base)
            run_browser_embed_demo(c, browser, server1.base)
            run_browser_actions(c, browser, server1.base)
            run_browser_jimu(c, browser, server1.base)
            host_server = StaticHtmlServer({"/": cross_origin_host_html(server1.base)})
            run_browser_cross_origin(c, browser, host_server.base, server1.base)
            run_browser_mobile(c, browser, server1.base)
        server1.stop()
        server1 = None
        server2 = Server(data_dir, secret=secret).start()
        run_token_http_checks(c, HttpClient(server2.base), secret)
        if browser:
            run_browser_token_mode(c, browser, server2.base, secret)
        server2.stop()
        server2 = None
        server3 = Server(data_dir, env_extra={"ZHIWEN_MCP_CLIENT_ID": "e2e-mcp", "ZHIWEN_MCP_CLIENT_SECRET": "e2e-mcp-secret", "ZHIWEN_MCP_REQUIRE_AUTH": "1"}).start()
        run_mcp_oauth_checks(c, HttpClient(server3.base))
        if browser:
            oidc_idp = MockOIDCServer(role="admin", tenant="acme_oidc", email="oidc.admin@acme.test", name="OIDC Admin").start()
            server4 = Server(data_dir, env_extra={
                "ZHIWEN_AUTH_REQUIRED": "1", "ZHIWEN_AUTH_SECRET": "e2e-auth-secret",
                "ZHIWEN_OIDC_ISSUER": oidc_idp.issuer, "ZHIWEN_OIDC_CLIENT_ID": oidc_idp.client_id,
                "ZHIWEN_OIDC_CLIENT_SECRET": oidc_idp.client_secret,
            })
            server4.env_extra["ZHIWEN_OIDC_REDIRECT_URI"] = server4.base + "/api/auth/oidc/callback"
            server4.start()
            run_browser_sso_oidc(c, browser, server4.base, "oidc.admin@acme.test")
            saml_idp = MockSAMLIdP(role="admin", tenant="acme_saml", email="saml.admin@acme.test", name="SAML Admin").start()
            server5 = Server(data_dir, env_extra={
                "ZHIWEN_AUTH_REQUIRED": "1", "ZHIWEN_AUTH_SECRET": "e2e-auth-secret",
                "ZHIWEN_SAML_IDP_SSO_URL": saml_idp.sso_url, "ZHIWEN_SAML_IDP_X509_CERT": saml_idp.cert_pem,
            })
            saml_idp.sp_entity_id = server5.base + "/api/auth/saml/metadata"
            saml_idp.acs_url = server5.base + "/api/auth/saml/acs"
            server5.env_extra["ZHIWEN_SAML_SP_ENTITY_ID"] = saml_idp.sp_entity_id
            server5.env_extra["ZHIWEN_SAML_ACS_URL"] = saml_idp.acs_url
            server5.start()
            run_browser_sso_saml(c, browser, server5.base, "saml.admin@acme.test")
    except Exception as exc:
        c.failed.append(("unexpected exception", repr(exc)))
        print(f"\nUNEXPECTED ERROR: {exc!r}")
        if server1:
            print(server1.log_tail())
        if server2:
            print(server2.log_tail())
        if server3:
            print(server3.log_tail())
        if server4:
            print(server4.log_tail())
        if server5:
            print(server5.log_tail())
    finally:
        if browser:
            browser.close()
        if server1:
            server1.stop()
        if server2:
            server2.stop()
        if server3:
            server3.stop()
        if server4:
            server4.stop()
        if server5:
            server5.stop()
        if oidc_idp:
            oidc_idp.stop()
        if saml_idp:
            saml_idp.stop()
        if jimu_server:
            jimu_server.stop()
        if host_server:
            host_server.stop()
        if args.keep_temp:
            print(f"\nTemp data kept at: {data_dir}")
        else:
            shutil.rmtree(data_dir, ignore_errors=True)
    print("\n" + "=" * 60)
    print(f"E2E summary: {c.passed} passed, {len(c.failed)} failed, {len(c.skipped)} skipped")
    if c.failed:
        for name, detail in c.failed:
            print(f"  FAILED: {name}  {detail}")
        return 1
    print("ALL E2E CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
