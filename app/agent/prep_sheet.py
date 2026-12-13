"""One page to read before an interview, for one application.

It assembles what the app already knows and nothing else: the posting, the
latest fit analysis (including the must-have / nice-to-have split), the rounds
on the calendar, and how much practice has been logged. No model is called,
so the sheet is the same every time it is opened for the same data.

The checklist is ordered the way a person would work: close must-have gaps
first, then get ready for the nearest round, then the rest.
"""

import datetime as dt
import json

from .. import db

KIND_LABEL = {"phone": "Phone screen", "oa": "Online assessment",
              "technical": "Technical round", "hr": "HR round", "other": "Round"}
PRACTICE_WINDOW_DAYS = 30


def _date(value):
    try:
        return dt.date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def _days_until(value, today):
    d = _date(value)
    return None if d is None else (d - today).days


def _practice(conn, today):
    since = (dt.datetime.combine(today, dt.time()) - dt.timedelta(days=PRACTICE_WINDOW_DAYS)).timestamp()
    rows = db.query(conn, "SELECT q.category AS category, COUNT(*) AS n "
                          "FROM practice_session p LEFT JOIN question q ON q.id = p.question_id "
                          "WHERE p.created_at >= ? GROUP BY q.category", (since,))
    by_cat = {(r["category"] or "other"): r["n"] for r in rows}
    return {"window_days": PRACTICE_WINDOW_DAYS,
            "total": sum(by_cat.values()),
            "by_category": by_cat}


def _gaps(analysis):
    """(must, nice) missing skills from a stored analysis, with their cues."""
    if not analysis:
        return [], []
    extracted = json.loads(analysis["extracted"] or "{}")
    prio = extracted.get("skill_priority") or {}
    missing = json.loads(analysis["missing"] or "[]")
    must, nice = [], []
    for skill in missing:
        verdict = prio.get(skill) or {}
        item = {"skill": skill,
                "cue": verdict.get("cue", ""),
                "where": verdict.get("where", "")}
        (must if verdict.get("priority", "must") == "must" else nice).append(item)
    return must, nice


def build(conn, application_id: int, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    app_row = db.get(conn, "application", application_id)
    if not app_row:
        raise LookupError("application not found")

    analysis = db.query(conn, "SELECT * FROM jd_analysis WHERE application_id = ? "
                              "ORDER BY created_at DESC, id DESC LIMIT 1", (application_id,))
    analysis = analysis[0] if analysis else None
    must, nice = _gaps(analysis)

    rounds = db.query(conn, "SELECT * FROM interview_event WHERE application_id = ? "
                            "AND status = 'upcoming' ORDER BY scheduled_at", (application_id,))
    for r in rounds:
        r["days_left"] = _days_until(r["scheduled_at"], today)
        r["label"] = KIND_LABEL.get(r["kind"], "Round")

    practice = _practice(conn, today)
    deadline_in = _days_until(app_row.get("deadline"), today)

    checklist = []
    for gap in must[:4]:
        cue = f" ({gap['cue']})" if gap["cue"] else ""
        checklist.append({"kind": "gap", "skill": gap["skill"],
                          "text": f"Close the must-have gap: {gap['skill']}{cue}. "
                                  f"It is in the posting, not on your profile yet."})
    for r in rounds:
        when = r["days_left"]
        prefix = ("today" if when == 0 else
                  f"in {when} days" if when and when > 0 else
                  f"{abs(when)} days ago" if when is not None else "date unknown")
        checklist.append({"kind": "round", "round_id": r["id"],
                          "text": f"{r['label']} {prefix} ({r['scheduled_at'][:10]})."})
    if app_row["status"] == "saved" and deadline_in is not None:
        checklist.append({"kind": "deadline",
                          "text": (f"Not applied yet. Deadline "
                                   f"{'today' if deadline_in == 0 else f'in {deadline_in} days'} "
                                   f"({app_row['deadline']}).")})
    if practice["total"] == 0:
        checklist.append({"kind": "practice",
                          "text": "No practice logged in the last 30 days. Answer one question per gap above."})
    if not analysis:
        checklist.append({"kind": "fit",
                          "text": "No JD analysis for this application yet. Run one to get the gap list."})

    history = db.recent_activity(conn, application_id=application_id, limit=6)

    return {
        "timeline": history,
        "application": {k: app_row.get(k) for k in
                        ("id", "company", "role", "status", "deadline", "applied_on", "url")},
        "fit": ({"analysis_id": analysis["id"],
                 "similarity": analysis["similarity"],
                 "created_at": analysis["created_at"],
                 "must_gaps": len(must), "nice_gaps": len(nice)} if analysis else None),
        "gaps": {"must": must, "nice": nice},
        "rounds": rounds,
        "practice": practice,
        "checklist": checklist,
        "generated_for": today.isoformat(),
    }


def as_text(sheet: dict) -> str:
    """The same sheet as plain text, for copying into notes or a message.

    Built from the dict the API already returns, so the two can never drift:
    there is no second source of truth for the wording.
    """
    a = sheet["application"]
    lines = ["%s - %s" % (a.get("company") or "?", a.get("role") or "?"), ""]
    meta = ["status %s" % (a.get("status") or "-")]
    if a.get("deadline"):
        meta.append("deadline %s" % a["deadline"])
    if a.get("applied_on"):
        meta.append("applied %s" % a["applied_on"])
    lines.append(" - ".join(meta))
    fit = sheet.get("fit")
    if fit:
        lines.append("fit analysis #%s, similarity %.3f" % (fit["analysis_id"], fit["similarity"]))
    lines.append("")

    must = sheet["gaps"]["must"]
    nice = sheet["gaps"]["nice"]
    lines.append("Must-have gaps (%d)" % len(must))
    for g in must:
        lines.append(" - %s%s" % (g["skill"], (" (%s)" % g["cue"]) if g["cue"] else ""))
    if not must:
        lines.append(" - none")
    lines.append("")
    lines.append("Nice-to-have gaps (%d)" % len(nice))
    for g in nice:
        lines.append(" - %s%s" % (g["skill"], (" (%s)" % g["cue"]) if g["cue"] else ""))
    if not nice:
        lines.append(" - none")
    lines.append("")

    rounds = sheet["rounds"]
    lines.append("Rounds")
    if rounds:
        for r in rounds:
            when = r.get("days_left")
            rel = ("today" if when == 0 else
                   "in %d days" % when if when and when > 0 else
                   "%d days ago" % abs(when) if when is not None else "date unknown")
            lines.append(" - %s %s (%s)" % (r["label"], rel, r["scheduled_at"][:10]))
    else:
        lines.append(" - none scheduled")
    lines.append("")

    practice = sheet["practice"]
    lines.append("Practice in the last %d days: %d" % (practice["window_days"], practice["total"]))
    lines.append("")

    timeline = sheet.get("timeline") or []
    lines.append("History")
    if timeline:
        for item in timeline:
            lines.append(" - %s  %s" % (item["at"][:10], item["summary"]))
    else:
        lines.append(" - nothing logged yet")
    lines.append("")
    lines.append("What to do next")
    for item in sheet["checklist"]:
        lines.append(" - %s" % item["text"])
    if not sheet["checklist"]:
        lines.append(" - nothing outstanding")
    return "\n".join(lines) + "\n"
