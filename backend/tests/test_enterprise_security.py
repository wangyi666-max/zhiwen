import pytest

from app import config, connections, online_search, tenant as tenant_mod


def test_connector_blocks_private_urls(monkeypatch):
    monkeypatch.setattr(config, "CONNECTOR_ALLOW_PRIVATE", False)
    monkeypatch.setattr(config, "CONNECTOR_ALLOW_HOSTS", [])
    for url in ("http://127.0.0.1:8000", "http://localhost:8000", "http://169.254.169.254/latest", "http://10.0.0.5/api"):
        with pytest.raises(ValueError, match="SSRF"):
            connections.save_connection({"name": "内网测试", "base_url": url, "path": "/health"})


def test_connector_allow_private_override(monkeypatch):
    monkeypatch.setattr(config, "CONNECTOR_ALLOW_PRIVATE", True)
    saved = connections.save_connection({"name": "内网允许", "base_url": "http://127.0.0.1:8000", "path": "/api/health"})
    assert saved["base_url"] == "http://127.0.0.1:8000"
    assert connections.delete_connection(saved["id"]) is True


def test_connector_tenant_isolation():
    token = tenant_mod.set_tenant("tenant-connector-a")
    try:
        saved = connections.save_connection({"name": "租户 A 连接", "base_url": "https://example.com", "path": "/api/health"})
    finally:
        tenant_mod.reset_tenant(token)
    assert all(x["id"] != saved["id"] for x in connections.public_connections())
    token = tenant_mod.set_tenant("tenant-connector-a")
    try:
        assert any(x["id"] == saved["id"] for x in connections.public_connections())
        assert connections.delete_connection(saved["id"]) is True
    finally:
        tenant_mod.reset_tenant(token)


def test_online_provider_tenant_isolation():
    token = tenant_mod.set_tenant("tenant-search-a")
    try:
        online_search.save_provider("searxng", base_url="https://searx.tenant-a.example", enabled=True)
        mine = {p["id"]: p for p in online_search.public_providers()}
        assert mine["searxng"]["base_url"] == "https://searx.tenant-a.example"
    finally:
        tenant_mod.reset_tenant(token)
    default = {p["id"]: p for p in online_search.public_providers()}
    assert default["searxng"]["base_url"] != "https://searx.tenant-a.example"
