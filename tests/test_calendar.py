import datetime as dt
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import calendar_ics, db

TODAY = dt.date(2026, 12, 5)
NOW = dt.datetime(2026, 12, 5, 9, 0, tzinfo=dt.timezone.utc)


def fresh():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    c = db.connect(path)
    db.init_db(c)
    return c


def app(c, company="Acme", status="applied", deadline=None, follow=None, role="Intern"):
    return db.insert(c, "application", {"company": company, "role": role, "status": status, "deadline": deadline,
                                        "follow_up_due": follow, "created_at": 1.0, "updated_at": 1.0})


def rnd(c, when, status="upcoming", app_id=None, company="Acme", kind="technical"):
    return db.insert(c, "interview_event", {"application_id": app_id, "company": company, "role": "Intern", "kind": kind,
                                            "scheduled_at": when, "status": status, "created_at": 1.0})


def build(c):
    return calendar_ics.build(c, TODAY, NOW)


def test_empty_calendar_is_valid_with_zero_events():
    text, n = build(fresh())
    assert n == 0 and text.startswith("BEGIN:VCALENDAR\r\n") and text.endswith("END:VCALENDAR\r\n")
    assert "VEVENT" not in text


def test_deadline_and_followup_become_all_day_events():
    c = fresh()
    aid = app(c, deadline="2026-12-10", follow="2026-12-07")
    text, n = build(c)
    assert n == 2
    assert f"UID:app-{aid}-deadline@ascent" in text and "DTSTART;VALUE=DATE:20261210" in text
    assert "DTEND;VALUE=DATE:20261211" in text and "DTSTART;VALUE=DATE:20261207" in text
    assert "SUMMARY:Deadline: Acme\\, Intern" in text and "SUMMARY:Follow up: Acme\\, Intern" in text


def test_year_end_all_day_rolls_over():
    c = fresh()
    app(c, deadline="2026-12-31")
    assert "DTEND;VALUE=DATE:20270101" in build(c)[0]


def test_today_is_included_and_past_is_excluded():
    c = fresh()
    app(c, "Today", deadline="2026-12-05")
    app(c, "Yesterday", deadline="2026-12-04", follow="2026-11-30")
    text, n = build(c)
    assert n == 1 and "Today" in text and "Yesterday" not in text


def test_closed_applications_are_excluded():
    c = fresh()
    for s in ("offer", "rejected", "withdrawn"):
        app(c, s, s, deadline="2026-12-20")
    app(c, "Open", "saved", deadline="2026-12-20")
    text, n = build(c)
    assert n == 1 and "Open" in text


def test_only_upcoming_rounds_in_the_future_are_included():
    c = fresh()
    rnd(c, "2026-12-08T14:30", company="Soon")
    rnd(c, "2026-12-08T10:00", status="done", company="Done")
    rnd(c, "2026-12-08T10:00", status="cancelled", company="Cancelled")
    rnd(c, "2026-12-01T10:00", company="Past")
    text, n = build(c)
    assert n == 1 and "Soon" in text
    assert "DTSTART:20261208T143000" in text and "DTEND:20261208T153000" in text
    assert "Done" not in text and "Cancelled" not in text and "Past" not in text


def test_bad_dates_are_skipped_not_fatal():
    c = fresh()
    app(c, deadline="soon", follow="")
    rnd(c, "not a date")
    assert build(c)[1] == 0


def test_text_escaping():
    assert calendar_ics.esc("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"
    c = fresh()
    app(c, "Foo; Bar, Inc", deadline="2026-12-09")
    assert "Foo\\; Bar\\, Inc" in build(c)[0]


def test_long_lines_fold_at_75_octets_and_unfold_back():
    c = fresh()
    app(c, "Ünïcode " * 12, deadline="2026-12-09")
    text, _ = build(c)
    for line in text.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75
    unfolded = text.replace("\r\n ", "")
    assert "SUMMARY:Deadline: " + ("Ünïcode " * 12) + "\\, Intern" in unfolded
    assert "\r\n " in text


def test_uids_are_stable_between_runs_and_unique():
    c = fresh()
    app(c, deadline="2026-12-09", follow="2026-12-08")
    rnd(c, "2026-12-09T09:00")
    uids = lambda t: sorted(l for l in t.split("\r\n") if l.startswith("UID:"))
    a, b = uids(build(c)[0]), uids(build(c)[0])
    assert a == b and len(set(a)) == 3


def test_events_have_required_fields_and_balanced_blocks():
    c = fresh()
    app(c, deadline="2026-12-09")
    rnd(c, "2026-12-09T09:00")
    text, n = build(c)
    assert text.count("BEGIN:VEVENT") == text.count("END:VEVENT") == n == 2
    assert text.count("DTSTAMP:20261205T090000Z") == 2 and "VERSION:2.0" in text and "PRODID:" in text
