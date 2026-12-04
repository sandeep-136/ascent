"""Pipeline health: counts and "gone quiet" applications, from what the owner logged.

Plain rules, no model. Every number can be traced to application rows:

- stages: how many applications sit in each status.
- heard back: of the applications that were sent (applied, oa, interview, offer,
  rejected), the share now past "applied". A rejection counts as hearing back.
  Withdrawn and saved applications are left out. It is only as accurate as the
  statuses the owner keeps up to date.
- gone quiet: still "applied", at least `quiet_days` days since the applied date
  (or the day it was saved when no applied date is set), no interview round
  logged for it, and no follow-up date in the future.
"""

import datetime as dt
import sqlite3

from .. import db

STAGES = ["saved", "applied", "oa", "interview", "offer", "rejected", "withdrawn"]
SENT = ("applied", "oa", "interview", "offer", "rejected")
HEARD = ("oa", "interview", "offer", "rejected")
MIN_SENT_FOR_RATE = 5   # a share over fewer applications is noise


def _day(value):
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def pipeline_summary(conn: sqlite3.Connection, today: dt.date | None = None, quiet_days: int = 14) -> dict:
    if not 3 <= quiet_days <= 90:
        raise ValueError("quiet_days must be between 3 and 90")
    today = today or dt.date.today()
    rows = db.query(conn, """SELECT id, company, role, status, applied_on, follow_up_due, created_at
                             FROM application""")
    counts = {s: 0 for s in STAGES}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    sent = sum(counts.get(s, 0) for s in SENT)
    heard = sum(counts.get(s, 0) for s in HEARD)
    with_round = {r["application_id"] for r in db.query(
        conn, "SELECT DISTINCT application_id FROM interview_event WHERE application_id IS NOT NULL")}

    quiet = []
    for r in rows:
        if r["status"] != "applied" or r["id"] in with_round:
            continue
        since = _day(r["applied_on"]) or dt.date.fromtimestamp(r["created_at"])
        fu = _day(r["follow_up_due"])
        if fu is not None and fu >= today:
            continue
        waited = (today - since).days
        if waited >= quiet_days:
            quiet.append({"id": r["id"], "company": r["company"], "role": r["role"], "since": since.isoformat(),
                          "days_waiting": waited, "follow_up_due": r["follow_up_due"],
                          "why": f"Applied {waited} days ago, no round logged, "
                                 + ("follow-up date has passed." if fu else "no follow-up date set.")})
    quiet.sort(key=lambda q: -q["days_waiting"])

    return {
        "total": len(rows),
        "stages": counts,
        "sent": sent,
        "heard_back": heard,
        "heard_back_pct": round(100 * heard / sent) if sent >= MIN_SENT_FOR_RATE else None,
        "rate_note": None if sent >= MIN_SENT_FOR_RATE else
            f"Needs at least {MIN_SENT_FOR_RATE} sent applications before a share means anything.",
        "quiet_days": quiet_days,
        "quiet": quiet,
        "empty": len(rows) == 0,
    }
