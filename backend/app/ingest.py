"""Generic data ingestion: CSV/JSON -> SQLite -> auto-generated business pack.

This is the "drop data in, get a working business channel" path. It never
hardcodes an industry: columns are inferred, metrics/dimensions/entities are
generated from the data shape, and the result is a normal editable pack.
"""
from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from . import appdb, config, datasources, pack as pack_mod, tenant as tenant_mod

DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m")


def _safe_ident(name: str, fallback: str = "col") -> str:
    raw = (name or "").strip()
    if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", raw):
        return raw
    slug = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_").lower()
    if not slug:
        slug = fallback
    if slug[0].isdigit():
        slug = f"{fallback}_{slug}"
    return slug


def _unique_ident(base: str, used: set[str]) -> str:
    name = base
    i = 2
    while name in used:
        name = f"{base}_{i}"
        i += 1
    used.add(name)
    return name


def parse_csv_text(text: str) -> tuple[list[str], list[dict[str, Any]]]:
    raw = (text or "").lstrip("﻿")
    if not raw.strip():
        raise ValueError("CSV 内容为空")
    reader = csv.DictReader(io.StringIO(raw))
    if not reader.fieldnames:
        raise ValueError("CSV 缺少表头")
    columns = [str(c).strip() for c in reader.fieldnames if c is not None and str(c).strip()]
    if not columns:
        raise ValueError("CSV 缺少有效列名")
    rows: list[dict[str, Any]] = []
    for item in reader:
        row = {c: (item.get(c) if item.get(c) is not None else "") for c in columns}
        if any(str(v).strip() for v in row.values()):
            rows.append(row)
    if not rows:
        raise ValueError("CSV 没有数据行")
    return columns, rows


def parse_json_text(text: str) -> tuple[list[str], list[dict[str, Any]]]:
    try:
        payload = json.loads(text or "")
    except Exception as exc:
        raise ValueError(f"JSON 解析失败：{exc}") from exc
    if isinstance(payload, dict) and isinstance(payload.get("rows"), list):
        rows = payload["rows"]
        columns = payload.get("columns") or []
    elif isinstance(payload, list):
        rows = payload
        columns = []
    else:
        raise ValueError("JSON 需为对象数组，或 {columns, rows} 结构")
    if not rows:
        raise ValueError("JSON 没有数据行")
    if not all(isinstance(r, dict) for r in rows):
        raise ValueError("JSON 数据行需为对象")
    if not columns:
        columns = []
        for r in rows:
            for k in r.keys():
                if k not in columns:
                    columns.append(str(k))
    columns = [str(c) for c in columns]
    if not columns:
        raise ValueError("JSON 没有可用字段")
    return columns, [{c: r.get(c, "") for c in columns} for r in rows]


def _is_date(value: Any) -> bool:
    s = str(value).strip()
    if not s:
        return False
    for fmt in DATE_FORMATS:
        try:
            datetime.strptime(s, fmt)
            return True
        except ValueError:
            continue
    return False


def infer_types(columns: list[str], rows: list[dict[str, Any]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for c in columns:
        vals = [str(r.get(c, "")).strip() for r in rows if str(r.get(c, "")).strip() != ""]
        if not vals:
            out[c] = "text"
            continue
        if all(_is_date(v) for v in vals):
            out[c] = "date"
            continue
        try:
            for v in vals:
                int(v)
            out[c] = "integer"
            continue
        except ValueError:
            pass
        try:
            for v in vals:
                float(v)
            out[c] = "real"
            continue
        except ValueError:
            pass
        out[c] = "text"
    return out


def _coerce(value: Any, typ: str) -> Any:
    if value is None:
        return None
    s = str(value).strip()
    if s == "":
        return None
    if typ == "integer":
        try:
            return int(float(s))
        except ValueError:
            return None
    if typ == "real":
        try:
            return float(s)
        except ValueError:
            return None
    return s


def _sql_type(typ: str) -> str:
    return {"integer": "INTEGER", "real": "REAL"}.get(typ, "TEXT")


def write_sqlite_table(conn: sqlite3.Connection, table_name: str, columns: list[str], rows: list[dict[str, Any]], types: dict[str, str]) -> None:
    cols_sql = ", ".join(f'"{c}" {_sql_type(types.get(c, "text"))}' for c in columns)
    conn.execute(f'CREATE TABLE IF NOT EXISTS "{table_name}" ({cols_sql})')
    placeholders = ", ".join("?" for _ in columns)
    conn.executemany(
        f'INSERT INTO "{table_name}" ({", ".join(chr(34) + c + chr(34) for c in columns)}) VALUES ({placeholders})',
        [[_coerce(r.get(c), types.get(c, "text")) for c in columns] for r in rows],
    )
    conn.commit()


def _distinct(rows: list[dict[str, Any]], col: str, limit: int = 50) -> list[str]:
    seen: list[str] = []
    for r in rows:
        v = r.get(col)
        if v is None or str(v).strip() == "":
            continue
        s = str(v).strip()
        if s not in seen:
            seen.append(s)
        if len(seen) >= limit:
            break
    return seen


def _slug(name: str, fallback: str = "entity") -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", name or "").strip("_").lower()
    if not s:
        s = fallback
    if s[0].isdigit():
        s = f"{fallback}_{s}"
    return s


def build_auto_pack(
    *,
    pack_id: str,
    name: str,
    description: str,
    datasource_id: str,
    table_name: str,
    columns: list[str],
    rows: list[dict[str, Any]],
    types: dict[str, str],
    safe_columns: dict[str, str],
) -> dict[str, Any]:
    alias = "t"
    numeric = [c for c in columns if types.get(c) in ("integer", "real")]
    dates = [c for c in columns if types.get(c) == "date"]
    texts = [c for c in columns if types.get(c) == "text"]

    metrics: list[dict[str, Any]] = [
        dict(name="记录数", aliases=["记录数", "条数", "总数", "数据量", "行数"], description="数据行数", expression="COUNT(*)", base_table=table_name, format="integer", unit="条", sort_no=1),
    ]
    sort_no = 2
    for c in numeric:
        safe = safe_columns[c]
        metrics.append(dict(
            name=f"{c}合计", aliases=[f"{c}合计", f"{c}总和", f"{c}总计", f"总{c}", c],
            description=f"{c} 合计（自动识别数值列）", expression=f"SUM({alias}.{safe})",
            base_table=table_name, format="number", unit="", sort_no=sort_no,
        ))
        sort_no += 1
        metrics.append(dict(
            name=f"{c}平均", aliases=[f"{c}平均", f"平均{c}"],
            description=f"{c} 平均值（自动识别数值列）", expression=f"ROUND(AVG({alias}.{safe}), 2)",
            base_table=table_name, format="decimal", unit="", sort_no=sort_no,
        ))
        sort_no += 1

    dimensions: list[dict[str, Any]] = []
    dim_sort = 1
    for c in texts + dates:
        safe = safe_columns[c]
        values = _distinct(rows, c, limit=50)
        if not values:
            continue
        if len(values) > 50 and types.get(c) != "date":
            continue
        dimensions.append(dict(
            name=c, aliases=[c], column_ref=f"{alias}.{safe}",
            kind="date" if types.get(c) == "date" else "category",
            values=values, value_aliases={}, description=f"{c}（自动识别）", sort_no=dim_sort,
        ))
        dim_sort += 1

    entity: dict[str, Any] | None = None
    entity_col = None
    for c in texts:
        vals = _distinct(rows, c, limit=200)
        if 2 <= len(vals) <= 200:
            entity_col = c
            if any(k in c.lower() for k in ("name", "名称", "企业", "客户", "门店", "园区", "设备", "部门", "地区", "区域")):
                break
    if entity_col:
        safe_label = safe_columns[entity_col]
        id_col = next((c for c in columns if any(k in c.lower() for k in ("id", "编号", "代码", "编码"))), entity_col)
        safe_id = safe_columns[id_col]
        param_key = _slug(safe_label, "entity")
        display = [{"column": safe_columns[c], "label": c} for c in columns if c not in (entity_col, id_col)][:8]
        entity = {
            "name": entity_col, "table": table_name, "id_column": safe_id, "label_column": safe_label,
            "param_key": param_key, "pronouns": ["这个", "该"], "search_columns": [safe_label] + [safe_columns[c] for c in texts if c != entity_col][:3],
            "filter_column_ref": f"{alias}.{safe_label}", "detail_route": f"/sub/{param_key}/{{id}}",
            "description": f"{entity_col}档案（由数据接入自动生成）", "display_columns": display, "lookups": [], "related": [],
        }

    submodules = []
    if entity:
        submodules.append({
            "id": entity["param_key"], "name": f"{entity['name']}档案", "type": "entity",
            "entity_type": entity["name"], "route": entity["detail_route"],
            "description": f"自动生成的 {entity['name']} 详情子模块",
        })

    first_dim = dimensions[0]["name"] if dimensions else ""
    first_metric = metrics[1]["name"] if len(metrics) > 1 else "记录数"
    examples: list[dict[str, Any]] = []
    if first_dim:
        dim = dimensions[0]
        examples.append(dict(
            question=f"按{first_dim}统计记录数",
            sql=f'SELECT {dim["column_ref"]} AS "{first_dim}", COUNT(*) AS "记录数" FROM {table_name} {alias} GROUP BY 1 ORDER BY 2 DESC',
            path="sql", verified=True, source="auto",
        ))
    if len(metrics) > 1:
        m = metrics[1]
        examples.append(dict(
            question=f"{m['name']}是多少",
            sql=f'SELECT {m["expression"]} AS "{m["name"]}" FROM {table_name} {alias}',
            path="sql", verified=True, source="auto",
        ))

    home_examples = []
    if first_dim:
        home_examples.append({"q": f"按{first_dim}统计记录数", "tag": "分组 · 自动生成"})
    if len(metrics) > 1:
        home_examples.append({"q": f"{first_metric}是多少", "tag": "指标 · 自动生成"})
    if entity:
        sample = _distinct(rows, entity_col, limit=1)
        if sample:
            home_examples.append({"q": sample[0], "tag": f"实体检索 · {entity['name']}"})

    routing: dict[str, Any] = {
        "thresholds": {"route": 0.72, "clarify": 0.40},
        "weights": {"alias": 1.0, "rule": 1.0, "example": 0.75, "faq": 0.9, "llm": 1.0},
        "use_llm_when_low_confidence": True, "llm_insight": False,
        "path_priority": ["api", "faq", "metric", "example", "llm_sql"],
        "base_aliases": {table_name: alias},
        "time_columns": ({table_name: {"column": f"{alias}.{safe_columns[dates[0]]}", "type": "datetime"}} if dates else {}),
        "default_metric": "记录数", "default_top_n": {},
        "detail_order_by": (f"{alias}.{safe_columns[dates[0]]} DESC" if dates else f"{alias}.{safe_columns[columns[0]]} DESC"),
        "detail_columns": [{"column_ref": f"{alias}.{safe_columns[c]}", "label": c} for c in columns],
        "rules": [],
        "home_title": name,
        "home_subtitle": "由数据接入自动生成的业务频道：指标、维度、实体与子模块均来自上传数据，可在管理后台继续编辑。",
        "home_hint": "试试：" + " / ".join(e["q"] for e in home_examples[:3]),
        "home_examples": home_examples,
        "entities": [entity] if entity else [],
        "knowledge": [{
            "id": f"auto-{pack_id}", "title": f"{name}数据说明",
            "content": f"本频道由上传数据自动生成，数据表 {table_name}，共 {len(rows)} 行、{len(columns)} 列；字段：{'、'.join(columns)}。指标与维度为自动识别结果，可在管理后台调整口径。",
            "tags": [name, "数据接入", "自动生成"], "source": "数据接入",
        }],
        "modules": [
            {"name": "智能搜索", "route": "/chat", "keywords": ["搜索", "问数", "对话", "问答"], "description": "对话式搜索与问数工作台"},
            {"name": "管理后台", "route": "/admin", "keywords": ["后台", "管理", "配置", "指标配置", "维度配置"], "description": "业务配置包、指标、维度、术语、路由、角色与评测管理"},
            {"name": "子模块中心", "route": "/submodules", "keywords": ["子模块", "模块", "入口"], "description": "当前业务包的全部子模块与实体入口"},
        ],
        "submodules": submodules,
        "diagnose_dimensions": [d["name"] for d in dimensions[:4]],
    }

    return {
        "meta": {"name": name, "version": "1.0.0", "description": description},
        "name": name, "version": "1.0.0", "description": description, "datasource_id": datasource_id,
        "metrics": metrics, "dimensions": dimensions, "joins": [], "terms": [],
        "tables": [{"table_name": table_name, "description": f"{name} 数据表（自动接入）", "aliases": [name]}],
        "columns": [{"table_name": table_name, "column_name": safe_columns[c], "description": c, "aliases": [c]} for c in columns],
        "examples": examples, "apis": [], "faqs": [{
            "question": f"{name}的数据范围是什么？",
            "answer": f"由数据接入自动生成：数据表 {table_name}，共 {len(rows)} 行、{len(columns)} 列，字段包括 {'、'.join(columns)}。",
            "aliases": [f"{name}数据范围", "数据来源"], "sort_no": 1,
        }],
        "routing": routing,
        "roles": [
            {"id": "all", "name": "全部数据", "description": "可查看全部数据", "row_rules": [], "col_rules": [], "sort_no": 1},
            {"id": "admin", "name": "系统管理员", "description": "全量数据与后台管理权限", "row_rules": [], "col_rules": [], "sort_no": 2},
        ],
    }


def ingest_dataset(
    *,
    name: str,
    content: str,
    fmt: str = "auto",
    table_name: str | None = None,
    activate: bool = False,
    description: str = "",
    tenant_id: str | None = None,
) -> dict[str, Any]:
    title = (name or "").strip() or "上传数据业务包"
    fmt = (fmt or "auto").lower()
    if fmt == "auto":
        fmt = "json" if content.lstrip().startswith(("[", "{")) else "csv"
    if fmt == "csv":
        columns, rows = parse_csv_text(content)
    elif fmt == "json":
        columns, rows = parse_json_text(content)
    else:
        raise ValueError("format 仅支持 csv / json / auto")
    types = infer_types(columns, rows)
    used: set[str] = set()
    safe_columns: dict[str, str] = {}
    for i, c in enumerate(columns, 1):
        safe_columns[c] = _unique_ident(_safe_ident(c, f"col_{i}"), used)
    table = _safe_ident(table_name or "data", "data")
    if table in ("sqlite_master", "sqlite_sequence"):
        table = "data"

    ds_id = f"ds-upload-{uuid.uuid4().hex[:8]}"
    config.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    db_path = config.UPLOADS_DIR / f"{ds_id}.db"
    conn = sqlite3.connect(db_path)
    try:
        write_sqlite_table(conn, table, list(safe_columns.values()), rows, {safe_columns[c]: types[c] for c in columns})
    finally:
        conn.close()
    datasources.register_datasource(
        title, "sqlite", str(db_path),
        description or f"数据接入自动创建：{len(rows)} 行、{len(columns)} 列（{fmt.upper()}）",
        is_demo=False, ds_id=ds_id, tenant_id=tenant_id,
    )

    pack_id = f"pack-upload-{uuid.uuid4().hex[:8]}"
    data = build_auto_pack(
        pack_id=pack_id, name=title, description=description or f"由 {fmt.upper()} 数据自动生成的业务配置包",
        datasource_id=ds_id, table_name=table, columns=columns, rows=rows, types=types, safe_columns=safe_columns,
    )
    issues = pack_mod.validate_pack(data, {table})
    if issues["errors"]:
        datasources.delete_datasource(ds_id, tenant_id=tenant_id)
        raise ValueError("自动生成的配置包校验失败：" + "；".join(issues["errors"]))
    pack_mod.insert_pack(data, pack_id=pack_id, version="1.0.0", is_builtin=False, tenant_id=tenant_id)
    pack_mod.snapshot_pack(pack_id, "数据接入自动生成", tenant_id=tenant_id)
    if activate:
        appdb.set_tenant_setting("active_pack_id", pack_id, tenant_id=tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant()))
    return {
        "ok": True, "datasource_id": ds_id, "pack_id": pack_id, "pack": data,
        "columns": [{"name": c, "safe_name": safe_columns[c], "type": types[c]} for c in columns],
        "preview": rows[:5], "row_count": len(rows), "issues": issues,
    }
