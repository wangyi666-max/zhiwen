"""External business API connectors (read-only registry for Xiangnan-style integrations).

Connectors describe company systems that ZhiWen can link to or search over.
Only read-only GET testing is supported here; write operations must go through
the Action gateway with approval and audit.
"""
from __future__ import annotations

import ipaddress
import json
import socket
import time
import uuid
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from . import appdb, config

SETTINGS_KEY = "business_connections"
ALLOWED_AUTH = ("none", "bearer", "header")


def _raw() -> list[dict[str, Any]]:
    data = appdb.json_loads(appdb.get_tenant_setting(SETTINGS_KEY), [])
    return data if isinstance(data, list) else []


def _mask(key: str) -> str:
    if not key:
        return ""
    return key[:3] + "****" + key[-4:] if len(key) > 8 else "****"


_BLOCKED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
]


def _is_private_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_unspecified:
        return True
    return any(ip.version == net.version and ip in net for net in _BLOCKED_NETWORKS)


def _host_allowed(host: str) -> bool:
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return False
    if config.CONNECTOR_ALLOW_PRIVATE:
        return True
    if host in config.CONNECTOR_ALLOW_HOSTS:
        return True
    if host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
        return False
    if _is_private_ip(host):
        return False
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return True
    for info in infos:
        addr = info[4][0]
        if _is_private_ip(addr):
            return False
    return True


def _validate_url(url: str, field: str) -> str:
    value = (url or "").strip().rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"{field} 必须是 http/https 地址")
    host = parsed.hostname or ""
    if not _host_allowed(host):
        raise ValueError(f"{field} 指向内网/本机地址，已按 SSRF 防护拦截；如确需内网连接，请设置 ZHIWEN_CONNECTOR_ALLOW_PRIVATE=1 或 ZHIWEN_CONNECTOR_ALLOW_HOSTS")
    return value


def _public(item: dict[str, Any]) -> dict[str, Any]:
    key = str(item.get("api_key") or "")
    return {
        "id": item.get("id"), "name": item.get("name"), "base_url": item.get("base_url"),
        "path": item.get("path") or "/", "method": "GET",
        "auth_type": item.get("auth_type") or "none",
        "auth_header": item.get("auth_header") or "Authorization",
        "api_key_set": bool(key), "api_key_masked": _mask(key),
        "description": item.get("description") or "", "tags": item.get("tags") or [],
        "enabled": bool(item.get("enabled", True)),
        "link": (item.get("base_url") or "").rstrip("/") + (item.get("path") or "/"),
    }


def public_connections() -> list[dict[str, Any]]:
    return [_public(x) for x in _raw()]


def save_connection(payload: dict[str, Any]) -> dict[str, Any]:
    raw = _raw()
    cid = str(payload.get("id") or "").strip()
    existing = next((x for x in raw if x.get("id") == cid), None) if cid else None
    name = str(payload.get("name") or (existing or {}).get("name") or "").strip()
    if not name:
        raise ValueError("请填写业务 API 名称")
    base_url = _validate_url(str(payload.get("base_url") or (existing or {}).get("base_url") or ""), "Base URL")
    path = str(payload.get("path") or (existing or {}).get("path") or "/").strip()
    if not path.startswith("/"):
        path = "/" + path
    auth_type = str(payload.get("auth_type") or (existing or {}).get("auth_type") or "none").strip()
    if auth_type not in ALLOWED_AUTH:
        raise ValueError("auth_type 只能是 none / bearer / header")
    auth_header = str(payload.get("auth_header") or (existing or {}).get("auth_header") or "Authorization").strip() or "Authorization"
    api_key = (existing or {}).get("api_key") or ""
    if "api_key" in payload:
        incoming = str(payload.get("api_key") or "")
        if incoming == "__clear__":
            api_key = ""
        elif incoming.strip():
            api_key = incoming.strip()
    tags = payload.get("tags")
    if tags is None:
        tags = (existing or {}).get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.replace("，", ",").split(",") if t.strip()]
    item = {
        "id": cid or f"biz-{uuid.uuid4().hex[:8]}",
        "name": name, "base_url": base_url, "path": path, "method": "GET",
        "auth_type": auth_type, "auth_header": auth_header, "api_key": api_key,
        "description": str(payload.get("description") or (existing or {}).get("description") or "").strip(),
        "tags": [str(t) for t in tags][:12],
        "enabled": bool(payload.get("enabled", (existing or {}).get("enabled", True))),
    }
    if existing:
        raw = [item if x.get("id") == item["id"] else x for x in raw]
    else:
        raw.append(item)
    appdb.set_tenant_setting(SETTINGS_KEY, json.dumps(raw, ensure_ascii=False))
    return _public(item)


def delete_connection(cid: str) -> bool:
    raw = _raw()
    kept = [x for x in raw if x.get("id") != cid]
    if len(kept) == len(raw):
        return False
    appdb.set_tenant_setting(SETTINGS_KEY, json.dumps(kept, ensure_ascii=False))
    return True


def _headers(item: dict[str, Any]) -> dict[str, str]:
    headers = {"User-Agent": "ZhiWen/2.8 (business connector)"}
    key = str(item.get("api_key") or "")
    if key:
        if item.get("auth_type") == "bearer":
            headers["Authorization"] = f"Bearer {key}"
        elif item.get("auth_type") == "header":
            headers[str(item.get("auth_header") or "Authorization")] = key
    return headers


def _safe_get(client: httpx.Client, url: str, headers: dict[str, str], max_redirects: int = 3) -> httpx.Response:
    current = url
    resp = client.get(current, headers=headers, follow_redirects=False)
    for _ in range(max_redirects):
        if resp.status_code not in (301, 302, 303, 307, 308):
            return resp
        location = resp.headers.get("location") or ""
        if not location:
            return resp
        current = _validate_url(urljoin(current, location), "重定向地址")
        resp = client.get(current, headers=headers, follow_redirects=False)
    return resp


def test_connection(cid: str, timeout: float = 10.0) -> dict[str, Any]:
    item = next((x for x in _raw() if x.get("id") == cid), None)
    if not item:
        raise ValueError("业务 API 连接不存在")
    url = _validate_url((item.get("base_url") or "").rstrip("/") + (item.get("path") or "/").replace("{q}", "test"), "测试地址")
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout, follow_redirects=False) as client:
            resp = _safe_get(client, url, _headers(item))
        preview = resp.text[:300].replace("\n", " ")
        return {
            "ok": 200 <= resp.status_code < 400, "status_code": resp.status_code,
            "latency_ms": round((time.perf_counter() - started) * 1000, 1),
            "content_type": resp.headers.get("content-type", ""), "preview": preview,
        }
    except Exception as exc:
        return {"ok": False, "status_code": 0, "latency_ms": round((time.perf_counter() - started) * 1000, 1), "error": str(exc)[:240], "preview": ""}


def business_entries() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in _raw():
        if not item.get("enabled", True):
            continue
        link = (item.get("base_url") or "").rstrip("/") + (item.get("path") or "/")
        name = str(item.get("name") or "业务 API")
        desc = str(item.get("description") or f"外部业务系统 API：{link}")
        out.append({
            "id": f"bizapi:{item.get('id')}", "kind": "api", "kind_label": "接口",
            "title": name, "snippet": desc, "pack_id": "external",
            "scenario": "外部业务系统", "category": "业务 API",
            "tags": ["业务API", name] + [str(t) for t in (item.get("tags") or [])],
            "link": link, "link_type": "external", "action": "external", "question": "",
            "meta": {"provider": "business_api", "connection_id": item.get("id")},
        })
    return out


def overview() -> dict[str, Any]:
    items = public_connections()
    return {"total": len(items), "enabled": sum(1 for x in items if x["enabled"]), "connections": items}
