"""טבלאות התזכורות והאנשים. נקרא מ-init_db — יוצר רק מה שחסר."""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from datetime import datetime, timezone

from app.database import get_db
from app.users.emails import clean_google_email
from app.users.flags import USER_FLAG_KEYS
from app.users.table import (
    LEGACY_NAME_INDEX as _PEOPLE_NAME_INDEX,
    quote_people_table,
    resolve_people_table,
)
from app.users.telegram import DIGEST_REQUIRES_TELEGRAM

_CHAT_ID = re.compile(r"^-?\d{1,20}$")


def _people(db=None) -> str:
    return quote_people_table(resolve_people_table(db if db is not None else get_db()))


def _has_people_table(db) -> bool:
    from app.users.table import LEGACY_PEOPLE_TABLE, USERS_TABLE, list_tables

    tables = list_tables(db)
    return USERS_TABLE in tables or LEGACY_PEOPLE_TABLE in tables

_REMINDER_COLUMNS = (
    ("event_id", "INTEGER"),
    ("person_id", "INTEGER"),
    ("offset_minutes", "INTEGER NOT NULL DEFAULT 0"),
    ("recipient_ids", "TEXT NOT NULL DEFAULT '[]'"),
    ("sent_at", "TEXT"),
)

_PEOPLE_COLUMNS = (
    ("name", "TEXT NOT NULL DEFAULT ''"),
    ("telegram_chat_id", "TEXT"),
    ("google_email", "TEXT"),
    ("receives_reminders", "INTEGER NOT NULL DEFAULT 0"),
    ("works_shifts", "INTEGER NOT NULL DEFAULT 0"),
    ("daily_digest_enabled", "INTEGER NOT NULL DEFAULT 0"),
    ("daily_digest_last_sent", "TEXT"),
)


def ensure_reminder_schema(db) -> None:
    """יוצר את הטבלאות אם חסרות, ומוסיף עמודות חסרות בלי למחוק שורות.

    רץ בתוך BEGIN IMMEDIATE. עמודה שכבר נוספה על ידי תהליך אחר לא מפילה.
    """
    from app.database import (
        _add_column_if_missing,
        _schema_execute,
        exclusive_schema_transaction,
    )

    with exclusive_schema_transaction(db):
        from app.users.schema import ensure_people_base_table

        ensure_people_base_table(db)
        _schema_execute(
            db,
            """
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER NOT NULL,
                person_id INTEGER,
                offset_minutes INTEGER NOT NULL,
                recipient_ids TEXT NOT NULL DEFAULT '[]',
                sent_at TEXT,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
            )
            """,
        )
        if _has_people_table(db):
            table = _people(db)
            for name, decl in _PEOPLE_COLUMNS:
                _add_column_if_missing(db, table, name, decl)
        for name, decl in _REMINDER_COLUMNS:
            _add_column_if_missing(db, "reminders", name, decl)
        expand_reminders_to_per_person(db)
        _schema_execute(
            db,
            "CREATE INDEX IF NOT EXISTS idx_reminders_event ON reminders(event_id)",
        )
        _schema_execute(
            db,
            "CREATE INDEX IF NOT EXISTS idx_reminders_person ON reminders(person_id)",
        )
        _schema_execute(
            db,
            "CREATE INDEX IF NOT EXISTS idx_reminders_unsent ON reminders(sent_at)",
        )
        _schema_execute(
            db,
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_reminders_event_person_offset
            ON reminders(event_id, person_id, offset_minutes)
            WHERE person_id IS NOT NULL
            """,
        )
        if _has_people_table(db):
            people_table = resolve_people_table(db)
            _schema_execute(
                db,
                f"""
                CREATE TABLE IF NOT EXISTS user_reminder_defaults (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    person_id INTEGER NOT NULL,
                    offset_minutes INTEGER NOT NULL,
                    UNIQUE (person_id, offset_minutes),
                    FOREIGN KEY (person_id) REFERENCES {people_table}(id) ON DELETE CASCADE
                )
                """,
            )
            _schema_execute(
                db,
                """
                CREATE INDEX IF NOT EXISTS idx_user_reminder_defaults_person
                ON user_reminder_defaults(person_id)
                """,
            )
        ensure_unique_people_names(db)


def _clean_chat_id(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if not _CHAT_ID.fullmatch(text):
        raise ValueError("מזהה הצ׳אט חייב להיות מספר (עם מינוס לקבוצה)")
    return text


def _require_chat_for_digest(chat_id, digest_on) -> None:
    """סיכום בוקר נשלח רק בטלגרם. תזכורות (receives_reminders) עובדות גם בדפדפן."""
    if digest_on and not chat_id:
        raise ValueError(DIGEST_REQUIRES_TELEGRAM)


def disable_digest_without_telegram(db) -> int:
    """כיבוי סיכום בוקר כשאין צ׳אט. אידמפוטנטי. מדפיס לכל שורה ששונתה."""
    from app.users.table import list_tables

    table_name = resolve_people_table(db)
    if table_name not in list_tables(db):
        return 0
    table = quote_people_table(table_name)
    cols = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    if "daily_digest_enabled" not in cols:
        return 0
    rows = db.execute(
        f"""
        SELECT id, name FROM {table}
        WHERE daily_digest_enabled = 1
          AND (telegram_chat_id IS NULL OR trim(telegram_chat_id) = '')
        """
    ).fetchall()
    if not rows:
        return 0
    db.execute(
        f"""
        UPDATE {table}
        SET daily_digest_enabled = 0
        WHERE daily_digest_enabled = 1
          AND (telegram_chat_id IS NULL OR trim(telegram_chat_id) = '')
        """
    )
    for row in rows:
        print(
            f"daily digest disabled for user {row['id']} ({row['name']}): no telegram chat",
            file=sys.stderr,
        )
    return len(rows)


def _clean_name(value) -> str:
    name = (value or "").strip()
    if not name:
        raise ValueError("חסר שם")
    if len(name) > 80:
        raise ValueError("השם ארוך מדי")
    return name


def normalize_person_name(value) -> str:
    """שם להשוואה: trim + lower, כמו האינדקס הייחודי ב-SQLite."""
    return (value or "").strip().lower()


def _name_conflict_message(name: str) -> str:
    return f"השם {name} כבר בשימוש"


def _chat_conflict_message(name: str) -> str:
    return f"כבר יש אדם בשם {name} עם מזהה צ׳אט אחר"


def _delete_referenced_message(name: str, reminder_count: int, shift_count: int = 0) -> str:
    bits = []
    if reminder_count:
        bits.append(f"נמען/ת ב-{reminder_count} תזכורות")
    if shift_count:
        bits.append(f"מופיע/ה ב-{shift_count} משמרות")
    if not bits:
        bits.append("מקושר/ת לרשומות")
    return (
        f"אי אפשר למחוק — {name} {' ו'.join(bits)}. "
        "העבירו את ההפניות למשתמש אחר."
    )


def _email_conflict_message(name: str) -> str:
    return f"האימייל כבר בשימוש אצל {name}"


def find_person_by_normalized_name(name, *, exclude_id: int | None = None) -> dict | None:
    key = normalize_person_name(name)
    if not key:
        return None
    db = get_db()
    table = _people(db)
    if exclude_id is None:
        row = db.execute(
            f"""
            SELECT * FROM {table}
            WHERE lower(trim(name)) = ?
            ORDER BY id
            LIMIT 1
            """,
            (key,),
        ).fetchone()
    else:
        row = db.execute(
            f"""
            SELECT * FROM {table}
            WHERE lower(trim(name)) = ? AND id != ?
            ORDER BY id
            LIMIT 1
            """,
            (key, int(exclude_id)),
        ).fetchone()
    return person_to_dict(row) if row else None


def find_person_by_google_email(email, *, exclude_id: int | None = None) -> dict | None:
    try:
        key = clean_google_email(email)
    except ValueError:
        return None
    if not key:
        return None
    db = get_db()
    table = _people(db)
    if exclude_id is None:
        row = db.execute(
            f"""
            SELECT * FROM {table}
            WHERE google_email = ?
            ORDER BY id
            LIMIT 1
            """,
            (key,),
        ).fetchone()
    else:
        row = db.execute(
            f"""
            SELECT * FROM {table}
            WHERE google_email = ? AND id != ?
            ORDER BY id
            LIMIT 1
            """,
            (key, int(exclude_id)),
        ).fetchone()
    return person_to_dict(row) if row else None


def reminder_recipient_event_ids(person_id: int) -> list[int]:
    """אירועים שבהם האדם נמען לתזכורת. בלי כפילויות, לפי מזהה אירוע."""
    db = get_db()
    found: list[int] = []
    seen: set[int] = set()
    cols = {row[1] for row in db.execute("PRAGMA table_info(reminders)")}
    select = "event_id, recipient_ids"
    if "person_id" in cols:
        select = "event_id, person_id, recipient_ids"
    for row in db.execute(f"SELECT {select} FROM reminders"):
        matched = False
        if "person_id" in cols and row["person_id"] is not None:
            try:
                matched = int(row["person_id"]) == person_id
            except (TypeError, ValueError):
                matched = False
        if not matched:
            try:
                ids = json.loads(row["recipient_ids"] or "[]")
            except (TypeError, json.JSONDecodeError):
                ids = []
            if isinstance(ids, list):
                for item in ids:
                    try:
                        if int(item) == person_id:
                            matched = True
                            break
                    except (TypeError, ValueError):
                        continue
        if not matched:
            continue
        event_id = row["event_id"]
        if event_id in seen:
            continue
        seen.add(event_id)
        found.append(event_id)
    return found


def _row_flag(row, key: str, default: bool = False) -> bool:
    if key not in row.keys():
        return default
    try:
        return bool(int(row[key] or 0))
    except (TypeError, ValueError):
        return default


def list_person_reminder_defaults(person_id: int) -> list[int]:
    db = get_db()
    tables = {
        row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if "user_reminder_defaults" not in tables:
        return []
    rows = db.execute(
        """
        SELECT offset_minutes
        FROM user_reminder_defaults
        WHERE person_id = ?
        ORDER BY offset_minutes, id
        """,
        (int(person_id),),
    ).fetchall()
    return [int(row["offset_minutes"]) for row in rows]


def _parse_reminder_defaults(raw) -> list[int]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("reminder_defaults חייב להיות מערך מספרים")
    from app.reminders.schedule import OffsetError, coerce_offset_minutes

    offsets: list[int] = []
    seen: set[int] = set()
    for item in raw:
        try:
            value = coerce_offset_minutes(item)
        except OffsetError as exc:
            raise ValueError(str(exc)) from exc
        if value in seen:
            continue
        seen.add(value)
        offsets.append(value)
    return sorted(offsets)


def replace_person_reminder_defaults(
    person_id: int,
    offsets: list[int],
    *,
    commit: bool = True,
) -> None:
    db = get_db()
    clean = _parse_reminder_defaults(offsets)
    db.execute("DELETE FROM user_reminder_defaults WHERE person_id = ?", (int(person_id),))
    for offset in clean:
        db.execute(
            """
            INSERT OR IGNORE INTO user_reminder_defaults (person_id, offset_minutes)
            VALUES (?, ?)
            """,
            (int(person_id), int(offset)),
        )
    if commit:
        db.commit()


def person_to_dict(row) -> dict:
    from app.services.shifts import parse_shift_allowed, parse_shift_hours

    keys = row.keys()
    raw_allowed = row["shift_allowed"] if "shift_allowed" in keys else None
    raw_hours = row["shift_hours"] if "shift_hours" in keys else None
    flags = {name: _row_flag(row, name) for name in USER_FLAG_KEYS}
    email = None
    if "google_email" in keys and row["google_email"]:
        email = str(row["google_email"]).strip().lower() or None
    return {
        "id": row["id"],
        "name": row["name"],
        "telegram_chat_id": row["telegram_chat_id"],
        "google_email": email,
        "color": row["color"] if "color" in keys else None,
        "shift_allowed": parse_shift_allowed(raw_allowed),
        "shift_hours": parse_shift_hours(raw_hours),
        "reminder_defaults": list_person_reminder_defaults(row["id"]),
        "flags": flags,
        **flags,
    }


def _person_id_from_row(row) -> int | None:
    keys = row.keys()
    if "person_id" in keys and row["person_id"] is not None:
        try:
            return int(row["person_id"])
        except (TypeError, ValueError):
            pass
    raw = row["recipient_ids"] if "recipient_ids" in keys else "[]"
    ids = _parse_recipient_ids(raw)
    return ids[0] if ids else None


def reminder_to_dict(row) -> dict:
    person_id = _person_id_from_row(row)
    clean_ids = [person_id] if person_id is not None else []
    return {
        "id": row["id"],
        "event_id": row["event_id"],
        "person_id": person_id,
        "offset_minutes": row["offset_minutes"],
        "recipient_ids": clean_ids,
        "sent_at": row["sent_at"],
    }


def _rows_as_dicts(cursor) -> list[dict]:
    """עובד גם בלי ``row_factory=sqlite3.Row`` (מיגרציות / סקריפטים)."""
    names = [col[0] for col in (cursor.description or ())]
    return [dict(zip(names, raw)) for raw in cursor.fetchall()]


def expand_reminders_to_per_person(db) -> int:
    """מפצל שורות ישנות (offset × כמה נמענים) לשורה לכל אדם.

    אידמפוטנטי: שורות עם person_id כבר מוגדר לא נוגעים בהן.
    שומר sent_at ו-reminder_sends: העתקה לצ'אט של הנמען או לחותמת ריקה.
    """
    tables = {
        row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if "reminders" not in tables:
        return 0
    cols = {row[1] for row in db.execute("PRAGMA table_info(reminders)")}
    if "person_id" not in cols:
        _add_column_if_missing(db, "reminders", "person_id", "INTEGER")
        cols.add("person_id")
    if "recipient_ids" not in cols or "offset_minutes" not in cols:
        return 0
    people_chat: dict[int, str] = {}
    if _has_people_table(db):
        table = _people(db)
        for prow in _rows_as_dicts(db.execute(f"SELECT id, telegram_chat_id FROM {table}")):
            chat = str(prow.get("telegram_chat_id") or "").strip()
            if chat:
                people_chat[int(prow["id"])] = chat
    has_sends = "reminder_sends" in tables
    created = 0
    rows = _rows_as_dicts(
        db.execute(
            """
            SELECT id, event_id, offset_minutes, recipient_ids, sent_at, person_id
            FROM reminders
            """
        )
    )
    for row in rows:
        if row.get("person_id") is not None:
            current = _parse_recipient_ids(row.get("recipient_ids"))
            expected = [int(row["person_id"])]
            if current != expected:
                db.execute(
                    "UPDATE reminders SET recipient_ids = ? WHERE id = ?",
                    (json.dumps(expected), row["id"]),
                )
            continue
        ids = _parse_recipient_ids(row.get("recipient_ids"))
        if not ids:
            continue
        first = ids[0]
        db.execute(
            "UPDATE reminders SET person_id = ?, recipient_ids = ? WHERE id = ?",
            (first, json.dumps([first]), row["id"]),
        )
        sends = []
        if has_sends:
            sends = _rows_as_dicts(
                db.execute(
                    """
                    SELECT occurrence_date, chat_id, sent_at
                    FROM reminder_sends WHERE reminder_id = ?
                    """,
                    (row["id"],),
                )
            )
        for person_id in ids[1:]:
            cursor = db.execute(
                """
                INSERT INTO reminders (event_id, person_id, offset_minutes, recipient_ids, sent_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    row["event_id"],
                    person_id,
                    row["offset_minutes"],
                    json.dumps([person_id]),
                    row.get("sent_at"),
                ),
            )
            new_id = cursor.lastrowid
            created += 1
            if not has_sends or not sends:
                continue
            person_chat = people_chat.get(person_id, "")
            for send in sends:
                chat_id = send.get("chat_id") or ""
                if chat_id and person_chat and chat_id != person_chat:
                    continue
                if chat_id and not person_chat:
                    continue
                db.execute(
                    """
                    INSERT OR IGNORE INTO reminder_sends
                        (reminder_id, occurrence_date, chat_id, sent_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (new_id, send["occurrence_date"], chat_id, send.get("sent_at")),
                )
        if has_sends and sends and len(ids) > 1:
            first_chat = people_chat.get(first, "")
            for send in sends:
                chat_id = send.get("chat_id") or ""
                if chat_id and first_chat and chat_id != first_chat:
                    db.execute(
                        """
                        DELETE FROM reminder_sends
                        WHERE reminder_id = ? AND occurrence_date = ? AND chat_id = ?
                        """,
                        (row["id"], send["occurrence_date"], chat_id),
                    )
    return created


def list_people(*, role: str | None = None) -> list[dict]:
    db = get_db()
    table = _people(db)
    rows = db.execute(
        f"SELECT * FROM {table} ORDER BY name, id"
    ).fetchall()
    people = [person_to_dict(row) for row in rows]
    if role == "reminders":
        return [person for person in people if person.get("receives_reminders")]
    if role == "shifts":
        return [person for person in people if person.get("works_shifts")]
    return people


def get_person(person_id: int) -> dict | None:
    db = get_db()
    table = _people(db)
    row = db.execute(
        f"SELECT * FROM {table} WHERE id = ?",
        (person_id,),
    ).fetchone()
    return person_to_dict(row) if row else None


def people_ids(*, role: str | None = None) -> set[int]:
    return {person["id"] for person in list_people(role=role)}


_MISSING = object()


def _clean_flag(value) -> int:
    if isinstance(value, bool):
        return 1 if value else 0
    if value in (1, 0):
        return int(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "yes", "on"):
            return 1
        if text in ("0", "false", "no", "off", ""):
            return 0
    raise ValueError("הדגל חייב להיות true או false")


def _person_color_and_rules(color, shift_allowed, shift_hours=_MISSING):
    from app.services.shifts import (
        ShiftError,
        clean_person_color,
        dump_shift_allowed,
        dump_shift_hours,
    )

    color_value = None if color is _MISSING else clean_person_color(color)
    rules_value = None if shift_allowed is _MISSING else dump_shift_allowed(shift_allowed)
    hours_value = _MISSING
    if shift_hours is not _MISSING:
        try:
            hours_value = dump_shift_hours(shift_hours)
        except ShiftError as exc:
            raise ValueError(str(exc)) from exc
    return color_value, rules_value, hours_value


def _default_role_flags(color, shift_allowed, receives_reminders, works_shifts) -> tuple[int, int]:
    if receives_reminders is _MISSING:
        receives = 1
    else:
        receives = _clean_flag(receives_reminders)
    if works_shifts is _MISSING:
        has_shift_fields = color is not _MISSING or shift_allowed is not _MISSING
        works = 1 if has_shift_fields else 0
    else:
        works = _clean_flag(works_shifts)
    return receives, works


def backfill_people_role_flags(db) -> None:
    """ממלא דגלי תפקיד לאנשים קיימים. רץ פעם אחת בתוך מיגרציית גרסה 4.

    receives_reminders אם יש מזהה צ׳אט או שהאדם נמען לתזכורת.
    works_shifts אם יש shift_allowed שמור או אירוע משמרת.
    שורה בלי אף סימן נשארת איש תזכורות — כך נוצרה הטבלה במקור.
    """
    tables = {
        row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not _has_people_table(db):
        return
    table = _people(db)
    columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    if "receives_reminders" not in columns or "works_shifts" not in columns:
        return
    recipient_ids: set[int] = set()
    if "reminders" in tables:
        for row in db.execute("SELECT recipient_ids FROM reminders"):
            try:
                raw = json.loads(row["recipient_ids"] or "[]")
            except (TypeError, json.JSONDecodeError):
                raw = []
            if not isinstance(raw, list):
                continue
            for item in raw:
                try:
                    recipient_ids.add(int(item))
                except (TypeError, ValueError):
                    continue
    shift_ids: set[int] = set()
    if "events" in tables:
        event_cols = {row[1] for row in db.execute("PRAGMA table_info(events)")}
        if "is_shift" in event_cols and "shift_person_id" in event_cols:
            for row in db.execute(
                """
                SELECT DISTINCT shift_person_id
                FROM events
                WHERE is_shift = 1 AND shift_person_id IS NOT NULL
                """
            ):
                try:
                    shift_ids.add(int(row[0]))
                except (TypeError, ValueError):
                    continue
    people_cols = columns
    for row in db.execute(f"SELECT * FROM {table}"):
        keys = row.keys()
        person_id = row["id"]
        chat = str(row["telegram_chat_id"] or "").strip() if "telegram_chat_id" in keys else ""
        allowed = row["shift_allowed"] if "shift_allowed" in keys else None
        receives = 1 if chat or person_id in recipient_ids else 0
        works = 1 if (allowed not in (None, "") or person_id in shift_ids) else 0
        if receives == 0 and works == 0:
            receives = 1
        assignments = []
        params: list = []
        if "receives_reminders" in people_cols:
            assignments.append("receives_reminders = ?")
            params.append(receives)
        if "works_shifts" in people_cols:
            assignments.append("works_shifts = ?")
            params.append(works)
        params.append(person_id)
        db.execute(
            f"UPDATE {table} SET {', '.join(assignments)} WHERE id = ?",
            params,
        )


def _parse_recipient_ids(raw) -> list[int]:
    try:
        ids = json.loads(raw or "[]")
    except (TypeError, json.JSONDecodeError):
        ids = []
    if not isinstance(ids, list):
        return []
    clean: list[int] = []
    for item in ids:
        try:
            number = int(item)
        except (TypeError, ValueError):
            continue
        if number not in clean:
            clean.append(number)
    return clean


def _remap_person_refs(db, old_id: int, new_id: int) -> None:
    if old_id == new_id:
        return
    cols = {row[1] for row in db.execute("PRAGMA table_info(reminders)")}
    select = "id, recipient_ids"
    if "person_id" in cols:
        select = "id, person_id, recipient_ids"
        db.execute(
            "UPDATE reminders SET person_id = ? WHERE person_id = ?",
            (new_id, old_id),
        )
    for row in db.execute(f"SELECT {select} FROM reminders"):
        ids = _parse_recipient_ids(row["recipient_ids"])
        changed = False
        remapped: list[int] = []
        for item in ids:
            value = new_id if item == old_id else item
            if value != item:
                changed = True
            if value not in remapped:
                remapped.append(value)
        person_id = remapped[0] if remapped else None
        if "person_id" in cols and row["person_id"] == old_id:
            changed = True
            person_id = new_id
        if changed or remapped != ids:
            if "person_id" in cols:
                db.execute(
                    "UPDATE reminders SET person_id = ?, recipient_ids = ? WHERE id = ?",
                    (person_id, json.dumps(remapped), row["id"]),
                )
            else:
                db.execute(
                    "UPDATE reminders SET recipient_ids = ? WHERE id = ?",
                    (json.dumps(remapped), row["id"]),
                )
    tables = {
        row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if "events" not in tables:
        return
    event_cols = {row[1] for row in db.execute("PRAGMA table_info(events)")}
    if "shift_person_id" in event_cols:
        db.execute(
            "UPDATE events SET shift_person_id = ? WHERE shift_person_id = ?",
            (new_id, old_id),
        )


def _row_text(row, key: str) -> str:
    if key not in row.keys():
        return ""
    return str(row[key] or "").strip()


def _merge_group_into_keeper(db, table: str, people_cols: set[str], members: list) -> None:
    keeper = members[0]
    extras = members[1:]
    receives = 0
    works = 0
    digest = 0
    chats: list[str] = []
    emails: list[str] = []
    color = None
    allowed = None
    for row in members:
        chat = _row_text(row, "telegram_chat_id")
        if chat and chat not in chats:
            chats.append(chat)
        email = _row_text(row, "google_email").lower()
        if email and email not in emails:
            emails.append(email)
        receives = 1 if receives or _row_flag(row, "receives_reminders") else 0
        works = 1 if works or _row_flag(row, "works_shifts") else 0
        digest = 1 if digest or _row_flag(row, "daily_digest_enabled") else 0
        if color is None and _row_text(row, "color"):
            color = row["color"]
        if allowed is None and _row_text(row, "shift_allowed"):
            allowed = row["shift_allowed"]
    if len(chats) > 1 or len(emails) > 1:
        return
    assignments = []
    params: list = []
    chat = chats[0] if chats else None
    email = emails[0] if emails else None
    if not chat:
        digest = 0
    if "telegram_chat_id" in people_cols and chat is not None:
        assignments.append("telegram_chat_id = ?")
        params.append(chat)
    if "google_email" in people_cols and email is not None:
        assignments.append("google_email = ?")
        params.append(email)
    if "receives_reminders" in people_cols:
        assignments.append("receives_reminders = ?")
        params.append(receives)
    if "works_shifts" in people_cols:
        assignments.append("works_shifts = ?")
        params.append(works)
    if "daily_digest_enabled" in people_cols:
        assignments.append("daily_digest_enabled = ?")
        params.append(digest)
    if "color" in people_cols and color is not None:
        assignments.append("color = ?")
        params.append(color)
    if "shift_allowed" in people_cols and allowed is not None:
        assignments.append("shift_allowed = ?")
        params.append(allowed)
    if assignments:
        params.append(keeper["id"])
        db.execute(
            f"UPDATE {table} SET {', '.join(assignments)} WHERE id = ?",
            params,
        )
    for extra in extras:
        _remap_person_refs(db, extra["id"], keeper["id"])
        db.execute(f"DELETE FROM {table} WHERE id = ?", (extra["id"],))


def _merge_compatible_name_duplicates(db) -> None:
    if not _has_people_table(db):
        return
    table = _people(db)
    groups: dict[str, list] = {}
    for row in db.execute(f"SELECT * FROM {table} ORDER BY id"):
        key = normalize_person_name(row["name"])
        if not key:
            continue
        groups.setdefault(key, []).append(row)
    people_cols = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    for members in groups.values():
        if len(members) < 2:
            continue
        chats: list[str] = []
        for row in members:
            chat = _row_text(row, "telegram_chat_id")
            if chat and chat not in chats:
                chats.append(chat)
        if len(chats) > 1:
            continue
        _merge_group_into_keeper(db, table, people_cols, members)


def merge_compatible_telegram_duplicates(db) -> None:
    """ממזג שורות עם אותו מזהה צ׳אט רק אם השמות תואמים. לא מוחק סתירות."""
    if not _has_people_table(db):
        return
    table = _people(db)
    groups: dict[str, list] = {}
    for row in db.execute(f"SELECT * FROM {table} ORDER BY id"):
        chat = _row_text(row, "telegram_chat_id")
        if not chat:
            continue
        groups.setdefault(chat, []).append(row)
    people_cols = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    for members in groups.values():
        if len(members) < 2:
            continue
        names = {normalize_person_name(row["name"]) for row in members}
        names.discard("")
        if len(names) > 1:
            continue
        _merge_group_into_keeper(db, table, people_cols, members)


def _has_normalized_name_duplicates(db) -> bool:
    if not _has_people_table(db):
        return False
    table = _people(db)
    row = db.execute(
        f"""
        SELECT 1 FROM {table}
        GROUP BY lower(trim(name))
        HAVING COUNT(*) > 1
        LIMIT 1
        """
    ).fetchone()
    return row is not None


def ensure_unique_people_names(db) -> None:
    """ממזג כפילויות תואמות ושם אינדקס ייחודי על lower(trim(name)).

    אם נשארו שתי שורות עם אותו שם ומזהי צ׳אט שונים — מדלגים על האינדקס.
    אידמפוטנטי. בטוח כשיש כבר כפילויות.
    """
    from app.database import _schema_execute, exclusive_schema_transaction

    with exclusive_schema_transaction(db):
        if not _has_people_table(db):
            return
        table = _people(db)
        _merge_compatible_name_duplicates(db)
        if _has_normalized_name_duplicates(db):
            return
        _schema_execute(
            db,
            f"""
            CREATE UNIQUE INDEX IF NOT EXISTS {_PEOPLE_NAME_INDEX}
            ON {table} (lower(trim(name)))
            """,
        )


def _reuse_existing_person(
    existing: dict,
    chat_id,
    color,
    shift_allowed,
    receives_reminders,
    works_shifts,
    daily_digest_enabled,
    google_email=_MISSING,
    shift_hours=_MISSING,
    reminder_defaults=_MISSING,
) -> dict:
    existing_chat = existing.get("telegram_chat_id") or None
    if chat_id and existing_chat and str(chat_id) != str(existing_chat):
        raise ValueError(_chat_conflict_message(existing["name"]))
    incoming_email = None if google_email is _MISSING else clean_google_email(google_email)
    existing_email = existing.get("google_email") or None
    if incoming_email and existing_email and incoming_email != existing_email:
        raise ValueError(_email_conflict_message(existing["name"]))
    incoming_receives, incoming_works = _default_role_flags(
        color, shift_allowed, receives_reminders, works_shifts
    )
    extras = {
        "receives_reminders": bool(existing.get("receives_reminders")) or bool(incoming_receives),
        "works_shifts": bool(existing.get("works_shifts")) or bool(incoming_works),
    }
    if color is not _MISSING:
        extras["color"] = color
    if shift_allowed is not _MISSING:
        extras["shift_allowed"] = shift_allowed
    if shift_hours is not _MISSING:
        extras["shift_hours"] = shift_hours
    if reminder_defaults is not _MISSING:
        extras["reminder_defaults"] = reminder_defaults
    resulting_chat = chat_id or existing_chat
    if daily_digest_enabled is not _MISSING:
        extras["daily_digest_enabled"] = bool(existing.get("daily_digest_enabled")) or bool(
            _clean_flag(daily_digest_enabled)
        )
        _require_chat_for_digest(resulting_chat, extras["daily_digest_enabled"])
    if google_email is not _MISSING:
        extras["google_email"] = incoming_email or existing_email
    updated = update_person(
        existing["id"],
        existing["name"],
        resulting_chat,
        **extras,
    )
    if updated is None:
        raise ValueError("האדם לא נמצא")
    return updated


def create_person(
    name,
    telegram_chat_id=None,
    *,
    person_id=None,
    color=_MISSING,
    shift_allowed=_MISSING,
    shift_hours=_MISSING,
    reminder_defaults=_MISSING,
    receives_reminders=_MISSING,
    works_shifts=_MISSING,
    daily_digest_enabled=_MISSING,
    google_email=_MISSING,
) -> dict:
    db = get_db()
    table = _people(db)
    clean_name = _clean_name(name)
    chat_id = _clean_chat_id(telegram_chat_id)
    email = None if google_email is _MISSING else clean_google_email(google_email)
    existing = find_person_by_normalized_name(
        clean_name,
        exclude_id=None if person_id is None else int(person_id),
    )
    if existing is not None:
        if person_id is None:
            return _reuse_existing_person(
                existing,
                chat_id,
                color,
                shift_allowed,
                receives_reminders,
                works_shifts,
                daily_digest_enabled,
                google_email,
                shift_hours,
                reminder_defaults,
            )
        raise ValueError(_name_conflict_message(existing["name"]))
    if email:
        taken = find_person_by_google_email(
            email,
            exclude_id=None if person_id is None else int(person_id),
        )
        if taken is not None:
            raise ValueError(_email_conflict_message(taken["name"]))
    color_value, rules_value, hours_value = _person_color_and_rules(
        color, shift_allowed, shift_hours
    )
    receives, works = _default_role_flags(
        color, shift_allowed, receives_reminders, works_shifts
    )
    digest = (
        0
        if daily_digest_enabled is _MISSING
        else _clean_flag(daily_digest_enabled)
    )
    _require_chat_for_digest(chat_id, digest)
    people_cols = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    include_hours = "shift_hours" in people_cols and shift_hours is not _MISSING
    try:
        if person_id is None:
            columns = [
                "name",
                "telegram_chat_id",
                "google_email",
                "color",
                "shift_allowed",
                "receives_reminders",
                "works_shifts",
                "daily_digest_enabled",
            ]
            values = [clean_name, chat_id, email, color_value, rules_value, receives, works, digest]
            if include_hours:
                columns.append("shift_hours")
                values.append(hours_value)
            marks = ", ".join("?" for _ in columns)
            cursor = db.execute(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})",
                tuple(values),
            )
            saved_id = cursor.lastrowid
        else:
            columns = [
                "id",
                "name",
                "telegram_chat_id",
                "google_email",
                "color",
                "shift_allowed",
                "receives_reminders",
                "works_shifts",
                "daily_digest_enabled",
            ]
            values = [
                int(person_id),
                clean_name,
                chat_id,
                email,
                color_value,
                rules_value,
                receives,
                works,
                digest,
            ]
            if include_hours:
                columns.append("shift_hours")
                values.append(hours_value)
            marks = ", ".join("?" for _ in columns)
            cursor = db.execute(
                f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({marks})",
                tuple(values),
            )
            saved_id = person_id
    except sqlite3.IntegrityError:
        db.rollback()
        raced = find_person_by_normalized_name(clean_name)
        if raced is not None and person_id is None:
            return _reuse_existing_person(
                raced,
                chat_id,
                color,
                shift_allowed,
                receives_reminders,
                works_shifts,
                daily_digest_enabled,
                google_email,
                shift_hours,
                reminder_defaults,
            )
        if email:
            taken = find_person_by_google_email(email)
            if taken is not None:
                raise ValueError(_email_conflict_message(taken["name"])) from None
        raise ValueError(_name_conflict_message(clean_name)) from None
    if reminder_defaults is not _MISSING:
        replace_person_reminder_defaults(saved_id, reminder_defaults, commit=False)
    db.commit()
    return get_person(saved_id)


def update_person(
    person_id: int,
    name,
    telegram_chat_id=None,
    *,
    color=_MISSING,
    shift_allowed=_MISSING,
    shift_hours=_MISSING,
    reminder_defaults=_MISSING,
    receives_reminders=_MISSING,
    works_shifts=_MISSING,
    daily_digest_enabled=_MISSING,
    google_email=_MISSING,
) -> dict | None:
    if get_person(person_id) is None:
        return None
    clean_name = _clean_name(name)
    other = find_person_by_normalized_name(clean_name, exclude_id=person_id)
    if other is not None:
        raise ValueError(_name_conflict_message(other["name"]))
    email = None if google_email is _MISSING else clean_google_email(google_email)
    if email:
        taken = find_person_by_google_email(email, exclude_id=person_id)
        if taken is not None:
            raise ValueError(_email_conflict_message(taken["name"]))
    db = get_db()
    table = _people(db)
    new_chat = _clean_chat_id(telegram_chat_id)
    digest_on = None
    if daily_digest_enabled is not _MISSING:
        digest_on = _clean_flag(daily_digest_enabled)
        _require_chat_for_digest(new_chat, digest_on)
    assignments = ["name = ?", "telegram_chat_id = ?"]
    params: list = [clean_name, new_chat]
    if google_email is not _MISSING:
        assignments.append("google_email = ?")
        params.append(email)
    if color is not _MISSING or shift_allowed is not _MISSING or shift_hours is not _MISSING:
        color_value, rules_value, hours_value = _person_color_and_rules(
            color, shift_allowed, shift_hours
        )
        if color is not _MISSING:
            assignments.append("color = ?")
            params.append(color_value)
        if shift_allowed is not _MISSING:
            assignments.append("shift_allowed = ?")
            params.append(rules_value)
        if shift_hours is not _MISSING:
            assignments.append("shift_hours = ?")
            params.append(hours_value)
    if receives_reminders is not _MISSING:
        assignments.append("receives_reminders = ?")
        params.append(_clean_flag(receives_reminders))
    if works_shifts is not _MISSING:
        assignments.append("works_shifts = ?")
        params.append(_clean_flag(works_shifts))
    if daily_digest_enabled is not _MISSING:
        assignments.append("daily_digest_enabled = ?")
        params.append(digest_on)
    elif not new_chat:
        assignments.append("daily_digest_enabled = ?")
        params.append(0)
    params.append(person_id)
    try:
        db.execute(
            f"UPDATE {table} SET {', '.join(assignments)} WHERE id = ?",
            params,
        )
    except sqlite3.IntegrityError as exc:
        if email:
            taken = find_person_by_google_email(email, exclude_id=person_id)
            if taken is not None:
                raise ValueError(_email_conflict_message(taken["name"])) from exc
        raise ValueError(_name_conflict_message(clean_name)) from exc
    if reminder_defaults is not _MISSING:
        replace_person_reminder_defaults(person_id, reminder_defaults, commit=False)
    db.commit()
    return get_person(person_id)


def shift_event_count(person_id: int) -> int:
    db = get_db()
    tables = {
        row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if "events" not in tables:
        return 0
    cols = {row[1] for row in db.execute("PRAGMA table_info(events)")}
    if "shift_person_id" not in cols:
        return 0
    row = db.execute(
        "SELECT COUNT(*) FROM events WHERE is_shift = 1 AND shift_person_id = ?",
        (person_id,),
    ).fetchone()
    return int(row[0] if row else 0)


def delete_person(person_id: int, *, reassign_to: int | None = None) -> bool:
    person = get_person(person_id)
    if person is None:
        return False
    db = get_db()
    table = _people(db)
    refs = reminder_recipient_event_ids(person_id)
    shifts = shift_event_count(person_id)
    if refs or shifts:
        if reassign_to is None:
            raise ValueError(_delete_referenced_message(person["name"], len(refs), shifts))
        try:
            target_id = int(reassign_to)
        except (TypeError, ValueError) as exc:
            raise ValueError("האדם להעברה לא נמצא") from exc
        if target_id == person_id:
            raise ValueError("אי אפשר להעביר לאותו אדם")
        if get_person(target_id) is None:
            raise ValueError("האדם להעברה לא נמצא")
        _remap_person_refs(db, person_id, target_id)
    else:
        rows = db.execute("SELECT id, recipient_ids FROM reminders").fetchall()
        for row in rows:
            leftover = [item for item in _parse_recipient_ids(row["recipient_ids"]) if item != person_id]
            if leftover != _parse_recipient_ids(row["recipient_ids"]):
                db.execute(
                    "UPDATE reminders SET recipient_ids = ? WHERE id = ?",
                    (json.dumps(leftover), row["id"]),
                )
    from app.mcp.keys import revoke_keys_for_user
    from app.oauth.tokens import revoke_grants_for_user

    revoke_keys_for_user(db, person_id)
    revoke_grants_for_user(db, person_id)
    cursor = db.execute(f"DELETE FROM {table} WHERE id = ?", (person_id,))
    db.commit()
    return cursor.rowcount > 0


def reminders_for_events(event_ids: list[int] | None = None) -> dict[int, list[dict]]:
    db = get_db()
    if event_ids is not None and not event_ids:
        return {}
    cols = {row[1] for row in db.execute("PRAGMA table_info(reminders)")}
    select_cols = "id, event_id, offset_minutes, recipient_ids, sent_at"
    if "person_id" in cols:
        select_cols = "id, event_id, person_id, offset_minutes, recipient_ids, sent_at"
    order = (
        "ORDER BY offset_minutes, person_id, id"
        if "person_id" in cols
        else "ORDER BY offset_minutes, id"
    )
    if event_ids is None:
        rows = db.execute(
            f"""
            SELECT {select_cols}
            FROM reminders
            {order}
            """
        ).fetchall()
    else:
        marks = ",".join("?" for _ in event_ids)
        rows = db.execute(
            f"""
            SELECT {select_cols}
            FROM reminders
            WHERE event_id IN ({marks})
            {order}
            """,
            tuple(event_ids),
        ).fetchall()
    grouped: dict[int, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["event_id"], []).append(reminder_to_dict(row))
    return grouped


def attach_reminders(events: list[dict]) -> list[dict]:
    grouped = reminders_for_events([event["id"] for event in events if event.get("id") is not None])
    for event in events:
        event["reminders"] = grouped.get(event.get("id"), [])
    return events


def replace_event_reminders(event_id: int, reminders: list[dict], *, commit: bool = True) -> None:
    """מחליף את תזכורות האירוע — שורה לכל (אדם, offset).

    אותו (person_id, offset) שומר ``sent_at``. ``sent_at`` בפריט (ייבוא)
    נשמר רק בשורה חדשה.
    """
    db = get_db()
    cols = {row[1] for row in db.execute("PRAGMA table_info(reminders)")}
    select_cols = "id, offset_minutes, recipient_ids, sent_at"
    if "person_id" in cols:
        select_cols = "id, person_id, offset_minutes, recipient_ids, sent_at"
    existing = db.execute(
        f"SELECT {select_cols} FROM reminders WHERE event_id = ?",
        (event_id,),
    ).fetchall()
    by_key: dict[tuple[int, int], list] = {}
    for row in existing:
        person_id = _person_id_from_row(row)
        if person_id is None:
            continue
        by_key.setdefault((person_id, int(row["offset_minutes"])), []).append(row)

    seen: set[tuple[int, int]] = set()
    for item in reminders:
        offset = int(item["offset_minutes"])
        person_id = item.get("person_id")
        if person_id is None:
            ids = list(item.get("recipient_ids") or [])
            if not ids:
                continue
            person_id = int(ids[0])
        else:
            person_id = int(person_id)
        ids_json = json.dumps([person_id])
        key = (person_id, offset)
        seen.add(key)
        rows = by_key.get(key) or []
        if rows:
            primary = rows[0]
            if "person_id" in cols:
                db.execute(
                    """
                    UPDATE reminders
                    SET person_id = ?, recipient_ids = ?
                    WHERE id = ?
                    """,
                    (person_id, ids_json, primary["id"]),
                )
            else:
                if (primary["recipient_ids"] or "[]") != ids_json:
                    db.execute(
                        "UPDATE reminders SET recipient_ids = ?, sent_at = NULL WHERE id = ?",
                        (ids_json, primary["id"]),
                    )
                    db.execute(
                        "DELETE FROM reminder_sends WHERE reminder_id = ?",
                        (primary["id"],),
                    )
            for extra in rows[1:]:
                db.execute("DELETE FROM reminder_sends WHERE reminder_id = ?", (extra["id"],))
                db.execute("DELETE FROM reminders WHERE id = ?", (extra["id"],))
        else:
            if "person_id" in cols:
                db.execute(
                    """
                    INSERT INTO reminders
                        (event_id, person_id, offset_minutes, recipient_ids, sent_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (event_id, person_id, offset, ids_json, item.get("sent_at")),
                )
            else:
                db.execute(
                    """
                    INSERT INTO reminders (event_id, offset_minutes, recipient_ids, sent_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (event_id, offset, ids_json, item.get("sent_at")),
                )

    for key, rows in by_key.items():
        if key not in seen:
            for row in rows:
                db.execute("DELETE FROM reminder_sends WHERE reminder_id = ?", (row["id"],))
                db.execute("DELETE FROM reminders WHERE id = ?", (row["id"],))

    if commit:
        db.commit()


def delete_reminders_for_event(event_id: int, *, commit: bool = True) -> None:
    db = get_db()
    db.execute("DELETE FROM reminders WHERE event_id = ?", (event_id,))
    if commit:
        db.commit()


def ensure_reminder_sends_per_chat(db) -> None:
    """מוסיף chat_id ל-reminder_sends. שורה ישנה מקבלת chat_id ריק (= כל הצ'אטים)."""
    from app.database import _schema_execute, exclusive_schema_transaction

    with exclusive_schema_transaction(db):
        tables = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "reminder_sends" not in tables:
            return
        cols = {row[1] for row in db.execute("PRAGMA table_info(reminder_sends)")}
        if "chat_id" in cols:
            return
        _schema_execute(db, "ALTER TABLE reminder_sends RENAME TO reminder_sends_legacy")
        _schema_execute(
            db,
            """
            CREATE TABLE reminder_sends (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reminder_id INTEGER NOT NULL,
                occurrence_date TEXT NOT NULL,
                chat_id TEXT NOT NULL DEFAULT '',
                sent_at TEXT,
                UNIQUE (reminder_id, occurrence_date, chat_id),
                FOREIGN KEY (reminder_id) REFERENCES reminders(id) ON DELETE CASCADE
            )
            """,
        )
        db.execute(
            """
            INSERT INTO reminder_sends (reminder_id, occurrence_date, chat_id, sent_at)
            SELECT reminder_id, occurrence_date, '', sent_at FROM reminder_sends_legacy
            """
        )
        _schema_execute(db, "DROP TABLE reminder_sends_legacy")
        _schema_execute(
            db,
            "CREATE INDEX IF NOT EXISTS idx_reminder_sends_reminder ON reminder_sends(reminder_id)",
        )


def mark_reminder_sent(
    reminder_id: int,
    sent_at: datetime | None = None,
    *,
    occurrence_date: str | None = None,
    chat_id: str | None = None,
) -> None:
    """חותמת שליחה.

    ``chat_id`` — רק הצ'אט הזה (כשל חלקי לא שולח שוב לאחרים).
    בלי ``occurrence_date`` ובלי צ'אט — ``sent_at`` על שורת התזכורת (חד-פעמי).
    עם תאריך מופע — שורה ב-``reminder_sends``.
    """
    db = get_db()
    stamp = sent_at or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    text = stamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if chat_id or occurrence_date:
        db.execute(
            """
            INSERT INTO reminder_sends (reminder_id, occurrence_date, chat_id, sent_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(reminder_id, occurrence_date, chat_id) DO NOTHING
            """,
            (reminder_id, (occurrence_date or "")[:10], str(chat_id or ""), text),
        )
    if not chat_id and not occurrence_date:
        db.execute(
            "UPDATE reminders SET sent_at = ? WHERE id = ? AND sent_at IS NULL",
            (text, reminder_id),
        )
    db.commit()


def sent_occurrence_keys() -> set[tuple[int, str]]:
    db = get_db()
    rows = db.execute(
        "SELECT reminder_id, occurrence_date FROM reminder_sends"
    ).fetchall()
    return {(row["reminder_id"], row["occurrence_date"]) for row in rows}


def sent_chat_keys() -> set[tuple[int, str, str]]:
    db = get_db()
    rows = db.execute(
        "SELECT reminder_id, occurrence_date, chat_id FROM reminder_sends"
    ).fetchall()
    return {
        (row["reminder_id"], row["occurrence_date"], row["chat_id"] or "")
        for row in rows
    }


def clear_reminder_delivery(event_id: int, *, commit: bool = True) -> None:
    """מאפס חותמות שליחה אחרי שינוי שעה/תאריך, כדי שהתזכורת תישלח מחדש."""
    db = get_db()
    db.execute(
        """
        DELETE FROM reminder_sends
        WHERE reminder_id IN (SELECT id FROM reminders WHERE event_id = ?)
        """,
        (event_id,),
    )
    db.execute("UPDATE reminders SET sent_at = NULL WHERE event_id = ?", (event_id,))
    if commit:
        db.commit()


def clear_reminder_sends(reminder_id: int, *, commit: bool = False) -> None:
    db = get_db()
    db.execute("DELETE FROM reminder_sends WHERE reminder_id = ?", (reminder_id,))
    if commit:
        db.commit()


def load_reminder_rows() -> list[dict]:
    """שורות גולמיות לחישוב due — אירוע + תזכורת, בלי סינון זמן."""
    db = get_db()
    cols = {row[1] for row in db.execute("PRAGMA table_info(reminders)")}
    event_cols = {row[1] for row in db.execute("PRAGMA table_info(events)")}
    person_select = "r.person_id AS person_id," if "person_id" in cols else "NULL AS person_id,"
    interval_select = (
        "e.recurrence_interval AS recurrence_interval"
        if "recurrence_interval" in event_cols
        else "1 AS recurrence_interval"
    )
    rows = db.execute(
        f"""
        SELECT
            r.id AS id,
            r.event_id AS event_id,
            {person_select}
            r.offset_minutes AS offset_minutes,
            r.recipient_ids AS recipient_ids,
            r.sent_at AS sent_at,
            e.title AS title,
            e.gregorian_date AS gregorian_date,
            e.hebrew_date AS hebrew_date,
            e.time AS time,
            e.description AS description,
            e.end_date AS end_date,
            e.recurrence_freq AS recurrence_freq,
            e.recurrence_calendar AS recurrence_calendar,
            e.recurrence_until AS recurrence_until,
            e.recurrence_count AS recurrence_count,
            {interval_select}
        FROM reminders r
        JOIN events e ON e.id = r.event_id
        ORDER BY r.id
        """
    ).fetchall()
    return [dict(row) for row in rows]


def _apply_imported_person_extras(db, person_id: int, person: dict) -> None:
    """צבע, כללי משמרת ודגלים רק אם המפתח בקובץ — ייבוא ישן לא מוחק אותם."""
    assignments = []
    params: list = []
    if "color" in person:
        color_value, _ignored, _hours = _person_color_and_rules(
            person.get("color"), _MISSING, _MISSING
        )
        assignments.append("color = ?")
        params.append(color_value)
    if "shift_allowed" in person:
        _ignored, rules_value, _hours = _person_color_and_rules(
            _MISSING, person.get("shift_allowed"), _MISSING
        )
        assignments.append("shift_allowed = ?")
        params.append(rules_value)
    if "shift_hours" in person:
        _ignored, _rules, hours_value = _person_color_and_rules(
            _MISSING, _MISSING, person.get("shift_hours")
        )
        assignments.append("shift_hours = ?")
        params.append(hours_value)
    has_role_keys = "receives_reminders" in person or "works_shifts" in person
    if has_role_keys:
        if "receives_reminders" in person:
            assignments.append("receives_reminders = ?")
            params.append(_clean_flag(person.get("receives_reminders")))
        if "works_shifts" in person:
            assignments.append("works_shifts = ?")
            params.append(_clean_flag(person.get("works_shifts")))
    else:
        works = 1 if ("color" in person or "shift_allowed" in person) else 0
        assignments.append("receives_reminders = ?")
        params.append(1)
        assignments.append("works_shifts = ?")
        params.append(works)
    table = _people(db)
    chat_row = db.execute(
        f"SELECT telegram_chat_id FROM {table} WHERE id = ?",
        (person_id,),
    ).fetchone()
    imported_chat = str(chat_row["telegram_chat_id"] or "").strip() if chat_row else ""
    if "daily_digest_enabled" in person:
        digest = _clean_flag(person.get("daily_digest_enabled"))
        if digest and not imported_chat:
            digest = 0
        assignments.append("daily_digest_enabled = ?")
        params.append(digest)
    elif not imported_chat:
        assignments.append("daily_digest_enabled = ?")
        params.append(0)
    if "google_email" in person:
        assignments.append("google_email = ?")
        params.append(clean_google_email(person.get("google_email")))
    if not assignments:
        return
    params.append(person_id)
    db.execute(
        f"UPDATE {table} SET {', '.join(assignments)} WHERE id = ?",
        params,
    )


def upsert_person_for_import(person: dict, *, replace_ids: bool) -> None:
    """ייבוא אדם. בייבוא replace מזהים נשמרים כדי ש-recipient_ids ימשיכו להתאים."""
    if not isinstance(person, dict):
        raise ValueError("Each reminder person must be an object")
    name = _clean_name(person.get("name"))
    chat_id = _clean_chat_id(person.get("telegram_chat_id"))
    raw_id = person.get("id")
    person_id = None
    if raw_id is not None and raw_id != "":
        try:
            person_id = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise ValueError("reminder person id must be an integer") from exc

    db = get_db()
    table = _people(db)
    saved_id = None
    by_name = db.execute(
        f"""
        SELECT id FROM {table}
        WHERE lower(trim(name)) = lower(trim(?))
        ORDER BY id LIMIT 1
        """,
        (name,),
    ).fetchone()
    try:
        if person_id is not None:
            existing = db.execute(
                f"SELECT id FROM {table} WHERE id = ?",
                (person_id,),
            ).fetchone()
            if by_name and by_name["id"] != person_id:
                raise ValueError(_name_conflict_message(name))
            if existing:
                db.execute(
                    f"UPDATE {table} SET name = ?, telegram_chat_id = ? WHERE id = ?",
                    (name, chat_id, person_id),
                )
                saved_id = person_id
            else:
                db.execute(
                    f"INSERT INTO {table} (id, name, telegram_chat_id) VALUES (?, ?, ?)",
                    (person_id, name, chat_id),
                )
                saved_id = person_id
        elif replace_ids:
            if by_name:
                db.execute(
                    f"UPDATE {table} SET telegram_chat_id = ? WHERE id = ?",
                    (chat_id, by_name["id"]),
                )
                saved_id = by_name["id"]
            else:
                cursor = db.execute(
                    f"INSERT INTO {table} (name, telegram_chat_id) VALUES (?, ?)",
                    (name, chat_id),
                )
                saved_id = cursor.lastrowid
        else:
            if by_name:
                db.execute(
                    f"UPDATE {table} SET telegram_chat_id = ? WHERE id = ?",
                    (chat_id, by_name["id"]),
                )
                saved_id = by_name["id"]
            else:
                cursor = db.execute(
                    f"INSERT INTO {table} (name, telegram_chat_id) VALUES (?, ?)",
                    (name, chat_id),
                )
                saved_id = cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        raise ValueError(_name_conflict_message(name)) from exc
    if saved_id is not None:
        _apply_imported_person_extras(db, saved_id, person)
        if "reminder_defaults" in person:
            replace_person_reminder_defaults(
                saved_id, person.get("reminder_defaults"), commit=False
            )


def delete_all_people() -> None:
    db = get_db()
    db.execute(f"DELETE FROM {_people(db)}")


def delete_all_reminders() -> None:
    get_db().execute("DELETE FROM reminders")
