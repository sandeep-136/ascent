import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_fd, DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["ASCENT_DB"] = DB_PATH

from fastapi.testclient import TestClient
from app.main import app

_cm = TestClient(app, headers={"X-Ascent-Client": "1"})
client = _cm.__enter__()
client.post("/api/auth/setup", json={"passphrase": "test passphrase 123"})

import pytest


@pytest.fixture(autouse=True)
def _db_env():
    os.environ["ASCENT_DB"] = DB_PATH

JD = ("SDE Intern at Elip. We need Python, FastAPI, SQL and PostgreSQL. "
      "React and Docker are a plus. Machine learning knowledge preferred. "
      "Full-time hybrid role, 4-6 LPA, Bachelor's degree in Computer Science.")


def test_full_flow():
    # profile
    r = client.put("/api/profile/fields", json={"fields": {
        "name": "Test Candidate", "headline": "CS student",
        "summary": "Python developer building AI tools"}})
    assert r.status_code == 200
    assert client.post("/api/profile/skills", json={
        "name": "Python", "level": "confident", "evidence": "AnswerAloud"}).status_code == 201
    r = client.post("/api/profile/projects", json={
        "title": "AnswerAloud", "description": "Voice learning app",
        "tech": ["Python", "FastAPI"], "url": ""})
    assert r.status_code == 201
    # generated project questions exist
    r = client.get("/api/interview/question", params={"category": "project"})
    assert r.status_code == 200 and "AnswerAloud" in r.json()["question"]
    # application
    r = client.post("/api/applications", json={
        "company": "Elip", "role": "SDE Intern", "status": "saved",
        "deadline": "2099-01-01", "jd_text": JD})
    assert r.status_code == 201
    aid = r.json()["id"]
    # plan
    r = client.post("/api/plan/run")
    assert r.status_code == 200
    plan = r.json()
    assert plan["items"] and plan["steps"] and plan["agent_run_id"]
    # fit
    r = client.post("/api/fit", json={"jd_text": JD, "application_id": aid})
    assert r.status_code == 200
    body = r.json()
    assert any(m["skill"] == "Python" for m in body["matched"])
    assert "Docker" in body["missing"]
    # interview answer
    r = client.get("/api/interview/question", params={"category": "sql"})
    q = r.json()
    r = client.post("/api/interview/answer", json={
        "question_id": q["id"], "answer_text": "An index is a B-tree...", "self_rating": 4})
    assert r.status_code == 201 and r.json()["question"]["model_points"]
    # agent trace recorded
    runs = client.get("/api/agent/runs").json()
    assert any(run["kind"] == "plan" for run in runs)
    # status
    s = client.get("/api/status").json()
    assert s["llm_configured"] is False and s["privacy_mode"] == "block"
    # index page serves
    assert client.get("/").status_code == 200


def test_validation():
    assert client.post("/api/fit", json={"jd_text": "short"}).status_code == 400
    assert client.post("/api/interview/answer", json={
        "question_id": 99999, "answer_text": "x"}).status_code == 404
    assert client.post("/api/tasks/99999/done").status_code == 404


def test_question_tag_param():
    # tag the bank lacks falls back to the category pool (never a dead end)
    r = client.get("/api/interview/question", params={"category": "sql", "tag": "PostgreSQL"})
    assert r.status_code == 200
    assert r.json()["category"] == "sql"


def test_status_reports_commit(monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "abc123def")
    r = client.get("/api/status")
    assert r.status_code == 200
    assert r.json()["commit"] == "abc123def"


def test_interview_round_crud_and_outcome():
    r = client.post("/api/interviews", json={
        "company": "Acme", "role": "SDE Intern", "kind": "technical",
        "scheduled_at": "2099-01-10T10:00:00", "status": "upcoming"})
    assert r.status_code == 201
    iid = r.json()["id"]
    # log the outcome
    r = client.put(f"/api/interviews/{iid}", json={
        "company": "Acme", "role": "SDE Intern", "kind": "technical",
        "scheduled_at": "2099-01-10T10:00:00", "status": "done",
        "outcome": "Moved to next round"})
    assert r.status_code == 200
    rows = client.get("/api/interviews").json()
    row = next(x for x in rows if x["id"] == iid)
    assert row["status"] == "done" and row["outcome"] == "Moved to next round"
    # unknown id
    assert client.put("/api/interviews/99999", json={
        "company": "X", "role": "", "kind": "hr",
        "scheduled_at": "2099-01-01T09:00:00", "status": "done"}).status_code == 404
    # invalid kind rejected
    assert client.post("/api/interviews", json={
        "company": "X", "role": "", "kind": "bogus",
        "scheduled_at": "2099-01-01T09:00:00", "status": "upcoming"}).status_code == 422
    assert client.delete(f"/api/interviews/{iid}").status_code == 200
    assert not any(x["id"] == iid for x in client.get("/api/interviews").json())


# ---- status sync from interview rounds ----
def _app(status):
    # The fixture makes many applications with the same company and role on purpose,
    # so it passes allow_duplicate: the duplicate guard is a product rule, not a test one.
    r = client.post("/api/applications", json={"company": "Sample Co", "role": "SDE Intern",
                                               "status": status, "allow_duplicate": True})
    return r.json()["id"]


def _status(aid):
    return next(a for a in client.get("/api/applications").json() if a["id"] == aid)["status"]


def test_adding_round_advances_application_via_api():
    aid = _app("applied")
    r = client.post("/api/interviews", json={"application_id": aid, "company": "Sample Co",
                                             "kind": "technical", "scheduled_at": "2026-12-01T10:00"})
    ch = r.json()["application_change"]
    assert ch["from"] == "applied" and ch["to"] == "interview"
    assert _status(aid) == "interview"


def test_logging_rejection_closes_application_and_notice_absent_when_no_change():
    aid = _app("interview")
    iid = client.post("/api/interviews", json={"application_id": aid, "company": "Sample Co",
                                               "kind": "hr", "scheduled_at": "2026-12-02T10:00"}).json()
    assert iid["application_change"] is None
    r = client.put(f"/api/interviews/{iid['id']}", json={"application_id": aid, "company": "Sample Co",
                   "kind": "hr", "scheduled_at": "2026-12-02T10:00", "status": "done", "outcome": "Rejected"})
    assert r.json()["application_change"]["to"] == "rejected"
    assert _status(aid) == "rejected"


def test_round_without_application_changes_nothing():
    r = client.post("/api/interviews", json={"company": "Loose Co", "kind": "phone", "scheduled_at": "2026-12-03T10:00"})
    assert r.json()["application_change"] is None


def test_import_applications_csv_round_trip():
    """The CSV this app exports can be read back in, and importing twice adds nothing."""
    client.post("/api/applications", json={"company": "Roundtrip Co", "role": "SDE Intern",
                                           "status": "applied", "notes": "=1+1"})
    exported = client.get("/api/export/applications.csv")
    assert exported.status_code == 200
    assert "'=1+1" in exported.text

    r = client.post("/api/import/applications.csv", content=exported.text,
                    headers={"Content-Type": "text/csv"})
    assert r.status_code == 200
    body = r.json()
    assert body["added"] == 0 and body["duplicates"] >= 1

    r2 = client.post("/api/import/applications.csv", content="role,status\nIntern,saved\n",
                     headers={"Content-Type": "text/csv"})
    assert r2.status_code == 400
    assert r2.json()["detail"]["error"] == "bad_csv"


def test_import_rejects_an_unreadable_file_and_writes_nothing():
    before = client.get("/api/applications").json()
    r = client.post("/api/import/applications.csv", content="", headers={"Content-Type": "text/csv"})
    assert r.status_code == 400
    assert client.get("/api/applications").json() == before


def test_search_route_finds_an_application_and_ignores_a_blank_query():
    client.post("/api/applications", json={"company": "Searchable Systems", "role": "SDE Intern",
                                           "status": "applied", "notes": "met the team at a meetup"})
    r = client.get("/api/search", params={"q": "searchable"})
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 1
    assert any(hit["company"] == "Searchable Systems" for hit in body["applications"])
    blank = client.get("/api/search", params={"q": "  "}).json()
    assert blank["total"] == 0


def test_saving_the_same_company_and_role_twice_is_refused_with_a_pointer():
    first = client.post("/api/applications", json={"company": "Twin Systems", "role": "SDE Intern",
                                                   "status": "applied"})
    assert first.status_code == 201
    again = client.post("/api/applications", json={"company": "  twin   systems ", "role": "sde intern"})
    assert again.status_code == 409
    detail = again.json()["detail"]
    assert detail["error"] == "duplicate_application"
    assert detail["existing_id"] == first.json()["id"]


def test_a_different_role_at_the_same_company_is_not_a_duplicate():
    client.post("/api/applications", json={"company": "Multi Systems", "role": "SDE Intern"})
    other = client.post("/api/applications", json={"company": "Multi Systems", "role": "Data Intern"})
    assert other.status_code == 201


def test_allow_duplicate_lets_a_repeat_through_and_is_not_stored():
    client.post("/api/applications", json={"company": "Stubborn Ltd", "role": "SDE Intern"})
    again = client.post("/api/applications", json={"company": "Stubborn Ltd", "role": "SDE Intern",
                                                   "allow_duplicate": True})
    assert again.status_code == 201
    listed = client.get("/api/applications").json()
    stored = [row for row in listed if row["company"] == "Stubborn Ltd"]
    assert len(stored) == 2
    assert all("allow_duplicate" not in row for row in stored)


def test_data_check_route_reports_and_repairs_nothing():
    before = client.get("/api/applications").json()
    r = client.get("/api/data-check")
    assert r.status_code == 200
    body = r.json()
    assert body["checked"]["applications"] == len(before)
    assert set(body["counts"]) == {"duplicates", "orphan_rounds", "dangling_tasks", "without_activity"}
    assert client.get("/api/applications").json() == before


def test_application_timeline_route():
    r = client.get("/api/applications/999999/timeline")
    assert r.status_code == 404
    assert r.json()["detail"]["error"] == "not_found"
    # a real application, if the fixture has one, answers with the documented shape
    apps = client.get("/api/applications").json()
    rows = apps.get("applications", apps) if isinstance(apps, dict) else apps
    if rows:
        body = client.get(f"/api/applications/{rows[0]['id']}/timeline").json()
        assert body["application"]["id"] == rows[0]["id"]
        assert body["count"] == len(body["events"])
        assert body["truncated"] in (True, False)


def test_rounds_awaiting_route_reports_the_shape():
    r = client.get("/api/rounds/awaiting")
    assert r.status_code == 200
    body = r.json()
    assert body["grace_days"] == 1
    assert body["count"] == len(body["rounds"])
    assert client.get("/api/rounds/awaiting", params={"grace_days": -5}).json()["grace_days"] == 0
    assert client.get("/api/rounds/awaiting", params={"grace_days": 99}).json()["grace_days"] == 30


def test_deadlines_route_flags_only_unsent_ones():
    r = client.get("/api/deadlines")
    assert r.status_code == 200
    body = r.json()
    assert body["window_days"] == 3
    assert body["count"] == len(body["at_risk"]) + len(body["overdue"])
    assert all(row["status"] == "saved" for row in body["at_risk"])
    assert client.get("/api/deadlines", params={"days": 0}).json()["window_days"] == 1
    assert client.get("/api/deadlines", params={"days": 500}).json()["window_days"] == 60


def test_digest_route_returns_lines_without_notes():
    r = client.get("/api/digest")
    assert r.status_code == 200
    body = r.json()
    assert body["window_days"] == 7
    assert body["horizon_days"] == 14
    lines = body["text"].split("\n")
    assert lines[0].startswith("Ascent - ")
    assert any(line.startswith("This week:") for line in lines)
    assert any(line.startswith("Pipeline:") for line in lines)
    assert client.get("/api/digest", params={"days": 0, "horizon": 500}).json()["horizon_days"] == 90


def test_funnel_route_counts_stages_and_waits():
    r = client.get("/api/funnel")
    assert r.status_code == 200
    body = r.json()
    assert body["stages"] == ["saved", "applied", "oa", "interview", "offer"]
    assert body["applications"] == sum(body["outcomes"].values())
    for row in body["conversions"]:
        assert row["numerator"] <= row["denominator"]
        assert row["share"] is None or 0 <= row["share"] <= 1
    assert "median" in body["days_to_first_round"]


def test_followups_route_names_only_open_applications():
    r = client.get("/api/followups")
    assert r.status_code == 200
    body = r.json()
    assert body["window_days"] == 7
    assert body["count"] == len(body["quiet"])
    assert all(row["status"] in ("saved", "applied", "oa", "interview") for row in body["quiet"])
    assert client.get("/api/followups", params={"days": 0}).json()["window_days"] == 1
    assert client.get("/api/followups", params={"days": 500}).json()["window_days"] == 90


def test_weekly_route_reports_the_last_seven_days():
    r = client.get("/api/weekly")
    assert r.status_code == 200
    body = r.json()
    assert body["window_days"] == 7
    assert len(body["by_day"]) == 7
    assert set(body["counts"]) == {"applications_added", "status_changes", "rounds_added",
                                   "rounds_completed", "practice_sessions", "tasks_completed"}
    assert client.get("/api/weekly", params={"days": 500}).json()["window_days"] == 90
