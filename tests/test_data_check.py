"""The data check: what it finds, and that it leaves the database alone."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import data_check, db


class DataCheck(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add_app(self, company="Acme", role="Intern", status="applied", log=True):
        aid = db.insert(self.conn, "application", {
            "company": company, "role": role, "status": status,
            "created_at": db.now(), "updated_at": db.now()})
        if log:
            db.log_activity(self.conn, "application", "created", f"Saved {company}",
                            entity_id=aid, application_id=aid)
        return aid

    def add_round(self, application_id, company="Acme", notes=""):
        return db.insert(self.conn, "interview_event", {
            "application_id": application_id, "company": company, "role": "SDE",
            "kind": "technical", "scheduled_at": "2026-12-30T10:00",
            "notes": notes, "created_at": db.now()})

    def add_task(self, title, ref_kind="", ref_id=None):
        return db.insert(self.conn, "task", {
            "title": title, "ref_kind": ref_kind, "ref_id": ref_id, "created_at": db.now()})

    def test_clean_data_reports_nothing(self):
        aid = self.add_app()
        self.add_round(aid)
        self.add_task("Send the follow-up", "application", aid)
        report = data_check.check(self.conn)
        self.assertEqual(report["total"], 0)
        self.assertEqual(report["checked"]["applications"], 1)

    def test_two_rows_for_the_same_company_and_role(self):
        first = self.add_app(company="Twin Co", role="Intern")
        second = self.add_app(company="  twin   co ", role="intern")
        report = data_check.check(self.conn)
        self.assertEqual(report["counts"]["duplicates"], 1)
        self.assertEqual(report["issues"]["duplicates"][0]["ids"], [first, second])

    def test_a_different_role_is_not_a_duplicate(self):
        self.add_app(company="Multi Co", role="Intern")
        self.add_app(company="Multi Co", role="Backend Intern")
        self.assertEqual(data_check.check(self.conn)["counts"]["duplicates"], 0)

    def test_a_round_whose_application_is_gone(self):
        self.add_app()
        self.add_round(9999, company="Ghost Co")
        report = data_check.check(self.conn)
        self.assertEqual(report["counts"]["orphan_rounds"], 1)
        self.assertEqual(report["issues"]["orphan_rounds"][0]["application_id"], 9999)

    def test_a_task_pointing_at_a_missing_application(self):
        self.add_app()
        self.add_task("Chase the ghost", "application", 4242)
        report = data_check.check(self.conn)
        self.assertEqual(report["counts"]["dangling_tasks"], 1)
        self.assertEqual(report["issues"]["dangling_tasks"][0]["ref_id"], 4242)

    def test_a_task_without_a_reference_is_fine(self):
        self.add_app()
        self.add_task("Read a chapter")
        self.assertEqual(data_check.check(self.conn)["counts"]["dangling_tasks"], 0)

    def test_an_application_with_nothing_logged(self):
        self.add_app(log=False)
        report = data_check.check(self.conn)
        self.assertEqual(report["counts"]["without_activity"], 1)

    def test_the_check_never_writes(self):
        aid = self.add_app(company="Quiet Co")
        self.add_round(9999)
        before = db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"]
        data_check.check(self.conn)
        after = db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"]
        self.assertEqual(before, after)
        self.assertEqual(len(db.query(self.conn, "SELECT id FROM application WHERE id = ?", (aid,))), 1)


if __name__ == "__main__":
    unittest.main()
