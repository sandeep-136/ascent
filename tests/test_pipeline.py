import datetime as dt
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from app import db
from app.agent import pipeline

TODAY = dt.date(2026, 12, 4)


def fresh():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    c = db.connect(path)
    db.init_db(c)
    return c


def app(c, company, status="applied", applied_days_ago=None, follow_up=None, created_days_ago=0):
    created = dt.datetime.combine(TODAY - dt.timedelta(days=created_days_ago), dt.time(12)).timestamp()
    return db.insert(c, "application", {
        "company": company, "role": "Intern", "status": status,
        "applied_on": (TODAY - dt.timedelta(days=applied_days_ago)).isoformat() if applied_days_ago is not None else None,
        "follow_up_due": follow_up, "created_at": created, "updated_at": created})


def round_for(c, app_id):
    db.insert(c, "interview_event", {"application_id": app_id, "kind": "phone", "scheduled_at": "2026-12-01T10:00",
                                     "status": "done", "created_at": 1.0})


def test_empty_database():
    r = pipeline.pipeline_summary(fresh(), TODAY)
    assert r["empty"] and r["total"] == 0 and r["quiet"] == [] and r["heard_back_pct"] is None


def test_stage_counts():
    c = fresh()
    for s in ["saved", "applied", "applied", "interview", "rejected"]:
        app(c, s + "co", s, 1)
    r = pipeline.pipeline_summary(c, TODAY)
    assert r["stages"]["applied"] == 2 and r["stages"]["saved"] == 1 and r["total"] == 5


def test_heard_back_share_counts_rejection_and_skips_saved_and_withdrawn():
    c = fresh()
    for s in ["saved", "withdrawn"]:
        app(c, s, s)
    for s in ["applied", "applied", "applied", "oa", "rejected"]:
        app(c, s + "x", s, 3)
    r = pipeline.pipeline_summary(c, TODAY)
    assert (r["sent"], r["heard_back"], r["heard_back_pct"]) == (5, 2, 40)


def test_share_hidden_below_minimum_sent():
    c = fresh()
    for _ in range(4):
        app(c, "A", "applied", 2)
    r = pipeline.pipeline_summary(c, TODAY)
    assert r["heard_back_pct"] is None and "at least 5" in r["rate_note"]


def test_quiet_rule_boundaries():
    c = fresh()
    app(c, "Exactly14", applied_days_ago=14)
    app(c, "Only13", applied_days_ago=13)
    app(c, "Old", applied_days_ago=40)
    r = pipeline.pipeline_summary(c, TODAY)
    assert [q["company"] for q in r["quiet"]] == ["Old", "Exactly14"]
    assert r["quiet"][0]["days_waiting"] == 40


def test_quiet_excludes_other_statuses_rounds_and_future_follow_up():
    c = fresh()
    app(c, "Interviewing", "interview", 30)
    with_round = app(c, "HasRound", applied_days_ago=30)
    round_for(c, with_round)
    app(c, "Planned", applied_days_ago=30, follow_up=(TODAY + dt.timedelta(days=2)).isoformat())
    app(c, "FollowToday", applied_days_ago=30, follow_up=TODAY.isoformat())
    app(c, "Overdue", applied_days_ago=30, follow_up=(TODAY - dt.timedelta(days=1)).isoformat())
    app(c, "NoFollow", applied_days_ago=30)
    names = sorted(q["company"] for q in pipeline.pipeline_summary(c, TODAY)["quiet"])
    assert names == ["NoFollow", "Overdue"]


def test_missing_applied_date_falls_back_to_saved_day():
    c = fresh()
    app(c, "NoDate", applied_days_ago=None, created_days_ago=20)
    q = pipeline.pipeline_summary(c, TODAY)["quiet"]
    assert len(q) == 1 and q[0]["days_waiting"] == 20


def test_reason_text_mentions_numbers():
    c = fresh()
    app(c, "Co", applied_days_ago=21)
    assert "21 days" in pipeline.pipeline_summary(c, TODAY)["quiet"][0]["why"]


def test_quiet_days_bounds_and_setting():
    c = fresh()
    app(c, "Co", applied_days_ago=8)
    assert pipeline.pipeline_summary(c, TODAY, quiet_days=7)["quiet"]
    assert not pipeline.pipeline_summary(c, TODAY, quiet_days=14)["quiet"]
    for bad in (2, 91):
        with pytest.raises(ValueError):
            pipeline.pipeline_summary(c, TODAY, quiet_days=bad)
