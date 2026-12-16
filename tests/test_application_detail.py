"""GET /api/applications/{aid}: one application, in the shape the list returns."""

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

# Another module may already have set the passphrase for the database that is
# active at import time, so fall back to a login with the same one.
_setup = client.post("/api/auth/setup", json={"passphrase": "test passphrase 123"})
if _setup.status_code != 200:
    client.post("/api/auth/login", json={"passphrase": "test passphrase 123"})


@pytest.fixture(autouse=True)
def _own_database():
    """Every test module swaps ASCENT_DB at import, so pin it back to this
    module's database for the duration of each test: the session cookie above
    was issued against this one."""
    previous = os.environ.get("ASCENT_DB")
    os.environ["ASCENT_DB"] = DB_PATH
    yield
    if previous is None:
        os.environ.pop("ASCENT_DB", None)
    else:
        os.environ["ASCENT_DB"] = previous


def _create(company="Detail Co"):
    response = client.post("/api/applications", json={
        "company": company, "role": "SDE Intern", "status": "applied",
        "url": "", "source": "LinkedIn",
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_read_one_application():
    aid = _create()
    response = client.get(f"/api/applications/{aid}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["id"] == aid
    assert body["company"] == "Detail Co"
    assert body["role"] == "SDE Intern"


def test_unknown_application_is_404_not_405():
    response = client.get("/api/applications/999999")
    assert response.status_code == 404, response.text
    assert response.json()["detail"] == "application not found"


def test_detail_matches_the_list_row():
    aid = _create("Same Shape Co")
    listed = next(row for row in client.get("/api/applications").json() if row["id"] == aid)
    single = client.get(f"/api/applications/{aid}").json()
    for key in ("id", "company", "role", "status", "days_since_activity", "last_activity_at"):
        assert single[key] == listed[key], key


def test_activity_ages_the_application():
    """days_since_activity comes from the newest activity entry, as in the list."""
    aid = _create("Fresh Activity Co")
    client.post(f"/api/applications/{aid}/activity", json={
        "entity": "application", "kind": "note", "summary": "Recruiter replied",
    })
    body = client.get(f"/api/applications/{aid}").json()
    assert body["days_since_activity"] == 0
    assert body["last_activity_at"] > 0
