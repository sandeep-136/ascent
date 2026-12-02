import datetime as dt
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from app import db
from app.agent import review

TODAY = dt.date(2026, 12, 2)


def ts(days_ago, hour=12):
    return dt.datetime.combine(TODAY - dt.timedelta(days=days_ago), dt.time(hour)).timestamp()


def fresh():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    c = db.connect(path)
    db.init_db(c)
    return c


def add_q(c, cat):
    return db.insert(c, "question", {"category": cat, "question": f"{cat}?", "difficulty": "medium"})


def answer(c, qid, rating, days_ago):
    db.insert(c, "practice_session", {"question_id": qid, "mode": "practice", "answer_text": "x",
                                      "self_rating": rating, "created_at": ts(days_ago)})


def test_empty_database_is_flagged_empty():
    r = review.weekly_review(fresh(), TODAY)
    assert r["empty"] and r["practice"]["answers"] == 0
    assert [f["kind"] for f in r["focus"]] == ["no_practice"]


def test_window_counts_only_the_last_n_days():
    c = fresh()
    q = add_q(c, "sql")
    answer(c, q, 4, 0); answer(c, q, 4, 6)      # inside a 7-day window
    answer(c, q, 4, 7); answer(c, q, 4, 10)     # before it
    r = review.weekly_review(c, TODAY, days=7)
    assert r["practice"]["answers"] == 2
    assert r["practice"]["previous_answers"] == 2


def test_weak_category_needs_enough_answers_and_low_rating():
    c = fresh()
    q = add_q(c, "dsa")
    answer(c, q, 2, 1)
    assert not any(f["kind"] == "weak_category" for f in review.weekly_review(c, TODAY)["focus"])
    answer(c, q, 3, 2)
    f = [x for x in review.weekly_review(c, TODAY)["focus"] if x["kind"] == "weak_category"]
    assert f and "dsa" in f[0]["text"] and "2.5" in f[0]["why"] and "2 answers" in f[0]["why"]


def test_strong_category_is_not_flagged_weak():
    c = fresh()
    q = add_q(c, "python")
    answer(c, q, 5, 1); answer(c, q, 4, 2)
    assert not any(f["kind"] == "weak_category" for f in review.weekly_review(c, TODAY)["focus"])


def test_practice_drop_compares_with_previous_period():
    c = fresh()
    q = add_q(c, "ml")
    for d in (8, 9, 10): answer(c, q, 4, d)
    answer(c, q, 4, 1)
    f = [x for x in review.weekly_review(c, TODAY)["focus"] if x["kind"] == "practice_drop"]
    assert f and "1 answers" in f[0]["why"] and "3 in the one before" in f[0]["why"]


def test_tasks_done_skipped_and_overdue():
    c = fresh()
    for status, d in (("done", 1), ("done", 2), ("skipped", 3), ("done", 20)):
        db.insert(c, "task", {"title": "t", "status": status, "created_at": ts(30), "completed_at": ts(d)})
    db.insert(c, "task", {"title": "late", "status": "open", "due_date": (TODAY - dt.timedelta(days=2)).isoformat(), "created_at": ts(5)})
    db.insert(c, "task", {"title": "future", "status": "open", "due_date": (TODAY + dt.timedelta(days=2)).isoformat(), "created_at": ts(5)})
    r = review.weekly_review(c, TODAY)
    assert r["tasks"] == {"done": 2, "skipped": 1, "overdue_open": 1}
    assert any(f["kind"] == "overdue_tasks" for f in r["focus"])


def test_repeat_gap_from_saved_analyses():
    c = fresh()
    for miss in (["Docker", "Go"], ["Docker"], ["Kubernetes"]):
        db.insert(c, "jd_analysis", {"jd_text": "x", "missing": json.dumps(miss), "created_at": ts(2)})
    db.insert(c, "jd_analysis", {"jd_text": "x", "missing": json.dumps(["Docker"]), "created_at": ts(40)})
    r = review.weekly_review(c, TODAY)
    assert r["fit"]["top_gaps"][0] == {"skill": "Docker", "times_missing": 2}
    f = [x for x in r["focus"] if x["kind"] == "repeat_gap"]
    assert f and "2 of the 3" in f[0]["why"]


def test_applications_added_pipeline_and_due_soon():
    c = fresh()
    db.insert(c, "application", {"company": "Acme", "role": "Intern", "status": "applied",
              "deadline": (TODAY + dt.timedelta(days=2)).isoformat(), "created_at": ts(1), "updated_at": ts(1)})
    db.insert(c, "application", {"company": "Old", "role": "Intern", "status": "rejected",
              "created_at": ts(30), "updated_at": ts(30)})
    db.insert(c, "application", {"company": "Far", "role": "Intern", "status": "saved",
              "deadline": (TODAY + dt.timedelta(days=20)).isoformat(), "created_at": ts(2), "updated_at": ts(2)})
    r = review.weekly_review(c, TODAY)
    assert r["applications"]["added"] == 2
    assert r["applications"]["pipeline"] == {"applied": 1, "rejected": 1, "saved": 1}
    assert [a["company"] for a in r["applications"]["due_soon"]] == ["Acme"]


def test_rounds_done_and_upcoming():
    c = fresh()
    for status, d in (("done", -1), ("upcoming", 3), ("upcoming", 12), ("done", -30)):
        day = TODAY + dt.timedelta(days=d)
        db.insert(c, "interview_event", {"company": "A", "role": "r", "kind": "technical", "status": status,
                  "scheduled_at": day.isoformat() + "T10:00:00", "created_at": ts(1)})
    r = review.weekly_review(c, TODAY)
    assert r["interviews"] == {"rounds_done": 1, "upcoming_next_7_days": 1}


def test_days_bounds():
    for bad in (0, 61):
        with pytest.raises(ValueError):
            review.weekly_review(fresh(), TODAY, days=bad)
