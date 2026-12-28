"""The gone-quiet nudge: which open applications have had nothing logged, and why."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, followup

DAY = 86400.0
NOW = 1_800_000_000.0   # a fixed clock so the window is exact


class Followup(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add_app(self, when, status="applied", company="Acme", role="Intern", follow_up_due=None):
        return db.insert(self.conn, "application", {
            "company": company, "role": role, "status": status,
            "follow_up_due": follow_up_due,
            "created_at": when, "updated_at": when})

    def activity(self, app_id, when, kind="created"):
        db.log_activity(self.conn, "application", kind, "line", entity_id=app_id,
                        application_id=app_id, at=when)

    def test_an_empty_tracker_has_nothing_quiet(self):
        result = followup.quiet(self.conn, now=NOW)
        self.assertEqual(result["count"], 0)
        self.assertIsNone(result["quietest"])
        self.assertEqual(result["window_days"], 7)

    def test_an_application_with_recent_activity_is_not_quiet(self):
        app_id = self.add_app(NOW - 30 * DAY)
        self.activity(app_id, NOW - 2 * DAY)
        self.assertEqual(followup.quiet(self.conn, now=NOW)["count"], 0)

    def test_one_whose_newest_entry_is_older_than_the_window_is_quiet(self):
        app_id = self.add_app(NOW - 30 * DAY)
        self.activity(app_id, NOW - 8 * DAY)
        result = followup.quiet(self.conn, now=NOW)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["quiet"][0]["id"], app_id)
        self.assertEqual(result["quiet"][0]["days_quiet"], 8)

    def test_the_window_edge_is_exclusive(self):
        app_id = self.add_app(NOW - 30 * DAY)
        self.activity(app_id, NOW - 7 * DAY)          # exactly the cutoff
        self.assertEqual(followup.quiet(self.conn, now=NOW)["count"], 1)
        self.activity(app_id, NOW - 7 * DAY + 60)     # a minute inside it
        self.assertEqual(followup.quiet(self.conn, now=NOW)["count"], 0)

    def test_closed_applications_are_left_out(self):
        for status in ("offer", "rejected", "withdrawn"):
            self.add_app(NOW - 40 * DAY, status=status, company=status)
        self.assertEqual(followup.quiet(self.conn, now=NOW)["count"], 0)

    def test_an_application_with_no_activity_falls_back_to_its_creation(self):
        app_id = self.add_app(NOW - 20 * DAY)
        result = followup.quiet(self.conn, now=NOW)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["quiet"][0]["id"], app_id)
        self.assertEqual(result["quiet"][0]["days_quiet"], 20)

    def test_a_fresh_application_with_no_activity_is_not_quiet(self):
        self.add_app(NOW - 2 * DAY)
        self.assertEqual(followup.quiet(self.conn, now=NOW)["count"], 0)

    def test_the_window_is_clamped_both_ways(self):
        self.assertEqual(followup.quiet(self.conn, now=NOW, days=0)["window_days"], 1)
        self.assertEqual(followup.quiet(self.conn, now=NOW, days=500)["window_days"], 90)

    def test_the_quietest_application_comes_first(self):
        a = self.add_app(NOW - 40 * DAY, company="Alpha")
        b = self.add_app(NOW - 40 * DAY, company="Beta")
        self.activity(a, NOW - 9 * DAY)
        self.activity(b, NOW - 20 * DAY)
        result = followup.quiet(self.conn, now=NOW)
        self.assertEqual([row["id"] for row in result["quiet"]], [b, a])
        self.assertEqual(result["quietest"]["company"], "Beta")

    def test_a_passed_follow_up_date_is_flagged(self):
        app_id = self.add_app(NOW - 40 * DAY, follow_up_due="2020-01-01")
        self.activity(app_id, NOW - 10 * DAY)
        result = followup.quiet(self.conn, now=NOW)
        self.assertTrue(result["quiet"][0]["follow_up_overdue"])
        self.assertEqual(result["overdue_follow_ups"], 1)

    def test_a_future_follow_up_date_is_not_overdue(self):
        app_id = self.add_app(NOW - 40 * DAY, follow_up_due="2099-01-01")
        self.activity(app_id, NOW - 10 * DAY)
        result = followup.quiet(self.conn, now=NOW)
        self.assertFalse(result["quiet"][0]["follow_up_overdue"])

    def test_nothing_is_written(self):
        app_id = self.add_app(NOW - 40 * DAY)
        self.activity(app_id, NOW - 10 * DAY)
        before = db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"]
        followup.quiet(self.conn, now=NOW)
        after = db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"]
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
