"""Plugin platform: drop-in business packs, submodules, seed data and API handlers.

Three ways to add a business capability without touching engine code:

1. Built-in pack (Python module, shipped with the repo).
2. Drop-in plugin folder under ``plugins/<id>/plugin.json`` (declarative pack +
   CSV/JSON seed + submodules + optional Python entry).
3. Admin/API install: POST /api/plugins/install with a declarative manifest,
   pack JSON and optional inline seed rows.

Only declarative plugins can be installed over HTTP. Python entry plugins are
loaded from the local ``plugins/`` directory and are documented as trusted code.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Callable

from . import apis, appdb, config, datasources, ingest, pack as pack_mod, sql_guard, submodules as submodules_mod, tenant as tenant_mod

PLUGIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
BUILTIN_PLUGINS: list[dict[str, Any]] = [
    {"id": "plugin-transport", "name": "交通监管业务包", "version": "1.0.0", "kind": "business-pack", "source": "builtin", "pack_id": "pack-demo", "description": "陕西省两客一危一重安全监测：6 张表、24 指标、15 维度、4 业务 API、35 题基准", "scenario": {"category": "交通监管", "tags": ["两客一危", "道路运输", "安全监测"], "highlights": ["24 指标 / 15 维度", "35 题闭卷基准", "车辆与企业双子模块", "监管大屏示例宿主"]}},
    {"id": "plugin-retail", "name": "零售经营业务包", "version": "1.0.0", "kind": "business-pack", "source": "builtin", "pack_id": "pack-retail", "description": "零售经营分析：12 门店、30 商品、约 3 万条销售明细、13 题基准", "scenario": {"category": "零售经营", "tags": ["门店", "商品", "销售"], "highlights": ["12 门店 / 30 商品", "13 题闭卷基准", "门店与商品双子模块"]}},
    {"id": "plugin-maintenance", "name": "设备维保业务包", "version": "1.0.0", "kind": "business-pack", "source": "builtin", "pack_id": "pack-maintenance", "description": "制造业设备维保：4 车间、24 台设备、约 1,400 条维修工单、15 题基准", "scenario": {"category": "设备维保", "tags": ["制造业", "设备", "维修工单"], "highlights": ["4 车间 / 24 台设备", "15 题闭卷基准", "设备与车间双子模块"]}},
    {"id": "plugin-gov", "name": "政务服务热线业务包", "version": "1.0.0", "kind": "business-pack", "source": "builtin", "pack_id": "pack-gov", "description": "12345 政务服务热线：10 区县、10 部门、约 3,000 条工单、16 题基准", "scenario": {"category": "政务服务", "tags": ["12345", "热线", "工单"], "highlights": ["10 区县 / 10 部门", "16 题闭卷基准", "区县/部门/工单子模块"]}},
]

PLUGIN_SCHEMA: dict[str, Any] = {
    "id": "plugin-example",
    "name": "示例业务插件",
    "version": "1.0.0",
    "kind": "business-pack",
    "description": "说明这个插件提供什么业务能力",
    "pack": {"name": "示例业务包", "metrics": [], "dimensions": [], "routing": {}},
    "seed": {
        "datasource": {"id": "ds-example", "name": "示例数据源", "file": "example.db"},
        "tables": [{"name": "fact_example", "csv": "region,amount\n西安,100\n宝鸡,200"}],
    },
    "submodules": [{"id": "example", "name": "示例子模块", "type": "entity", "entity_type": "地区", "route": "/sub/example/{id}"}],
    "api_handlers": {"example_api": {"kind": "sql", "sql": "SELECT * FROM fact_example LIMIT 1", "params": []}},
    "benchmark": [],
}


def _now() -> str:
    return appdb.now_iso()


def _row_to_plugin(row: sqlite3.Row | dict) -> dict[str, Any]:
    d = dict(row)
    d["manifest"] = appdb.json_loads(d.get("manifest_json"), {})
    d["enabled"] = bool(d.get("enabled", 1))
    d.pop("manifest_json", None)
    return d


def _get_row(plugin_id: str) -> dict[str, Any] | None:
    with appdb.db() as conn:
        row = conn.execute("SELECT * FROM plugins WHERE id = ?", (plugin_id,)).fetchone()
    return _row_to_plugin(row) if row else None


def _upsert_plugin(record: dict[str, Any]) -> None:
    now = _now()
    with appdb.db() as conn:
        existing = conn.execute("SELECT installed_at FROM plugins WHERE id = ?", (record["id"],)).fetchone()
        installed = existing["installed_at"] if existing else now
        conn.execute(
            "INSERT INTO plugins(id, name, version, description, kind, source, path, pack_id, manifest_json, enabled, installed_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, version=excluded.version, description=excluded.description, "
            "kind=excluded.kind, source=excluded.source, path=excluded.path, pack_id=excluded.pack_id, "
            "manifest_json=excluded.manifest_json, enabled=excluded.enabled, updated_at=excluded.updated_at",
            (record["id"], record.get("name") or record["id"], record.get("version") or "1.0.0", record.get("description") or "",
             record.get("kind") or "business-pack", record.get("source") or "directory", record.get("path") or "",
             record.get("pack_id") or "", json.dumps(record.get("manifest") or {}, ensure_ascii=False),
             1 if record.get("enabled", True) else 0, installed, now),
        )


def _pack_exists(pack_id: str, tenant_id: str | None = None) -> bool:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.DEFAULT_TENANT)
    with appdb.db() as conn:
        row = conn.execute("SELECT 1 FROM packs WHERE id = ? AND tenant_id = ?", (pack_id, tid)).fetchone()
    return row is not None


def _pack_stats(pack_id: str) -> dict[str, Any]:
    with appdb.db() as conn:
        row = conn.execute("SELECT id, name, version, description FROM packs WHERE id = ? AND tenant_id = ?", (pack_id, tenant_mod.DEFAULT_TENANT)).fetchone()
        if not row:
            return {}
        counts = {}
        for key, table in (("metrics", "pack_metrics"), ("dimensions", "pack_dimensions"), ("apis", "pack_apis"), ("faqs", "pack_faqs"), ("roles", "pack_roles")):
            counts[key] = conn.execute(f"SELECT COUNT(*) FROM {table} WHERE pack_id = ?", (pack_id,)).fetchone()[0]
    return {"id": row["id"], "name": row["name"], "version": row["version"], "description": row["description"], **counts}


def _lit(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _render_sql(sql: str, params: dict[str, Any]) -> str:
    out = sql
    for key, value in (params or {}).items():
        out = out.replace("{" + str(key) + "}", _lit(value)).replace(":" + str(key), _lit(value))
    return out


def _load_json_file(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_manifest(manifest: dict[str, Any], base_dir: Path | None = None) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Validate a manifest and resolve its pack JSON (inline or pack_file)."""
    errors: list[str] = []
    if not isinstance(manifest, dict):
        raise ValueError("插件清单需为 JSON 对象")
    pid = str(manifest.get("id") or "").strip()
    if not PLUGIN_ID_RE.match(pid):
        errors.append("id 需为 2-64 位小写字母/数字/连字符/下划线，例如 plugin-energy")
    if not str(manifest.get("name") or "").strip():
        errors.append("缺少 name")
    kind = manifest.get("kind") or "business-pack"
    if kind not in ("business-pack", "submodule", "connector", "bundle"):
        errors.append("kind 仅支持 business-pack / submodule / connector / bundle")
    pack_data = manifest.get("pack") if isinstance(manifest.get("pack"), dict) else None
    pack_file = manifest.get("pack_file")
    if pack_data is None and pack_file:
        if base_dir is None:
            errors.append("pack_file 仅支持本地插件目录")
        else:
            fp = (base_dir / str(pack_file)).resolve()
            if not str(fp).startswith(str(base_dir.resolve())):
                errors.append("pack_file 不能越出插件目录")
            elif not fp.exists():
                errors.append(f"pack_file 不存在：{pack_file}")
            else:
                try:
                    pack_data = _load_json_file(fp)
                except Exception as exc:
                    errors.append(f"pack_file 解析失败：{exc}")
    if pack_data is None and kind in ("business-pack", "bundle"):
        errors.append("business-pack 插件需要 pack 或 pack_file")
    if errors:
        raise ValueError("；".join(errors))
    return manifest, pack_data


def _seed_table_rows(spec: dict[str, Any], base_dir: Path | None) -> tuple[list[str], list[dict[str, Any]]]:
    if isinstance(spec.get("rows"), list):
        rows = spec["rows"]
        columns = spec.get("columns") or []
        if not columns and rows and isinstance(rows[0], dict):
            columns = list(rows[0].keys())
        return [str(c) for c in columns], rows
    if isinstance(spec.get("csv"), str):
        return ingest.parse_csv_text(spec["csv"])
    if spec.get("file"):
        if base_dir is None:
            raise ValueError("seed.file 仅支持本地插件目录")
        fp = (base_dir / str(spec["file"])).resolve()
        if not str(fp).startswith(str(base_dir.resolve())):
            raise ValueError("seed.file 不能越出插件目录")
        if not fp.exists():
            raise ValueError(f"seed.file 不存在：{spec['file']}")
        text = fp.read_text(encoding="utf-8")
        if fp.suffix.lower() == ".json":
            return ingest.parse_json_text(text)
        return ingest.parse_csv_text(text)
    raise ValueError("seed 表需要 file / csv / rows 之一")


def seed_plugin_data(plugin_id: str, seed: dict[str, Any], base_dir: Path | None = None) -> str:
    ds_spec = seed.get("datasource") or {}
    ds_id = str(ds_spec.get("id") or f"ds-{plugin_id}")
    file_name = str(ds_spec.get("file") or f"{plugin_id}.db")
    db_path = Path(file_name)
    if not db_path.is_absolute():
        config.PLUGIN_DATA_DIR.mkdir(parents=True, exist_ok=True)
        db_path = config.PLUGIN_DATA_DIR / db_path.name
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        for table in seed.get("tables") or []:
            table_name = str(table.get("name") or "").strip()
            if not table_name:
                raise ValueError("seed 表缺少 name")
            columns, rows = _seed_table_rows(table, base_dir)
            if not columns:
                raise ValueError(f"seed 表 {table_name} 缺少列")
            types = ingest.infer_types(columns, rows)
            used: set[str] = set()
            safe = {}
            for i, c in enumerate(columns, 1):
                safe[c] = ingest._unique_ident(ingest._safe_ident(c, f"col_{i}"), used)
            existing = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,)).fetchone()
            if existing:
                continue
            ingest.write_sqlite_table(conn, table_name, list(safe.values()), rows, {safe[c]: types[c] for c in columns})
    finally:
        conn.close()
    datasources.register_datasource(
        str(ds_spec.get("name") or f"{plugin_id} 数据源"), "sqlite", str(db_path),
        str(ds_spec.get("description") or f"插件 {plugin_id} 的演示数据源（由插件 seed 自动生成）"),
        is_demo=True, ds_id=ds_id,
    )
    return ds_id


def _register_api_handlers(plugin_id: str, handlers: dict[str, Any]) -> None:
    for name, spec in (handlers or {}).items():
        if not isinstance(spec, dict):
            continue
        if spec.get("kind") != "sql":
            continue
        sql_template = str(spec.get("sql") or "").strip()
        if not sql_template:
            continue
        param_names = list(spec.get("params") or [])

        def make_handler(template: str, names: list[str]) -> Callable[[dict, dict], dict]:
            def handler(params: dict, ds: dict) -> dict:
                rendered = _render_sql(template, {k: params.get(k) for k in names})
                try:
                    result = sql_guard.execute_sql(ds, rendered)
                except Exception as exc:
                    return {"ok": False, "error": f"插件接口查询失败：{exc}"}
                if not result["rows"]:
                    return {"ok": False, "error": "未找到匹配记录，请核对参数"}
                row = dict(zip(result["columns"], result["rows"][0]))
                return {"ok": True, "data": row}
            return handler

        apis.register_mock_handler(name, make_handler(sql_template, param_names))


def _seed_benchmark(pack_id: str, manifest: dict[str, Any], base_dir: Path | None) -> None:
    cases = manifest.get("benchmark")
    if not cases and manifest.get("benchmark_file"):
        if base_dir is None:
            return
        fp = (base_dir / str(manifest["benchmark_file"])).resolve()
        if not str(fp).startswith(str(base_dir.resolve())) or not fp.exists():
            return
        try:
            cases = _load_json_file(fp)
        except Exception:
            return
    if not isinstance(cases, list) or not cases:
        return
    with appdb.db() as conn:
        existing = conn.execute("SELECT COUNT(*) FROM eval_cases WHERE pack_id = ?", (pack_id,)).fetchone()[0]
        if existing:
            return
        for c in cases:
            conn.execute(
                "INSERT INTO eval_cases(pack_id, question, expected_sql, expected_path, category, difficulty) VALUES(?,?,?,?,?,?)",
                (pack_id, c.get("question", ""), c.get("expected_sql", ""), c.get("expected_path", "metric"), c.get("category", ""), c.get("difficulty", "基础")),
            )


def _delete_pack_everywhere(pack_id: str) -> None:
    with appdb.db() as conn:
        rows = conn.execute("SELECT id, datasource_id FROM packs WHERE id = ? OR id LIKE ?", (pack_id, f"t-%-{pack_id}")).fetchall()
        ids = [r["id"] for r in rows]
        ds_ids = {r["datasource_id"] for r in rows if r["datasource_id"]}
        for pid in ids:
            for table in ("pack_metrics", "pack_dimensions", "pack_joins", "pack_terms", "pack_tables", "pack_columns", "pack_examples", "pack_apis", "pack_faqs", "pack_roles", "pack_routing", "pack_versions", "eval_cases", "eval_runs"):
                conn.execute(f"DELETE FROM {table} WHERE pack_id = ?", (pid,))
            conn.execute("DELETE FROM packs WHERE id = ?", (pid,))
        for ds_id in ds_ids:
            used = conn.execute("SELECT 1 FROM packs WHERE datasource_id = ? LIMIT 1", (ds_id,)).fetchone()
            if not used:
                conn.execute("DELETE FROM datasources WHERE id = ?", (ds_id,))
        row = conn.execute("SELECT value FROM settings WHERE key = 'active_pack_id'").fetchone()
        if row and row["value"] in ids:
            fallback = conn.execute("SELECT id FROM packs WHERE tenant_id = 'default' ORDER BY created_at LIMIT 1").fetchone()
            if fallback:
                conn.execute("UPDATE settings SET value = ? WHERE key = 'active_pack_id'", (fallback["id"],))


def install_plugin(
    manifest: dict[str, Any],
    *,
    base_dir: Path | None = None,
    source: str = "api",
    pack_data: dict[str, Any] | None = None,
    seed_data: dict[str, Any] | None = None,
    overwrite: bool = False,
    activate: bool = False,
) -> dict[str, Any]:
    manifest, resolved_pack = load_manifest(manifest, base_dir)
    plugin_id = str(manifest["id"])
    existing = _get_row(plugin_id)
    if existing and not overwrite:
        raise ValueError(f"插件已存在：{plugin_id}")
    pack = dict(pack_data or resolved_pack or {})
    if not pack:
        raise ValueError("插件缺少业务配置包（pack / pack_file）")
    seed = seed_data if seed_data is not None else manifest.get("seed")
    if seed:
        ds_id = seed_plugin_data(plugin_id, seed, base_dir)
        pack["datasource_id"] = ds_id
    ds_id = pack.get("datasource_id")
    ds = datasources.get_datasource(ds_id) if ds_id else None
    if not ds:
        raise ValueError(f"插件数据源不存在：{ds_id}")
    routing = dict(pack.get("routing") or {})
    if manifest.get("submodules"):
        current = list(routing.get("submodules") or [])
        seen = {str(x.get("id")) for x in current if isinstance(x, dict)}
        for item in manifest["submodules"]:
            if isinstance(item, dict) and str(item.get("id")) not in seen:
                current.append(item)
                seen.add(str(item.get("id")))
        routing["submodules"] = current
    pack["routing"] = routing
    pack_id = str(manifest.get("pack_id") or pack.get("id") or f"pack-{plugin_id}")
    pack["id"] = pack_id
    pack.setdefault("name", manifest.get("name") or pack_id)
    pack.setdefault("version", manifest.get("version") or "1.0.0")
    pack.setdefault("description", manifest.get("description") or "")
    known = datasources.table_names(ds)
    issues = pack_mod.validate_pack(pack, known)
    if issues["errors"]:
        raise ValueError("插件配置包校验失败：" + "；".join(issues["errors"]))
    if existing and overwrite:
        _delete_pack_everywhere(pack_id)
    if not _pack_exists(pack_id):
        pack_mod.insert_pack(pack, pack_id=pack_id, version=pack.get("version") or "1.0.0", is_builtin=True)
        pack_mod.snapshot_pack(pack_id, f"插件 {plugin_id} 安装")
    _seed_benchmark(pack_id, manifest, base_dir)
    _register_api_handlers(plugin_id, manifest.get("api_handlers") or {})
    stored = dict(manifest)
    if pack_data is not None and "pack" not in stored:
        stored["pack"] = pack_data
    if seed_data is not None and "seed" not in stored:
        stored["seed"] = seed_data
    _upsert_plugin({
        "id": plugin_id, "name": manifest.get("name") or plugin_id, "version": manifest.get("version") or "1.0.0",
        "description": manifest.get("description") or "", "kind": manifest.get("kind") or "business-pack",
        "source": source, "path": str(base_dir) if base_dir else "", "pack_id": pack_id,
        "manifest": stored, "enabled": True,
    })
    if activate:
        appdb.set_tenant_setting("active_pack_id", pack_id)
    if manifest.get("entry") and base_dir:
        _load_entry(plugin_id, base_dir, str(manifest["entry"]))
    return get_plugin(plugin_id) or {}


class PluginContext:
    def __init__(self, plugin_id: str, base_dir: Path):
        self.plugin_id = plugin_id
        self.base_dir = base_dir

    def register_api_handler(self, name: str, handler: Callable[[dict, dict], dict]) -> None:
        apis.register_mock_handler(name, handler)

    register_mock_handler = register_api_handler


def _load_entry(plugin_id: str, base_dir: Path, entry: str) -> None:
    fp = (base_dir / entry).resolve()
    if not str(fp).startswith(str(base_dir.resolve())) or not fp.exists():
        raise ValueError(f"插件入口不存在：{entry}")
    spec = importlib.util.spec_from_file_location(f"zhiwen_plugin_{plugin_id.replace('-', '_')}", fp)
    if not spec or not spec.loader:
        raise ValueError(f"无法加载插件入口：{entry}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    register = getattr(module, "register", None)
    if callable(register):
        register(PluginContext(plugin_id=plugin_id, base_dir=base_dir))


def list_plugins() -> list[dict[str, Any]]:
    with appdb.db() as conn:
        rows = conn.execute("SELECT * FROM plugins ORDER BY CASE source WHEN 'builtin' THEN 0 ELSE 1 END, installed_at, id").fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        p = _row_to_plugin(row)
        stats = _pack_stats(p.get("pack_id") or "")
        p["pack"] = stats
        p["pack_exists"] = bool(stats)
        pack = None
        if stats:
            try:
                pack = pack_mod.load_pack(p["pack_id"], tenant_id=tenant_mod.DEFAULT_TENANT)
            except Exception:
                pack = None
        p["submodules"] = submodules_mod.list_submodules(pack) if pack else []
        out.append(p)
    return out


def list_scenarios() -> list[dict[str, Any]]:
    """Scenario gallery: every enabled pack with stats, submodules and benchmark state."""
    out: list[dict[str, Any]] = []
    for p in list_plugins():
        if not p.get("enabled") or not p.get("pack_exists"):
            continue
        try:
            pack = pack_mod.load_pack(p["pack_id"], tenant_id=tenant_mod.DEFAULT_TENANT)
        except Exception:
            continue
        manifest = p.get("manifest") or {}
        scenario = manifest.get("scenario") if isinstance(manifest.get("scenario"), dict) else {}
        with appdb.db() as conn:
            case_count = conn.execute("SELECT COUNT(*) FROM eval_cases WHERE pack_id = ?", (p["pack_id"],)).fetchone()[0]
            last = conn.execute(
                "SELECT total, passed, accuracy, routing_accuracy, created_at FROM eval_runs WHERE pack_id = ? AND tenant_id = ? ORDER BY id DESC LIMIT 1",
                (p["pack_id"], tenant_mod.DEFAULT_TENANT),
            ).fetchone()
        out.append({
            "id": p["pack_id"], "pack_id": p["pack_id"], "plugin_id": p["id"], "name": pack.name,
            "description": pack.description, "source": p.get("source") or "builtin", "enabled": True,
            "category": scenario.get("category") or "业务场景", "tags": scenario.get("tags") or [],
            "highlights": scenario.get("highlights") or [],
            "metrics": len(pack.metrics), "dimensions": len(pack.dimensions), "terms": len(pack.terms),
            "examples": len(pack.examples), "apis": len(pack.apis), "faqs": len(pack.faqs), "roles": len(pack.roles),
            "submodules": p.get("submodules") or [], "benchmark_total": case_count,
            "last_eval": dict(last) if last else None,
            "home_title": pack.routing.get("home_title") or pack.name,
            "home_examples": (pack.routing.get("home_examples") or [])[:4],
        })
    return out


def get_plugin(plugin_id: str) -> dict[str, Any] | None:
    row = _get_row(plugin_id)
    if not row:
        return None
    stats = _pack_stats(row.get("pack_id") or "")
    row["pack"] = stats
    row["pack_exists"] = bool(stats)
    pack = None
    if stats:
        try:
            pack = pack_mod.load_pack(row["pack_id"], tenant_id=tenant_mod.DEFAULT_TENANT)
        except Exception:
            pack = None
    row["submodules"] = submodules_mod.list_submodules(pack) if pack else []
    return row


def _fallback_active_pack() -> None:
    with appdb.db() as conn:
        row = conn.execute("SELECT id FROM packs WHERE tenant_id = 'default' ORDER BY CASE WHEN id = 'pack-demo' THEN 0 ELSE 1 END, created_at LIMIT 1").fetchone()
    if row:
        appdb.set_setting("active_pack_id", row["id"])


def set_enabled(plugin_id: str, enabled: bool) -> dict[str, Any]:
    row = _get_row(plugin_id)
    if not row:
        raise KeyError(f"plugin not found: {plugin_id}")
    if enabled and not _pack_exists(row.get("pack_id") or ""):
        manifest = row.get("manifest") or {}
        base_dir = Path(row["path"]) if row.get("path") else None
        install_plugin(manifest, base_dir=base_dir, source=row.get("source") or "directory", overwrite=True, activate=False)
    with appdb.db() as conn:
        conn.execute("UPDATE plugins SET enabled = ?, updated_at = ? WHERE id = ?", (1 if enabled else 0, _now(), plugin_id))
    if not enabled:
        active = appdb.get_setting("active_pack_id")
        if active and active == row.get("pack_id"):
            _fallback_active_pack()
    return get_plugin(plugin_id) or {}


def delete_plugin(plugin_id: str) -> dict[str, Any]:
    row = _get_row(plugin_id)
    if not row:
        raise KeyError(f"plugin not found: {plugin_id}")
    if row.get("source") == "builtin":
        raise ValueError("内置插件不可卸载；可在业务配置包中停用或切换")
    pack_id = row.get("pack_id") or ""
    active = appdb.get_setting("active_pack_id")
    if pack_id and active == pack_id:
        _fallback_active_pack()
    if pack_id:
        _delete_pack_everywhere(pack_id)
    with appdb.db() as conn:
        conn.execute("DELETE FROM plugins WHERE id = ?", (plugin_id,))
    return {"ok": True, "id": plugin_id}


def bootstrap() -> dict[str, Any]:
    appdb.init_db()
    loaded: list[str] = []
    errors: list[dict[str, str]] = []
    for spec in BUILTIN_PLUGINS:
        existing = _get_row(spec["id"])
        manifest = {
            "id": spec["id"], "name": spec["name"], "version": spec["version"], "kind": spec["kind"],
            "description": spec["description"], "pack_id": spec["pack_id"],
        }
        if spec.get("scenario"):
            manifest["scenario"] = spec["scenario"]
        _upsert_plugin({
            "id": spec["id"], "name": spec["name"], "version": spec["version"], "description": spec["description"],
            "kind": spec["kind"], "source": "builtin", "path": "", "pack_id": spec["pack_id"],
            "manifest": manifest, "enabled": existing["enabled"] if existing else True,
        })
        loaded.append(spec["id"])
    plugins_dir = config.PLUGINS_DIR
    if plugins_dir.exists():
        for child in sorted(plugins_dir.iterdir()):
            manifest_path = child / "plugin.json"
            if not child.is_dir() or not manifest_path.exists():
                continue
            try:
                manifest = _load_json_file(manifest_path)
                pid = str(manifest.get("id") or child.name)
                existing = _get_row(pid)
                if existing and existing.get("source") == "builtin":
                    continue
                if existing and not existing.get("enabled"):
                    continue
                if existing and _pack_exists(existing.get("pack_id") or ""):
                    _upsert_plugin({
                        "id": pid, "name": manifest.get("name") or pid, "version": manifest.get("version") or "1.0.0",
                        "description": manifest.get("description") or "", "kind": manifest.get("kind") or "business-pack",
                        "source": "directory", "path": str(child), "pack_id": existing.get("pack_id") or "",
                        "manifest": dict(manifest), "enabled": True,
                    })
                    _register_api_handlers(pid, manifest.get("api_handlers") or {})
                    if manifest.get("entry"):
                        _load_entry(pid, child, str(manifest["entry"]))
                    loaded.append(pid)
                    continue
                install_plugin(manifest, base_dir=child, source="directory", overwrite=bool(existing), activate=False)
                loaded.append(pid)
            except Exception as exc:
                errors.append({"path": str(child), "error": str(exc)})
    return {"loaded": loaded, "errors": errors}


def reload_plugins() -> dict[str, Any]:
    result = bootstrap()
    return {"plugins": list_plugins(), "errors": result.get("errors", [])}


def install_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("请求体需为 JSON 对象")
    manifest = payload.get("plugin") if isinstance(payload.get("plugin"), dict) else dict(payload)
    pack_data = payload.get("pack") if isinstance(payload.get("pack"), dict) else None
    seed_data = payload.get("seed") if isinstance(payload.get("seed"), dict) else None
    if pack_data is not None and "pack" not in manifest:
        manifest["pack"] = pack_data
    if seed_data is not None and "seed" not in manifest:
        manifest["seed"] = seed_data
    return install_plugin(
        manifest, source="api", pack_data=pack_data, seed_data=seed_data,
        overwrite=bool(payload.get("overwrite", False)), activate=bool(payload.get("activate", False)),
    )


def plugin_schema() -> dict[str, Any]:
    return {
        "schema": PLUGIN_SCHEMA,
        "fields": {
            "id": "插件唯一 ID（小写字母/数字/-/_）",
            "name": "插件名称", "version": "版本", "kind": "business-pack / submodule / connector / bundle",
            "description": "说明", "pack": "业务配置包 JSON（或使用 pack_file）",
            "seed": "可选：声明式数据源与 CSV/JSON 行；自动创建 SQLite 并注册数据源",
            "submodules": "可选：子模块声明（entity / iframe / external）",
            "api_handlers": "可选：声明式 mock API（kind=sql，参数用 {name} 占位）",
            "benchmark": "可选：闭卷基准题数组",
            "entry": "可选：本地插件目录中的 Python 入口（仅目录插件，需信任代码）",
        },
        "endpoints": [
            "GET /api/plugins", "GET /api/plugins/schema", "POST /api/plugins/install",
            "POST /api/plugins/{id}/enable", "POST /api/plugins/{id}/disable",
            "DELETE /api/plugins/{id}", "POST /api/plugins/reload",
        ],
    }
