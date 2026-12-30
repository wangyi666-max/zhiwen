from __future__ import annotations

import asyncio
import base64
import csv
import io
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import actions, apis, appdb, auth, catalog, config, connections, dashboard, datasources, delivery, documents, embed, engine, engine_api, evaluation, ingest, insights, jev_judge, llm, mcp, mcp_oauth, online_search, pack as pack_mod, planner, plugins, report, retrieval_engines, search_ops, seed_app, sql_guard, submodules as submodules_mod, tenant as tenant_mod, v3
from .jev import runtime as decision_runtime, store as decision_store

@asynccontextmanager
async def _lifespan(_app: FastAPI):
    seed_app.seed_app()
    yield


class SelectiveGZipMiddleware(GZipMiddleware):
    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http" and scope.get("path") == "/mcp/sse":
            scope = {**scope, "headers": [(k, v) for k, v in scope.get("headers", []) if k.lower() != b"accept-encoding"]}
        await super().__call__(scope, receive, send)


app = FastAPI(title="智问 ZhiWen · 通用智能问数平台", version=config.APP_VERSION, lifespan=_lifespan)
app.add_middleware(SelectiveGZipMiddleware, minimum_size=800)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=config.CORS_ORIGINS != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(mcp_oauth.router)


@app.middleware("http")
async def security_and_cache_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("X-Request-ID", request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16])
    path = request.url.path
    if response.status_code == 200 and path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif response.status_code == 200 and not path.startswith("/api/") and response.headers.get("content-type", "").startswith("text/html"):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


@app.middleware("http")
async def tenant_auth_middleware(request: Request, call_next):
    user = auth.current_user(request)
    request.state.user = user
    if user and user.get("tenant_id"):
        tid = user["tenant_id"]
    else:
        tid = request.headers.get("X-Tenant-Id") or request.query_params.get("tenant_id") or tenant_mod.DEFAULT_TENANT
    tid = tenant_mod.normalize_tenant(tid)
    token = tenant_mod.set_tenant(tid)
    request.state.tenant_id = tid
    try:
        if tid != tenant_mod.DEFAULT_TENANT:
            try:
                pack_mod.ensure_tenant(tid)
            except Exception:
                pass
        if config.AUTH_REQUIRED:
            path = request.url.path
            public = (
                path.startswith("/api/auth/") or path in ("/api/health", "/api/embed/config", "/api/embed/session")
                or path.startswith("/api/oauth/") or path.startswith("/.well-known/")
                or path.startswith("/mcp") or path.startswith("/mock-api/") or not path.startswith("/api/")
            )
            if not public and not user:
                return JSONResponse({"detail": "未登录或会话已过期"}, status_code=401)
        return await call_next(request)
    finally:
        tenant_mod.reset_tenant(token)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _active() -> pack_mod.PackConfig:
    return pack_mod.active_pack()


def _tenant() -> str:
    return tenant_mod.current_tenant()


def _role_from_request(request: Request, body_role: str | None = None) -> str:
    user = getattr(request.state, "user", None)
    if user and user.get("role_id") and user.get("auth_method") in ("oidc", "saml"):
        if body_role and body_role != user["role_id"]:
            raise HTTPException(403, "角色由 SSO 会话决定，不能自行切换")
        return str(user["role_id"])
    return body_role or request.headers.get("X-Role-Id") or (user or {}).get("role_id") or "province"


def _user_name(request: Request) -> str:
    user = getattr(request.state, "user", None)
    if user:
        return str(user.get("name") or user.get("email") or user.get("sub") or "sso-user")
    return request.headers.get("X-User") or "anonymous"


def _ds_for(pack: pack_mod.PackConfig) -> dict:
    ds = datasources.get_datasource(pack.datasource_id)
    if not ds:
        raise HTTPException(404, "配置包绑定的数据源不存在")
    return ds


def _pack_or_404(pack_id: str) -> pack_mod.PackConfig:
    try:
        return pack_mod.load_pack(pack_id)
    except KeyError:
        raise HTTPException(404, "配置包不存在")


def _parse_message(row: dict) -> dict:
    m = dict(row)
    for k, default in (("columns", []), ("rows", []), ("chart", {}), ("followups", []), ("trace", {})):
        m[k] = appdb.json_loads(m.get(k), default)
    return m


# ---------------------------------------------------------------------------
# health / settings
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    p = _active()
    ds = datasources.get_datasource(p.datasource_id)
    online = online_search.public_settings()
    return {
        "status": "ok",
        "version": config.APP_VERSION,
        "product": "智问 ZhiWen 4.0 · Jev-native Decision OS",
        "architecture": "jev-native",
        "pillars": ["问", "判", "办"],
        "llm": llm.public_settings(),
        "online_search": {
            "enabled": online["enabled"],
            "providers_ready": sum(1 for x in online["providers"] if x["status"] == "ready"),
            "providers_total": len(online["providers"]),
        },
        "active_pack": {"id": p.id, "name": p.name, "version": p.version},
        "datasource": {"id": ds["id"], "name": ds["name"]} if ds else None,
        "data_as_of": config.DATA_AS_OF.isoformat(),
        "tenant_id": _tenant(),
        "auth_required": config.AUTH_REQUIRED,
    }


@app.get("/api/embed/config")
def embed_config() -> dict:
    return {
        "secret_configured": bool(embed.get_secret()),
        "ttl_seconds": config.EMBED_TOKEN_TTL,
        "demo_mode": not bool(embed.get_secret()),
        "sdk": "/zhiwen-embed.js",
        "demo_host": "/embed-demo.html",
    }


class EmbedSessionIn(BaseModel):
    token: str


@app.post("/api/embed/session")
def embed_session(body: EmbedSessionIn, response: Response) -> dict:
    try:
        data = embed.verify_token(body.token)
    except ValueError as exc:
        raise HTTPException(401, str(exc))
    tid = tenant_mod.normalize_tenant(data.get("tenant_id") or _tenant())
    if tid != tenant_mod.DEFAULT_TENANT:
        pack_mod.ensure_tenant(tid)
    pack_id = data.get("pack_id")
    role_id = data.get("role_id")
    resolved_pack = None
    if pack_id:
        try:
            resolved_pack = pack_mod.load_pack(pack_id, tenant_id=tid)
        except KeyError:
            raise HTTPException(401, "令牌中的业务配置包不存在")
        if role_id and not any(r["id"] == role_id for r in resolved_pack.roles):
            raise HTTPException(401, "令牌中的角色不存在")
    user = {
        "sub": str(data.get("user") or "embed-user"), "name": str(data.get("user") or "嵌入用户"),
        "role_id": role_id or "province", "tenant_id": tid,
        "pack_id": resolved_pack.id if resolved_pack else pack_id, "auth_method": "embed",
    }
    auth.set_session_cookie(response, user)
    out = {"ok": True, **data, "tenant_id": tid}
    if resolved_pack:
        out["pack_id"] = resolved_pack.id
    return out


@app.get("/api/settings")
def get_settings() -> dict:
    s = llm.public_settings()
    s["data_as_of"] = config.DATA_AS_OF.isoformat()
    s["max_rows"] = config.MAX_RESULT_ROWS
    s["sql_timeout"] = config.SQL_TIMEOUT_SECONDS
    return s


class SettingsIn(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    mode: str | None = None


@app.put("/api/settings")
def put_settings(body: SettingsIn) -> dict:
    if body.base_url is not None:
        appdb.set_setting("llm_base_url", body.base_url.strip())
    if body.model is not None:
        appdb.set_setting("llm_model", body.model.strip())
    if body.mode is not None:
        if body.mode not in ("auto", "local", "llm"):
            raise HTTPException(400, "mode 只能是 auto / local / llm")
        appdb.set_setting("engine_mode", body.mode)
    if body.api_key is not None:
        if body.api_key == "__clear__":
            appdb.set_setting("llm_api_key", "")
        elif body.api_key.strip():
            appdb.set_setting("llm_api_key", body.api_key.strip())
    return get_settings()


@app.post("/api/settings/test")
def test_settings() -> dict:
    return llm.test_connection()


# ---------------------------------------------------------------------------
# ask / sessions / feedback / sql
# ---------------------------------------------------------------------------

class AskIn(BaseModel):
    question: str
    session_id: str | None = None
    role_id: str | None = None
    force: str | None = None
    pack_id: str | None = None


@app.post("/api/ask")
def ask(body: AskIn, request: Request) -> dict:
    role_id = _role_from_request(request, body.role_id)
    try:
        return engine.ask(body.question, session_id=body.session_id, role_id=role_id, force=body.force, pack_id=body.pack_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except KeyError as exc:
        raise HTTPException(404, str(exc))


class SearchIn(BaseModel):
    query: str
    role_id: str | None = None
    pack_id: str | None = None


@app.post("/api/search")
def search(body: SearchIn, request: Request) -> dict:
    """Search-only endpoint: multi-source retrieval without transaction execution."""
    role_id = _role_from_request(request, body.role_id)
    try:
        msg = engine.ask(body.query, role_id=role_id, pack_id=body.pack_id, force="search", persist=False)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    blocks = msg.get("blocks") or (msg.get("trace") or {}).get("blocks") or []
    return {
        "query": body.query,
        "status": msg.get("status", "ok"),
        "total": len(blocks),
        "blocks": blocks,
        "lead": msg.get("insight", ""),
        "followups": msg.get("followups") or [],
        "trace": msg.get("trace") or {},
    }


@app.get("/api/catalog")
def catalog_overview(request: Request, role_id: str | None = None) -> dict:
    """Universal catalog overview: indexed entries, kinds, hot queries, scenarios and external sources."""
    rid = _role_from_request(request, role_id)
    return catalog.catalog_overview(role_id=rid)


@app.get("/api/catalog/entries")
def catalog_entries(
    request: Request,
    kind: str | None = None,
    pack_id: str | None = None,
    q: str | None = None,
    role_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    rid = _role_from_request(request, role_id)
    return catalog.list_entries(kind=kind, pack_id=pack_id, query=q, role_id=rid, limit=limit, offset=offset)


@app.post("/api/catalog/reindex")
def catalog_reindex(request: Request, role_id: str | None = None) -> dict:
    rid = _role_from_request(request, role_id)
    catalog.invalidate_catalog()
    return {"ok": True, **catalog.catalog_overview(role_id=rid)}


@app.get("/api/search/universal")
def universal_search(
    request: Request,
    q: str = "",
    kind: str | None = None,
    pack_id: str | None = None,
    role_id: str | None = None,
    limit: int = 30,
) -> dict:
    """Search the whole catalog across all scenarios; every result carries a link."""
    rid = _role_from_request(request, role_id)
    return catalog.search(q, kind=kind, pack_id=pack_id, role_id=rid, limit=limit)


@app.get("/api/search/suggest")
def universal_suggest(request: Request, q: str = "", role_id: str | None = None, limit: int = 8) -> dict:
    rid = _role_from_request(request, role_id)
    return catalog.suggest(q, role_id=rid, limit=limit)


@app.get("/api/search/online")
def online_search_api(
    q: str = "",
    providers: str | None = None,
    limit: int = 8,
    timeout: float = 6.0,
    rewrite: bool = False,
    summarize: bool = False,
) -> dict:
    """Live internet search across configured online providers (with optional LLM rewrite/summary)."""
    try:
        return online_search.search_online(q, providers=providers, limit=limit, timeout=timeout, rewrite=rewrite, summarize=summarize)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


class OnlineProviderIn(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    enabled: bool | None = None


class OnlineGlobalIn(BaseModel):
    enabled: bool


@app.get("/api/connections/overview")
def connections_overview() -> dict:
    return {
        "online": online_search.public_settings(),
        "business": connections.overview(),
        "llm": llm.public_settings(),
        "endpoints": {
            "online_search": "/api/search/online",
            "multi_search": "/api/search/multi",
            "engines": "/api/search/engines",
            "mcp": "/mcp",
            "embed_sdk": "/zhiwen-embed.js",
            "api_window": "/#/apis",
        },
    }


@app.put("/api/connections/online")
def update_online_global(body: OnlineGlobalIn) -> dict:
    online_search.set_enabled(body.enabled)
    return online_search.public_settings()


@app.put("/api/connections/online/{provider_id}")
def update_online_provider(provider_id: str, body: OnlineProviderIn) -> dict:
    try:
        return online_search.save_provider(provider_id, base_url=body.base_url, api_key=body.api_key, enabled=body.enabled)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/connections/online/{provider_id}/test")
def test_online_provider(provider_id: str) -> dict:
    try:
        return online_search.test_provider(provider_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/connections/online/test-all")
def test_all_online_providers() -> dict:
    out = []
    for p in online_search.public_providers():
        if p["status"] in ("ready", "needs_key", "needs_base_url"):
            try:
                out.append(online_search.test_provider(p["id"]))
            except Exception as exc:
                out.append({"ok": False, "provider": p["id"], "error": str(exc)[:200]})
    return {"results": out}


class BusinessConnectionIn(BaseModel):
    id: str | None = None
    name: str | None = None
    base_url: str | None = None
    path: str | None = None
    auth_type: str | None = None
    auth_header: str | None = None
    api_key: str | None = None
    description: str | None = None
    tags: list[str] | str | None = None
    enabled: bool | None = None


@app.get("/api/connections/business")
def list_business_connections() -> dict:
    return connections.overview()


@app.post("/api/connections/business")
def save_business_connection(body: BusinessConnectionIn) -> dict:
    try:
        return connections.save_connection(body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.delete("/api/connections/business/{cid}")
def delete_business_connection(cid: str) -> dict:
    if not connections.delete_connection(cid):
        raise HTTPException(404, "业务 API 连接不存在")
    return {"ok": True}


@app.post("/api/connections/business/{cid}/test")
def test_business_connection(cid: str) -> dict:
    try:
        return connections.test_connection(cid)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


@app.get("/api/search/engines")
def search_engines(request: Request, role_id: str | None = None) -> list[dict]:
    """List pluggable retrieval engines and their indexed entry counts."""
    rid = _role_from_request(request, role_id)
    return retrieval_engines.list_engines(role_id=rid)


@app.get("/api/search/multi")
def multi_engine_search(
    request: Request,
    q: str = "",
    engines: str | None = None,
    kind: str | None = None,
    pack_id: str | None = None,
    role_id: str | None = None,
    limit: int = 30,
) -> dict:
    """Run selected retrieval engines in parallel and fuse their ranked results."""
    rid = _role_from_request(request, role_id)
    try:
        return retrieval_engines.multi_search(q, engines=engines, kind=kind, pack_id=pack_id, role_id=rid, limit=limit)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


class DocumentIn(BaseModel):
    title: str | None = None
    filename: str | None = None
    content_type: str | None = None
    content: str | None = None
    content_base64: str | None = None
    category: str | None = None
    tags: list[str] | str | None = None
    pack_id: str | None = None


@app.get("/api/documents")
def list_documents(q: str = "", category: str = "", limit: int = 100) -> dict:
    return documents.list_documents(query=q, category=category, limit=limit)


@app.post("/api/documents")
def upload_document(body: DocumentIn, request: Request) -> dict:
    data: bytes | None = None
    if body.content_base64:
        raw = body.content_base64.strip()
        if raw.startswith("data:") and "," in raw:
            raw = raw.split(",", 1)[1]
        try:
            data = base64.b64decode(raw)
        except Exception:
            raise HTTPException(400, "文件内容不是有效的 Base64")
    try:
        doc = documents.create_document(
            title=body.title or "", filename=body.filename or "", content_type=body.content_type or "",
            data=data, content=body.content, category=body.category or "", tags=body.tags,
            pack_id=body.pack_id or "", uploaded_by=_user_name(request),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    catalog.invalidate_catalog()
    return doc


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str) -> dict:
    try:
        return documents.get_document(doc_id)
    except KeyError:
        raise HTTPException(404, "文档不存在")


@app.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str) -> dict:
    if not documents.delete_document(doc_id):
        raise HTTPException(404, "文档不存在")
    catalog.invalidate_catalog()
    return {"ok": True}


class SearchClickIn(BaseModel):
    query: str = ""
    entry_id: str = ""
    kind: str = ""
    title: str = ""
    link: str = ""


@app.post("/api/search/click")
def search_click(body: SearchClickIn) -> dict:
    search_ops.record_click(body.query, entry_id=body.entry_id, kind=body.kind, title=body.title, link=body.link)
    return {"ok": True}


@app.get("/api/search/analytics")
def search_analytics(days: int = 7) -> dict:
    return search_ops.analytics(days=days)


class SynonymIn(BaseModel):
    id: int | None = None
    term: str
    synonyms: list[str] | str
    enabled: bool = True


@app.get("/api/search/synonyms")
def list_synonyms() -> dict:
    return {"synonyms": search_ops.list_synonyms()}


@app.post("/api/search/synonyms")
def save_synonym(body: SynonymIn) -> dict:
    try:
        saved = search_ops.save_synonym(body.term, body.synonyms, enabled=body.enabled, synonym_id=body.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    catalog.invalidate_catalog()
    return saved


@app.delete("/api/search/synonyms/{sid}")
def delete_synonym(sid: int) -> dict:
    if not search_ops.delete_synonym(sid):
        raise HTTPException(404, "同义词不存在")
    catalog.invalidate_catalog()
    return {"ok": True}


class ExtraIn(BaseModel):
    id: str | None = None
    title: str
    url: str
    category: str | None = None
    description: str | None = None
    tags: list[str] | str | None = None
    enabled: bool = True


@app.get("/api/search/extras")
def list_extras() -> dict:
    return {"extras": search_ops.list_extras()}


@app.post("/api/search/extras")
def save_extra(body: ExtraIn) -> dict:
    try:
        saved = search_ops.save_extra(body.title, body.url, category=body.category or "", description=body.description or "", tags=body.tags, enabled=body.enabled, extra_id=body.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    catalog.invalidate_catalog()
    return saved


@app.delete("/api/search/extras/{eid}")
def delete_extra(eid: str) -> dict:
    if not search_ops.delete_extra(eid):
        raise HTTPException(404, "自定义收录不存在")
    catalog.invalidate_catalog()
    return {"ok": True}


class PinIn(BaseModel):
    id: int | None = None
    query: str
    title: str
    url: str
    description: str | None = None
    kind: str | None = None
    position: int = 0
    enabled: bool = True


@app.get("/api/search/pins")
def list_pins() -> dict:
    return {"pins": search_ops.list_pins()}


@app.post("/api/search/pins")
def save_pin(body: PinIn) -> dict:
    try:
        return search_ops.save_pin(body.query, body.title, body.url, description=body.description or "", kind=body.kind or "external", position=body.position, enabled=body.enabled, pin_id=body.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except KeyError as exc:
        raise HTTPException(404, str(exc))


@app.delete("/api/search/pins/{pid}")
def delete_pin(pid: int) -> dict:
    if not search_ops.delete_pin(pid):
        raise HTTPException(404, "置顶结果不存在")
    return {"ok": True}


@app.get("/api/sessions")
def list_sessions() -> list[dict]:
    with appdb.db() as conn:
        rows = conn.execute(
            "SELECT s.*, (SELECT COUNT(*) FROM messages m WHERE m.session_id = s.id) AS message_count "
            "FROM sessions s WHERE s.tenant_id = ? ORDER BY s.updated_at DESC LIMIT 100",
            (_tenant(),),
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str) -> dict:
    with appdb.db() as conn:
        s = conn.execute("SELECT * FROM sessions WHERE id = ? AND tenant_id = ?", (session_id, _tenant())).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        rows = conn.execute("SELECT * FROM messages WHERE session_id = ? ORDER BY seq", (session_id,)).fetchall()
    return {"session": dict(s), "messages": [_parse_message(r) for r in rows]}


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT id FROM sessions WHERE id = ? AND tenant_id = ?", (session_id, _tenant())).fetchone()
        if not row:
            raise HTTPException(404, "会话不存在")
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE id = ? AND tenant_id = ?", (session_id, _tenant()))
    return {"ok": True}


class FeedbackIn(BaseModel):
    rating: int
    comment: str | None = ""
    corrected_sql: str | None = None


@app.post("/api/messages/{message_id}/feedback")
def post_feedback(message_id: str, body: FeedbackIn) -> dict:
    try:
        return engine.add_feedback(message_id, body.rating, body.comment or "", body.corrected_sql)
    except KeyError:
        raise HTTPException(404, "消息不存在")
    except sql_guard.SqlGuardError as exc:
        raise HTTPException(400, f"纠正的 SQL 未通过校验：{exc}")


@app.get("/api/messages/{message_id}/export")
def export_message_csv(message_id: str) -> Response:
    with appdb.db() as conn:
        row = conn.execute("SELECT m.* FROM messages m JOIN sessions s ON s.id = m.session_id WHERE m.id = ? AND s.tenant_id = ?", (message_id, _tenant())).fetchone()
    if not row:
        raise HTTPException(404, "消息不存在")
    m = _parse_message(row)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(m["columns"])
    for r in m["rows"]:
        writer.writerow(r)
    data = "\ufeff" + buf.getvalue()
    filename = f"zhiwen_result_{message_id}.csv"
    return Response(content=data.encode("utf-8"), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/messages/{message_id}/report")
def export_message_report(message_id: str) -> Response:
    with appdb.db() as conn:
        row = conn.execute("SELECT m.* FROM messages m JOIN sessions s ON s.id = m.session_id WHERE m.id = ? AND s.tenant_id = ?", (message_id, _tenant())).fetchone()
    if not row:
        raise HTTPException(404, "消息不存在")
    md = report.message_to_markdown(_parse_message(row))
    filename = f"zhiwen_report_{message_id}.md"
    return Response(content=md.encode("utf-8"), media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.get("/api/sessions/{session_id}/report")
def export_session_report(session_id: str) -> Response:
    with appdb.db() as conn:
        s = conn.execute("SELECT * FROM sessions WHERE id = ? AND tenant_id = ?", (session_id, _tenant())).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        rows = conn.execute("SELECT * FROM messages WHERE session_id = ? ORDER BY seq", (session_id,)).fetchall()
    md = report.session_to_markdown(dict(s), [_parse_message(r) for r in rows])
    filename = f"zhiwen_session_{session_id}.md"
    return Response(content=md.encode("utf-8"), media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


class SqlRunIn(BaseModel):
    sql: str
    datasource_id: str | None = None


@app.post("/api/sql/run")
def run_sql(body: SqlRunIn) -> dict:
    p = _active()
    ds = datasources.get_datasource(body.datasource_id or p.datasource_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    try:
        res = sql_guard.execute_sql(ds, body.sql)
    except sql_guard.SqlGuardError as exc:
        raise HTTPException(400, str(exc))
    return res


# ---------------------------------------------------------------------------
# packs
# ---------------------------------------------------------------------------

def _disabled_plugin_pack_ids() -> set[str]:
    with appdb.db() as conn:
        rows = conn.execute("SELECT pack_id FROM plugins WHERE enabled = 0 AND pack_id != ''").fetchall()
    return {r["pack_id"] for r in rows}


def _is_disabled_pack(pack_id: str, disabled: set[str]) -> bool:
    return pack_id in disabled or any(pack_id.endswith(f"-{pid}") for pid in disabled)


@app.get("/api/packs")
def list_packs() -> list[dict]:
    active_id = pack_mod.active_pack_id()
    disabled = _disabled_plugin_pack_ids()
    with appdb.db() as conn:
        rows = conn.execute("SELECT * FROM packs WHERE tenant_id = ? ORDER BY created_at", (_tenant(),)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            if _is_disabled_pack(d["id"], disabled):
                continue
            d["is_active"] = d["id"] == active_id
            for key, table in (("metric_count", "pack_metrics"), ("dimension_count", "pack_dimensions"), ("api_count", "pack_apis"), ("example_count", "pack_examples"), ("term_count", "pack_terms")):
                d[key] = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE pack_id = ?", (d["id"],)).fetchone()[0]
            prow = conn.execute("SELECT id FROM plugins WHERE pack_id = ?", (d["id"],)).fetchone()
            d["plugin_id"] = prow["id"] if prow else ""
            out.append(d)
    return out


@app.get("/api/packs/active")
def get_active_pack() -> dict:
    return pack_mod.export_pack(pack_mod.active_pack_id(), tenant_id=_tenant())


class EngineDecideIn(BaseModel):
    query: str
    role_id: str | None = None
    pack_id: str | None = None
    engines: str | None = None
    limit: int = 20
    include_web: bool = True


class JudgeIn(BaseModel):
    state: Any
    questions: dict[str, Any]


class V3JudgeIn(BaseModel):
    preset_id: str | None = None
    state: Any = None
    questions: dict[str, Any] | None = None
    policy: list[dict[str, Any]] | None = None


@app.get("/api/engine/manifest")
def engine_manifest() -> dict:
    """Business-agnostic engine manifest: contract, endpoints and integration modes."""
    return engine_api.manifest()


@app.post("/api/engine/decide")
def engine_decide(body: EngineDecideIn, request: Request) -> dict:
    """Decision engine endpoint: search / refuse / empty, with links for the host system."""
    role_id = _role_from_request(request, body.role_id)
    try:
        return engine_api.decide(
            body.query, role_id=role_id, pack_id=body.pack_id, engines=body.engines,
            limit=body.limit, include_web=body.include_web,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/engine/judge/manifest")
def engine_judge_manifest() -> dict:
    """Structured judgment layer (Jev-inspired) contract and primitives."""
    return jev_judge.manifest()


@app.post("/api/engine/judge")
def engine_judge(body: JudgeIn) -> dict:
    """Evaluate typed questions against state; returns typed answers with confidence."""
    try:
        return jev_judge.evaluate(body.state, body.questions)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/v3/manifest")
def v3_manifest() -> dict:
    """ZhiWen 3.0 contract: 问 → 判 → 办 pillars, endpoints and judge presets."""
    return v3.manifest()


@app.post("/api/v3/judge")
def v3_judge(body: V3JudgeIn) -> dict:
    """Structured judgment with code-side policy: typed answers + decision actions."""
    try:
        return v3.run_judgment(
            state=body.state,
            questions=body.questions,
            policy=body.policy,
            preset_id=body.preset_id,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/v3/decide")
def v3_decide(body: EngineDecideIn, request: Request) -> dict:
    """ZhiWen 3.0 decision engine alias: decision + results + links."""
    role_id = _role_from_request(request, body.role_id)
    try:
        return v3.decide_v3(
            body.query, role_id=role_id, pack_id=body.pack_id, engines=body.engines,
            limit=body.limit, include_web=body.include_web,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


class DecisionRunIn(BaseModel):
    state: Any = None
    query: str | None = None
    role_id: str | None = None
    pack_id: str | None = None
    questions: dict[str, Any] | None = None
    policy: list[dict[str, Any]] | None = None
    limit: int = 8
    include_web: bool = True
    persist: bool = True


class DecisionEvaluateIn(BaseModel):
    state: Any
    questions: dict[str, Any]


class DecisionOutcomeIn(BaseModel):
    run_id: str
    outcome: str
    note: str | None = None


@app.get("/api/decision/manifest")
def decision_manifest() -> dict:
    """Jev-native Decision OS contract: pipeline, questions, policy, model and examples."""
    return decision_runtime.manifest()


@app.post("/api/decision/run")
def decision_run(body: DecisionRunIn, request: Request) -> dict:
    """Full pipeline: state -> guards -> isolated questions -> readout -> policy -> handler -> verify."""
    state = body.state if body.state is not None else body.query
    if state is None:
        raise HTTPException(400, "state 或 query 不能为空")
    role_id = _role_from_request(request, body.role_id)
    try:
        return decision_runtime.run(
            state,
            role_id=role_id,
            pack_id=body.pack_id,
            questions=body.questions,
            policy_rules=body.policy,
            limit=body.limit,
            include_web=body.include_web,
            persist=body.persist,
            tenant_id=_tenant(),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/decision/evaluate")
def decision_evaluate(body: DecisionEvaluateIn) -> dict:
    """Evaluate typed questions against a shared state (Jev primitive contract)."""
    try:
        return decision_runtime.evaluate_only(body.state, body.questions)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/decision/runs")
def decision_runs(limit: int = 20, action: str | None = None, outcome: str | None = None) -> dict:
    return decision_store.list_runs(tenant_id=_tenant(), limit=limit, action=action, outcome=outcome)


@app.get("/api/decision/runs/{run_id}")
def decision_run_detail(run_id: str) -> dict:
    run = decision_store.get_run(run_id, tenant_id=_tenant())
    if not run:
        raise HTTPException(404, "运行记录不存在")
    return run


@app.post("/api/decision/replay/{run_id}")
def decision_replay(run_id: str) -> dict:
    try:
        return decision_runtime.replay(run_id, tenant_id=_tenant())
    except ValueError as exc:
        if "不存在" in str(exc):
            raise HTTPException(404, str(exc))
        raise HTTPException(400, str(exc))


@app.post("/api/decision/outcome")
def decision_outcome(body: DecisionOutcomeIn) -> dict:
    try:
        return decision_store.set_outcome(body.run_id, body.outcome, body.note or "", tenant_id=_tenant())
    except ValueError as exc:
        if "不存在" in str(exc):
            raise HTTPException(404, str(exc))
        raise HTTPException(400, str(exc))


@app.get("/api/decision/calibration")
def decision_calibration() -> dict:
    return decision_store.calibration(tenant_id=_tenant())


@app.get("/api/engine/capabilities")
def engine_capabilities() -> dict:
    """Universal engine capability map + host systems + integration modes."""
    p = _active()
    routing = p.routing or {}
    pack_stats = {
        "id": p.id, "name": p.name, "version": p.version,
        "metrics": len(p.metrics), "dimensions": len(p.dimensions), "terms": len(p.terms),
        "examples": len(p.examples), "apis": len(p.apis), "faqs": len(p.faqs), "roles": len(p.roles),
        "entities": len(routing.get("entities") or []),
        "knowledge": len(routing.get("knowledge") or []),
        "modules": len(routing.get("modules") or []),
        "home_examples": len(routing.get("home_examples") or []),
        "actions": len(routing.get("actions") or []),
    }
    active_id = pack_mod.active_pack_id()
    plugin_list = plugins.list_plugins()
    scenario_list = plugins.list_scenarios()
    submodule_list = submodules_mod.list_submodules(p)
    disabled = _disabled_plugin_pack_ids()
    with appdb.db() as conn:
        packs = []
        for r in conn.execute("SELECT id, name, version, description FROM packs WHERE tenant_id = ? ORDER BY created_at", (_tenant(),)).fetchall():
            if _is_disabled_pack(r["id"], disabled):
                continue
            counts = {}
            for key, table in (("metrics", "pack_metrics"), ("dimensions", "pack_dimensions"), ("apis", "pack_apis"), ("faqs", "pack_faqs"), ("roles", "pack_roles")):
                counts[key] = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE pack_id = ?", (r["id"],)).fetchone()[0]
            packs.append({
                "id": r["id"], "name": r["name"], "version": r["version"], "description": r["description"],
                "active": r["id"] == active_id, **counts,
            })
    return {
        "name": "智问通用引擎",
        "tagline": "一个通用引擎，服务多个业务系统",
        "positioning": "引擎不懂业务：指标、维度、术语、实体、知识、接口、角色、子模块全部来自业务配置包与插件清单；换包即换业务。已内置交通监管、零售经营、设备维保、政务热线四个业务包，并以目录插件方式提供能源园区、医疗门诊、教育校园、文旅景区、农业种植、物流配送、社区物业、餐饮连锁、直播电商九个场景，共 13 个业务场景；同时支持后台安装插件与 CSV/JSON 数据接入自动建模。各业务系统通过配置包、REST API、深链、iframe、子模块或 MCP 接入。",
        "capabilities": [
            {"group": "理解与对话", "items": [
                {"name": "语义解析", "desc": "时间、粒度、指标、维度、取值、术语、TopN、占比、明细、追问继承", "status": "ready"},
                {"name": "复合问题拆解", "desc": "一句话多件事，拆成子问题分别执行并合并结果块", "status": "ready"},
                {"name": "指代消解与上下文", "desc": "它/该车/这家门店继承上一轮实体，上下文条可清除", "status": "ready"},
                {"name": "归因分析", "desc": "为什么/原因：本期 vs 上期，按配置维度拆解并计算贡献率", "status": "ready"},
                {"name": "闲聊与能力介绍", "desc": "问候/感谢/你能做什么，能力卡实时统计当前配置包", "status": "ready"},
                {"name": "澄清与拒答", "desc": "模糊问题给可点击选项，超范围问题拒答并记入能力缺口", "status": "ready"},
                {"name": "搜索/交易边界", "desc": "只做检索、问数与分析；订票、支付、下单、退款、审批等交易或写操作明确拒答，不调用 LLM 生成 SQL", "status": "ready"},
            ]},
            {"group": "搜索与检索", "items": [
                {"name": "综合搜索", "desc": "一次提问返回实体卡、指标块、知识卡、功能入口、API 卡、FAQ 多个结果块", "status": "ready"},
                {"name": "实体检索", "desc": "配置化实体（企业/车辆/门店/商品/设备/区县/工单等）LIKE 匹配 + 打分 + 行级权限过滤", "status": "ready"},
                {"name": "知识检索", "desc": "知识文档 + FAQ 二元组相似度检索，返回摘要与全文", "status": "ready"},
                {"name": "功能导航", "desc": "哪里看/怎么打开 → 返回宿主系统功能入口卡", "status": "ready"},
                {"name": "业务 API 工具", "desc": "关键词 + 参数抽取 + 归属校验 + 深链跳转", "status": "ready"},
                {"name": "跨业务频道建议", "desc": "当前频道未覆盖时检索其他业务包的知识/实体/功能，一键切换并提问", "status": "ready"},
                {"name": "独立搜索 API", "desc": "POST /api/search 只做多源检索，返回实体/指标/知识/功能/接口结果块，不执行交易或写操作", "status": "ready"},
            ]},
            {"group": "分析与执行", "items": [
                {"name": "语义层 SQL 编译器", "desc": "按指标口径、JOIN、时间列、术语规则确定性编译 SQL", "status": "ready"},
                {"name": "受控 Text2SQL", "desc": "LLM 基于 Schema/指标/示例生成 SQL，护栏校验、失败修复一次、失败回退语义层", "status": "ready"},
                {"name": "示例复用", "desc": "已验证 Q→SQL 相似度复用；受限角色自动禁用并回退语义层", "status": "ready"},
                {"name": "SQL 护栏", "desc": "sqlglot AST：单条 SELECT、表白名单、禁 DDL/DML、自动 LIMIT、只读、超时中断", "status": "ready"},
                {"name": "图表与结论", "desc": "图表推断、接地气结论（同比/环比/占比/排名）、追问建议、列级脱敏、CSV 导出", "status": "ready"},
            ]},
            {"group": "治理与运营", "items": [
                {"name": "业务配置包", "desc": "JSON 导入/导出/校验/快照/回滚；指标、维度、术语、示例、API、FAQ、路由、角色、实体、知识、功能入口", "status": "ready"},
                {"name": "行级/列级权限", "desc": "行级规则在编译阶段注入；列级脱敏；API 与实体检索归属校验", "status": "ready"},
                {"name": "审计与溯源", "desc": "问题、路径、SQL、角色、耗时、候选得分、结果块、上下文全量落库", "status": "ready"},
                {"name": "能力缺口闭环", "desc": "未答问题进入缺口，可转示例或补充配置", "status": "ready"},
                {"name": "反馈与纠正回流", "desc": "点赞/点踩；纠正 SQL 经护栏后回流为已验证示例", "status": "ready"},
                {"name": "效果评测", "desc": "闭卷基准，执行准确率 + 路由准确率；按配置包独立评测", "status": "ready"},
                {"name": "搜索评测", "desc": "搜索/边界基准：实体、知识、功能、跨包、角色过滤与交易拒答，覆盖四个业务包", "status": "ready"},
                {"name": "报告导出", "desc": "单条消息/会话导出 Markdown 报告（结论、数据表、SQL、溯源、追问）", "status": "ready"},
                {"name": "插件生命周期", "desc": "目录插件自动发现、后台安装/启停/卸载、声明式 seed 与 API handler、插件清单校验", "status": "ready"},
                {"name": "数据接入自动建模", "desc": "上传 CSV/JSON → 自动建 SQLite 表 → 推断指标/维度/实体/子模块 → 生成可编辑配置包", "status": "ready"},
                {"name": "场景中心", "desc": "统一展示 13 个业务场景的指标/维度/子模块/闭卷基准与插件来源，支持分类筛选、示例问题直达与一键切换", "status": "ready"},
            ]},
            {"group": "接入与开放", "items": [
                {"name": "REST API", "desc": "POST /api/ask 问数、POST /api/search 纯检索，可被 IM、门户、Agent 调用，身份与角色随请求透传", "status": "ready"},
                {"name": "深链子模块", "desc": "API 工具返回 deep_link，问数结果一键跳转业务子模块", "status": "ready"},
                {"name": "多业务包切换", "desc": "同一引擎加载 13 个业务场景与数据源，顶部下拉或场景中心一键切换（内置 4 个 + 目录插件 9 个）", "status": "ready"},
                {"name": "iframe / 嵌入", "desc": "工作台可嵌入宿主系统；管理后台独立部署", "status": "ready"},
                {"name": "企业嵌入 SDK", "desc": "zhiwen-embed.js + HMAC 签名令牌 + 示例宿主 + postMessage 双向通信", "status": "ready"},
                {"name": "只读 MCP", "desc": "GET/POST /mcp + SSE + stdio 桥接 + OAuth client_credentials，不暴露交易或写操作", "status": "ready"},
                {"name": "SSO / OIDC / SAML", "desc": "OIDC Authorization Code + PKCE、SAML 2.0 SP 签名断言校验、HMAC 会话 Cookie、角色/租户映射", "status": "ready"},
                {"name": "多租户隔离", "desc": "X-Tenant-Id / 会话 / 嵌入令牌租户上下文；配置包、会话、审计、缺口、评测、Action 全隔离", "status": "ready"},
                {"name": "写操作 Action 网关", "desc": "申请 → 管理员审批 → 执行 → 回滚，全链路审计；不暴露给问数、搜索或 MCP", "status": "ready"},
                {"name": "JimuReport 并排集成", "desc": "积木报表并排嵌入与深链跳转，不修改 JimuReport 源码", "status": "ready"},
                {"name": "插件化业务包", "desc": "plugins/<id>/plugin.json 目录插件自动发现；声明式 pack + CSV/JSON seed + 子模块 + mock API；支持后台安装/启停/卸载", "status": "ready"},
                {"name": "通用子模块", "desc": "配置化 entity / iframe / external 子模块；通用 /sub/{submodule}/{id} 详情页与 /api/submodules 注册表，不再写死行业页面", "status": "ready"},
                {"name": "数据接入", "desc": "管理后台上传 CSV/JSON，自动生成数据源、指标、维度、实体、子模块与配置包，可继续在后台编辑", "status": "ready"},
            ]},
        ],
        "systems": [
            {"name": "通用搜索", "route": "/search", "mode": "内置", "desc": "简洁搜索入口：跨 13 个场景检索指标/实体/知识/接口/功能/外部收录，结果直达链接"},
            {"name": "智能搜索工作台", "route": "/chat", "mode": "内置", "desc": "对话式搜索与问数、结果块、上下文条、溯源"},
            {"name": "管理后台", "route": "/admin", "mode": "内置", "desc": "配置包、指标、维度、术语、示例、API、FAQ、路由、角色、评测、审计、缺口"},
            {"name": "示例宿主 · 监管大屏", "route": "/dashboard", "mode": "宿主系统", "desc": "交通监管大屏（演示宿主；非交通包访问时提示切换）"},
            {"name": "车辆 / 企业子模块", "route": "/sub/vehicle/V00002", "mode": "宿主系统", "desc": "问数结果深链跳转的业务子模块"},
            {"name": "开放 API", "route": "/api/ask", "mode": "REST", "desc": "供 IM、门户、第三方系统与 Agent 调用"},
            {"name": "MCP 服务", "route": "/mcp", "mode": "MCP（只读）", "desc": "把搜索、问数、指标与配置包元信息暴露给外部 AI 客户端"},
            {"name": "子模块中心", "route": "/submodules", "mode": "内置", "desc": "当前业务包的全部子模块与实体入口，支持通用详情页"},
            {"name": "插件中心", "route": "/admin/plugins", "mode": "内置", "desc": "插件安装、启停、卸载与子模块清单"},
            {"name": "场景中心", "route": "/scenarios", "mode": "内置", "desc": "全部业务场景、插件来源、指标维度、子模块与闭卷基准一览"},
            {"name": "文档知识库", "route": "/admin/documents", "mode": "内置", "desc": "上传 TXT/MD/HTML/CSV/JSON/DOCX/PDF，自动切片进入收录索引并直达原文"},
            {"name": "搜索运营", "route": "/admin/searchops", "mode": "内置", "desc": "搜索分析、零结果词、同义词、自定义收录、置顶结果与索引管理"},
        ],
        "integration_modes": [
            {"name": "业务配置包", "desc": "JSON 导入/导出/校验/快照/回滚，换包即换业务"},
            {"name": "REST API", "desc": "POST /api/ask，身份与角色透传，权限在引擎侧注入"},
            {"name": "深链", "desc": "API 工具返回 deep_link，跳转业务子模块"},
            {"name": "iframe / 嵌入", "desc": "工作台嵌入宿主系统，管理后台独立部署"},
            {"name": "MCP（只读）", "desc": "对外暴露搜索、问数、指标与配置包元信息；写操作走独立 Action 网关"},
            {"name": "插件包", "desc": "plugins/ 目录插件或后台安装声明式插件；pack + seed + submodules + api_handlers 一次接入"},
            {"name": "数据接入", "desc": "CSV/JSON 上传后自动生成业务配置包与数据源，无需改代码"},
            {"name": "文档知识库", "desc": "上传文档自动切片进入收录索引，通用搜索/知识引擎可检索并直达原文"},
        ],
        "pack": pack_stats,
        "packs": packs,
        "plugins": plugin_list,
        "submodules": submodule_list,
        "scenario_count": len(scenario_list),
        "catalog": {
            "total_entries": catalog.catalog_overview(role_id="province")["stats"]["total_entries"],
            "by_kind": catalog.catalog_overview(role_id="province")["stats"]["by_kind"],
            "documents": catalog.catalog_overview(role_id="province")["stats"].get("documents", 0),
            "hot_queries": catalog.catalog_overview(role_id="province")["hot_queries"],
        },
        "search_engines": [
            {"id": e["id"], "name": e["name"], "entries": e["entries"], "status": e["status"]}
            for e in retrieval_engines.list_engines(role_id="province")
        ],
        "online_search": {
            "enabled": online_search.enabled(),
            "providers": [p["id"] for p in online_search.public_providers() if p["enabled"] and p["status"] == "ready"],
        },
        "business_connections": connections.overview()["total"],
        "scenarios": [
            {"id": s["id"], "name": s["name"], "category": s["category"], "source": s["source"], "metrics": s["metrics"], "dimensions": s["dimensions"], "benchmark_total": s["benchmark_total"]}
            for s in scenario_list
        ],
    }


# ---------------------------------------------------------------------------
# plugin platform / generic submodules / data ingestion
# ---------------------------------------------------------------------------

@app.get("/api/plugins")
def list_plugins() -> list[dict]:
    return plugins.list_plugins()


@app.get("/api/scenarios")
def list_scenarios() -> list[dict]:
    return plugins.list_scenarios()


@app.get("/api/plugins/schema")
def plugin_schema() -> dict:
    return plugins.plugin_schema()


@app.post("/api/plugins/install")
def install_plugin(body: dict[str, Any] = Body(...)) -> dict:
    try:
        result = {"ok": True, "plugin": plugins.install_payload(body)}
        catalog.invalidate_catalog()
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/plugins/reload")
def reload_plugins() -> dict:
    result = plugins.reload_plugins()
    catalog.invalidate_catalog()
    return result


@app.get("/api/plugins/{plugin_id}")
def get_plugin(plugin_id: str) -> dict:
    p = plugins.get_plugin(plugin_id)
    if not p:
        raise HTTPException(404, "插件不存在")
    return p


@app.post("/api/plugins/{plugin_id}/enable")
def enable_plugin(plugin_id: str) -> dict:
    try:
        result = {"ok": True, "plugin": plugins.set_enabled(plugin_id, True)}
        catalog.invalidate_catalog()
        return result
    except KeyError:
        raise HTTPException(404, "插件不存在")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/plugins/{plugin_id}/disable")
def disable_plugin(plugin_id: str) -> dict:
    try:
        result = {"ok": True, "plugin": plugins.set_enabled(plugin_id, False)}
        catalog.invalidate_catalog()
        return result
    except KeyError:
        raise HTTPException(404, "插件不存在")


@app.delete("/api/plugins/{plugin_id}")
def remove_plugin(plugin_id: str) -> dict:
    try:
        result = plugins.delete_plugin(plugin_id)
        catalog.invalidate_catalog()
        return result
    except KeyError:
        raise HTTPException(404, "插件不存在")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/submodules")
def list_submodules(pack_id: str | None = None) -> list[dict]:
    p = _pack_or_404(pack_id) if pack_id else _active()
    return submodules_mod.list_submodules(p)


@app.get("/api/submodules/{submodule_id}")
def get_submodule(submodule_id: str, pack_id: str | None = None) -> dict:
    p = _pack_or_404(pack_id) if pack_id else _active()
    s = submodules_mod.get_submodule(p, submodule_id)
    if not s:
        raise HTTPException(404, "子模块不存在")
    return s


@app.get("/api/submodules/{submodule_id}/entities")
def submodule_entities(submodule_id: str, pack_id: str | None = None, limit: int = 20) -> list[dict]:
    p = _pack_or_404(pack_id) if pack_id else _active()
    s = submodules_mod.get_submodule(p, submodule_id)
    if not s:
        raise HTTPException(404, "子模块不存在")
    ds = _ds_for(p)
    return submodules_mod.list_entities(p, ds, s, limit=limit)


@app.get("/api/submodules/{submodule_id}/{entity_id}")
def submodule_detail(submodule_id: str, entity_id: str, pack_id: str | None = None) -> dict:
    p = _pack_or_404(pack_id) if pack_id else _active()
    s = submodules_mod.get_submodule(p, submodule_id)
    if not s:
        raise HTTPException(404, "子模块不存在")
    if s.get("type") != "entity":
        return {"submodule": s, "pack": {"id": p.id, "name": p.name}, "entity": None, "related": []}
    ds = _ds_for(p)
    data = submodules_mod.entity_detail(p, ds, s, entity_id)
    if not data:
        raise HTTPException(404, "子模块实体不存在")
    return data


class IngestIn(BaseModel):
    name: str
    content: str
    format: str = "auto"
    table_name: str | None = None
    activate: bool = False
    description: str = ""


@app.post("/api/datasources/ingest")
def ingest_dataset(body: IngestIn) -> dict:
    try:
        result = ingest.ingest_dataset(
            name=body.name, content=body.content, fmt=body.format, table_name=body.table_name,
            activate=body.activate, description=body.description,
        )
        catalog.invalidate_catalog()
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/packs/{pack_id}/export")
def export_pack(pack_id: str) -> dict:
    try:
        return pack_mod.export_pack(pack_id)
    except KeyError:
        raise HTTPException(404, "配置包不存在")


class PackImportIn(BaseModel):
    pack: dict[str, Any]
    activate: bool = False
    name: str | None = None


@app.post("/api/packs/import")
def import_pack(body: PackImportIn) -> dict:
    data = dict(body.pack)
    if body.name:
        data["name"] = body.name
    p = _active()
    ds_id = data.get("datasource_id") or p.datasource_id
    ds = datasources.get_datasource(ds_id)
    if not ds:
        raise HTTPException(400, f"配置包绑定的数据源不存在：{ds_id}")
    known = datasources.table_names(ds)
    issues = pack_mod.validate_pack(data, known)
    if issues["errors"]:
        raise HTTPException(400, {"message": "配置包校验未通过", "issues": issues})
    data["datasource_id"] = ds_id
    new_id = pack_mod.insert_pack(data)
    pack_mod.snapshot_pack(new_id, "导入配置包")
    if body.activate:
        appdb.set_tenant_setting("active_pack_id", new_id)
    catalog.invalidate_catalog()
    return {"ok": True, "pack_id": new_id, "issues": issues}


@app.post("/api/packs/{pack_id}/activate")
def activate_pack(pack_id: str) -> dict:
    _pack_or_404(pack_id)
    appdb.set_tenant_setting("active_pack_id", pack_id)
    return {"ok": True, "active_pack_id": pack_id}


class PackMetaIn(BaseModel):
    name: str | None = None
    version: str | None = None
    description: str | None = None


@app.put("/api/packs/{pack_id}")
def update_pack_meta(pack_id: str, body: PackMetaIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        row = conn.execute("SELECT * FROM packs WHERE id = ? AND tenant_id = ?", (pack_id, _tenant())).fetchone()
        conn.execute(
            "UPDATE packs SET name = ?, version = ?, description = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (body.name if body.name is not None else row["name"], body.version if body.version is not None else row["version"],
             body.description if body.description is not None else row["description"], appdb.now_iso(), pack_id, _tenant()),
        )
    return {"ok": True}


@app.post("/api/packs/{pack_id}/validate")
def validate_pack(pack_id: str) -> dict:
    data = pack_mod.export_pack(pack_id, tenant_id=_tenant())
    p = _pack_or_404(pack_id)
    ds = datasources.get_datasource(p.datasource_id)
    known = datasources.table_names(ds) if ds else set()
    issues = pack_mod.validate_pack(data, known)
    return {"ok": not issues["errors"], "issues": issues}


class SnapshotIn(BaseModel):
    note: str = ""


@app.post("/api/packs/{pack_id}/snapshot")
def create_snapshot(pack_id: str, body: SnapshotIn) -> dict:
    _pack_or_404(pack_id)
    vid = pack_mod.snapshot_pack(pack_id, body.note)
    return {"ok": True, "version_id": vid}


@app.get("/api/packs/{pack_id}/snapshots")
def get_snapshots(pack_id: str) -> list[dict]:
    try:
        return pack_mod.list_snapshots(pack_id)
    except KeyError:
        raise HTTPException(404, "配置包不存在")


class RestoreIn(BaseModel):
    version_id: int


@app.post("/api/packs/{pack_id}/restore")
def restore_snapshot(pack_id: str, body: RestoreIn) -> dict:
    try:
        pack_mod.restore_snapshot(pack_id, body.version_id)
    except KeyError:
        raise HTTPException(404, "快照不存在")
    catalog.invalidate_catalog()
    return {"ok": True}


# ---------------------------------------------------------------------------
# pack config CRUD
# ---------------------------------------------------------------------------

def _touch(pack_id: str) -> None:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        conn.execute("UPDATE packs SET updated_at = ? WHERE id = ? AND tenant_id = ?", (appdb.now_iso(), pack_id, _tenant()))
    catalog.invalidate_catalog()


@app.get("/api/packs/{pack_id}/metrics")
def list_metrics(pack_id: str) -> list[dict]:
    return _pack_or_404(pack_id).metrics


class MetricIn(BaseModel):
    name: str
    aliases: list[str] = []
    description: str = ""
    expression: str
    base_table: str
    format: str = "number"
    unit: str = ""
    sort_no: int = 0


@app.post("/api/packs/{pack_id}/metrics")
def create_metric(pack_id: str, body: MetricIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        cur = conn.execute(
            "INSERT INTO pack_metrics(pack_id, name, aliases, description, expression, base_table, format, unit, sort_no) VALUES(?,?,?,?,?,?,?,?,?)",
            (pack_id, body.name, json.dumps(body.aliases, ensure_ascii=False), body.description, body.expression, body.base_table, body.format, body.unit, body.sort_no),
        )
    _touch(pack_id)
    return {"ok": True, "id": cur.lastrowid}


@app.put("/api/metrics/{metric_id}")
def update_metric(metric_id: int, body: MetricIn) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_metrics WHERE id = ?", (metric_id,)).fetchone()
        if not row:
            raise HTTPException(404, "指标不存在")
        _pack_or_404(row["pack_id"])
        conn.execute(
            "UPDATE pack_metrics SET name=?, aliases=?, description=?, expression=?, base_table=?, format=?, unit=?, sort_no=? WHERE id=?",
            (body.name, json.dumps(body.aliases, ensure_ascii=False), body.description, body.expression, body.base_table, body.format, body.unit, body.sort_no, metric_id),
        )
    _touch(row["pack_id"])
    return {"ok": True}


@app.delete("/api/metrics/{metric_id}")
def delete_metric(metric_id: int) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_metrics WHERE id = ?", (metric_id,)).fetchone()
        if not row:
            raise HTTPException(404, "指标不存在")
        _pack_or_404(row["pack_id"])
        conn.execute("DELETE FROM pack_metrics WHERE id = ?", (metric_id,))
    _touch(row["pack_id"])
    return {"ok": True}


class DimensionIn(BaseModel):
    name: str
    aliases: list[str] = []
    column_ref: str
    kind: str = "category"
    values: list[str] = []
    value_aliases: dict[str, str] = {}
    description: str = ""
    sort_no: int = 0


@app.get("/api/packs/{pack_id}/dimensions")
def list_dimensions(pack_id: str) -> list[dict]:
    return _pack_or_404(pack_id).dimensions


@app.post("/api/packs/{pack_id}/dimensions")
def create_dimension(pack_id: str, body: DimensionIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        cur = conn.execute(
            "INSERT INTO pack_dimensions(pack_id, name, aliases, column_ref, kind, values_json, value_aliases_json, description, sort_no) VALUES(?,?,?,?,?,?,?,?,?)",
            (pack_id, body.name, json.dumps(body.aliases, ensure_ascii=False), body.column_ref, body.kind, json.dumps(body.values, ensure_ascii=False), json.dumps(body.value_aliases, ensure_ascii=False), body.description, body.sort_no),
        )
    _touch(pack_id)
    return {"ok": True, "id": cur.lastrowid}


@app.put("/api/dimensions/{dim_id}")
def update_dimension(dim_id: int, body: DimensionIn) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_dimensions WHERE id = ?", (dim_id,)).fetchone()
        if not row:
            raise HTTPException(404, "维度不存在")
        _pack_or_404(row["pack_id"])
        conn.execute(
            "UPDATE pack_dimensions SET name=?, aliases=?, column_ref=?, kind=?, values_json=?, value_aliases_json=?, description=?, sort_no=? WHERE id=?",
            (body.name, json.dumps(body.aliases, ensure_ascii=False), body.column_ref, body.kind, json.dumps(body.values, ensure_ascii=False), json.dumps(body.value_aliases, ensure_ascii=False), body.description, body.sort_no, dim_id),
        )
    _touch(row["pack_id"])
    return {"ok": True}


@app.delete("/api/dimensions/{dim_id}")
def delete_dimension(dim_id: int) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_dimensions WHERE id = ?", (dim_id,)).fetchone()
        if not row:
            raise HTTPException(404, "维度不存在")
        _pack_or_404(row["pack_id"])
        conn.execute("DELETE FROM pack_dimensions WHERE id = ?", (dim_id,))
    _touch(row["pack_id"])
    return {"ok": True}


class TermIn(BaseModel):
    name: str
    aliases: list[str] = []
    description: str = ""
    apply_kind: str = "none"
    apply_value: str = ""
    sort_no: int = 0


@app.get("/api/packs/{pack_id}/terms")
def list_terms(pack_id: str) -> list[dict]:
    return _pack_or_404(pack_id).terms


@app.post("/api/packs/{pack_id}/terms")
def create_term(pack_id: str, body: TermIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        cur = conn.execute(
            "INSERT INTO pack_terms(pack_id, name, aliases, description, apply_kind, apply_value, sort_no) VALUES(?,?,?,?,?,?,?)",
            (pack_id, body.name, json.dumps(body.aliases, ensure_ascii=False), body.description, body.apply_kind, body.apply_value, body.sort_no),
        )
    _touch(pack_id)
    return {"ok": True, "id": cur.lastrowid}


@app.put("/api/terms/{term_id}")
def update_term(term_id: int, body: TermIn) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_terms WHERE id = ?", (term_id,)).fetchone()
        if not row:
            raise HTTPException(404, "术语不存在")
        _pack_or_404(row["pack_id"])
        conn.execute(
            "UPDATE pack_terms SET name=?, aliases=?, description=?, apply_kind=?, apply_value=?, sort_no=? WHERE id=?",
            (body.name, json.dumps(body.aliases, ensure_ascii=False), body.description, body.apply_kind, body.apply_value, body.sort_no, term_id),
        )
    _touch(row["pack_id"])
    return {"ok": True}


@app.delete("/api/terms/{term_id}")
def delete_term(term_id: int) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_terms WHERE id = ?", (term_id,)).fetchone()
        if not row:
            raise HTTPException(404, "术语不存在")
        _pack_or_404(row["pack_id"])
        conn.execute("DELETE FROM pack_terms WHERE id = ?", (term_id,))
    _touch(row["pack_id"])
    return {"ok": True}


class ExampleIn(BaseModel):
    question: str
    sql: str
    path: str = "sql"
    verified: bool = True


@app.get("/api/packs/{pack_id}/examples")
def list_examples(pack_id: str) -> list[dict]:
    return _pack_or_404(pack_id).examples


@app.post("/api/packs/{pack_id}/examples")
def create_example(pack_id: str, body: ExampleIn) -> dict:
    p = _pack_or_404(pack_id)
    ds = _ds_for(p)
    try:
        res = sql_guard.execute_sql(ds, body.sql)
    except sql_guard.SqlGuardError as exc:
        raise HTTPException(400, f"示例 SQL 未通过校验：{exc}")
    with appdb.db() as conn:
        cur = conn.execute(
            "INSERT INTO pack_examples(pack_id, question, sql, path, verified, source, created_at) VALUES(?,?,?,?,?,?,?)",
            (pack_id, body.question, res["sql"], body.path, 1 if body.verified else 0, "manual", appdb.now_iso()),
        )
    _touch(pack_id)
    return {"ok": True, "id": cur.lastrowid}


@app.put("/api/examples/{example_id}")
def update_example(example_id: int, body: ExampleIn) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_examples WHERE id = ?", (example_id,)).fetchone()
        if not row:
            raise HTTPException(404, "示例不存在")
        _pack_or_404(row["pack_id"])
        conn.execute(
            "UPDATE pack_examples SET question=?, sql=?, path=?, verified=? WHERE id=?",
            (body.question, body.sql, body.path, 1 if body.verified else 0, example_id),
        )
    _touch(row["pack_id"])
    return {"ok": True}


@app.delete("/api/examples/{example_id}")
def delete_example(example_id: int) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_examples WHERE id = ?", (example_id,)).fetchone()
        if not row:
            raise HTTPException(404, "示例不存在")
        _pack_or_404(row["pack_id"])
        conn.execute("DELETE FROM pack_examples WHERE id = ?", (example_id,))
    _touch(row["pack_id"])
    return {"ok": True}


class ApiIn(BaseModel):
    name: str
    aliases: list[str] = []
    description: str = ""
    method: str = "GET"
    url: str
    params: list[dict] = []
    response_fields: list[dict] = []
    deep_link_template: str = ""
    enabled: bool = True
    sort_no: int = 0


@app.get("/api/packs/{pack_id}/apis")
def list_apis(pack_id: str) -> list[dict]:
    return _pack_or_404(pack_id).apis


@app.post("/api/packs/{pack_id}/apis")
def create_api(pack_id: str, body: ApiIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        cur = conn.execute(
            "INSERT INTO pack_apis(pack_id, name, aliases, description, method, url, params_json, response_fields_json, deep_link_template, enabled, sort_no) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (pack_id, body.name, json.dumps(body.aliases, ensure_ascii=False), body.description, body.method, body.url, json.dumps(body.params, ensure_ascii=False), json.dumps(body.response_fields, ensure_ascii=False), body.deep_link_template, 1 if body.enabled else 0, body.sort_no),
        )
    _touch(pack_id)
    return {"ok": True, "id": cur.lastrowid}


@app.put("/api/apis/{api_id}")
def update_api(api_id: int, body: ApiIn) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_apis WHERE id = ?", (api_id,)).fetchone()
        if not row:
            raise HTTPException(404, "API 不存在")
        _pack_or_404(row["pack_id"])
        conn.execute(
            "UPDATE pack_apis SET name=?, aliases=?, description=?, method=?, url=?, params_json=?, response_fields_json=?, deep_link_template=?, enabled=?, sort_no=? WHERE id=?",
            (body.name, json.dumps(body.aliases, ensure_ascii=False), body.description, body.method, body.url, json.dumps(body.params, ensure_ascii=False), json.dumps(body.response_fields, ensure_ascii=False), body.deep_link_template, 1 if body.enabled else 0, body.sort_no, api_id),
        )
    _touch(row["pack_id"])
    return {"ok": True}


@app.delete("/api/apis/{api_id}")
def delete_api(api_id: int) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_apis WHERE id = ?", (api_id,)).fetchone()
        if not row:
            raise HTTPException(404, "API 不存在")
        _pack_or_404(row["pack_id"])
        conn.execute("DELETE FROM pack_apis WHERE id = ?", (api_id,))
    _touch(row["pack_id"])
    return {"ok": True}


class ApiTestIn(BaseModel):
    params: dict[str, Any] = {}


@app.post("/api/apis/{api_id}/test")
def test_api(api_id: int, body: ApiTestIn) -> dict:
    p = _active()
    ds = _ds_for(p)
    api = next((a for a in p.apis if a["id"] == api_id), None)
    if not api:
        raise HTTPException(404, "API 不存在")
    params = dict(body.params)
    if not params:
        for prm in api.get("params") or []:
            if prm.get("source") == "plate":
                params[prm["name"]] = "陕A00123"
            elif prm.get("source") == "enterprise":
                params[prm["name"]] = "E001"
    return apis.invoke_api(p, api, params, ds)


class FaqIn(BaseModel):
    question: str
    answer: str
    aliases: list[str] = []
    sort_no: int = 0


@app.get("/api/packs/{pack_id}/faqs")
def list_faqs(pack_id: str) -> list[dict]:
    return _pack_or_404(pack_id).faqs


@app.post("/api/packs/{pack_id}/faqs")
def create_faq(pack_id: str, body: FaqIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        cur = conn.execute(
            "INSERT INTO pack_faqs(pack_id, question, answer, aliases, sort_no) VALUES(?,?,?,?,?)",
            (pack_id, body.question, body.answer, json.dumps(body.aliases, ensure_ascii=False), body.sort_no),
        )
    _touch(pack_id)
    return {"ok": True, "id": cur.lastrowid}


@app.put("/api/faqs/{faq_id}")
def update_faq(faq_id: int, body: FaqIn) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_faqs WHERE id = ?", (faq_id,)).fetchone()
        if not row:
            raise HTTPException(404, "知识问答不存在")
        _pack_or_404(row["pack_id"])
        conn.execute("UPDATE pack_faqs SET question=?, answer=?, aliases=?, sort_no=? WHERE id=?", (body.question, body.answer, json.dumps(body.aliases, ensure_ascii=False), body.sort_no, faq_id))
    _touch(row["pack_id"])
    return {"ok": True}


@app.delete("/api/faqs/{faq_id}")
def delete_faq(faq_id: int) -> dict:
    with appdb.db() as conn:
        row = conn.execute("SELECT pack_id FROM pack_faqs WHERE id = ?", (faq_id,)).fetchone()
        if not row:
            raise HTTPException(404, "知识问答不存在")
        _pack_or_404(row["pack_id"])
        conn.execute("DELETE FROM pack_faqs WHERE id = ?", (faq_id,))
    _touch(row["pack_id"])
    return {"ok": True}


@app.get("/api/packs/{pack_id}/routing")
def get_routing(pack_id: str) -> dict:
    return _pack_or_404(pack_id).routing


class RoutingIn(BaseModel):
    config: dict[str, Any]


@app.put("/api/packs/{pack_id}/routing")
def put_routing(pack_id: str, body: RoutingIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO pack_routing(pack_id, config_json) VALUES(?, ?) ON CONFLICT(pack_id) DO UPDATE SET config_json = excluded.config_json",
            (pack_id, json.dumps(body.config, ensure_ascii=False)),
        )
    _touch(pack_id)
    return {"ok": True}


@app.get("/api/packs/{pack_id}/roles")
def get_roles(pack_id: str) -> list[dict]:
    return _pack_or_404(pack_id).roles


class RoleIn(BaseModel):
    name: str
    description: str = ""
    row_rules: list[dict] = []
    col_rules: list[dict] = []


@app.put("/api/packs/{pack_id}/roles/{role_id}")
def put_role(pack_id: str, role_id: str, body: RoleIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO pack_roles(id, pack_id, name, description, row_rules_json, col_rules_json, sort_no) VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, description=excluded.description, row_rules_json=excluded.row_rules_json, col_rules_json=excluded.col_rules_json",
            (f"{pack_id}:{role_id}", pack_id, body.name, body.description, json.dumps(body.row_rules, ensure_ascii=False), json.dumps(body.col_rules, ensure_ascii=False), 0),
        )
    _touch(pack_id)
    return {"ok": True}


@app.get("/api/packs/{pack_id}/schema")
def pack_schema(pack_id: str) -> dict:
    p = _pack_or_404(pack_id)
    ds = _ds_for(p)
    tables = datasources.introspect(ds)
    tnotes = {t["table_name"]: t for t in p.tables}
    cnotes = {(c["table_name"], c["column_name"]): c for c in p.columns}
    out = []
    for t in tables:
        name = t["table_name"]
        tn = tnotes.get(name, {})
        cols = []
        for c in t["columns"]:
            cn = cnotes.get((name, c["name"]), {})
            cols.append({**c, "description": cn.get("description", ""), "aliases": cn.get("aliases", [])})
        out.append({"table_name": name, "row_count": t["row_count"], "description": tn.get("description", ""), "aliases": tn.get("aliases", []), "columns": cols})
    return {"datasource": ds, "tables": out}


class TableNoteIn(BaseModel):
    description: str = ""
    aliases: list[str] = []


@app.put("/api/packs/{pack_id}/tables/{table_name}")
def put_table_note(pack_id: str, table_name: str, body: TableNoteIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        conn.execute("DELETE FROM pack_tables WHERE pack_id = ? AND table_name = ?", (pack_id, table_name))
        conn.execute("INSERT INTO pack_tables(pack_id, table_name, description, aliases) VALUES(?,?,?,?)", (pack_id, table_name, body.description, json.dumps(body.aliases, ensure_ascii=False)))
    _touch(pack_id)
    return {"ok": True}


class ColumnNoteIn(BaseModel):
    description: str = ""
    aliases: list[str] = []


@app.put("/api/packs/{pack_id}/columns/{table_name}/{column_name}")
def put_column_note(pack_id: str, table_name: str, column_name: str, body: ColumnNoteIn) -> dict:
    _pack_or_404(pack_id)
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO pack_columns(pack_id, table_name, column_name, description, aliases) VALUES(?,?,?,?,?) "
            "ON CONFLICT(pack_id, table_name, column_name) DO UPDATE SET description=excluded.description, aliases=excluded.aliases",
            (pack_id, table_name, column_name, body.description, json.dumps(body.aliases, ensure_ascii=False)),
        )
    _touch(pack_id)
    return {"ok": True}


# ---------------------------------------------------------------------------
# datasources
# ---------------------------------------------------------------------------

@app.get("/api/datasources")
def list_datasources() -> list[dict]:
    out = []
    for ds in datasources.list_datasources():
        d = dict(ds)
        try:
            d["table_count"] = len(datasources.introspect(ds))
        except Exception:
            d["table_count"] = 0
        out.append(d)
    return out


class DatasourceIn(BaseModel):
    name: str
    kind: str = "sqlite"
    location: str
    description: str = ""


@app.post("/api/datasources")
def create_datasource(body: DatasourceIn) -> dict:
    if body.kind not in ("sqlite", "url", "postgresql", "mysql", "dm"):
        raise HTTPException(400, "kind 仅支持 sqlite / url / postgresql / mysql / dm")
    if body.kind == "sqlite":
        p = Path(body.location)
        if not p.is_absolute():
            p = config.ROOT_DIR / p
        if not p.exists():
            raise HTTPException(400, f"SQLite 文件不存在：{p}")
    else:
        loc = body.location.strip()
        expected = {"postgresql": ("postgresql", "postgres"), "mysql": ("mysql", "mariadb"), "dm": ("dm", "dm+dmPython", "dm+dmPython")}.get(body.kind)
        if expected and not loc.lower().startswith(tuple(f"{e}" for e in expected)):
            raise HTTPException(400, f"{body.kind} 数据源 URL 需以 {expected[0]}:// 或 SQLAlchemy 方言开头")
    ds_id = datasources.register_datasource(body.name, body.kind, body.location, body.description)
    ds = datasources.get_datasource(ds_id)
    try:
        tables = datasources.introspect(ds)
    except Exception as exc:
        datasources.delete_datasource(ds_id)
        raise HTTPException(400, f"数据源连接失败：{exc}")
    return {"ok": True, "id": ds_id, "tables": [t["table_name"] for t in tables]}


@app.delete("/api/datasources/{ds_id}")
def remove_datasource(ds_id: str) -> dict:
    ds = datasources.get_datasource(ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    if ds["is_demo"]:
        raise HTTPException(400, "内置演示数据源不可删除")
    datasources.delete_datasource(ds_id)
    return {"ok": True}


@app.get("/api/datasources/{ds_id}/schema")
def datasource_schema(ds_id: str) -> dict:
    ds = datasources.get_datasource(ds_id)
    if not ds:
        raise HTTPException(404, "数据源不存在")
    return {"datasource": ds, "tables": datasources.introspect(ds)}


# ---------------------------------------------------------------------------
# overview / logs / gaps / feedback / eval
# ---------------------------------------------------------------------------

@app.get("/api/overview")
def overview() -> dict:
    tid = _tenant()
    with appdb.db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM audit_logs WHERE tenant_id = ?", (tid,)).fetchone()[0]
        ok = conn.execute("SELECT COUNT(*) FROM audit_logs WHERE status = 'ok' AND tenant_id = ?", (tid,)).fetchone()[0]
        avg_ms = conn.execute("SELECT COALESCE(AVG(elapsed_ms), 0) FROM audit_logs WHERE tenant_id = ?", (tid,)).fetchone()[0]
        sessions = conn.execute("SELECT COUNT(*) FROM sessions WHERE tenant_id = ?", (tid,)).fetchone()[0]
        open_gaps = conn.execute("SELECT COUNT(*) FROM gaps WHERE status = 'open' AND tenant_id = ?", (tid,)).fetchone()[0]
        fb_total = conn.execute("SELECT COUNT(*) FROM feedback WHERE tenant_id = ?", (tid,)).fetchone()[0]
        fb_pos = conn.execute("SELECT COUNT(*) FROM feedback WHERE rating > 0 AND tenant_id = ?", (tid,)).fetchone()[0]
        path_rows = conn.execute("SELECT path, COUNT(*) AS c FROM audit_logs WHERE tenant_id = ? GROUP BY path ORDER BY c DESC", (tid,)).fetchall()
        recent = conn.execute("SELECT id, created_at, question, path, engine, status, elapsed_ms, row_count, confidence FROM audit_logs WHERE tenant_id = ? ORDER BY id DESC LIMIT 8", (tid,)).fetchall()
        top_q = conn.execute("SELECT question, COUNT(*) AS c FROM audit_logs WHERE tenant_id = ? GROUP BY question ORDER BY c DESC LIMIT 8", (tid,)).fetchall()
        examples = conn.execute("SELECT COUNT(*) FROM pack_examples WHERE pack_id = ?", (pack_mod.active_pack_id(),)).fetchone()[0]
        gaps_rows = conn.execute("SELECT question, reason, created_at FROM gaps WHERE status = 'open' AND tenant_id = ? ORDER BY id DESC LIMIT 5", (tid,)).fetchall()
    last_eval = evaluation.last_eval_run()
    return {
        "total_queries": total,
        "auto_resolved_rate": round(ok / total * 100, 1) if total else 0.0,
        "avg_elapsed_ms": round(avg_ms, 1),
        "sessions": sessions,
        "open_gaps": open_gaps,
        "feedback_total": fb_total,
        "positive_rate": round(fb_pos / fb_total * 100, 1) if fb_total else None,
        "path_distribution": [{"path": r["path"] or "unknown", "count": r["c"]} for r in path_rows],
        "recent_queries": [dict(r) for r in recent],
        "top_questions": [{"question": r["question"], "count": r["c"]} for r in top_q],
        "example_count": examples,
        "recent_gaps": [dict(r) for r in gaps_rows],
        "last_eval": {k: last_eval[k] for k in ("created_at", "total", "passed", "accuracy", "routing_accuracy")} if last_eval else None,
    }


@app.get("/api/logs")
def list_logs(limit: int = Query(100, ge=1, le=500), path: str | None = None, status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM audit_logs WHERE tenant_id = ?"
    args: list[Any] = [_tenant()]
    if path:
        sql += " AND path = ?"
        args.append(path)
    if status:
        sql += " AND status = ?"
        args.append(status)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with appdb.db() as conn:
        rows = conn.execute(sql, args).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["trace"] = appdb.json_loads(d.get("trace"), {})
        out.append(d)
    return out


@app.get("/api/gaps")
def list_gaps(status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM gaps WHERE tenant_id = ?"
    args: list[Any] = [_tenant()]
    if status:
        sql += " AND status = ?"
        args.append(status)
    sql += " ORDER BY id DESC LIMIT 200"
    with appdb.db() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


@app.post("/api/gaps/{gap_id}/dismiss")
def dismiss_gap(gap_id: int) -> dict:
    with appdb.db() as conn:
        conn.execute("UPDATE gaps SET status = 'dismissed' WHERE id = ? AND tenant_id = ?", (gap_id, _tenant()))
    return {"ok": True}


class GapExampleIn(BaseModel):
    sql: str


@app.post("/api/gaps/{gap_id}/to-example")
def gap_to_example(gap_id: int, body: GapExampleIn) -> dict:
    p = _active()
    ds = _ds_for(p)
    with appdb.db() as conn:
        gap = conn.execute("SELECT * FROM gaps WHERE id = ? AND tenant_id = ?", (gap_id, _tenant())).fetchone()
    if not gap:
        raise HTTPException(404, "缺口不存在")
    try:
        res = sql_guard.execute_sql(ds, body.sql)
    except sql_guard.SqlGuardError as exc:
        raise HTTPException(400, f"SQL 未通过校验：{exc}")
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO pack_examples(pack_id, question, sql, path, verified, source, created_at) VALUES(?,?,?,?,?,?,?)",
            (p.id, gap["question"], res["sql"], "sql", 1, "gap", appdb.now_iso()),
        )
        conn.execute("UPDATE gaps SET status = 'converted' WHERE id = ? AND tenant_id = ?", (gap_id, _tenant()))
    _touch(p.id)
    return {"ok": True, "row_count": res["row_count"]}


@app.get("/api/feedback")
def list_feedback(limit: int = 100) -> list[dict]:
    with appdb.db() as conn:
        rows = conn.execute(
            "SELECT f.*, m.question AS question, m.path AS path FROM feedback f LEFT JOIN messages m ON m.id = f.message_id WHERE f.tenant_id = ? ORDER BY f.id DESC LIMIT ?",
            (_tenant(), limit),
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/eval/cases")
def eval_cases(pack_id: str | None = None) -> list[dict]:
    p = _pack_or_404(pack_id) if pack_id else _active()
    with appdb.db() as conn:
        rows = conn.execute("SELECT * FROM eval_cases WHERE pack_id = ? ORDER BY id", (p.id,)).fetchall()
    return [dict(r) for r in rows]


class EvalRunIn(BaseModel):
    mode: str | None = None
    pack_id: str | None = None


@app.post("/api/eval/run")
def eval_run(body: EvalRunIn = Body(default=EvalRunIn())) -> dict:
    if body.pack_id:
        _pack_or_404(body.pack_id)
    return evaluation.run_eval(mode=body.mode, pack_id=body.pack_id)


@app.get("/api/eval/last")
def eval_last(pack_id: str | None = None) -> dict | None:
    if pack_id:
        _pack_or_404(pack_id)
    return evaluation.last_eval_run(pack_id=pack_id)


@app.get("/api/eval/history")
def eval_history(pack_id: str | None = None) -> list[dict]:
    if pack_id:
        _pack_or_404(pack_id)
    return evaluation.eval_history(pack_id=pack_id)


class SearchEvalIn(BaseModel):
    pack_id: str | None = None


@app.post("/api/eval/search")
def search_eval_run(body: SearchEvalIn = Body(default=SearchEvalIn())) -> dict:
    if body.pack_id:
        _pack_or_404(body.pack_id)
    return evaluation.run_search_eval(pack_id=body.pack_id)


@app.get("/api/eval/search/last")
def search_eval_last() -> dict | None:
    return evaluation.last_search_eval_run()


# ---------------------------------------------------------------------------
# dashboard & sub-module pages (demo host app)
# ---------------------------------------------------------------------------

@app.get("/api/dashboard")
def get_dashboard() -> dict:
    p = _active()
    ds = _ds_for(p)
    return dashboard.build_dashboard(ds)


@app.get("/api/sub/vehicle/{vehicle_id}")
def sub_vehicle(vehicle_id: str) -> dict:
    p = _active()
    ds = _ds_for(p)
    data = dashboard.vehicle_detail(ds, vehicle_id)
    if not data:
        raise HTTPException(404, "车辆不存在")
    return data


@app.get("/api/sub/enterprise/{enterprise_id}")
def sub_enterprise(enterprise_id: str) -> dict:
    p = _active()
    ds = _ds_for(p)
    data = dashboard.enterprise_detail(ds, enterprise_id)
    if not data:
        raise HTTPException(404, "企业不存在")
    return data


# ---------------------------------------------------------------------------
# mock business APIs (used by API tools in mock:// mode and for HTTP testing)
# ---------------------------------------------------------------------------

@app.get("/mock-api/{name}")
def mock_api(name: str, request: Request) -> dict:
    handler = apis.MOCK_HANDLERS.get(name)
    if not handler:
        raise HTTPException(404, f"未找到模拟接口：{name}")
    return handler(dict(request.query_params), _ds_for(_active()))


# ---------------------------------------------------------------------------
# MCP (read-only JSON-RPC 2.0)
# ---------------------------------------------------------------------------

MCP_SSE_SESSIONS: dict[str, asyncio.Queue] = {}


def _mcp_auth(request: Request):
    claims = mcp_oauth.check_request(request)
    if claims:
        token = tenant_mod.set_tenant(claims.get("tenant_id") or _tenant())
        return claims, token
    return None, None


@app.get("/mcp")
def mcp_info(request: Request) -> dict:
    claims, token = _mcp_auth(request)
    try:
        return {
            "name": mcp.SERVER_INFO["name"], "version": mcp.SERVER_INFO["version"],
            "protocol": mcp.DEFAULT_PROTOCOL,
            "transport": "POST /mcp (JSON-RPC 2.0); GET /mcp/sse + POST /mcp/messages (SSE); scripts/mcp_stdio.py (stdio bridge)",
            "transports": ["streamable-http", "sse", "stdio-bridge"],
            "tools": [t["name"] for t in mcp.TOOLS],
            "read_only": True,
            "auth_required": mcp_oauth.auth_required(),
            "oauth": {"enabled": mcp_oauth.oauth_enabled(), "token_endpoint": "/api/oauth/token", "metadata": "/.well-known/oauth-protected-resource"},
            "tenant_id": _tenant(),
        }
    finally:
        if token is not None:
            tenant_mod.reset_tenant(token)


@app.post("/mcp")
async def mcp_rpc(request: Request):
    claims, token = _mcp_auth(request)
    try:
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}, status_code=400)
        if isinstance(payload, list):
            results = [mcp.handle_rpc(p) for p in payload]
            results = [r for r in results if r is not None]
            if not results:
                return Response(status_code=202)
            return JSONResponse(results)
        result = mcp.handle_rpc(payload)
        if result is None:
            return Response(status_code=202)
        return JSONResponse(result)
    finally:
        if token is not None:
            tenant_mod.reset_tenant(token)


@app.get("/mcp/sse")
async def mcp_sse(request: Request):
    claims, token = _mcp_auth(request)
    if token is not None:
        tenant_mod.reset_tenant(token)
    session_id = uuid.uuid4().hex
    queue: asyncio.Queue = asyncio.Queue()
    MCP_SSE_SESSIONS[session_id] = queue
    tid = claims.get("tenant_id") if claims else _tenant()

    async def event_stream():
        t = tenant_mod.set_tenant(tid)
        try:
            yield f"event: endpoint\ndata: /mcp/messages?session_id={session_id}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"event: message\ndata: {json.dumps(item, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            MCP_SSE_SESSIONS.pop(session_id, None)
            tenant_mod.reset_tenant(t)

    return StreamingResponse(event_stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"})


@app.post("/mcp/messages")
async def mcp_messages(request: Request, session_id: str = Query("")) -> Response:
    claims, token = _mcp_auth(request)
    try:
        queue = MCP_SSE_SESSIONS.get(session_id)
        if not queue:
            raise HTTPException(404, "SSE 会话不存在或已断开")
        try:
            payload = await request.json()
        except Exception:
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}, status_code=400)
        if isinstance(payload, list):
            results = [mcp.handle_rpc(p) for p in payload]
            results = [r for r in results if r is not None]
            for r in results:
                queue.put_nowait(r)
        else:
            result = mcp.handle_rpc(payload)
            if result is not None:
                queue.put_nowait(result)
        return Response(status_code=202)
    finally:
        if token is not None:
            tenant_mod.reset_tenant(token)


# ---------------------------------------------------------------------------
# Action Gateway (write operations: request -> approve -> execute -> rollback)
# ---------------------------------------------------------------------------

class ActionRequestIn(BaseModel):
    params: dict[str, Any] = {}
    reason: str = ""
    role_id: str | None = None
    requester: str | None = None


@app.get("/api/actions")
def list_actions(status: str | None = None) -> dict:
    p = _active()
    return {"catalog": actions.list_catalog(p), "requests": actions.list_requests(status=status)}


@app.post("/api/actions/{name}/request")
def request_action(name: str, body: ActionRequestIn, request: Request) -> dict:
    p = _active()
    role_id = _role_from_request(request, body.role_id)
    requester = body.requester or _user_name(request)
    try:
        return actions.request_action(p, name, body.params, body.reason, requester, role_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


class ActionDecisionIn(BaseModel):
    approve: bool = True
    comment: str = ""
    role_id: str | None = None


@app.post("/api/actions/{request_id}/approve")
def approve_action(request_id: str, body: ActionDecisionIn, request: Request) -> dict:
    role_id = _role_from_request(request, body.role_id)
    try:
        return actions.approve_request(request_id, body.approve, _user_name(request), role_id, body.comment)
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


class ActionExecIn(BaseModel):
    role_id: str | None = None


@app.post("/api/actions/{request_id}/execute")
def execute_action(request_id: str, request: Request, body: ActionExecIn = Body(default=ActionExecIn())) -> dict:
    role_id = _role_from_request(request, body.role_id)
    try:
        return actions.execute_request(request_id, role_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/actions/{request_id}/rollback")
def rollback_action(request_id: str, request: Request, body: ActionExecIn = Body(default=ActionExecIn())) -> dict:
    role_id = _role_from_request(request, body.role_id)
    try:
        return actions.rollback_request(request_id, role_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc))
    except PermissionError as exc:
        raise HTTPException(403, str(exc))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/integrations/jimu")
def jimu_config() -> dict:
    url = config.JIMUREPORT_PUBLIC_URL or config.JIMUREPORT_URL
    view_url = ""
    if url and config.JIMUREPORT_REPORT_ID:
        view_url = f"{url.rstrip('/')}/jmreport/view/{config.JIMUREPORT_REPORT_ID}"
    return {
        "enabled": bool(url), "url": url, "public_url": config.JIMUREPORT_PUBLIC_URL,
        "report_id": config.JIMUREPORT_REPORT_ID, "view_url": view_url,
        "mode": "side-by-side iframe", "license_note": "JimuReport 以独立服务并排集成，不修改其源码；遵循 GPLv3 及补充条款。",
    }


# ---------------------------------------------------------------------------
# project-based delivery center
# ---------------------------------------------------------------------------

@app.get("/api/delivery/overview")
def delivery_overview() -> dict:
    return delivery.overview()


@app.get("/api/delivery/package")
def delivery_package() -> Response:
    data, filename = delivery.build_package()
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# static frontend (production build)
# ---------------------------------------------------------------------------

if config.FRONTEND_DIST.exists():
    assets_dir = config.FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith("api/") or full_path.startswith("mock-api/"):
            raise HTTPException(404, "Not Found")
        candidate = config.FRONTEND_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(config.FRONTEND_DIST / "index.html"))
