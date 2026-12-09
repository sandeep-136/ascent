import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_fd, DB_PATH = tempfile.mkstemp(suffix=".db")
os.close(_fd)
os.environ["ASCENT_DB"] = DB_PATH

from fastapi.testclient import TestClient

from app import db
from app.agent import fit
from app.main import app
from app.nlp import priority

_cm = TestClient(app, headers={"X-Ascent-Client": "1"})
client = _cm.__enter__()
client.post("/api/auth/setup", json={"passphrase": "test passphrase 123"})

import pytest


@pytest.fixture(autouse=True)
def _db_env():
    os.environ["ASCENT_DB"] = DB_PATH


def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


def prio_of(jd, skill):
    return priority.classify(jd).get(skill, {}).get("priority")


# ---------- the rules themselves ----------

def test_plus_marks_nice_to_have():
    assert prio_of("Python is required for the service. React is a plus.", "React") == "nice"


def test_required_marks_must_have():
    assert prio_of("Python is required for the service.", "Python") == "must"


def test_heading_applies_to_its_bullets():
    jd = "Nice to have:\n- Kubernetes\n- Terraform\n"
    assert prio_of(jd, "Kubernetes") == "nice"
    assert prio_of(jd, "Terraform") == "nice"


def test_heading_stops_at_a_blank_line():
    jd = "Nice to have:\n- Kubernetes\n\nYou will use Go for tooling.\n"
    assert prio_of(jd, "Kubernetes") == "nice"
    assert prio_of(jd, "Go") == "must"


def test_clause_beats_the_rest_of_the_sentence():
    jd = "Python is required, Docker is a plus."
    assert prio_of(jd, "Python") == "must"
    assert prio_of(jd, "Docker") == "nice"


def test_any_must_mention_makes_the_skill_must():
    jd = ("Docker is a plus for packaging. Later, Docker knowledge is required "
          "for the build pipeline.")
    assert prio_of(jd, "Docker") == "must"


def test_no_cue_defaults_to_must():
    assert prio_of("You will build dashboards in React.", "React") == "must"


def test_familiarity_is_soft_even_with_preferred():
    jd = "Familiarity with AWS is preferred but not required."
    assert prio_of(jd, "AWS") == "nice"


def test_split_helper_keeps_order():
    prio = {"A": {"priority": "must"}, "B": {"priority": "nice"}, "C": {"priority": "must"}}
    must, nice = priority.split(prio, ["A", "B", "C", "D"])
    assert must == ["A", "C", "D"] and nice == ["B"]


def test_verdict_carries_the_cue_that_decided_it():
    verdict = priority.classify("Docker is a plus.")["Docker"]
    assert verdict["cue"] == "a plus" and verdict["where"] == "clause"
    assert "Docker" in verdict["quote"]


# ---------- the fit engine ----------

def _profile(c):
    db.insert(c, "skill", {"name": "Python", "level": "confident", "evidence": "sample"})
    db.insert(c, "skill", {"name": "React", "level": "working", "evidence": "sample"})


def test_fit_keeps_missing_flat_and_adds_the_split():
    c = conn()
    _profile(c)
    jd = ("Python and React are required. We also want Docker and Kubernetes. "
          "Nice to have: Terraform.")
    result = fit.analyze(c, jd)
    assert set(result["missing"]) >= {"Docker", "Kubernetes", "Terraform"}
    assert "Docker" in result["must_have"]["missing"]
    assert "Terraform" in result["nice_to_have"]["missing"]
    assert set(result["must_have"]["missing"]) | set(result["nice_to_have"]["missing"]) == set(result["missing"])
    assert result["priority"]["Terraform"]["priority"] == "nice"
    assert result["extracted"]["skill_priority"]["Terraform"]["priority"] == "nice"


def test_fit_suggestions_put_must_haves_first():
    c = conn()
    _profile(c)
    jd = ("Strong Python and React. Must have Docker and Kubernetes. "
          "Nice to have: Terraform.")
    result = fit.analyze(c, jd)
    kinds = [(s["skill"], s["priority"]) for s in result["suggestions"]]
    assert kinds, "expected prep suggestions for the gaps"
    assert kinds[0][1] == "must"
    assert kinds[-1][1] == "nice"


# ---------- the API ----------

def test_api_fit_returns_priority_groups():
    client.put("/api/profile/fields", json={"fields": {"name": "T", "headline": "h", "summary": "s"}})
    client.post("/api/profile/skills", json={"name": "Python", "level": "confident", "evidence": "e"})
    jd = ("SDE Intern at Elip. Strong Python required. Docker and Kubernetes are required. "
          "Nice to have: Terraform and React. Full-time hybrid role, 4-6 LPA, Bachelor's degree.")
    r = client.post("/api/fit", json={"jd_text": jd})
    assert r.status_code == 200
    body = r.json()
    assert "Terraform" in body["nice_to_have"]["missing"]
    assert "Docker" in body["must_have"]["missing"]
    assert body["priority"]["Terraform"]["priority"] == "nice"
    detail = client.get(f"/api/fit/{body['analysis_id']}").json()
    assert detail["priority"]["Terraform"]["priority"] == "nice"
