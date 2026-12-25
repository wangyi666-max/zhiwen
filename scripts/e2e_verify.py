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
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
DEFAULT_SCREENSHOTS = ROOT / "data" / "e2e-screenshots"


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
    def __init__(self, data_dir: str, secret: str | None = None) -> None:
        self.data_dir = data_dir
        self.secret = secret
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
             "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--window-size=1440,1000", "about:blank"],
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
        res = self.send("Runtime.evaluate", {"expression": expr, "awaitPromise": await_promise, "returnByValue": True})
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

    def screenshot(self, name: str) -> None:
        if not self.screenshots_dir:
            return
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        res = self.send("Page.captureScreenshot", {"format": "png"})
        (self.screenshots_dir / f"{name}.png").write_bytes(base64.b64decode(res["data"]))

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
    status, last_retail = client.json("GET", "/api/eval/last?pack_id=pack-retail")
    c.check("eval last filtered by pack", status == 200 and last_retail.get("pack_id") == "pack-retail" and last_retail.get("passed") == 13)
    status, hist_retail = client.json("GET", "/api/eval/history?pack_id=pack-retail")
    c.check("eval history filtered by pack", status == 200 and len(hist_retail) >= 1 and all(h.get("pack_id") == "pack-retail" for h in hist_retail))
    status, cases_retail = client.json("GET", "/api/eval/cases?pack_id=pack-retail")
    c.check("eval cases filtered by pack", status == 200 and len(cases_retail) == 13)
    status, ev_missing = client.json("POST", "/api/eval/run", {"mode": "local", "pack_id": "pack-missing"})
    c.eq("eval unknown pack 404", status, 404)
    status, sev = client.json("POST", "/api/eval/search", {}, timeout=180)
    c.check("search eval 10/10", status == 200 and sev.get("total") == 10 and sev.get("passed") == 10 and sev.get("accuracy") == 100.0, str(sev)[:200])
    status, sev_last = client.json("GET", "/api/eval/search/last")
    c.check("search eval last", status == 200 and sev_last.get("total") == 10 and sev_last.get("passed") == 10)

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

    c.section("HTTP: read-only MCP")
    status, info = client.json("GET", "/mcp")
    c.check("MCP info", status == 200 and info.get("read_only") is True and set(info.get("tools", [])) >= {"zhiwen_search", "zhiwen_ask", "zhiwen_list_metrics", "zhiwen_get_pack"})
    def rpc(method, params=None, req_id=1):
        return client.json("POST", "/mcp", {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})
    status, init = rpc("initialize", {"protocolVersion": "2025-06-18"})
    c.check("MCP initialize", status == 200 and init.get("result", {}).get("serverInfo", {}).get("name") == "zhiwen")
    status, tools = rpc("tools/list")
    c.check("MCP tools/list", status == 200 and len(tools.get("result", {}).get("tools", [])) == 4)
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


def run_browser_demo_chat(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: chat / follow-up / trace / report link")
    browser.goto(base + "/")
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
    browser.eval_js("""(() => { const el = document.querySelector('.pack-select'); const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; setter.call(el, 'pack-demo'); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()""")
    browser.wait_for("document.querySelector('.pack-select')?.value === 'pack-demo' && document.body.innerText.includes('企业车辆')", 30)
    c.check("pack switch back to traffic", browser.eval_js("document.querySelector('.pack-select').value === 'pack-demo'"))
    c.check("role/pack switch no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()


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
    browser.wait_for("document.body.innerText.includes('通用引擎能力地图')", 30)
    c.check("architecture capability map", browser.eval_js("document.body.innerText.includes('已加载业务包') && document.body.innerText.includes('接入与交互层')"))
    c.check("architecture no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.events.clear()
    browser.screenshot("06-architecture")


def run_browser_admin(c: Checker, browser: Browser, base: str) -> None:
    c.section("Browser: admin 14 modules + eval UI")
    browser.goto(base + "/#/admin")
    browser.wait_for("document.body.innerText.includes('累计问数')", 30)
    nav = browser.eval_js("Array.from(document.querySelectorAll('.subnav-item')).map(x => x.innerText.trim())")
    c.eq("admin nav count 14", len(nav), 14)
    c.check("admin overview no console errors", not browser.errors(), str(browser.errors())[:300])
    browser.screenshot("07-admin-overview")
    sections = [
        ("效果评测", "效果评测（闭卷基准集）"),
        ("审计与缺口", "审计日志"),
        ("业务配置包", "业务配置包"),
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


def main() -> int:
    parser = argparse.ArgumentParser(description="ZhiWen end-to-end verification")
    parser.add_argument("--no-browser", action="store_true", help="skip headless Chrome checks")
    parser.add_argument("--keep-temp", action="store_true", help="keep temp data directory")
    parser.add_argument("--screenshots-dir", default=str(DEFAULT_SCREENSHOTS), help="where to save E2E screenshots")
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
    secret = "e2e-embed-secret-change-me"
    try:
        server1 = Server(data_dir).start()
        run_http_checks(c, HttpClient(server1.base), secret_mode=False)
        if not args.no_browser:
            try:
                browser = Browser(Path(args.screenshots_dir))
            except Exception as exc:
                c.skip("browser checks", str(exc))
        if browser:
            run_browser_demo_chat(c, browser, server1.base)
            run_browser_host_pages(c, browser, server1.base)
            run_browser_admin(c, browser, server1.base)
            run_browser_embed_demo(c, browser, server1.base)
        server1.stop()
        server1 = None
        server2 = Server(data_dir, secret=secret).start()
        run_token_http_checks(c, HttpClient(server2.base), secret)
        if browser:
            run_browser_token_mode(c, browser, server2.base, secret)
    except Exception as exc:
        c.failed.append(("unexpected exception", repr(exc)))
        print(f"\nUNEXPECTED ERROR: {exc!r}")
        if server1:
            print(server1.log_tail())
        if server2:
            print(server2.log_tail())
    finally:
        if browser:
            browser.close()
        if server1:
            server1.stop()
        if server2:
            server2.stop()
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
