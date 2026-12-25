from __future__ import annotations

import math
import sqlite3
from decimal import Decimal
import time
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

from . import config, datasources


class SqlGuardError(Exception):
    pass


FORBIDDEN_NODE_NAMES = {
    "Insert", "Update", "Delete", "Drop", "Create", "Alter", "Command", "Pragma",
    "Attach", "Detach", "Transaction", "Commit", "Rollback", "Set", "Merge", "Grant", "Use", "Copy", "LoadData",
}
BANNED_FUNCTIONS = {"load_extension", "readfile", "writefile", "edit", "fts3_tokenizer", "zeroblob"}


def validate_sql(sql: str, allowed_tables: set[str], max_rows: int | None = None, dialect: str = "sqlite") -> dict[str, Any]:
    max_rows = max_rows or config.MAX_RESULT_ROWS
    raw = (sql or "").strip()
    if not raw:
        raise SqlGuardError("SQL 为空")
    raw = raw.rstrip(";").strip()
    try:
        statements = sqlglot.parse(raw, read=dialect)
    except Exception as exc:
        raise SqlGuardError(f"SQL 语法解析失败：{exc}") from exc
    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise SqlGuardError("只允许执行单条 SQL 语句")
    stmt = statements[0]
    if not isinstance(stmt, (exp.Select, exp.Union, exp.Subquery)):
        raise SqlGuardError("只允许只读查询（SELECT / WITH ... SELECT）")
    for node in stmt.walk():
        cls = type(node).__name__
        if cls in FORBIDDEN_NODE_NAMES:
            raise SqlGuardError(f"检测到禁止的语句类型：{cls}")
        if isinstance(node, exp.Func):
            fname = (node.name if isinstance(node, exp.Anonymous) else node.sql_name() or "").lower()
            if fname in BANNED_FUNCTIONS or fname.split(".")[-1] in BANNED_FUNCTIONS:
                raise SqlGuardError(f"检测到禁止的函数：{fname}")
    cte_names = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE) if cte.alias_or_name}
    tables: list[str] = []
    allowed_lower = {t.lower() for t in allowed_tables}
    for t in stmt.find_all(exp.Table):
        name = t.name
        if not name:
            continue
        if name.lower() in cte_names:
            continue
        if t.db or t.catalog:
            raise SqlGuardError("不允许跨库/跨 schema 查询")
        if name.lower() not in allowed_lower:
            raise SqlGuardError(f"查询了未登记的表：{name}")
        tables.append(name)
    if not tables:
        raise SqlGuardError("查询中没有识别到任何数据表")
    limit_node = stmt.args.get("limit")
    if limit_node is None:
        stmt.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
        guarded = stmt.sql(dialect=dialect)
    else:
        current = None
        try:
            current = int(limit_node.expression.this)
        except Exception:
            current = None
        if current is None or current > max_rows:
            stmt.set("limit", exp.Limit(expression=exp.Literal.number(max_rows)))
            guarded = stmt.sql(dialect=dialect)
        else:
            guarded = raw
    return {"sql": guarded, "tables": sorted(set(tables)), "limit": max_rows}


def _clean_value(v: Any) -> Any:
    if isinstance(v, (bytes, bytearray)):
        try:
            return v.decode("utf-8", errors="replace")
        except Exception:
            return str(v)
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def _dialect_for(datasource: dict) -> str:
    kind = (datasource.get("kind") or "").lower()
    if kind in ("postgresql", "postgres", "pg"):
        return "postgres"
    if kind in ("mysql", "mariadb"):
        return "mysql"
    if kind == "dm":
        return "postgres"
    return "sqlite"


def execute_sql(datasource: dict, sql: str, max_rows: int | None = None, timeout: float | None = None) -> dict[str, Any]:
    max_rows = max_rows or config.MAX_RESULT_ROWS
    timeout = timeout or config.SQL_TIMEOUT_SECONDS
    allowed = datasources.table_names(datasource)
    if not allowed:
        raise SqlGuardError("数据源不可用或没有任何表")
    dialect = _dialect_for(datasource)
    guard = validate_sql(sql, allowed, max_rows=max_rows, dialect=dialect)
    start = time.perf_counter()
    if datasource["kind"] == "sqlite":
        path: Path = datasources.sqlite_path(datasource)
        if not path.exists():
            raise SqlGuardError(f"数据源文件不存在：{path}")
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, check_same_thread=False)
        deadline = start + timeout
        conn.set_progress_handler(lambda: 1 if time.perf_counter() > deadline else 0, 5000)
        try:
            cur = conn.execute(guard["sql"])
            columns = [d[0] for d in cur.description] if cur.description else []
            fetched = cur.fetchmany(max_rows + 1)
        except sqlite3.OperationalError as exc:
            msg = str(exc)
            if "interrupted" in msg:
                raise SqlGuardError(f"查询超时（超过 {timeout:.0f} 秒）") from exc
            raise SqlGuardError(f"SQL 执行失败：{msg}") from exc
        except sqlite3.Error as exc:
            raise SqlGuardError(f"SQL 执行失败：{exc}") from exc
        finally:
            conn.close()
        truncated = len(fetched) > max_rows
        rows = [[_clean_value(v) for v in r] for r in fetched[:max_rows]]
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        return {
            "columns": columns, "rows": rows, "row_count": len(rows), "elapsed_ms": elapsed_ms,
            "sql": guard["sql"], "truncated": truncated, "tables": guard["tables"],
        }
    # SQLAlchemy fallback for external databases (PostgreSQL / MySQL ...)
    try:
        from sqlalchemy import create_engine, text
    except Exception as exc:  # pragma: no cover
        raise SqlGuardError("服务端缺少 sqlalchemy 驱动，无法查询该数据源") from exc
    engine = None
    try:  # pragma: no cover
        engine = create_engine(datasource["location"], pool_pre_ping=True)
        with engine.connect() as cn:
            if dialect == "postgres":
                try:
                    cn.execute(text(f"SET LOCAL statement_timeout = {int(timeout * 1000)}"))
                except Exception:
                    pass
            result = cn.execute(text(guard["sql"]))
            columns = list(result.keys())
            fetched = [list(r) for r in result.fetchmany(max_rows + 1)]
        truncated = len(fetched) > max_rows
        rows = [[_clean_value(v) for v in r] for r in fetched[:max_rows]]
        return {
            "columns": columns, "rows": rows, "row_count": len(rows),
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 1),
            "sql": guard["sql"], "truncated": truncated, "tables": guard["tables"],
        }
    except Exception as exc:  # pragma: no cover
        raise SqlGuardError(f"SQL 执行失败：{exc}") from exc
    finally:
        if engine is not None:
            engine.dispose()
