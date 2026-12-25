#!/usr/bin/env python3
"""MCP stdio bridge: forwards newline-delimited JSON-RPC from stdin to ZhiWen HTTP MCP.

Usage:
  ZHIWEN_MCP_URL=http://127.0.0.1:8000/mcp ZHIWEN_MCP_TOKEN=... python scripts/mcp_stdio.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default=os.environ.get("ZHIWEN_MCP_URL", "http://127.0.0.1:8000/mcp"))
    parser.add_argument("--token", default=os.environ.get("ZHIWEN_MCP_TOKEN", ""))
    parser.add_argument("--tenant", default=os.environ.get("ZHIWEN_TENANT_ID", ""))
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if args.token:
        headers["Authorization"] = f"Bearer {args.token}"
    if args.tenant:
        headers["X-Tenant-Id"] = args.tenant
    with httpx.Client(timeout=args.timeout) as client:
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            req_id: Any = None
            try:
                payload = json.loads(raw)
                if isinstance(payload, dict):
                    req_id = payload.get("id")
                resp = client.post(args.url, json=payload, headers=headers)
                if resp.status_code == 202 or not resp.content:
                    continue
                data = resp.json()
                if isinstance(payload, dict) and payload.get("id") is None and isinstance(data, dict) and "error" not in data:
                    continue
                sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
                sys.stdout.flush()
            except Exception as exc:
                err = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": f"stdio bridge error: {exc}"}}
                sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
