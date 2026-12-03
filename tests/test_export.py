import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_fd, DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["ASCENT_DB"] = DB_PATH

import pytest
from fastapi.testclient import TestClient
from app import db, export
from app.main import app

_cm = TestClient(app, headers={"X-Ascent-Client": "1"})
client = _cm.__enter__()
client.post("/api/auth/setup", json={"passphrase": "test passphrase 123"})


@pytest.fixture(autouse=True)
def _db_env():
    os.environ["ASCENT_DB"] = DB_PATH


def test_export_contains_owner_data_with_json_columns_decoded():
    client.put("/api/profile/fields", json={"fields": {"name": "Test Person"}})
    client.post("/api/profile/projects", json={"title": "P1", "description": "d", "tech": ["Python", "SQL"], "url": ""})
    client.post("/api/applications", json={"company": "Acme", "role": "Intern", "status": "applied"})
    r = client.get("/api/export")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"] and r.headers["content-disposition"].endswith('.json"')
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["format"] == "ascent-export/1"
    assert body["data"]["project"][0]["tech"] == ["Python", "SQL"]
    assert body["data"]["application"][0]["company"] == "Acme"
    assert {x["key"]: x["value"] for x in body["data"]["profile_field"]}["name"] == "Test Person"
    assert body["counts"]["application"] == 1


def test_export_leaves_out_bank_questions_and_credentials():
    body = client.get("/api/export").json()
    assert all(q["source"] != "bank" for q in body["data"]["question"])
    text = json.dumps(body).lower()
    assert "pass_hash" not in text and "pass_salt" not in text
    assert not any(x["key"].startswith("_") for x in body["data"]["profile_field"])
    assert any(r["key"].startswith("_") for r in db.query(db.connect(DB_PATH), "SELECT key FROM profile_field"))  # they exist, just not exported


def test_export_is_read_only_and_requires_login():
    before = client.get("/api/export").json()["counts"]
    client.get("/api/export")
    assert client.get("/api/export").json()["counts"] == before
    anon = TestClient(app, headers={"X-Ascent-Client": "1"})
    assert anon.get("/api/export").status_code == 401


def test_build_counts_match_rows():
    c = db.connect(DB_PATH)
    out = export.build(c)
    assert all(out["counts"][t] == len(rows) for t, rows in out["data"].items())
