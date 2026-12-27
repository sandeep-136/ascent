"""What moved in the last seven days.

Counts only, read from rows that already exist: applications added, status
changes from the activity log, rounds added and completed, practice sessions and
the tasks that were actually finished. Nothing is inferred and nothing is
written.
"""

from __future__ import annotations

import datetime as dt
import sqlite3

from . import db

DAY = 86400.0


def _count(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> int:
    rows = db.query(conn, sql, params)
    return int(rows[0]["n"]) if rows else 0


def summary(conn: sqlite3.Connection, now: float | None = None, days: int = 7) -> dict:
    now = db.now() if now is None else now
    start = now - days * DAY

    applications = _count(conn, "SELECT count(*) AS n FROM application WHERE created_at >= ?", (start,))
    status_changes = _count(conn, "SELECT count(*) AS n FROM activity WHERE kind = 'status' AND created_at >= ?", (start,))
    rounds_added = _count(conn, "SELECT count(*) AS n FROM interview_event WHERE created_at >= ?", (start,))
    rounds_done = _count(conn, "SELECT count(*) AS n FROM interview_event WHERE status = 'done' AND created_at >= ?", (start,))
    tasks_done = _count(conn, "SELECT count(*) AS n FROM task WHERE status = 'done' AND completed_at IS NOT NULL AND completed_at >= ?", (start,))
    practice = db.query(conn, "SELECT count(*) AS n, AVG(self_rating) AS rating FROM practice_session WHERE created_at >= ?", (start,))
    practice_sessions = int(practice[0]["n"]) if practice else 0
    practice_rating = practice[0]["rating"] if practice else None

    activity = db.query(conn, "SELECT created_at FROM activity WHERE created_at >= ? ORDER BY created_at ASC", (start,))
    buckets = {}
    for row in activity:
        day = dt.datetime.fromtimestamp(row["created_at"]).date().isoformat()
        buckets[day] = buckets.get(day, 0) + 1
    by_day = []
    today = dt.datetime.fromtimestamp(now).date()
    for offset in range(days - 1, -1, -1):
        day = (today - dt.timedelta(days=offset)).isoformat()
        by_day.append({"date": day, "activity": buckets.get(day, 0)})

    busiest = max(by_day, key=lambda row: row["activity"]) if by_day else None
    return {
        "window_days": days,
        "from": (today - dt.timedelta(days=days - 1)).isoformat(),
        "to": today.isoformat(),
        "counts": {
            "applications_added": applications,
            "status_changes": status_changes,
            "rounds_added": rounds_added,
            "rounds_completed": rounds_done,
            "practice_sessions": practice_sessions,
            "tasks_completed": tasks_done,
        },
        "practice_rating": round(float(practice_rating), 2) if practice_rating is not None else None,
        "by_day": by_day,
        "busiest_day": busiest["date"] if busiest and busiest["activity"] else None,
    }
