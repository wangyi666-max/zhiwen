import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from app import auth, config  # noqa: E402
from app.main import app  # noqa: E402
from mock_oidc import MockOIDCServer  # noqa: E402
from mock_saml_idp import MockSAMLIdP  # noqa: E402


def _configure_oidc(monkeypatch, idp):
    monkeypatch.setattr(config, "OIDC_ISSUER", idp.issuer)
    monkeypatch.setattr(config, "OIDC_CLIENT_ID", idp.client_id)
    monkeypatch.setattr(config, "OIDC_CLIENT_SECRET", idp.client_secret)
    monkeypatch.setattr(config, "OIDC_REDIRECT_URI", "http://testserver/api/auth/oidc/callback")
    monkeypatch.setattr(config, "OIDC_DISCOVERY_URL", "")
    monkeypatch.setattr(config, "AUTH_REQUIRED", True)
    monkeypatch.setattr(config, "AUTH_SESSION_SECRET", "test-auth-secret")
    auth._DISCOVERY_CACHE.clear()


def test_auth_config_and_required_gate(monkeypatch):
    monkeypatch.setattr(config, "AUTH_REQUIRED", True)
    with TestClient(app) as c:
        cfg = c.get("/api/auth/config")
        assert cfg.status_code == 200 and cfg.json()["auth_required"] is True
        assert c.get("/api/health").status_code == 200
        assert c.post("/api/ask", json={"question": "2026年各市的报警总数"}).status_code == 401
        me = c.get("/api/auth/me").json()
        assert me["authenticated"] is False and me["auth_required"] is True


def test_oidc_login_callback_session_and_role_enforcement(monkeypatch):
    idp = MockOIDCServer(role="admin", tenant="acme_oidc", email="admin@acme.test", name="Acme Admin").start()
    try:
        _configure_oidc(monkeypatch, idp)
        with TestClient(app) as c:
            r = c.get("/api/auth/oidc/login?redirect=/chat", follow_redirects=False)
            assert r.status_code == 302
            loc = r.headers["location"]
            assert loc.startswith(idp.issuer + "/authorize")
            q = parse_qs(urlparse(loc).query)
            assert q["code_challenge_method"] == ["S256"] and q["nonce"] and q["state"]
            r2 = httpx.get(loc, follow_redirects=False)
            assert r2.status_code == 302
            cb = r2.headers["location"]
            assert cb.startswith("http://testserver/api/auth/oidc/callback")
            r3 = c.get(cb.replace("http://testserver", ""), follow_redirects=False)
            assert r3.status_code == 302 and r3.headers["location"] == "/chat"
            me = c.get("/api/auth/me").json()
            assert me["authenticated"] is True
            user = me["user"]
            assert user["auth_method"] == "oidc" and user["role_id"] == "admin" and user["tenant_id"] == "acme_oidc"
            assert user["email"] == "admin@acme.test"
            # SSO role cannot be escalated via request body
            r4 = c.post("/api/ask", json={"question": "2026年各市的报警总数", "role_id": "city"})
            assert r4.status_code == 403
            r5 = c.post("/api/ask", json={"question": "2026年各市的报警总数"})
            assert r5.status_code == 200 and r5.json()["status"] == "ok" and r5.json()["row_count"] == 10
            # tenant from session
            packs = c.get("/api/packs").json()
            assert any(p["id"] == "t-acme_oidc-pack-demo" for p in packs)
            assert c.post("/api/auth/logout").status_code == 200
            assert c.get("/api/auth/me").json()["authenticated"] is False
            assert c.post("/api/ask", json={"question": "2026年各市的报警总数"}).status_code == 401
    finally:
        idp.stop()


def test_oidc_state_and_role_errors(monkeypatch):
    idp = MockOIDCServer(role="no-such-role", tenant="default").start()
    try:
        _configure_oidc(monkeypatch, idp)
        with TestClient(app) as c:
            r = c.get("/api/auth/oidc/login", follow_redirects=False)
            loc = r.headers["location"]
            r2 = httpx.get(loc, follow_redirects=False)
            cb = r2.headers["location"]
            # wrong state
            bad = cb.replace("state=", "state=wrong")
            assert c.get(bad.replace("http://testserver", ""), follow_redirects=False).status_code == 400
            # valid state but role not in pack -> 403
            r3 = c.get(cb.replace("http://testserver", ""), follow_redirects=False)
            assert r3.status_code == 403
    finally:
        idp.stop()


def _configure_saml(monkeypatch, idp):
    monkeypatch.setattr(config, "SAML_IDP_ENTITY_ID", idp.entity_id)
    monkeypatch.setattr(config, "SAML_IDP_SSO_URL", idp.sso_url)
    monkeypatch.setattr(config, "SAML_IDP_X509_CERT", idp.cert_pem)
    monkeypatch.setattr(config, "SAML_SP_ENTITY_ID", "http://testserver/api/auth/saml/metadata")
    monkeypatch.setattr(config, "SAML_ACS_URL", "http://testserver/api/auth/saml/acs")
    monkeypatch.setattr(config, "AUTH_REQUIRED", True)
    monkeypatch.setattr(config, "AUTH_SESSION_SECRET", "test-auth-secret")


def _saml_login(c):
    r = c.get("/api/auth/saml/login?redirect=/chat", follow_redirects=False)
    assert r.status_code == 302
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q["SAMLRequest"] and q["RelayState"]
    return q["RelayState"][0]


def test_saml_metadata_login_acs_and_validation(monkeypatch):
    idp = MockSAMLIdP(role="admin", tenant="acme_saml", email="saml@acme.test", name="SAML Admin").start()
    try:
        _configure_saml(monkeypatch, idp)
        with TestClient(app) as c:
            meta = c.get("/api/auth/saml/metadata")
            assert meta.status_code == 200
            assert config.SAML_SP_ENTITY_ID in meta.text and config.SAML_ACS_URL in meta.text
            relay = _saml_login(c)
            saml = idp.build_response(sp_entity_id=config.SAML_SP_ENTITY_ID, acs_url=config.SAML_ACS_URL)
            r = c.post("/api/auth/saml/acs", data={"SAMLResponse": saml, "RelayState": relay}, follow_redirects=False)
            assert r.status_code == 302 and r.headers["location"] == "/chat"
            me = c.get("/api/auth/me").json()
            assert me["authenticated"] is True
            user = me["user"]
            assert user["auth_method"] == "saml" and user["role_id"] == "admin" and user["tenant_id"] == "acme_saml"
            assert user["email"] == "saml@acme.test"
            r2 = c.post("/api/ask", json={"question": "2026年各市的报警总数"})
            assert r2.status_code == 200 and r2.json()["status"] == "ok"
            assert c.post("/api/ask", json={"question": "2026年各市的报警总数", "role_id": "city"}).status_code == 403
            # assertion-only signature is accepted
            relay2 = _saml_login(c)
            saml2 = idp.build_response(sp_entity_id=config.SAML_SP_ENTITY_ID, acs_url=config.SAML_ACS_URL, sign_assertion_only=True)
            r3 = c.post("/api/auth/saml/acs", data={"SAMLResponse": saml2, "RelayState": relay2}, follow_redirects=False)
            assert r3.status_code == 302
            # tampered assertion rejected
            relay3 = _saml_login(c)
            bad = idp.build_response(sp_entity_id=config.SAML_SP_ENTITY_ID, acs_url=config.SAML_ACS_URL, tamper=True)
            assert c.post("/api/auth/saml/acs", data={"SAMLResponse": bad, "RelayState": relay3}, follow_redirects=False).status_code == 401
            # expired assertion rejected
            relay4 = _saml_login(c)
            expired = idp.build_response(sp_entity_id=config.SAML_SP_ENTITY_ID, acs_url=config.SAML_ACS_URL, not_before=datetime.now(timezone.utc) - timedelta(hours=2), not_after=datetime.now(timezone.utc) - timedelta(hours=1))
            assert c.post("/api/auth/saml/acs", data={"SAMLResponse": expired, "RelayState": relay4}, follow_redirects=False).status_code == 401
            # wrong audience rejected
            relay5 = _saml_login(c)
            wrong_aud = idp.build_response(sp_entity_id=config.SAML_SP_ENTITY_ID, acs_url=config.SAML_ACS_URL, audience="urn:other-sp")
            assert c.post("/api/auth/saml/acs", data={"SAMLResponse": wrong_aud, "RelayState": relay5}, follow_redirects=False).status_code == 401
            # wrong relay state rejected
            relay6 = _saml_login(c)
            good = idp.build_response(sp_entity_id=config.SAML_SP_ENTITY_ID, acs_url=config.SAML_ACS_URL)
            assert c.post("/api/auth/saml/acs", data={"SAMLResponse": good, "RelayState": "wrong-relay"}, follow_redirects=False).status_code == 400
    finally:
        idp.stop()
