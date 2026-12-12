import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///" + tempfile.mkdtemp() + "/t.db"
os.environ["APP_SECRET_KEY"] = "test-secret-key"
os.environ["COOKIE_SECURE"] = "false"
