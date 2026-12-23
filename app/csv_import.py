"""Reading an applications CSV back in.

The export writes a leading apostrophe in front of any cell a spreadsheet would
evaluate as a formula, so importing takes that apostrophe off again: without
that, a round trip would add one more on every pass. Only an apostrophe the
export itself would have added is removed, so a company name that really starts
with one is left alone.
"""

import csv
import io
import re

from . import csv_export, db

STATUSES = ("saved", "applied", "oa", "interview", "offer", "rejected", "withdrawn")
DATE_COLUMNS = ("applied_on", "deadline", "follow_up_due")
TEXT_COLUMNS = ("company", "role", "url", "source", "notes")
MAX_ROWS = 500
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def unescape_cell(value) -> str:
    """Undo exactly what csv_export.safe_cell added, and nothing else."""
    text = "" if value is None else str(value).strip()
    if text.startswith("'") and csv_export.safe_cell(text[1:]) == text:
        return text[1:]
    return text


def _row_key(company: str, role: str) -> tuple:
    return (company.strip().lower(), role.strip().lower())


def parse(text: str, existing_keys=()) -> dict:
    """Validate CSV text into insertable rows, without touching the database."""
    body = (text or "").lstrip("\ufeff")
    if not body.strip():
        raise ValueError("the file is empty")
    reader = csv.DictReader(io.StringIO(body))
    header = [column.strip().lower() for column in (reader.fieldnames or [])]
    if "company" not in header or "role" not in header:
        raise ValueError("the header needs at least company and role")

    seen = set(existing_keys)
    rows, errors, duplicates, invalid = [], [], 0, 0
    for raw in reader:
        row = {(key or "").strip().lower(): value for key, value in raw.items()}
        company = unescape_cell(row.get("company"))
        role = unescape_cell(row.get("role"))
        if not company or not role:
            invalid += 1
            errors.append({"line": reader.line_num, "reason": "company and role are both required"})
            continue
        key = _row_key(company, role)
        if key in seen:
            duplicates += 1
            continue
        seen.add(key)

        status = (row.get("status") or "").strip().lower()
        if status not in STATUSES:
            status = "saved"
        record = {"company": company, "role": role, "status": status}
        for column in TEXT_COLUMNS[2:]:
            record[column] = unescape_cell(row.get(column))
        for column in DATE_COLUMNS:
            value = unescape_cell(row.get(column))
            if value and not DATE_RE.match(value):
                errors.append({"line": reader.line_num,
                               "reason": f"{column} was not a YYYY-MM-DD date, left empty"})
                value = ""
            record[column] = value or None
        rows.append(record)
        if len(rows) >= MAX_ROWS:
            errors.append({"line": reader.line_num,
                           "reason": f"stopped at {MAX_ROWS} rows; import the rest in another file"})
            break

    return {"rows": rows, "errors": errors, "duplicates": duplicates, "invalid": invalid,
            "total_rows": reader.line_num - 1}


def import_applications(conn, text: str) -> dict:
    """Validate then store the rows. Nothing is written when the file is unreadable."""
    existing = db.query(conn, "SELECT company, role FROM application")
    parsed = parse(text, [_row_key(row["company"], row["role"]) for row in existing])
    now = db.now()
    for record in parsed["rows"]:
        aid = db.insert(conn, "application", {**record, "created_at": now, "updated_at": now})
        db.log_activity(conn, "application", "created",
                        "Imported %s - %s" % (record["company"], record["role"]),
                        entity_id=aid, application_id=aid,
                        detail={"company": record["company"], "role": record["role"],
                                "status": record["status"]})
    return {"added": len(parsed["rows"]), "duplicates": parsed["duplicates"],
            "invalid": parsed["invalid"], "total_rows": parsed["total_rows"],
            "errors": parsed["errors"][:20]}
