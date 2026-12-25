"""Enterprise SSO: OIDC Authorization Code + SAML 2.0 SP + signed sessions."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
import zlib
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse

from . import appdb, config, tenant as tenant_mod

router = APIRouter(prefix="/api/auth", tags=["auth"])

STATE_COOKIE = "zhiwen_auth_state"
STATE_TTL = 600


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _secret() -> str:
    return config.AUTH_SESSION_SECRET or config.EMBED_SECRET or "zhiwen-dev-session-secret"


def sign_session(claims: dict[str, Any], *, ttl_seconds: int | None = None) -> str:
    now = int(time.time())
    payload = dict(claims)
    payload.setdefault("iat", now)
    payload.setdefault("exp", now + int(ttl_seconds or config.AUTH_SESSION_TTL))
    payload.setdefault("iss", "zhiwen")
    body = _b64e(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64e(sig)}"


def verify_session(token: str) -> dict[str, Any]:
    if not token or "." not in token:
        raise ValueError("会话令牌格式无效")
    body, sig = token.rsplit(".", 1)
    expected = _b64e(hmac.new(_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise ValueError("会话令牌签名无效")
    try:
        data = json.loads(_b64d(body).decode("utf-8"))
    except Exception as exc:
        raise ValueError("会话令牌内容无效") from exc
    if int(data.get("exp", 0)) < int(time.time()):
        raise ValueError("会话已过期")
    return data


def current_user(request: Request) -> dict[str, Any] | None:
    token = request.cookies.get(config.AUTH_COOKIE_NAME)
    if not token:
        return None
    try:
        return verify_session(token)
    except ValueError:
        return None


def set_session_cookie(response: Response, user: dict[str, Any]) -> None:
    token = sign_session(user)
    response.set_cookie(
        config.AUTH_COOKIE_NAME, token, max_age=config.AUTH_SESSION_TTL,
        httponly=True, secure=config.AUTH_COOKIE_SECURE, samesite="lax", path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(config.AUTH_COOKIE_NAME, path="/")


def _set_state_cookie(response: Response, data: dict[str, Any]) -> None:
    token = sign_session({"typ": "auth_state", **data}, ttl_seconds=STATE_TTL)
    response.set_cookie(STATE_COOKIE, token, max_age=STATE_TTL, httponly=True, secure=config.AUTH_COOKIE_SECURE, samesite="lax", path="/")


def _read_state_cookie(request: Request) -> dict[str, Any]:
    token = request.cookies.get(STATE_COOKIE)
    if not token:
        raise HTTPException(400, "登录状态已失效，请重新发起登录")
    try:
        data = verify_session(token)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if data.get("typ") != "auth_state":
        raise HTTPException(400, "登录状态类型无效")
    return data


def _safe_redirect(value: str | None) -> str:
    raw = (value or "/").strip()
    if raw.startswith("/") and not raw.startswith("//"):
        return raw
    return "/"


def _oidc_enabled() -> bool:
    return bool(config.OIDC_ISSUER and config.OIDC_CLIENT_ID)


def _saml_enabled() -> bool:
    return bool(config.SAML_IDP_SSO_URL and config.SAML_IDP_X509_CERT)


def public_config() -> dict[str, Any]:
    return {
        "auth_required": config.AUTH_REQUIRED,
        "session_ttl": config.AUTH_SESSION_TTL,
        "providers": {
            "oidc": {"enabled": _oidc_enabled(), "issuer": config.OIDC_ISSUER, "login_url": "/api/auth/oidc/login"},
            "saml": {"enabled": _saml_enabled(), "idp_entity_id": config.SAML_IDP_ENTITY_ID, "login_url": "/api/auth/saml/login", "metadata_url": "/api/auth/saml/metadata"},
        },
    }


def _map_claims(claims: dict[str, Any], *, default_role: str, default_tenant: str, role_claim: str, tenant_claim: str, pack_claim: str) -> dict[str, Any]:
    role = str(claims.get(role_claim) or claims.get("role") or default_role).strip() or default_role
    tenant = tenant_mod.normalize_tenant(str(claims.get(tenant_claim) or claims.get("tenant") or default_tenant))
    pack_id = str(claims.get(pack_claim) or claims.get("pack_id") or "").strip() or None
    return {
        "sub": str(claims.get("sub") or claims.get("name_id") or claims.get("email") or "sso-user"),
        "email": str(claims.get("email") or ""),
        "name": str(claims.get("name") or claims.get("display_name") or claims.get("preferred_username") or claims.get("email") or "SSO 用户"),
        "role_id": role,
        "tenant_id": tenant,
        "pack_id": pack_id,
        "auth_method": "sso",
    }


def _validate_role_and_tenant(user: dict[str, Any]) -> dict[str, Any]:
    from . import pack as pack_mod

    tid = tenant_mod.normalize_tenant(user.get("tenant_id"))
    if tid != tenant_mod.DEFAULT_TENANT:
        pack_mod.ensure_tenant(tid)
    try:
        p = pack_mod.load_pack(user.get("pack_id") or pack_mod.active_pack_id(tid), tenant_id=tid)
    except KeyError as exc:
        raise HTTPException(403, f"业务配置包不存在：{exc}")
    role_id = user.get("role_id") or "province"
    if not any(r["id"] == role_id for r in p.roles):
        raise HTTPException(403, f"角色未授权：{role_id}")
    user["tenant_id"] = tid
    user["pack_id"] = p.id
    return user


_DISCOVERY_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def _oidc_discovery() -> dict[str, Any]:
    url = config.OIDC_DISCOVERY_URL or f"{config.OIDC_ISSUER}/.well-known/openid-configuration"
    now = time.time()
    cached = _DISCOVERY_CACHE.get(url)
    if cached and now - cached[0] < 300:
        return cached[1]
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        raise HTTPException(502, f"OIDC 发现文档获取失败：{exc}")
    if config.OIDC_ISSUER and data.get("issuer") and data["issuer"].rstrip("/") != config.OIDC_ISSUER:
        raise HTTPException(502, "OIDC issuer 不匹配")
    _DISCOVERY_CACHE[url] = (now, data)
    return data


def _verify_id_token(id_token: str, discovery: dict[str, Any], nonce: str) -> dict[str, Any]:
    try:
        import jwt
        from jwt import PyJWKClient
    except Exception as exc:  # pragma: no cover
        raise HTTPException(500, "服务端缺少 PyJWT，无法校验 OIDC ID Token") from exc
    jwks_uri = discovery.get("jwks_uri")
    if not jwks_uri:
        raise HTTPException(502, "OIDC 发现文档缺少 jwks_uri")
    try:
        jwk_client = PyJWKClient(jwks_uri, cache_keys=True, lifespan=300)
        signing_key = jwk_client.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token, signing_key.key, algorithms=["RS256", "RS384", "RS512", "ES256", "ES384", "PS256"],
            audience=config.OIDC_CLIENT_ID, issuer=config.OIDC_ISSUER or discovery.get("issuer"),
            options={"require": ["exp", "iat", "sub"]},
        )
    except Exception as exc:
        raise HTTPException(401, f"OIDC ID Token 校验失败：{exc}")
    if nonce and claims.get("nonce") != nonce:
        raise HTTPException(401, "OIDC nonce 校验失败")
    return claims


@router.get("/config")
def auth_config() -> dict[str, Any]:
    return public_config()


@router.get("/me")
def auth_me(request: Request) -> dict[str, Any]:
    user = getattr(request.state, "user", None) or current_user(request)
    if not user:
        return {"authenticated": False, "auth_required": config.AUTH_REQUIRED, "user": None}
    return {"authenticated": True, "auth_required": config.AUTH_REQUIRED, "user": user}


@router.get("/oidc/login")
def oidc_login(redirect: str = "/") -> Response:
    if not _oidc_enabled():
        raise HTTPException(400, "OIDC 未配置")
    discovery = _oidc_discovery()
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(48)
    challenge = _b64e(hashlib.sha256(verifier.encode("ascii")).digest())
    params = {
        "response_type": "code",
        "client_id": config.OIDC_CLIENT_ID,
        "redirect_uri": config.OIDC_REDIRECT_URI,
        "scope": config.OIDC_SCOPES,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    url = discovery.get("authorization_endpoint", "")
    if not url:
        raise HTTPException(502, "OIDC 发现文档缺少 authorization_endpoint")
    resp = RedirectResponse(f"{url}?{urlencode(params)}", status_code=302)
    _set_state_cookie(resp, {"state": state, "nonce": nonce, "verifier": verifier, "redirect": _safe_redirect(redirect), "provider": "oidc"})
    return resp


@router.get("/oidc/callback")
def oidc_callback(request: Request, code: str = "", state: str = "", error: str = "", error_description: str = "") -> Response:
    if error:
        raise HTTPException(401, f"OIDC 登录失败：{error_description or error}")
    if not code or not state:
        raise HTTPException(400, "缺少 OIDC 回调参数")
    saved = _read_state_cookie(request)
    if saved.get("provider") != "oidc" or not hmac.compare_digest(str(saved.get("state")), state):
        raise HTTPException(400, "OIDC state 校验失败")
    discovery = _oidc_discovery()
    token_endpoint = discovery.get("token_endpoint")
    if not token_endpoint:
        raise HTTPException(502, "OIDC 发现文档缺少 token_endpoint")
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": config.OIDC_REDIRECT_URI,
        "client_id": config.OIDC_CLIENT_ID,
        "client_secret": config.OIDC_CLIENT_SECRET,
        "code_verifier": saved.get("verifier", ""),
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(token_endpoint, data=form, headers={"Accept": "application/json"})
            resp.raise_for_status()
            tokens = resp.json()
    except Exception as exc:
        raise HTTPException(401, f"OIDC 令牌交换失败：{exc}")
    claims: dict[str, Any] = {}
    if tokens.get("id_token"):
        claims = _verify_id_token(tokens["id_token"], discovery, saved.get("nonce", ""))
    elif discovery.get("userinfo_endpoint") and tokens.get("access_token"):
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(discovery["userinfo_endpoint"], headers={"Authorization": f"Bearer {tokens['access_token']}"})
                resp.raise_for_status()
                claims = resp.json()
        except Exception as exc:
            raise HTTPException(401, f"OIDC userinfo 获取失败：{exc}")
    else:
        raise HTTPException(401, "OIDC 未返回 ID Token 或 userinfo 可用令牌")
    user = _map_claims(claims, default_role=config.OIDC_DEFAULT_ROLE, default_tenant=config.OIDC_DEFAULT_TENANT,
                       role_claim=config.OIDC_ROLE_CLAIM, tenant_claim=config.OIDC_TENANT_CLAIM, pack_claim=config.OIDC_PACK_CLAIM)
    user["auth_method"] = "oidc"
    user = _validate_role_and_tenant(user)
    resp = RedirectResponse(_safe_redirect(saved.get("redirect")), status_code=302)
    set_session_cookie(resp, user)
    resp.delete_cookie(STATE_COOKIE, path="/")
    return resp


def _idp_cert() -> str:
    raw = (config.SAML_IDP_X509_CERT or "").strip().replace("\n", "\n")
    if "BEGIN CERTIFICATE" in raw:
        return raw
    compact = "".join(raw.split())
    lines = "\n".join(compact[i:i + 64] for i in range(0, len(compact), 64))
    return f"-----BEGIN CERTIFICATE-----\n{lines}\n-----END CERTIFICATE-----\n"


def _saml_metadata() -> str:
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<md:EntityDescriptor xmlns:md="urn:oasis:names:tc:SAML:2.0:metadata" entityID="{config.SAML_SP_ENTITY_ID}">
  <md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true" protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">
    <md:NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</md:NameIDFormat>
    <md:AssertionConsumerService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" Location="{config.SAML_ACS_URL}" index="1" isDefault="true"/>
  </md:SPSSODescriptor>
</md:EntityDescriptor>'''


def _saml_authn_request(request_id: str) -> str:
    instant = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return (
        f'<samlp:AuthnRequest xmlns:samlp="urn:oasis:names:tc:SAML:2.0:protocol" '
        f'xmlns:saml="urn:oasis:names:tc:SAML:2.0:assertion" ID="{request_id}" Version="2.0" '
        f'IssueInstant="{instant}" Destination="{config.SAML_IDP_SSO_URL}" '
        f'AssertionConsumerServiceURL="{config.SAML_ACS_URL}" '
        f'ProtocolBinding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST">'
        f'<saml:Issuer>{config.SAML_SP_ENTITY_ID}</saml:Issuer>'
        f'<samlp:NameIDPolicy Format="urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress" AllowCreate="true"/>'
        f'</samlp:AuthnRequest>'
    )


@router.get("/saml/metadata")
def saml_metadata() -> Response:
    return Response(content=_saml_metadata(), media_type="application/xml")


@router.get("/saml/login")
def saml_login(redirect: str = "/") -> Response:
    if not _saml_enabled():
        raise HTTPException(400, "SAML 未配置")
    request_id = f"_{uuid.uuid4().hex}"
    state = secrets.token_urlsafe(24)
    xml = _saml_authn_request(request_id)
    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
    deflated = compressor.compress(xml.encode("utf-8")) + compressor.flush()
    encoded = base64.b64encode(deflated).decode("ascii")
    url = f"{config.SAML_IDP_SSO_URL}?{urlencode({'SAMLRequest': encoded, 'RelayState': state})}"
    resp = RedirectResponse(url, status_code=302)
    _set_state_cookie(resp, {"state": state, "request_id": request_id, "redirect": _safe_redirect(redirect), "provider": "saml"})
    return resp


def _parse_saml_time(value: str) -> datetime:
    raw = (value or "").strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _verify_saml_response(xml_bytes: bytes) -> Any:
    from lxml import etree
    from signxml import XMLVerifier

    cert = _idp_cert()
    try:
        root = etree.fromstring(xml_bytes)
    except Exception as exc:
        raise HTTPException(400, f"SAMLResponse XML 解析失败：{exc}")
    ns = {"samlp": "urn:oasis:names:tc:SAML:2.0:protocol", "saml": "urn:oasis:names:tc:SAML:2.0:assertion", "ds": "http://www.w3.org/2000/09/xmldsig#"}
    assertion = root.find(".//saml:Assertion", ns)
    if assertion is None:
        raise HTTPException(400, "SAMLResponse 缺少 Assertion")
    verified = False
    errors: list[str] = []
    if root.find(".//ds:Signature", ns) is not None:
        try:
            XMLVerifier().verify(xml_bytes, x509_cert=cert, id_attribute="ID")
            verified = True
        except Exception as exc:
            errors.append(str(exc))
    if not verified and assertion.find(".//ds:Signature", ns) is not None:
        try:
            XMLVerifier().verify(etree.tostring(assertion), x509_cert=cert, id_attribute="ID")
            verified = True
        except Exception as exc:
            errors.append(str(exc))
    if not verified:
        raise HTTPException(401, f"SAML 断言签名校验失败：{'; '.join(errors) or '未找到签名'}")
    status = root.find(".//samlp:Status/samlp:StatusCode", ns)
    if status is None or not str(status.get("Value", "")).endswith(":Success"):
        raise HTTPException(401, "SAML 身份提供方返回失败状态")
    conditions = assertion.find("saml:Conditions", ns)
    if conditions is None:
        raise HTTPException(401, "SAML 断言缺少 Conditions")
    now = datetime.now(timezone.utc)
    skew = config.SAML_CLOCK_SKEW
    nb = conditions.get("NotBefore")
    na = conditions.get("NotOnOrAfter")
    if nb and now < _parse_saml_time(nb) - timedelta(seconds=skew):
        raise HTTPException(401, "SAML 断言尚未生效")
    if na and now >= _parse_saml_time(na) + timedelta(seconds=skew):
        raise HTTPException(401, "SAML 断言已过期")
    audiences = [a.text for a in assertion.findall(".//saml:AudienceRestriction/saml:Audience", ns) if a.text]
    if audiences and config.SAML_SP_ENTITY_ID not in audiences:
        raise HTTPException(401, "SAML Audience 不匹配")
    if not audiences:
        raise HTTPException(401, "SAML 断言缺少 AudienceRestriction")
    return root, assertion, ns


@router.post("/saml/acs")
async def saml_acs(request: Request) -> Response:
    if not _saml_enabled():
        raise HTTPException(400, "SAML 未配置")
    form = await request.form()
    saml_response = str(form.get("SAMLResponse") or "")
    relay_state = str(form.get("RelayState") or "")
    if not saml_response:
        raise HTTPException(400, "缺少 SAMLResponse")
    saved = _read_state_cookie(request)
    if saved.get("provider") != "saml" or not hmac.compare_digest(str(saved.get("state")), relay_state):
        raise HTTPException(400, "SAML RelayState 校验失败")
    try:
        xml_bytes = base64.b64decode(saml_response)
    except Exception as exc:
        raise HTTPException(400, f"SAMLResponse 解码失败：{exc}")
    root, assertion, ns = _verify_saml_response(xml_bytes)
    name_id_el = assertion.find(".//saml:Subject/saml:NameID", ns)
    name_id = (name_id_el.text or "").strip() if name_id_el is not None else ""
    attrs: dict[str, str] = {}
    for attr in assertion.findall(".//saml:AttributeStatement/saml:Attribute", ns):
        name = str(attr.get("Name") or "")
        values = [v.text for v in attr.findall("saml:AttributeValue", ns) if v.text]
        if not name or not values:
            continue
        key = name.split("/")[-1].split(":")[-1]
        attrs[key] = values[0]
        attrs[name] = values[0]
    claims = {
        "sub": name_id or attrs.get("email") or attrs.get("uid") or "saml-user",
        "name_id": name_id,
        "email": attrs.get("email") or attrs.get("mail") or (name_id if "@" in name_id else ""),
        "name": attrs.get("name") or attrs.get("displayName") or attrs.get("cn") or name_id or "SAML 用户",
        "role_id": attrs.get("role_id") or attrs.get("role") or config.SAML_DEFAULT_ROLE,
        "tenant_id": attrs.get("tenant_id") or attrs.get("tenant") or config.SAML_DEFAULT_TENANT,
        "pack_id": attrs.get("pack_id") or attrs.get("pack") or None,
    }
    user = _map_claims(claims, default_role=config.SAML_DEFAULT_ROLE, default_tenant=config.SAML_DEFAULT_TENANT,
                       role_claim="role_id", tenant_claim="tenant_id", pack_claim="pack_id")
    user["auth_method"] = "saml"
    user["name_id"] = name_id
    user = _validate_role_and_tenant(user)
    resp = RedirectResponse(_safe_redirect(saved.get("redirect")), status_code=302)
    set_session_cookie(resp, user)
    resp.delete_cookie(STATE_COOKIE, path="/")
    return resp


@router.post("/logout")
def logout() -> Response:
    resp = JSONResponse({"ok": True})
    clear_session_cookie(resp)
    return resp
