import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="zhiwen_test_")
os.environ["ZHIWEN_DATA_DIR"] = _TMP
os.environ["ZHIWEN_ONLINE_SEARCH"] = "0"

import pytest  # noqa: E402

from app import seed_app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def seeded():
    seed_app.seed_app(force_demo_data=True)
    yield
