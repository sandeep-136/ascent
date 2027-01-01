"""Rounds that happened and were never closed out."""
import datetime as dt
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, rounds

DAY = 86400.0
NOW = 1_800_000_000.0


class AwaitingOutcome(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add_round(self, when_offset, status="upcoming", company="Acme", app_id=None, scheduled=None):
        when = dt.datetime.fromtimestamp(NOW + when_offset).isoformat(timespec="minutes")
        return db.insert(self.conn, "interview_event", {
            "application_id": app_id, "company": company, "role": "Intern", "kind": "technical",
            "status": status, "scheduled_at": scheduled if scheduled is not None else when,
            "created_at": NOW - 10 * DAY})

    def test_nothing_pending_is_zero(self):
        result = rounds.awaiting_outcome(self.conn, now=NOW)
        self.assertEqual(result["count"], 0)
        self.assertIsNone(result["oldest"])

    def test_a_round_yesterday_is_inside_the_grace_window(self):
        self.add_round(-1 * DAY)
        self.assertEqual(rounds.awaiting_outcome(self.conn, now=NOW)["count"], 0)

    def test_a_round_three_days_ago_is_waiting(self):
        self.add_round(-3 * DAY)
        result = rounds.awaiting_outcome(self.conn, now=NOW)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["rounds"][0]["days_ago"], 3)

    def test_a_closed_round_is_not_waiting(self):
        for status in ("done", "cancelled"):
            self.add_round(-5 * DAY, status=status, company=status)
        self.assertEqual(rounds.awaiting_outcome(self.conn, now=NOW)["count"], 0)

    def test_a_future_round_is_not_waiting(self):
        self.add_round(3 * DAY)
        self.assertEqual(rounds.awaiting_outcome(self.conn, now=NOW)["count"], 0)

    def test_the_company_comes_from_the_round_or_its_application(self):
        app_id = db.insert(self.conn, "application", {
            "company": "From App", "role": "Intern", "status": "interview",
            "created_at": NOW - 20 * DAY, "updated_at": NOW - 20 * DAY})
        self.add_round(-4 * DAY, company="", app_id=app_id)
        result = rounds.awaiting_outcome(self.conn, now=NOW)
        self.assertEqual(result["rounds"][0]["company"], "From App")

    def test_the_oldest_comes_first(self):
        self.add_round(-3 * DAY, company="Recent")
        self.add_round(-9 * DAY, company="Old")
        result = rounds.awaiting_outcome(self.conn, now=NOW)
        self.assertEqual([row["company"] for row in result["rounds"]], ["Old", "Recent"])
        self.assertEqual(result["oldest"]["company"], "Old")

    def test_a_round_with_no_usable_date_is_ignored(self):
        self.add_round(-5 * DAY, scheduled="not a date")
        self.assertEqual(rounds.awaiting_outcome(self.conn, now=NOW)["count"], 0)

    def test_the_grace_window_is_clamped(self):
        self.assertEqual(rounds.awaiting_outcome(self.conn, now=NOW, grace_days=-5)["grace_days"], 0)
        self.assertEqual(rounds.awaiting_outcome(self.conn, now=NOW, grace_days=99)["grace_days"], 30)

    def test_nothing_is_written(self):
        self.add_round(-4 * DAY)
        before = db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"]
        rounds.awaiting_outcome(self.conn, now=NOW)
        self.assertEqual(before, db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"])


if __name__ == "__main__":
    unittest.main()
