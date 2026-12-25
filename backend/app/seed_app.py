from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from . import appdb, config, datasources, demo_apis, pack  # noqa: F401  (registers demo mock handlers)
from .demo_pack import build_demo_pack
from .gov_pack import build_gov_pack
from .maintenance_pack import build_maintenance_pack
from .retail_pack import build_retail_pack
from .seed_demo import build_demo_db
from .seed_gov import build_gov_db
from .seed_maintenance import build_maintenance_db
from .seed_retail import build_retail_db


def seed_app(force_demo_data: bool = False) -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if force_demo_data or not config.DEMO_DB_PATH.exists():
        build_demo_db(config.DEMO_DB_PATH)
    appdb.init_db()

    conn = sqlite3.connect(config.DEMO_DB_PATH)
    demo_pack = build_demo_pack(conn)
    conn.close()

    demo_ds_id = "ds-demo"
    datasources.register_datasource(
        "演示数据源 · 陕西道路运输安全监测", "sqlite", str(config.DEMO_DB_PATH),
        "内置合成演示库：6 张表，1500 辆重点营运车辆、60 家运输企业、5.2 万条报警记录（2025-01 至 2026-11）",
        is_demo=True, ds_id=demo_ds_id,
    )
    appdb.set_setting("demo_datasource_id", demo_ds_id)

    existing = appdb.get_all_settings().get("active_pack_id")
    pack_exists = False
    if existing:
        with appdb.db() as db:
            pack_exists = db.execute("SELECT 1 FROM packs WHERE id = ?", (existing,)).fetchone() is not None
    if not pack_exists:
        data = dict(demo_pack)
        data["name"] = demo_pack["meta"]["name"]
        data["version"] = demo_pack["meta"]["version"]
        data["description"] = demo_pack["meta"]["description"]
        data["datasource_id"] = demo_ds_id
        pack_id = pack.insert_pack(data, pack_id="pack-demo", version=data["version"], is_builtin=True)
        appdb.set_setting("active_pack_id", pack_id)
        pack.snapshot_pack(pack_id, "初始内置配置包")
        _seed_eval_cases(pack_id)

    _upgrade_demo_pack(demo_pack)
    _seed_retail()
    _seed_maintenance()
    _seed_gov()

    defaults = {
        "engine_mode": config.DEFAULT_ENGINE_MODE,
        "llm_base_url": config.DEFAULT_LLM_BASE_URL,
        "llm_model": config.DEFAULT_LLM_MODEL,
    }
    for k, v in defaults.items():
        if appdb.get_setting(k) is None:
            appdb.set_setting(k, v)

    from . import plugins
    plugins.bootstrap()


def _upgrade_demo_pack(demo_pack: dict) -> None:
    """Merge newly added routing keys (entities/knowledge/modules/home_*) into an
    existing built-in pack without overwriting user edits."""
    with appdb.db() as conn:
        row = conn.execute("SELECT id FROM packs WHERE id = 'pack-demo'").fetchone()
        if not row:
            return
        rr = conn.execute("SELECT config_json FROM pack_routing WHERE pack_id = 'pack-demo'").fetchone()
        current = appdb.json_loads(rr["config_json"], {}) if rr else {}
        merged = dict(current)
        changed = False
        for k, v in (demo_pack.get("routing") or {}).items():
            if k not in merged:
                merged[k] = v
                changed = True
        if changed:
            conn.execute(
                "INSERT INTO pack_routing(pack_id, config_json) VALUES(?, ?) "
                "ON CONFLICT(pack_id) DO UPDATE SET config_json = excluded.config_json",
                ("pack-demo", json.dumps(merged, ensure_ascii=False)),
            )
    if changed:
        pack.snapshot_pack("pack-demo", "升级内置配置包：新增实体/知识/功能检索与归因配置")


def _seed_retail() -> None:
    retail_db = config.DATA_DIR / "demo_retail.db"
    if not retail_db.exists():
        build_retail_db(retail_db)
    datasources.register_datasource(
        "演示数据源 · 零售经营分析", "sqlite", str(retail_db),
        "第二个业务配置包的数据源：12 家门店、30 个商品、约 3 万条销售明细（2025-01 至 2026-11）",
        is_demo=True, ds_id="ds-retail",
    )
    with appdb.db() as conn:
        exists = conn.execute("SELECT 1 FROM packs WHERE id = 'pack-retail'").fetchone() is not None
        if exists:
            rr = conn.execute("SELECT config_json FROM pack_routing WHERE pack_id = 'pack-retail'").fetchone()
            cur = appdb.json_loads(rr["config_json"], {}) if rr else {}
            if cur.get("default_top_n") == {"门店": 10}:
                cur["default_top_n"] = {}
                conn.execute("UPDATE pack_routing SET config_json = ? WHERE pack_id = 'pack-retail'", (json.dumps(cur, ensure_ascii=False),))
                changed = True
            else:
                changed = False
        else:
            changed = False
    if exists:
        if changed:
            pack.snapshot_pack("pack-retail", "调整零售示例包默认 TopN")
        return
    conn = sqlite3.connect(retail_db)
    try:
        data = build_retail_pack(conn)
    finally:
        conn.close()
    data["name"] = data["meta"]["name"]
    data["version"] = data["meta"]["version"]
    data["description"] = data["meta"]["description"]
    data["datasource_id"] = "ds-retail"
    pack.insert_pack(data, pack_id="pack-retail", version=data["version"], is_builtin=True)
    pack.snapshot_pack("pack-retail", "初始零售示例配置包")
    _seed_eval_cases("pack-retail", config.BACKEND_DIR / "app" / "retail_benchmark.json")


def _seed_maintenance() -> None:
    db_path = config.DATA_DIR / "demo_maintenance.db"
    if not db_path.exists():
        build_maintenance_db(db_path)
    datasources.register_datasource(
        "演示数据源 · 设备维保分析", "sqlite", str(db_path),
        "第三个业务配置包的数据源：4 个车间、24 台设备、约 1,400 条维修工单（2025-01 至 2026-11）",
        is_demo=True, ds_id="ds-maintenance",
    )
    with appdb.db() as conn:
        exists = conn.execute("SELECT 1 FROM packs WHERE id = 'pack-maintenance'").fetchone() is not None
    if exists:
        return
    conn = sqlite3.connect(db_path)
    try:
        data = build_maintenance_pack(conn)
    finally:
        conn.close()
    data["name"] = data["meta"]["name"]
    data["version"] = data["meta"]["version"]
    data["description"] = data["meta"]["description"]
    data["datasource_id"] = "ds-maintenance"
    pack.insert_pack(data, pack_id="pack-maintenance", version=data["version"], is_builtin=True)
    pack.snapshot_pack("pack-maintenance", "初始设备维保配置包")
    _seed_eval_cases("pack-maintenance", config.BACKEND_DIR / "app" / "maintenance_benchmark.json")


def _seed_gov() -> None:
    db_path = config.DATA_DIR / "demo_gov.db"
    if not db_path.exists():
        build_gov_db(db_path)
    datasources.register_datasource(
        "演示数据源 · 政务服务热线", "sqlite", str(db_path),
        "第四个业务配置包的数据源：10 个区县、10 个承办部门、约 3,000 条 12345 热线工单（2025-01 至 2026-11）",
        is_demo=True, ds_id="ds-gov",
    )
    with appdb.db() as conn:
        exists = conn.execute("SELECT 1 FROM packs WHERE id = 'pack-gov'").fetchone() is not None
    if exists:
        return
    conn = sqlite3.connect(db_path)
    try:
        data = build_gov_pack(conn)
    finally:
        conn.close()
    data["name"] = data["meta"]["name"]
    data["version"] = data["meta"]["version"]
    data["description"] = data["meta"]["description"]
    data["datasource_id"] = "ds-gov"
    pack.insert_pack(data, pack_id="pack-gov", version=data["version"], is_builtin=True)
    pack.snapshot_pack("pack-gov", "初始政务服务热线配置包")
    _seed_eval_cases("pack-gov", config.BACKEND_DIR / "app" / "gov_benchmark.json")


def _seed_eval_cases(pack_id: str, path: Path | None = None) -> None:
    path = path or config.BENCHMARK_PATH
    if not path.exists():
        return
    cases = json.loads(path.read_text(encoding="utf-8"))
    with appdb.db() as conn:
        existing = conn.execute("SELECT COUNT(*) FROM eval_cases WHERE pack_id = ?", (pack_id,)).fetchone()[0]
        if existing:
            return
        for c in cases:
            conn.execute(
                "INSERT INTO eval_cases(pack_id, question, expected_sql, expected_path, category, difficulty) VALUES(?,?,?,?,?,?)",
                (pack_id, c["question"], c.get("expected_sql", ""), c.get("expected_path", "metric"), c.get("category", ""), c.get("difficulty", "基础")),
            )


def reset_eval_cases(pack_id: str) -> None:
    if not config.BENCHMARK_PATH.exists():
        return
    cases = json.loads(config.BENCHMARK_PATH.read_text(encoding="utf-8"))
    with appdb.db() as conn:
        conn.execute("DELETE FROM eval_cases WHERE pack_id = ?", (pack_id,))
    _seed_eval_cases(pack_id)


if __name__ == "__main__":
    force = "--force" in sys.argv
    seed_app(force_demo_data=force)
    print("seeded app db:", config.APP_DB_PATH)
    print("demo db:", config.DEMO_DB_PATH)
