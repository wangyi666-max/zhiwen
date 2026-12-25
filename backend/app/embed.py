"""Signed embed tokens for host-system integration (SSO-lite).

A host system (e.g. Xiangnan's enterprise portal) signs a short-lived token
with a shared secret; the embedded workbench exchanges it for role/pack
context. Without a configured secret the workbench still supports demo mode
via query parameters, but signed tokens are rejected.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from . import config


def get_secret() -> str:
    return config.EMBED_SECRET or ""


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64d(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def sign_token(payload: dict[str, Any], *, ttl_seconds: int | None = None, secret: str | None = None) -> str:
    secret = secret if secret is not None else get_secret()
    if not secret:
        raise ValueError("未配置嵌入密钥 ZHIWEN_EMBED_SECRET")
    now = int(time.time())
    body = dict(payload)
    body.setdefault("iat", now)
    body["exp"] = int(body.get("exp") or now + (ttl_seconds or config.EMBED_TOKEN_TTL))
    raw = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return f"{_b64e(raw)}.{sig}"


def verify_token(token: str, *, secret: str | None = None) -> dict[str, Any]:
    secret = secret if secret is not None else get_secret()
    if not secret:
        raise ValueError("未配置嵌入密钥 ZHIWEN_EMBED_SECRET")
    if not token or "." not in token:
        raise ValueError("令牌格式错误")
    b64, sig = token.split(".", 1)
    try:
        raw = _b64d(b64)
    except Exception as exc:
        raise ValueError("令牌编码无效") from exc
    expected = hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        raise ValueError("令牌签名无效")
    try:
        data = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise ValueError("令牌内容无效") from exc
    exp = int(data.get("exp") or 0)
    if exp < int(time.time()):
        raise ValueError("令牌已过期")
    return {
        "user": data.get("sub") or data.get("user") or "embed-user",
        "role_id": data.get("role_id") or data.get("role") or "province",
        "pack_id": data.get("pack_id") or data.get("pack"),
        "expires_at": exp,
        "claims": data,
    }
