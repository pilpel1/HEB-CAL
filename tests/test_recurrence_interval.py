"""חזרה מותאמת: מרווח N, עברי/לועזי, תזכורות, גיבוי, iCal, MCP."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from pyluach.dates import GregorianDate, HebrewDate
from pyluach.hebrewcal import Year

from app.services.recurrence import (
    RecurrenceError,
    clean_recurrence,
    expand_event,
    format_recurrence_label,
    nth_start,
    to_rrule,
)

TZ = ZoneInfo("Asia/Jerusalem")


def _iso(day: date) -> str:
    return day.isoformat()


def _dates(event, **kwargs):
    rows = expand_event(event, kwargs.get("exceptions"), kwargs["start"], kwargs["end"])
    return [row["gregorian_date"] for row in rows]


def _event(anchor: date, freq, calendar_name, **extra):
    heb = GregorianDate(anchor.year, anchor.month, anchor.day).to_heb()
    return {
        "id": extra.pop("id", 1),
        "title": extra.pop("title", "חוזר"),
        "gregorian_date": anchor.isoformat(),
        "hebrew_date": f"{heb.day} {heb.month}",
        "time": extra.pop("time", None),
        "description": "",
        "end_date": extra.pop("end_date", None),
        "color": None,
        "recurrence_freq": freq,
        "recurrence_calendar": calendar_name,
        "recurrence_until": extra.pop("recurrence_until", None),
        "recurrence_count": extra.pop("recurrence_count", None),
        "recurrence_interval": extra.pop("recurrence_interval", 1),
        "reminders": [],
        **extra,
    }


def test_interval_default_and_validation():
    anchor = date(2026, 5, 10)
    rule = clean_recurrence("weekly", "gregorian", None, None, anchor)
    assert rule["recurrence_interval"] == 1
    rule = clean_recurrence("weekly", "gregorian", None, None, anchor, None)
    assert rule["recurrence_interval"] == 1
    rule = clean_recurrence("monthly", "hebrew", None, 4, anchor, 3)
    assert rule["recurrence_interval"] == 3
    with pytest.raises(RecurrenceError):
        clean_recurrence("weekly", "gregorian", None, None, anchor, 0)
    with pytest.raises(RecurrenceError):
        clean_recurrence("weekly", "gregorian", None, None, anchor, -2)
    with pytest.raises(RecurrenceError):
        clean_recurrence("weekly", "gregorian", None, None, anchor, 100)
    with pytest.raises(RecurrenceError):
        clean_recurrence("weekly", "gregorian", None, None, anchor, 1.5)
    with pytest.raises(RecurrenceError):
        clean_recurrence("weekly", "gregorian", None, None, anchor, "שתיים")


def test_weekly_interval_n_stays_on_weekday():
    tuesday = date(2026, 1, 6)
    assert tuesday.weekday() == 1
    assert nth_start(tuesday, "weekly", "gregorian", 1, 2) == date(2026, 1, 20)
    assert nth_start(tuesday, "weekly", "hebrew", 1, 3) == date(2026, 1, 27)
    assert nth_start(tuesday, "weekly", "gregorian", 2, 3) == date(2026, 2, 17)
    assert nth_start(tuesday, "weekly", "gregorian", 1, 1) == date(2026, 1, 13)

    rows = _dates(
        _event(tuesday, "weekly", "gregorian", recurrence_interval=2, recurrence_count=4),
        start=date(2026, 1, 1),
        end=date(2026, 3, 1),
    )
    assert rows == ["2026-01-06", "2026-01-20", "2026-02-03", "2026-02-17"]
    assert "2026-01-13" not in rows
    assert all(date.fromisoformat(day).weekday() == 1 for day in rows)


def test_gregorian_monthly_interval_clamps_from_anchor():
    anchor = date(2026, 1, 31)
    assert nth_start(anchor, "monthly", "gregorian", 1, 2) == date(2026, 3, 31)
    assert nth_start(anchor, "monthly", "gregorian", 2, 2) == date(2026, 5, 31)
    assert nth_start(anchor, "monthly", "gregorian", 1, 3) == date(2026, 4, 30)

    rows = _dates(
        _event(anchor, "monthly", "gregorian", recurrence_interval=2, recurrence_count=4),
        start=date(2026, 1, 1),
        end=date(2026, 12, 31),
    )
    assert rows == ["2026-01-31", "2026-03-31", "2026-05-31", "2026-07-31"]
    assert "2026-02-28" not in rows


def test_gregorian_yearly_interval():
    leap = date(2024, 2, 29)
    assert nth_start(leap, "yearly", "gregorian", 1, 2) == date(2026, 2, 28)
    assert nth_start(leap, "yearly", "gregorian", 2, 2) == date(2028, 2, 29)
    rows = _dates(
        _event(date(2024, 5, 10), "yearly", "gregorian", recurrence_interval=2, recurrence_count=3),
        start=date(2024, 1, 1),
        end=date(2030, 12, 31),
    )
    assert rows == ["2024-05-10", "2026-05-10", "2028-05-10"]
    assert "2025-05-10" not in rows


def test_hebrew_monthly_interval_counts_adar_i_and_ii():
    assert Year(5787).leap is True
    adar1 = HebrewDate(5787, 12, 14).to_greg()
    anchor = date(adar1.year, adar1.month, adar1.day)

    one = GregorianDate(*nth_start(anchor, "monthly", "hebrew", 1, 1).timetuple()[:3]).to_heb()
    assert (one.year, one.month, one.day) == (5787, 13, 14)

    skip = GregorianDate(*nth_start(anchor, "monthly", "hebrew", 1, 2).timetuple()[:3]).to_heb()
    assert (skip.year, skip.month, skip.day) == (5787, 1, 14)

    thirty = HebrewDate(5787, 12, 30).to_greg()
    thirty_anchor = date(thirty.year, thirty.month, thirty.day)
    clamped = GregorianDate(*nth_start(thirty_anchor, "monthly", "hebrew", 1, 1).timetuple()[:3]).to_heb()
    assert (clamped.year, clamped.month, clamped.day) == (5787, 13, 29)

    interval_two = GregorianDate(
        *nth_start(thirty_anchor, "monthly", "hebrew", 1, 2).timetuple()[:3]
    ).to_heb()
    assert (interval_two.year, interval_two.month, interval_two.day) == (5787, 1, 30)


def test_hebrew_yearly_interval_adar_rules():
    assert Year(5785).leap is False
    assert Year(5787).leap is True
    assert Year(5788).leap is False

    plain = HebrewDate(5785, 12, 14).to_greg()
    anchor = date(plain.year, plain.month, plain.day)
    leap = GregorianDate(*nth_start(anchor, "yearly", "hebrew", 1, 2).timetuple()[:3]).to_heb()
    assert (leap.year, leap.month, leap.day) == (5787, 13, 14)
    skipped = GregorianDate(*nth_start(anchor, "yearly", "hebrew", 1, 1).timetuple()[:3]).to_heb()
    assert (skipped.year, skipped.month, skipped.day) == (5786, 12, 14)

    adar1_30 = HebrewDate(5787, 12, 30).to_greg()
    a_anchor = date(adar1_30.year, adar1_30.month, adar1_30.day)
    plain_year = GregorianDate(*nth_start(a_anchor, "yearly", "hebrew", 1, 1).timetuple()[:3]).to_heb()
    assert (plain_year.year, plain_year.month, plain_year.day) == (5788, 1, 1)
    two_years = GregorianDate(*nth_start(a_anchor, "yearly", "hebrew", 1, 2).timetuple()[:3]).to_heb()
    assert (two_years.year, two_years.month, two_years.day) == (5789, 1, 1)


def test_hebrew_labels():
    assert format_recurrence_label(freq="weekly", interval=1) == "כל שבוע"
    assert format_recurrence_label(freq="weekly", interval=2) == "כל שבועיים"
    assert format_recurrence_label(freq="weekly", interval=3) == "כל 3 שבועות"
    assert format_recurrence_label(freq="monthly", calendar="hebrew", interval=1) == "כל חודש · עברי"
    assert format_recurrence_label(freq="monthly", calendar="gregorian", interval=3) == "כל 3 חודשים (לועזי)"
    assert format_recurrence_label(freq="monthly", calendar="hebrew", interval=3) == "כל 3 חודשים (עברי)"
    assert format_recurrence_label(freq="yearly", calendar="hebrew", interval=2) == "כל שנתיים (עברי)"
    assert format_recurrence_label(freq="yearly", calendar="gregorian", interval=1) == "כל שנה · לועזי"


def test_rrule_emits_interval_only_when_greater_than_one():
    weekly = _event(date(2026, 1, 6), "weekly", "gregorian", recurrence_interval=2, recurrence_count=4)
    assert to_rrule(weekly) == "RRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=4"
    simple = _event(date(2026, 1, 6), "weekly", "gregorian")
    assert to_rrule(simple) == "RRULE:FREQ=WEEKLY"
    monthly = _event(
        date(2026, 1, 31),
        "monthly",
        "gregorian",
        recurrence_interval=3,
        recurrence_until="2027-01-31",
    )
    assert to_rrule(monthly) == "RRULE:FREQ=MONTHLY;INTERVAL=3;UNTIL=20270131"
    hebrew = _event(date(2026, 1, 31), "monthly", "hebrew", recurrence_interval=3)
    assert to_rrule(hebrew) is None
    hebrew_week = _event(date(2026, 1, 6), "weekly", "hebrew", recurrence_interval=2)
    assert "INTERVAL=2" in to_rrule(hebrew_week)


def test_api_expands_only_n_interval_occurrences(client):
    created = client.post(
        "/api/events",
        json={
            "title": "כל שבועיים",
            "gregorian_date": "2026-01-06",
            "hebrew_date": "א",
            "recurrence_freq": "weekly",
            "recurrence_calendar": "gregorian",
            "recurrence_interval": 2,
            "recurrence_count": 4,
        },
    )
    assert created.status_code == 200
    event_id = created.get_json()["id"]
    master = client.get(f"/api/events/{event_id}").get_json()
    assert master["recurrence_interval"] == 2
    expanded = client.get("/api/events?from=2026-01-01&to=2026-03-01").get_json()
    assert [row["gregorian_date"] for row in expanded if row["id"] == event_id] == [
        "2026-01-06",
        "2026-01-20",
        "2026-02-03",
        "2026-02-17",
    ]


def test_api_rejects_invalid_interval(client):
    bad = client.post(
        "/api/events",
        json={
            "title": "רע",
            "gregorian_date": "2026-01-06",
            "hebrew_date": "א",
            "recurrence_freq": "weekly",
            "recurrence_interval": 0,
        },
    )
    assert bad.status_code == 400


def test_reminders_skip_off_cycle_weeks(client, app):
    from app.reminders.due import telegram_due
    from app.reminders.repository import mark_reminder_sent

    person = client.post(
        "/api/reminder-people",
        json={"name": "דני", "telegram_chat_id": "777"},
    ).get_json()
    created = client.post(
        "/api/events",
        json={
            "title": "כל שבועיים",
            "gregorian_date": "2026-01-06",
            "hebrew_date": "א",
            "time": "10:00",
            "recurrence_freq": "weekly",
            "recurrence_interval": 2,
            "recurrence_count": 3,
            "reminders": [{"offset_minutes": 0, "recipient_ids": [person["id"]]}],
        },
    )
    assert created.status_code == 200
    event_id = created.get_json()["id"]

    on_cycle = datetime(2026, 1, 6, 10, 0, tzinfo=TZ)
    skipped = datetime(2026, 1, 13, 10, 0, tzinfo=TZ)
    next_on = datetime(2026, 1, 20, 10, 0, tzinfo=TZ)
    with app.app_context():
        due = telegram_due(now=on_cycle)
        assert len(due) == 1
        assert due[0]["event_id"] == event_id
        assert due[0]["occurrence_date"] == "2026-01-06"
        mark_reminder_sent(due[0]["id"], occurrence_date=due[0]["occurrence_date"])
        assert telegram_due(now=skipped) == []
        nxt = telegram_due(now=next_on)
        assert len(nxt) == 1
        assert nxt[0]["occurrence_date"] == "2026-01-20"


def test_export_import_interval_and_legacy_default(client):
    created = client.post(
        "/api/events",
        json={
            "title": "כל 3 חודשים",
            "gregorian_date": "2026-01-15",
            "hebrew_date": "א",
            "recurrence_freq": "monthly",
            "recurrence_calendar": "hebrew",
            "recurrence_interval": 3,
        },
    )
    event_id = created.get_json()["id"]
    exported = client.get("/api/events/export").get_json()
    match = next(row for row in exported["events"] if row["id"] == event_id)
    assert match["recurrence_interval"] == 3

    imported = client.post("/api/events/import?mode=replace", json=exported)
    assert imported.status_code == 200
    restored = client.get("/api/events").get_json()
    assert restored[0]["recurrence_interval"] == 3

    legacy = {
        "events": [
            {
                "title": "ישן בלי מרווח",
                "gregorian_date": "2026-02-01",
                "hebrew_date": "א",
                "recurrence_freq": "weekly",
                "recurrence_calendar": "gregorian",
            }
        ],
        "colors": exported.get("colors") or [],
    }
    again = client.post("/api/events/import?mode=replace", json=legacy)
    assert again.status_code == 200
    old = client.get("/api/events").get_json()
    assert len(old) == 1
    assert old[0]["title"] == "ישן בלי מרווח"
    assert old[0]["recurrence_interval"] == 1
    assert old[0]["recurrence_freq"] == "weekly"


def test_schema_v12_adds_interval_default_one(tmp_path):
    import sqlite3

    from app.database import SCHEMA_VERSION, apply_pending_migrations

    path = tmp_path / "legacy.sqlite"
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            gregorian_date TEXT NOT NULL,
            hebrew_date TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO events (title, gregorian_date, hebrew_date) VALUES ('ישן', '2020-01-02', 'ה טבת')"
    )
    conn.execute("PRAGMA user_version = 0")
    conn.commit()
    apply_pending_migrations(conn)
    apply_pending_migrations(conn)
    cols = {row[1]: row for row in conn.execute("PRAGMA table_info(events)")}
    assert "recurrence_interval" in cols
    row = conn.execute("SELECT title, recurrence_interval, recurrence_freq FROM events").fetchone()
    assert row["title"] == "ישן"
    assert row["recurrence_interval"] == 1
    assert row["recurrence_freq"] is None
    assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 12
    conn.close()
