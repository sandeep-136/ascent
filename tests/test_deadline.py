"""Deadlines that matter: the ones still unsent, inside the window or just past it."""
import datetime as dt
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, deadline

DAY = 86400.0
NOW = 1_800_000_000.0
TODAY = dt.datetime.fromtimestamp(NOW).date()


def iso(offset):
    return (TODAY + dt.timedelta(days=offset)).isoformat()


class Deadline(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add(self, company="Acme", status="saved", due=None):
        return db.insert(self.conn, "application", {
            "company": company, "role": "Intern", "status": status, "deadline": due,
            "created_at": NOW - 5 * DAY, "updated_at": NOW - 5 * DAY})

    def test_an_empty_tracker_has_nothing_at_risk(self):
        result = deadline.at_risk(self.conn, now=NOW)
        self.assertEqual(result["count"], 0)
        self.assertIsNone(result["soonest"])

    def test_a_saved_application_inside_the_window_is_flagged(self):
        self.add(company="Soon", due=iso(2))
        result = deadline.at_risk(self.conn, now=NOW)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["at_risk"][0]["days_left"], 2)
        self.assertEqual(result["soonest"]["company"], "Soon")

    def test_one_outside_the_window_is_not(self):
        self.add(company="Later", due=iso(10))
        self.assertEqual(deadline.at_risk(self.conn, now=NOW)["count"], 0)

    def test_the_window_edge_counts(self):
        self.add(company="Edge", due=iso(3))
        self.assertEqual(deadline.at_risk(self.conn, now=NOW, days=3)["count"], 1)
        self.assertEqual(deadline.at_risk(self.conn, now=NOW, days=2)["count"], 0)

    def test_an_applied_application_is_not_at_risk_whatever_its_deadline(self):
        self.add(company="Sent", status="applied", due=iso(1))
        self.assertEqual(deadline.at_risk(self.conn, now=NOW)["count"], 0)

    def test_a_passed_deadline_is_listed_as_overdue(self):
        self.add(company="Late", due=iso(-2))
        result = deadline.at_risk(self.conn, now=NOW)
        self.assertEqual(len(result["overdue"]), 1)
        self.assertEqual(result["overdue"][0]["days_left"], -2)
        self.assertEqual(result["at_risk"], [])

    def test_today_counts_as_zero_days_left(self):
        self.add(company="Today", due=iso(0))
        result = deadline.at_risk(self.conn, now=NOW)
        self.assertEqual(result["at_risk"][0]["days_left"], 0)

    def test_the_soonest_comes_first(self):
        self.add(company="Three", due=iso(3))
        self.add(company="One", due=iso(1))
        result = deadline.at_risk(self.conn, now=NOW)
        self.assertEqual([row["company"] for row in result["at_risk"]], ["One", "Three"])

    def test_a_missing_or_broken_deadline_is_ignored(self):
        self.add(company="None", due=None)
        self.add(company="Broken", due="not a date")
        self.assertEqual(deadline.at_risk(self.conn, now=NOW)["count"], 0)

    def test_the_window_is_clamped(self):
        self.assertEqual(deadline.at_risk(self.conn, now=NOW, days=0)["window_days"], 1)
        self.assertEqual(deadline.at_risk(self.conn, now=NOW, days=500)["window_days"], 60)

    def test_nothing_is_written(self):
        self.add(due=iso(1))
        before = db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"]
        deadline.at_risk(self.conn, now=NOW)
        self.assertEqual(before, db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"])


if __name__ == "__main__":
    unittest.main()
