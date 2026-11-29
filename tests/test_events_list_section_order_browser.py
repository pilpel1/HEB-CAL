"""סדר מקטעי רשימת האירועים נגרר ונשמר במכשיר. צריך Chromium."""
from __future__ import annotations

import datetime as dt
import json
import threading
from zoneinfo import ZoneInfo

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

DEFAULT_ORDER = ["future", "today", "past", "recurring"]
MOVED_ORDER = ["past", "future", "today", "recurring"]


@pytest.fixture(scope="module")
def live_server(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()


def _today() -> dt.date:
    return dt.datetime.now(ZoneInfo("Asia/Jerusalem")).date()


def _seed_sections(client) -> None:
    today = _today()
    samples = [
        {
            "title": "אירוע עתיד",
            "gregorian_date": (today + dt.timedelta(days=40)).isoformat(),
            "hebrew_date": "עתיד",
        },
        {
            "title": "אירוע היום",
            "gregorian_date": today.isoformat(),
            "hebrew_date": "היום",
        },
        {
            "title": "אירוע עבר",
            "gregorian_date": (today - dt.timedelta(days=40)).isoformat(),
            "hebrew_date": "עבר",
        },
        {
            "title": "אירוע חוזר",
            "gregorian_date": today.isoformat(),
            "hebrew_date": "חוזר",
            "recurrence_freq": "yearly",
            "recurrence_calendar": "gregorian",
        },
    ]
    for payload in samples:
        created = client.post("/api/events", json=payload)
        assert created.status_code == 200, created.get_json()


def _section_keys(page):
    return page.evaluate(
        """() => [...document.querySelectorAll('#eventsTable > tr.events-section-row')].map((row) => {
            const node = row.querySelector('[data-section]');
            return node ? node.getAttribute('data-section') : null;
        })"""
    )


def _drag_past_to_top(page) -> None:
    page.locator(".events-section-past .events-section-drag-handle").wait_for(
        state="visible", timeout=10000
    )
    moved = page.evaluate(
        """() => {
            const handle = document.querySelector('.events-section-past .events-section-drag-handle');
            const first = document.querySelector('#eventsTable > tr.events-section-row');
            if (!handle || !first) {
                return false;
            }
            handle.scrollIntoView({ block: 'center' });
            const from = handle.getBoundingClientRect();
            const to = first.getBoundingClientRect();
            const pointerId = 1;
            const fire = (type, x, y, buttons) => {
                handle.dispatchEvent(new PointerEvent(type, {
                    bubbles: true,
                    cancelable: true,
                    view: window,
                    pointerId,
                    pointerType: 'mouse',
                    isPrimary: true,
                    button: 0,
                    buttons,
                    clientX: x,
                    clientY: y,
                }));
            };
            const sx = from.left + from.width / 2;
            const sy = from.top + from.height / 2;
            const ex = to.left + to.width / 2;
            const ey = to.top + 4;
            fire('pointerdown', sx, sy, 1);
            fire('pointermove', sx, sy - 24, 1);
            fire('pointermove', ex, ey, 1);
            fire('pointerup', ex, ey, 0);
            return true;
        }"""
    )
    assert moved is True


def _open_list(page, live_server):
    page.goto(live_server + "/events_list", wait_until="domcontentloaded")
    page.wait_for_function("() => typeof loadAllEvents === 'function'")
    page.wait_for_selector("#eventsTable > tr.events-section-row", timeout=15000)


@pytest.mark.parametrize("width,height", [(390, 844), (1280, 800)])
def test_events_list_section_order_persists(live_server, client, width, height):
    """גרירת מקטע משנה סדר, נשמר אחרי רענון, וקיפול עדיין עובד."""
    _seed_sections(client)

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_context(
            viewport={"width": width, "height": height},
            locale="he-IL",
        ).new_page()
        try:
            _open_list(page, live_server)
            assert _section_keys(page) == DEFAULT_ORDER
            prefs_before = json.loads(
                page.evaluate("() => localStorage.getItem('hebCal.eventsListPrefs')")
            )
            assert prefs_before["sectionOrder"] == DEFAULT_ORDER

            _drag_past_to_top(page)
            page.wait_for_function(
                """() => {
                    const keys = [...document.querySelectorAll('#eventsTable > tr.events-section-row')]
                        .map((row) => row.querySelector('[data-section]')?.getAttribute('data-section'));
                    return keys[0] === 'past';
                }"""
            )
            assert _section_keys(page) == MOVED_ORDER

            stored = json.loads(
                page.evaluate("() => localStorage.getItem('hebCal.eventsListPrefs')")
            )
            assert stored["sectionOrder"] == MOVED_ORDER
            assert stored["sectionOpen"]["past"] is False

            page.locator(".events-section-past .events-section-count").click()
            page.wait_for_function(
                """() => document.querySelector('.events-section-past .events-section-details').open === true"""
            )
            assert page.locator("text=אירוע עבר").is_visible()

            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector("#eventsTable > tr.events-section-row", timeout=15000)
            assert _section_keys(page) == MOVED_ORDER
            again = json.loads(
                page.evaluate("() => localStorage.getItem('hebCal.eventsListPrefs')")
            )
            assert again["sectionOrder"] == MOVED_ORDER
            assert page.locator("text=אירוע עתיד").is_visible()
            assert page.locator("text=אירוע חוזר").count() >= 1
        finally:
            browser.close()
