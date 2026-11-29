"""נתיב יציב לאירוע מרובה-ימים בטלפון. צריך Chromium."""
from __future__ import annotations

import threading

import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

D9 = "2025-12-09"
D10 = "2025-12-10"
D11 = "2025-12-11"
D13 = "2025-12-13"
D14 = "2025-12-14"


@pytest.fixture(scope="module")
def live_server(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()


def _seed_span(client) -> None:
    samples = [
        ("קייטנות", D9, D10),
        ("חופש במעון", D10, D11),
        ("טיול משפחתי ריבר", D10, D10),
        ("חוצה שבוע", D13, D14),
    ]
    for title, start, end in samples:
        payload = {
            "title": title,
            "gregorian_date": start,
            "hebrew_date": "x",
        }
        if end != start:
            payload["end_date"] = end
        created = client.post("/api/events", json=payload)
        assert created.status_code == 200, created.get_json()


def _lane_probe():
    return """() => {
        function chip(date, title) {
            const td = document.querySelector(`td[data-date="${date}"]`);
            if (!td) return null;
            const el = [...td.querySelectorAll('.multi-day-rail .event-item')]
                .find((node) => (node.getAttribute('title') || '').includes(title));
            if (!el) return null;
            const box = el.getBoundingClientRect();
            const spacer = td.querySelector('.multi-day-rail .event-lane-spacer');
            const spacerBox = spacer ? spacer.getBoundingClientRect() : null;
            return {
                top: box.top,
                height: box.height,
                spacerH: spacerBox ? spacerBox.height : 0,
                railKids: [...td.querySelectorAll('.multi-day-rail > *')]
                    .map((node) => node.className),
            };
        }
        const hofesh10 = chip('2025-12-10', 'חופש במעון');
        const hofesh11 = chip('2025-12-11', 'חופש במעון');
        const kayt9 = chip('2025-12-09', 'קייטנות');
        const kayt10 = chip('2025-12-10', 'קייטנות');
        const cross13 = chip('2025-12-13', 'חוצה שבוע');
        const cross14 = chip('2025-12-14', 'חוצה שבוע');
        const single = document.querySelector(
            'td[data-date="2025-12-10"] .day-content .event-item'
        );
        return {
            vw: window.innerWidth,
            compact: window.matchMedia('(max-width: 480px)').matches,
            density: document.documentElement.dataset.calDensity,
            plusN: !!document.querySelector('td[data-date="2025-12-10"] .cell-more'),
            hofesh10,
            hofesh11,
            kayt9,
            kayt10,
            cross13,
            cross14,
            singleTitle: single ? (single.getAttribute('title') || '').trim() : null,
        };
    }"""


def _open_december(page, live_server):
    page.goto(live_server + "/", wait_until="domcontentloaded")
    page.wait_for_selector(".infinite-calendar:not(.is-booting)", timeout=20000)
    page.evaluate("async () => { await scrollToDate('2025-12-10', 'center'); }")
    page.wait_for_selector('td[data-date="2025-12-10"] .event-item', timeout=15000)
    page.wait_for_selector('td[data-date="2025-12-11"] .event-item', timeout=15000)


@pytest.mark.parametrize("width", [360, 390, 430])
def test_phone_multi_day_stays_on_same_lane(live_server, client, width):
    _seed_span(client)
    phone = {
        "viewport": {"width": width, "height": 844},
        "has_touch": True,
        "is_mobile": True,
        "device_scale_factor": 2,
        "locale": "he-IL",
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(**phone)
            ctx.add_init_script("localStorage.setItem('heb-cal-density', 'comfortable');")
            page = ctx.new_page()
            _open_december(page, live_server)
            info = page.evaluate(_lane_probe())
            ctx.close()
        finally:
            browser.close()

    assert info["compact"] is True, info
    assert info["density"] == "comfortable"
    assert info["plusN"] is False
    assert info["hofesh10"] and info["hofesh11"], info
    assert info["kayt9"] and info["kayt10"], info
    assert abs(info["hofesh10"]["top"] - info["hofesh11"]["top"]) <= 2.5, info
    assert abs(info["kayt9"]["top"] - info["kayt10"]["top"]) <= 2.5, info
    assert abs(info["hofesh10"]["height"] - info["hofesh11"]["height"]) <= 2, info
    assert info["hofesh11"]["spacerH"] > 8
    assert abs(info["hofesh11"]["spacerH"] - info["kayt10"]["height"]) <= 2.5, info
    assert "event-lane-spacer" in info["hofesh11"]["railKids"][0]
    assert info["singleTitle"] and "טיול משפחתי ריבר" in info["singleTitle"]
    assert info["cross13"] and info["cross14"]
    assert info["hofesh10"]["top"] > info["kayt10"]["top"] + 8


def test_phone_compact_keeps_lane_and_plus_n_on_overflow(live_server, client):
    _seed_span(client)
    for title in ("ערב א", "ערב ב", "ערב ג", "ערב ד", "ערב ה"):
        created = client.post("/api/events", json={
            "title": title,
            "gregorian_date": D10,
            "hebrew_date": "x",
            "time": "18:00",
        })
        assert created.status_code == 200

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(
                viewport={"width": 390, "height": 844},
                has_touch=True,
                is_mobile=True,
                device_scale_factor=2,
                locale="he-IL",
            )
            ctx.add_init_script("localStorage.setItem('heb-cal-density', 'compact');")
            page = ctx.new_page()
            _open_december(page, live_server)
            info = page.evaluate(_lane_probe())
            ctx.close()
        finally:
            browser.close()

    assert info["density"] == "compact"
    assert info["plusN"] is True
    assert info["hofesh10"] and info["hofesh11"]
    assert abs(info["hofesh10"]["top"] - info["hofesh11"]["top"]) <= 2.5, info


def test_desktop_multi_day_lanes_still_align(live_server, client):
    _seed_span(client)
    with sync_playwright() as p:
        browser, page = None, None
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(viewport={"width": 1400, "height": 900}, locale="he-IL")
            page = ctx.new_page()
            _open_december(page, live_server)
            info = page.evaluate(_lane_probe())
            ctx.close()
        finally:
            browser.close()

    assert info["compact"] is False
    assert info["hofesh10"] and info["hofesh11"]
    assert abs(info["hofesh10"]["top"] - info["hofesh11"]["top"]) <= 2.5, info
    assert info["plusN"] is False
