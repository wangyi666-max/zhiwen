#!/usr/bin/env python3
"""Local mock JimuReport service for side-by-side integration demos and E2E.

Not the real JimuReport; serves a lightweight report page at /jmreport/view/<id>
so ZhiWen's /jimu iframe integration can be demonstrated without Java/MySQL.
"""
from __future__ import annotations

import argparse
import html
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def page(report_id: str) -> str:
    rid = html.escape(report_id or "rpt-demo")
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>JimuReport Mock · {rid}</title>
<style>body{{font-family:system-ui,'Microsoft YaHei',sans-serif;margin:0;background:#f1f5f9;color:#0f172a}}
header{{background:linear-gradient(120deg,#0e7490,#0891b2);color:#fff;padding:18px 24px}}
header h1{{margin:0;font-size:20px}} header p{{margin:4px 0 0;opacity:.85;font-size:13px}}
main{{padding:20px 24px;display:grid;gap:14px}}
.card{{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:16px 18px;box-shadow:0 6px 18px rgba(15,23,42,.06)}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}}
.kpi{{background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;padding:12px}}
.kpi b{{display:block;font-size:22px;color:#0e7490}} .kpi span{{font-size:12px;color:#64748b}}
table{{width:100%;border-collapse:collapse;font-size:13px}} th,td{{padding:8px 10px;border-bottom:1px solid #e2e8f0;text-align:left}} th{{background:#f8fafc;color:#475569}}
.bar{{height:10px;border-radius:6px;background:linear-gradient(90deg,#0891b2,#22d3ee)}}</style></head>
<body><header><h1>JimuReport Mock · 积木报表并排集成</h1><p>模拟报表服务（真实部署时替换为 JimuReport 独立服务；智问不修改其源码）</p></header>
<main>
<div class="card"><div class="kpis">
<div class="kpi"><b>1,500</b><span>重点营运车辆</span></div>
<div class="kpi"><b>60</b><span>运输企业</span></div>
<div class="kpi"><b>52,553</b><span>报警记录</span></div>
<div class="kpi"><b>92.4%</b><span>终端在线率</span></div>
</div></div>
<div class="card"><h3 style="margin:0 0 10px">报表 {rid} · 各地市报警分布</h3>
<table><thead><tr><th>地市</th><th>报警总数</th><th>处理率</th><th>趋势</th></tr></thead><tbody>
<tr><td>西安市</td><td>13,327</td><td>86.2%</td><td><div class="bar" style="width:86%"></div></td></tr>
<tr><td>咸阳市</td><td>6,068</td><td>84.1%</td><td><div class="bar" style="width:84%"></div></td></tr>
<tr><td>宝鸡市</td><td>5,644</td><td>83.5%</td><td><div class="bar" style="width:83%"></div></td></tr>
<tr><td>渭南市</td><td>4,926</td><td>82.7%</td><td><div class="bar" style="width:82%"></div></td></tr>
</tbody></table></div>
<div class="card"><h3 style="margin:0 0 8px">并排集成说明</h3>
<p style="margin:0;font-size:13px;color:#475569">智问负责搜索/问数/语义层与治理，JimuReport 负责报表设计、打印与大屏呈现；通过独立 iframe 并排集成，遵循 GPLv3 及补充条款。</p></div>
</main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        report_id = path.rsplit("/", 1)[-1] if "/jmreport/view/" in path else "rpt-demo"
        body = page(report_id).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8085)
    args = parser.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"JimuReport mock listening on http://{args.host}:{args.port}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.server_close()


if __name__ == "__main__":
    main()
