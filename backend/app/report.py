"""Markdown report export for messages and sessions (host-system friendly)."""
from __future__ import annotations

from typing import Any

from . import appdb


def _md_table(columns: list[str], rows: list[list[Any]], limit: int = 50) -> str:
    if not columns:
        return ""
    lines = ["| " + " | ".join(str(c).replace("|", "\\|") for c in columns) + " |",
             "| " + " | ".join("---" for _ in columns) + " |"]
    for r in rows[:limit]:
        cells = []
        for v in r:
            text = "—" if v is None else str(v)
            cells.append(text.replace("|", "\\|").replace("\n", " "))
        lines.append("| " + " | ".join(cells) + " |")
    if len(rows) > limit:
        lines.append(f"\n> 仅展示前 {limit} 行，共 {len(rows)} 行。")
    return "\n".join(lines)


def message_to_markdown(msg: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# 智问问数报告 · {msg.get('question', '')}")
    lines.append("")
    lines.append(f"- 生成时间：{appdb.now_iso()}")
    lines.append(f"- 路径：`{msg.get('path', '')}` · 引擎：`{msg.get('engine', '')}` · 状态：`{msg.get('status', '')}`")
    if msg.get("role_id"):
        lines.append(f"- 角色：`{msg.get('role_id')}`")
    if msg.get("confidence") is not None:
        lines.append(f"- 置信度：{msg.get('confidence')}")
    lines.append("")
    if msg.get("insight"):
        lines.append("## 结论")
        lines.append("")
        lines.append(str(msg["insight"]))
        lines.append("")
    columns = msg.get("columns") or []
    rows = msg.get("rows") or []
    if columns:
        lines.append("## 数据")
        lines.append("")
        lines.append(_md_table(columns, rows))
        lines.append("")
    if msg.get("sql"):
        lines.append("## SQL")
        lines.append("")
        lines.append("```sql")
        lines.append(str(msg["sql"]))
        lines.append("```")
        lines.append("")
    trace = msg.get("trace") or {}
    if trace:
        lines.append("## 溯源")
        lines.append("")
        lines.append(f"- 决策：`{trace.get('decision', '')}` · 选中：`{trace.get('chosen', '')}`")
        if trace.get("role"):
            lines.append(f"- 角色：{trace['role'].get('name', '')}（{trace['role'].get('id', '')}）")
        if trace.get("masked_columns"):
            lines.append(f"- 列级脱敏：{'、'.join(trace['masked_columns'])}")
        if trace.get("repair_note"):
            lines.append(f"- SQL 自修复：{trace['repair_note']}")
        if trace.get("llm_fallback"):
            lines.append(f"- 回退：{trace['llm_fallback']}")
        if trace.get("transaction"):
            lines.append(f"- 交易边界：识别到「{trace['transaction'].get('matched', '')}」")
        for c in trace.get("candidates") or []:
            lines.append(f"- 候选 `{c.get('path')}`：{c.get('reason', '')}（{c.get('score')}）")
        lines.append("")
    followups = msg.get("followups") or []
    if followups:
        lines.append("## 继续追问")
        lines.append("")
        for f in followups:
            lines.append(f"- {f}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def session_to_markdown(session: dict[str, Any], messages: list[dict[str, Any]]) -> str:
    lines = [f"# 智问会话报告 · {session.get('title', '')}", "", f"- 会话 ID：`{session.get('id', '')}`", f"- 消息数：{len(messages)}", ""]
    for i, msg in enumerate(messages, 1):
        lines.append(f"## {i}. {msg.get('question', '')}")
        lines.append("")
        lines.append(f"- 路径：`{msg.get('path', '')}` · 状态：`{msg.get('status', '')}`")
        if msg.get("insight"):
            lines.append("")
            lines.append(str(msg["insight"]))
        if msg.get("columns"):
            lines.append("")
            lines.append(_md_table(msg.get("columns") or [], msg.get("rows") or [], limit=20))
        if msg.get("sql"):
            lines.append("")
            lines.append("```sql")
            lines.append(str(msg["sql"]))
            lines.append("```")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
