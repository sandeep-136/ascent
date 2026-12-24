"""The one search box: which rows it finds, and the snippet it shows for each."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, search


class Search(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add_app(self, **values):
        base = {"company": "Acme", "role": "SDE Intern", "status": "applied",
                "created_at": db.now(), "updated_at": db.now()}
        base.update(values)
        return db.insert(self.conn, "application", base)

    def add_task(self, title, **values):
        base = {"title": title, "created_at": db.now()}
        base.update(values)
        return db.insert(self.conn, "task", base)

    def add_round(self, company, notes="", **values):
        base = {"company": company, "role": "SDE", "kind": "technical",
                "scheduled_at": "2026-12-30T10:00", "created_at": db.now()}
        base.update(values)
        return db.insert(self.conn, "interview_event", {**base, "notes": notes})

    def test_a_blank_query_returns_nothing(self):
        self.add_app()
        self.assertEqual(search.search(self.conn, "   ")["total"], 0)

    def test_matches_the_company_case_insensitively(self):
        self.add_app(company="Zeta Systems")
        result = search.search(self.conn, "zeta")
        self.assertEqual(len(result["applications"]), 1)
        self.assertEqual(result["applications"][0]["field"], "company")

    def test_matches_the_role_and_says_which_field(self):
        self.add_app(company="Beta", role="Backend Intern")
        hit = search.search(self.conn, "backend")["applications"][0]
        self.assertEqual(hit["field"], "role")

    def test_matches_notes_and_snippets_around_the_word(self):
        long_note = "spoke to the recruiter. " * 6 + "they asked about the kafka project"
        self.add_app(company="Gamma", notes=long_note)
        hit = search.search(self.conn, "kafka")["applications"][0]
        self.assertEqual(hit["field"], "notes")
        self.assertIn("kafka", hit["snippet"])
        self.assertTrue(hit["snippet"].startswith("…"))
        self.assertLess(len(hit["snippet"]), 130)

    def test_no_match_returns_empty_groups(self):
        self.add_app(company="Delta")
        result = search.search(self.conn, "nothinglikeit")
        self.assertEqual(result["total"], 0)
        self.assertEqual(result["applications"], [])
        self.assertEqual(result["rounds"], [])
        self.assertEqual(result["tasks"], [])

    def test_finds_tasks_and_rounds_too(self):
        self.add_round("Epsilon", notes="asked about sql joins")
        self.add_task("Send follow-up to Epsilon")
        result = search.search(self.conn, "epsilon")
        self.assertEqual(len(result["rounds"]), 1)
        self.assertEqual(len(result["tasks"]), 1)
        self.assertEqual(result["total"], 2)

    def test_a_round_hit_carries_its_application(self):
        app_id = self.add_app(company="Zeta")
        self.add_round("Zeta", application_id=app_id)
        hit = search.search(self.conn, "zeta")["rounds"][0]
        self.assertEqual(hit["application_id"], app_id)

    def test_the_limit_is_respected(self):
        for index in range(15):
            self.add_app(company=f"Company {index}")
        self.assertEqual(len(search.search(self.conn, "company", limit=5)["applications"]), 5)

    def test_snippet_marks_both_ends_when_it_cuts(self):
        text = ("a" * 80) + "needle" + ("b" * 80)
        out = search.snippet(text, "needle")
        self.assertTrue(out.startswith("…") and out.endswith("…"))
        self.assertIn("needle", out)

    def test_snippet_leaves_short_text_alone(self):
        self.assertEqual(search.snippet("short note", "note"), "short note")


if __name__ == "__main__":
    unittest.main()
