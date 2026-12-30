"""The digest: the lines it writes, what it leaves out, and the dates it picks up."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, digest, weekly

DAY = 86400.0
NOW = 1_800_000_000.0


class Digest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add_app(self, company="Acme", role="Intern", status="applied", when=None, deadline=None, notes=""):
        when = NOW - 3 * DAY if when is None else when
        return db.insert(self.conn, "application", {
            "company": company, "role": role, "status": status, "deadline": deadline, "notes": notes,
            "created_at": when, "updated_at": when})

    def test_an_empty_tracker_says_so_plainly(self):
        result = digest.digest(self.conn, now=NOW)
        text = result["text"]
        self.assertIn("nothing logged yet", text)
        self.assertIn("Pipeline: 0 open", text)
        self.assertIn("no rounds scheduled", text)
        self.assertIn("none within", text)

    def test_the_week_line_matches_the_weekly_summary(self):
        self.add_app(when=NOW - 2 * DAY)
        self.add_app(company="Beta", when=NOW - 1 * DAY)
        week = weekly.summary(self.conn, now=NOW)
        text = digest.digest(self.conn, now=NOW)["text"]
        self.assertIn(f"{week['counts']['applications_added']} applications added", text)

    def test_closed_applications_are_counted_separately(self):
        self.add_app(status="applied")
        self.add_app(company="Beta", status="rejected")
        text = digest.digest(self.conn, now=NOW)["text"]
        self.assertIn("Pipeline: 1 open, 1 rejected, 2 tracked in all.", text)

    def test_a_quiet_application_is_named_with_its_days(self):
        app_id = self.add_app(company="Quiet Co", when=NOW - 40 * DAY)
        db.log_activity(self.conn, "application", "created", "line", entity_id=app_id,
                        application_id=app_id, at=NOW - 20 * DAY)
        text = digest.digest(self.conn, now=NOW)["text"]
        self.assertIn("Gone quiet: 1 open application, quietest Quiet Co at 20 days.", text)

    def test_upcoming_rounds_are_listed_with_their_date(self):
        app_id = self.add_app(company="Round Co")
        soon = (NOW + 3 * DAY)
        db.insert(self.conn, "interview_event", {
            "application_id": app_id, "kind": "technical", "status": "upcoming",
            "scheduled_at": __import__("datetime").datetime.fromtimestamp(soon).isoformat(timespec="minutes"),
            "created_at": NOW})
        result = digest.digest(self.conn, now=NOW)
        self.assertEqual(len(result["sections"]["upcoming_rounds"]), 1)
        self.assertIn("Round Co technical", result["text"])

    def test_a_round_that_carries_its_own_company_is_named(self):
        import datetime as dt
        soon = dt.datetime.fromtimestamp(NOW + 2 * DAY).isoformat(timespec="minutes")
        db.insert(self.conn, "interview_event", {
            "company": "Own Co", "role": "Intern", "kind": "technical", "status": "upcoming",
            "scheduled_at": soon, "created_at": NOW})
        result = digest.digest(self.conn, now=NOW)
        self.assertEqual(result["sections"]["upcoming_rounds"][0]["company"], "Own Co")
        self.assertIn("Own Co technical", result["text"])

    def test_a_round_far_away_is_not_in_the_horizon(self):
        app_id = self.add_app(company="Later Co")
        db.insert(self.conn, "interview_event", {
            "application_id": app_id, "kind": "technical", "status": "upcoming",
            "scheduled_at": __import__("datetime").datetime.fromtimestamp(NOW + 40 * DAY).isoformat(timespec="minutes"),
            "created_at": NOW})
        self.assertEqual(digest.digest(self.conn, now=NOW)["sections"]["upcoming_rounds"], [])

    def test_a_deadline_inside_the_horizon_is_listed(self):
        import datetime as dt
        soon = (dt.datetime.fromtimestamp(NOW).date() + dt.timedelta(days=5)).isoformat()
        self.add_app(company="Deadline Co", deadline=soon)
        result = digest.digest(self.conn, now=NOW)
        self.assertEqual(len(result["sections"]["deadlines"]), 1)
        self.assertIn("Deadline Co", result["text"])

    def test_a_past_deadline_is_not_listed(self):
        self.add_app(company="Old Co", deadline="2020-01-01")
        self.assertEqual(digest.digest(self.conn, now=NOW)["sections"]["deadlines"], [])

    def test_notes_never_reach_the_text(self):
        # the quietest application is the one the digest names, so it is the one that
        # would leak a note if anything did
        app_id = self.add_app(company="Private Co", when=NOW - 40 * DAY,
                              notes="a secret note about my interview answers")
        db.log_activity(self.conn, "application", "created", "line", entity_id=app_id,
                        application_id=app_id, at=NOW - 20 * DAY)
        text = digest.digest(self.conn, now=NOW)["text"]
        self.assertIn("Private Co", text)
        self.assertNotIn("secret note", text)

    def test_the_window_and_horizon_are_clamped(self):
        result = digest.digest(self.conn, now=NOW, days=0, horizon=500)
        self.assertEqual(result["window_days"], 1)
        self.assertEqual(result["horizon_days"], 90)

    def test_nothing_is_written(self):
        self.add_app()
        before = db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"]
        digest.digest(self.conn, now=NOW)
        self.assertEqual(before, db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"])


if __name__ == "__main__":
    unittest.main()
