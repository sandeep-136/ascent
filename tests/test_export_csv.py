"""The applications CSV: header, order, quoting and empty fields. No network, no app server."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import csv_export, db


class ApplicationsCsv(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add(self, **values):
        base = {"company": "Acme", "role": "Intern", "status": "applied",
                "created_at": db.now(), "updated_at": db.now()}
        base.update(values)
        return db.insert(self.conn, "application", base)

    def test_an_empty_tracker_gives_only_the_header(self):
        lines = csv_export.applications_csv(self.conn).strip().split("\n")
        self.assertEqual(lines, [",".join(csv_export.COLUMNS)])

    def test_one_row_per_application_in_the_order_they_were_added(self):
        self.add(company="First Co")
        self.add(company="Second Co", status="oa")
        rows = csv_export.applications_csv(self.conn).strip().split("\n")
        self.assertEqual(len(rows), 3)
        self.assertTrue(rows[1].startswith("1,First Co,"))
        self.assertTrue(rows[2].startswith("2,Second Co,"))

    def test_commas_quotes_and_newlines_are_quoted_not_broken(self):
        self.add(company='Acme, Inc', notes='said "hi"\nsecond line')
        row = csv_export.applications_csv(self.conn).strip().split("\n")[1]
        self.assertIn('"Acme, Inc"', row)
        self.assertIn('"said ""hi""', row)

    def test_a_cell_that_looks_like_a_formula_is_neutralised(self):
        self.add(company="=HYPERLINK(\"http://x\",\"click\")", role="+Sum(A1)",
                 notes="@user said hi", source="-2+3")
        row = csv_export.applications_csv(self.conn).strip().split("\n")[1]
        self.assertIn("'=HYPERLINK(", row)
        self.assertIn("'+Sum(A1)", row)
        self.assertIn("'@user said hi", row)
        self.assertIn("'-2+3", row)
        self.assertNotIn(",=HYPERLINK", row)

    def test_a_formula_hidden_behind_a_space_is_still_neutralised(self):
        self.add(company="  =1+1")
        row = csv_export.applications_csv(self.conn).strip().split("\n")[1]
        self.assertIn("'  =1+1", row)

    def test_ordinary_text_dates_and_links_are_left_alone(self):
        self.add(company="Acme Corp", applied_on="2026-12-01",
                 url="https://example.com/job?id=1")
        row = csv_export.applications_csv(self.conn).strip().split("\n")[1]
        self.assertIn("Acme Corp", row)
        self.assertIn("2026-12-01", row)
        self.assertIn("https://example.com/job?id=1", row)
        self.assertNotIn("'Acme", row)

    def test_dates_are_carried_and_missing_ones_stay_empty(self):
        self.add(company="Dated", applied_on="2026-12-01", deadline=None, follow_up_due="2026-12-20")
        row = csv_export.applications_csv(self.conn).strip().split("\n")[1].split(",")
        record = dict(zip(csv_export.COLUMNS, row))
        self.assertEqual(record["applied_on"], "2026-12-01")
        self.assertEqual(record["deadline"], "")
        self.assertEqual(record["follow_up_due"], "2026-12-20")


if __name__ == "__main__":
    unittest.main()
