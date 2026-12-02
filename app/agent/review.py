"""Weekly review: a deterministic look back over the last N days.

Everything here is counted from rows the owner created (tasks closed,
practice answers, applications, rounds, saved JD analyses). The "focus"
suggestions are plain rules, each carrying the numbers that triggered it,
so a suggestion can always be traced to data. No model is involved.
"""

import datetime as dt
import json
import sqlite3

from .. import db

MIN_ANSWERS_FOR_WEAK = 2   # a category average over fewer answers is noise


def _epoch(day: dt.date) -> float:
    return dt.datetime.combine(day, dt.time.min).timestamp()


def weekly_review(conn: sqlite3.Connection, today: dt.date | None = None, days: int = 7) -> dict:
    if not 1 <= days <= 60:
        raise ValueError("days must be between 1 and 60")
    today = today or dt.date.today()
    start_d = today - dt.timedelta(days=days - 1)
    prev_start_d = start_d - dt.timedelta(days=days)
    start, prev_start, end = _epoch(start_d), _epoch(prev_start_d), _epoch(today + dt.timedelta(days=1))

    tasks = {r["status"]: r["c"] for r in db.query(conn, """
        SELECT status, COUNT(*) AS c FROM task
        WHERE status IN ('done','skipped') AND completed_at >= ? AND completed_at < ?
        GROUP BY status""", (start, end))}
    overdue = db.query(conn, """SELECT COUNT(*) AS c FROM task
        WHERE status = 'open' AND due_date IS NOT NULL AND due_date < ?""", (today.isoformat(),))[0]["c"]

    def practice(lo, hi):
        return db.query(conn, """
            SELECT q.category AS category, COUNT(*) AS answers, AVG(s.self_rating) AS avg_rating
            FROM practice_session s JOIN question q ON q.id = s.question_id
            WHERE s.created_at >= ? AND s.created_at < ?
            GROUP BY q.category ORDER BY answers DESC, q.category""", (lo, hi))

    cur_cats = practice(start, end)
    prev_total = sum(r["answers"] for r in practice(prev_start, start))
    cur_total = sum(r["answers"] for r in cur_cats)
    for r in cur_cats:
        r["avg_rating"] = round(r["avg_rating"], 2) if r["avg_rating"] is not None else None

    apps_new = db.query(conn, "SELECT COUNT(*) AS c FROM application WHERE created_at >= ? AND created_at < ?",
                        (start, end))[0]["c"]
    pipeline = {r["status"]: r["c"] for r in db.query(conn, "SELECT status, COUNT(*) AS c FROM application GROUP BY status")}
    due_soon = db.query(conn, """SELECT id, company, role, deadline, follow_up_due FROM application
        WHERE status IN ('saved','applied','oa','interview')
          AND ((deadline IS NOT NULL AND deadline >= ? AND deadline <= ?)
            OR (follow_up_due IS NOT NULL AND follow_up_due <= ?))
        ORDER BY COALESCE(deadline, follow_up_due) LIMIT 5""",
        (today.isoformat(), (today + dt.timedelta(days=3)).isoformat(), today.isoformat()))

    rounds_done = db.query(conn, """SELECT COUNT(*) AS c FROM interview_event
        WHERE status = 'done' AND scheduled_at >= ? AND scheduled_at < ?""",
        (start_d.isoformat(), (today + dt.timedelta(days=1)).isoformat()))[0]["c"]
    rounds_next = db.query(conn, """SELECT COUNT(*) AS c FROM interview_event
        WHERE status = 'upcoming' AND scheduled_at >= ? AND scheduled_at < ?""",
        (today.isoformat(), (today + dt.timedelta(days=8)).isoformat()))[0]["c"]

    gap_counts: dict[str, int] = {}
    fits = db.query(conn, "SELECT missing FROM jd_analysis WHERE created_at >= ? AND created_at < ?", (start, end))
    for f in fits:
        for m in json.loads(f["missing"] or "[]"):
            name = m["skill"] if isinstance(m, dict) and "skill" in m else (m if isinstance(m, str) else None)
            if name:
                gap_counts[name] = gap_counts.get(name, 0) + 1
    top_gaps = sorted(gap_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]

    focus = []
    rated = [r for r in cur_cats if r["answers"] >= MIN_ANSWERS_FOR_WEAK and r["avg_rating"] is not None]
    if rated:
        weak = min(rated, key=lambda r: (r["avg_rating"], r["category"]))
        if weak["avg_rating"] <= 3.0:
            focus.append({"kind": "weak_category", "text": f"Practice more {weak['category']} questions.",
                          "why": f"Your self-rating there averaged {weak['avg_rating']} over {weak['answers']} answers (3 or below)."})
    if cur_total == 0:
        focus.append({"kind": "no_practice", "text": "Do one short practice session.",
                      "why": f"No practice answers were recorded in the last {days} days."})
    elif prev_total and cur_total < prev_total:
        focus.append({"kind": "practice_drop", "text": "Get practice volume back up.",
                      "why": f"{cur_total} answers this period versus {prev_total} in the one before."})
    if top_gaps and top_gaps[0][1] >= 2:
        g, n = top_gaps[0]
        focus.append({"kind": "repeat_gap", "text": f"Close the {g} gap or add real evidence for it.",
                      "why": f"{g} was missing in {n} of the {len(fits)} job descriptions you analysed."})
    if overdue:
        focus.append({"kind": "overdue_tasks", "text": f"Clear or skip {overdue} overdue task(s).",
                      "why": "They are still open past their due date."})
    if due_soon:
        first = due_soon[0]
        focus.append({"kind": "due_soon", "text": f"Check {first['company']}: a deadline or follow-up is due.",
                      "why": f"{len(due_soon)} application(s) have a deadline in the next 3 days or a follow-up due."})

    return {
        "period": {"from": start_d.isoformat(), "to": today.isoformat(), "days": days},
        "tasks": {"done": tasks.get("done", 0), "skipped": tasks.get("skipped", 0), "overdue_open": overdue},
        "practice": {"answers": cur_total, "previous_answers": prev_total, "by_category": cur_cats},
        "applications": {"added": apps_new, "pipeline": pipeline, "due_soon": due_soon},
        "interviews": {"rounds_done": rounds_done, "upcoming_next_7_days": rounds_next},
        "fit": {"analyses": len(fits), "top_gaps": [{"skill": k, "times_missing": v} for k, v in top_gaps]},
        "focus": focus,
        "empty": (cur_total == 0 and apps_new == 0 and not fits and not tasks and rounds_done == 0),
    }
