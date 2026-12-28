"""Project-based delivery center (2.13.0)."""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

from fastapi.testclient import TestClient

from app.main import app


def test_delivery_overview():
    with TestClient(app) as c:
        r = c.get("/api/delivery/overview")
        assert r.status_code == 200, r.text
        data = r.json()
        assert "向南科技" in data["project"]["name"]
        assert data["project"]["version"] == "2.13.0"
        assert data["project"]["active_pack"]["id"]
        assert len(data["stages"]) == 5
        assert [s["status"] for s in data["stages"]][0] == "ready"
        assert len(data["deliverables"]) >= 8
        assert len(data["acceptance"]) >= 6
        assert len(data["quick_start"]) == 3
        assert len(data["demo_script"]) == 5
        assert len(data["human_checks"]) == 11
        assert sum(1 for h in data["human_checks"] if h["status"] == "passed") == 10
        assert data["metrics"]["engines"] == 9
        assert data["metrics"]["scenarios"] == 13
        assert data["metrics"]["admin_modules"] == 18
        assert len(data["engine_delivery"]) >= 4
        assert data["engine"]["business_agnostic"] is True
        assert any(e["where"] == "/api/engine/decide" for e in data["engine_delivery"])
        assert any(link["path"] == "/#/delivery" for link in data["links"])


def test_delivery_package_zip_and_manifest():
    with TestClient(app) as c:
        r = c.get("/api/delivery/package")
        assert r.status_code == 200, r.text
        assert r.headers["content-type"].startswith("application/zip")
        assert "zhiwen-delivery-2.13.0.zip" in r.headers.get("content-disposition", "")
        with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
            names = set(zf.namelist())
            expected = {
                "README.md", "01-项目计划.md", "02-验收清单.md", "03-演示脚本.md",
                "04-上线检查清单.md", "05-真人验收脚本.md", "06-企业级决策引擎.md", "config-pack.json", "manifest.json",
            }
            assert expected.issubset(names), names
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            assert manifest["version"] == "2.13.0"
            assert manifest["active_pack"]["id"]
            listed = {f["path"]: f for f in manifest["files"]}
            assert set(listed) == names - {"manifest.json"}
            for path, meta in listed.items():
                raw = zf.read(path)
                assert meta["bytes"] == len(raw)
                assert meta["sha256"] == hashlib.sha256(raw).hexdigest()
            pack = json.loads(zf.read("config-pack.json").decode("utf-8"))
            assert pack["id"] == manifest["active_pack"]["id"]
            assert pack["metrics"]
            all_text = "\n".join(zf.read(n).decode("utf-8", errors="ignore") for n in names)
            for forbidden in ("sk-", "api_key", "password=", "LLM_API_KEY=", "ZHIWEN_EMBED_SECRET="):
                assert forbidden not in all_text, forbidden


def test_delivery_overview_tenant_isolated():
    with TestClient(app) as c:
        r = c.get("/api/delivery/overview", headers={"X-Tenant-Id": "acme-delivery"})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["project"]["active_pack"]["id"].startswith("t-acme-delivery-")
        pkg = c.get("/api/delivery/package", headers={"X-Tenant-Id": "acme-delivery"})
        assert pkg.status_code == 200
        with zipfile.ZipFile(io.BytesIO(pkg.content)) as zf:
            pack = json.loads(zf.read("config-pack.json").decode("utf-8"))
            assert pack["id"].startswith("t-acme-delivery-")
