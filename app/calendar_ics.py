"""Calendar file (.ics) of upcoming dates the owner logged.

Events, all read from rows the owner created and nothing else:
- an application deadline (all-day), for saved/applied/oa/interview applications;
- an application follow-up date (all-day), for the same statuses;
- an interview round that is still "upcoming" (a timed event, one hour, "floating" local time
  so it shows at the same clock time in whatever calendar app opens the file).
Past dates are left out. UIDs are stable per row, so importing the file again updates events
instead of duplicating them in most calendar apps.
"""

import datetime as dt
import sqlite3

from . import db

ACTIVE = ("saved", "applied", "oa", "interview")


def esc(text: str) -> str:
    return (str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def fold(line: str) -> str:
    """RFC 5545: lines longer than 75 octets are folded with CRLF + space."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    parts, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > (75 if not parts else 74):
            parts.append(cur)
            cur, size = "", 0
        cur += ch
        size += n
    parts.append(cur)
    return "\r\n ".join(parts)


def _day(value):
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _when(value):
    try:
        return dt.datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _allday(uid, stamp, day, summary, desc):
    return ["BEGIN:VEVENT", f"UID:{uid}@ascent", f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + dt.timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{esc(summary)}", f"DESCRIPTION:{esc(desc)}", "TRANSP:TRANSPARENT", "END:VEVENT"]


def build(conn: sqlite3.Connection, today: dt.date | None = None, now: dt.datetime | None = None) -> tuple[str, int]:
    now = now or dt.datetime.now(dt.timezone.utc)
    today = today or dt.date.today()
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    ev: list[list[str]] = []
    for a in db.query(conn, "SELECT * FROM application ORDER BY id"):
        if a["status"] not in ACTIVE:
            continue
        who = f"{a['company']}, {a['role']}"
        d = _day(a["deadline"])
        if d and d >= today:
            ev.append(_allday(f"app-{a['id']}-deadline", stamp, d, f"Deadline: {who}",
                              f"Application deadline. Status: {a['status']}."))
        f = _day(a["follow_up_due"])
        if f and f >= today:
            ev.append(_allday(f"app-{a['id']}-followup", stamp, f, f"Follow up: {who}",
                              f"Follow-up date. Status: {a['status']}."))
    for r in db.query(conn, "SELECT * FROM interview_event WHERE status = 'upcoming' ORDER BY scheduled_at"):
        w = _when(r["scheduled_at"])
        if not w or w.date() < today:
            continue
        who = ", ".join(x for x in (r["company"], r["role"]) if x) or "interview"
        end = w + dt.timedelta(hours=1)
        ev.append(["BEGIN:VEVENT", f"UID:round-{r['id']}@ascent", f"DTSTAMP:{stamp}",
                   f"DTSTART:{w:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}",
                   f"SUMMARY:{esc('Interview (' + r['kind'] + '): ' + who)}",
                   f"DESCRIPTION:{esc('Interview round, ' + r['kind'] + '.')}", "END:VEVENT"])
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Ascent//Dates//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:Ascent dates"]
    for e in ev:
        lines += e
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(x) for x in lines) + "\r\n", len(ev)
