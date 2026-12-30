"""A plain-text digest of the week and what is coming.

Built from the same rows the page already shows: the weekly counts, the funnel, the
applications that have gone quiet, and the dates already in the diary. It carries
company, role, status, dates and counts - never notes, answers or job-description text -
so it is safe to paste to a mentor or into a message.
"""

from __future__ import annotations

import datetime as dt
import sqlite3

from . import db, followup, weekly

DAY = 86400.0


def _date(value: float) -> str:
    return dt.datetime.fromtimestamp(value).date().isoformat()


def _pretty(iso: str) -> str:
    try:
        return dt.date.fromisoformat(iso[:10]).strftime("%d %b")
    except (TypeError, ValueError):
        return iso or ""


def digest(conn: sqlite3.Connection, now: float | None = None, days: int = 7, horizon: int = 14) -> dict:
    now = db.now() if now is None else now
    days = max(1, min(int(days), 90))
    horizon = max(1, min(int(horizon), 90))

    week = weekly.summary(conn, now=now, days=days)
    quiet = followup.quiet(conn, now=now, days=days)

    rounds = db.query(
        conn,
        """
        SELECT e.kind, e.scheduled_at,
               COALESCE(NULLIF(e.company, ''), a.company) AS company,
               COALESCE(NULLIF(e.role, ''), a.role) AS role
        FROM interview_event e
        LEFT JOIN application a ON a.id = e.application_id
        WHERE e.status = 'upcoming' AND e.scheduled_at IS NOT NULL AND e.scheduled_at != ''
        ORDER BY e.scheduled_at ASC
        """,
    )
    soon = now + horizon * DAY
    upcoming_rounds = []
    for row in rounds:
        try:
            when = dt.datetime.fromisoformat(row["scheduled_at"]).timestamp()
        except ValueError:
            continue
        if now - DAY <= when <= soon:
            upcoming_rounds.append({
                "kind": row["kind"] or "round",
                "on": row["scheduled_at"][:10],
                "company": row["company"] or "",
                "role": row["role"] or "",
            })

    deadlines = []
    for row in db.query(
        conn,
        "SELECT company, role, deadline FROM application WHERE deadline IS NOT NULL AND deadline != '' ORDER BY deadline ASC",
    ):
        parsed = None
        try:
            parsed = dt.date.fromisoformat(row["deadline"][:10])
        except ValueError:
            continue
        delta = (parsed - dt.datetime.fromtimestamp(now).date()).days
        if 0 <= delta <= horizon:
            deadlines.append({"company": row["company"], "role": row["role"], "on": row["deadline"][:10]})

    counts = week["counts"]
    bits = []
    if counts["applications_added"]:
        bits.append(f"{counts['applications_added']} application{'s' if counts['applications_added'] != 1 else ''} added")
    if counts["status_changes"]:
        bits.append(f"{counts['status_changes']} status change{'s' if counts['status_changes'] != 1 else ''}")
    if counts["rounds_added"]:
        bits.append(f"{counts['rounds_added']} round{'s' if counts['rounds_added'] != 1 else ''} added")
    if counts["rounds_completed"]:
        bits.append(f"{counts['rounds_completed']} round{'s' if counts['rounds_completed'] != 1 else ''} finished")
    if counts["practice_sessions"]:
        rating = f" (avg {week['practice_rating']}/5)" if week["practice_rating"] else ""
        bits.append(f"{counts['practice_sessions']} practice session{'s' if counts['practice_sessions'] != 1 else ''}{rating}")
    if counts["tasks_completed"]:
        bits.append(f"{counts['tasks_completed']} task{'s' if counts['tasks_completed'] != 1 else ''} done")

    lines = [f"Ascent - {_pretty(week['from'])} to {_pretty(week['to'])}"]
    lines.append("This week: " + (", ".join(bits) if bits else "nothing logged yet") + ".")

    applications = db.query(conn, "SELECT status FROM application")
    open_count = sum(1 for row in applications if row["status"] not in ("rejected", "withdrawn"))
    rejected = sum(1 for row in applications if row["status"] == "rejected")
    lines.append(f"Pipeline: {open_count} open, {rejected} rejected, {len(applications)} tracked in all.")

    if quiet["count"]:
        first = quiet["quietest"]
        lines.append(f"Gone quiet: {quiet['count']} open application{'s' if quiet['count'] != 1 else ''}, "
                     f"quietest {first['company']} at {first['days_quiet']} days.")
    else:
        lines.append("Gone quiet: nothing - every open application has activity inside the window.")

    if upcoming_rounds:
        parts = [f"{row['company'] or 'a company'} {row['kind']} on {_pretty(row['on'])}" for row in upcoming_rounds[:5]]
        lines.append(f"Next {horizon} days: {len(upcoming_rounds)} round{'s' if len(upcoming_rounds) != 1 else ''} - " + "; ".join(parts) + ".")
    else:
        lines.append(f"Next {horizon} days: no rounds scheduled.")

    if deadlines:
        parts = [f"{row['company']} on {_pretty(row['on'])}" for row in deadlines[:5]]
        lines.append(f"Deadlines: {len(deadlines)} within {horizon} days - " + "; ".join(parts) + ".")
    else:
        lines.append(f"Deadlines: none within {horizon} days.")

    return {
        "window_days": days,
        "horizon_days": horizon,
        "text": "\n".join(lines),
        "sections": {
            "week": week,
            "quiet": {"count": quiet["count"], "quietest": quiet["quietest"]},
            "upcoming_rounds": upcoming_rounds,
            "deadlines": deadlines,
            "counts": {"open": open_count, "rejected": rejected, "tracked": len(applications)},
        },
    }
