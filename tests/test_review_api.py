import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_fd, DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["ASCENT_DB"] = DB_PATH

import pytest
from fastapi.testclient import TestClient
from app.main import app

_cm = TestClient(app, headers={"X-Ascent-Client": "1"})
client = _cm.__enter__()
client.post("/api/auth/setup", json={"passphrase": "test passphrase 123"})


@pytest.fixture(autouse=True)
def _db_env():
    os.environ["ASCENT_DB"] = DB_PATH


def test_review_endpoint_shape_and_bounds():
    r = client.get("/api/review")
    assert r.status_code == 200
    body = r.json()
    assert body["period"]["days"] == 7 and "focus" in body and "empty" in body
    assert client.get("/api/review?days=0").status_code == 400
    assert client.get("/api/review?days=61").status_code == 400


def test_skipping_a_task_records_when_it_was_closed():
    tid = client.post("/api/tasks", json={"title": "Tidy notes"}).json()["id"]
    assert client.post(f"/api/tasks/{tid}/skip").status_code == 200
    assert client.get("/api/review").json()["tasks"]["skipped"] >= 1


def test_pipeline_endpoint_shape_and_bounds():
    r = client.get("/api/pipeline")
    assert r.status_code == 200
    body = r.json()
    assert {"stages", "quiet", "heard_back_pct", "empty"} <= set(body)
    assert client.get("/api/pipeline?quiet_days=1").status_code == 400


def test_calendar_endpoint_headers_and_body():
    r = client.get("/api/calendar.ics")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    assert "ascent-dates.ics" in r.headers["content-disposition"]
    assert r.headers["x-event-count"].isdigit()
    assert r.text.startswith("BEGIN:VCALENDAR") and r.text.rstrip().endswith("END:VCALENDAR")


def test_crunch_endpoint_finds_two_deadlines_on_one_day_and_validates():
    import datetime as dt
    day = (dt.date.today() + dt.timedelta(days=5)).isoformat()
    for name in ("Crunch One", "Crunch Two"):
        r = client.post("/api/applications", json={"company": name, "role": "Intern", "status": "applied", "deadline": day})
        assert r.status_code in (200, 201)
    body = client.get("/api/crunch").json()
    hit = [f for f in body["flags"] if f["start"] == day and f["type"] == "crowded_day"]
    assert hit and hit[0]["count"] >= 2
    assert client.get("/api/crunch?window_days=1").status_code == 400


def test_prep_endpoint_shape_and_validation():
    r = client.get("/api/prep")
    assert r.status_code == 200 and set(r.json()) == {"window_days", "lookback_days", "rounds", "none_logged"}
    assert client.get("/api/prep?window_days=2").status_code == 400
