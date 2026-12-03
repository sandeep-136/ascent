"""Read-only backup of everything the owner created, as one JSON document.

Includes: profile, skills, projects, applications, interview rounds, tasks,
practice answers, mock sessions, saved JD analyses and the agent run trace.
Excludes: the seeded question bank (rebuilt on startup) and every internal
profile_field key beginning with "_" (passphrase hash, salt, session secret). Nothing is written.
"""

import datetime as dt
import json
import sqlite3

from . import db

FORMAT = "ascent-export/1"
_JSON_COLS = {
    "project": ("tech", "highlights"),
    "jd_analysis": ("extracted", "matched", "missing", "suggestions"),
    "agent_run": ("input", "steps", "output"),
    "question": ("tags", "model_points"),
}
_TABLES = ["profile_field", "skill", "project", "application", "interview_event", "task",
           "practice_session", "mock_session", "mock_session_item", "jd_analysis", "agent_run"]


def _rows(conn: sqlite3.Connection, table: str, where: str = "") -> list[dict]:
    rows = db.query(conn, f"SELECT * FROM {table} {where}")
    for r in rows:
        for col in _JSON_COLS.get(table, ()):
            try:
                r[col] = json.loads(r[col] or "null")
            except (TypeError, ValueError):
                pass
    return rows


def build(conn: sqlite3.Connection, now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    data = {t: _rows(conn, t) for t in _TABLES if t != "profile_field"}
    # internal keys start with "_" and hold the passphrase hash, salt and session secret
    data["profile_field"] = _rows(conn, "profile_field", "WHERE key NOT LIKE '\\_%' ESCAPE '\\'")
    data["question"] = _rows(conn, "question", "WHERE source != 'bank'")
    return {"format": FORMAT, "exported_at": now.isoformat(timespec="seconds"),
            "counts": {t: len(v) for t, v in data.items()}, "data": data}
