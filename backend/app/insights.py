"""Result post-processing: formatting, grounded insights, chart inference, follow-ups."""
from __future__ import annotations

from typing import Any

from .pack import PackConfig


def fmt_value(v: Any, fmt: str = "number", unit: str = "") -> str:
    if v is None:
        return "—"
    try:
        num = float(v)
    except (TypeError, ValueError):
        return str(v)
    if fmt == "percent":
        return f"{num:,.2f}%"
    if fmt == "integer":
        s = f"{int(round(num)):,}"
        return f"{s} {unit}".strip()
    if fmt == "km":
        if abs(num) >= 10000:
            return f"{num / 10000:,.1f} 万{unit or '公里'}"
        return f"{num:,.1f} {unit or '公里'}".strip()
    if fmt == "decimal":
        s = f"{num:,.2f}"
        return f"{s} {unit}".strip()
    s = f"{num:,.2f}".rstrip("0").rstrip(".") if abs(num) < 1e12 else f"{num:,.0f}"
    return f"{s} {unit}".strip()


def _metric_meta(pack: PackConfig, plan: dict) -> list[dict]:
    out = []
    for name in plan.get("metrics") or []:
        m = pack.metric(name)
        if m:
            out.append(m)
    return out


def add_share_column(columns: list[str], rows: list[list], metric_names: list[str]) -> tuple[list[str], list[list]]:
    if not columns or not rows or not metric_names:
        return columns, rows
    try:
        idx = columns.index(metric_names[0])
    except ValueError:
        return columns, rows
    values = []
    for r in rows:
        try:
            values.append(float(r[idx]))
        except (TypeError, ValueError):
            return columns, rows
    total = sum(values)
    if total == 0:
        return columns, rows
    new_cols = list(columns)
    new_cols.insert(idx + 1, "占比(%)")
    new_rows = []
    for r, v in zip(rows, values):
        nr = list(r)
        nr.insert(idx + 1, round(v / total * 100, 2))
        new_rows.append(nr)
    return new_cols, new_rows


def infer_chart(plan: dict, columns: list[str], rows: list[list], result_type: str) -> dict:
    if result_type != "table" or not columns:
        return {}
    if plan.get("detail"):
        return {"type": "table"}
    metrics = plan.get("metrics") or []
    if not rows:
        return {"type": "table"}
    if len(rows) == 1 and not plan.get("granularity"):
        return {"type": "kpi", "x": columns[0], "y": [c for c in columns if c in metrics] or columns[1:] or columns[:1]}
    x = columns[0]
    y = [c for c in columns[1:] if c in metrics or c not in ("占比(%)",)]
    if not y:
        y = columns[1:2]
    if plan.get("granularity"):
        return {"type": "line", "x": x, "y": y}
    if plan.get("share") and len(rows) <= 8:
        return {"type": "pie", "x": x, "y": y[:1]}
    horizontal = len(rows) > 8 or any(isinstance(r[0], str) and len(str(r[0])) > 8 for r in rows)
    return {"type": "bar", "x": x, "y": y, "horizontal": horizontal}


def build_insight(
    pack: PackConfig,
    plan: dict,
    columns: list[str],
    rows: list[list],
    *,
    comparison: dict | None = None,
) -> str:
    if plan.get("detail"):
        if not rows:
            return "没有查询到符合条件的明细记录，可以尝试放宽时间范围或减少筛选条件。"
        return f"共返回 {len(rows)} 条明细记录（按时间倒序展示，最多 20 条）。可点击「查看 SQL」核对口径，或导出 CSV 进一步分析。"
    metrics = _metric_meta(pack, plan)
    if not metrics:
        return ""
    m0 = metrics[0]
    m0_name = m0["name"]
    time_label = (plan.get("time") or {}).get("label", "")
    filters = [f.get("label", "") for f in plan.get("filters") or []]
    scope = "、".join([x for x in [time_label, *filters] if x]) or "全部时间"

    if not rows:
        return f"{scope} 条件下没有查询到数据，可以尝试放宽时间范围或减少筛选条件。"

    if len(rows) == 1 and not plan.get("granularity"):
        parts = []
        for m in metrics:
            if m["name"] in columns:
                v = rows[0][columns.index(m["name"])]
                parts.append(f"{m['name']}为 {fmt_value(v, m.get('format', 'number'), m.get('unit', ''))}")
        text = f"{scope}，{'，'.join(parts)}。"
        if comparison and comparison.get("change_pct") is not None:
            ch = comparison["change_pct"]
            direction = "增长" if ch > 0 else ("下降" if ch < 0 else "持平")
            if ch == 0:
                text += f"与{comparison['prev_label']}相比持平。"
            else:
                text += f"与{comparison['prev_label']}相比{direction} {abs(ch):.1f}%。"
        return text

    if plan.get("granularity"):
        x_idx = 0
        y_idx = columns.index(m0_name) if m0_name in columns else 1
        series = [(str(r[x_idx]), r[y_idx]) for r in rows if isinstance(r[y_idx], (int, float))]
        if len(series) < 2:
            return f"{scope}，{m0_name}为 {fmt_value(series[0][1] if series else None, m0.get('format'), m0.get('unit'))}。"
        first_x, first_v = series[0]
        last_x, last_v = series[-1]
        peak_x, peak_v = max(series, key=lambda t: t[1])
        low_x, low_v = min(series, key=lambda t: t[1])
        fmt = lambda v: fmt_value(v, m0.get("format", "number"), m0.get("unit", ""))
        change = ((last_v - first_v) / first_v * 100) if first_v else None
        trend_word = "下降" if last_v < first_v else ("上升" if last_v > first_v else "持平")
        text = f"{scope}，{m0_name}从 {first_x} 的 {fmt(first_v)}变为 {last_x} 的 {fmt(last_v)}"
        if change is not None and first_v:
            text += f"（{trend_word} {abs(change):.1f}%）"
        text += f"；峰值出现在 {peak_x}（{fmt(peak_v)}），低点在 {low_x}（{fmt(low_v)}）"
        prev_v = series[-2][1]
        if prev_v:
            mom = (last_v - prev_v) / prev_v * 100
            text += f"；{last_x} 环比{'下降' if mom < 0 else '上升'} {abs(mom):.1f}%"
        text += "。"
        return text

    # grouped result
    x_idx = 0
    y_idx = columns.index(m0_name) if m0_name in columns else 1
    fmt = lambda v: fmt_value(v, m0.get("format", "number"), m0.get("unit", ""))
    valid = [r for r in rows if isinstance(r[y_idx], (int, float))]
    if not valid:
        return f"{scope}，已返回 {len(rows)} 行结果。"
    additive = m0.get("format", "number") in ("integer", "number", "km")
    total = sum(float(r[y_idx]) for r in valid)
    ordered = sorted(valid, key=lambda r: float(r[y_idx]), reverse=True)
    top = ordered[0]
    bottom = ordered[-1]
    top_share = (float(top[y_idx]) / total * 100) if total else 0
    top3_share = (sum(float(r[y_idx]) for r in ordered[:3]) / total * 100) if total else 0
    dim_name = columns[x_idx]
    if plan.get("share") and additive:
        text = f"{scope}，按{dim_name}看，{top[x_idx]}的{m0_name}最高（{fmt(top[y_idx])}，占 {top_share:.1f}%），前 3 项合计占 {top3_share:.1f}%。"
    elif plan.get("order") == "asc" and plan.get("top_n"):
        text = f"{scope}，{m0_name}最低的是{top[x_idx]}（{fmt(top[y_idx])}），其次是{ordered[1][x_idx] if len(ordered) > 1 else '—'}；最高的是{bottom[x_idx]}（{fmt(bottom[y_idx])}）。"
    else:
        second = f"，其次是{ordered[1][x_idx]}（{fmt(ordered[1][y_idx])}）" if len(ordered) > 1 else ""
        if len(ordered) > 2:
            tail = f"；最低的是{bottom[x_idx]}（{fmt(bottom[y_idx])}）"
        else:
            tail = ""
        share_text = f"，占 {top_share:.1f}%" if additive else ""
        text = f"{scope}，按{dim_name}看，{top[x_idx]}的{m0_name}最高（{fmt(top[y_idx])}{share_text}）{second}{tail}。"
    if len(metrics) > 1:
        m1 = metrics[1]
        if m1["name"] in columns:
            i1 = columns.index(m1["name"])
            best1 = max(valid, key=lambda r: float(r[i1]) if isinstance(r[i1], (int, float)) else float("-inf"))
            text += f" 另外，{m1['name']}最高的是{best1[x_idx]}（{fmt_value(best1[i1], m1.get('format'), m1.get('unit'))}）。"
    return text


def suggest_followups(pack: PackConfig, plan: dict) -> list[str]:
    out: list[str] = []
    routing = pack.routing or {}
    metric = (plan.get("metrics") or [None])[0]
    time_label = (plan.get("time") or {}).get("label", "")
    dims = plan.get("dimensions") or []
    if not metric:
        metric = routing.get("default_metric") or (pack.metrics[0]["name"] if pack.metrics else None)
    if metric:
        if not plan.get("granularity"):
            out.append(f"按月看{time_label}{metric}趋势")
        preferred = ["报警类型", "品类", "渠道", "车辆类型", "企业类型", "片区", "城市", "门店类型"]
        candidates = [d["name"] for d in pack.dimensions if d["name"] not in dims and d.get("kind") != "entity"]
        candidates.sort(key=lambda n: preferred.index(n) if n in preferred else 99)
        if candidates:
            out.append(f"各{candidates[0]}的{metric}")
        entity_dim = next((d["name"] for d in pack.dimensions if d.get("kind") == "entity" and d["name"] not in dims), None)
        if entity_dim:
            out.append(f"{time_label}{metric}最高的5个{entity_dim}")
        if dims and not plan.get("share"):
            out.append(f"{time_label}各{dims[0]}的{metric}占比")
        if time_label.endswith("年") and not plan.get("granularity"):
            out.append(f"分析{time_label}{metric}变化原因")
    else:
        for e in (routing.get("home_examples") or [])[:3]:
            if e.get("q"):
                out.append(e["q"])
    seen: list[str] = []
    for s in out:
        if s and s not in seen:
            seen.append(s)
    return seen[:3]


def mask_rows(columns: list[str], rows: list[list], role: dict | None) -> tuple[list[list], list[str]]:
    if not role:
        return rows, []
    rules = role.get("col_rules") or []
    if not rules:
        return rows, []
    masked_cols: list[str] = []
    col_indexes: list[int] = []
    for rule in rules:
        if rule.get("action") != "mask":
            continue
        col = rule.get("column", "")
        for i, c in enumerate(columns):
            if c == col or (col == "plate_no" and ("车牌" in str(c) or "plate" in str(c).lower())):
                col_indexes.append(i)
                masked_cols.append(c)
    if not col_indexes:
        return rows, []
    new_rows = []
    for r in rows:
        nr = list(r)
        for i in col_indexes:
            v = nr[i]
            if isinstance(v, str) and len(v) >= 5:
                nr[i] = v[:3] + "****" + v[-2:]
            elif isinstance(v, str) and v:
                nr[i] = "****"
        new_rows.append(nr)
    return new_rows, masked_cols
