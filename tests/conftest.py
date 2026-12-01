"""Pytest fixtures — Flask client + temp SQLite (never data/calendar.db)."""
from __future__ import annotations

import inspect
import os
import tempfile
from pathlib import Path

# חייב לפני כל import מ-app (app/__init__.py מאתחל DB בהעלאה).
_fd, _TEST_DB = tempfile.mkstemp(prefix="heb-cal-pytest-", suffix=".sqlite")
os.close(_fd)
os.environ["DATABASE_PATH"] = _TEST_DB
os.environ["HEB_CAL_UNIT_DIR"] = tempfile.mkdtemp(prefix="heb-cal-pytest-units-")

_REPO_DATA_DB = (Path(__file__).resolve().parent.parent / "data" / "calendar.db").resolve()
assert Path(os.environ["DATABASE_PATH"]).resolve() != _REPO_DATA_DB

from app import app as flask_app  # noqa: E402


import pytest

_CHROMIUM_AVAILABLE = None


def _chromium_available() -> bool:
    """Playwright package can be installed without the Chromium binary."""
    global _CHROMIUM_AVAILABLE
    if _CHROMIUM_AVAILABLE is not None:
        return _CHROMIUM_AVAILABLE
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _CHROMIUM_AVAILABLE = False
        return False
    try:
        with sync_playwright() as playwright:
            path = getattr(playwright.chromium, "executable_path", None)
            _CHROMIUM_AVAILABLE = bool(path) and Path(path).is_file()
    except Exception:
        _CHROMIUM_AVAILABLE = False
    return _CHROMIUM_AVAILABLE


def pytest_collection_modifyitems(config, items):
    """Skip only tests that actually need Chromium, not mixed files' unit tests."""
    if _chromium_available():
        return
    skip = pytest.mark.skip(
        reason="Playwright Chromium not installed (python -m playwright install chromium)"
    )
    for item in items:
        fixturenames = set(getattr(item, "fixturenames", ()))
        if "live_server" in fixturenames:
            item.add_marker(skip)
            continue
        try:
            source = Path(str(item.fspath)).read_text(encoding="utf-8")
        except OSError:
            continue
        preamble = source.split("\ndef ", 1)[0]
        if 'importorskip("playwright' in preamble or "from playwright.sync_api import" in preamble:
            item.add_marker(skip)
            continue
        obj = getattr(item, "obj", None)
        if obj is None:
            continue
        try:
            func_src = inspect.getsource(obj)
        except (OSError, TypeError):
            continue
        if "playwright" in func_src or "sync_playwright" in func_src:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def app():
    flask_app.config.update(TESTING=True)
    return flask_app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def ai_settings_ui(monkeypatch):
    monkeypatch.setenv("HEB_CAL_AI_SETTINGS_UI", "1")


@pytest.fixture(autouse=True)
def _empty_events_table(app):
    """מבודד בדיקות API — מנקה אירועים בין מקרי בדיקה."""
    with app.app_context():
        from app.database import get_db

        db = get_db()
        db.execute("DELETE FROM reminder_sends")
        db.execute("DELETE FROM reminders")
        db.execute("DELETE FROM event_exceptions")
        tables = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "users" in tables:
            db.execute("DELETE FROM users")
        if "reminder_people" in tables:
            db.execute("DELETE FROM reminder_people")
        db.execute("DELETE FROM events")
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'gcal_sources'"
        ).fetchone():
            db.execute("DELETE FROM gcal_sources")
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'bot_sessions'"
        ).fetchone():
            db.execute("DELETE FROM bot_sessions")
        if "mcp_keys" in tables:
            db.execute("DELETE FROM mcp_keys")
        if "oauth_codes" in tables:
            db.execute("DELETE FROM oauth_codes")
        if "oauth_grants" in tables:
            db.execute("DELETE FROM oauth_grants")
        if "oauth_clients" in tables:
            db.execute("DELETE FROM oauth_clients")
        db.execute(
            "DELETE FROM event_colors WHERE lower(color_code) NOT IN ('cyan', 'yellow', 'orange', 'green')"
        )
        db.execute("UPDATE household_settings SET shifts_enabled = 0 WHERE id = 1")
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'live_sync'"
        ).fetchone():
            db.execute(
                "UPDATE live_sync SET revision = 0, origin = NULL, event_ids = '[]', "
                "action = NULL, updated_at = NULL WHERE id = 1"
            )
        db.commit()
    yield
