"""The per-application history."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, timeline

T0 = 1_800_000_000.0


class Timeline(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)
        self.app_id = db.insert(self.conn, "application", {
            "company": "Acme", "role": "Backend Intern", "status": "applied",
            "created_at": T0, "updated_at": T0})

    def log(self, kind, summary, at, entity="application", entity_id=None):
        db.insert(self.conn, "activity", {
            "entity": entity, "entity_id": entity_id, "application_id": self.app_id,
            "kind": kind, "summary": summary, "detail": "{}", "created_at": at})

    def test_an_unknown_application_returns_nothing(self):
        self.assertIsNone(timeline.for_application(self.conn, 9999))

    def test_an_application_with_no_history_returns_an_empty_list(self):
        result = timeline.for_application(self.conn, self.app_id)
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["events"], [])
        self.assertFalse(result["truncated"])

    def test_events_come_back_oldest_first(self):
        self.log("created", "saved Acme", T0)
        self.log("status", "applied", T0 + 100)
        result = timeline.for_application(self.conn, self.app_id)
        self.assertEqual([e["kind"] for e in result["events"]], ["created", "status"])

    def test_a_round_with_its_own_log_entry_appears_once(self):
        round_id = db.insert(self.conn, "interview_event", {
            "application_id": self.app_id, "company": "Acme", "role": "Backend Intern",
            "kind": "technical", "status": "upcoming", "scheduled_at": "2027-01-05",
            "created_at": T0 + 200})
        self.log("round_added", "technical round on 2026-01-05", T0 + 200,
                 entity="interview", entity_id=round_id)
        result = timeline.for_application(self.conn, self.app_id)
        rounds = [e for e in result["events"] if e["entity"] == "interview"]
        self.assertEqual(len(rounds), 1)
        self.assertEqual(rounds[0]["source"], "log")

    def test_a_round_with_no_log_entry_is_still_shown(self):
        db.insert(self.conn, "interview_event", {
            "application_id": self.app_id, "company": "Acme", "role": "Backend Intern",
            "kind": "technical", "status": "done", "scheduled_at": "2027-01-05",
            "created_at": T0 + 200})
        result = timeline.for_application(self.conn, self.app_id)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["events"][0]["source"], "round")
        self.assertIn("technical", result["events"][0]["title"])
        self.assertIn("(done)", result["events"][0]["title"])

    def test_a_completed_task_shows_both_its_creation_and_its_completion(self):
        db.insert(self.conn, "task", {
            "title": "Send a follow-up", "kind": "followup", "ref_kind": "application",
            "ref_id": self.app_id, "status": "done", "created_at": T0 + 10,
            "completed_at": T0 + 500})
        result = timeline.for_application(self.conn, self.app_id)
        self.assertEqual([e["kind"] for e in result["events"]], ["task", "task_done"])
        self.assertTrue(result["events"][1]["title"].startswith("done:"))

    def test_an_open_task_has_no_completion_event(self):
        db.insert(self.conn, "task", {
            "title": "Prep", "kind": "interview_prep", "ref_kind": "application",
            "ref_id": self.app_id, "status": "open", "created_at": T0 + 10})
        self.assertEqual([e["kind"] for e in timeline.for_application(self.conn, self.app_id)["events"]], ["task"])

    def test_another_applications_task_is_not_included(self):
        other = db.insert(self.conn, "application", {
            "company": "Other", "role": "SDE", "status": "saved", "created_at": T0, "updated_at": T0})
        db.insert(self.conn, "task", {
            "title": "Not mine", "ref_kind": "application", "ref_id": other,
            "status": "open", "created_at": T0 + 5})
        self.assertEqual(timeline.for_application(self.conn, self.app_id)["count"], 0)

    def test_the_limit_truncates_and_says_so(self):
        for i in range(12):
            self.log("updated", f"note {i}", T0 + i)
        result = timeline.for_application(self.conn, self.app_id, limit=5)
        self.assertEqual(result["count"], 5)
        self.assertEqual(result["total"], 12)
        self.assertTrue(result["truncated"])

    def test_the_limit_is_clamped(self):
        self.log("created", "saved", T0)
        self.assertEqual(timeline.for_application(self.conn, self.app_id, limit=0)["count"], 1)
        self.assertEqual(timeline.for_application(self.conn, self.app_id, limit=99999)["limit" if False else "count"], 1)

    def test_the_application_header_is_returned(self):
        header = timeline.for_application(self.conn, self.app_id)["application"]
        self.assertEqual(header["company"], "Acme")
        self.assertEqual(header["status"], "applied")


if __name__ == "__main__":
    unittest.main()
