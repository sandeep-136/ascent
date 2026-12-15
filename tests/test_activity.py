"""The activity log: what it records, in what order, and what it never records."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_fd, DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["ASCENT_DB"] = DB_PATH

from fastapi.testclient import TestClient
from app.main import app

import pytest

from app import db as _db

_cm = TestClient(app, headers={"X-Ascent-Client": "1"})
client = _cm.__enter__()


@pytest.fixture(autouse=True)
def _own_db():
    """Run every test against this module's database, authenticated.

    Other test modules set ASCENT_DB at import time too, so the value that is
    live when a test runs belongs to whichever module was imported last. Each
    test therefore re-points the app at this module's file and makes sure the
    owner passphrase is set there.
    """
    os.environ["ASCENT_DB"] = DB_PATH
    _db.init_db(_db.connect(DB_PATH))
    r = client.post("/api/auth/setup", json={"passphrase": "test passphrase 123"})
    if r.status_code != 200:
        client.post("/api/auth/login", json={"passphrase": "test passphrase 123"})
    yield

JD = ("SDE Intern at Elip. We need Python, FastAPI, SQL and PostgreSQL. "
      "React and Docker are a plus. Machine learning knowledge preferred. "
      "Full-time hybrid role, 4-6 LPA, Bachelor's degree in Computer Science.")


def new_app(**kw):
    body = {"company": "Elip", "role": "SDE Intern", "status": "saved",
            "deadline": "2026-12-20", "url": "", "source": "referral",
            "jd_text": JD, "notes": ""}
    body.update(kw)
    r = client.post("/api/applications", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def activity(aid, limit=50):
    r = client.get("/api/applications/%d/activity" % aid, params={"limit": limit})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_created_application_is_logged():
    aid = new_app(company="Northwind")
    items = activity(aid)
    assert items and items[0]["kind"] == "created"
    assert "Northwind" in items[0]["summary"]
    assert items[0]["label"] == "Saved"
    assert items[0]["at"][:2] == "20"


def test_status_change_is_its_own_entry():
    aid = new_app(company="Contoso")
    r = client.put("/api/applications/%d" % aid, json={
        "company": "Contoso", "role": "SDE Intern", "status": "applied",
        "deadline": "2026-12-20", "url": "", "source": "referral",
        "jd_text": JD, "notes": ""})
    assert r.status_code == 200
    items = activity(aid)
    assert items[0]["kind"] == "status"
    assert items[0]["detail"]["from"] == "saved" and items[0]["detail"]["to"] == "applied"
    assert "saved -> applied" in items[0]["summary"]


def test_edit_without_status_change_names_the_fields():
    aid = new_app(company="Fabrikam")
    client.put("/api/applications/%d" % aid, json={
        "company": "Fabrikam", "role": "Backend Intern", "status": "saved",
        "deadline": "2026-12-22", "url": "", "source": "referral",
        "jd_text": JD, "notes": ""})
    items = activity(aid)
    assert items[0]["kind"] == "updated"
    assert set(items[0]["detail"]["changed"]) >= {"role", "deadline"}


def test_a_round_and_the_status_it_causes_are_both_logged():
    aid = new_app(company="Initech", status="applied")
    r = client.post("/api/interviews", json={
        "application_id": aid, "company": "Initech", "role": "SDE",
        "kind": "technical", "scheduled_at": "2026-12-18T10:00:00",
        "status": "upcoming", "outcome": "", "notes": ""})
    assert r.status_code == 201, r.text
    assert r.json()["application_change"]["to"] == "interview"
    items = activity(aid)
    kinds = [i["kind"] for i in items]
    assert "round_added" in kinds and "status" in kinds
    assert "Technical round added" in next(i["summary"] for i in items if i["kind"] == "round_added")


def test_round_outcome_closes_the_application_and_says_why():
    aid = new_app(company="Umbrella", status="applied")
    r = client.post("/api/interviews", json={
        "application_id": aid, "company": "Umbrella", "role": "SDE",
        "kind": "hr", "scheduled_at": "2026-12-18T10:00:00",
        "status": "done", "outcome": "rejected", "notes": ""})
    assert r.status_code == 201, r.text
    items = activity(aid)
    top = items[0]
    assert top["kind"] == "status" and top["detail"]["to"] == "rejected"
    assert "Rejected" in top["summary"] or "rejected" in top["summary"]


def test_task_done_is_linked_to_its_application():
    aid = new_app(company="Hooli")
    client.post("/api/plan/run")
    tasks = client.get("/api/tasks").json()
    linked = [t for t in tasks if t.get("ref_kind") == "application" and t.get("ref_id") == aid]
    if not linked:
        # the planner may not raise a task for a fresh application; make one
        tid = client.post("/api/tasks", json={"title": "Send the Hooli follow-up",
                                              "kind": "followup",
                                              "due_date": "2026-12-16"}).json()["id"]
        assert client.post("/api/tasks/%d/done" % tid).status_code == 200
        # a user task has no application link, so it lands on the global feed only
        feed = client.get("/api/activity").json()["items"]
        assert any(i["kind"] == "task_done" for i in feed)
        return
    tid = linked[0]["id"]
    assert client.post("/api/tasks/%d/done" % tid).status_code == 200
    items = activity(aid)
    assert any(i["kind"] == "task_done" for i in items)


def test_fit_run_is_logged_with_counts_only():
    aid = new_app(company="Globex")
    r = client.post("/api/fit", json={"jd_text": JD, "application_id": aid})
    assert r.status_code == 200, r.text
    items = activity(aid)
    fit_items = [i for i in items if i["kind"] == "fit_run"]
    assert fit_items
    assert "gap(s)" in fit_items[0]["summary"]
    assert "detail" in fit_items[0] and "missing" in fit_items[0]["detail"]


def test_notes_and_answers_never_reach_the_timeline():
    secret = "CONFIDENTIAL-NOTE-9137"
    aid = new_app(company="Vandelay", notes=secret)
    client.post("/api/fit", json={"jd_text": JD, "application_id": aid})
    client.put("/api/applications/%d" % aid, json={
        "company": "Vandelay", "role": "SDE Intern", "status": "applied",
        "deadline": "2026-12-20", "url": "", "source": "referral",
        "jd_text": JD, "notes": secret})
    blob = json.dumps(activity(aid))
    assert secret not in blob
    assert secret not in json.dumps(client.get("/api/activity").json())


def test_newest_first_and_limit_is_respected():
    aid = new_app(company="Soylent")
    for status in ("applied", "oa", "interview"):
        client.put("/api/applications/%d" % aid, json={
            "company": "Soylent", "role": "SDE Intern", "status": status,
            "deadline": "2026-12-20", "url": "", "source": "referral",
            "jd_text": JD, "notes": ""})
    items = activity(aid)
    assert [i["detail"].get("to") for i in items[:3]] == ["interview", "oa", "applied"]
    assert len(activity(aid, limit=2)) == 2


def test_unknown_application_is_a_404():
    assert client.get("/api/applications/999999/activity").status_code == 404


def test_deleting_an_application_still_leaves_its_history():
    aid = new_app(company="Wonka")
    assert client.delete("/api/applications/%d" % aid).status_code == 200
    feed = client.get("/api/activity").json()["items"]
    assert any(i["kind"] == "deleted" and "Wonka" in i["summary"] for i in feed)


def test_prep_sheet_and_its_text_version_carry_the_history():
    aid = new_app(company="Cyberdyne")
    client.put("/api/applications/%d" % aid, json={
        "company": "Cyberdyne", "role": "SDE Intern", "status": "applied",
        "deadline": "2026-12-20", "url": "", "source": "referral",
        "jd_text": JD, "notes": ""})
    sheet = client.get("/api/applications/%d/prep-sheet" % aid).json()
    assert sheet["timeline"] and sheet["timeline"][0]["kind"] == "status"
    text = client.get("/api/applications/%d/prep-sheet" % aid, params={"format": "text"}).text
    assert "History" in text and "Cyberdyne" in text


def test_activity_table_is_append_only_in_the_schema():
    """No route updates or deletes an activity row: the endpoints are reads."""
    paths = {r.path for r in app.routes}
    assert "/api/activity" in paths
    assert "/api/applications/{aid}/activity" in paths
    for path in paths:
        assert not path.startswith("/api/activity/"), path


def test_applications_list_reports_days_since_activity():
    """The list itself shows how long an application has been quiet."""
    import datetime as dt
    from app import db as _db
    c = _db.connect(os.environ["ASCENT_DB"])
    try:
        now = _db.now()
        fresh = _db.insert(c, "application", {"company": "Fresh Co", "role": "Intern",
                                              "status": "applied",
                                              "created_at": now, "updated_at": now})
        stale = _db.insert(c, "application", {"company": "Stale Co", "role": "Intern",
                                              "status": "oa",
                                              "created_at": now - 40 * 86400,
                                              "updated_at": now - 40 * 86400})
        _db.log_activity(c, "application", "created", "Saved Fresh Co - Intern",
                         entity_id=fresh, application_id=fresh)
        _db.log_activity(c, "application", "status", "Moved to OA",
                         entity_id=stale, application_id=stale, at=now - 21 * 86400)
    finally:
        c.close()
    rows = client.get("/api/applications").json()
    by_company = {r["company"]: r for r in rows}
    assert by_company["Fresh Co"]["days_since_activity"] == 0
    assert by_company["Stale Co"]["days_since_activity"] == 21
    assert by_company["Stale Co"]["last_activity_at"] is not None


def test_days_since_activity_falls_back_to_the_row_when_nothing_is_logged():
    import datetime as dt
    from app import db as _db
    c = _db.connect(os.environ["ASCENT_DB"])
    try:
        now = _db.now()
        aid = _db.insert(c, "application", {"company": "Silent Co", "role": "Intern",
                                            "status": "saved",
                                            "created_at": now - 9 * 86400,
                                            "updated_at": now - 9 * 86400})
    finally:
        c.close()
    rows = client.get("/api/applications").json()
    row = next(r for r in rows if r["company"] == "Silent Co")
    assert row["last_activity_at"] is None
    assert row["days_since_activity"] == 9
