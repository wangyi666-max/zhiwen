#!/usr/bin/env python3
"""Concurrent load test for ZhiWen ask/search endpoints.

Starts an isolated temp server by default (never touches data/app.db), or use
--base http://127.0.0.1:8000 to test an existing instance.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import shutil
import statistics
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from e2e_verify import Server  # noqa: E402


def one_request(base: str, path: str, payload: dict, timeout: float) -> tuple[int, float, str]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(base + path, data=data, method="POST", headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            elapsed = (time.perf_counter() - t0) * 1000
            body = json.loads(raw.decode("utf-8")) if raw else {}
            ok = resp.status == 200 and body.get("status") == "ok"
            return (200 if ok else 500), elapsed, "" if ok else str(body)[:120]
    except urllib.error.HTTPError as exc:
        return exc.code, (time.perf_counter() - t0) * 1000, exc.read().decode("utf-8", errors="replace")[:120]
    except Exception as exc:
        return 0, (time.perf_counter() - t0) * 1000, str(exc)[:120]


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((p / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="", help="existing server base URL; omit to start temp server")
    parser.add_argument("--requests", type=int, default=200)
    parser.add_argument("--workers", type=int, default=20)
    parser.add_argument("--question", default="2026年各市的报警总数")
    parser.add_argument("--path", default="/api/ask")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--json-out", default="")
    args = parser.parse_args()
    data_dir = None
    server = None
    base = args.base.rstrip("/")
    try:
        if not base:
            data_dir = tempfile.mkdtemp(prefix="zhiwen_load_")
            server = Server(data_dir).start()
            base = server.base
        payload = {"question": args.question, "role_id": "province"}
        if args.path == "/api/search":
            payload = {"query": args.question, "role_id": "province"}
        # warm-up
        one_request(base, args.path, payload, args.timeout)
        started = time.perf_counter()
        results: list[tuple[int, float, str]] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(one_request, base, args.path, payload, args.timeout) for _ in range(args.requests)]
            for fut in concurrent.futures.as_completed(futures):
                results.append(fut.result())
        wall = time.perf_counter() - started
        latencies = [r[1] for r in results]
        errors = [r for r in results if r[0] != 200]
        summary = {
            "base": base, "path": args.path, "requests": args.requests, "workers": args.workers,
            "wall_seconds": round(wall, 2), "qps": round(args.requests / wall, 1) if wall else 0.0,
            "success": len(results) - len(errors), "errors": len(errors),
            "latency_ms": {
                "avg": round(statistics.mean(latencies), 1) if latencies else 0.0,
                "p50": percentile(latencies, 50), "p95": percentile(latencies, 95), "p99": percentile(latencies, 99),
                "max": round(max(latencies), 1) if latencies else 0.0,
            },
            "error_samples": [{"status": r[0], "detail": r[2]} for r in errors[:5]],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0 if not errors else 1
    finally:
        if server:
            server.stop()
        if data_dir:
            shutil.rmtree(data_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
