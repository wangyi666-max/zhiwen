import json

from fastapi.testclient import TestClient

from app.main import app


def _rpc(c, method, params=None, req_id=1):
    return c.post("/mcp", json={"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})


def test_mcp_info_initialize_and_tools():
    with TestClient(app) as c:
        info = c.get("/mcp").json()
        assert info["read_only"] is True and "zhiwen_search" in info["tools"]
        init = _rpc(c, "initialize", {"protocolVersion": "2025-06-18"}).json()
        assert init["result"]["serverInfo"]["name"] == "zhiwen"
        assert init["result"]["capabilities"]["tools"] == {"listChanged": False}
        tools = _rpc(c, "tools/list").json()["result"]["tools"]
        names = {t["name"] for t in tools}
        assert {"zhiwen_search", "zhiwen_ask", "zhiwen_list_metrics", "zhiwen_get_pack"} <= names
        assert _rpc(c, "ping").json()["result"] == {}


def test_mcp_tool_calls():
    with TestClient(app) as c:
        search = _rpc(c, "tools/call", {"name": "zhiwen_search", "arguments": {"query": "西安长安客运有限公司", "role_id": "province"}}).json()
        payload = json.loads(search["result"]["content"][0]["text"])
        assert payload["total"] >= 1 and any(b["kind"] == "entity" for b in payload["blocks"])
        ask = _rpc(c, "tools/call", {"name": "zhiwen_ask", "arguments": {"question": "2026年各市的报警总数", "role_id": "province"}}).json()
        ask_payload = json.loads(ask["result"]["content"][0]["text"])
        assert ask_payload["status"] == "ok" and ask_payload["path"] == "metric" and ask_payload["row_count"] == 10
        tx = _rpc(c, "tools/call", {"name": "zhiwen_ask", "arguments": {"question": "帮我订一张去北京的机票"}}).json()
        tx_payload = json.loads(tx["result"]["content"][0]["text"])
        assert tx_payload["status"] == "refused" and tx_payload["trace"]["decision"] == "out_of_scope"
        metrics = _rpc(c, "tools/call", {"name": "zhiwen_list_metrics", "arguments": {}}).json()
        metrics_payload = json.loads(metrics["result"]["content"][0]["text"])
        assert len(metrics_payload["metrics"]) >= 10
        pack = _rpc(c, "tools/call", {"name": "zhiwen_get_pack", "arguments": {"pack_id": "pack-retail"}}).json()
        pack_payload = json.loads(pack["result"]["content"][0]["text"])
        assert pack_payload["id"] == "pack-retail" and pack_payload["counts"]["metrics"] >= 10


def test_mcp_errors_notifications_and_batch():
    with TestClient(app) as c:
        assert _rpc(c, "unknown/method").json()["error"]["code"] == -32601
        assert _rpc(c, "tools/call", {"name": "no_such_tool", "arguments": {}}).json()["error"]["code"] == -32602
        bad = c.post("/mcp", content="not-json", headers={"Content-Type": "application/json"})
        assert bad.status_code == 400
        note = c.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"})
        assert note.status_code == 202
        batch = c.post("/mcp", json=[
            {"jsonrpc": "2.0", "id": 1, "method": "ping"},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ])
        assert batch.status_code == 200 and len(batch.json()) == 2
        empty = c.post("/mcp", json=[{"jsonrpc": "2.0", "method": "notifications/initialized"}])
        assert empty.status_code == 202
        err = _rpc(c, "tools/call", {"name": "zhiwen_get_pack", "arguments": {"pack_id": "pack-missing"}}).json()
        assert err["result"]["isError"] is True
