from __future__ import annotations

import os
from datetime import date
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = Path(os.environ.get("ZHIWEN_DATA_DIR", ROOT_DIR / "data"))
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"
APP_VERSION = "2.11.0"


def _env_int(name: str, default: int) -> int:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


APP_DB_PATH = DATA_DIR / "app.db"
DEMO_DB_PATH = DATA_DIR / "demo_transport.db"
BENCHMARK_PATH = BACKEND_DIR / "app" / "benchmark.json"

MAX_RESULT_ROWS = _env_int("ZHIWEN_MAX_ROWS", 1000)
SQL_TIMEOUT_SECONDS = _env_float("ZHIWEN_SQL_TIMEOUT", 15.0)
LLM_TIMEOUT_SECONDS = _env_float("ZHIWEN_LLM_TIMEOUT", 45.0)

DATA_AS_OF = date(2026, 11, 30)

DEFAULT_LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
DEFAULT_LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
ENV_LLM_API_KEY = os.environ.get("LLM_API_KEY", "")

DEFAULT_ENGINE_MODE = "auto"

EMBED_SECRET = os.environ.get("ZHIWEN_EMBED_SECRET", "")
EMBED_TOKEN_TTL = _env_int("ZHIWEN_EMBED_TTL", 3600)
SEARCH_BENCHMARK_PATH = BACKEND_DIR / "app" / "search_benchmark.json"
PLUGINS_DIR = Path(os.environ.get("ZHIWEN_PLUGINS_DIR", ROOT_DIR / "plugins"))
UPLOADS_DIR = DATA_DIR / "uploads"
PLUGIN_DATA_DIR = DATA_DIR / "plugins"
DOC_MAX_MB = _env_int("ZHIWEN_DOC_MAX_MB", 5)
DOC_MAX_CHARS = _env_int("ZHIWEN_DOC_MAX_CHARS", 200000)
DOC_CHUNK_SIZE = _env_int("ZHIWEN_DOC_CHUNK_SIZE", 600)
DOC_CHUNK_OVERLAP = _env_int("ZHIWEN_DOC_CHUNK_OVERLAP", 80)

# ---- enterprise auth / SSO ----
AUTH_REQUIRED = _env_bool("ZHIWEN_AUTH_REQUIRED")
AUTH_SESSION_SECRET = os.environ.get("ZHIWEN_AUTH_SECRET", "")
AUTH_SESSION_TTL = _env_int("ZHIWEN_AUTH_TTL", 28800)
AUTH_COOKIE_NAME = os.environ.get("ZHIWEN_AUTH_COOKIE", "zhiwen_session")
AUTH_COOKIE_SECURE = _env_bool("ZHIWEN_COOKIE_SECURE")
AUTH_ADMIN_ROLES = [r.strip() for r in os.environ.get("ZHIWEN_ADMIN_ROLES", "admin,platform_admin").split(",") if r.strip()]
PUBLIC_URL = os.environ.get("ZHIWEN_PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/")
CORS_ORIGINS = [o.strip() for o in os.environ.get("ZHIWEN_CORS_ORIGINS", "*").split(",") if o.strip()] or ["*"]
CONNECTOR_ALLOW_PRIVATE = _env_bool("ZHIWEN_CONNECTOR_ALLOW_PRIVATE")
CONNECTOR_ALLOW_HOSTS = [h.strip().lower() for h in os.environ.get("ZHIWEN_CONNECTOR_ALLOW_HOSTS", "").split(",") if h.strip()]

OIDC_ISSUER = os.environ.get("ZHIWEN_OIDC_ISSUER", "").rstrip("/")
OIDC_CLIENT_ID = os.environ.get("ZHIWEN_OIDC_CLIENT_ID", "")
OIDC_CLIENT_SECRET = os.environ.get("ZHIWEN_OIDC_CLIENT_SECRET", "")
OIDC_REDIRECT_URI = os.environ.get("ZHIWEN_OIDC_REDIRECT_URI", f"{PUBLIC_URL}/api/auth/oidc/callback")
OIDC_SCOPES = os.environ.get("ZHIWEN_OIDC_SCOPES", "openid profile email")
OIDC_DISCOVERY_URL = os.environ.get("ZHIWEN_OIDC_DISCOVERY_URL", "")
OIDC_ROLE_CLAIM = os.environ.get("ZHIWEN_OIDC_ROLE_CLAIM", "role_id")
OIDC_TENANT_CLAIM = os.environ.get("ZHIWEN_OIDC_TENANT_CLAIM", "tenant_id")
OIDC_PACK_CLAIM = os.environ.get("ZHIWEN_OIDC_PACK_CLAIM", "pack_id")
OIDC_DEFAULT_ROLE = os.environ.get("ZHIWEN_OIDC_DEFAULT_ROLE", "province")
OIDC_DEFAULT_TENANT = os.environ.get("ZHIWEN_OIDC_DEFAULT_TENANT", "default")

SAML_IDP_ENTITY_ID = os.environ.get("ZHIWEN_SAML_IDP_ENTITY_ID", "")
SAML_IDP_SSO_URL = os.environ.get("ZHIWEN_SAML_IDP_SSO_URL", "")
SAML_IDP_X509_CERT = os.environ.get("ZHIWEN_SAML_IDP_X509_CERT", "")
SAML_SP_ENTITY_ID = os.environ.get("ZHIWEN_SAML_SP_ENTITY_ID", f"{PUBLIC_URL}/api/auth/saml/metadata")
SAML_ACS_URL = os.environ.get("ZHIWEN_SAML_ACS_URL", f"{PUBLIC_URL}/api/auth/saml/acs")
SAML_DEFAULT_ROLE = os.environ.get("ZHIWEN_SAML_DEFAULT_ROLE", "province")
SAML_DEFAULT_TENANT = os.environ.get("ZHIWEN_SAML_DEFAULT_TENANT", "default")
SAML_CLOCK_SKEW = _env_int("ZHIWEN_SAML_CLOCK_SKEW", 120)

# ---- MCP OAuth ----
MCP_OAUTH_CLIENT_ID = os.environ.get("ZHIWEN_MCP_CLIENT_ID", "")
MCP_OAUTH_CLIENT_SECRET = os.environ.get("ZHIWEN_MCP_CLIENT_SECRET", "")
MCP_OAUTH_TOKEN_TTL = _env_int("ZHIWEN_MCP_TOKEN_TTL", 3600)
MCP_REQUIRE_AUTH = _env_bool("ZHIWEN_MCP_REQUIRE_AUTH")

# ---- JimuReport side-by-side integration ----
JIMUREPORT_URL = os.environ.get("ZHIWEN_JIMUREPORT_URL", "")
JIMUREPORT_PUBLIC_URL = os.environ.get("ZHIWEN_JIMUREPORT_PUBLIC_URL", "")
JIMUREPORT_REPORT_ID = os.environ.get("ZHIWEN_JIMUREPORT_REPORT_ID", "")
