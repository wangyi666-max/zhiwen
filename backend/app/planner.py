"""Deterministic, configuration-driven natural-language planner.

The planner contains no business vocabulary of its own: metrics, dimensions,
values, synonyms, terms and time columns all come from the active PackConfig.
It turns a Chinese question into a structured QueryPlan and compiles that plan
into SQL. When no LLM is configured (or the LLM is unavailable) this module is
what keeps the platform fully functional.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from . import config
from .pack import PackConfig

AS_OF: date = config.DATA_AS_OF

CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

STOP_PHRASES = sorted(
    [
        "帮我查一下", "帮我查询", "帮我查", "帮我看看", "帮我", "请问", "请帮我", "我想知道", "我想看看", "想知道", "想看看",
        "查一下", "查询一下", "看一下", "看下", "查下", "统计一下", "统计", "查询", "查看", "显示", "展示", "分析一下", "分析",
        "给我", "列出", "列一下", "一共", "总共", "合计", "累计", "分别", "各自", "整体", "总体", "全省", "全部", "所有",
        "有多少", "是多少", "多少", "几个", "几", "哪些", "哪个", "哪家", "哪一位", "哪位", "哪种", "哪类", "哪辆", "哪座", "哪",
        "怎么样", "如何", "是什么", "什么", "情况", "数据", "信息", "一下", "目前", "当前", "现在", "截止", "截至",
        "对比", "比较", "排名", "排行", "分布", "占比", "比例", "份额", "构成", "结构", "变化", "趋势", "走势",
        "明细", "列表", "清单", "记录", "具体", "详细", "数据", "关于", "其中", "里面", "当中", "之间", "以内", "以上", "以下",
        "最高", "最低", "最多", "最少", "最大", "最小", "最强", "最严重", "排名第一", "第一名", "首位", "谁",
        "的", "了", "吗", "呢", "啊", "吧", "呀", "嘛", "是", "有", "在", "和", "与", "及", "以及", "跟", "或", "还是", "为", "占", "比",
        "中", "里", "内", "共", "总", "个", "名", "家", "辆", "次", "条", "起", "位", "座", "强", "份", "度", "月", "年", "日", "天", "季",
        "上", "下", "半", "近", "最近", "过去", "每", "各", "按", "分", "不同", "每个", "每一个", "各个", "拆开", "细分", "那", "那么", "如果",
        "换成", "改成", "只看", "再", "继续", "同样", "它", "这些", "那些", "拆", "看", "来", "到", "至", "从", "对", "把", "被", "让", "给",
        "不", "没", "没有", "等", "等等", "能", "可以", "需要", "应该", "大概", "大约", "左右", "多", "少", "大", "小", "高", "低", "前", "后",
        "地区", "区域", "范围", "方面", "维度", "口径", "统计", "这块", "这一块", "里面", "其中",
    ],
    key=len,
    reverse=True,
)

FULLWIDTH = str.maketrans({
    "，": ",", "。": ".", "！": "!", "？": "?", "；": ";", "：": ":", "（": "(", "）": ")",
    "【": "[", "】": "]", "“": '"', "”": '"', "‘": "'", "’": "'", "、": ",", "－": "-",
    "～": "~", "—": "-", "　": " ",
})


def normalize(text: str) -> str:
    t = (text or "").strip().translate(FULLWIDTH)
    t = t.replace("－", "-").replace("—", "-").replace("–", "-").replace("～", "~")
    t = re.sub(r"\s+", " ", t)
    return t.lower()


def cn_to_int(s: str) -> int | None:
    s = s.strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if s in CN_DIGITS:
        return CN_DIGITS[s]
    if "十" in s:
        a, b = s.split("十", 1)
        tens = CN_DIGITS.get(a, 1) if a else 1
        ones = CN_DIGITS.get(b, 0) if b else 0
        return tens * 10 + ones
    return None


class Masked:
    def __init__(self, text: str):
        self.original = text
        self.chars = list(text)

    @property
    def text(self) -> str:
        return "".join(self.chars)

    def mask(self, start: int, end: int) -> None:
        for i in range(max(0, start), min(len(self.chars), end)):
            self.chars[i] = " "

    def find(self, sub: str) -> int:
        return self.text.find(sub)

    def finditer(self, pattern: str):
        return list(re.finditer(pattern, self.text))


def _month_end(y: int, m: int) -> date:
    if m == 12:
        return date(y + 1, 1, 1)
    return date(y, m + 1, 1)


def _quarter_range(y: int, q: int) -> tuple[date, date]:
    sm = (q - 1) * 3 + 1
    start = date(y, sm, 1)
    em = sm + 3
    end = date(y + 1, 1, 1) if em > 12 else date(y, em, 1)
    return start, end


def _shift_months(d: date, n: int) -> date:
    y, m = d.year, d.month + n
    while m <= 0:
        y -= 1
        m += 12
    while m > 12:
        y += 1
        m -= 12
    return date(y, m, 1)


def _fmt(d: date) -> str:
    return d.isoformat()


def extract_time(m: Masked) -> dict | None:
    """Find a time range in the question, mask it, return {start, end, label}."""
    as_of = AS_OF
    this_month_start = date(as_of.year, as_of.month, 1)
    next_month_start = _month_end(as_of.year, as_of.month)

    def set_time(start: date, end: date, label: str, span=None) -> dict:
        if span:
            m.mask(*span)
        return {"start": _fmt(start), "end": _fmt(end), "label": label}

    patterns: list[tuple[str, Any]] = [
        (r"(\d{4})\s*年\s*上半年", lambda g: set_time(date(int(g[0]), 1, 1), date(int(g[0]), 7, 1), f"{g[0]}年上半年")),
        (r"(\d{4})\s*年\s*下半年", lambda g: set_time(date(int(g[0]), 7, 1), date(int(g[0]) + 1, 1, 1), f"{g[0]}年下半年")),
        (r"(\d{4})\s*年\s*第?\s*([1-4一二三四])\s*季度", lambda g: _quarter_label(int(g[0]), cn_to_int(g[1]) or 1)),
        (r"(\d{4})\s*年?\s*q\s*([1-4])", lambda g: _quarter_label(int(g[0]), int(g[1]))),
        (r"(\d{4})\s*年\s*(\d{1,2})\s*[-~到至]\s*(\d{1,2})\s*月", lambda g: _month_range(int(g[0]), int(g[1]), int(g[2]))),
        (r"(\d{4})\s*年\s*(\d{1,2})\s*月份?", lambda g: _month_label(int(g[0]), int(g[1]))),
        (r"(\d{4})\s*年", lambda g: set_time(date(int(g[0]), 1, 1), date(int(g[0]) + 1, 1, 1), f"{g[0]}年")),
        (r"今年|本年", lambda g: set_time(date(as_of.year, 1, 1), date(as_of.year + 1, 1, 1), f"{as_of.year}年")),
        (r"去年|上年", lambda g: set_time(date(as_of.year - 1, 1, 1), date(as_of.year, 1, 1), f"{as_of.year - 1}年")),
        (r"本月|这个月|当月", lambda g: set_time(this_month_start, next_month_start, f"{as_of.year}年{as_of.month}月")),
        (r"上月|上个月", lambda g: set_time(_shift_months(this_month_start, -1), this_month_start, f"{_shift_months(this_month_start, -1).year}年{_shift_months(this_month_start, -1).month}月")),
        (r"本季度|这个季度", lambda g: _quarter_label(as_of.year, (as_of.month - 1) // 3 + 1)),
        (r"上季度|上个季度", lambda g: _quarter_label(as_of.year, max(1, (as_of.month - 1) // 3))),
        (r"(?:近|最近|过去)\s*(\d+|[一二两三四五六七八九十]+)\s*个?月", lambda g: _last_months(cn_to_int(g[0]) or 1)),
        (r"(?:近|最近|过去)\s*半年", lambda g: _last_months(6)),
        (r"(?:近|最近|过去)\s*(?:一|1)\s*年", lambda g: _last_months(12)),
        (r"(?:近|最近|过去)\s*(\d+|[一二两三四五六七八九十]+)\s*(?:天|日)", lambda g: _last_days(cn_to_int(g[0]) or 1)),
        (r"(?:近|最近|过去)\s*(?:一|1)\s*(?:周|星期)", lambda g: _last_days(7)),
        (r"(?:近|最近|过去)\s*两\s*(?:周|星期)", lambda g: _last_days(14)),
        (r"(\d{1,2})\s*月份?", lambda g: _bare_month(int(g[0]))),
    ]

    def _quarter_label(y: int, q: int):
        s, e = _quarter_range(y, q)
        return set_time(s, e, f"{y}年Q{q}")

    def _month_label(y: int, mo: int):
        if not 1 <= mo <= 12:
            return None
        return set_time(date(y, mo, 1), _month_end(y, mo), f"{y}年{mo}月")

    def _month_range(y: int, a: int, b: int):
        if not (1 <= a <= 12 and 1 <= b <= 12) or a > b:
            return None
        return set_time(date(y, a, 1), _month_end(y, b), f"{y}年{a}-{b}月")

    def _last_months(n: int):
        end = next_month_start
        start = _shift_months(end, -n)
        return set_time(start, end, f"近{n}个月（{start.strftime('%Y-%m')}~{(end - timedelta(days=1)).strftime('%Y-%m')}）")

    def _last_days(n: int):
        end = as_of + timedelta(days=1)
        start = end - timedelta(days=n)
        return set_time(start, end, f"近{n}天（{start.strftime('%m-%d')}~{as_of.strftime('%m-%d')}）")

    def _bare_month(mo: int):
        if not 1 <= mo <= 12:
            return None
        y = as_of.year if mo <= as_of.month else as_of.year - 1
        return set_time(date(y, mo, 1), _month_end(y, mo), f"{y}年{mo}月")

    for pattern, handler in patterns:
        for match in m.finditer(pattern):
            groups = match.groups()
            result = handler(groups)
            if result:
                m.mask(match.start(), match.end())
                return result
    return None


def _extract_granularity(m: Masked) -> tuple[str | None, bool]:
    """Returns (granularity, asks_top_one)."""
    rules = [
        (r"哪(?:个)?季度", "quarter", True),
        (r"哪(?:个)?月(?:份)?", "month", True),
        (r"按年(?!级)|(?<!年龄)年度|每年(?!级)|逐年|分年(?!级)|各年(?!龄|级)", "year", False),
        (r"按季度|季度趋势|每季度|分季度|各季度|按季", "quarter", False),
        (r"按月|月度|每月|逐月|分月|各月|月份趋势|按月份", "month", False),
        (r"按天|按日|每日|每天|逐日|日趋势|按日期", "day", False),
    ]
    for pattern, gran, top_one in rules:
        for match in m.finditer(pattern):
            m.mask(match.start(), match.end())
            return gran, top_one
    for match in m.finditer(r"趋势|走势|变化"):
        m.mask(match.start(), match.end())
        return "month", False
    return None, False


def _residual(m: Masked) -> str:
    t = m.text
    for p in STOP_PHRASES:
        if p in t:
            t = t.replace(p, " ")
    t = re.sub(r"[^\u4e00-\u9fff]", "", t)
    return t


def _chinese_len(text: str) -> int:
    return len(re.findall(r"[\u4e00-\u9fff]", text))


def _escape(v: str) -> str:
    return str(v).replace("'", "''")


def _parse_term_time(value: str) -> dict | None:
    as_of = AS_OF
    this_month = date(as_of.year, as_of.month, 1)
    next_month = _month_end(as_of.year, as_of.month)
    mapping = {
        "last_30_days": (as_of + timedelta(days=1) - timedelta(days=30), as_of + timedelta(days=1), "近30天"),
        "last_7_days": (as_of + timedelta(days=1) - timedelta(days=7), as_of + timedelta(days=1), "近7天"),
        "this_month": (this_month, next_month, f"{as_of.year}年{as_of.month}月"),
        "last_month": (_shift_months(this_month, -1), this_month, "上月"),
        "this_year": (date(as_of.year, 1, 1), date(as_of.year + 1, 1, 1), f"{as_of.year}年"),
        "last_year": (date(as_of.year - 1, 1, 1), date(as_of.year, 1, 1), f"{as_of.year - 1}年"),
    }
    if value in mapping:
        s, e, label = mapping[value]
        return {"start": _fmt(s), "end": _fmt(e), "label": label}
    return None


def plan_question(pack: PackConfig, question: str, last_plan: dict | None = None) -> dict:
    """Parse a question into a structured plan. Always returns a dict (possibly low confidence)."""
    norm = normalize(question)
    m = Masked(norm)
    chinese_total = max(1, _chinese_len(norm))
    matched: list[str] = []

    # 1. time
    time_info = extract_time(m)
    if time_info:
        matched.append(f"时间:{time_info['label']}")

    # 2. granularity
    granularity, asks_top_one = _extract_granularity(m)
    if granularity:
        matched.append(f"时间粒度:{granularity}")

    # 3. metrics (longest alias first)
    metric_entries: list[tuple[str, str]] = []
    for metric in pack.metrics:
        for alias in [metric["name"], *(metric.get("aliases") or [])]:
            if alias:
                metric_entries.append((alias.lower(), metric["name"]))
    metric_entries.sort(key=lambda x: len(x[0]), reverse=True)
    metrics: list[str] = []
    for alias, name in metric_entries:
        idx = m.find(alias)
        if idx >= 0:
            if name not in metrics:
                metrics.append(name)
                matched.append(f"指标:{name}")
            m.mask(idx, idx + len(alias))

    # 4. terms (business rules)
    filters: list[dict] = []
    term_entries: list[tuple[str, dict]] = []
    for term in pack.terms:
        for alias in [term["name"], *(term.get("aliases") or [])]:
            if alias:
                term_entries.append((alias.lower(), term))
    term_entries.sort(key=lambda x: len(x[0]), reverse=True)
    for alias, term in term_entries:
        idx = m.find(alias)
        if idx < 0:
            continue
        m.mask(idx, idx + len(alias))
        if term.get("apply_kind") == "filter" and term.get("apply_value"):
            filters.append({"sql": term["apply_value"], "label": f"{term['name']}口径", "source": "term", "term": term["name"]})
            matched.append(f"口径:{term['name']}")
        elif term.get("apply_kind") == "time":
            t = _parse_term_time(term.get("apply_value", ""))
            if t and not time_info:
                time_info = t
                matched.append(f"时间:{t['label']}")

    # 5. dimension values (global longest match; ignore values contained in a dimension name/alias)
    dim_alias_spans: list[tuple[int, int]] = []
    for dim in pack.dimensions:
        for alias in [dim["name"], *(dim.get("aliases") or [])]:
            if not alias:
                continue
            start = 0
            while True:
                pos = m.text.find(alias.lower(), start)
                if pos < 0:
                    break
                dim_alias_spans.append((pos, pos + len(alias)))
                start = pos + 1

    def _find_value(alias: str) -> int:
        start = 0
        while True:
            pos = m.text.find(alias, start)
            if pos < 0:
                return -1
            end = pos + len(alias)
            if not any(s <= pos and end <= e for s, e in dim_alias_spans):
                return pos
            start = pos + 1

    value_entries: list[tuple[str, str, str]] = []  # (alias, dim_name, canonical)
    for dim in pack.dimensions:
        for v in dim.get("values") or []:
            if isinstance(v, str) and len(v) >= 2:
                value_entries.append((v.lower(), dim["name"], v))
        for alias, canonical in (dim.get("value_aliases") or {}).items():
            if alias and len(alias) >= 1:
                value_entries.append((str(alias).lower(), dim["name"], canonical))
    value_entries.sort(key=lambda x: len(x[0]), reverse=True)
    value_hits: dict[str, list[str]] = {}
    for alias, dim_name, canonical in value_entries:
        idx = _find_value(alias)
        if idx >= 0:
            hits = value_hits.setdefault(dim_name, [])
            if canonical not in hits:
                hits.append(canonical)
            m.mask(idx, idx + len(alias))

    # 6. dimension triggers
    dim_by_name = {d["name"]: d for d in pack.dimensions}
    trigger_candidates: list[tuple[int, int, str]] = []
    for dim in pack.dimensions:
        aliases = [a.lower() for a in [dim["name"], *(dim.get("aliases") or [])] if a]
        for alias in aliases:
            for pattern in (
                r"(?:各|按|分|每个|每一个|不同|各个|每)\s*" + re.escape(alias),
                re.escape(alias) + r"\s*(?:分布|占比|比例|排名|排行|对比|构成|结构|维度|分组|情况)",
                r"(?:哪个|哪一个|哪家|哪一家|哪位|哪种|哪类|哪辆|哪座|哪)\s*" + re.escape(alias),
            ):
                for match in m.finditer(pattern):
                    trigger_candidates.append((match.start(), match.end(), dim["name"]))
    trigger_candidates.sort(key=lambda x: x[1] - x[0], reverse=True)
    dims: list[str] = []
    occupied: list[tuple[int, int]] = []
    for start, end, dim_name in trigger_candidates:
        if any(not (end <= s or start >= e) for s, e in occupied):
            continue
        occupied.append((start, end))
        m.mask(start, end)
        if dim_name not in dims:
            dims.append(dim_name)
            matched.append(f"维度:{dim_name}")

    # 7. top-n / order / superlatives
    top_n: int | None = None
    order = "desc"
    explicit_order = False
    for pattern, kind in (
        (r"前\s*(\d+|[一二两三四五六七八九十]+)\s*(?:名|个|位|家|辆|座|条|台|强)?", "n"),
        (r"top\s*(\d+)", "n"),
        (r"(\d+)\s*强", "n"),
        (r"(?:最高|最多|最大)的?\s*(\d+)\s*(?:个|家|名|位|辆|座|条|台)", "n"),
        (r"(?:最低|最少|最小)的?\s*(\d+)\s*(?:个|家|名|位|辆|座|条|台)", "n_asc"),
    ):
        match = re.search(pattern, m.text)
        if match:
            n = cn_to_int(match.group(1))
            if n and n > 0:
                top_n = min(n, 100)
                if kind == "n_asc":
                    order = "asc"
                    explicit_order = True
                m.mask(match.start(), match.end())
                break
    if re.search(r"最高|最多|最大|最强|排名第一|第一名|首位|最严重", m.text):
        order = "desc"
        explicit_order = True
        matched.append("排序:降序")
    elif re.search(r"最低|最少|最小", m.text):
        order = "asc"
        explicit_order = True
        matched.append("排序:升序")
    if asks_top_one and top_n is None:
        top_n = 1
    if top_n is None and explicit_order and (dims or granularity):
        top_n = 1
    if top_n is not None and not explicit_order:
        order = "desc"

    # 8. share / detail
    share = bool(re.search(r"占比|比例|份额|构成|结构|分布", m.text))
    if share:
        matched.append("意图:占比")
    detail = bool(re.search(r"明细|列表|列出|清单|具体记录|详细记录|明细数据|哪些记录|哪些明细|记录列表", m.text))
    if detail:
        matched.append("意图:明细")

    # 9. superlative fallback: find a dimension mentioned without 各/按
    if not dims and (top_n is not None or explicit_order) and not granularity:
        candidates: list[tuple[str, str]] = []
        for dim in pack.dimensions:
            for alias in [dim["name"], *(dim.get("aliases") or [])]:
                if alias and len(alias) >= 2:
                    candidates.append((alias.lower(), dim["name"]))
        candidates.sort(key=lambda x: len(x[0]), reverse=True)
        for alias, dim_name in candidates:
            idx = m.find(alias)
            if idx >= 0:
                m.mask(idx, idx + len(alias))
                dims.append(dim_name)
                matched.append(f"维度:{dim_name}")
                break

    # 10. value hits -> filters (and auto group-by when comparing multiple values)
    for dim_name, values in value_hits.items():
        dim = dim_by_name.get(dim_name)
        if not dim:
            continue
        col = dim["column_ref"]
        if len(values) >= 2:
            if dim_name not in dims:
                dims.append(dim_name)
                matched.append(f"维度:{dim_name}")
            in_list = ", ".join(f"'{_escape(v)}'" for v in values)
            filters.append({"sql": f"{col} IN ({in_list})", "label": f"{dim_name}∈{'、'.join(values)}", "source": "value", "column_ref": col, "values": values})
            matched.append(f"筛选:{dim_name}={'、'.join(values)}")
        else:
            v = values[0]
            filters.append({"sql": f"{col} = '{_escape(v)}'", "label": f"{dim_name}={v}", "source": "value", "column_ref": col, "values": [v]})
            matched.append(f"筛选:{dim_name}={v}")

    # 11. default metric when filters/terms exist but no metric mentioned
    if not metrics and not detail and (filters or time_info or dims):
        default_metric = pack.routing.get("default_metric")
        if default_metric and pack.metric(default_metric):
            metrics.append(default_metric)
            matched.append(f"指标:{default_metric}（默认）")

    # 12. base table & mixed-base resolution
    base_table: str | None = None
    if metrics:
        base_table = pack.metric(metrics[0])["base_table"]
        kept = [name for name in metrics if pack.metric(name)["base_table"] == base_table]
        dropped = [name for name in metrics if name not in kept]
        if dropped:
            matched.append(f"忽略跨事实表指标:{'、'.join(dropped)}")
        metrics = kept
    elif detail:
        base_table = pack.base_tables()[0] if pack.base_tables() else None

    # default top-n for high-cardinality entity dimensions
    default_top_n = (pack.routing.get("default_top_n") or {})
    if top_n is None and not granularity:
        for dname in dims:
            if dname in default_top_n:
                top_n = int(default_top_n[dname])
                order = "desc"
                break

    # 13. residual & confidence
    residual = _residual(m)
    coverage = max(0.0, 1.0 - len(residual) / chinese_total)
    if detail:
        confidence = 0.60 + 0.35 * coverage
    elif metrics:
        confidence = 0.55 + 0.45 * coverage
    else:
        confidence = 0.20 + 0.40 * coverage
    unsupported = re.search(r"环比|同比|增长率|增速|预测|为什么|原因|归因|贡献度", norm)
    if unsupported:
        confidence = max(0.2, confidence - 0.32)
        matched.append(f"未支持的修饰词:{unsupported.group(0)}")
    if metrics and base_table:
        confidence = min(1.0, confidence)

    plan: dict[str, Any] = {
        "base_table": base_table,
        "metrics": metrics,
        "dimensions": dims,
        "time": time_info,
        "granularity": granularity,
        "filters": filters,
        "top_n": top_n,
        "order": order,
        "share": share,
        "detail": detail,
        "intent": "detail" if detail else ("trend" if granularity else ("share" if share else ("rank" if top_n is not None or explicit_order else ("compare" if dims else "aggregate")))),
        "confidence": round(confidence, 3),
        "coverage": round(coverage, 3),
        "matched": matched,
        "residual": residual,
        "followup": False,
    }

    # 14. follow-up merging
    followup_cue = bool(re.search(r"^(那|那么|如果|换成|改成|只看|再按|再看|其中|继续|同样|它|这些|那些)|只看|换成|改成|再按|再看|其中|拆开|细分", norm))
    no_new_core = not metrics and not time_info and not detail
    looks_like_followup = followup_cue or (no_new_core and (dims or filters or granularity))
    if last_plan and looks_like_followup and (last_plan.get("metrics") or last_plan.get("detail")):
        plan = _merge_followup(plan, last_plan, norm)
    return plan


def _merge_followup(plan: dict, last: dict, norm: str) -> dict:
    merged = dict(plan)
    merged["followup"] = True
    clear_time = bool(re.search(r"全部时间|所有时间|历史累计|历史|累计", norm))
    if not plan["metrics"] and not plan["detail"]:
        merged["metrics"] = list(last.get("metrics") or [])
        merged["base_table"] = last.get("base_table")
    if plan["time"] is None and not clear_time:
        merged["time"] = last.get("time")
    # filters: inherit then override by column_ref / term name
    inherited = [dict(f) for f in (last.get("filters") or [])]
    for new_f in plan["filters"]:
        replaced = False
        for i, old_f in enumerate(inherited):
            if new_f.get("source") == "value" and old_f.get("source") == "value" and old_f.get("column_ref") == new_f.get("column_ref"):
                inherited[i] = new_f
                replaced = True
                break
            if new_f.get("source") == "term" and old_f.get("source") == "term" and old_f.get("term") == new_f.get("term"):
                inherited[i] = new_f
                replaced = True
                break
        if not replaced:
            inherited.append(new_f)
    merged["filters"] = inherited
    # dims / granularity
    if plan["dimensions"]:
        merged["dimensions"] = plan["dimensions"]
        if not plan["granularity"]:
            merged["granularity"] = None
    elif plan["granularity"]:
        merged["dimensions"] = []
        merged["granularity"] = plan["granularity"]
    else:
        merged["dimensions"] = list(last.get("dimensions") or [])
        merged["granularity"] = plan["granularity"] or last.get("granularity")
    if plan["top_n"] is None and not plan["dimensions"] and not plan["granularity"]:
        merged["top_n"] = last.get("top_n")
        merged["order"] = last.get("order", plan["order"])
    if not plan["share"] and not plan["detail"]:
        merged["share"] = last.get("share", False)
        if not plan["metrics"] and not plan["dimensions"] and not plan["granularity"] and not plan["filters"]:
            merged["detail"] = last.get("detail", False)
    merged["intent"] = "detail" if merged.get("detail") else ("trend" if merged.get("granularity") else ("share" if merged.get("share") else ("rank" if merged.get("top_n") is not None else ("compare" if merged.get("dimensions") else "aggregate"))))
    merged["confidence"] = round(max(plan["confidence"], 0.82 if (plan["dimensions"] or plan["filters"] or plan["time"] or plan["granularity"]) else plan["confidence"]), 3)
    merged["matched"] = [*plan["matched"], "追问:继承上一轮查询条件"]
    return merged


# ---------------------------------------------------------------------------
# SQL compilation
# ---------------------------------------------------------------------------

def _time_expr(col: str, col_type: str, gran: str) -> str:
    if col_type == "month":
        if gran == "year":
            return f"substr({col}, 1, 4)"
        if gran == "quarter":
            return f"substr({col}, 1, 4) || '-Q' || CAST((CAST(substr({col}, 6, 2) AS INTEGER) + 2) / 3 AS TEXT)"
        return col
    if gran == "year":
        return f"substr({col}, 1, 4)"
    if gran == "quarter":
        return f"substr({col}, 1, 4) || '-Q' || CAST((CAST(substr({col}, 6, 2) AS INTEGER) + 2) / 3 AS TEXT)"
    if gran == "day":
        return f"substr({col}, 1, 10)"
    return f"substr({col}, 1, 7)"


GRAN_LABELS = {"year": "年份", "quarter": "季度", "month": "月份", "day": "日期"}


def _from_clause(pack: PackConfig, base_table: str) -> tuple[str, str]:
    routing = pack.routing
    base_alias = (routing.get("base_aliases") or {}).get(base_table, "t")
    parts = [f"{base_table} {base_alias}"]
    joins = [j for j in pack.joins if (not j.get("base_tables")) or base_table in j["base_tables"]]
    joins.sort(key=lambda j: j.get("sort_no", 0))
    for j in joins:
        on = j["on_clause"].replace("{base}", base_alias)
        parts.append(f"{j['join_type']} {j['table_name']} {j['alias']} ON {on}")
    return base_alias, " ".join(parts)


def _where_clauses(pack: PackConfig, plan: dict, role: dict | None) -> list[str]:
    routing = pack.routing
    base = plan["base_table"]
    clauses: list[str] = []
    if plan.get("time"):
        tc = (routing.get("time_columns") or {}).get(base)
        if tc:
            col, col_type = tc["column"], tc.get("type", "datetime")
            start, end = plan["time"]["start"], plan["time"]["end"]
            if col_type == "month":
                end_month = (date.fromisoformat(end) - timedelta(days=1)).strftime("%Y-%m")
                clauses.append(f"{col} >= '{start[:7]}' AND {col} <= '{end_month}'")
            else:
                clauses.append(f"{col} >= '{start}' AND {col} < '{end}'")
    for f in plan.get("filters") or []:
        if f.get("sql"):
            clauses.append(f["sql"])
    if role:
        for rule in role.get("row_rules") or []:
            col = rule.get("column_ref")
            val = rule.get("value")
            if col and val is not None:
                clauses.append(f"{col} = '{_escape(val)}'")
    return clauses


def compile_plan(pack: PackConfig, plan: dict, role: dict | None = None) -> str:
    base = plan.get("base_table")
    if not base:
        raise ValueError("plan has no base table")
    routing = pack.routing
    base_alias, from_sql = _from_clause(pack, base)
    where = _where_clauses(pack, plan, role)
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    if plan.get("detail"):
        detail_cols = routing.get("detail_columns") or []
        if not detail_cols:
            detail_cols = []
            for c in pack.columns:
                if c["table_name"] == base:
                    label = (c.get("aliases") or [c["column_name"]])[0]
                    detail_cols.append({"column_ref": f"{base_alias}.{c['column_name']}", "label": label})
        select_sql = ", ".join(f"{c['column_ref']} AS \"{c['label']}\"" for c in detail_cols)
        order_sql = routing.get("detail_order_by") or ""
        limit = plan.get("top_n") or 20
        sql = f"SELECT {select_sql} FROM {from_sql}{where_sql}"
        if order_sql:
            sql += f" ORDER BY {order_sql}"
        sql += f" LIMIT {int(limit)}"
        return sql

    select_parts: list[str] = []
    group_count = 0
    if plan.get("granularity"):
        tc = (routing.get("time_columns") or {}).get(base)
        if not tc:
            raise ValueError("base table has no time column configured")
        gran = plan["granularity"]
        if tc.get("type") == "month" and gran == "day":
            gran = "month"
        select_parts.append(f"{_time_expr(tc['column'], tc.get('type', 'datetime'), gran)} AS \"{GRAN_LABELS[gran]}\"")
        group_count += 1
    for dim_name in plan.get("dimensions") or []:
        dim = next((d for d in pack.dimensions if d["name"] == dim_name), None)
        if not dim:
            continue
        select_parts.append(f"{dim['column_ref']} AS \"{dim['name']}\"")
        group_count += 1
    metric_names = plan.get("metrics") or []
    if not metric_names:
        raise ValueError("plan has no metrics")
    for name in metric_names:
        metric = pack.metric(name)
        if not metric:
            raise ValueError(f"unknown metric: {name}")
        select_parts.append(f"{metric['expression']} AS \"{metric['name']}\"")
    sql = f"SELECT {', '.join(select_parts)} FROM {from_sql}{where_sql}"
    if group_count:
        sql += " GROUP BY " + ", ".join(str(i + 1) for i in range(group_count))
        order = "ASC" if plan.get("order") == "asc" else "DESC"
        if plan.get("granularity") and not plan.get("top_n"):
            sql += " ORDER BY 1 ASC"
        else:
            sql += f" ORDER BY {group_count + 1} {order}"
    if plan.get("top_n"):
        sql += f" LIMIT {int(plan['top_n'])}"
    return sql


def plan_summary(plan: dict) -> str:
    parts: list[str] = []
    if plan.get("metrics"):
        parts.append("指标：" + "、".join(plan["metrics"]))
    if plan.get("dimensions"):
        parts.append("维度：" + "、".join(plan["dimensions"]))
    if plan.get("granularity"):
        parts.append("时间粒度：" + {"day": "按天", "month": "按月", "quarter": "按季度", "year": "按年"}.get(plan["granularity"], plan["granularity"]))
    if plan.get("time"):
        parts.append("时间：" + plan["time"]["label"])
    if plan.get("filters"):
        parts.append("筛选：" + "；".join(f.get("label", f.get("sql", "")) for f in plan["filters"]))
    if plan.get("top_n"):
        parts.append(f"取前 {plan['top_n']} 条" if plan.get("order") != "asc" else f"取后 {plan['top_n']} 条")
    if plan.get("detail"):
        parts.append("返回明细记录")
    return "；".join(parts) if parts else "未识别到明确的查询条件"
