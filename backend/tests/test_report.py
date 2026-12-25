from fastapi.testclient import TestClient

from app.main import app


def test_message_and_session_report():
    with TestClient(app) as c:
        msg = c.post("/api/ask", json={"question": "2026年各市的报警总数", "role_id": "province"}).json()
        r = c.get(f"/api/messages/{msg['id']}/report")
        assert r.status_code == 200
        assert "text/markdown" in r.headers["content-type"]
        text = r.text
        assert "智问问数报告" in text and "2026年各市的报警总数" in text
        assert "## 数据" in text and "西安市" in text
        assert "```sql" in text and "## 溯源" in text
        assert c.get("/api/messages/no-such/report").status_code == 404

        sid = msg["session_id"]
        c.post("/api/ask", json={"question": "那按报警类型看呢", "session_id": sid, "role_id": "province"})
        sr = c.get(f"/api/sessions/{sid}/report")
        assert sr.status_code == 200
        assert "智问会话报告" in sr.text and "那按报警类型看呢" in sr.text
        assert c.get("/api/sessions/no-such/report").status_code == 404
