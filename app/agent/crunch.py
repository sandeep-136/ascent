"""Crowded days: dates in the next two weeks where several logged things land together.

Plain rules from rows the owner created, no model:
- items: an application deadline (saved/applied/oa/interview applications), and an
  interview round that is still "upcoming". Follow-up dates are left out, they are
  soft reminders, not commitments.
- crowded day: 2 or more items on the same date.
- busy stretch: 3 or more items across two back-to-back dates, unless both dates are
  already crowded days on their own. A stretch can overlap a crowded day it contains.
Past dates and anything beyond the window are ignored.
"""

import datetime as dt
import sqlite3

from .. import db

ACTIVE = ("saved", "applied", "oa", "interview")


def _day(value):
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def crunch(conn: sqlite3.Connection, today: dt.date | None = None, window_days: int = 14) -> dict:
    if not 3 <= window_days <= 60:
        raise ValueError("window_days must be between 3 and 60")
    today = today or dt.date.today()
    end = today + dt.timedelta(days=window_days)
    items: dict[dt.date, list[dict]] = {}

    def add(day, label, kind, app_id):
        if day is not None and today <= day <= end:
            items.setdefault(day, []).append({"label": label, "kind": kind, "application_id": app_id})

    for r in db.query(conn, "SELECT id, company, role, status, deadline FROM application"):
        if r["status"] in ACTIVE and r["deadline"]:
            add(_day(r["deadline"]), f"Deadline: {r['company']}, {r['role']}", "deadline", r["id"])
    for r in db.query(conn, """SELECT id, application_id, company, role, kind, scheduled_at
                               FROM interview_event WHERE status = 'upcoming'"""):
        add(_day(r["scheduled_at"]), f"Interview ({r['kind']}): {r['company']}, {r['role']}", "interview",
            r["application_id"])

    days = sorted(items)
    flags = []
    crowded = set()
    for d in days:
        if len(items[d]) >= 2:
            crowded.add(d)
            flags.append({"type": "crowded_day", "start": d.isoformat(), "end": d.isoformat(),
                          "count": len(items[d]), "items": items[d],
                          "why": f"{len(items[d])} things on {d.isoformat()}."})
    for d in days:
        nxt = d + dt.timedelta(days=1)
        if nxt in items and len(items[d]) + len(items[nxt]) >= 3 and not (d in crowded and nxt in crowded):
            flags.append({"type": "busy_stretch", "start": d.isoformat(), "end": nxt.isoformat(),
                          "count": len(items[d]) + len(items[nxt]), "items": items[d] + items[nxt],
                          "why": f"{len(items[d]) + len(items[nxt])} things across {d.isoformat()} and {nxt.isoformat()}."})
    flags.sort(key=lambda f: (f["start"], f["type"]))
    return {"window_days": window_days, "today": today.isoformat(), "flags": flags,
            "dated_items": sum(len(v) for v in items.values())}
