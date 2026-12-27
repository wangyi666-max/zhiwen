"""Universal catalog and search index across all business packs.

The catalog is the "收录层" behind the simple search frontend: every scenario,
metric, dimension, entity, knowledge item, FAQ, API, module, submodule, example
and curated external source becomes a searchable entry with a concrete link.
Clicking a result either opens an internal route, asks a question in the chat
workbench, or opens an external source.
"""
from __future__ import annotations

import re
import time
from typing import Any
from urllib.parse import quote

from . import datasources, documents, pack as pack_mod, plugins, search_ops, sql_guard, tenant as tenant_mod

KIND_LABELS: dict[str, str] = {
    "scenario": "业务场景",
    "metric": "指标",
    "dimension": "维度",
    "entity": "实体",
    "knowledge": "知识",
    "document": "文档",
    "faq": "问答",
    "api": "接口",
    "module": "功能",
    "submodule": "子模块",
    "example": "问法",
    "external": "外部收录",
}

KIND_ORDER: list[str] = [
    "scenario", "metric", "entity", "knowledge", "document", "faq", "api",
    "module", "submodule", "dimension", "example", "external",
]

KIND_BOOST: dict[str, float] = {
    "scenario": 8, "metric": 6, "entity": 4, "knowledge": 4, "document": 4, "faq": 4,
    "api": 4, "module": 3, "submodule": 3, "dimension": 2, "example": 1, "external": 1,
}

EXTERNAL_SOURCES: list[dict[str, Any]] = [
    {"id": "ext-nbs-data", "title": "国家统计局 · 国家数据", "url": "https://data.stats.gov.cn/", "category": "宏观经济", "description": "国家统计局官方数据查询平台，覆盖月度、季度、年度宏观指标与地区数据。", "tags": ["统计", "宏观", "GDP", "人口", "官方数据"]},
    {"id": "ext-shaanxi-stats", "title": "陕西省统计局", "url": "https://tjj.shaanxi.gov.cn/", "category": "区域数据", "description": "陕西省统计局官网，发布陕西经济运行、人口、投资与消费等统计数据。", "tags": ["陕西", "统计", "区域经济"]},
    {"id": "ext-nhsa", "title": "国家医疗保障局", "url": "https://www.nhsa.gov.cn/", "category": "医疗健康", "description": "国家医保局官网，发布医保政策、药品目录、异地就医与基金监管信息。", "tags": ["医保", "医疗", "政策"]},
    {"id": "ext-moe", "title": "教育部", "url": "https://www.moe.gov.cn/", "category": "教育校园", "description": "教育部官网，发布教育政策、统计公报、基础教育与高等教育信息。", "tags": ["教育", "学校", "政策"]},
    {"id": "ext-mct", "title": "文化和旅游部", "url": "https://www.mct.gov.cn/", "category": "文旅景区", "description": "文化和旅游部官网，发布文旅政策、节假日旅游数据与景区信息。", "tags": ["文旅", "景区", "旅游"]},
    {"id": "ext-moa", "title": "农业农村部", "url": "https://www.moa.gov.cn/", "category": "农业种植", "description": "农业农村部官网，发布农业生产、粮食产量、农产品价格与乡村振兴政策。", "tags": ["农业", "种植", "农产品"]},
    {"id": "ext-spb", "title": "国家邮政局", "url": "https://www.spb.gov.cn/", "category": "物流配送", "description": "国家邮政局官网，发布快递业务量、邮政行业运行与物流政策信息。", "tags": ["物流", "快递", "运单"]},
    {"id": "ext-mohurd", "title": "住房和城乡建设部", "url": "https://www.mohurd.gov.cn/", "category": "社区物业", "description": "住建部官网，发布物业管理、城市更新、住房保障与城乡建设政策。", "tags": ["社区", "物业", "住建"]},
    {"id": "ext-mofcom", "title": "商务部", "url": "https://www.mofcom.gov.cn/", "category": "餐饮零售", "description": "商务部官网，发布消费市场、餐饮零售、电子商务与商贸流通数据。", "tags": ["餐饮", "零售", "电商", "消费"]},
    {"id": "ext-nea", "title": "国家能源局", "url": "https://www.nea.gov.cn/", "category": "能源园区", "description": "国家能源局官网，发布能源运行、电力消费、新能源与园区能耗政策。", "tags": ["能源", "电力", "能耗"]},
    {"id": "ext-mot", "title": "交通运输部", "url": "https://www.mot.gov.cn/", "category": "交通出行", "description": "交通运输部官网，发布公路运输、客运量、安全监管与交通政策信息。", "tags": ["交通", "运输", "两客一危", "政策"]},
    {"id": "ext-cma", "title": "中国气象局", "url": "https://www.cma.gov.cn/", "category": "气象环境", "description": "中国气象局官网，发布天气预报、气候公报与气象灾害预警信息。", "tags": ["气象", "天气", "环境", "预警"]},
    {"id": "ext-samr", "title": "国家市场监督管理总局", "url": "https://www.samr.gov.cn/", "category": "市场监管", "description": "市场监管总局官网，发布市场主体、食品安全、质量监管与营商环境信息。", "tags": ["市场监管", "企业", "质量", "食品"]},
    {"id": "ext-pbc", "title": "中国人民银行", "url": "https://www.pbc.gov.cn/", "category": "金融统计", "description": "中国人民银行官网，发布货币政策、社会融资、信贷与金融统计数据。", "tags": ["金融", "银行", "统计", "货币"]},
    {"id": "ext-customs", "title": "海关总署", "url": "https://www.customs.gov.cn/", "category": "外贸数据", "description": "海关总署官网，发布进出口贸易、关税与口岸监管统计数据。", "tags": ["海关", "进出口", "外贸", "统计"]},
    {"id": "ext-nhc", "title": "国家卫生健康委员会", "url": "https://www.nhc.gov.cn/", "category": "医疗健康", "description": "国家卫健委官网，发布卫生健康统计、医疗服务与公共卫生政策。", "tags": ["卫健", "医疗", "医院", "公共卫生"]},
    {"id": "ext-nda", "title": "国家数据局", "url": "https://www.nda.gov.cn/", "category": "公共数据", "description": "国家数据局官网，发布数据要素、公共数据开放与数字中国政策信息。", "tags": ["数据要素", "公共数据", "开放数据", "政策"]},
    {"id": "ext-shaanxi-gov", "title": "陕西省人民政府", "url": "https://www.shaanxi.gov.cn/", "category": "区域政策", "description": "陕西省人民政府官网，发布陕西政策文件、经济运行与公共服务信息。", "tags": ["陕西", "政策", "政务", "区域"]},
    {"id": "ext-xa-gov", "title": "西安市人民政府", "url": "https://www.xa.gov.cn/", "category": "区域政策", "description": "西安市人民政府官网，发布西安政策、统计与公共服务信息。", "tags": ["西安", "政策", "政务", "区域"]},
    {"id": "ext-cr", "title": "中国国家铁路集团", "url": "https://www.china-railway.com.cn/", "category": "交通出行", "description": "国铁集团官网，发布铁路客运、货运、线路与运输组织信息。", "tags": ["铁路", "客运", "交通", "出行"]},
    {"id": "ext-caac", "title": "中国民用航空局", "url": "https://www.caac.gov.cn/", "category": "交通出行", "description": "民航局官网，发布民航运输、机场、航线与安全监管信息。", "tags": ["民航", "机场", "航线", "交通"]},
    {"id": "ext-cnipa", "title": "国家知识产权局", "url": "https://www.cnipa.gov.cn/", "category": "市场监管", "description": "国家知识产权局官网，发布专利、商标与知识产权统计数据。", "tags": ["知识产权", "专利", "商标", "统计"]},
    {"id": "ext-hf-datasets", "title": "Hugging Face Datasets", "url": "https://huggingface.co/datasets", "category": "公开数据集", "description": "开放数据集平台，可按任务与领域检索公开数据用于模型评测与合成数据参考。", "tags": ["数据集", "开源", "评测", "机器学习"]},
    {"id": "ext-kaggle", "title": "Kaggle Datasets", "url": "https://www.kaggle.com/datasets", "category": "公开数据集", "description": "Kaggle 公开数据集社区，覆盖行业、生活与科研等多领域数据。", "tags": ["数据集", "开源", "社区", "分析"]},
]

INDUSTRY_REFS: list[dict[str, Any]] = [
    {"id": "ref-finebi", "title": "FineBI / FineChatBI 产品参考", "url": "https://www.finebi.com/", "category": "同行竞品", "description": "帆软 FineBI 与 FineChatBI 的指标语义、对话式分析与报表集成思路。", "tags": ["FineChatBI", "帆软", "竞品", "ChatBI"]},
    {"id": "ref-guandata", "title": "观远数据产品参考", "url": "https://www.guandata.com/", "category": "同行竞品", "description": "观远数据在消费零售场景的指标平台、智能分析与决策闭环实践。", "tags": ["观远", "竞品", "零售", "指标平台"]},
    {"id": "ref-thoughtspot", "title": "ThoughtSpot 产品参考", "url": "https://www.thoughtspot.com/", "category": "同行竞品", "description": "ThoughtSpot Spotter 的搜索式分析、语义层与确定性 search tokens 思路。", "tags": ["ThoughtSpot", "竞品", "搜索式分析"]},
    {"id": "ref-databricks-genie", "title": "Databricks Genie 产品参考", "url": "https://www.databricks.com/product/genie", "category": "同行竞品", "description": "Databricks Genie 在 Lakehouse 上的自然语言问数与语义治理实践。", "tags": ["Databricks", "Genie", "竞品", "Lakehouse"]},
    {"id": "ref-wrenai", "title": "WrenAI 开源项目", "url": "https://github.com/Canner/WrenAI", "category": "开源参考", "description": "开源 GenBI 项目，提供语义层、Text2SQL 与可嵌入问数能力。", "tags": ["WrenAI", "开源", "GenBI", "Text2SQL"]},
    {"id": "ref-vanna", "title": "Vanna 开源项目", "url": "https://github.com/vanna-ai/vanna", "category": "开源参考", "description": "基于 RAG 的 Text2SQL 开源框架，可借鉴其训练数据与 SQL 生成流程。", "tags": ["Vanna", "开源", "RAG", "Text2SQL"]},
    {"id": "ref-jimureport", "title": "JimuReport 积木报表", "url": "https://github.com/jeecgboot/JimuReport", "category": "开源参考", "description": "开源报表与大屏工具，智问采用并排集成而非 fork，遵循 GPLv3 与补充条款。", "tags": ["JimuReport", "积木报表", "开源", "报表"]},
    {"id": "ref-bird", "title": "BIRD Text2SQL Benchmark", "url": "https://bird-bench.github.io/", "category": "评测参考", "description": "大规模真实数据库 Text2SQL 基准，用于对照执行准确率与外部知识推理。", "tags": ["BIRD", "评测", "Text2SQL", "基准"]},
    {"id": "ref-superset", "title": "Apache Superset", "url": "https://github.com/apache/superset", "category": "开源参考", "description": "开源数据探索与可视化平台，可借鉴其数据集、图表与仪表盘组织方式。", "tags": ["Superset", "开源", "BI", "可视化"]},
    {"id": "ref-metabase", "title": "Metabase", "url": "https://github.com/metabase/metabase", "category": "开源参考", "description": "开源 BI 与自助分析工具，提供自然语言查询与嵌入式分析实践。", "tags": ["Metabase", "开源", "BI", "自助分析"]},
    {"id": "ref-dbt-semantic", "title": "dbt Semantic Layer", "url": "https://www.getdbt.com/product/semantic-layer", "category": "开源参考", "description": "dbt 语义层产品，强调指标定义一次、多处复用与受控查询。", "tags": ["dbt", "语义层", "指标", "治理"]},
    {"id": "ref-cube", "title": "Cube 语义层", "url": "https://github.com/cube-js/cube", "category": "开源参考", "description": "开源语义层与指标 API，支持多数据源、缓存与 AI/BI 接入。", "tags": ["Cube", "开源", "语义层", "指标 API"]},
    {"id": "ref-glean", "title": "Glean Enterprise Search", "url": "https://www.glean.com/enterprise-search", "category": "同行竞品", "description": "企业搜索与 AI 助手：权限感知、上下文质量、移动端与实时语音交互参考。", "tags": ["Glean", "企业搜索", "移动端", "语音"]},
    {"id": "ref-algolia-voice", "title": "Algolia Voice Search", "url": "https://www.algolia.com/use-cases/voice-search", "category": "同行竞品", "description": "搜索产品语音入口与移动端搜索体验参考：搜索框旁麦克风、即时建议与无结果引导。", "tags": ["Algolia", "语音搜索", "移动端", "搜索体验"]},
    {"id": "ref-quark", "title": "夸克 AI 搜索", "url": "https://www.quark.cn/", "category": "同行竞品", "description": "国内 AI 搜索产品参考：极简首页、搜索框旁语音/拍照入口、多端一致体验。", "tags": ["夸克", "AI 搜索", "语音", "极简"]},
    {"id": "ref-dingtalk", "title": "钉钉 AI 搜问", "url": "https://www.dingtalk.com/qidian/page-1m72vmSH.html", "category": "同行竞品", "description": "企业办公入口中的 AI 搜问与语音交互参考：开口即问、知识问答与工作流结合。", "tags": ["钉钉", "AI 搜问", "语音", "企业办公"]},
    {"id": "ref-feishu-qa", "title": "飞书知识问答", "url": "https://www.feishu.cn/hc/zh-CN/articles/493631677073", "category": "同行竞品", "description": "企业知识问答参考：按权限检索消息、文档与知识库，桌面端支持语音输入。", "tags": ["飞书", "知识问答", "语音输入", "权限"]},
    {"id": "ref-sigir2026", "title": "SIGIR 2026", "url": "https://sigir2026.org/", "category": "顶会顶刊", "description": "ACM SIGIR 2026 信息检索顶会：对话搜索、查询改写、排序与 RAG 评估前沿。", "tags": ["SIGIR", "信息检索", "顶会", "对话搜索"]},
    {"id": "ref-tois", "title": "ACM TOIS", "url": "https://dl.acm.org/journal/tois", "category": "顶会顶刊", "description": "ACM Transactions on Information Systems：信息检索、RAG 评估与个性化综述来源。", "tags": ["ACM TOIS", "期刊", "信息检索", "RAG"]},
    {"id": "ref-chi2026", "title": "ACM CHI 2026", "url": "https://chi2026.acm.org/", "category": "顶会顶刊", "description": "ACM CHI 2026 人机交互顶会：语音助手体验、移动端可用性与表达性设计研究。", "tags": ["CHI", "人机交互", "语音", "移动端"]},
    {"id": "ref-onyx", "title": "Onyx 开源企业搜索", "url": "https://github.com/onyx-dot-app/onyx", "category": "开源参考", "description": "开源 AI 助手与企业搜索（原 Danswer）：连接器、文档 ACL 权限同步、引用回答与自托管参考。", "tags": ["Onyx", "开源", "企业搜索", "权限"]},
    {"id": "ref-perplexity-enterprise", "title": "Perplexity Enterprise", "url": "https://www.perplexity.ai/hub/enterprise", "category": "同行竞品", "description": "企业级 AI 搜索与工作平台：搜索、连接器、团队协作与安全合规参考。", "tags": ["Perplexity", "企业搜索", "AI 搜索", "竞品"]},
    {"id": "ref-elastic-ai-search", "title": "Elastic 企业 AI 搜索", "url": "https://www.elastic.co/blog/elastic-leader-gartner-magic-quadrant-enterprise-ai-search-2026", "category": "同行竞品", "description": "Elastic 2026 企业 AI 搜索实践：混合检索、权限与搜索驱动 AI 参考。", "tags": ["Elastic", "企业搜索", "混合检索", "竞品"]},
    {"id": "ref-ms-copilot-search", "title": "Microsoft Copilot Search", "url": "https://learn.microsoft.com/en-us/copilot/manage/copilot-search-faq", "category": "同行竞品", "description": "Microsoft 365 Copilot Search 权限边界参考：只呈现用户本来有权访问的内容。", "tags": ["Microsoft", "Copilot", "权限", "企业搜索"]},
    {"id": "ref-ragas", "title": "RAGAS 评估指标", "url": "https://docs.ragas.io/en/latest/concepts/metrics/available_metrics/faithfulness/", "category": "评测参考", "description": "RAG 评估指标参考：faithfulness、context precision、context recall 等，用于检索与生成分开评估。", "tags": ["RAGAS", "RAG", "评测", "忠实性"]},
    {"id": "ref-trec-rag", "title": "TREC RAG 2026", "url": "https://trec-rag.github.io/", "category": "顶会顶刊", "description": "TREC 2026 RAG Track：检索与检索增强生成分开评估，强调证据覆盖与系统对比。", "tags": ["TREC", "RAG", "评测", "信息检索"]},
    {"id": "ref-mteb", "title": "MTEB 检索评测榜", "url": "https://leaderboard.mteb.org/", "category": "评测参考", "description": "Massive Text Embedding Benchmark：多语言检索、排序与嵌入模型评测参考。", "tags": ["MTEB", "嵌入", "检索", "评测"]},
    {"id": "ref-wcag22", "title": "WCAG 2.2 无障碍标准", "url": "https://www.w3.org/TR/WCAG22/", "category": "标准规范", "description": "W3C WCAG 2.2：目标尺寸、焦点外观、键盘可达与对比度等无障碍验收标准。", "tags": ["WCAG", "无障碍", "标准", "验收"]},
]

_CACHE: dict[str, Any] = {"key": None, "entries": [], "built_at": 0.0, "build_ms": 0.0}


def invalidate_catalog() -> None:
    _CACHE.update({"key": None, "entries": [], "built_at": 0.0, "build_ms": 0.0})


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


_TOKEN_SPLIT = re.compile(r"[\s,，。；;、/|]+|的|各|按|统计|查询|查一下|现在|多少|什么|是|年|月|日|季度|度")


def _tokens(query: str) -> list[str]:
    raw = _norm(query)
    out: list[str] = []
    for part in re.split(r"[\s,，。；;、/|]+", raw):
        part = part.strip()
        if not part or part.isdigit():
            continue
        if part not in out:
            out.append(part)
        for sub in _TOKEN_SPLIT.split(part):
            sub = sub.strip()
            if len(sub) >= 2 and not sub.isdigit() and sub not in out:
                out.append(sub)
    return out


def _example_for(pack: pack_mod.PackConfig, keyword: str) -> str:
    if not keyword:
        return ""
    for ex in pack.examples:
        q = str(ex.get("question") or "")
        if keyword in q:
            return q
    for ex in pack.routing.get("home_examples") or []:
        q = str(ex.get("q") or "")
        if keyword in q:
            return q
    return ""


def _role_for(pack: pack_mod.PackConfig, role_id: str | None) -> dict[str, Any] | None:
    if not role_id:
        return None
    for role in pack.roles:
        if role.get("id") == role_id:
            return role
    return None


def _row_filter_value(pack: pack_mod.PackConfig, role_id: str | None, entity: dict[str, Any]) -> tuple[str | None, bool]:
    """Return (allowed label value, restricted). If restricted but no label rule
    matches, entity values are skipped to avoid leaking rows."""
    role = _role_for(pack, role_id)
    if not role:
        return None, False
    rules = role.get("row_rules") or []
    if not rules:
        return None, False
    label_col = str(entity.get("label_column") or "")
    for rule in rules:
        col = str(rule.get("column_ref") or "")
        if label_col and (col == label_col or col.endswith("." + label_col)):
            return str(rule.get("value")), True
    return None, True


def _entity_values(pack: pack_mod.PackConfig, entity: dict[str, Any], role_id: str | None) -> list[dict[str, Any]]:
    ds = datasources.get_datasource(pack.datasource_id)
    if not ds:
        return []
    table = str(entity.get("table") or "")
    id_col = str(entity.get("id_column") or "")
    label_col = str(entity.get("label_column") or "")
    if not table or not id_col or not label_col:
        return []
    allowed, restricted = _row_filter_value(pack, role_id, entity)
    if restricted and allowed is None:
        return []
    sql = f'SELECT "{id_col}" AS id, "{label_col}" AS label FROM "{table}"'
    if allowed is not None:
        sql += " WHERE \"" + label_col + "\" = '" + allowed.replace("'", "''") + "'"
    sql += " LIMIT 2000"
    try:
        result = sql_guard.execute_sql(ds, sql, max_rows=2000)
    except Exception:
        return []
    rows = result.get("rows") or []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not row or len(row) < 2 or row[0] is None or row[1] is None:
            continue
        out.append({"id": str(row[0]), "label": str(row[1])})
    return out


def _entry(
    *,
    kind: str,
    title: str,
    snippet: str,
    pack_id: str = "",
    scenario: str = "",
    category: str = "",
    tags: list[Any] | None = None,
    link: str = "",
    link_type: str = "internal",
    action: str = "navigate",
    question: str = "",
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clean_tags: list[str] = []
    for tag in tags or []:
        text = str(tag or "").strip()
        if text and text not in clean_tags:
            clean_tags.append(text)
    return {
        "id": f"{kind}:{pack_id}:{title}" if pack_id else f"{kind}:{title}",
        "kind": kind,
        "kind_label": KIND_LABELS.get(kind, kind),
        "title": title,
        "snippet": snippet,
        "pack_id": pack_id,
        "scenario": scenario,
        "category": category,
        "tags": clean_tags,
        "link": link,
        "link_type": link_type,
        "action": action,
        "question": question,
        "meta": meta or {},
    }


def _build_entries(role_id: str | None = None) -> list[dict[str, Any]]:
    scenarios = plugins.list_scenarios()
    entries: list[dict[str, Any]] = []
    for s in scenarios:
        pack_id = str(s.get("pack_id") or "")
        if not pack_id:
            continue
        try:
            pack = pack_mod.load_pack(pack_id, tenant_id=tenant_mod.DEFAULT_TENANT)
        except Exception:
            continue
        scenario_name = pack.name
        category = str(s.get("category") or "业务场景")
        scenario_tags = [str(t) for t in (s.get("tags") or [])]
        home_examples = s.get("home_examples") or []
        first_question = str((home_examples[0] or {}).get("q") or "") if home_examples else ""
        entries.append(_entry(
            kind="scenario", title=pack.name, snippet=pack.description or f"{category}业务场景",
            pack_id=pack_id, scenario=scenario_name, category=category,
            tags=scenario_tags + [category, "业务场景", "插件" if s.get("source") == "directory" else "内置包"],
            link="/#/chat", link_type="internal", action="scenario", question=first_question,
            meta={"source": s.get("source"), "metrics": s.get("metrics"), "benchmark_total": s.get("benchmark_total"), "home_title": s.get("home_title")},
        ))
        first_metric = str((pack.metrics[0] or {}).get("name") or "") if pack.metrics else ""
        for metric in pack.metrics:
            name = str(metric.get("name") or "")
            if not name:
                continue
            aliases = [str(a) for a in (metric.get("aliases") or [])]
            desc = str(metric.get("description") or "")
            unit = str(metric.get("unit") or "")
            question = _example_for(pack, name) or (f"2026年{name}" if name else "")
            entries.append(_entry(
                kind="metric", title=name, snippet=desc or f"{name}{('（' + unit + '）') if unit else ''}",
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=aliases + [name, category, "指标"],
                link="/#/chat", link_type="internal", action="ask", question=question,
                meta={"unit": unit, "format": metric.get("format"), "base_table": metric.get("base_table")},
            ))
        for dim in pack.dimensions:
            name = str(dim.get("name") or "")
            if not name:
                continue
            aliases = [str(a) for a in (dim.get("aliases") or [])]
            desc = str(dim.get("description") or "")
            question = f"2026年各{name}的{first_metric}" if first_metric else f"2026年各{name}"
            entries.append(_entry(
                kind="dimension", title=name, snippet=desc or f"按{name}分组分析",
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=aliases + [name, category, "维度"],
                link="/#/chat", link_type="internal", action="ask", question=question,
                meta={"kind": dim.get("kind"), "values": dim.get("values") or []},
            ))
        for item in pack.routing.get("knowledge") or []:
            title = str(item.get("title") or "")
            if not title:
                continue
            content = str(item.get("content") or "")
            question = title if title.endswith(("？", "?")) else f"什么是{title}？"
            entries.append(_entry(
                kind="knowledge", title=title, snippet=content,
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=[str(t) for t in (item.get("tags") or [])] + [category, "知识"],
                link="/#/chat", link_type="internal", action="ask", question=question,
                meta={"source": item.get("source")},
            ))
        for faq in pack.faqs:
            question = str(faq.get("question") or "")
            if not question:
                continue
            entries.append(_entry(
                kind="faq", title=question, snippet=str(faq.get("answer") or ""),
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=[str(a) for a in (faq.get("aliases") or [])] + [category, "问答"],
                link="/#/chat", link_type="internal", action="ask", question=question,
                meta={},
            ))
        for api in pack.apis:
            name = str(api.get("name") or "")
            if not name:
                continue
            aliases = [str(a) for a in (api.get("aliases") or [])]
            desc = str(api.get("description") or "")
            question = _example_for(pack, name)
            if not question:
                for alias in aliases:
                    question = _example_for(pack, alias)
                    if question:
                        break
            question = question or name
            entries.append(_entry(
                kind="api", title=name, snippet=desc or f"业务接口：{name}",
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=aliases + [name, category, "接口", "API"],
                link="/#/chat", link_type="internal", action="ask", question=question,
                meta={"method": api.get("method"), "url": api.get("url"), "deep_link_template": api.get("deep_link_template")},
            ))
        for module in pack.routing.get("modules") or []:
            name = str(module.get("name") or "")
            if not name:
                continue
            route = str(module.get("route") or "/chat")
            link = "/#" + route if route.startswith("/") and not route.startswith("/#") else route
            entries.append(_entry(
                kind="module", title=name, snippet=str(module.get("description") or ""),
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=[str(k) for k in (module.get("keywords") or [])] + [category, "功能"],
                link=link, link_type="internal", action="navigate", question="",
                meta={"route": route},
            ))
        for sm in s.get("submodules") or []:
            name = str(sm.get("name") or "")
            if not name:
                continue
            entries.append(_entry(
                kind="submodule", title=name, snippet=str(sm.get("description") or ""),
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=[str(sm.get("type") or ""), str(sm.get("entity_type") or ""), category, "子模块"],
                link="/#/submodules", link_type="internal", action="navigate", question="",
                meta={"submodule_id": sm.get("id"), "route": sm.get("route"), "type": sm.get("type")},
            ))
        for entity in pack.routing.get("entities") or []:
            ent_name = str(entity.get("name") or "")
            if not ent_name:
                continue
            desc = str(entity.get("description") or "")
            detail_route = str(entity.get("detail_route") or "")
            entries.append(_entry(
                kind="entity", title=ent_name, snippet=desc or f"{ent_name}实体档案",
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=[ent_name, category, "实体", "档案"],
                link="/#/submodules", link_type="internal", action="navigate", question="",
                meta={"entity_type": ent_name, "detail_route": detail_route},
            ))
            for value in _entity_values(pack, entity, role_id):
                label = value["label"]
                eid = value["id"]
                link = detail_route.replace("{id}", eid) if detail_route else "/#/submodules"
                if link.startswith("/") and not link.startswith("/#"):
                    link = "/#" + link
                entries.append(_entry(
                    kind="entity", title=label, snippet=f"{ent_name} · {desc or '实体档案'}",
                    pack_id=pack_id, scenario=scenario_name, category=category,
                    tags=[ent_name, label, category, "实体", "档案"],
                    link=link, link_type="internal", action="open", question="",
                    meta={"entity_type": ent_name, "entity_id": eid, "detail_route": detail_route},
                ))
        for ex in pack.examples:
            question = str(ex.get("question") or "")
            if not question:
                continue
            entries.append(_entry(
                kind="example", title=question, snippet=f"示例问法 · {scenario_name}",
                pack_id=pack_id, scenario=scenario_name, category=category,
                tags=[category, "示例", "问法"],
                link="/#/chat", link_type="internal", action="ask", question=question,
                meta={"path": ex.get("path"), "verified": ex.get("verified")},
            ))
    entries.extend(documents.catalog_entries())
    for ext in EXTERNAL_SOURCES + INDUSTRY_REFS:
        entries.append(_entry(
            kind="external", title=str(ext["title"]), snippet=str(ext["description"]),
            pack_id="", scenario=str(ext.get("category") or "外部收录"), category=str(ext.get("category") or "外部收录"),
            tags=[str(t) for t in (ext.get("tags") or [])] + ["外部收录", "链接"],
            link=str(ext["url"]), link_type="external", action="external", question="",
            meta={"source_id": ext["id"], "curated": True},
        ))
    for ext in search_ops.list_extras(enabled_only=True):
        entries.append(_entry(
            kind="external", title=str(ext["title"]), snippet=str(ext.get("description") or "自定义收录来源"),
            pack_id="", scenario=str(ext.get("category") or "自定义收录"), category=str(ext.get("category") or "自定义收录"),
            tags=[str(t) for t in (ext.get("tags") or [])] + ["外部收录", "自定义收录", "链接"],
            link=str(ext["url"]), link_type="external", action="external", question="",
            meta={"source_id": ext["id"], "custom": True},
        ))
    return entries


def _get_entries(role_id: str | None = None) -> list[dict[str, Any]]:
    key = f"{tenant_mod.current_tenant()}:{role_id or ''}"
    if _CACHE.get("key") == key and _CACHE.get("entries"):
        return _CACHE["entries"]
    started = time.perf_counter()
    entries = _build_entries(role_id)
    _CACHE.update({
        "key": key,
        "entries": entries,
        "built_at": time.time(),
        "build_ms": round((time.perf_counter() - started) * 1000, 1),
    })
    return entries


def _score(entry: dict[str, Any], query: str, tokens: list[str]) -> float:
    title = _norm(entry.get("title"))
    snippet = _norm(entry.get("snippet"))
    tags = " ".join(_norm(t) for t in (entry.get("tags") or []))
    score = 0.0
    if title == query:
        score += 120
    elif title.startswith(query):
        score += 80
    elif query in title:
        score += 55
    if query in tags:
        score += 35
    if query in snippet:
        score += 18
    for token in tokens:
        if token == title:
            score += 40
        elif token in title:
            score += 18
        if token in tags:
            score += 12
        if token in snippet:
            score += 5
    if score <= 0:
        return 0.0
    score += KIND_BOOST.get(str(entry.get("kind")), 0)
    if entry.get("kind") == "entity" and title == query:
        score += 30
    if entry.get("kind") == "scenario" and query in title:
        score += 10
    return score


def _sort_key(item: tuple[float, dict[str, Any]]) -> tuple[float, int, str]:
    score, entry = item
    kind = str(entry.get("kind") or "")
    order = KIND_ORDER.index(kind) if kind in KIND_ORDER else 99
    return (-score, order, str(entry.get("title") or ""))


def _suggestion(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        "text": entry.get("title") or "",
        "kind": entry.get("kind") or "",
        "kind_label": entry.get("kind_label") or "",
        "pack_id": entry.get("pack_id") or "",
        "scenario": entry.get("scenario") or "",
        "link": entry.get("link") or "",
        "link_type": entry.get("link_type") or "internal",
        "action": entry.get("action") or "navigate",
        "question": entry.get("question") or "",
    }


def _dedupe_documents(scored: list[tuple[float, dict[str, Any]]]) -> list[tuple[float, dict[str, Any]]]:
    out: list[tuple[float, dict[str, Any]]] = []
    seen: set[str] = set()
    for score, entry in scored:
        if entry.get("kind") == "document":
            did = str((entry.get("meta") or {}).get("document_id") or "")
            if did and did in seen:
                continue
            if did:
                seen.add(did)
        out.append((score, entry))
    return out


def _pin_entries(query: str, kind: str | None = None, pack_id: str | None = None) -> list[dict[str, Any]]:
    if pack_id:
        return []
    out: list[dict[str, Any]] = []
    for pin in search_ops.pins_for_query(query):
        entry = search_ops.pin_entry(pin)
        if kind and entry.get("kind") != kind:
            continue
        out.append(entry)
    return out


def _document_link(item: dict[str, Any], query: str) -> None:
    if item.get("kind") != "document":
        return
    meta = item.get("meta") or {}
    did = meta.get("document_id")
    if not did:
        return
    item["link"] = f"/#/doc/{did}?q={quote(str(query or '').strip())}&chunk={meta.get('chunk_no') or 1}"


def search(query: str, *, kind: str | None = None, pack_id: str | None = None, role_id: str | None = None, limit: int = 30, record: bool = True) -> dict[str, Any]:
    started = time.perf_counter()
    entries = _get_entries(role_id)
    q = _norm(query)
    if not q:
        return {
            "query": query, "total": 0, "results": [], "groups": {}, "suggestions": [],
            "took_ms": round((time.perf_counter() - started) * 1000, 1),
        }
    extra_tokens = search_ops.expand_tokens(query)
    tokens = _tokens(query) + [t for t in extra_tokens if t not in _tokens(query)]
    scored: list[tuple[float, dict[str, Any]]] = []
    for entry in entries:
        if kind and entry.get("kind") != kind:
            continue
        if pack_id and entry.get("pack_id") != pack_id:
            continue
        score = _score(entry, q, tokens)
        if score > 0:
            scored.append((score, entry))
    scored.sort(key=_sort_key)
    scored = _dedupe_documents(scored)
    pins = _pin_entries(query, kind, pack_id)
    if pins:
        pin_links = {str(p.get("link") or "") for p in pins}
        pin_titles = {_norm(p.get("title")) for p in pins}
        scored = [(sc, e) for sc, e in scored if not (str(e.get("link") or "") in pin_links or _norm(e.get("title")) in pin_titles)]
        scored = [(9999.0, p) for p in pins] + scored
    groups: dict[str, int] = {}
    for _, entry in scored:
        k = str(entry.get("kind") or "")
        groups[k] = groups.get(k, 0) + 1
    results: list[dict[str, Any]] = []
    for score, entry in scored[: max(1, min(limit, 100))]:
        item = dict(entry)
        item["score"] = round(score, 2)
        if item.get("kind") == "metric" and item.get("title") and item["title"] in query and any(k in query for k in ("各", "按", "每")):
            item["question"] = query.strip()
        _document_link(item, query)
        results.append(item)
    suggestions = [_suggestion(entry) for _, entry in scored[:8]]
    took_ms = round((time.perf_counter() - started) * 1000, 1)
    if record:
        search_ops.record_search(query, kind=kind or "", engine="universal", result_count=len(scored), took_ms=took_ms, role_id=role_id or "")
    return {
        "query": query,
        "total": len(scored),
        "results": results,
        "groups": groups,
        "suggestions": suggestions,
        "took_ms": took_ms,
    }


def suggest(query: str, *, role_id: str | None = None, limit: int = 8) -> dict[str, Any]:
    result = search(query, role_id=role_id, limit=limit, record=False)
    return {"query": query, "suggestions": result["suggestions"]}


def catalog_overview(role_id: str | None = None) -> dict[str, Any]:
    entries = _get_entries(role_id)
    by_kind: dict[str, int] = {}
    for entry in entries:
        k = str(entry.get("kind") or "")
        by_kind[k] = by_kind.get(k, 0) + 1
    scenarios = plugins.list_scenarios()
    hot: list[str] = []
    for title in ("2026年各市的报警总数", "2026年各年级的平均分", "西安市第一医院", "华山风景名胜区", "2026年各门店的营业额", "什么是药占比？", "2026年各主播的成交额", "2026年各园区的总能耗"):
        if any(e.get("title") and (e["title"] in title or title in e["title"]) for e in entries) and title not in hot:
            hot.append(title)
    for s in scenarios:
        for ex in (s.get("home_examples") or [])[:1]:
            q = str(ex.get("q") or "")
            if q and q not in hot:
                hot.append(q)
    kinds = [
        {"id": k, "label": KIND_LABELS.get(k, k), "count": by_kind.get(k, 0)}
        for k in KIND_ORDER if by_kind.get(k, 0) > 0
    ]
    return {
        "stats": {
            "total_entries": len(entries),
            "by_kind": by_kind,
            "scenarios": len(scenarios),
            "metrics": by_kind.get("metric", 0),
            "entities": by_kind.get("entity", 0),
            "knowledge": by_kind.get("knowledge", 0) + by_kind.get("faq", 0),
            "documents": len({str((e.get("meta") or {}).get("document_id") or "") for e in entries if e.get("kind") == "document"}),
            "document_chunks": by_kind.get("document", 0),
            "apis": by_kind.get("api", 0),
            "submodules": by_kind.get("submodule", 0),
            "external": by_kind.get("external", 0),
            "build_ms": _CACHE.get("build_ms", 0.0),
            "last_indexed": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(_CACHE.get("built_at") or time.time())),
        },
        "kinds": kinds,
        "hot_queries": hot[:16],
        "scenarios": [
            {
                "id": s.get("pack_id"), "name": s.get("name"), "category": s.get("category"),
                "description": s.get("description"), "source": s.get("source"),
                "metrics": s.get("metrics"), "dimensions": s.get("dimensions"),
                "benchmark_total": s.get("benchmark_total"),
                "home_examples": s.get("home_examples") or [],
                "submodules": s.get("submodules") or [],
            }
            for s in scenarios
        ],
        "external_sources": [e for e in entries if e.get("kind") == "external"],
    }


def list_entries(*, kind: str | None = None, pack_id: str | None = None, query: str | None = None, role_id: str | None = None, limit: int = 50, offset: int = 0) -> dict[str, Any]:
    entries = _get_entries(role_id)
    if kind:
        entries = [e for e in entries if e.get("kind") == kind]
    if pack_id:
        entries = [e for e in entries if e.get("pack_id") == pack_id]
    if query:
        q = _norm(query)
        tokens = _tokens(query)
        scored = [(_score(e, q, tokens), e) for e in entries]
        scored = [item for item in scored if item[0] > 0]
        scored.sort(key=_sort_key)
        entries = [e for _, e in scored]
    else:
        entries = sorted(entries, key=lambda e: (KIND_ORDER.index(e.get("kind")) if e.get("kind") in KIND_ORDER else 99, str(e.get("title") or "")))
    total = len(entries)
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    return {"total": total, "limit": limit, "offset": offset, "entries": entries[offset: offset + limit]}
