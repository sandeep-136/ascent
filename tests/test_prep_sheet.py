import datetime as dt
import json

from app import db
from app.agent import prep_sheet

TODAY = dt.date(2026, 12, 10)


def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


def app_row(c, **kw):
    row = {"company": "Northwind", "role": "Backend Intern", "status": "applied",
           "jd_text": "Python required", "created_at": 1.0, "updated_at": 1.0}
    row.update(kw)
    return db.insert(c, "application", row)


def analysis(c, aid, missing, prio):
    return db.insert(c, "jd_analysis", {
        "application_id": aid, "jd_text": "jd",
        "extracted": json.dumps({"skill_priority": prio}),
        "matched": json.dumps([]), "missing": json.dumps(missing),
        "similarity": 0.42, "suggestions": json.dumps([]), "llm_used": 0,
        "created_at": 2.0})


def test_missing_application_raises():
    c = conn()
    try:
        prep_sheet.build(c, 999, TODAY)
        assert False, "expected LookupError"
    except LookupError:
        pass


def test_sheet_without_analysis_asks_for_one():
    c = conn()
    aid = app_row(c)
    sheet = prep_sheet.build(c, aid, TODAY)
    assert sheet["fit"] is None
    assert any(item["kind"] == "fit" for item in sheet["checklist"])
    assert sheet["gaps"]["must"] == []


def test_gaps_split_by_stored_priority():
    c = conn()
    aid = app_row(c)
    analysis(c, aid, ["Docker", "Terraform", "Redis"], {
        "Docker": {"priority": "must", "cue": "required", "where": "clause"},
        "Terraform": {"priority": "nice", "cue": "a plus", "where": "clause"},
        "Redis": {"priority": "nice", "cue": "nice to have", "where": "heading"},
    })
    sheet = prep_sheet.build(c, aid, TODAY)
    assert [g["skill"] for g in sheet["gaps"]["must"]] == ["Docker"]
    assert [g["skill"] for g in sheet["gaps"]["nice"]] == ["Terraform", "Redis"]
    assert sheet["fit"]["must_gaps"] == 1 and sheet["fit"]["nice_gaps"] == 2


def test_checklist_puts_must_gaps_before_rounds():
    c = conn()
    aid = app_row(c)
    analysis(c, aid, ["Docker"], {"Docker": {"priority": "must", "cue": "required"}})
    db.insert(c, "interview_event", {
        "application_id": aid, "company": "Northwind", "role": "Backend Intern",
        "kind": "technical", "scheduled_at": "2026-12-14T10:00", "status": "upcoming",
        "created_at": 3.0})
    sheet = prep_sheet.build(c, aid, TODAY)
    kinds = [item["kind"] for item in sheet["checklist"]]
    assert kinds.index("gap") < kinds.index("round")
    assert "Docker" in sheet["checklist"][0]["text"]


def test_round_days_left_and_label():
    c = conn()
    aid = app_row(c)
    db.insert(c, "interview_event", {
        "application_id": aid, "company": "N", "role": "r", "kind": "hr",
        "scheduled_at": "2026-12-13T09:00", "status": "upcoming", "created_at": 3.0})
    db.insert(c, "interview_event", {
        "application_id": aid, "company": "N", "role": "r", "kind": "oa",
        "scheduled_at": "2026-12-09T09:00", "status": "done", "created_at": 3.0})
    sheet = prep_sheet.build(c, aid, TODAY)
    assert len(sheet["rounds"]) == 1  # done rounds are not listed
    assert sheet["rounds"][0]["days_left"] == 3
    assert sheet["rounds"][0]["label"] == "HR round"


def test_deadline_item_only_for_unapplied():
    c = conn()
    saved = app_row(c, status="saved", deadline="2026-12-15")
    applied = app_row(c, status="applied", deadline="2026-12-15")
    assert any(i["kind"] == "deadline" for i in prep_sheet.build(c, saved, TODAY)["checklist"])
    assert not any(i["kind"] == "deadline" for i in prep_sheet.build(c, applied, TODAY)["checklist"])


def test_practice_counts_come_from_logged_answers():
    c = conn()
    aid = app_row(c)
    q = db.insert(c, "question", {"category": "sql", "question": "q?", "tags": "[]"})
    now = dt.datetime.combine(TODAY, dt.time(12, 0)).timestamp()
    db.insert(c, "practice_session", {"question_id": q, "mode": "practice",
                                      "answer_text": "a", "self_rating": 3,
                                      "llm_feedback": "", "created_at": now})
    sheet = prep_sheet.build(c, aid, TODAY)
    assert sheet["practice"]["total"] == 1
    assert sheet["practice"]["by_category"]["sql"] == 1


def test_api_endpoint_returns_the_sheet():
    from fastapi.testclient import TestClient
    import os, sys, tempfile
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.environ["ASCENT_DB"] = path
    from app.main import app
    with TestClient(app, headers={"X-Ascent-Client": "1"}) as client:
        client.post("/api/auth/setup", json={"passphrase": "test passphrase 123"})
        r = client.post("/api/applications", json={"company": "C", "role": "R", "status": "applied"})
        aid = r.json()["id"]
        sheet = client.get(f"/api/applications/{aid}/prep-sheet")
        assert sheet.status_code == 200
        assert sheet.json()["application"]["company"] == "C"
        assert client.get("/api/applications/99999/prep-sheet").status_code == 404



def test_as_text_carries_every_part_of_the_sheet():
    c = conn()
    aid = app_row(c)
    analysis(c, aid, ["REST API", "Redis"], {"REST API": {"priority": "must", "cue": "must have"},
                                             "Redis": {"priority": "nice", "cue": "nice to have"}})
    db.insert(c, "interview_event", {"application_id": aid, "kind": "technical", "status": "upcoming",
                                     "scheduled_at": "2026-12-14T10:00:00", "created_at": 3.0})
    sheet = prep_sheet.build(c, aid, today=TODAY)
    text = prep_sheet.as_text(sheet)

    assert text.startswith("Northwind - Backend Intern")
    assert "status applied" in text
    assert "fit analysis #%s" % sheet["fit"]["analysis_id"] in text
    assert "Must-have gaps (1)" in text and " - REST API (must have)" in text
    assert "Nice-to-have gaps (1)" in text and " - Redis (nice to have)" in text
    assert "Rounds" in text and "Technical round in 4 days (2026-12-14)" in text
    assert "Practice in the last 30 days: 0" in text
    assert "What to do next" in text
    for item in sheet["checklist"]:
        assert item["text"] in text
    assert text.endswith("\n")


def test_as_text_handles_an_empty_sheet():
    c = conn()
    aid = app_row(c, status="saved", deadline=None)
    sheet = prep_sheet.build(c, aid, today=TODAY)
    text = prep_sheet.as_text(sheet)
    assert "Must-have gaps (0)" in text and " - none" in text
    assert " - none scheduled" in text
    assert "No JD analysis for this application yet." in text
