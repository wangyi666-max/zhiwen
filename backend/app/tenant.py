"""Tenant context and helpers for multi-tenant isolation."""
from __future__ import annotations

import re
from contextvars import ContextVar, Token

DEFAULT_TENANT = "default"
_TENANT: ContextVar[str] = ContextVar("zhiwen_tenant", default=DEFAULT_TENANT)
_TENANT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def normalize_tenant(value: str | None) -> str:
    raw = (value or "").strip()
    if not raw:
        return DEFAULT_TENANT
    if not _TENANT_RE.match(raw):
        return DEFAULT_TENANT
    return raw


def current_tenant() -> str:
    return _TENANT.get() or DEFAULT_TENANT


def set_tenant(value: str | None) -> Token:
    return _TENANT.set(normalize_tenant(value))


def reset_tenant(token: Token) -> None:
    _TENANT.reset(token)
