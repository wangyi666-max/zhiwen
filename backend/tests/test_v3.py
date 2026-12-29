# -*- coding: utf-8 -*-
"""ZhiWen 3.0 · 问 → 判 → 办 contract tests."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_v3_manifest_and_pillars(client):
    r = client.get("/api/v3/manifest")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["version"] == "3.0.0"
    assert data["tagline"] == "问 → 判 → 办"
    assert [p["label"] for p in data["pillars"]] == ["问", "判", "办"]
    assert len(data["presets"]) == 4
    endpoints = {e["path"] for e in data["endpoints"]}
    assert {"/api/v3/manifest", "/api/v3/judge", "/api/v3/decide", "/api/engine/decide"} <= endpoints
    assert data["judge"]["mode"] == "offline-local"
    health = client.get("/api/health").json()
    assert health["version"] == "3.0.0"
    assert health["pillars"] == ["问", "判", "办"]


def test_v3_project_review_preset(client):
    r = client.post("/api/v3/judge", json={"preset_id": "project_review"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["pillar"] == "判"
    assert data["engine"]["external_model_called"] is False
    answers = data["answers"]
    assert answers["docs_concise"]["noul"] >= 0.9
    assert answers["architecture_clarity"]["score"] == 2
    assert answers["delivery_ready"]["noul"] >= 0.9
    assert answers["next_improvement"]["choice"] == "security_and_auth"
    actions = [m["action"] for m in data["policy"]]
    assert actions == ["keep_docs_concise", "ship_v3", "enable_auth_https"]
    assert data["decision"]["actions"] == actions
    assert data["decision"]["verdict"] == "保持精简"
    assert "生产部署开启登录" in data["decision"]["summary"]


def test_v3_presets_policy(client):
    proposal = client.post("/api/v3/judge", json={"preset_id": "proposal_review"}).json()
    assert proposal["answers"]["risk_ready"]["noul"] <= 0.2
    assert proposal["answers"]["quality"]["score"] == 1
    assert [m["action"] for m in proposal["policy"]] == ["revise_proposal", "conditional_pass"]

    risk = client.post("/api/v3/judge", json={"preset_id": "risk_triage"}).json()
    assert risk["answers"]["severity"]["score"] == 1
    assert risk["answers"]["owner"]["choice"] == "安全合规"
    assert [m["action"] for m in risk["policy"]] == ["assign_security_owner"]

    launch = client.post("/api/v3/judge", json={"preset_id": "launch_check"}).json()
    assert launch["answers"]["ready"]["noul"] >= 0.9
    assert launch["answers"]["production_hardened"]["noul"] <= 0.2
    assert launch["answers"]["launch_level"]["score"] == 1
    assert launch["answers"]["blocker"]["choice"] == "生产安全（登录 / HTTPS）"
    assert [m["action"] for m in launch["policy"]] == ["publish_demo", "block_production"]


def test_v3_custom_judgment_and_policy(client):
    payload = {
        "state": {"ok": True, "level": 1},
        "questions": {
            "passed": {"type": "noul", "instructions": "Does it pass?", "checks": [{"path": "ok", "op": "truthy"}]},
            "grade": {"type": "score", "instructions": "Grade", "criteria": ["low", "mid", "high"],
                      "checks": [{"level": 2, "checks": [{"path": "level", "op": "eq", "value": 2}]},
                                 {"level": 1, "checks": [{"path": "level", "op": "eq", "value": 1}]}]},
            "route": {"type": "choice", "instructions": "Route", "choices": ["auto", "manual"],
                      "checks": [{"choice": "auto", "checks": [{"path": "ok", "op": "truthy"}]}]},
        },
        "policy": [
            {"id": "auto", "when": {"passed": {"gte": 0.5}, "grade": {"gte": 1}}, "action": "auto_approve", "label": "自动通过"},
            {"id": "manual", "when": {"route": {"eq": "manual"}}, "action": "manual_review", "label": "人工复核"},
        ],
    }
    r = client.post("/api/v3/judge", json=payload)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["answers"]["grade"]["score"] == 1
    assert [m["action"] for m in data["policy"]] == ["auto_approve"]
    assert data["decision"]["labels"] == ["自动通过"]


def test_v3_errors_and_decide_alias(client):
    bad = client.post("/api/v3/judge", json={"preset_id": "missing"})
    assert bad.status_code == 400
    empty = client.post("/api/v3/judge", json={})
    assert empty.status_code == 400
    r = client.post("/api/v3/decide", json={"query": "西安市第一医院", "role_id": "province", "limit": 5})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["pillar"] == "办"
    assert data["decision"] in ("search", "empty", "refuse")
    assert data["engine"]["version"] == "3.0.0"
    manifest = client.get("/api/engine/manifest").json()
    assert manifest["version"] == "3.0.0"
    assert manifest["structured_judgment"]["pillar"] == "判"
    assert manifest["structured_judgment"]["frontend"] == "/judge"
    assert any(e["path"] == "/api/v3/judge" for e in manifest["endpoints"])
