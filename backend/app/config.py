from __future__ import annotations

import os
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = Path(os.environ.get("ZHIWEN_DATA_DIR", ROOT_DIR / "data"))
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

APP_DB_PATH = DATA_DIR / "app.db"
DEMO_DB_PATH = DATA_DIR / "demo_transport.db"
BENCHMARK_PATH = BACKEND_DIR / "app" / "benchmark.json"

MAX_RESULT_ROWS = int(os.environ.get("ZHIWEN_MAX_ROWS", "1000"))
SQL_TIMEOUT_SECONDS = float(os.environ.get("ZHIWEN_SQL_TIMEOUT", "15"))
LLM_TIMEOUT_SECONDS = float(os.environ.get("ZHIWEN_LLM_TIMEOUT", "45"))

DATA_AS_OF = date(2026, 11, 30)

DEFAULT_LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
DEFAULT_LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
ENV_LLM_API_KEY = os.environ.get("LLM_API_KEY", "")

DEFAULT_ENGINE_MODE = "auto"

EMBED_SECRET = os.environ.get("ZHIWEN_EMBED_SECRET", "")
EMBED_TOKEN_TTL = int(os.environ.get("ZHIWEN_EMBED_TTL", "3600"))
SEARCH_BENCHMARK_PATH = BACKEND_DIR / "app" / "search_benchmark.json"
