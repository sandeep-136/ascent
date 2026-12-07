import datetime as dt
import sqlite3

import pytest

from app import db
from app.agent import crunch

TODAY = dt.date(2026, 12, 7)


def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


def app(c, name, status, deadline):
    return db.insert(c, "application", {"company": name, "role": "r", "status": status, "deadline": deadline,
                                        "created_at": 1.0, "updated_at": 1.0})


def rnd(c, name, when, status="upcoming", app_id=None):
    db.insert(c, "interview_event", {"application_id": app_id, "company": name, "role": "r", "kind": "technical",
                                     "scheduled_at": when, "status": status, "created_at": 1.0})


def d(n):
    return (TODAY + dt.timedelta(days=n)).isoformat()


def test_empty_has_no_flags():
    out = crunch.crunch(conn(), TODAY)
    assert out["flags"] == [] and out["dated_items"] == 0


def test_two_deadlines_same_day_is_crowded():
    c = conn(); app(c, "A", "applied", d(3)); app(c, "B", "saved", d(3))
    f = crunch.crunch(c, TODAY)["flags"]
    assert [x["type"] for x in f] == ["crowded_day"] and f[0]["count"] == 2


def test_round_and_deadline_same_day_counts_together():
    c = conn(); app(c, "A", "applied", d(2)); rnd(c, "B", d(2) + "T10:00")
    assert crunch.crunch(c, TODAY)["flags"][0]["count"] == 2


def test_closed_applications_and_finished_rounds_are_ignored():
    c = conn()
    for s in ("offer", "rejected", "withdrawn"):
        app(c, s, s, d(3))
    rnd(c, "X", d(3) + "T10:00", status="done"); rnd(c, "Y", d(3) + "T11:00", status="cancelled")
    assert crunch.crunch(c, TODAY)["dated_items"] == 0


def test_past_and_far_dates_are_ignored_and_window_is_inclusive():
    c = conn(); app(c, "Past", "applied", d(-1)); app(c, "Far", "applied", d(15))
    app(c, "Edge1", "applied", d(14)); app(c, "Edge2", "applied", d(14))
    out = crunch.crunch(c, TODAY)
    assert out["dated_items"] == 2 and out["flags"][0]["start"] == d(14)


def test_busy_stretch_needs_three_items_over_two_days():
    c = conn(); app(c, "A", "applied", d(4)); app(c, "B", "applied", d(5))
    assert crunch.crunch(c, TODAY)["flags"] == []
    app(c, "C", "applied", d(5))
    types = [x["type"] for x in crunch.crunch(c, TODAY)["flags"]]
    assert types == ["busy_stretch", "crowded_day"] or sorted(types) == ["busy_stretch", "crowded_day"]


def test_two_crowded_days_back_to_back_are_not_double_reported_as_stretch():
    c = conn()
    for n in ("A", "B"): app(c, n, "applied", d(4))
    for n in ("C", "D"): app(c, n, "applied", d(5))
    assert [x["type"] for x in crunch.crunch(c, TODAY)["flags"]] == ["crowded_day", "crowded_day"]


def test_bad_dates_are_skipped_and_window_validated():
    c = conn(); app(c, "A", "applied", "not-a-date"); app(c, "B", "applied", None)
    assert crunch.crunch(c, TODAY)["dated_items"] == 0
    with pytest.raises(ValueError):
        crunch.crunch(c, TODAY, window_days=1)
