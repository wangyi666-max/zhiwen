# -*- coding: utf-8 -*-
"""Jev-inspired structured judgment layer (offline local)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import jev_judge
from app.main import app


def test_noul_checks_and_policy():
    state = {"docs": {"top_level_count": 6, "archive_count": 31}, "label": "示例配置包"}
    questions = {
        "docs_concise": {
            "type": "noul",
            "instructions": "Is documentation concise?",
            "checks": [
                {"path": "docs.top_level_count", "op": "lte", "value": 6},
                {"path": "docs.archive_count", "op": "gte", "value": 25},
            ],
        },
        "docs_bloated": {
            "type": "noul",
            "instructions": "Are there more than 30 top-level docs?",
            "checks": [{"path": "docs.top_level_count", "op": "gt", "value": 30}],
        },
    }
    data = jev_judge.evaluate(state, questions)
    assert data["engine"]["external_model_called"] is False
    assert data["engine"]["mode"] == "offline-local"
    assert data["answers"]["docs_concise"]["noul"] >= 0.9
    assert data["answers"]["docs_bloated"]["noul"] <= 0.2
    rules = [
        {"id": "keep", "when": {"docs_concise": {"gte": 0.5}}, "action": "keep_docs_concise"},
        {"id": "trim", "when": {"docs_bloated": {"gte": 0.5}}, "action": "trim_docs"},
    ]
    matched = jev_judge.apply_policy(data["answers"], rules)
    assert [m["action"] for m in matched] == ["keep_docs_concise"]


def test_score_and_choice_checks():
    state = {"arch": {"summary_only": True, "cards": 0}, "gap": "auth_off"}
    questions = {
        "clarity": {
            "type": "score",
            "instructions": "How clear is the architecture page?",
            "criteria": ["Cluttered", "Mostly clear", "Clear and concise"],
            "checks": [
                {"level": 2, "checks": [{"path": "arch.summary_only", "op": "truthy"}, {"path": "arch.cards", "op": "lte", "value": 0}]},
                {"level": 1, "checks": [{"path": "arch.summary_only", "op": "truthy"}]},
            ],
        },
        "next": {
            "type": "choice",
            "instructions": "Most important next improvement?",
            "choices": ["security_and_auth", "docs", "ui"],
            "checks": [{"choice": "security_and_auth", "checks": [{"path": "gap", "op": "eq", "value": "auth_off"}]}],
        },
    }
    data = jev_judge.evaluate(state, questions)
    assert data["answers"]["clarity"]["score"] == 2
    assert len(data["answers"]["clarity"]["probabilities"]) == 3
    assert data["answers"]["next"]["choice"] == "security_and_auth"
    assert data["answers"]["next"]["probabilities"]["security_and_auth"] > 0.8


def test_lexical_fallback_returns_typed_probabilities():
    state = {"text": "文档已经精简为五篇核心文档，历史文档归档，架构页只保留概括说明。"}
    questions = {
        "concise": {"type": "noul", "instructions": "文档是否精简并且概括？"},
        "quality": {
            "type": "score",
            "instructions": "文档质量如何？",
            "criteria": ["杂乱冗长", "基本清楚", "精简概括"],
        },
        "topic": {
            "type": "choice",
            "instructions": "主要主题是什么？",
            "choices": ["文档架构", "支付交易", "硬件维修"],
        },
    }
    data = jev_judge.evaluate(state, questions)
    assert 0.0 <= data["answers"]["concise"]["noul"] <= 1.0
    assert data["answers"]["quality"]["score"] in (0, 1, 2)
    assert abs(sum(data["answers"]["quality"]["probabilities"]) - 1.0) < 0.01
    assert data["answers"]["topic"]["choice"] in ("文档架构", "支付交易", "硬件维修")
    assert data["trace"]["question_count"] == 3


def test_validation_errors():
    with pytest.raises(ValueError):
        jev_judge.evaluate({}, {})
    with pytest.raises(ValueError):
        jev_judge.evaluate({}, {"q": {"type": "box", "instructions": "where?"}})
    with pytest.raises(ValueError):
        jev_judge.evaluate({}, {"q": {"type": "score", "instructions": "x", "criteria": ["only one"]}})
    with pytest.raises(ValueError):
        jev_judge.evaluate({}, {"q": {"type": "choice", "instructions": "x", "choices": ["only one"]}})
    with pytest.raises(ValueError):
        jev_judge.evaluate({}, {"q": {"type": "noul", "instructions": "  "}})


def test_judge_api_and_manifest():
    with TestClient(app) as c:
        m = c.get("/api/engine/manifest").json()
        assert any(e["path"] == "/api/engine/judge" for e in m["endpoints"])
        assert m["structured_judgment"]["mode"] == "offline-local"
        jm = c.get("/api/engine/judge/manifest")
        assert jm.status_code == 200, jm.text
        body = jm.json()
        assert body["mode"] == "offline-local"
        assert "noul" in body["primitives"] and "score" in body["primitives"] and "choice" in body["primitives"]
        payload = {
            "state": {"ok": True},
            "questions": {"passed": {"type": "noul", "instructions": "Does the check pass?", "checks": [{"path": "ok", "op": "truthy"}]}},
        }
        r = c.post("/api/engine/judge", json=payload)
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["answers"]["passed"]["noul"] >= 0.9
        assert data["engine"]["mode"] == "offline-local"
        bad = c.post("/api/engine/judge", json={"state": {}, "questions": {"q": {"type": "nope", "instructions": "x"}}})
        assert bad.status_code == 400
