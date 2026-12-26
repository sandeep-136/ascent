"""A read-only check of the tracker's own data.

The tracker has taken imports, edits and deletes from several directions, so it
is worth being able to ask whether anything is inconsistent: two applications
for the same company and role, a round whose application is gone, a task
pointing at a row that no longer exists, an application nothing was ever logged
against. This module reports; it never repairs.
"""

from __future__ import annotations

import sqlite3

from . import db


def _key(text: str) -> str:
    return " ".join((text or "").split()).lower()


def check(conn: sqlite3.Connection) -> dict:
    applications = db.query(conn, "SELECT id, company, role, status FROM application ORDER BY id ASC")

    # Two rows for the same company and role. The add path refuses new ones, so
    # anything here arrived by import or by "add anyway".
    groups = {}
    for row in applications:
        groups.setdefault((_key(row["company"]), _key(row["role"])), []).append(row)
    duplicates = [
        {"company": rows[0]["company"], "role": rows[0]["role"],
         "ids": [row["id"] for row in rows], "statuses": [row["status"] for row in rows]}
        for rows in groups.values() if len(rows) > 1
    ]

    ids = {row["id"] for row in applications}
    orphan_rounds = db.query(conn, """
        SELECT e.id, e.company, e.role, e.scheduled_at, e.application_id
        FROM interview_event e
        WHERE e.application_id IS NOT NULL""")
    orphan_rounds = [row for row in orphan_rounds if row["application_id"] not in ids]

    tasks = db.query(conn, """
        SELECT id, title, status, ref_kind, ref_id FROM task
        WHERE ref_id IS NOT NULL AND ref_kind != ''""")
    known = {
        "application": ids,
        "interview_event": {row["id"] for row in db.query(conn, "SELECT id FROM interview_event")},
        "jd_analysis": {row["id"] for row in db.query(conn, "SELECT id FROM jd_analysis")},
    }
    dangling_tasks = [
        {"id": row["id"], "title": row["title"], "status": row["status"],
         "ref_kind": row["ref_kind"], "ref_id": row["ref_id"]}
        for row in tasks
        if row["ref_kind"] in known and row["ref_id"] not in known[row["ref_kind"]]
    ]

    logged = {row["application_id"] for row in
              db.query(conn, "SELECT DISTINCT application_id FROM activity WHERE application_id IS NOT NULL")}
    silent = [{"id": row["id"], "company": row["company"], "role": row["role"], "status": row["status"]}
              for row in applications if row["id"] not in logged]

    issues = {
        "duplicates": duplicates,
        "orphan_rounds": [{"id": row["id"], "company": row["company"], "role": row["role"],
                           "scheduled_at": row["scheduled_at"], "application_id": row["application_id"]}
                          for row in orphan_rounds],
        "dangling_tasks": dangling_tasks,
        "without_activity": silent,
    }
    return {
        "checked": {"applications": len(applications)},
        "issues": issues,
        "counts": {name: len(rows) for name, rows in issues.items()},
        "total": sum(len(rows) for rows in issues.values()),
    }
