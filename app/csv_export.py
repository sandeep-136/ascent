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
        writer.writerow({column: ("" if row.get(column) is None else row.get(column))
                         for column in COLUMNS})
    return buffer.getvalue()
