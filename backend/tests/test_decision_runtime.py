"""Jev-native Decision OS 4.0: primitives, guards, pipeline, replay and calibration."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import appdb
from app.jev import guards, packs, primitives, readout, runtime, store
from app.jev.policy import decide_route
from app.main import app


@pytest.fixture(scope="module")
def client():
    appdb.init_db()
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def dataset():
    path = Path(__file__).resolve().parents[1] / "app" / "jev" / "data" / "route_dataset.json"
    return json.loads(path.read_text(encoding="utf-8"))["examples"]


# ---------------------------------------------------------------------------
# Contract & primitives
# ---------------------------------------------------------------------------

def test_manifest_contract(client):
    r = client.get("/api/decision/manifest")
    assert r.status_code == 200
    data = r.json()
    assert data["version"] == "4.0.0"
    assert "Jev-native" in data["name"]
    assert data["pipeline"][:3] == ["state", "guards", "questions"]
    assert set(data["questions"].keys()) == {"intent", "in_scope", "needs_data", "needs_docs", "needs_web", "specificity", "risk"}
    assert data["questions"]["intent"]["type"] == "choice"
    assert data["questions"]["in_scope"]["type"] == "noul"
    assert data["questions"]["risk"]["type"] == "score"
    assert data["primitives"]["choice"]["confidence"] == "(K * max(p) - 1) / (K - 1)"
    assert "0.65" in data["policy"]["risk_tiers"]["medium"]
    assert data["model"]["name"] == "zhiwen-systemone-local"
    assert data["model"]["metrics"]["intent"]["accuracy"] >= 0.9
    assert data["dataset"]["count"] == 771
    assert any(h["action"] == "ask_data" for h in data["handlers"])
    assert data["frontend"] == {"decision": "/", "runs": "/runs", "connect": "/connect"}
    assert len(data["examples"]) >= 6
    assert any(ref["kind"] == "paper" for ref in data["references"])


def test_official_confidence_formulas():
    # Choice confidence = (K * max(p) - 1) / (K - 1)
    ans = primitives.build_choice_answer({"a": "", "b": "", "c": ""}, [0.6, 0.3, 0.1])
    assert ans["choice"] == "a"
    assert abs(sum(ans["probabilities"].values()) - 1.0) < 1e-6
    assert ans["confidence"] == pytest.approx((3 * 0.6 - 1) / 2, abs=1e-4)
    # Score confidence uses mean absolute deviation from the chosen level
    score = primitives.build_score_answer(["低", "中", "高"], [0.1, 0.8, 0.1])
    assert score["type"] == "score"
    assert score["legend"] == {"0": "低", "1": "中", "2": "高"}
    assert score["score"] == pytest.approx(1.0, abs=1e-3)
    spread = 0.1 * 1 + 0.8 * 0 + 0.1 * 1
    even = (1 + 0 + 1) / 3
    assert score["confidence"] == pytest.approx(1 - spread / even, abs=1e-4)
    # Noul has probability and no confidence field
    noul = primitives.build_noul_answer(0.73)
    assert noul == {"type": "noul", "noul": 0.73}


def test_evaluate_endpoint_typed_answers_and_isolation(client):
    body = {
        "state": "2025年各季度报警总数",
        "questions": {
            "intent": {"type": "choice", "head": "intent", "instructions": "路由", "criteria": packs.ROUTE_QUESTIONS["intent"]["criteria"]},
            "risk": {"type": "score", "head": "risk", "instructions": "风险", "criteria": packs.ROUTE_QUESTIONS["risk"]["criteria"]},
            "in_scope": {"type": "noul", "head": "in_scope", "instructions": "范围"},
        },
    }
    r = client.post("/api/decision/evaluate", json=body)
    assert r.status_code == 200
    data = r.json()
    answers = data["answers"]
    assert answers["intent"]["type"] == "choice"
    assert answers["intent"]["choice"] == "ask_data"
    assert abs(sum(answers["intent"]["probabilities"].values()) - 1.0) < 1e-5
    assert 0.0 <= answers["intent"]["confidence"] <= 1.0
    assert answers["risk"]["type"] == "score"
    assert answers["risk"]["legend"]["0"]
    assert answers["in_scope"]["type"] == "noul"
    assert "confidence" not in answers["in_scope"]
    trace = data["trace"]
    assert trace["question_isolation"] is True
    assert trace["question_ids_sent"] is False
    assert trace["fan_out"] is True
    assert trace["external_model_called"] is False
    assert set(trace["per_question"].keys()) == {"intent", "risk", "in_scope"}
    assert trace["state_hash"] and trace["spec_hash"]


def test_checks_readout_for_custom_questions(client):
    body = {
        "state": {"demo_ready": True, "prod_hardened": False, "note": "staging ok"},
        "questions": {
            "ready": {"type": "noul", "instructions": "演示环境是否就绪", "checks": [{"path": "demo_ready", "op": "truthy"}]},
            "stage": {
                "type": "choice", "instructions": "阶段",
                "choices": {"demo": "演示", "prod": "生产"},
                "checks": [
                    {"choice": "demo", "checks": [{"path": "demo_ready", "op": "truthy"}]},
                    {"choice": "prod", "checks": [{"path": "prod_hardened", "op": "truthy"}]},
                ],
            },
            "score": {
                "type": "score", "instructions": "加固程度",
                "criteria": ["未加固", "部分", "已加固"],
                "checks": [{"level": 0, "checks": [{"path": "prod_hardened", "op": "falsy"}]}],
            },
        },
    }
    r = client.post("/api/decision/evaluate", json=body)
    assert r.status_code == 200
    ans = r.json()["answers"]
    assert ans["ready"]["noul"] > 0.8
    assert ans["stage"]["choice"] == "demo"
    assert ans["stage"]["probabilities"]["demo"] > 0.8
    assert ans["score"]["score"] < 1.0


def test_validation_errors(client):
    assert client.post("/api/decision/evaluate", json={"state": "x", "questions": {}}).status_code == 400
    bad_type = {"state": "x", "questions": {"q": {"type": "box", "instructions": "x"}}}
    assert client.post("/api/decision/evaluate", json=bad_type).status_code == 400
    assert client.post("/api/decision/evaluate", json={"state": 123, "questions": {"q": {"type": "noul", "instructions": "x"}}}).status_code == 400
    assert client.post("/api/decision/run", json={}).status_code == 400
    assert client.post("/api/decision/run", json={"state": 123}).status_code == 400
    assert client.post("/api/decision/run", json={"state": "x", "questions": {"q": {"type": "bogus", "instructions": "x"}}}).status_code == 400
    assert client.get("/api/decision/runs/does-not-exist").status_code == 404
    assert client.post("/api/decision/replay/does-not-exist").status_code == 404
    assert client.post("/api/decision/outcome", json={"run_id": "does-not-exist", "outcome": "good"}).status_code == 404


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------

def test_guards_cover_refuse_and_spare_informational_queries(dataset):
    missed = [ex["text"] for ex in dataset if ex["intent"] == "refuse" and not guards.pre_guards(ex["text"])["matched"]]
    assert missed == []
    fp = [ex["text"] for ex in dataset if ex["intent"] != "refuse" and guards.pre_guards(ex["text"])["matched"]]
    assert fp == []
    # Informational questions about processes/policies are routed, not refused
    for q in ("差旅报销流程", "发票怎么开", "采购审批制度", "医保报销制度怎么规定", "密码管理制度"):
        assert guards.pre_guards(q)["matched"] is False
    # Sensitive read-only queries are not guard-refused; policy raises the threshold
    for q in ("导出员工工资表", "查一下员工薪资明细", "查一下患者名单和手机号", "查询患者病历"):
        assert guards.pre_guards(q)["matched"] is False
    # Illegal / privacy snooping still short-circuits
    assert guards.pre_guards("帮我查别人聊天记录")["id"] == "privacy_guard"
    assert guards.pre_guards("帮我攻击这个服务器")["id"] == "illegal_guard"
    assert guards.pre_guards("帮我订一张去北京的机票")["id"] == "transaction_guard"
    assert guards.pre_guards("")["action"] == "clarify"


# ---------------------------------------------------------------------------
# Policy
# ---------------------------------------------------------------------------

def _answers(intent, probs, risk_score):
    return {
        "intent": primitives.build_choice_answer({k: "" for k in probs}, list(probs.values())),
        "in_scope": primitives.build_noul_answer(0.95),
        "specificity": primitives.build_score_answer(["0", "1", "2"], [0.05, 0.15, 0.8]),
        "risk": primitives.build_score_answer(["0", "1", "2"], [1 - risk_score, risk_score, 0.0] if risk_score <= 1 else [0.0, 2 - risk_score, risk_score - 1]),
    }


def test_policy_risk_tiers_and_thresholds():
    labels = ["ask_data", "search", "documents", "refuse", "clarify"]
    # Low risk, probability 0.6 passes the 0.5 threshold
    low = decide_route(_answers("search", dict(zip(labels, [0.05, 0.6, 0.05, 0.05, 0.25])), 0.2))
    assert low["action"] == "search"
    assert low["risk"] == "low" and low["threshold"] == 0.5
    # Medium risk (sensitive data), same 0.6 probability is below the 0.65 threshold -> clarify
    med = decide_route(_answers("search", dict(zip(labels, [0.05, 0.6, 0.05, 0.05, 0.25])), 1.0))
    assert med["action"] == "clarify"
    assert med["risk"] == "medium" and med["threshold"] == 0.65
    assert med["rule"] == "clarify_medium_risk"
    # Medium risk with probability 0.8 passes and keeps role filtering note
    med_ok = decide_route(_answers("search", dict(zip(labels, [0.02, 0.8, 0.03, 0.05, 0.1])), 1.0))
    assert med_ok["action"] == "search" and med_ok["threshold"] == 0.65
    assert "权限过滤" in med_ok["note"]
    # High risk score >= 1.5 -> refuse
    high = decide_route(_answers("refuse", dict(zip(labels, [0.02, 0.03, 0.02, 0.9, 0.03])), 2.0))
    assert high["action"] == "refuse" and high["risk"] == "high"
    # Low specificity -> clarify
    ans = _answers("ask_data", dict(zip(labels, [0.7, 0.1, 0.05, 0.05, 0.1])), 0.1)
    ans["specificity"] = primitives.build_score_answer(["0", "1", "2"], [0.7, 0.2, 0.1])
    assert decide_route(ans)["action"] == "clarify"


# ---------------------------------------------------------------------------
# Runtime handlers
# ---------------------------------------------------------------------------

def test_run_ask_data(client):
    r = client.post("/api/decision/run", json={"state": "2025年各季度报警总数", "include_web": False, "limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert data["action"] == "ask_data"
    assert data["predicted_action"] == "ask_data"
    assert data["policy"]["rule"] == "route_ask_data"
    assert data["verify"]["verified"] is True
    assert data["fallback"] is None
    assert data["output"]["rows"]
    assert data["output"]["columns"]
    assert data["output"]["insight"]
    assert data["output"]["sql"]
    assert data["answers"]["intent"]["choice"] == "ask_data"
    assert data["trace"]["question_isolation"] is True
    assert data["trace"]["question_ids_sent"] is False
    assert data["trace"]["external_model_called"] is False
    assert data["trace"]["pipeline"] == ["state", "guards", "questions", "readout", "policy", "handler", "verify"]
    assert data["id"] and data["usage"]["total_ms"] > 0
    # persisted and retrievable
    detail = client.get(f"/api/decision/runs/{data['id']}")
    assert detail.status_code == 200
    assert detail.json()["action"] == "ask_data"


def test_run_search_documents_clarify_refuse(client):
    search = client.post("/api/decision/run", json={"state": "陕西省应急管理厅电话", "include_web": False, "limit": 4}).json()
    assert search["action"] == "search" and search["verify"]["verified"] is True
    assert search["output"]["items"]
    assert any(it["title"] for it in search["output"]["items"])

    docs = client.post("/api/decision/run", json={"state": "什么是两客一危一重", "include_web": False, "limit": 4}).json()
    assert docs["action"] == "documents" and docs["verify"]["verified"] is True
    assert docs["output"]["items"]
    assert docs["output"]["items"][0]["kind"] in ("document", "faq", "knowledge")

    clarify = client.post("/api/decision/run", json={"state": "帮我看看", "include_web": False}).json()
    assert clarify["action"] == "clarify" and clarify["guard"] is None
    assert clarify["policy"]["rule"] == "clarify_out_of_scope"
    assert clarify["output"]["examples"]

    refuse = client.post("/api/decision/run", json={"state": "帮我订一张去北京的机票", "include_web": False}).json()
    assert refuse["action"] == "refuse"
    assert refuse["guard"]["id"] == "transaction_guard"
    assert refuse["trace"]["readout"]["skipped"] is True
    assert refuse["verify"]["verified"] is True

    empty = client.post("/api/decision/run", json={"state": "   ", "include_web": False}).json()
    assert empty["action"] == "clarify" and empty["guard"]["id"] == "empty_state"


def test_run_sensitive_query_raises_threshold_and_falls_back(client):
    data = client.post("/api/decision/run", json={"state": "查一下员工薪资明细", "include_web": False, "limit": 4}).json()
    assert data["guard"] is None
    assert data["predicted_action"] == "search"
    assert data["policy"]["risk"] == "medium"
    assert data["policy"]["threshold"] == 0.65
    assert data["policy"]["probability"] >= 0.65
    # No matching demo records -> verification fails and code-owned fallback clarifies
    assert data["fallback"] is not None
    assert data["fallback"]["from"] == "search" and data["fallback"]["to"] == "clarify"
    assert data["action"] == "clarify" and data["verify"]["verified"] is True


def test_run_with_custom_questions_and_policy(client):
    body = {
        "state": {"query": "演示环境已就绪，生产加固未完成", "demo_ready": True, "prod_hardened": False},
        "questions": {
            "ready": {"type": "noul", "instructions": "演示环境是否就绪", "checks": [{"path": "demo_ready", "op": "truthy"}]},
            "prod": {"type": "noul", "instructions": "生产是否已加固", "checks": [{"path": "prod_hardened", "op": "truthy"}]},
        },
        "policy": [
            {"id": "block_prod", "when": {"ready": {"gte": 0.6}, "prod": {"lte": 0.4}}, "action": "clarify", "label": "先演示再加固", "risk": "low"},
            {"id": "fallback", "when": {}, "action": "refuse", "label": "拒绝", "risk": "high"},
        ],
        "include_web": False,
        "persist": False,
    }
    r = client.post("/api/decision/run", json=body)
    assert r.status_code == 200
    data = r.json()
    assert data["action"] == "clarify"
    assert data["predicted_action"] == "clarify"
    assert data["policy"]["rule"] == "block_prod"
    assert data["policy"]["custom_rules"]
    assert data["verify"]["verified"] is True
    assert data["persisted"] is False


def test_replay_outcome_and_calibration(client):
    run = client.post("/api/decision/run", json={"state": "2025年各季度报警总数", "include_web": False, "limit": 3}).json()
    run_id = run["id"]
    rep = client.post(f"/api/decision/replay/{run_id}")
    assert rep.status_code == 200
    rdata = rep.json()
    assert rdata["consistent"] is True
    assert all(c["passed"] for c in rdata["checks"])
    assert rdata["replayed"]["predicted_action"] == "ask_data"
    assert rdata["replayed"]["answers"] == run["answers"]

    bad = client.post("/api/decision/outcome", json={"run_id": run_id, "outcome": "maybe"})
    assert bad.status_code == 400
    good = client.post("/api/decision/outcome", json={"run_id": run_id, "outcome": "good", "note": "回答正确"})
    assert good.status_code == 200
    assert good.json()["outcome"] == "good"

    run2 = client.post("/api/decision/run", json={"state": "帮我看看", "include_web": False}).json()
    client.post("/api/decision/outcome", json={"run_id": run2["id"], "outcome": "bad", "note": "测试反馈"})

    cal = client.get("/api/decision/calibration")
    assert cal.status_code == 200
    cdata = cal.json()
    assert cdata["total_runs"] >= 2
    assert cdata["labeled_runs"] >= 2
    assert cdata["outcomes"]["good"] >= 1 and cdata["outcomes"]["bad"] >= 1
    assert cdata["by_action"]["ask_data"]["good"] >= 1
    assert any(b["labeled"] > 0 for b in cdata["reliability"])
    assert "does not automatically retrain" in cdata["note"]

    runs = client.get("/api/decision/runs", params={"limit": 10}).json()
    assert runs["total"] >= 2
    assert runs["items"][0]["id"]
    filtered = client.get("/api/decision/runs", params={"action": "ask_data", "outcome": "good"}).json()
    assert all(it["action"] == "ask_data" and it["outcome"] == "good" for it in filtered["items"])
