import time

import pytest
from fastapi.testclient import TestClient

from app import config, embed
from app.main import app


def test_sign_verify_roundtrip(monkeypatch):
    monkeypatch.setattr(config, "EMBED_SECRET", "test-secret")
    token = embed.sign_token({"sub": "u-001", "role_id": "city", "pack_id": "pack-demo", "name": "王毅"})
    data = embed.verify_token(token)
    assert data["user"] == "u-001"
    assert data["role_id"] == "city"
    assert data["pack_id"] == "pack-demo"
    assert data["claims"]["name"] == "王毅"
    assert data["expires_at"] > int(time.time())


def test_verify_rejects_tamper_expired_and_missing_secret(monkeypatch):
    monkeypatch.setattr(config, "EMBED_SECRET", "test-secret")
    token = embed.sign_token({"sub": "u-001", "role_id": "province"})
    with pytest.raises(ValueError):
        embed.verify_token(token + "x")
    with pytest.raises(ValueError):
        embed.verify_token("not-a-token")
    expired = embed.sign_token({"sub": "u-001", "exp": int(time.time()) - 10})
    with pytest.raises(ValueError):
        embed.verify_token(expired)
    monkeypatch.setattr(config, "EMBED_SECRET", "")
    with pytest.raises(ValueError):
        embed.sign_token({"sub": "u-001"})
    with pytest.raises(ValueError):
        embed.verify_token(token)


def test_embed_endpoints(monkeypatch):
    monkeypatch.setattr(config, "EMBED_SECRET", "test-secret")
    with TestClient(app) as c:
        cfg = c.get("/api/embed/config").json()
        assert cfg["secret_configured"] is True and cfg["demo_mode"] is False
        token = embed.sign_token({"sub": "u-001", "role_id": "city", "pack_id": "pack-demo"})
        r = c.post("/api/embed/session", json={"token": token})
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True and data["role_id"] == "city" and data["pack_id"] == "pack-demo"
        assert c.post("/api/embed/session", json={"token": "bad"}).status_code == 401
    monkeypatch.setattr(config, "EMBED_SECRET", "")
    with TestClient(app) as c:
        assert c.get("/api/embed/config").json()["demo_mode"] is True
        assert c.post("/api/embed/session", json={"token": "bad"}).status_code == 401


def test_embed_session_rejects_unknown_pack_or_role(monkeypatch):
    monkeypatch.setattr(config, "EMBED_SECRET", "test-secret")
    with TestClient(app) as c:
        bad_pack = embed.sign_token({"sub": "u-001", "role_id": "province", "pack_id": "pack-missing"})
        assert c.post("/api/embed/session", json={"token": bad_pack}).status_code == 401
        bad_role = embed.sign_token({"sub": "u-001", "role_id": "no-such-role", "pack_id": "pack-demo"})
        assert c.post("/api/embed/session", json={"token": bad_role}).status_code == 401
        good = embed.sign_token({"sub": "u-001", "role_id": "city", "pack_id": "pack-demo"})
        assert c.post("/api/embed/session", json={"token": good}).status_code == 200
