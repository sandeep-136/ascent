"""One search box over the things the tracker already holds.

Applications, interview rounds and tasks are searched separately and returned
in groups, because a hit in a round is a different thing to a hit in an
application. Each hit carries the field that matched and a short snippet around
the match, so the list can show why it is in the results instead of repeating
the row.
"""

from __future__ import annotations

import sqlite3

from . import db

SNIPPET_BEFORE = 30
SNIPPET_AFTER = 70
DEFAULT_LIMIT = 12


def snippet(text: str, query: str, before: int = SNIPPET_BEFORE, after: int = SNIPPET_AFTER) -> str:
    """The part of `text` around the first match, with ellipses where it was cut."""
    if not text:
        return ""
    position = text.lower().find(query.lower())
    if position < 0:
        return text[: before + after] + ("…" if len(text) > before + after else "")
    start = max(0, position - before)
    end = min(len(text), position + len(query) + after)
    out = text[start:end].replace("\n", " ").strip()
    return ("…" if start > 0 else "") + out + ("…" if end < len(text) else "")


def _first_field(row: dict, fields, query: str):
    for field in fields:
        value = row.get(field) or ""
        if query.lower() in value.lower():
            return field, snippet(value, query)
    return None, ""


def search(conn: sqlite3.Connection, query: str, limit: int = DEFAULT_LIMIT) -> dict:
    """Search applications, rounds and tasks. A blank query returns nothing."""
    text = (query or "").strip()
    if not text:
        return {"query": "", "applications": [], "rounds": [], "tasks": [], "total": 0}
    pattern = f"%{text}%"

    applications = []
    for row in db.query(conn, """
            SELECT id, company, role, status, source, notes FROM application
            WHERE company LIKE ? OR role LIKE ? OR source LIKE ? OR notes LIKE ?
            ORDER BY updated_at DESC LIMIT ?""",
            (pattern, pattern, pattern, pattern, limit)):
        field, snip = _first_field(row, ("company", "role", "source", "notes"), text)
        applications.append({"id": row["id"], "company": row["company"], "role": row["role"],
                             "status": row["status"], "field": field, "snippet": snip})

    rounds = []
    for row in db.query(conn, """
            SELECT e.id, e.application_id, e.company, e.role, e.kind, e.scheduled_at,
                   e.status, e.notes, e.outcome FROM interview_event e
            WHERE e.company LIKE ? OR e.role LIKE ? OR e.notes LIKE ? OR e.outcome LIKE ?
            ORDER BY e.scheduled_at DESC LIMIT ?""",
            (pattern, pattern, pattern, pattern, limit)):
        field, snip = _first_field(row, ("company", "role", "notes", "outcome"), text)
        rounds.append({"id": row["id"], "application_id": row["application_id"],
                       "company": row["company"], "role": row["role"], "kind": row["kind"],
                       "scheduled_at": row["scheduled_at"], "status": row["status"],
                       "field": field, "snippet": snip})

    tasks = []
    for row in db.query(conn, """
            SELECT id, title, status, due_date FROM task
            WHERE title LIKE ? ORDER BY due_date IS NULL, due_date ASC LIMIT ?""",
            (pattern, limit)):
        tasks.append({"id": row["id"], "title": row["title"], "status": row["status"],
                      "due_date": row["due_date"], "field": "title",
                      "snippet": snippet(row["title"], text)})

    return {
        "query": text,
        "applications": applications,
        "rounds": rounds,
        "tasks": tasks,
        "total": len(applications) + len(rounds) + len(tasks),
    }
