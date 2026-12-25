"""OAuth 2.0 client-credentials protection for the read-only MCP endpoint."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from . import config, tenant as tenant_mod

router = APIRouter(tags=["mcp-oauth"])


def oauth_enabled() -> bool:
    return bool(config.MCP_OAUTH_CLIENT_ID and config.MCP_OAUTH_CLIENT_SECRET)


def auth_required() -> bool:
    return bool(config.MCP_REQUIRE_AUTH or oauth_enabled())


def _secret() -> str:
    return config.MCP_OAUTH_CLIENT_SECRET or config.AUTH_SESSION_SECRET or config.EMBED_SECRET or "zhiwen-dev-mcp-secret"


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign_token(claims: dict[str, Any], ttl_seconds: int | None = None) -> str:
    now = int(time.time())
    payload = dict(claims)
    payload.setdefault("iat", now)
    payload.setdefault("exp", now + int(ttl_seconds or config.MCP_OAUTH_TOKEN_TTL))
    payload.setdefault("iss", "zhiwen")
    payload.setdefault("typ", "mcp_access")
    body = _b64e(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64e(sig)}"


def verify_token(token: str) -> dict[str, Any]:
    if not token or "." not in token:
        raise ValueError("令牌格式无效")
    body, sig = token.rsplit(".", 1)
    expected = _b64e(hmac.new(_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise ValueError("令牌签名无效")
    try:
        data = json.loads(_b64d(body).decode("utf-8"))
    except Exception as exc:
        raise ValueError("令牌内容无效") from exc
    if data.get("typ") != "mcp_access":
        raise ValueError("令牌类型无效")
    if int(data.get("exp", 0)) < int(time.time()):
        raise ValueError("令牌已过期")
    return data


def issue_token(client_id: str, client_secret: str, scope: str = "mcp:read", tenant_id: str = "default") -> dict[str, Any]:
    if not oauth_enabled():
        raise HTTPException(400, "MCP OAuth 未配置")
    if not (hmac.compare_digest(client_id, config.MCP_OAUTH_CLIENT_ID) and hmac.compare_digest(client_secret, config.MCP_OAUTH_CLIENT_SECRET)):
        raise HTTPException(401, "客户端凭证无效", headers={"WWW-Authenticate": 'Basic realm="zhiwen-mcp"'})
    tid = tenant_mod.normalize_tenant(tenant_id)
    token = sign_token({"sub": client_id, "scope": scope or "mcp:read", "tenant_id": tid})
    return {"access_token": token, "token_type": "Bearer", "expires_in": config.MCP_OAUTH_TOKEN_TTL, "scope": scope or "mcp:read", "tenant_id": tid}


def check_request(request: Request) -> dict[str, Any] | None:
    if not auth_required():
        return None
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(401, "缺少 MCP Bearer 令牌", headers={"WWW-Authenticate": 'Bearer realm="zhiwen-mcp"'})
    token = header.split(" ", 1)[1].strip()
    try:
        claims = verify_token(token)
    except ValueError as exc:
        raise HTTPException(401, str(exc), headers={"WWW-Authenticate": 'Bearer realm="zhiwen-mcp", error="invalid_token"'})
    scope = str(claims.get("scope") or "")
    if "mcp:read" not in scope.split():
        raise HTTPException(403, "令牌缺少 mcp:read 权限")
    return claims


@router.get("/.well-known/oauth-protected-resource")
def protected_resource_metadata() -> dict[str, Any]:
    return {
        "resource": f"{config.PUBLIC_URL}/mcp",
        "authorization_servers": [config.PUBLIC_URL],
        "bearer_methods_supported": ["header"],
        "scopes_supported": ["mcp:read"],
    }


@router.get("/.well-known/oauth-authorization-server")
def authorization_server_metadata() -> dict[str, Any]:
    return {
        "issuer": config.PUBLIC_URL,
        "token_endpoint": f"{config.PUBLIC_URL}/api/oauth/token",
        "grant_types_supported": ["client_credentials"],
        "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic"],
        "scopes_supported": ["mcp:read"],
    }


@router.post("/api/oauth/token")
async def oauth_token(request: Request) -> JSONResponse:
    if not oauth_enabled():
        raise HTTPException(400, "MCP OAuth 未配置")
    content_type = request.headers.get("content-type", "")
    data: dict[str, Any] = {}
    if "application/json" in content_type:
        try:
            data = await request.json()
        except Exception:
            data = {}
    else:
        try:
            form = await request.form()
            data = dict(form)
        except Exception:
            data = {}
    client_id = str(data.get("client_id") or "")
    client_secret = str(data.get("client_secret") or "")
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("basic "):
        try:
            decoded = base64.b64decode(auth_header.split(" ", 1)[1]).decode("utf-8")
            basic_id, basic_secret = decoded.split(":", 1)
            client_id = client_id or basic_id
            client_secret = client_secret or basic_secret
        except Exception:
            pass
    grant_type = str(data.get("grant_type") or "client_credentials")
    if grant_type != "client_credentials":
        return JSONResponse({"error": "unsupported_grant_type", "error_description": "仅支持 client_credentials"}, status_code=400)
    try:
        token = issue_token(client_id, client_secret, str(data.get("scope") or "mcp:read"), str(data.get("tenant_id") or "default"))
    except HTTPException as exc:
        return JSONResponse({"error": "invalid_client", "error_description": str(exc.detail)}, status_code=exc.status_code, headers=exc.headers)
    return JSONResponse(token, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})
