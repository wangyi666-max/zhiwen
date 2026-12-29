#!/usr/bin/env bash
# 部署后冒烟检查：健康检查 / 版本 / 搜索 / 决策引擎 / 首页
set -euo pipefail
BASE="${1:-http://127.0.0.1:8000}"
BASE="${BASE%/}"
export PYTHONIOENCODING=utf-8
PY="${ZHIWEN_PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || { echo "python3 not found; set ZHIWEN_PYTHON"; exit 1; }
"$PY" - "$BASE" <<'PY'
import json, re, sys, urllib.parse, urllib.request

base = sys.argv[1]

def get(path: str) -> bytes:
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return r.read()

def jget(path: str):
    return json.loads(get(path).decode("utf-8"))

h = jget("/api/health")
print("health:", h.get("status"), h.get("version"), h.get("data_as_of"))
assert h.get("status") == "ok", h

m = jget("/api/engine/manifest")
print("manifest:", m.get("name"), m.get("version"), "endpoints", len(m.get("endpoints") or []))
assert m.get("version"), m

q = urllib.parse.quote("西安市第一医院")
s = jget("/api/search/multi?q=" + q + "&limit=3")
print("search total:", s.get("total"))
assert (s.get("total") or 0) > 0, s

body = json.dumps({"query": "西安市第一医院", "role_id": "province"}, ensure_ascii=False).encode("utf-8")
req = urllib.request.Request(base + "/api/engine/decide", data=body, headers={"Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=60) as r:
    d = json.loads(r.read().decode("utf-8"))
print("decide:", d.get("decision"), "results", len(d.get("results") or []))
assert d.get("decision") == "search" and len(d.get("results") or []) > 0, d.get("decision")

html = get("/").decode("utf-8", "replace")
mt = re.search(r"<title>([^<]*)</title>", html)
print("title:", mt.group(1) if mt else "(missing)")
assert mt, "missing title"
print("ALL CHECKS PASSED")
PY
