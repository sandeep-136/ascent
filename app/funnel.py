"""The funnel: how far applications actually get, and how long the first round takes.

Two questions the tracker could answer but did not: of the applications that were sent,
how many reached a screen, a round, an offer; and how many days pass between applying
and the first round. Both are read from rows that already exist - the application, the
append-only status entries in the activity log, and the interview rounds - and nothing
is written or estimated.
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3

from . import db

DAY = 86400.0
STAGES = ("saved", "applied", "oa", "interview", "offer")
OFF_RAMPS = ("rejected", "withdrawn")


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return float(ordered[middle])
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def funnel(conn: sqlite3.Connection, now: float | None = None) -> dict:
    now = db.now() if now is None else now
    applications = db.query(conn, "SELECT id, company, role, status, applied_on, created_at FROM application")
    status_rows = db.query(
        conn,
        "SELECT application_id, detail FROM activity WHERE kind = 'status' AND application_id IS NOT NULL",
    )

    reached_by = {}
    for row in applications:
        reached_by.setdefault(row["id"], set()).add(row["status"])
    for row in status_rows:
        try:
            detail = json.loads(row["detail"] or "{}")
        except (TypeError, ValueError):
            detail = {}
        for key in ("from", "to"):
            value = detail.get(key)
            if value:
                reached_by.setdefault(row["application_id"], set()).add(value)

    # A stage counts as reached when the application has ever held that status or a
    # later one: an application recorded straight as "oa" did pass through applied,
    # even if nobody logged the step. Without this, a later stage could outnumber an
    # earlier one and a conversion could exceed 100%.
    furthest = {}
    for app_id, seen in reached_by.items():
        indexes = [STAGES.index(status) for status in seen if status in STAGES]
        if indexes:
            furthest[app_id] = max(indexes)
    reached = {
        stage: sum(1 for index in furthest.values() if index >= position)
        for position, stage in enumerate(STAGES)
    }

    conversions = []
    for index in range(1, len(STAGES)):
        earlier, later = STAGES[index - 1], STAGES[index]
        denominator = reached[earlier]
        conversions.append({
            "from": earlier,
            "to": later,
            "numerator": reached[later],
            "denominator": denominator,
            "share": round(reached[later] / denominator, 4) if denominator else None,
        })

    outcomes = {"open": 0, "rejected": 0, "withdrawn": 0}
    for row in applications:
        status = row["status"]
        if status in OFF_RAMPS:
            outcomes[status] += 1
        else:
            outcomes["open"] += 1

    rounds = db.query(
        conn,
        """
        SELECT application_id, MIN(scheduled_at) AS first_round
        FROM interview_event
        WHERE scheduled_at IS NOT NULL AND scheduled_at != ''
        GROUP BY application_id
        """,
    )
    by_id = {row["id"]: row for row in applications}
    waits = []
    for row in rounds:
        application = by_id.get(row["application_id"])
        if application is None:
            continue
        first_round = _date(row["first_round"])
        if first_round is None:
            continue
        started = _date(application["applied_on"])
        if started is None:
            started = dt.datetime.fromtimestamp(application["created_at"]).date()
        waits.append((first_round - started).days)

    return {
        "applications": len(applications),
        "stages": list(STAGES),
        "reached": reached,
        "conversions": conversions,
        "outcomes": outcomes,
        "days_to_first_round": {
            "median": _median(waits),
            "applications": len(waits),
            "fastest": min(waits) if waits else None,
            "slowest": max(waits) if waits else None,
        },
    }
