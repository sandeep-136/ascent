"""Deadlines that are about to be missed.

A deadline only matters while the application is still unsent: once it is applied, the
date is history. This reads the applications and returns the ones whose deadline falls
inside the window (or has just passed) and whose status is still "saved", with how many
days are left. Nothing is written and nothing is inferred beyond the date and status.
"""

from __future__ import annotations

import datetime as dt
import sqlite3

from . import db

DAY = 86400.0


def _parse(value: str):
    try:
        return dt.date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def at_risk(conn: sqlite3.Connection, now: float | None = None, days: int = 3) -> dict:
    now = db.now() if now is None else now
    days = max(1, min(int(days), 60))
    today = dt.datetime.fromtimestamp(now).date()

    rows = db.query(
        conn,
        "SELECT id, company, role, status, deadline FROM application "
        "WHERE deadline IS NOT NULL AND deadline != '' ORDER BY deadline ASC",
    )

    risky, overdue = [], []
    for row in rows:
        when = _parse(row["deadline"])
        if when is None:
            continue
        left = (when - today).days
        entry = {
            "id": row["id"],
            "company": row["company"],
            "role": row["role"],
            "status": row["status"],
            "deadline": when.isoformat(),
            "days_left": left,
        }
        if row["status"] != "saved":
            continue
        if left < 0:
            entry["days_left"] = left
            overdue.append(entry)
        elif left <= days:
            risky.append(entry)

    risky.sort(key=lambda row: row["days_left"])
    overdue.sort(key=lambda row: row["days_left"])
    return {
        "window_days": days,
        "count": len(risky) + len(overdue),
        "at_risk": risky,
        "overdue": overdue,
        "soonest": (risky + overdue)[0] if (risky or overdue) else None,
    }
