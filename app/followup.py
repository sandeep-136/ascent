"""Applications that have gone quiet.

A follow-up is easy to forget: the application is still open, nothing has happened
for a week, and nothing on the page says so. This reads the applications and the
activity log and returns the ones whose last entry is older than the window. It
writes nothing and infers nothing beyond "the newest row about this application is
older than N days".
"""

from __future__ import annotations

import datetime as dt
import sqlite3

from . import db

DAY = 86400.0
LIVE_STATUSES = ("saved", "applied", "oa", "interview")


def _date(when: float) -> str:
    return dt.datetime.fromtimestamp(when).date().isoformat()


def quiet(conn: sqlite3.Connection, now: float | None = None, days: int = 7) -> dict:
    """Applications still open with nothing logged in the last `days` days."""
    now = db.now() if now is None else now
    days = max(1, min(int(days), 90))
    cutoff = now - days * DAY

    rows = db.query(
        conn,
        """
        SELECT a.id, a.company, a.role, a.status, a.created_at, a.follow_up_due,
               MAX(act.created_at) AS last_activity
        FROM application a
        LEFT JOIN activity act ON act.application_id = a.id
        GROUP BY a.id
        """,
    )

    out = []
    for row in rows:
        if row["status"] not in LIVE_STATUSES:
            continue
        last = row["last_activity"] if row["last_activity"] is not None else row["created_at"]
        if last is None or last > cutoff:
            continue
        due = row["follow_up_due"] or ""
        out.append({
            "id": row["id"],
            "company": row["company"],
            "role": row["role"],
            "status": row["status"],
            "last_activity": _date(last),
            "days_quiet": int((now - last) // DAY),
            "follow_up_due": due,
            "follow_up_overdue": bool(due and due < _date(now)),
        })

    out.sort(key=lambda row: (-row["days_quiet"], row["company"].lower()))
    return {
        "window_days": days,
        "cutoff": _date(cutoff),
        "count": len(out),
        "quiet": out,
        "quietest": out[0] if out else None,
        "overdue_follow_ups": sum(1 for row in out if row["follow_up_overdue"]),
    }
