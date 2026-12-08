import datetime as dt

import pytest

from app import db
from app.agent import prep

TODAY = dt.date(2026, 12, 8)
NOON = dt.datetime(2026, 12, 1, 12, 0).timestamp()   # inside the 30-day lookback


def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


def rnd(c, kind, n, status="upcoming", company="Acme"):
    when = (TODAY + dt.timedelta(days=n)).isoformat() + "T10:00"
    return db.insert(c, "interview_event", {"application_id": None, "company": company, "role": "r", "kind": kind,
                                            "scheduled_at": when, "status": status, "created_at": 1.0})


def answer(c, category, rating=4, ts=NOON):
    q = db.insert(c, "question", {"category": category, "question": "q?"})
    db.insert(c, "practice_session", {"question_id": q, "mode": "practice", "answer_text": "a",
                                      "self_rating": rating, "created_at": ts})


def test_no_rounds_is_empty():
    out = prep.prep_coverage(conn(), TODAY)
    assert out["rounds"] == [] and out["none_logged"] == 0


def test_round_with_no_practice_says_none_logged():
    c = conn(); rnd(c, "technical", 3)
    r = prep.prep_coverage(c, TODAY)["rounds"][0]
    assert r["none_logged"] and r["answers"] == 0 and "No practice answers" in r["note"]


def test_counts_only_topics_for_the_round_kind():
    c = conn(); rnd(c, "hr", 2)
    answer(c, "behavioral"); answer(c, "behavioral", 2); answer(c, "sql")
    r = prep.prep_coverage(c, TODAY)["rounds"][0]
    by = {t["topic"]: t for t in r["topics"]}
    assert r["answers"] == 2 and by["behavioral"]["answers"] == 2 and by["behavioral"]["avg_rating"] == 3.0
    assert "sql" not in by and r["least_practiced"] == "project"


def test_old_answers_fall_outside_lookback():
    c = conn(); rnd(c, "oa", 1)
    answer(c, "dsa", ts=dt.datetime(2026, 10, 1).timestamp())
    assert prep.prep_coverage(c, TODAY)["rounds"][0]["none_logged"]


def test_done_cancelled_past_and_far_rounds_are_ignored():
    c = conn()
    rnd(c, "technical", 2, status="done"); rnd(c, "technical", 2, status="cancelled")
    rnd(c, "technical", -1); rnd(c, "technical", 15)
    assert prep.prep_coverage(c, TODAY)["rounds"] == []


def test_window_edge_is_inclusive_and_order_is_by_date():
    c = conn(); rnd(c, "phone", 14, company="Late"); rnd(c, "phone", 0, company="Today")
    out = prep.prep_coverage(c, TODAY)["rounds"]
    assert [x["company"] for x in out] == ["Today", "Late"] and out[0]["days_until"] == 0
    assert out[0]["least_practiced"] in prep.ALL


def test_window_validation():
    for n in (2, 61):
        with pytest.raises(ValueError):
            prep.prep_coverage(conn(), TODAY, window_days=n)
