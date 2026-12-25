from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from . import config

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
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS packs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    description TEXT DEFAULT '',
    datasource_id TEXT NOT NULL,
    is_builtin INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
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
    updated_at TEXT NOT NULL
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
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    reason TEXT DEFAULT '',
    path TEXT DEFAULT '',
    confidence REAL DEFAULT 0,
    status TEXT DEFAULT 'open',
    created_at TEXT NOT NULL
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
    trace TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS eval_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pack_id TEXT NOT NULL,
    question TEXT NOT NULL,
    expected_sql TEXT NOT NULL,
    expected_path TEXT DEFAULT 'metric',
    category TEXT DEFAULT '',
    difficulty TEXT DEFAULT '基础'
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
    details TEXT DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS search_eval_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    total INTEGER,
    passed INTEGER,
    accuracy REAL,
    details TEXT DEFAULT '[]'
);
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
