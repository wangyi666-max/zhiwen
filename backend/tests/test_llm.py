"""LLM gateway tests using a fake httpx client (no network, no real API key)."""
from __future__ import annotations

import json

import httpx
import pytest

from app import appdb, config, datasources, engine, llm, pack as pack_mod


class FakeResponse:
    def __init__(self, status_code: int = 200, payload=None, text: str = ""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class FakeClient:
    def __init__(self, response=None, exc=None, calls=None):
        self.response = response
        self.exc = exc
        self.calls = calls if calls is not None else []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def post(self, url, json=None, headers=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        if self.exc:
            raise self.exc
        return self.response


def _settings(**overrides):
    base = {"base_url": "https://api.example.com/v1", "api_key": "sk-test-1234567890", "model": "test-model", "mode": "auto", "available": True}
    base.update(overrides)
    return base


def test_public_settings_and_endpoint(monkeypatch):
    monkeypatch.setattr(llm, "get_llm_settings", lambda: _settings())
    pub = llm.public_settings()
    assert pub["api_key_masked"] == "sk-****7890"
    assert pub["api_key_set"] is True and pub["available"] is True
    monkeypatch.setattr(llm, "get_llm_settings", lambda: _settings(api_key="abc"))
    assert llm.public_settings()["api_key_masked"] == "****"
    monkeypatch.setattr(llm, "get_llm_settings", lambda: _settings(api_key=""))
    assert llm.public_settings()["api_key_set"] is False
    assert llm._endpoint("https://api.deepseek.com") == "https://api.deepseek.com/v1/chat/completions"
    assert llm._endpoint("https://api.deepseek.com/v1") == "https://api.deepseek.com/v1/chat/completions"
    assert llm._endpoint("https://x/v1/chat/completions") == "https://x/v1/chat/completions"
    assert llm._endpoint("https://x/compatible-mode/v1") == "https://x/compatible-mode/v1/chat/completions"


def test_get_llm_settings_from_db(monkeypatch):
    saved = appdb.get_all_settings()
    try:
        appdb.set_setting("llm_base_url", "https://db.example.com/v1")
        appdb.set_setting("llm_model", "db-model")
        appdb.set_setting("llm_api_key", "db-key")
        appdb.set_setting("engine_mode", "llm")
        s = llm.get_llm_settings()
        assert s["base_url"] == "https://db.example.com/v1" and s["model"] == "db-model"
        assert s["api_key"] == "db-key" and s["mode"] == "llm" and s["available"] is True
        appdb.set_setting("llm_api_key", "")
        monkeypatch.setattr(config, "ENV_LLM_API_KEY", "env-key")
        assert llm.get_llm_settings()["api_key"] == "env-key"
    finally:
        for k, v in saved.items():
            appdb.set_setting(k, v)


def test_chat_success_and_errors(monkeypatch):
    monkeypatch.setattr(llm, "get_llm_settings", lambda: _settings())
    calls = []
    ok = FakeClient(response=FakeResponse(200, {"choices": [{"message": {"content": "连接成功"}}]}), calls=calls)
    monkeypatch.setattr(llm.httpx, "Client", lambda *a, **k: ok)
    assert llm.chat([{"role": "user", "content": "hi"}]) == "连接成功"
    assert calls[0]["url"] == "https://api.example.com/v1/chat/completions"
    assert calls[0]["headers"]["Authorization"] == "Bearer sk-test-1234567890"

    monkeypatch.setattr(llm.httpx, "Client", lambda *a, **k: FakeClient(exc=httpx.TimeoutException("t")))
    with pytest.raises(llm.LLMError, match="超时"):
        llm.chat([{"role": "user", "content": "hi"}])
    monkeypatch.setattr(llm.httpx, "Client", lambda *a, **k: FakeClient(exc=httpx.ConnectError("x")))
    with pytest.raises(llm.LLMError, match="无法连接"):
        llm.chat([{"role": "user", "content": "hi"}])
    monkeypatch.setattr(llm.httpx, "Client", lambda *a, **k: FakeClient(response=FakeResponse(401, text="unauthorized")))
    with pytest.raises(llm.LLMError, match="鉴权失败"):
        llm.chat([{"role": "user", "content": "hi"}])
    monkeypatch.setattr(llm.httpx, "Client", lambda *a, **k: FakeClient(response=FakeResponse(500, text="boom")))
    with pytest.raises(llm.LLMError, match="500"):
        llm.chat([{"role": "user", "content": "hi"}])
    monkeypatch.setattr(llm.httpx, "Client", lambda *a, **k: FakeClient(response=FakeResponse(200, ValueError("bad"))))
    with pytest.raises(llm.LLMError, match="无法解析"):
        llm.chat([{"role": "user", "content": "hi"}])
    monkeypatch.setattr(llm, "get_llm_settings", lambda: _settings(available=False))
    with pytest.raises(llm.LLMError, match="尚未配置"):
        llm.chat([{"role": "user", "content": "hi"}])


def test_extract_json_variants():
    assert llm._extract_json('{"sql": "SELECT 1"}')["sql"] == "SELECT 1"
    assert llm._extract_json('```json\n{"sql": "SELECT 2"}\n```')["sql"] == "SELECT 2"
    assert llm._extract_json('前缀 {"sql": "SELECT 3"} 后缀')["sql"] == "SELECT 3"
    with pytest.raises(llm.LLMError):
        llm._extract_json("not json")


def test_prompt_builders():
    pack = pack_mod.active_pack()
    ds = datasources.get_datasource(pack.datasource_id)
    schema = llm.build_schema_text(pack, ds)
    assert "fact_alarm" in schema and "表关联" in schema
    metrics = llm.build_metrics_text(pack)
    assert "报警总数" in metrics and "SQL 片段" in metrics
    terms = llm.build_terms_text(pack)
    assert "两客一危" in terms
    examples = llm.build_examples_text(pack, "2026年各市的报警总数")
    assert "问题：" in examples and "SQL：" in examples
    assert llm._role_text(None) == ""
    assert llm._role_text({"name": "省厅", "row_rules": [], "col_rules": []}) == ""
    role_text = llm._role_text({"name": "企业安全员", "row_rules": [{"column_ref": "e.enterprise_name", "value": "西安长安客运有限公司"}], "col_rules": [{"column": "plate_no", "action": "mask"}]})
    assert "必须在 WHERE 中加入" in role_text and "需要脱敏" in role_text
    msgs = llm.build_sql_messages(pack, ds, "2026年报警总数", history=[{"question": "上一问", "sql": "SELECT 1"}], role={"name": "省厅", "row_rules": [], "col_rules": []})
    assert msgs[0]["role"] == "system" and "只输出一条只读 SELECT" in msgs[0]["content"]
    assert "多轮对话上下文" in msgs[1]["content"] and "2026年报警总数" in msgs[1]["content"]


def test_generate_sql_repair_and_insight(monkeypatch):
    pack = pack_mod.active_pack()
    ds = datasources.get_datasource(pack.datasource_id)
    monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps({"sql": "SELECT 1", "explanation": "ok", "confidence": 0.8, "chart": {"type": "kpi"}}))
    gen = llm.generate_sql(pack, ds, "测试")
    assert gen["sql"] == "SELECT 1" and gen["confidence"] == 0.8 and gen["chart"]["type"] == "kpi"
    monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps({"sql": "", "explanation": "超出范围"}))
    with pytest.raises(llm.LLMRefusal, match="超出范围"):
        llm.generate_sql(pack, ds, "订机票")
    monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps({"sql": "SELECT 2", "explanation": "fixed"}))
    rep = llm.repair_sql(pack, ds, "测试", "SELECT bad", "no such table")
    assert rep["sql"] == "SELECT 2" and rep["confidence"] == 0.7
    monkeypatch.setattr(llm, "chat", lambda *a, **k: json.dumps({"sql": ""}))
    with pytest.raises(llm.LLMError, match="修复 SQL 失败"):
        llm.repair_sql(pack, ds, "测试", "SELECT bad", "err")
    monkeypatch.setattr(llm, "chat", lambda *a, **k: "结论：西安市最高。")
    assert llm.generate_insight("q", ["c"], [[1]], "SELECT 1") == "结论：西安市最高。"
    def _boom(*a, **k):
        raise llm.LLMError("down")
    monkeypatch.setattr(llm, "chat", _boom)
    assert llm.generate_insight("q", ["c"], [[1]], "SELECT 1") is None


def test_connection(monkeypatch):
    monkeypatch.setattr(llm, "get_llm_settings", lambda: _settings())
    monkeypatch.setattr(llm, "chat", lambda *a, **k: "连接成功")
    ok = llm.test_connection()
    assert ok["ok"] is True and ok["reply"] == "连接成功" and ok["model"] == "test-model"
    def _boom(*a, **k):
        raise llm.LLMError("鉴权失败")
    monkeypatch.setattr(llm, "chat", _boom)
    bad = llm.test_connection()
    assert bad["ok"] is False and "鉴权失败" in bad["error"]


def test_engine_llm_success_repair_refusal_and_fallback(monkeypatch):
    monkeypatch.setattr(llm, "get_llm_settings", lambda: _settings(mode="llm"))
    valid_sql = "SELECT COUNT(a.alarm_id) AS \"报警总数\" FROM fact_alarm a WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01'"
    monkeypatch.setattr(llm, "generate_sql", lambda *a, **k: {"sql": valid_sql, "explanation": "llm", "confidence": 0.9, "chart": {}})
    msg = engine.ask("2026年报警总数", role_id="province", force="llm_sql", persist=False)
    assert msg["status"] == "ok" and msg["path"] == "llm_sql" and msg["engine"] == "llm"

    monkeypatch.setattr(llm, "generate_sql", lambda *a, **k: {"sql": "SELECT * FROM no_such_table", "explanation": "bad", "confidence": 0.8, "chart": {}})
    monkeypatch.setattr(llm, "repair_sql", lambda *a, **k: {"sql": valid_sql, "explanation": "fixed", "confidence": 0.8, "chart": {}})
    repaired = engine.ask("2026年报警总数", role_id="province", force="llm_sql", persist=False)
    assert repaired["status"] == "ok" and repaired["engine"] == "llm" and repaired["trace"].get("repair_note")

    def _refuse(*a, **k):
        raise llm.LLMRefusal("超出范围")
    monkeypatch.setattr(llm, "generate_sql", _refuse)
    refused = engine.ask("帮我订一张去北京的机票", role_id="province", force="llm_sql", persist=False)
    assert refused["status"] == "refused" and refused["path"] == "refuse" and refused["engine"] == "llm"

    monkeypatch.setattr(llm, "generate_sql", lambda *a, **k: {"sql": valid_sql, "explanation": "no role", "confidence": 0.9, "chart": {}})
    fallback = engine.ask("2026年报警总数", role_id="enterprise", force="llm_sql", persist=False)
    assert fallback["status"] == "ok" and fallback["engine"] == "local" and "llm_fallback" in fallback["trace"]
