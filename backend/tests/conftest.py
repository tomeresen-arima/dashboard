import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///" + tempfile.mkdtemp() + "/t.db"
os.environ["APP_SECRET_KEY"] = "test-secret-key"
os.environ["COOKIE_SECURE"] = "false"

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_ratelimit():
    """Fresh rate-limit buckets per test (register/login limits are per-IP and
    the suite would otherwise trip them cumulatively)."""
    import ratelimit

    ratelimit._buckets.clear()
    yield
    ratelimit._buckets.clear()
