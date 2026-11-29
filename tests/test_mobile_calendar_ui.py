"""הדגשת שורת אירוע ביום, זום-פאן, וחץ כותרת — בלי דפדפן."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EVENT_RENDER = REPO / "app/static/js/calendar/event-render.js"
DAY_AGENDA = REPO / "app/static/js/calendar/day-agenda.js"
CONTEXT_MENU = REPO / "app/static/js/events/context-menu.js"
CALENDAR_CSS = REPO / "app/static/css/components/calendar.css"


def _color_helpers_js() -> str:
    src = EVENT_RENDER.read_text(encoding="utf-8")
    start = src.index("const EVENT_COLOR_RGB")
    end = src.index("function getMultiDaySegmentRole")
    return src[start:end]


def _eval_color_cases(cases: list[dict]) -> list:
    script = (
        _color_helpers_js()
        + "const cases = "
        + json.dumps(cases)
        + """;
const out = cases.map((item) => ({
    color: resolveEventColor(item.event, item.people),
    fill: eventChipFill(item.event, item.alpha, item.people),
    rgba: getColorRGBA(item.event && item.event.color, item.alpha),
}));
process.stdout.write(JSON.stringify(out));
"""
    )
    result = subprocess.run(
        ["node", "-e", script],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def test_resolve_event_color_matches_chip_and_person_shift():
    out = _eval_color_cases([
        {"event": {"color": "green"}, "alpha": 0.4},
        {"event": {"color": "yellow"}, "alpha": 1},
        {
            "event": {"is_shift": 1, "shift_person_id": 7},
            "people": [{"id": 7, "color": "orange"}],
            "alpha": 1,
        },
        {"event": {"title": "בלי צבע"}, "alpha": 1},
        {"event": {"color": "#00ffff"}, "alpha": 1},
    ])
    assert out[0]["color"] == "green"
    assert out[0]["fill"] == "rgba(0, 128, 0, 0.4)"
    assert out[1]["color"] == "yellow"
    assert out[1]["fill"] == "rgba(255, 255, 0, 1)"
    assert out[2]["color"] == "orange"
    assert out[2]["fill"] == "rgba(255, 165, 0, 1)"
    assert out[3]["color"] == ""
    assert out[3]["fill"] == ""
    assert out[4]["color"] == "#00ffff"
    assert out[4]["fill"] == "rgba(0, 255, 255, 1)"


def _chip_html_js() -> str:
    src = EVENT_RENDER.read_text(encoding="utf-8")
    start = src.index("const EVENT_COLOR_RGB")
    end = src.index("function jewishEventHtml")
    return src[start:end]


def test_holiday_chips_wrap_to_two_lines_like_user_events():
    css = CALENDAR_CSS.read_text(encoding="utf-8")
    render = EVENT_RENDER.read_text(encoding="utf-8")
    holiday_block = css.split(".jewish-events-container .holiday")[1][:700]
    assert "-webkit-line-clamp: 2" in holiday_block
    assert "white-space: normal" in holiday_block
    assert ".holiday.is-one-line" in css
    assert "first.matches('.holiday, .parasha, .fast')" in render


def test_desktop_timed_chips_drop_leading_zero_and_wrap():
    render = EVENT_RENDER.read_text(encoding="utf-8")
    css = CALENDAR_CSS.read_text(encoding="utf-8")
    dark = (REPO / "app/static/css/components/dark-theme.css").read_text(encoding="utf-8")
    script = (
        _chip_html_js()
        + """
const cases = [
  { time: '08:00', title: 'לסדר ארון וחדר ילדים' },
  { time: '17:30', title: 'ערב עם נעמי' },
  { time: '00:05', title: 'לילה' },
  { time: '9:15', title: 'בוקר' },
  { time: '07:30', end_time: '09:30', title: 'ישבצ' },
  { title: 'כל היום' },
];
const out = cases.map((ev) => ({
  html: buildEventItemHtml(ev),
  label: eventTimeLabel(ev),
  clock: formatChipTime(ev.time || ''),
  range: formatEventTimeRange(ev),
}));
process.stdout.write(JSON.stringify(out));
"""
    )
    result = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True)
    out = json.loads(result.stdout)
    morning, evening, night, single, ranged, all_day = out
    assert morning["clock"] == "8:00"
    assert evening["clock"] == "17:30"
    assert night["clock"] == "0:05"
    assert single["clock"] == "9:15"
    assert "08:00" not in morning["html"]
    assert 'class="event-time">8:00</span>' in morning["html"]
    assert "event-timed" in morning["html"]
    assert " - " not in morning["html"]
    assert 'class="event-sep"> </span>' in morning["html"]
    assert morning["label"] == "8:00 לסדר ארון וחדר ילדים"
    assert evening["label"] == "17:30 ערב עם נעמי"
    assert ranged["range"] == "07:30-09:30"
    assert 'class="event-time">07:30-09:30</span>' in ranged["html"]
    assert ranged["label"] == "07:30-09:30 ישבצ"
    assert "event-timed" not in all_day["html"]
    assert "event-time" not in all_day["html"]
    assert all_day["label"] == "כל היום"
    assert "function formatChipTime" in render

    phone = css.split("@media (max-width: 480px)", 1)[1].split("@media", 1)[0]
    assert ".event-time" in phone
    assert ".event-sep" in phone
    assert "display: none" in phone.split(".event-time", 1)[1][:180]

    desktop = css.split("@media (min-width: 481px)")[-1].split("@media", 1)[0]
    timed = desktop.split(".day-content .event-item.event-timed", 1)[1]
    assert "-webkit-line-clamp: 2" in timed
    assert "white-space: normal" in timed
    assert "#6b7280" in timed
    assert 'html[data-cal-density="compact"] .event-item' in desktop
    assert ".event-item.event-timed:not(.event-uncolored) .event-time" in dark
    assert "#4b5563" in dark
    assert ".event-item.event-uncolored .event-time" in dark


def test_agenda_row_reuses_event_chip_color_helpers():
    agenda = DAY_AGENDA.read_text(encoding="utf-8")
    render = EVENT_RENDER.read_text(encoding="utf-8")
    assert "function resolveEventColor" in render
    assert "function eventChipFill" in render
    assert "eventChipFill(ev)" in agenda
    assert "agenda-highlight" in agenda
    # העיגול נשאר כמו קודם — רק לפי event.color
    assert "getColorRGBA(ev.color)" in agenda
    assert "eventChipFill(ev, 1)" not in agenda


def test_agenda_description_shows_full_multiline_note():
    agenda = DAY_AGENDA.read_text(encoding="utf-8")
    render = EVENT_RENDER.read_text(encoding="utf-8")
    css = CALENDAR_CSS.read_text(encoding="utf-8")
    start = render.index("function escapeHtml")
    end = render.index("const REPEAT_ICON_SVG")
    script = (
        render[start:end]
        + agenda[agenda.index("function agendaDescriptionHtml"):agenda.index("function renderDayAgenda")]
        + """
const cases = [
  { description: '' },
  { description: '   \\n  ' },
  { description: 'פגישה קצרה' },
  { description: 'שורה\\nשנייה  <b>x</b>' },
];
const out = cases.map((ev) => agendaDescriptionHtml(ev));
process.stdout.write(JSON.stringify(out));
"""
    )
    result = subprocess.run(["node", "-e", script], check=True, capture_output=True, text=True)
    empty, spaces, short, multiline = json.loads(result.stdout)
    assert empty == ""
    assert spaces == ""
    assert short == ' <span class="agenda-desc">פגישה קצרה</span>'
    assert multiline == ' <span class="agenda-desc">שורה\nשנייה  &lt;b&gt;x&lt;/b&gt;</span>'
    assert "…" not in short and "..." not in short
    assert "agenda-text has-desc" in agenda
    assert "agendaDescriptionHtml(ev)" in agenda
    desc_block = css.split(".agenda-text.has-desc", 1)[1].split(".agenda-desc", 1)[0]
    assert "text-overflow: ellipsis" not in desc_block
    assert "white-space: nowrap" not in desc_block
    agenda_desc = css.split(".agenda-desc {", 1)[1].split("}", 1)[0]
    assert "pre-wrap" in agenda_desc
    assert "overflow-wrap: anywhere" in agenda_desc
    assert "font-weight: 300" in css


def test_page_zoom_skips_custom_gestures_and_allows_pan(client):
    agenda = DAY_AGENDA.read_text(encoding="utf-8")
    menu = CONTEXT_MENU.read_text(encoding="utf-8")
    css = CALENDAR_CSS.read_text(encoding="utf-8")
    html = client.get("/").get_data(as_text=True)

    assert "function isPageZoomed" in agenda
    assert "visualViewport" in agenda
    assert "vv.scale > 1.01" in agenda
    assert "if (isPageZoomed())" in agenda
    assert "is-page-zoomed" in agenda
    assert "isPageZoomed()" in menu
    assert "touch-action: pan-x pan-y pinch-zoom" in css
    assert "html.is-page-zoomed .agenda-resize" in css
    # PR #21 השאיר overscroll-behavior:contain על הסטרים, וזה בלע את הפאן האופקי
    assert "overscroll-behavior: auto" in css
    assert "overflow: clip" not in css
    assert "html.is-page-zoomed:has(.infinite-calendar)" in css
    assert "html.is-page-zoomed body:has(.infinite-calendar)" in css
    assert 'name="viewport" content="width=device-width, initial-scale=1.0"' in html
    assert "user-scalable=no" not in html
    assert "maximum-scale" not in html
    assert "header-collapse-chevron" in html
    assert "header-collapse-grip" not in html
    assert "header-collapse-arrow" not in html
    # המפריד התחתון נשאר בר גרירה
    assert "agenda-resize-grip" in html
    assert 'id="agenda-resize"' in html


def test_phone_multi_day_spacer_matches_chip_box():
    css = CALENDAR_CSS.read_text(encoding="utf-8")
    render = EVENT_RENDER.read_text(encoding="utf-8")
    phone = css.split("@media (max-width: 480px)", 1)[1].split("@media", 1)[0]
    spacer = phone.split(".multi-day-rail .event-lane-spacer {", 1)[1].split("}", 1)[0]
    assert "font-size: 0.65rem" in spacer
    assert "line-height: 1.2" in spacer
    assert "padding: 0 1px" in spacer
    assert "margin: 0" in spacer
    assert "border: 1px solid transparent" in spacer
    assert 'content: "\\00a0"' in phone
    assert "event-lane-spacer" in render
    assert "flex: 0 0 auto" in css
