"""Reading the applications CSV back in: the round trip, the apostrophe, and the bad rows."""
import os
import sqlite3
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import csv_export, csv_import, db


class ImportCsv(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        db.init_db(self.conn)

    def add(self, **values):
        base = {"company": "Acme", "role": "Intern", "status": "applied",
                "created_at": db.now(), "updated_at": db.now()}
        base.update(values)
        return db.insert(self.conn, "application", base)

    def csv_text(self, rows, header=None):
        header = header or "company,role,status,applied_on,deadline,follow_up_due,source,url,notes"
        lines = [header] + [",".join(row) for row in rows]
        return "\n".join(lines) + "\n"

    def test_round_trip_keeps_the_fields_and_drops_the_apostrophe(self):
        self.add(company="Acme", role="SDE Intern", notes="=1+1", url="https://x.test")
        text = csv_export.applications_csv(self.conn)
        self.assertIn("'=1+1", text)
        result = csv_import.import_applications(self.conn, text)
        self.assertEqual(result["added"], 0)  # it is already there
        rows = db.query(self.conn, "SELECT notes FROM application WHERE company = 'Acme'")
        self.assertEqual(rows[0]["notes"], "=1+1")

    def test_round_trip_into_an_empty_tracker(self):
        self.add(company="Beta", role="Backend", notes="'=SUM(A1)")
        text = csv_export.applications_csv(self.conn)
        other = sqlite3.connect(":memory:")
        other.row_factory = sqlite3.Row
        db.init_db(other)
        result = csv_import.import_applications(other, text)
        self.assertEqual(result["added"], 1)
        row = db.query(other, "SELECT company, role, notes FROM application")[0]
        self.assertEqual(row["company"], "Beta")
        self.assertEqual(row["notes"], "'=SUM(A1)")  # the real apostrophe survives, exactly one

    def test_a_formula_cell_loses_exactly_one_apostrophe(self):
        self.assertEqual(csv_import.unescape_cell("'=HYPERLINK(1)"), "=HYPERLINK(1)")
        self.assertEqual(csv_import.unescape_cell("''=x"), "'=x")
        self.assertEqual(csv_import.unescape_cell("Acme"), "Acme")

    def test_a_missing_company_or_role_is_reported_not_stored(self):
        text = self.csv_text([["", "Intern"], ["Gamma", ""]])
        result = csv_import.import_applications(self.conn, text)
        self.assertEqual(result["added"], 0)
        self.assertEqual(result["invalid"], 2)
        self.assertEqual(len(db.query(self.conn, "SELECT id FROM application")), 0)

    def test_an_existing_application_is_a_duplicate(self):
        self.add(company="Acme", role="Intern")
        text = self.csv_text([["Acme", "Intern", "saved"]])
        result = csv_import.import_applications(self.conn, text)
        self.assertEqual(result["added"], 0)
        self.assertEqual(result["duplicates"], 1)

    def test_duplicates_inside_the_file_are_counted_once(self):
        text = self.csv_text([["Delta", "Intern"], ["Delta", "intern"]])
        result = csv_import.import_applications(self.conn, text)
        self.assertEqual(result["added"], 1)
        self.assertEqual(result["duplicates"], 1)

    def test_an_unknown_status_falls_back_to_saved(self):
        text = self.csv_text([["Epsilon", "Intern", "ghosted"]])
        csv_import.import_applications(self.conn, text)
        row = db.query(self.conn, "SELECT status FROM application")[0]
        self.assertEqual(row["status"], "saved")

    def test_a_bad_date_is_cleared_and_reported(self):
        text = self.csv_text([["Zeta", "Intern", "applied", "13/12/2026"]])
        result = csv_import.import_applications(self.conn, text)
        self.assertEqual(result["added"], 1)
        self.assertEqual(len(result["errors"]), 1)
        row = db.query(self.conn, "SELECT applied_on FROM application")[0]
        self.assertIsNone(row["applied_on"])

    def test_a_good_date_is_kept(self):
        text = self.csv_text([["Eta", "Intern", "applied", "2026-12-13"]])
        csv_import.import_applications(self.conn, text)
        row = db.query(self.conn, "SELECT applied_on FROM application")[0]
        self.assertEqual(row["applied_on"], "2026-12-13")

    def test_a_header_without_company_is_refused(self):
        with self.assertRaises(ValueError):
            csv_import.import_applications(self.conn, "role,status\nIntern,applied\n")

    def test_empty_text_is_refused(self):
        with self.assertRaises(ValueError):
            csv_import.import_applications(self.conn, "   \n")

    def test_an_import_logs_one_activity_row_per_application(self):
        text = self.csv_text([["Theta", "Intern"], ["Iota", "Intern"]])
        csv_import.import_applications(self.conn, text)
        rows = db.query(self.conn, "SELECT summary FROM activity WHERE kind = 'created'")
        self.assertEqual(len(rows), 2)


if __name__ == "__main__":
    unittest.main()
