import pytest

from app import appdb, pack


def _sample(ds_id):
    return {
        "name": "测试配置包",
        "version": "1.2.3",
        "description": "用于测试导出、快照与恢复",
        "datasource_id": ds_id,
        "metrics": [
            {"name": "报警数", "aliases": ["报警数", "报警总量"], "description": "d", "expression": "COUNT(a.alarm_id)", "base_table": "fact_alarm", "format": "integer", "unit": "起"},
        ],
        "dimensions": [
            {"name": "地市", "aliases": ["地市"], "column_ref": "r.region_name", "kind": "category", "values": ["西安市"], "value_aliases": {"西安": "西安市"}, "description": "d"},
        ],
        "joins": [
            {"alias": "r", "table_name": "dim_region", "join_type": "LEFT JOIN", "on_clause": "r.region_id = a.region_id", "base_tables": ["fact_alarm"]},
        ],
        "terms": [
            {"name": "本月", "aliases": ["本月"], "description": "d", "apply_kind": "time", "apply_value": "month"},
        ],
        "tables": [{"table_name": "fact_alarm", "description": "报警事实表", "aliases": ["报警"]}],
        "columns": [{"table_name": "fact_alarm", "column_name": "alarm_id", "description": "编号", "aliases": ["ID"]}],
        "examples": [{"question": "报警总数", "sql": "SELECT COUNT(*) FROM fact_alarm", "path": "sql", "verified": True}],
        "apis": [{"name": "车辆定位", "aliases": ["定位"], "description": "d", "method": "GET", "url": "mock://vehicle_location", "params": [{"name": "plate", "source": "plate"}], "response_fields": [{"name": "address", "label": "位置"}], "deep_link_template": "/vehicle/{plate}", "enabled": True}],
        "faqs": [{"question": "数据多久更新？", "answer": "每日更新", "aliases": ["更新频率"]}],
        "routing": {"thresholds": {"route": 0.8}},
        "roles": [{"id": "analyst", "name": "分析员", "description": "d", "row_rules": [{"column": "r.region_name", "op": "eq", "value": "西安市"}], "col_rules": [{"column": "a.status", "action": "mask"}]}],
    }


def _cleanup(pid):
    with appdb.db() as conn:
        for table in ("pack_metrics", "pack_dimensions", "pack_joins", "pack_terms", "pack_tables", "pack_columns", "pack_examples", "pack_apis", "pack_faqs", "pack_roles", "pack_routing", "pack_versions"):
            conn.execute(f"DELETE FROM {table} WHERE pack_id = ?", (pid,))
        conn.execute("DELETE FROM packs WHERE id = ?", (pid,))


def test_pack_roundtrip_snapshot_restore():
    ds_id = appdb.get_setting("demo_datasource_id")
    pid = pack.insert_pack(_sample(ds_id))
    try:
        p = pack.load_pack(pid)
        assert p.name == "测试配置包" and p.version == "1.2.3"
        assert p.metric("报警数")["unit"] == "起"
        assert p.metric_by_base("fact_alarm")[0]["name"] == "报警数"
        assert p.base_tables() == ["fact_alarm"]
        assert p.role("analyst")["row_rules"][0]["value"] == "西安市"
        assert p.role("missing")["id"] == "analyst"
        assert p.routing["thresholds"]["route"] == 0.8
        assert p.routing["weights"]["alias"] == 1.0

        exported = pack.export_pack(pid)
        assert exported["meta"]["exported_from"] == "zhiwen"
        assert exported["meta"]["name"] == "测试配置包"
        assert exported["roles"][0]["id"] == "analyst"
        assert exported["apis"][0]["url"] == "mock://vehicle_location"

        issues = pack.validate_pack(exported, {"fact_alarm", "dim_region"})
        assert issues["errors"] == []

        vid = pack.snapshot_pack(pid, "初始快照")
        snaps = pack.list_snapshots(pid)
        assert snaps and snaps[0]["id"] == vid and snaps[0]["note"] == "初始快照"

        changed = _sample(ds_id)
        changed["name"] = "改名配置包"
        changed["version"] = "2.0.0"
        changed["metrics"] = [{"name": "车辆数", "aliases": ["车辆数"], "expression": "COUNT(DISTINCT v.vehicle_id)", "base_table": "dim_vehicle"}]
        pack.replace_pack(pid, changed)
        p2 = pack.load_pack(pid)
        assert p2.name == "改名配置包" and p2.version == "2.0.0"
        assert p2.metric("报警数") is None and p2.metric("车辆数") is not None

        pack.restore_snapshot(pid, vid)
        p3 = pack.load_pack(pid)
        assert p3.name == "改名配置包"
        assert p3.metric("报警数") is not None and p3.metric("车辆数") is None
        assert p3.roles[0]["id"] == "analyst"
    finally:
        _cleanup(pid)


def test_pack_missing_errors():
    with pytest.raises(KeyError):
        pack.load_pack("pack-not-exist")
    with pytest.raises(KeyError):
        pack.export_pack("pack-not-exist")
    with pytest.raises(KeyError):
        pack.restore_snapshot("pack-not-exist", 999999)


def test_validate_pack_reports_errors_and_warnings():
    issues = pack.validate_pack({
        "metrics": [
            {"name": "报警数", "aliases": ["总数"], "expression": "COUNT(*)", "base_table": "fact_alarm"},
            {"name": "车辆数", "aliases": ["总数"], "expression": "", "base_table": "fact_alarm"},
        ],
        "dimensions": [
            {"name": "坏维度", "column_ref": "region_name"},
            {"name": "空维度"},
        ],
        "terms": [
            {"name": "坏术语", "apply_kind": "bad"},
            {"name": "空过滤", "apply_kind": "filter"},
        ],
        "apis": [{"name": "坏接口"}],
    }, {"fact_alarm"})
    errs = "\n".join(issues["errors"])
    assert "缺少 name 或 expression" in errs
    assert "应形如 表别名.字段" in errs
    assert "缺少 name 或 column_ref" in errs
    assert "apply_kind 只能是" in errs
    assert "未填写 apply_value" in errs
    assert "缺少 url" in errs
    assert any("别名「总数」" in w for w in issues["warnings"])

    empty = pack.validate_pack({"metrics": [], "dimensions": []})
    assert any("至少需要 1 个指标" in e for e in empty["errors"])
    assert any("没有任何维度" in w for w in empty["warnings"])

    unknown = pack.validate_pack({"metrics": [{"name": "m", "expression": "COUNT(*)", "base_table": "ghost_table"}], "dimensions": []}, {"fact_alarm"})
    assert any("ghost_table" in e for e in unknown["errors"])


def test_pack_config_defaults():
    p = pack.PackConfig({"id": "p", "name": "n", "datasource_id": "ds"})
    assert p.role(None)["id"] == "default"
    assert p.routing["thresholds"]["route"] == 0.72
    assert p.metric("x") is None


def test_role_strict_rejects_unknown():
    ds_id = appdb.get_setting("demo_datasource_id")
    pid = pack.insert_pack(_sample(ds_id))
    try:
        p = pack.load_pack(pid)
        assert p.role("missing")["id"] == "analyst"
        with pytest.raises(ValueError):
            p.role("missing", strict=True)
        assert p.role("analyst", strict=True)["id"] == "analyst"
    finally:
        _cleanup(pid)
