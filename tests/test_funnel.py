"""The funnel: stages reached, conversions with their denominators, and the wait for a first round."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import db, funnel

DAY = 86400.0
NOW = 1_800_000_000.0


class Funnel(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add_app(self, company="Acme", role="Intern", status="applied", applied_on=None, when=None):
        when = NOW - 30 * DAY if when is None else when
        return db.insert(self.conn, "application", {
            "company": company, "role": role, "status": status, "applied_on": applied_on,
            "created_at": when, "updated_at": when})

    def status_change(self, app_id, old, new):
        db.log_activity(self.conn, "application", "status", f"{old} -> {new}",
                        entity_id=app_id, application_id=app_id,
                        detail={"from": old, "to": new})

    def round(self, app_id, scheduled_at):
        return db.insert(self.conn, "interview_event", {
            "application_id": app_id, "kind": "technical", "status": "upcoming",
            "scheduled_at": scheduled_at, "created_at": NOW - 5 * DAY})

    def test_an_empty_tracker_has_an_empty_funnel(self):
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["applications"], 0)
        self.assertEqual(set(result["reached"].values()), {0})
        self.assertIsNone(result["days_to_first_round"]["median"])
        for row in result["conversions"]:
            self.assertIsNone(row["share"])

    def test_a_current_status_counts_as_reached(self):
        self.add_app(status="oa")
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["reached"]["saved"], 1)
        self.assertEqual(result["reached"]["oa"], 1)
        self.assertEqual(result["reached"]["interview"], 0)

    def test_a_later_stage_implies_the_earlier_ones(self):
        # recorded straight as an interview: nobody logged the applied step, but it
        # happened, so the earlier stages count and no conversion can exceed 100%
        self.add_app(status="interview")
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["reached"]["applied"], 1)
        self.assertEqual(result["reached"]["oa"], 1)
        self.assertEqual(result["reached"]["interview"], 1)
        for row in result["conversions"]:
            self.assertLessEqual(row["numerator"], row["denominator"])

    def test_a_status_it_has_left_still_counts_as_reached(self):
        app_id = self.add_app(status="applied")
        self.status_change(app_id, "applied", "oa")
        self.status_change(app_id, "oa", "rejected")
        db.update(self.conn, "application", app_id, {"status": "rejected"})
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["reached"]["applied"], 1)
        self.assertEqual(result["reached"]["oa"], 1)
        self.assertEqual(result["outcomes"]["rejected"], 1)
        self.assertEqual(result["outcomes"]["open"], 0)

    def test_conversions_carry_their_denominator(self):
        a = self.add_app(company="A", status="oa")
        self.status_change(a, "saved", "applied")
        b = self.add_app(company="B", status="applied")
        self.status_change(b, "saved", "applied")
        result = funnel.funnel(self.conn, now=NOW)
        applied_to_oa = next(row for row in result["conversions"] if row["to"] == "oa")
        self.assertEqual(applied_to_oa["numerator"], 1)
        self.assertEqual(applied_to_oa["denominator"], 2)
        self.assertEqual(applied_to_oa["share"], 0.5)

    def test_a_conversion_with_no_denominator_reports_none_not_zero(self):
        self.add_app(status="saved")
        result = funnel.funnel(self.conn, now=NOW)
        applied_to_oa = next(row for row in result["conversions"] if row["to"] == "oa")
        self.assertIsNone(applied_to_oa["share"])

    def test_the_wait_to_a_first_round_uses_the_applied_date(self):
        app_id = self.add_app(applied_on="2026-04-01")
        self.round(app_id, "2026-04-11T10:00")
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["days_to_first_round"]["applications"], 1)
        self.assertEqual(result["days_to_first_round"]["median"], 10)

    def test_without_an_applied_date_it_falls_back_to_the_creation_date(self):
        import datetime as dt
        created = dt.datetime(2026, 4, 1, 9, 0)
        app_id = self.add_app(when=created.timestamp())
        self.round(app_id, "2026-04-08T10:00")
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["days_to_first_round"]["median"], 7)

    def test_the_median_is_a_median(self):
        for applied, round_date in (("2026-04-01", "2026-04-05T10:00"),
                                    ("2026-04-01", "2026-04-09T10:00"),
                                    ("2026-04-01", "2026-04-21T10:00")):
            app_id = self.add_app(company=f"C{round_date}", applied_on=applied)
            self.round(app_id, round_date)
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["days_to_first_round"]["median"], 8)
        self.assertEqual(result["days_to_first_round"]["fastest"], 4)
        self.assertEqual(result["days_to_first_round"]["slowest"], 20)

    def test_an_even_count_averages_the_two_middles(self):
        for round_date in ("2026-04-05T10:00", "2026-04-13T10:00"):
            app_id = self.add_app(company=f"D{round_date}", applied_on="2026-04-01")
            self.round(app_id, round_date)
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["days_to_first_round"]["median"], 8.0)

    def test_a_round_with_no_date_is_ignored(self):
        app_id = self.add_app(applied_on="2026-04-01")
        self.round(app_id, "")
        result = funnel.funnel(self.conn, now=NOW)
        self.assertEqual(result["days_to_first_round"]["applications"], 0)

    def test_nothing_is_written(self):
        app_id = self.add_app(status="oa")
        self.status_change(app_id, "applied", "oa")
        before = db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"]
        funnel.funnel(self.conn, now=NOW)
        self.assertEqual(before, db.query(self.conn, "SELECT count(*) AS n FROM activity")[0]["n"])


if __name__ == "__main__":
    unittest.main()
