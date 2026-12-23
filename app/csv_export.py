"""The application tracker as a spreadsheet-friendly CSV.

One row per application, in the order they were added, with the dates the
tracker already holds. Read-only: nothing is written and no other table is
touched, so this can be offered next to the full JSON backup without either
one being able to change your data.
"""

import csv
import io

from . import db

COLUMNS = ["id", "company", "role", "status", "applied_on", "deadline",
           "follow_up_due", "source", "url", "notes"]

# A spreadsheet treats a cell that starts with one of these as a formula, so a
# company name like "=HYPERLINK(...)" would be evaluated on open. Quoting the
# cell is not enough on its own: the leading apostrophe marks the value as text.
# A cell that already starts with an apostrophe is escaped too, so importing can
# tell an escaped "=" from a value that really begins with "'".
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r", "'")


def safe_cell(value) -> str:
    """Free text as a spreadsheet-safe cell: formula-looking values get a leading '."""
    text = "" if value is None else str(value)
    probe = text.lstrip(" \t\r\n")
    starts_like_formula = text[:1] in _FORMULA_START or (
        probe[:1] in ("=", "+", "-", "@") and probe != text)
    return "'" + text if starts_like_formula else text


def applications_csv(conn) -> str:
    """Every application as CSV text, header first. Empty tracker gives just the header."""
    rows = db.query(
        conn,
        "SELECT id, company, role, status, applied_on, deadline, follow_up_due, "
        "source, url, notes FROM application ORDER BY created_at ASC, id ASC",
    )
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n",
                            quoting=csv.QUOTE_MINIMAL)
    writer.writeheader()
    for row in rows:
        writer.writerow({column: (row.get("id") if column == "id" else safe_cell(row.get(column)))
                         for column in COLUMNS})
    return buffer.getvalue()
