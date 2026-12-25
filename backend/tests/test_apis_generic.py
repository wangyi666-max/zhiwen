import sqlite3

import pytest

from app import apis
from app.pack import PackConfig


def _pack():
    return PackConfig({
        "id": "pack-test", "name": "测试包", "datasource_id": "ds-test",
        "dimensions": [
            {"name": "设备", "kind": "entity", "column_ref": "w.name", "values": ["一号机"], "value_aliases": {"1号": "一号机"}},
        ],
        "apis": [
            {"id": 1, "name": "设备定位", "aliases": ["查设备"], "url": "mock://widget_loc", "params": [{"name": "widget", "source": "widget", "value": "label", "required": True}], "response_fields": [{"name": "address", "desc": "位置"}], "deep_link_template": "/widget/{id}", "enabled": True},
            {"id": 2, "name": "停用接口", "aliases": ["停用"], "url": "mock://x", "enabled": False},
            {"id": 3, "name": "设备档案", "aliases": ["档案"], "url": "mock://widget_loc", "params": [{"name": "widget", "source": "widget", "value": "id", "required": True}], "enabled": True},
            {"id": 4, "name": "设备位置", "aliases": ["位置"], "url": "mock://widget_loc", "params": [{"name": "widget", "source": "widget", "value": "auto", "required": True}], "enabled": True},
        ],
        "routing": {"entities": [
            {"name": "设备", "table": "dim_widget", "id_column": "id", "label_column": "name", "search_columns": ["code"], "param_key": "widget", "pattern": r"W\d+", "pronouns": ["这台设备"]},
            {"name": "", "table": "x"},
            {"name": "坏实体", "table": "missing_table", "label_column": "name", "id_column": "id"},
        ]},
    })


@pytest.fixture()
def widget_ds(tmp_path):
    db = tmp_path / "widget.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE dim_widget (id TEXT PRIMARY KEY, name TEXT, code TEXT)")
    conn.execute("INSERT INTO dim_widget VALUES ('W1','一号机','W1'), ('W2','二号机','W2')")
    conn.commit()
    conn.close()
    return {"kind": "sqlite", "location": str(db)}


def test_helpers_and_entity_extraction(widget_ds):
    assert apis.normalize_question("  Ａ－B　C ") == "ａ-b c"
    assert apis.hash_int("abc", 10) == apis.hash_int("abc", 10)
    with pytest.raises(ValueError):
        apis._ident("bad-name")
    assert apis._ident("good_name") == "good_name"
    pack = _pack()
    assert apis._entity_for_source(pack, None) is None
    assert apis._entity_for_source(pack, "widget")["name"] == "设备"
    assert apis._entity_for_source(pack, "name")["name"] == "设备"
    assert apis._entity_for_source(pack, "nope") is None

    r = apis.extract_entities(pack, "1号今天怎么样", widget_ds)
    assert r["matched"]["设备"]["label"] == "一号机" and r["matched"]["设备"]["id"] == "W1"
    assert r["primary"] == "设备"
    r2 = apis.extract_entities(pack, "W2 的状态", widget_ds)
    assert r2["matched"]["设备"]["label"] == "二号机" and r2["matched"]["设备"]["id"] == "W2"
    r3 = apis.extract_entities(pack, "W9 的状态", widget_ds)
    assert r3["not_found"]["设备"] is True and not r3["matched"]
    r4 = apis.extract_entities(pack, "W2 一号机", widget_ds)
    assert r4["matched"]["设备"]["label"] == "一号机"
    assert apis.extract_entities(pack, "随便问问", widget_ds)["matched"] == {}
    assert apis.extract_entities(pack, "1号", None)["matched"]["设备"]["label"] == "一号机"


def test_merge_entities_and_params():
    pack = _pack()
    base = {"matched": {"设备": {"id": "W1", "label": "一号机"}}, "not_found": {}, "primary": None}
    assert apis.merge_entities(pack, base, None) is base
    merged = apis.merge_entities(pack, {"matched": {}, "not_found": {}, "primary": None}, {"matched": {"设备": {"id": "W1", "label": "一号机"}}})
    assert merged["matched"]["设备"]["label"] == "一号机" and merged["primary"] == "设备"
    merged2 = apis.merge_entities(pack, {"matched": {}, "not_found": {}, "primary": None}, {"widget": "二号机", "id": "W2"})
    assert merged2["matched"]["设备"]["label"] == "二号机"
    merged3 = apis.merge_entities(pack, {"matched": {}, "not_found": {}, "primary": None}, {"entity_name": "设备", "entity_label": "三号机", "entity_id": "W3"})
    assert merged3["matched"]["设备"]["id"] == "W3"

    ents = {"matched": {"设备": {"id": "W1", "label": "一号机"}}}
    assert apis._param_value(pack, {"source": "widget", "value": "id"}, ents) == "W1"
    assert apis._param_value(pack, {"source": "widget", "value": "label"}, ents) == "一号机"
    assert apis._param_value(pack, {"source": "widget"}, ents) == "W1"
    assert apis._param_value(pack, {"source": "widget", "default": "d"}, {"matched": {}}) == "d"
    assert apis._param_value(pack, {"source": "other", "default": "d"}, {"other": "v"}) == "v"
    assert apis._param_value(pack, {"default": "d"}, {}) == "d"


def test_match_apis_and_context_label():
    pack = _pack()
    ents = {"matched": {"设备": {"id": "W1", "label": "一号机"}}, "not_found": {}}
    res = apis.match_apis(pack, "查设备定位", ents)
    by_id = {x["api"]["id"]: x for x in res}
    assert 2 not in by_id
    assert by_id[1]["params"] == {"widget": "一号机"} and by_id[1]["params_ready"] is True
    assert by_id[1]["score"] > 0.6
    assert by_id[3]["hits"] == [] and by_id[3]["score"] == 0.30
    assert by_id[4]["params"] == {"widget": "W1"}
    # required param missing -> skipped when no keyword hit
    res2 = apis.match_apis(pack, "随便", {"matched": {}, "not_found": {}})
    assert res2 == []
    # not_found penalty
    res3 = apis.match_apis(pack, "查设备定位", {"matched": {}, "not_found": {"设备": True}})
    assert res3[0]["params_ready"] is False and res3[0]["score"] < 0.6
    assert apis.api_context_label(pack, pack.apis[0], {"name": "一号机"}) == "设备=一号机"
    assert apis.api_context_label(pack, pack.apis[0], {"address": "西安"}) == "西安"
    assert apis.api_context_label(pack, pack.apis[0], {}) == ""


def test_invoke_api_mock_http_and_permission(monkeypatch):
    pack = _pack()
    api = pack.apis[0]
    assert apis.invoke_api(pack, {"url": "mock://missing"}, {}, {})["ok"] is False
    apis.register_mock_handler("widget_loc", lambda params, ds: {"ok": True, "data": {"id": "W1", "name": "一号机", "address": "西安"}})
    try:
        ok = apis.invoke_api(pack, api, {"widget": "一号机"}, {})
        assert ok["ok"] is True and ok["fields"][0]["label"] == "位置"
        assert ok["deep_link"] == "/widget/W1"
        no_fields = apis.invoke_api(pack, {"url": "mock://widget_loc"}, {}, {})
        assert len(no_fields["fields"]) == 3
        bad_link = apis.invoke_api(pack, {"url": "mock://widget_loc", "deep_link_template": "/x/{missing}"}, {}, {})
        assert bad_link["deep_link"] == ""
    finally:
        apis.MOCK_HANDLERS.pop("widget_loc", None)

    class FakeResp:
        def __init__(self, payload, fail=False):
            self.payload = payload
            self.fail = fail
        def raise_for_status(self):
            if self.fail:
                raise RuntimeError("http 500")
        def json(self):
            return self.payload

    class FakeClient:
        calls = []
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def get(self, url, params=None):
            FakeClient.calls.append(("GET", url, params))
            return FakeResp({"data": {"id": "W1", "name": "一号机"}})
        def post(self, url, json=None):
            FakeClient.calls.append(("POST", url, json))
            return FakeResp([1, 2])

    monkeypatch.setattr(apis.httpx, "Client", FakeClient)
    get_res = apis.invoke_api(pack, {"url": "https://example.invalid/api", "method": "GET"}, {"a": 1}, {})
    assert get_res["ok"] is True and get_res["data"]["name"] == "一号机"
    post_res = apis.invoke_api(pack, {"url": "https://example.invalid/api", "method": "POST"}, {"a": 1}, {})
    assert post_res["ok"] is True and post_res["data"]["result"] == [1, 2]
    assert FakeClient.calls[0][0] == "GET" and FakeClient.calls[1][0] == "POST"

    class FailClient(FakeClient):
        def get(self, url, params=None):
            return FakeResp({}, fail=True)
    monkeypatch.setattr(apis.httpx, "Client", FailClient)
    assert apis.invoke_api(pack, {"url": "https://example.invalid/api"}, {}, {})["ok"] is False

    assert apis.check_api_permission(None, {"name": "x"}) == (True, "")
    role = {"name": "区域角色", "row_rules": [{"column_ref": "w.name", "value": "一号机", "label": "一号机"}]}
    assert apis.check_api_permission(role, {"name": "二号机"})[0] is False
    assert apis.check_api_permission(role, {"name": "一号机"}) == (True, "")
    assert apis.check_api_permission(role, {}) == (True, "")
