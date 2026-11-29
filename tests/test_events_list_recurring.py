"""רשימת אירועים: מקטעים מתקפלים, הצג עוד, והעדפות."""
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
LIST = (REPO / "app/templates/events_list.html").read_text(encoding="utf-8")
TABLE_CSS = (REPO / "app/static/css/components/events-table.css").read_text(encoding="utf-8")


def test_events_list_partitions_sections_chunks_and_persists_prefs():
    assert "hebCal.eventsListPrefs" in LIST
    assert "sectionOpen" in LIST
    assert "sectionVisible" in LIST
    assert "אירועים חוזרים" in LIST
    assert "אירועים שעברו" in LIST
    assert "הצג עוד" in LIST
    assert "eventIsRecurringMaster" in LIST
    assert "partitionEventsList" in LIST
    assert "events-section-details" in LIST
    assert "events-show-more-btn" in LIST
    assert "past: false" in LIST or "past:false" in LIST.replace(" ", "")
    # תאימות להעדפות ישנות
    assert "recurringOpen" in LIST


def test_events_list_section_order_is_saved_with_prefs():
    compact = LIST.replace(" ", "")
    assert "DEFAULT_SECTION_ORDER=['future','today','past','recurring']" in compact
    assert "sectionOrder" in LIST
    assert "normalizeSectionOrder" in LIST
    assert "applyVisibleSectionOrder" in LIST
    assert "bindSectionReorder" in LIST
    assert "events-section-drag-handle" in LIST
    assert "touch-action: none" in TABLE_CSS
    assert ".events-section-drag-handle" in TABLE_CSS
    assert "sectionOrder:sectionOrder.slice()" in compact or "sectionOrder: sectionOrder.slice()" in LIST
    assert "prefs.sectionOrder" in LIST
