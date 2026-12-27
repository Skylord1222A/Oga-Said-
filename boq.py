"""BOQ CSV import for the Oga Said core.

Columns: line_no,description,unit,qty,rate_ngn
Import is atomic: if any row is invalid, nothing is imported.
CSV text is stored as data only; it is never sent to the model.
"""
from __future__ import annotations

import csv
import io

from money import MoneyError, parse_naira_to_kobo, parse_qty, qty_text, qty_times_rate_kobo

BOQ_HEADER = ["line_no", "description", "unit", "qty", "rate_ngn"]
MAX_BOQ_CSV_BYTES = 1_000_000
MAX_BOQ_ROWS = 5000
MAX_DESCRIPTION_LEN = 300
MAX_UNIT_LEN = 40


class BoqError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _clean(text):
    return " ".join((text or "").split())


def parse_boq_csv(text: str) -> list[dict]:
    """Parse and validate a BOQ CSV. Raises BoqError listing every problem."""
    if text is None:
        raise BoqError(["empty BOQ file"])
    if text.startswith("\ufeff"):
        text = text[1:]
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        raise BoqError(["empty BOQ file"])
    header = [cell.strip() for cell in rows[0]]
    if header != BOQ_HEADER:
        raise BoqError([
            "header must be exactly line_no,description,unit,qty,rate_ngn (got %s)" % (",".join(header) or "empty")
        ])

    errors = []
    lines = []
    seen = set()
    for rownum, row in enumerate(rows[1:], start=2):
        if not any((cell or "").strip() for cell in row):
            continue
        if len(row) != len(BOQ_HEADER):
            errors.append("row %d: expected 5 columns, got %d" % (rownum, len(row)))
            continue
        line_no_s, description, unit, qty_s, rate_s = (cell.strip() for cell in row)
        description = _clean(description)
        unit = _clean(unit)
        row_errors = []

        line_no = None
        try:
            line_no = int(line_no_s)
            if line_no <= 0 or not line_no_s.isdigit():
                raise ValueError
        except ValueError:
            line_no = None
            row_errors.append("row %d: line_no must be a positive whole number (got %r)" % (rownum, line_no_s))
        if line_no is not None and line_no in seen:
            row_errors.append("row %d: duplicate line_no %d" % (rownum, line_no))
        if not description:
            row_errors.append("row %d: description is empty" % rownum)
        elif len(description) > MAX_DESCRIPTION_LEN:
            row_errors.append("row %d: description is longer than %d characters" % (rownum, MAX_DESCRIPTION_LEN))
        if not unit:
            row_errors.append("row %d: unit is empty" % rownum)
        elif len(unit) > MAX_UNIT_LEN:
            row_errors.append("row %d: unit is longer than %d characters" % (rownum, MAX_UNIT_LEN))
        qty = None
        try:
            qty = parse_qty(qty_s)
        except MoneyError:
            row_errors.append("row %d: qty must be a positive number (got %r)" % (rownum, qty_s))
        rate_kobo = None
        try:
            rate_kobo = parse_naira_to_kobo(rate_s)
        except MoneyError:
            row_errors.append("row %d: rate_ngn must be naira with up to 2 decimals (got %r)" % (rownum, rate_s))
        if row_errors:
            errors.extend(row_errors)
            continue

        seen.add(line_no)
        lines.append({
            "line_no": line_no,
            "description": description,
            "unit": unit,
            "qty": qty,
            "qty_text": qty_text(qty),
            "rate_kobo": rate_kobo,
            "amount_kobo": qty_times_rate_kobo(qty, rate_kobo),
        })

    if len(lines) > MAX_BOQ_ROWS:
        errors.append("BOQ file has more than %d rows" % MAX_BOQ_ROWS)
    if not errors and not lines:
        errors.append("BOQ file has no data rows")
    if errors:
        raise BoqError(errors)
    return lines
