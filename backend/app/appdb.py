from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from . import config, tenant as tenant_mod

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS datasources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    location TEXT NOT NULL,
    description TEXT DEFAULT '',
    is_demo INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS packs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    description TEXT DEFAULT '',
    datasource_id TEXT NOT NULL,
    is_builtin INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS pack_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases TEXT DEFAULT '[]',
    description TEXT DEFAULT '',
    expression TEXT NOT NULL,
    base_table TEXT NOT NULL,
    format TEXT DEFAULT 'number',
    unit TEXT DEFAULT '',
    sort_no INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pack_dimensions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases TEXT DEFAULT '[]',
    column_ref TEXT NOT NULL,
    kind TEXT DEFAULT 'category',
    values_json TEXT DEFAULT '[]',
    value_aliases_json TEXT DEFAULT '{}',
    description TEXT DEFAULT '',
    sort_no INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pack_joins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    alias TEXT NOT NULL,
    table_name TEXT NOT NULL,
    join_type TEXT DEFAULT 'LEFT JOIN',
    on_clause TEXT NOT NULL,
    base_tables TEXT DEFAULT '[]',
    sort_no INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pack_terms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases TEXT DEFAULT '[]',
    description TEXT DEFAULT '',
    apply_kind TEXT DEFAULT 'none',
    apply_value TEXT DEFAULT '',
    sort_no INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pack_tables (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    table_name TEXT NOT NULL,
    description TEXT DEFAULT '',
    aliases TEXT DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS pack_columns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    table_name TEXT NOT NULL,
    column_name TEXT NOT NULL,
    description TEXT DEFAULT '',
    aliases TEXT DEFAULT '[]',
    UNIQUE(pack_id, table_name, column_name)
);
CREATE TABLE IF NOT EXISTS pack_examples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    question TEXT NOT NULL,
    sql TEXT NOT NULL,
    path TEXT DEFAULT 'sql',
    verified INTEGER DEFAULT 1,
    source TEXT DEFAULT 'manual',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pack_apis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases TEXT DEFAULT '[]',
    description TEXT DEFAULT '',
    method TEXT DEFAULT 'GET',
    url TEXT NOT NULL,
    params_json TEXT DEFAULT '[]',
    response_fields_json TEXT DEFAULT '[]',
    deep_link_template TEXT DEFAULT '',
    enabled INTEGER DEFAULT 1,
    sort_no INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pack_faqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    aliases TEXT DEFAULT '[]',
    sort_no INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pack_routing (
    pack_id TEXT PRIMARY KEY,
    config_json TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS pack_roles (
    id TEXT PRIMARY KEY,
    pack_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    row_rules_json TEXT DEFAULT '[]',
    col_rules_json TEXT DEFAULT '[]',
    sort_no INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS pack_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    version TEXT NOT NULL,
    note TEXT DEFAULT '',
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    pack_id TEXT NOT NULL,
    role_id TEXT DEFAULT 'province',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    question TEXT NOT NULL,
    path TEXT DEFAULT '',
    sql TEXT DEFAULT '',
    explanation TEXT DEFAULT '',
    columns TEXT DEFAULT '[]',
    rows TEXT DEFAULT '[]',
    row_count INTEGER DEFAULT 0,
    elapsed_ms REAL DEFAULT 0,
    chart TEXT DEFAULT '{}',
    insight TEXT DEFAULT '',
    followups TEXT DEFAULT '[]',
    engine TEXT DEFAULT 'local',
    confidence REAL DEFAULT 0,
    trace TEXT DEFAULT '{}',
    result_type TEXT DEFAULT 'table',
    status TEXT DEFAULT 'ok',
    error TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT NOT NULL,
    rating INTEGER NOT NULL,
    comment TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    reason TEXT DEFAULT '',
    path TEXT DEFAULT '',
    confidence REAL DEFAULT 0,
    status TEXT DEFAULT 'open',
    created_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    session_id TEXT,
    message_id TEXT,
    question TEXT,
    path TEXT,
    engine TEXT,
    sql TEXT,
    status TEXT,
    row_count INTEGER DEFAULT 0,
    elapsed_ms REAL DEFAULT 0,
    confidence REAL DEFAULT 0,
    role_id TEXT DEFAULT '',
    error TEXT DEFAULT '',
    trace TEXT DEFAULT '{}',
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS eval_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    question TEXT NOT NULL,
    expected_sql TEXT NOT NULL,
    expected_path TEXT DEFAULT 'metric',
    category TEXT DEFAULT '',
    difficulty TEXT DEFAULT '基础',
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS eval_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    engine TEXT,
    mode TEXT DEFAULT 'auto',
    pack_id TEXT DEFAULT '',
    total INTEGER,
    passed INTEGER,
    accuracy REAL,
    routing_accuracy REAL DEFAULT 0,
    details TEXT DEFAULT '[]',
    tenant_id TEXT DEFAULT 'default'
);

CREATE TABLE IF NOT EXISTS plugins (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT DEFAULT '1.0.0',
    description TEXT DEFAULT '',
    kind TEXT DEFAULT 'business-pack',
    source TEXT DEFAULT 'directory',
    path TEXT DEFAULT '',
    pack_id TEXT DEFAULT '',
    manifest_json TEXT DEFAULT '{}',
    enabled INTEGER DEFAULT 1,
    installed_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    name TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS action_requests (
    id TEXT PRIMARY KEY,
    tenant_id TEXT DEFAULT 'default',
    action_name TEXT NOT NULL,
    pack_id TEXT DEFAULT '',
    title TEXT DEFAULT '',
    params_json TEXT DEFAULT '{}',
    reason TEXT DEFAULT '',
    requester TEXT DEFAULT '',
    role_id TEXT DEFAULT '',
    status TEXT DEFAULT 'pending',
    approver TEXT DEFAULT '',
    comment TEXT DEFAULT '',
    result_json TEXT DEFAULT '{}',
    rollback_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS search_eval_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    total INTEGER,
    passed INTEGER,
    accuracy REAL,
    details TEXT DEFAULT '[]',
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    filename TEXT DEFAULT '',
    content_type TEXT DEFAULT '',
    size INTEGER DEFAULT 0,
    category TEXT DEFAULT '',
    tags_json TEXT DEFAULT '[]',
    pack_id TEXT DEFAULT '',
    text TEXT DEFAULT '',
    char_count INTEGER DEFAULT 0,
    chunk_count INTEGER DEFAULT 0,
    uploaded_by TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS document_chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    document_id TEXT NOT NULL,
    chunk_no INTEGER NOT NULL,
    text TEXT NOT NULL,
    char_count INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS search_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT DEFAULT 'search',
    created_at TEXT NOT NULL,
    query TEXT DEFAULT '',
    kind TEXT DEFAULT '',
    engine TEXT DEFAULT '',
    result_count INTEGER DEFAULT 0,
    took_ms REAL DEFAULT 0,
    role_id TEXT DEFAULT '',
    clicked_entry_id TEXT DEFAULT '',
    clicked_kind TEXT DEFAULT '',
    clicked_title TEXT DEFAULT '',
    clicked_link TEXT DEFAULT '',
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS search_synonyms (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    term TEXT NOT NULL,
    synonyms_json TEXT DEFAULT '[]',
    enabled INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS catalog_extras (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    category TEXT DEFAULT '',
    description TEXT DEFAULT '',
    tags_json TEXT DEFAULT '[]',
    enabled INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS search_pins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    description TEXT DEFAULT '',
    kind TEXT DEFAULT 'external',
    position INTEGER DEFAULT 0,
    enabled INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default'
);
CREATE TABLE IF NOT EXISTS decision_runs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    tenant_id TEXT DEFAULT 'default',
    query TEXT NOT NULL,
    state_json TEXT DEFAULT '{}',
    questions_json TEXT DEFAULT '{}',
    answers_json TEXT DEFAULT '{}',
    policy_json TEXT DEFAULT '{}',
    action TEXT DEFAULT '',
    predicted_action TEXT DEFAULT '',
    decision_confidence REAL DEFAULT 0,
    handler_json TEXT DEFAULT '{}',
    verify_json TEXT DEFAULT '{}',
    trace_json TEXT DEFAULT '{}',
    latency_ms REAL DEFAULT 0,
    model_version TEXT DEFAULT '',
    outcome TEXT DEFAULT '',
    outcome_note TEXT DEFAULT '',
    outcome_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_decision_runs_tenant_created ON decision_runs(tenant_id, created_at DESC);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.APP_DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    with _lock:
        conn = connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript(SCHEMA)
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(eval_runs)").fetchall()}
        if "pack_id" not in cols:
            conn.execute("ALTER TABLE eval_runs ADD COLUMN pack_id TEXT DEFAULT ''")
        for table in ("datasources", "packs", "sessions", "feedback", "gaps", "audit_logs", "eval_cases", "eval_runs", "search_eval_runs"):
            tcols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
            if "tenant_id" not in tcols:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN tenant_id TEXT DEFAULT 'default'")
        acols = {r["name"] for r in conn.execute("PRAGMA table_info(action_requests)").fetchall()}
        if "pack_id" not in acols:
            conn.execute("ALTER TABLE action_requests ADD COLUMN pack_id TEXT DEFAULT ''")
        conn.execute("INSERT OR IGNORE INTO tenants(id, name, created_at) VALUES('default', '默认租户', ?)", (now_iso(),))


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


def get_setting(key: str, default: str | None = None) -> str | None:
    with db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with db() as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_all_settings() -> dict[str, str]:
    with db() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


def json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return default


def get_tenant_setting(key: str, default: str | None = None, tenant_id: str | None = None) -> str | None:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    full = key if tid == tenant_mod.DEFAULT_TENANT else f"tenant:{tid}:{key}"
    return get_setting(full, default)


def set_tenant_setting(key: str, value: str, tenant_id: str | None = None) -> None:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    full = key if tid == tenant_mod.DEFAULT_TENANT else f"tenant:{tid}:{key}"
    set_setting(full, value)
