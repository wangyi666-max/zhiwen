import json
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import sql_guard
from app.main import app


def _sales_pack(ds_id: str, name: str = "真实数据库测试包") -> dict:
    return {
        "name": name, "version": "1.0.0", "description": "real database integration", "datasource_id": ds_id,
        "metrics": [{"name": "销售额", "aliases": ["销售额", "销售金额"], "description": "销售额合计", "expression": "SUM(s.amount)", "base_table": "fact_sales", "format": "number", "unit": "元"}],
        "dimensions": [{"name": "区域", "aliases": ["区域", "地区"], "column_ref": "s.region", "kind": "category", "values": ["西安", "宝鸡"], "value_aliases": {}, "description": "区域"}],
        "joins": [], "terms": [],
        "tables": [{"table_name": "fact_sales", "description": "销售事实表", "aliases": ["销售"]}],
        "columns": [{"table_name": "fact_sales", "column_name": "region", "description": "区域", "aliases": []}, {"table_name": "fact_sales", "column_name": "amount", "description": "金额", "aliases": []}],
        "examples": [], "apis": [], "faqs": [],
        "roles": [{"id": "province", "name": "省厅监管员", "description": "", "row_rules": [], "col_rules": []}],
        "routing": {"thresholds": {"route": 0.72, "clarify": 0.4}, "base_aliases": {"fact_sales": "s"}},
    }


def test_postgresql_real_datasource():
    embedded_postgres = pytest.importorskip("embedded_postgres")
    psycopg2 = pytest.importorskip("psycopg2")
    pgdir = Path(tempfile.mkdtemp(prefix="zw_pg_test_"))
    srv = embedded_postgres.get_server(pgdir / "pgdata", cleanup_mode="delete")
    try:
        uri = srv.get_uri()
        conn = psycopg2.connect(uri)
        cur = conn.cursor()
        cur.execute("CREATE TABLE fact_sales (id serial primary key, region text, amount numeric(12,2), sale_date date)")
        cur.execute("INSERT INTO fact_sales(region, amount, sale_date) VALUES ('西安', 100.5, '2026-01-15'), ('西安', 200.0, '2026-02-15'), ('宝鸡', 50.0, '2026-01-20')")
        conn.commit()
        conn.close()
        with TestClient(app) as c:
            h = {"X-Tenant-Id": "pg_real"}
            r = c.post("/api/datasources", json={"name": "PostgreSQL 真实库", "kind": "postgresql", "location": uri.replace("postgresql://", "postgresql+psycopg2://")}, headers=h)
            assert r.status_code == 200, r.text
            ds_id = r.json()["id"]
            assert "fact_sales" in r.json()["tables"]
            schema = c.get(f"/api/datasources/{ds_id}/schema", headers=h).json()
            assert any(t["table_name"] == "fact_sales" and t["row_count"] == 3 for t in schema["tables"])
            r = c.post("/api/packs/import", json={"pack": _sales_pack(ds_id), "activate": True}, headers=h)
            assert r.status_code == 200, r.text
            r = c.post("/api/ask", json={"question": "各区域的销售额", "role_id": "province"}, headers=h)
            assert r.status_code == 200
            msg = r.json()
            assert msg["status"] == "ok" and msg["path"] == "metric", msg
            assert msg["columns"] == ["区域", "销售额"]
            rows = {row[0]: row[1] for row in msg["rows"]}
            assert rows["西安"] == 300.5 and rows["宝鸡"] == 50.0
            assert "fact_sales" in msg["sql"] and "LIMIT" in msg["sql"].upper()
            bad = c.post("/api/sql/run", json={"sql": "DELETE FROM fact_sales", "datasource_id": ds_id}, headers=h)
            assert bad.status_code == 400
    finally:
        srv.cleanup()


@pytest.mark.skipif(not os.environ.get("ZHIWEN_TEST_MYSQL_URL"), reason="set ZHIWEN_TEST_MYSQL_URL to run real MySQL/MariaDB test")
def test_mysql_real_datasource():
    pymysql = pytest.importorskip("pymysql")
    url = os.environ["ZHIWEN_TEST_MYSQL_URL"]
    # URL format: mysql+pymysql://user:pass@host:port/db
    from urllib.parse import urlparse
    u = urlparse(url)
    conn = pymysql.connect(host=u.hostname, port=u.port or 3306, user=u.username, password=u.password or "", database=u.path.lstrip("/"), autocommit=True)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS fact_sales")
    cur.execute("CREATE TABLE fact_sales (id INT AUTO_INCREMENT PRIMARY KEY, region VARCHAR(32), amount DECIMAL(12,2), sale_date DATE)")
    cur.execute("INSERT INTO fact_sales(region, amount, sale_date) VALUES ('西安', 100.5, '2026-01-15'), ('西安', 200.0, '2026-02-15'), ('宝鸡', 50.0, '2026-01-20')")
    conn.close()
    with TestClient(app) as c:
        h = {"X-Tenant-Id": "mysql_real"}
        r = c.post("/api/datasources", json={"name": "MySQL 真实库", "kind": "mysql", "location": url}, headers=h)
        assert r.status_code == 200, r.text
        ds_id = r.json()["id"]
        assert "fact_sales" in r.json()["tables"]
        r = c.post("/api/packs/import", json={"pack": _sales_pack(ds_id, "MySQL 测试包"), "activate": True}, headers=h)
        assert r.status_code == 200, r.text
        r = c.post("/api/ask", json={"question": "各区域的销售额", "role_id": "province"}, headers=h)
        assert r.status_code == 200
        msg = r.json()
        assert msg["status"] == "ok" and msg["path"] == "metric", msg
        rows = {row[0]: row[1] for row in msg["rows"]}
        assert rows["西安"] == 300.5 and rows["宝鸡"] == 50.0
        assert c.post("/api/sql/run", json={"sql": "DELETE FROM fact_sales", "datasource_id": ds_id}, headers=h).status_code == 400


def test_dm_dialect_and_datasource_validation():
    assert sql_guard._dialect_for({"kind": "dm"}) == "postgres"
    assert sql_guard._dialect_for({"kind": "postgresql"}) == "postgres"
    assert sql_guard._dialect_for({"kind": "mysql"}) == "mysql"
    guard = sql_guard.validate_sql("SELECT region, SUM(amount) FROM fact_sales GROUP BY region", {"fact_sales"}, dialect="postgres")
    assert "LIMIT" in guard["sql"].upper()
    with TestClient(app) as c:
        h = {"X-Tenant-Id": "ds_validation"}
        assert c.post("/api/datasources", json={"name": "bad pg", "kind": "postgresql", "location": "mysql+pymysql://x/y"}, headers=h).status_code == 400
        assert c.post("/api/datasources", json={"name": "bad mysql", "kind": "mysql", "location": "postgresql://x/y"}, headers=h).status_code == 400
        assert c.post("/api/datasources", json={"name": "bad kind", "kind": "oracle", "location": "x"}, headers=h).status_code == 400
        r = c.post("/api/datasources", json={"name": "dm", "kind": "dm", "location": "dm+dmPython://user:pass@127.0.0.1:5236/DAMENG"}, headers=h)
        assert r.status_code == 400 and "连接失败" in r.text


def test_http_business_api_real_http():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_GET(self):
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            seen.append(q)
            plate = (q.get("plate") or ["陕A00001"])[0]
            payload = {"data": {"plate_no": plate, "address": "西安市雁塔区科技路", "speed": 62, "direction": "东", "online_status": "在线", "updated_at": "2026-11-30 10:00:00", "vehicle_id": "V00002"}}
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with TestClient(app) as c:
            h = {"X-Tenant-Id": "http_api_real"}
            pack = c.get("/api/packs/pack-demo/export").json()
            pack["id"] = "pack-http-api"
            pack["name"] = "真实 HTTP 业务接口测试包"
            pack["apis"][0]["url"] = f"http://127.0.0.1:{port}/vehicle_location?plate={{plate}}"
            r = c.post("/api/packs/import", json={"pack": pack, "activate": True}, headers=h)
            assert r.status_code == 200, r.text
            r = c.post("/api/ask", json={"question": "陕A00001现在在哪里？", "role_id": "province"}, headers=h)
            assert r.status_code == 200
            msg = r.json()
            assert msg["status"] == "ok" and msg["path"] == "api", msg
            assert seen and seen[0].get("plate") == ["陕A00001"]
            text = json.dumps(msg, ensure_ascii=False)
            assert "西安市雁塔区科技路" in text and "陕A00001" in text
    finally:
        srv.shutdown()
        srv.server_close()
