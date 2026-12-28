"""כפתור + בסרגל נפתח על היום הנבחר בלוח, לא תמיד על היום."""
from __future__ import annotations

import datetime as dt
import json
import logging
import re
import subprocess
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
AGENDA_JS = REPO / "app/static/js/calendar/day-agenda.js"
SCRIPT_JS = REPO / "app/static/js/script.js"
MODAL_JS = REPO / "app/static/js/events/quick-event-modal.js"
INDEX = REPO / "app/templates/index.html"
EVENTS_LIST = REPO / "app/templates/events_list.html"


def _src(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_toolbar_plus_uses_selected_day_helper():
    agenda = _src(AGENDA_JS)
    script = _src(SCRIPT_JS)
    modal = _src(MODAL_JS)
    index = _src(INDEX)
    listing = _src(EVENTS_LIST)

    assert "function defaultNewEventDate(" in agenda
    assert "infiniteCalendar.agendaDate" in agenda.split("function defaultNewEventDate(", 1)[1].split(
        "function selectAgendaDay(", 1
    )[0]
    assert "getTodayDateStr()" in agenda.split("function defaultNewEventDate(", 1)[1].split(
        "function selectAgendaDay(", 1
    )[0]

    plus = script.split("addEventFromCalendarBtn", 1)[1].split("});", 1)[0]
    assert "defaultNewEventDate()" in plus
    assert "openQuickEventModal(dateStr)" in plus
    assert "openQuickEventModal(typeof getTodayDateStr" not in plus

    add = agenda.split("day-agenda-add", 1)[1].split("});", 1)[0]
    assert "openQuickEventModal(defaultNewEventDate())" in add
    assert "infiniteCalendar.agendaDate || getTodayDateStr()" not in add

    click = modal.split("calendarRoot.addEventListener('click'", 1)[1].split(
        "calendarRoot.addEventListener('dblclick'", 1
    )[0]
    assert "if (cell && (compact || desktopAgenda))" not in click
    assert "if (cell)" in click
    assert "selectAgendaDay(cell.getAttribute('data-date'))" in click

    assert 'id="addEventFromCalendarBtn"' in index
    assert index.count('id="addEventFromCalendarBtn"') == 1
    assert "fab" not in index.lower()
    assert 'id="addEventFromListBtn"' in listing
    # רשימת אירועים בלי לוח — נשארת על היום
    list_plus = listing.split("addEventFromListBtn", 1)[1].split("});", 1)[0]
    assert "getTodayDateStr()" in list_plus
    assert "defaultNewEventDate" not in list_plus
    # אין קיצור מקלדת n / + להוספת אירוע
    assert "event.key === 'n'" not in script
    assert "event.key === '+'" not in script
    assert "event.key === 'n'" not in modal
    assert "event.key === '+'" not in modal


def test_default_new_event_date_prefers_agenda_then_today():
    agenda = _src(AGENDA_JS)
    start = agenda.index("function defaultNewEventDate(")
    end = agenda.index("\nfunction selectAgendaDay(", start)
    fn = agenda[start:end]
    harness = (
        "function getTodayDateStr() { return '2026-12-28'; }\n"
        "function formatDate() { return 'formatted-today'; }\n"
        "let infiniteCalendar = { agendaDate: '2026-12-31' };\n"
        + fn
        + """
const out = {
    selected: defaultNewEventDate(),
};
infiniteCalendar.agendaDate = '';
out.empty = defaultNewEventDate();
infiniteCalendar.agendaDate = null;
out.nullish = defaultNewEventDate();
infiniteCalendar = undefined;
out.missingCal = defaultNewEventDate();
console.log(JSON.stringify(out));
"""
    )
    result = subprocess.run(
        ["node", "-e", harness],
        check=True,
        capture_output=True,
        text=True,
    )
    out = json.loads(result.stdout)
    assert out == {
        "selected": "2026-12-31",
        "empty": "2026-12-28",
        "nullish": "2026-12-28",
        "missingCal": "2026-12-28",
    }


@pytest.fixture(autouse=True)
def _quiet_app_logs():
    log = logging.getLogger("app")
    previous = log.level
    log.setLevel(logging.WARNING)
    yield
    log.setLevel(previous)


@pytest.fixture(scope="module")
def live_server(app):
    pytest.importorskip("playwright.sync_api")
    from werkzeug.serving import make_server

    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()


def _hebrew(client, iso: str) -> dict:
    response = client.get(f"/api/hebrew-date/{iso}")
    assert response.status_code == 200, response.get_json()
    return response.get_json()


def _greg_short(iso: str) -> str:
    year, month, day = iso.split("-")
    return f"{int(day)}/{int(month)}"


def _heb_short(hebrew_date: str) -> str:
    text = hebrew_date.strip()
    text = re.sub(r"\s+\d{3,4}$", "", text)
    text = re.sub(r"\s+ה?'?[\u05d0-\u05ea]+\"?[\u05d0-\u05ea]*$", "", text)
    return text.strip()


def _wait_calendar(page):
    page.wait_for_selector(".infinite-calendar:not(.is-booting)", timeout=20000)
    page.wait_for_selector("td[data-date]", timeout=10000)


def _hide_modal(page):
    page.evaluate(
        """() => new Promise((resolve) => {
        const el = document.getElementById('quickEventModal');
        const inst = bootstrap.Modal.getOrCreateInstance(el);
        el.addEventListener('hidden.bs.modal', () => resolve(true), { once: true });
        const hide = () => inst.hide();
        if (inst._isTransitioning) {
            el.addEventListener('shown.bs.modal', hide, { once: true });
        } else {
            hide();
        }
    })"""
    )


def _open_plus(page):
    page.click("#addEventFromCalendarBtn")
    page.wait_for_selector("#quickEventModal.show", timeout=5000)


def _assert_modal_for(page, client, iso: str):
    info = _hebrew(client, iso)
    greg_short = _greg_short(iso)
    heb_short = _heb_short(info["hebrew_date"])
    page.wait_for_function(
        """({ iso, year, month, day }) => {
            const greg = document.getElementById('quick_gregorian_date');
            const heb = document.getElementById('quick_hebrew_date');
            const hDay = document.getElementById('quick_hebrew_day');
            const hMonth = document.getElementById('quick_hebrew_month');
            const hYear = document.getElementById('quick_hebrew_year');
            return Boolean(
                greg && greg.value === iso
                && heb && heb.value
                && hDay && hDay.value === String(day)
                && hMonth && hMonth.value === String(month)
                && hYear && hYear.value === String(year)
            );
        }""",
        arg={
            "iso": iso,
            "year": info["year"],
            "month": info["month"],
            "day": info["day"],
        },
        timeout=8000,
    )
    assert page.input_value("#quick_gregorian_date") == iso
    assert page.input_value("#quick_hebrew_date") == info["hebrew_date"]
    assert page.input_value("#quick_hebrew_day") == str(info["day"])
    assert page.input_value("#quick_hebrew_month") == str(info["month"])
    assert page.input_value("#quick_hebrew_year") == str(info["year"])
    title = page.text_content("#quickEventModalLabel") or ""
    assert title.startswith("אירוע חדש")
    assert greg_short in title
    assert heb_short in title


def test_toolbar_plus_prefills_selected_day(live_server, client):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    today = dt.date.today()
    selected = (today + dt.timedelta(days=3)).isoformat()
    today_iso = today.isoformat()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="he-IL")
        try:
            page.goto(live_server + "/", wait_until="domcontentloaded")
            _wait_calendar(page)

            page.click(f'td[data-date="{selected}"] .gregorian-date')
            page.wait_for_function(
                """(day) => {
                    const cell = document.querySelector(`td[data-date="${day}"]`);
                    return cell && cell.classList.contains('is-agenda-day')
                        && infiniteCalendar.agendaDate === day;
                }""",
                arg=selected,
            )

            _open_plus(page)
            _assert_modal_for(page, client, selected)
            _hide_modal(page)

            # סגירת פאנל היום לא מוחקת את הבחירה
            page.click("#day-agenda-toggle")
            page.wait_for_function(
                """() => document.querySelector('.infinite-calendar')
                    .classList.contains('is-agenda-collapsed')"""
            )
            _open_plus(page)
            _assert_modal_for(page, client, selected)
            _hide_modal(page)

            # בלי בחירה — נופלים להיום
            page.evaluate(
                """() => {
                    infiniteCalendar.agendaDate = '';
                    document.querySelectorAll('td.is-agenda-day').forEach((td) => {
                        td.classList.remove('is-agenda-day');
                    });
                }"""
            )
            _open_plus(page)
            _assert_modal_for(page, client, today_iso)
            _hide_modal(page)

            # «הוסף» בפאנל אחרי בחירה מחדש — אותו תאריך
            page.click("#day-agenda-toggle")
            page.wait_for_function(
                """() => !document.querySelector('.infinite-calendar')
                    .classList.contains('is-agenda-collapsed')"""
            )
            page.click(f'td[data-date="{selected}"] .gregorian-date')
            page.wait_for_function(
                "(day) => infiniteCalendar.agendaDate === day",
                arg=selected,
            )
            page.click("#day-agenda-add")
            page.wait_for_selector("#quickEventModal.show", timeout=5000)
            _assert_modal_for(page, client, selected)
        finally:
            browser.close()


def test_toolbar_plus_uses_selected_day_on_phone(live_server, client):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    selected = (dt.date.today() + dt.timedelta(days=3)).isoformat()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(
            viewport={"width": 390, "height": 844},
            has_touch=True,
            is_mobile=True,
            device_scale_factor=2,
            locale="he-IL",
        )
        try:
            page.goto(live_server + "/", wait_until="domcontentloaded")
            _wait_calendar(page)
            page.evaluate(
                """() => {
                    if (typeof setHeaderCollapsed === 'function') {
                        setHeaderCollapsed(false);
                    }
                }"""
            )
            page.click(f'td[data-date="{selected}"] .gregorian-date')
            page.wait_for_function(
                "(day) => infiniteCalendar.agendaDate === day",
                arg=selected,
            )
            page.wait_for_selector("#addEventFromCalendarBtn", state="visible")
            _open_plus(page)
            _assert_modal_for(page, client, selected)
        finally:
            browser.close()


def test_toolbar_plus_selected_day_in_another_month(live_server, client):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import expect, sync_playwright

    target = dt.date(2027, 3, 15).isoformat()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="he-IL")
        try:
            page.goto(live_server + "/", wait_until="domcontentloaded")
            _wait_calendar(page)
            page.evaluate("async (day) => { await scrollToDate(day, 'center'); }", target)
            page.wait_for_selector(f'td[data-date="{target}"]', timeout=15000)
            page.click(f'td[data-date="{target}"] .gregorian-date')
            page.wait_for_function(
                "(day) => infiniteCalendar.agendaDate === day",
                arg=target,
            )
            _open_plus(page)
            _assert_modal_for(page, client, target)
            expect(page.locator("#quickEventModalLabel")).to_contain_text("15/3")
        finally:
            browser.close()
