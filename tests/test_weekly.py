"""The weekly summary: what it counts, and where the window edges are."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, weekly

DAY = 86400.0
NOW = 1_800_000_000.0   # a fixed clock so the window is exact


class Weekly(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add_app(self, when):
        return db.insert(self.conn, "application", {
            "company": "Acme", "role": "Intern", "status": "applied",
            "created_at": when, "updated_at": when})

    def activity(self, when, kind="created"):
        db.log_activity(self.conn, "application", kind, "line", entity_id=1, application_id=1, at=when)

    def test_an_empty_tracker_reports_zeros(self):
        result = weekly.summary(self.conn, now=NOW)
        self.assertEqual(set(result["counts"].values()), {0})
        self.assertEqual(result["total"] if "total" in result else 0, 0)
        self.assertEqual(len(result["by_day"]), 7)

    def test_applications_inside_the_window_are_counted(self):
        self.add_app(NOW - 2 * DAY)
        self.add_app(NOW - 6 * DAY)
        self.assertEqual(weekly.summary(self.conn, now=NOW)["counts"]["applications_added"], 2)

    def test_an_application_just_outside_the_window_is_not(self):
        self.add_app(NOW - 8 * DAY)
        self.assertEqual(weekly.summary(self.conn, now=NOW)["counts"]["applications_added"], 0)

    def test_status_changes_come_from_the_activity_log(self):
        self.activity(NOW - DAY, kind="status")
        self.activity(NOW - 2 * DAY, kind="status")
        self.activity(NOW - 3 * DAY, kind="created")
        self.assertEqual(weekly.summary(self.conn, now=NOW)["counts"]["status_changes"], 2)

    def test_rounds_added_and_finished(self):
        db.insert(self.conn, "interview_event", {
            "company": "Acme", "role": "SDE", "kind": "technical",
            "scheduled_at": "2026-12-28T10:00", "status": "done", "created_at": NOW - DAY})
        db.insert(self.conn, "interview_event", {
            "company": "Beta", "role": "SDE", "kind": "hr",
            "scheduled_at": "2026-12-29T10:00", "status": "upcoming", "created_at": NOW - DAY})
        counts = weekly.summary(self.conn, now=NOW)["counts"]
        self.assertEqual(counts["rounds_added"], 2)
        self.assertEqual(counts["rounds_completed"], 1)

    def test_completed_tasks_only(self):
        db.insert(self.conn, "task", {"title": "done", "status": "done", "created_at": NOW - DAY,
                                      "completed_at": NOW - DAY})
        db.insert(self.conn, "task", {"title": "open", "status": "open", "created_at": NOW - DAY})
        db.insert(self.conn, "task", {"title": "old", "status": "done", "created_at": NOW - 20 * DAY,
                                      "completed_at": NOW - 20 * DAY})
        self.assertEqual(weekly.summary(self.conn, now=NOW)["counts"]["tasks_completed"], 1)

    def test_practice_sessions_and_their_average(self):
        for rating in (4, 2):
            db.insert(self.conn, "practice_session", {"mode": "practice", "self_rating": rating,
                                                      "created_at": NOW - DAY})
        result = weekly.summary(self.conn, now=NOW)
        self.assertEqual(result["counts"]["practice_sessions"], 2)
        self.assertEqual(result["practice_rating"], 3.0)

    def test_by_day_is_one_row_per_day_ending_today(self):
        result = weekly.summary(self.conn, now=NOW)
        dates = [row["date"] for row in result["by_day"]]
        self.assertEqual(len(dates), 7)
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(dates[-1], result["to"])

    def test_the_window_length_is_respected(self):
        self.add_app(NOW - 10 * DAY)
        self.assertEqual(weekly.summary(self.conn, now=NOW, days=14)["counts"]["applications_added"], 1)
        self.assertEqual(len(weekly.summary(self.conn, now=NOW, days=14)["by_day"]), 14)


if __name__ == "__main__":
    unittest.main()
