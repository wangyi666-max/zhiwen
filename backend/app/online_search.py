"""Online web search providers and optional LLM query rewriting / summarization.

The local catalog remains the deterministic core; this module adds live internet
retrieval through keyless providers (Wikipedia, GitHub, DuckDuckGo), a
self-hosted SearXNG option, and optional API-key providers (Tavily, Brave,
Serper). Keys are stored in app settings and never returned in public payloads.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import quote

import httpx

from . import appdb, config, llm

USER_AGENT = "ZhiWen/2.8 (https://github.com/wangyi666-max/zhiwen)"
SETTINGS_KEY = "online_providers"

PROVIDER_DEFS: list[dict[str, Any]] = [
    {
        "id": "wikipedia", "name": "Wikipedia", "kind": "keyless", "requires_key": False,
        "base_url": "https://zh.wikipedia.org/w/api.php", "configurable_base": True,
        "docs_url": "https://www.mediawiki.org/wiki/API:Search",
        "description": "维基百科中英文搜索，免 Key、长期稳定；适合人物、机构、概念与背景知识。",
    },
    {
        "id": "github", "name": "GitHub", "kind": "keyless", "requires_key": False,
        "base_url": "https://api.github.com", "configurable_base": False,
        "docs_url": "https://docs.github.com/rest/search",
        "description": "GitHub 仓库搜索，免 Key（有速率限制）；可配置 Token 提升额度。",
    },
    {
        "id": "duckduckgo", "name": "DuckDuckGo", "kind": "keyless", "requires_key": False,
        "base_url": "https://api.duckduckgo.com/", "configurable_base": False,
        "docs_url": "https://duckduckgo.com/duckduckgo-help-pages/",
        "description": "免 Key 的即时答案与实体摘要；不是完整网页结果，作为补充来源。",
    },
    {
        "id": "searxng", "name": "SearXNG", "kind": "self_hosted", "requires_key": False,
        "base_url": "", "configurable_base": True,
        "docs_url": "https://docs.searxng.org/",
        "description": "开源自建元搜索，聚合 Google/Bing/Brave/DuckDuckGo 等；需自建实例并开启 JSON 输出。",
    },
    {
        "id": "tavily", "name": "Tavily", "kind": "api_key", "requires_key": True,
        "base_url": "https://api.tavily.com", "configurable_base": False,
        "docs_url": "https://docs.tavily.com/",
        "description": "面向 AI 的搜索 API，有免费额度；需 API Key。",
    },
    {
        "id": "brave", "name": "Brave Search", "kind": "api_key", "requires_key": True,
        "base_url": "https://api.search.brave.com", "configurable_base": False,
        "docs_url": "https://brave.com/search/api/",
        "description": "独立索引的网页搜索 API，有免费档；需 API Key。",
    },
    {
        "id": "serper", "name": "Serper (Google)", "kind": "api_key", "requires_key": True,
        "base_url": "https://google.serper.dev", "configurable_base": False,
        "docs_url": "https://serper.dev/",
        "description": "Google 搜索结果 API，有免费额度；需 API Key。",
    },
]
PROVIDER_BY_ID = {p["id"]: p for p in PROVIDER_DEFS}
ENV_KEYS = {
    "github": "GITHUB_TOKEN",
    "tavily": "TAVILY_API_KEY",
    "brave": "BRAVE_API_KEY",
    "serper": "SERPER_API_KEY",
}
ENV_BASE = {"searxng": "SEARXNG_BASE_URL"}


def _raw_configs() -> dict[str, dict[str, Any]]:
    data = appdb.json_loads(appdb.get_tenant_setting(SETTINGS_KEY), {})
    return data if isinstance(data, dict) else {}


def _env_value(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _provider_config(pid: str) -> dict[str, Any]:
    defn = PROVIDER_BY_ID[pid]
    cfg = _raw_configs().get(pid) or {}
    base_url = str(cfg.get("base_url") or "").strip()
    if not base_url:
        base_url = _env_value(ENV_BASE.get(pid, "")) or defn["base_url"]
    api_key = str(cfg.get("api_key") or "").strip()
    if not api_key:
        api_key = _env_value(ENV_KEYS.get(pid, ""))
    if "enabled" in cfg:
        enabled = bool(cfg.get("enabled"))
    else:
        enabled = bool(api_key) if defn["requires_key"] else bool(base_url)
    return {"base_url": base_url, "api_key": api_key, "enabled": enabled}


def enabled() -> bool:
    if (os.environ.get("ZHIWEN_ONLINE_SEARCH") or "1").strip().lower() in ("0", "false", "no", "off"):
        return False
    raw = appdb.get_tenant_setting("online_search_enabled")
    return (raw or "1").strip().lower() not in ("0", "false", "no", "off")


def set_enabled(value: bool) -> None:
    appdb.set_tenant_setting("online_search_enabled", "1" if value else "0")


def _mask(key: str) -> str:
    if not key:
        return ""
    return key[:3] + "****" + key[-4:] if len(key) > 8 else "****"


def public_providers() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for defn in PROVIDER_DEFS:
        pid = defn["id"]
        cfg = _provider_config(pid)
        configured = bool(cfg["api_key"]) if defn["requires_key"] else bool(cfg["base_url"])
        if defn["requires_key"] and not cfg["api_key"]:
            status = "needs_key"
        elif defn["id"] == "searxng" and not cfg["base_url"]:
            status = "needs_base_url"
        elif not cfg["enabled"]:
            status = "disabled"
        else:
            status = "ready"
        out.append({
            "id": pid, "name": defn["name"], "kind": defn["kind"],
            "description": defn["description"], "docs_url": defn["docs_url"],
            "requires_key": defn["requires_key"], "configurable_base": defn["configurable_base"],
            "base_url": cfg["base_url"], "api_key_set": bool(cfg["api_key"]),
            "api_key_masked": _mask(cfg["api_key"]), "enabled": cfg["enabled"],
            "configured": configured, "status": status,
            "env_key": bool(_env_value(ENV_KEYS.get(pid, ""))),
        })
    return out


def public_settings() -> dict[str, Any]:
    s = llm.get_llm_settings()
    return {
        "enabled": enabled(),
        "providers": public_providers(),
        "llm_available": s["available"],
        "llm_model": s["model"],
        "llm_base_url": s["base_url"],
    }


def save_provider(pid: str, *, base_url: str | None = None, api_key: str | None = None, enabled: bool | None = None) -> dict[str, Any]:
    if pid not in PROVIDER_BY_ID:
        raise ValueError(f"未知在线搜索提供方：{pid}")
    raw = _raw_configs()
    cfg = dict(raw.get(pid) or {})
    if base_url is not None:
        cfg["base_url"] = base_url.strip()
    if api_key is not None:
        if api_key == "__clear__":
            cfg.pop("api_key", None)
        elif api_key.strip():
            cfg["api_key"] = api_key.strip()
    if enabled is not None:
        cfg["enabled"] = bool(enabled)
    raw[pid] = cfg
    appdb.set_tenant_setting(SETTINGS_KEY, json.dumps(raw, ensure_ascii=False))
    return public_settings()


def enabled_provider_ids() -> list[str]:
    return [p["id"] for p in public_providers() if p["enabled"] and p["status"] == "ready"]


def _strip_html(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", str(text or ""))).strip()


def _client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": USER_AGENT})


def _search_wikipedia(query: str, limit: int, timeout: float, base_url: str) -> list[dict[str, Any]]:
    urls: list[tuple[str, str]] = []
    if base_url and base_url != PROVIDER_BY_ID["wikipedia"]["base_url"]:
        urls.append((base_url, "zh"))
    else:
        urls.append(("https://zh.wikipedia.org/w/api.php", "zh"))
        urls.append(("https://en.wikipedia.org/w/api.php", "en"))
    out: list[dict[str, Any]] = []
    with _client(timeout) as client:
        for url, lang in urls:
            resp = client.get(url, params={
                "action": "query", "list": "search", "srsearch": query,
                "format": "json", "utf8": 1, "srlimit": max(1, min(limit, 10)), "srprop": "snippet",
            })
            resp.raise_for_status()
            data = resp.json()
            for item in (data.get("query") or {}).get("search") or []:
                title = str(item.get("title") or "").strip()
                if not title:
                    continue
                host = "zh.wikipedia.org" if lang == "zh" else "en.wikipedia.org"
                out.append({
                    "title": title,
                    "snippet": _strip_html(item.get("snippet") or ""),
                    "link": f"https://{host}/wiki/{quote(title.replace(' ', '_'))}",
                    "source": "Wikipedia",
                    "published_at": "",
                })
                if len(out) >= limit:
                    return out
    return out


def _search_github(query: str, limit: int, timeout: float, token: str) -> list[dict[str, Any]]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with _client(timeout) as client:
        resp = client.get("https://api.github.com/search/repositories", params={
            "q": query, "sort": "stars", "order": "desc", "per_page": max(1, min(limit, 10)),
        }, headers=headers)
        resp.raise_for_status()
        data = resp.json()
    out: list[dict[str, Any]] = []
    for item in data.get("items") or []:
        name = str(item.get("full_name") or item.get("name") or "").strip()
        if not name:
            continue
        stars = item.get("stargazers_count")
        lang = item.get("language") or ""
        desc = str(item.get("description") or "").strip()
        snippet = " · ".join(x for x in [desc, f"★ {stars}" if stars is not None else "", lang] if x)
        out.append({
            "title": name,
            "snippet": snippet or "GitHub 仓库",
            "link": str(item.get("html_url") or ""),
            "source": "GitHub",
            "published_at": str(item.get("pushed_at") or item.get("updated_at") or ""),
        })
        if len(out) >= limit:
            break
    return out


def _search_duckduckgo(query: str, limit: int, timeout: float) -> list[dict[str, Any]]:
    with _client(timeout) as client:
        resp = client.get("https://api.duckduckgo.com/", params={
            "q": query, "format": "json", "no_html": 1, "skip_disambig": 1,
        })
        resp.raise_for_status()
        data = resp.json()
    out: list[dict[str, Any]] = []
    abstract = str(data.get("AbstractText") or "").strip()
    abstract_url = str(data.get("AbstractURL") or "").strip()
    if abstract and abstract_url:
        out.append({
            "title": str(data.get("Heading") or query),
            "snippet": abstract,
            "link": abstract_url,
            "source": str(data.get("AbstractSource") or "DuckDuckGo"),
            "published_at": "",
        })
    for item in data.get("Results") or []:
        if len(out) >= limit:
            break
        url = str(item.get("FirstURL") or "").strip()
        text = str(item.get("Text") or "").strip()
        if url and text:
            out.append({"title": text.split(" - ")[0][:120], "snippet": text, "link": url, "source": "DuckDuckGo", "published_at": ""})
    def walk(items: list[Any]) -> None:
        for item in items:
            if len(out) >= limit:
                return
            if isinstance(item, dict) and item.get("Topics"):
                walk(item["Topics"])
            elif isinstance(item, dict):
                url = str(item.get("FirstURL") or "").strip()
                text = str(item.get("Text") or "").strip()
                if url and text:
                    out.append({"title": text.split(" - ")[0][:120], "snippet": text, "link": url, "source": "DuckDuckGo", "published_at": ""})
    walk(data.get("RelatedTopics") or [])
    return out[:limit]


def _search_searxng(query: str, limit: int, timeout: float, base_url: str) -> list[dict[str, Any]]:
    if not base_url:
        raise ValueError("未配置 SearXNG 地址（需自建实例并开启 JSON 输出）")
    url = base_url.rstrip("/") + "/search"
    with _client(timeout) as client:
        resp = client.get(url, params={"q": query, "format": "json", "language": "zh-CN"})
        resp.raise_for_status()
        data = resp.json()
    out: list[dict[str, Any]] = []
    for item in data.get("results") or []:
        link = str(item.get("url") or "").strip()
        if not link:
            continue
        out.append({
            "title": str(item.get("title") or link)[:200],
            "snippet": _strip_html(item.get("content") or ""),
            "link": link,
            "source": str(item.get("engine") or "SearXNG"),
            "published_at": str(item.get("publishedDate") or ""),
        })
        if len(out) >= limit:
            break
    return out


def _search_tavily(query: str, limit: int, timeout: float, api_key: str) -> list[dict[str, Any]]:
    if not api_key:
        raise ValueError("未配置 Tavily API Key")
    with _client(timeout) as client:
        resp = client.post("https://api.tavily.com/search", json={
            "api_key": api_key, "query": query, "max_results": max(1, min(limit, 10)),
            "search_depth": "basic", "include_answer": False,
        })
        resp.raise_for_status()
        data = resp.json()
    return [{
        "title": str(item.get("title") or item.get("url") or "")[:200],
        "snippet": str(item.get("content") or "")[:500],
        "link": str(item.get("url") or ""),
        "source": "Tavily",
        "published_at": str(item.get("published_date") or ""),
    } for item in (data.get("results") or []) if item.get("url")][:limit]


def _search_brave(query: str, limit: int, timeout: float, api_key: str) -> list[dict[str, Any]]:
    if not api_key:
        raise ValueError("未配置 Brave Search API Key")
    with _client(timeout) as client:
        resp = client.get("https://api.search.brave.com/res/v1/web/search", params={
            "q": query, "count": max(1, min(limit, 10)),
        }, headers={"Accept": "application/json", "X-Subscription-Token": api_key})
        resp.raise_for_status()
        data = resp.json()
    out: list[dict[str, Any]] = []
    for item in (data.get("web") or {}).get("results") or []:
        link = str(item.get("url") or "").strip()
        if not link:
            continue
        out.append({
            "title": str(item.get("title") or link)[:200],
            "snippet": _strip_html(item.get("description") or ""),
            "link": link,
            "source": "Brave Search",
            "published_at": str(item.get("age") or ""),
        })
        if len(out) >= limit:
            break
    return out


def _search_serper(query: str, limit: int, timeout: float, api_key: str) -> list[dict[str, Any]]:
    if not api_key:
        raise ValueError("未配置 Serper API Key")
    with _client(timeout) as client:
        resp = client.post("https://google.serper.dev/search", json={
            "q": query, "num": max(1, min(limit, 10)),
        }, headers={"X-API-KEY": api_key, "Content-Type": "application/json"})
        resp.raise_for_status()
        data = resp.json()
    out: list[dict[str, Any]] = []
    for item in data.get("organic") or []:
        link = str(item.get("link") or "").strip()
        if not link:
            continue
        out.append({
            "title": str(item.get("title") or link)[:200],
            "snippet": str(item.get("snippet") or "")[:500],
            "link": link,
            "source": "Serper",
            "published_at": str(item.get("date") or ""),
        })
        if len(out) >= limit:
            break
    return out


def _github_relevant(query: str) -> bool:
    q = (query or "").lower()
    if re.search(r"[a-z0-9]", q):
        return True
    tech = ("人工智能", "大模型", "模型", "算法", "编程", "代码", "开源", "项目", "框架", "软件", "开发", "接口", "数据库", "搜索", "引擎", "python", "java", "docker", "sql", "llm", "github")
    return any(k in q for k in tech)


def _search_provider(pid: str, query: str, limit: int, timeout: float) -> tuple[list[dict[str, Any]], str, float]:
    started = time.perf_counter()
    cfg = _provider_config(pid)
    try:
        if pid == "github" and not _github_relevant(query):
            return [], "", 0.0
        if pid == "wikipedia":
            results = _search_wikipedia(query, limit, timeout, cfg["base_url"])
        elif pid == "github":
            results = _search_github(query, limit, timeout, cfg["api_key"])
        elif pid == "duckduckgo":
            results = _search_duckduckgo(query, limit, timeout)
        elif pid == "searxng":
            results = _search_searxng(query, limit, timeout, cfg["base_url"])
        elif pid == "tavily":
            results = _search_tavily(query, limit, timeout, cfg["api_key"])
        elif pid == "brave":
            results = _search_brave(query, limit, timeout, cfg["api_key"])
        elif pid == "serper":
            results = _search_serper(query, limit, timeout, cfg["api_key"])
        else:
            raise ValueError(f"未知在线搜索提供方：{pid}")
        return results, "", round((time.perf_counter() - started) * 1000, 1)
    except Exception as exc:
        return [], str(exc)[:240], round((time.perf_counter() - started) * 1000, 1)


def _resolve_providers(providers: str | list[str] | None) -> list[str]:
    if providers is None or providers == "" or providers == []:
        return enabled_provider_ids()
    if isinstance(providers, str):
        raw = [x.strip() for x in providers.split(",") if x.strip()]
    else:
        raw = [str(x).strip() for x in providers if str(x).strip()]
    out: list[str] = []
    for pid in raw:
        if pid not in PROVIDER_BY_ID:
            raise ValueError(f"未知在线搜索提供方：{pid}")
        if pid not in out:
            out.append(pid)
    return out


def _bigrams(text: str) -> set[str]:
    s = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(text or "").lower())
    out: set[str] = set()
    for i in range(len(s) - 1):
        bg = s[i:i + 2]
        if any(ch.isdigit() for ch in bg):
            continue
        out.add(bg)
    return out


def _relevance_ok(query: str, item: dict[str, Any]) -> bool:
    q = _bigrams(query)
    if not q:
        return True
    text = " ".join([str(item.get("title") or ""), str(item.get("snippet") or ""), str(item.get("link") or "")])
    return bool(q & _bigrams(text))


def _entry(pid: str, item: dict[str, Any], rank: int, score: float) -> dict[str, Any]:
    defn = PROVIDER_BY_ID[pid]
    link = str(item.get("link") or "").strip()
    rid = "web:" + hashlib.sha1(link.encode("utf-8")).hexdigest()[:12]
    source = str(item.get("source") or defn["name"])
    return {
        "id": rid, "kind": "web", "kind_label": "互联网",
        "title": str(item.get("title") or link)[:200],
        "snippet": str(item.get("snippet") or "")[:500],
        "pack_id": "web", "scenario": source, "category": "互联网搜索",
        "tags": [x for x in dict.fromkeys([defn["name"], source]) if x],
        "link": link, "link_type": "external", "action": "external", "question": "",
        "meta": {"provider": pid, "provider_name": defn["name"], "rank": rank},
        "provider": pid, "provider_name": defn["name"], "source": source,
        "published_at": str(item.get("published_at") or ""), "score": round(score, 2),
    }


def search_web(query: str, *, providers: str | list[str] | None = None, limit: int = 8, timeout: float = 6.0) -> dict[str, Any]:
    started = time.perf_counter()
    q = (query or "").strip()
    if not q:
        return {"enabled": enabled(), "results": [], "providers": {}, "took_ms": 0.0}
    if not enabled():
        return {"enabled": False, "results": [], "providers": {}, "took_ms": round((time.perf_counter() - started) * 1000, 1)}
    selected = _resolve_providers(providers)
    stats: dict[str, dict[str, Any]] = {}
    raw: list[tuple[str, int, dict[str, Any]]] = []
    if selected:
        with ThreadPoolExecutor(max_workers=min(7, len(selected))) as pool:
            futures = [pool.submit(_search_provider, pid, q, limit, timeout) for pid in selected]
            for pid, fut in zip(selected, futures):
                results, err, latency = fut.result()
                stats[pid] = {"ok": not err, "count": len(results), "latency_ms": latency, "error": err}
                for idx, item in enumerate(results):
                    raw.append((pid, idx, item))
    seen: set[str] = set()
    merged: list[dict[str, Any]] = []
    kept: dict[str, int] = {}
    order = {pid: i for i, pid in enumerate(selected)}
    raw.sort(key=lambda x: (x[1], order.get(x[0], 99)))
    for pid, idx, item in raw:
        link = str(item.get("link") or "").strip()
        if not link or link in seen or not _relevance_ok(q, item):
            continue
        seen.add(link)
        score = max(5.0, 20.0 - len(merged) * 1.5)
        merged.append(_entry(pid, item, idx, score))
        kept[pid] = kept.get(pid, 0) + 1
        if len(merged) >= max(1, min(limit, 30)):
            break
    for pid, st in stats.items():
        st["raw_count"] = st["count"]
        st["count"] = kept.get(pid, 0)
    return {"enabled": True, "results": merged, "providers": stats, "took_ms": round((time.perf_counter() - started) * 1000, 1)}


def search_web_hits(query: str, *, limit: int = 8, timeout: float = 6.0) -> tuple[list[tuple[dict[str, Any], float]], dict[str, Any]]:
    data = search_web(query, limit=limit, timeout=timeout)
    hits = [(item, float(item.get("score") or 0)) for item in data["results"]]
    return hits, {"providers": data["providers"], "enabled": data["enabled"]}


def test_provider(pid: str) -> dict[str, Any]:
    if pid not in PROVIDER_BY_ID:
        raise ValueError(f"未知在线搜索提供方：{pid}")
    results, err, latency = _search_provider(pid, "西安 人工智能", 3, 8.0)
    return {
        "ok": not err and len(results) > 0, "provider": pid, "count": len(results),
        "latency_ms": latency, "error": err, "sample": results[:1],
    }


def rewrite_queries(query: str) -> list[str]:
    s = llm.get_llm_settings()
    if not s["available"]:
        return [query]
    try:
        content = llm.chat([
            {"role": "system", "content": "你是搜索查询改写器。把用户问题改写成 1-3 条适合搜索引擎的查询，保留关键实体、时间与限定词，不要回答问题。只输出 JSON 数组，例如 [\"查询1\",\"查询2\"]。"},
            {"role": "user", "content": query},
        ], temperature=0.2, max_tokens=200, timeout=25)
        text = content.strip()
        start, end = text.find("["), text.rfind("]")
        if start >= 0 and end > start:
            arr = json.loads(text[start:end + 1])
            out = [str(x).strip() for x in arr if str(x).strip()]
            if out:
                return out[:3]
    except Exception:
        pass
    return [query]


def summarize_results(query: str, results: list[dict[str, Any]]) -> str:
    s = llm.get_llm_settings()
    if not s["available"] or not results:
        return ""
    lines = []
    for i, r in enumerate(results[:6], 1):
        lines.append(f"[{i}] {r.get('title', '')}\n{(r.get('snippet') or '')[:300]}\n{r.get('link', '')}")
    try:
        return llm.chat([
            {"role": "system", "content": "你是搜索助手。根据给出的网页搜索结果，用中文写 2-4 句摘要，引用来源编号如 [1][2]；只使用给定结果，不要编造。"},
            {"role": "user", "content": f"问题：{query}\n\n搜索结果：\n" + "\n\n".join(lines)},
        ], temperature=0.2, max_tokens=500, timeout=30).strip()
    except Exception:
        return ""


def search_online(query: str, *, providers: str | list[str] | None = None, limit: int = 8, timeout: float = 6.0, rewrite: bool = False, summarize: bool = False) -> dict[str, Any]:
    started = time.perf_counter()
    q = (query or "").strip()
    if not q:
        return {"query": query, "rewritten_queries": [], "enabled": enabled(), "total": 0, "results": [], "providers": {}, "summary": "", "took_ms": 0.0}
    queries = rewrite_queries(q) if rewrite else [q]
    merged: list[dict[str, Any]] = []
    seen: set[str] = set()
    stats: dict[str, dict[str, Any]] = {}
    for subq in queries:
        data = search_web(subq, providers=providers, limit=limit, timeout=timeout)
        for pid, st in data["providers"].items():
            cur = stats.setdefault(pid, {"ok": True, "count": 0, "latency_ms": 0.0, "error": ""})
            cur["count"] += int(st.get("count") or 0)
            cur["latency_ms"] = max(float(cur["latency_ms"]), float(st.get("latency_ms") or 0))
            cur["ok"] = bool(cur["ok"] and st.get("ok"))
            cur["error"] = cur["error"] or str(st.get("error") or "")
        for item in data["results"]:
            link = item.get("link") or ""
            if link in seen:
                continue
            seen.add(link)
            merged.append(item)
    merged.sort(key=lambda x: -float(x.get("score") or 0))
    merged = merged[: max(1, min(limit, 30))]
    summary = summarize_results(q, merged[:6]) if summarize else ""
    return {
        "query": q, "rewritten_queries": queries, "enabled": enabled(),
        "total": len(merged), "results": merged, "providers": stats,
        "summary": summary, "took_ms": round((time.perf_counter() - started) * 1000, 1),
    }
