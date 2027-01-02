"""One chronological history for a single application.

The app writes an activity row for most things, but rounds and tasks also exist as rows
of their own. Reading only the log loses anything that was created before logging, and
reading only the tables loses the log's own summaries. So this reads both and lets an
activity row suppress the synthetic entry for the same row, which keeps one event per
thing that actually happened.
"""

from __future__ import annotations

import sqlite3

from . import db

DEFAULT_LIMIT = 100
MAX_LIMIT = 500


def _activity(conn: sqlite3.Connection, app_id: int) -> list[dict]:
    rows = db.query(
        conn,
        """SELECT entity, entity_id, kind, summary, created_at
           FROM activity WHERE application_id = ? ORDER BY created_at ASC, id ASC""",
        (app_id,),
    )
    return [
        {
            "at": float(row["created_at"]),
            "source": "log",
            "entity": row["entity"] or "",
            "entity_id": row["entity_id"],
            "kind": row["kind"] or "",
            "title": row["summary"] or "",
        }
        for row in rows
    ]


def _rounds(conn: sqlite3.Connection, app_id: int) -> list[dict]:
    rows = db.query(
        conn,
        """SELECT id, kind, status, scheduled_at, outcome, created_at
           FROM interview_event WHERE application_id = ? ORDER BY created_at ASC, id ASC""",
        (app_id,),
    )
    out = []
    for row in rows:
        when = row["scheduled_at"] or ""
        bits = [row["kind"] or "round"]
        if when:
            bits.append(f"on {when[:10]}")
        if row["status"] and row["status"] != "upcoming":
            bits.append(f"({row['status']})")
        if row["outcome"]:
            bits.append(f"- {row['outcome']}")
        out.append({
            "at": float(row["created_at"]),
            "source": "round",
            "entity": "interview",
            "entity_id": row["id"],
            "kind": "round",
            "title": " ".join(bits),
        })
    return out


def _tasks(conn: sqlite3.Connection, app_id: int) -> list[dict]:
    rows = db.query(
        conn,
        """SELECT id, title, kind, status, created_at, completed_at
           FROM task WHERE ref_kind = 'application' AND ref_id = ?
           ORDER BY created_at ASC, id ASC""",
        (app_id,),
    )
    out = []
    for row in rows:
        out.append({
            "at": float(row["created_at"]),
            "source": "task",
            "entity": "task",
            "entity_id": row["id"],
            "kind": "task",
            "title": row["title"] or "",
        })
        if row["status"] == "done" and row["completed_at"]:
            out.append({
                "at": float(row["completed_at"]),
                "source": "task",
                "entity": "task",
                "entity_id": row["id"],
                "kind": "task_done",
                "title": f"done: {row['title'] or ''}".strip(),
            })
    return out


def for_application(conn: sqlite3.Connection, app_id: int, limit: int = DEFAULT_LIMIT) -> dict | None:
    app = db.query(
        conn, "SELECT id, company, role, status, created_at FROM application WHERE id = ?", (app_id,)
    )
    if not app:
        return None
    row = app[0]
    limit = max(1, min(int(limit), MAX_LIMIT))

    logged = _activity(conn, app_id)
    # An activity row already tells the story of a round or a task it names, so the
    # synthetic entry for the same row is dropped rather than printed twice.
    covered = {(e["entity"], e["entity_id"]) for e in logged if e["entity_id"] is not None}
    events = list(logged)
    for event in _rounds(conn, app_id) + _tasks(conn, app_id):
        if (event["entity"], event["entity_id"]) in covered:
            continue
        events.append(event)

    events.sort(key=lambda e: (e["at"], e["source"], e["entity_id"] or 0))
    total = len(events)
    kept = events[:limit]
    return {
        "application": {
            "id": row["id"],
            "company": row["company"],
            "role": row["role"],
            "status": row["status"],
        },
        "count": len(kept),
        "total": total,
        "truncated": total > len(kept),
        "events": kept,
    }
