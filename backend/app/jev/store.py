# -*- coding: utf-8 -*-
"""Persistence, replay records and outcome calibration for decision runs."""
from __future__ import annotations

import json
import uuid
from typing import Any

from .. import appdb, tenant as tenant_mod

OUTCOMES = ("good", "partial", "bad", "unknown")


def _loads(value: Any, default: Any) -> Any:
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value) if value else default
    except Exception:
        return default


def _tenant(tenant_id: str | None) -> str:
    return tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())


def _row_to_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    for key, default in (
        ("state_json", {}), ("questions_json", {}), ("answers_json", {}),
        ("policy_json", {}), ("handler_json", {}), ("verify_json", {}), ("trace_json", {}),
    ):
        d[key.removesuffix("_json")] = _loads(d.pop(key, None), default)
    return d


def save_run(record: dict[str, Any], *, tenant_id: str | None = None) -> str:
    run_id = str(record.get("id") or uuid.uuid4().hex[:16])
    now = appdb.now_iso()
    tid = _tenant(tenant_id or record.get("tenant_id"))
    with appdb.db() as conn:
        conn.execute(
            """INSERT OR REPLACE INTO decision_runs(
                id, created_at, tenant_id, query, state_json, questions_json, answers_json,
                policy_json, action, predicted_action, decision_confidence, handler_json,
                verify_json, trace_json, latency_ms, model_version, outcome, outcome_note, outcome_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                run_id, record.get("created_at") or now, tid, str(record.get("query") or ""),
                json.dumps(record.get("state") or {}, ensure_ascii=False, default=str),
                json.dumps(record.get("questions") or {}, ensure_ascii=False, default=str),
                json.dumps(record.get("answers") or {}, ensure_ascii=False, default=str),
                json.dumps(record.get("policy") or {}, ensure_ascii=False, default=str),
                str(record.get("action") or ""),
                str(record.get("predicted_action") or ""),
                float(record.get("decision_confidence") or 0.0),
                json.dumps(record.get("handler") or {}, ensure_ascii=False, default=str),
                json.dumps(record.get("verify") or {}, ensure_ascii=False, default=str),
                json.dumps(record.get("trace") or {}, ensure_ascii=False, default=str),
                float(record.get("latency_ms") or 0.0),
                str(record.get("model_version") or ""),
                str(record.get("outcome") or ""),
                str(record.get("outcome_note") or ""),
                str(record.get("outcome_at") or ""),
            ),
        )
    return run_id


def get_run(run_id: str, *, tenant_id: str | None = None) -> dict[str, Any] | None:
    with appdb.db() as conn:
        row = conn.execute(
            "SELECT * FROM decision_runs WHERE id = ? AND tenant_id = ?",
            (str(run_id), _tenant(tenant_id)),
        ).fetchone()
    return _row_to_dict(row) if row else None


def list_runs(*, tenant_id: str | None = None, limit: int = 20, action: str | None = None, outcome: str | None = None) -> dict[str, Any]:
    limit = max(1, min(int(limit or 20), 100))
    where = ["tenant_id = ?"]
    params: list[Any] = [_tenant(tenant_id)]
    if action:
        where.append("action = ?")
        params.append(action)
    if outcome:
        where.append("outcome = ?")
        params.append(outcome)
    sql = "SELECT * FROM decision_runs WHERE " + " AND ".join(where) + " ORDER BY created_at DESC, rowid DESC LIMIT ?"
    params.append(limit)
    with appdb.db() as conn:
        rows = conn.execute(sql, params).fetchall()
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM decision_runs WHERE tenant_id = ?", (_tenant(tenant_id),)
        ).fetchone()["n"]
    items = []
    for row in rows:
        d = _row_to_dict(row)
        items.append({
            "id": d["id"], "created_at": d["created_at"], "query": d["query"],
            "action": d["action"], "predicted_action": d["predicted_action"],
            "decision_confidence": d["decision_confidence"],
            "verified": bool((d.get("verify") or {}).get("verified")),
            "outcome": d.get("outcome") or "", "outcome_note": d.get("outcome_note") or "",
            "latency_ms": d.get("latency_ms"), "model_version": d.get("model_version"),
            "policy_rule": (d.get("policy") or {}).get("rule"),
            "handler_status": (d.get("handler") or {}).get("status"),
        })
    return {"total": int(total), "items": items}


def set_outcome(run_id: str, outcome: str, note: str = "", *, tenant_id: str | None = None) -> dict[str, Any]:
    value = str(outcome or "").strip().lower()
    if value not in OUTCOMES:
        raise ValueError(f"outcome 必须是 {' / '.join(OUTCOMES)} 之一")
    now = appdb.now_iso()
    with appdb.db() as conn:
        cur = conn.execute(
            "UPDATE decision_runs SET outcome = ?, outcome_note = ?, outcome_at = ? WHERE id = ? AND tenant_id = ?",
            (value, str(note or "")[:500], now, str(run_id), _tenant(tenant_id)),
        )
        if cur.rowcount == 0:
            raise ValueError(f"run 不存在: {run_id}")
    run = get_run(run_id, tenant_id=tenant_id)
    return {"run_id": run_id, "outcome": value, "outcome_note": str(note or ""), "outcome_at": now, "run": run}


def calibration(*, tenant_id: str | None = None) -> dict[str, Any]:
    tid = _tenant(tenant_id)
    with appdb.db() as conn:
        rows = conn.execute("SELECT * FROM decision_runs WHERE tenant_id = ?", (tid,)).fetchall()
    runs = [_row_to_dict(r) for r in rows]
    outcomes = {k: 0 for k in OUTCOMES}
    by_action: dict[str, dict[str, Any]] = {}
    bins = [{"lo": 0.0, "hi": 0.5}, {"lo": 0.5, "hi": 0.6}, {"lo": 0.6, "hi": 0.7},
            {"lo": 0.7, "hi": 0.8}, {"lo": 0.8, "hi": 0.9}, {"lo": 0.9, "hi": 1.0001}]
    for b in bins:
        b.update({"n": 0, "labeled": 0, "good": 0, "conf_sum": 0.0, "good_rate": None, "mean_confidence": None})
    for r in runs:
        action = r.get("action") or "unknown"
        entry = by_action.setdefault(action, {"runs": 0, "labeled": 0, "good": 0, "partial": 0, "bad": 0, "conf_sum": 0.0, "good_rate": None, "mean_confidence": None})
        entry["runs"] += 1
        conf = float(r.get("decision_confidence") or 0.0)
        entry["conf_sum"] += conf
        oc = (r.get("outcome") or "").strip().lower()
        if oc in outcomes:
            outcomes[oc] += 1
        if oc in ("good", "partial", "bad"):
            entry["labeled"] += 1
            entry[oc] += 1
        for b in bins:
            if b["lo"] <= conf < b["hi"]:
                b["n"] += 1
                b["conf_sum"] += conf
                if oc in ("good", "partial", "bad"):
                    b["labeled"] += 1
                    if oc == "good":
                        b["good"] += 1
                break
    labeled = outcomes["good"] + outcomes["partial"] + outcomes["bad"]
    for entry in by_action.values():
        entry["mean_confidence"] = round(entry.pop("conf_sum") / entry["runs"], 4) if entry["runs"] else None
        entry["good_rate"] = round(entry["good"] / entry["labeled"], 4) if entry["labeled"] else None
    reliability = []
    for b in bins:
        labeled_b = b.pop("labeled")
        good_b = b.pop("good")
        conf_sum = b.pop("conf_sum")
        b["labeled"] = labeled_b
        b["good"] = good_b
        b["mean_confidence"] = round(conf_sum / b["n"], 4) if b["n"] else None
        b["good_rate"] = round(good_b / labeled_b, 4) if labeled_b else None
        reliability.append(b)
    return {
        "tenant_id": tid,
        "total_runs": len(runs),
        "labeled_runs": labeled,
        "outcomes": outcomes,
        "good_rate": round(outcomes["good"] / labeled, 4) if labeled else None,
        "accept_rate": round((outcomes["good"] + 0.5 * outcomes["partial"]) / labeled, 4) if labeled else None,
        "by_action": by_action,
        "reliability": reliability,
        "note": "Outcome feedback is observational and shown for calibration review; it does not automatically retrain the readout.",
    }
