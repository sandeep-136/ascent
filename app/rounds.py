"""Rounds whose date has passed and whose outcome nobody logged.

The app tells people to log an outcome after a round, and then nothing checks whether
they did. A round that was scheduled three days ago and still says "upcoming" makes the
prep suggestions and the follow-up maths wrong, so it is worth naming. Reads only the
interview rounds and their applications; writes nothing.
"""

from __future__ import annotations

import datetime as dt
import sqlite3

from . import db

DAY = 86400.0


def awaiting_outcome(conn: sqlite3.Connection, now: float | None = None, grace_days: int = 1) -> dict:
    now = db.now() if now is None else now
    grace_days = max(0, min(int(grace_days), 30))
    cutoff = now - grace_days * DAY

    rows = db.query(
        conn,
        """
        SELECT e.id, e.kind, e.scheduled_at, e.status,
               COALESCE(NULLIF(e.company, ''), a.company) AS company,
               COALESCE(NULLIF(e.role, ''), a.role) AS role,
               e.application_id
        FROM interview_event e
        LEFT JOIN application a ON a.id = e.application_id
        WHERE e.status = 'upcoming' AND e.scheduled_at IS NOT NULL AND e.scheduled_at != ''
        ORDER BY e.scheduled_at ASC
        """,
    )

    late = []
    for row in rows:
        try:
            when = dt.datetime.fromisoformat(row["scheduled_at"]).timestamp()
        except ValueError:
            continue
        # a round exactly at the grace edge still counts as inside the window: the
        # nudge is for rounds older than the grace period, not for the boundary
        if when >= cutoff:
            continue
        late.append({
            "id": row["id"],
            "company": row["company"] or "",
            "role": row["role"] or "",
            "kind": row["kind"] or "round",
            "scheduled_at": row["scheduled_at"][:10],
            "days_ago": int((now - when) // DAY),
            "application_id": row["application_id"],
        })

    late.sort(key=lambda row: row["days_ago"], reverse=True)
    return {
        "grace_days": grace_days,
        "count": len(late),
        "rounds": late,
        "oldest": late[0] if late else None,
    }
