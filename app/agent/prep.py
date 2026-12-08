"""Prep coverage: for each upcoming round, how much practice you logged in the topics it usually covers.

Plain counting over rows the owner created, no model and no score:
- rounds: interview rounds still "upcoming" within the window (default 14 days).
- topics per round kind (a fixed table, shown in the result): technical -> python, sql, dsa, web, ml, cs;
  oa -> dsa, sql, python; hr -> behavioral, project; phone and other -> every category.
- practice: answers recorded in the last 30 days, counted per topic, with the average self-rating.
- "none logged" means zero answers in those topics in the lookback. It says nothing about what you know
  from outside this app.
- "least practiced" is the relevant topic with the fewest answers (ties go to the table order), shown only
  when the round has more than one topic.
"""

import datetime as dt
import sqlite3

from .. import db

ALL = ("python", "sql", "dsa", "web", "ml", "cs", "behavioral", "project")
TOPICS = {
    "technical": ("python", "sql", "dsa", "web", "ml", "cs"),
    "oa": ("dsa", "sql", "python"),
    "hr": ("behavioral", "project"),
    "phone": ALL,
    "other": ALL,
}
LOOKBACK_DAYS = 30


def _day(value):
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def prep_coverage(conn: sqlite3.Connection, today: dt.date | None = None, window_days: int = 14) -> dict:
    if not 3 <= window_days <= 60:
        raise ValueError("window_days must be between 3 and 60")
    today = today or dt.date.today()
    end = today + dt.timedelta(days=window_days)
    since = dt.datetime.combine(today - dt.timedelta(days=LOOKBACK_DAYS), dt.time.min).timestamp()
    stats = {r["category"]: r for r in db.query(conn, """
        SELECT q.category AS category, COUNT(*) AS answers, AVG(s.self_rating) AS avg_rating
        FROM practice_session s JOIN question q ON q.id = s.question_id
        WHERE s.created_at >= ? GROUP BY q.category""", (since,))}
    rounds = []
    for r in db.query(conn, """SELECT id, application_id, company, role, kind, scheduled_at
                               FROM interview_event WHERE status = 'upcoming' ORDER BY scheduled_at, id"""):
        day = _day(r["scheduled_at"])
        if day is None or not today <= day <= end:
            continue
        topics = TOPICS.get(r["kind"], ALL)
        per = [{"topic": t, "answers": stats[t]["answers"] if t in stats else 0,
                "avg_rating": round(stats[t]["avg_rating"], 1) if t in stats and stats[t]["avg_rating"] is not None else None}
               for t in topics]
        total = sum(p["answers"] for p in per)
        least = min(per, key=lambda p: p["answers"])["topic"] if len(per) > 1 else None
        days_until = (day - today).days
        if total == 0:
            note = f"No practice answers logged in these topics in the last {LOOKBACK_DAYS} days."
        else:
            note = f"{total} practice answer(s) in these topics in the last {LOOKBACK_DAYS} days."
        rounds.append({"interview_id": r["id"], "application_id": r["application_id"], "company": r["company"],
                       "role": r["role"], "kind": r["kind"], "date": day.isoformat(), "days_until": days_until,
                       "topics": per, "answers": total, "none_logged": total == 0,
                       "least_practiced": least, "note": note})
    return {"window_days": window_days, "lookback_days": LOOKBACK_DAYS, "rounds": rounds,
            "none_logged": sum(1 for x in rounds if x["none_logged"])}
