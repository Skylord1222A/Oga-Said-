"""BOQ CSV and Excel (.xlsx) import for the Oga Said core.

Columns: line_no,description,unit,qty,rate_ngn
Import is atomic: if any row is invalid, nothing is imported.
CSV and Excel text is stored as data only; it is never sent to the model.
The .xlsx reader uses only the standard library (zipfile + ElementTree).
"""
from __future__ import annotations

import csv
import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile

from money import MoneyError, parse_naira_to_kobo, parse_qty, qty_text, qty_times_rate_kobo

BOQ_HEADER = ["line_no", "description", "unit", "qty", "rate_ngn"]
MAX_BOQ_CSV_BYTES = 1_000_000
MAX_BOQ_XLSX_BYTES = 5 * 1024 * 1024
MAX_BOQ_ROWS = 5000
MAX_DESCRIPTION_LEN = 300
MAX_UNIT_LEN = 40
_MAX_XLSX_ENTRIES = 200
_MAX_XLSX_UNCOMPRESSED = 20 * 1024 * 1024
_MAX_XLSX_XML = 10 * 1024 * 1024

_INTEGER_FLOAT_RE = re.compile(r"^-?\d+\.0+$")


class BoqError(ValueError):
    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _clean(text):
    return " ".join((text or "").split())


def _validate_rows(rows) -> list[dict]:
    """Validate raw rows (header first, cells as text). Raises BoqError."""
    if not rows:
        raise BoqError(["empty BOQ file"])
    header = [str(cell).strip() for cell in rows[0]]
    if header != BOQ_HEADER:
        raise BoqError([
            "header must be exactly line_no,description,unit,qty,rate_ngn (got %s)" % (",".join(header) or "empty")
        ])

    errors = []
    lines = []
    seen = set()
    for rownum, row in enumerate(rows[1:], start=2):
        if not any(str(cell or "").strip() for cell in row):
            continue
        if len(row) != len(BOQ_HEADER):
            errors.append("row %d: expected 5 columns, got %d" % (rownum, len(row)))
            continue
        line_no_s, description, unit, qty_s, rate_s = (str(cell).strip() for cell in row)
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


def parse_boq_csv(text: str) -> list[dict]:
    """Parse and validate a BOQ CSV. Raises BoqError listing every problem."""
    if text is None:
        raise BoqError(["empty BOQ file"])
    if text.startswith("\ufeff"):
        text = text[1:]
    rows = list(csv.reader(io.StringIO(text, newline="")))
    return _validate_rows(rows)


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _read_xml(archive, name):
    try:
        info = archive.getinfo(name)
    except KeyError:
        raise BoqError(["file is not a valid .xlsx workbook (missing %s)" % name]) from None
    if info.file_size > _MAX_XLSX_XML:
        raise BoqError(["xlsx part %s is too large" % name])
    data = archive.read(name)
    upper = data.upper()
    if b"<!DOCTYPE" in upper or b"<!ENTITY" in upper:
        raise BoqError(["xlsx XML must not contain a DTD or entity declarations"])
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        raise BoqError(["file is not a valid .xlsx workbook (%s is not XML)" % name]) from None


def _cell_ref_column(ref):
    letters = ""
    for ch in ref or "":
        if ch.isalpha():
            letters += ch.upper()
        else:
            break
    if not letters:
        return None
    number = 0
    for ch in letters:
        number = number * 26 + (ord(ch) - ord("A") + 1)
    return number - 1


def _numeric_text(text):
    text = text.strip()
    if _INTEGER_FLOAT_RE.match(text):
        return text.split(".", 1)[0]
    return text


def _shared_strings(archive, names):
    if "xl/sharedStrings.xml" not in names:
        return []
    root = _read_xml(archive, "xl/sharedStrings.xml")
    strings = []
    for item in root:
        if _local(item.tag) != "si":
            continue
        strings.append("".join(node.text or "" for node in item.iter() if _local(node.tag) == "t"))
    return strings


def _first_sheet_path(archive, names):
    workbook = _read_xml(archive, "xl/workbook.xml")
    sheets = [el for el in workbook.iter() if _local(el.tag) == "sheet"]
    rels = []
    if "xl/_rels/workbook.xml.rels" in names:
        rels_root = _read_xml(archive, "xl/_rels/workbook.xml.rels")
        rels = [el for el in rels_root.iter() if _local(el.tag) == "Relationship"]
    target = None
    if sheets:
        sheet = sheets[0]
        rid = None
        for key, value in sheet.attrib.items():
            if key == "id" or key.endswith("}id"):
                rid = value
                break
        if rid:
            for rel in rels:
                if rel.attrib.get("Id") == rid:
                    target = rel.attrib.get("Target")
                    break
    if target is None:
        for rel in rels:
            if str(rel.attrib.get("Type") or "").endswith("/worksheet"):
                target = rel.attrib.get("Target")
                break
    if target:
        if target.startswith("/"):
            path = posixpath.normpath(target.lstrip("/"))
        else:
            path = posixpath.normpath(posixpath.join("xl", target))
        if path.startswith("..") or path not in names:
            raise BoqError(["file is not a valid .xlsx workbook (worksheet missing)"])
        return path
    if "xl/worksheets/sheet1.xml" in names:
        return "xl/worksheets/sheet1.xml"
    raise BoqError(["file is not a valid .xlsx workbook (no worksheet found)"])


def parse_boq_xlsx(data: bytes) -> list[dict]:
    """Parse and validate the first worksheet of a .xlsx workbook (stdlib only)."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise BoqError(["empty BOQ file"])
    try:
        archive = zipfile.ZipFile(io.BytesIO(bytes(data)))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError):
        raise BoqError(["file is not a valid .xlsx workbook"]) from None
    with archive:
        infos = archive.infolist()
        if len(infos) > _MAX_XLSX_ENTRIES:
            raise BoqError(["xlsx workbook has too many parts"])
        if sum(info.file_size for info in infos) > _MAX_XLSX_UNCOMPRESSED:
            raise BoqError(["xlsx workbook is too large when unpacked"])
        names = {info.filename for info in infos}
        if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
            raise BoqError(["file is not a valid .xlsx workbook"])
        shared = _shared_strings(archive, names)
        sheet_path = _first_sheet_path(archive, names)
        sheet = _read_xml(archive, sheet_path)

        rows = []
        for row_el in sheet.iter():
            if _local(row_el.tag) != "row":
                continue
            cells = {}
            next_col = 0
            for cell in row_el:
                if _local(cell.tag) != "c":
                    continue
                col = _cell_ref_column(cell.attrib.get("r"))
                if col is None:
                    col = next_col
                next_col = col + 1
                ctype = cell.attrib.get("t") or "n"
                value = ""
                if ctype == "inlineStr":
                    for child in cell:
                        if _local(child.tag) == "is":
                            value = "".join(
                                node.text or "" for node in child.iter() if _local(node.tag) == "t"
                            )
                else:
                    raw = None
                    for child in cell:
                        if _local(child.tag) == "v":
                            raw = child.text or ""
                            break
                    if raw is None:
                        value = ""
                    elif ctype == "s":
                        try:
                            value = shared[int(raw.strip())]
                        except (ValueError, IndexError):
                            raise BoqError(["xlsx sheet has an invalid shared string reference"]) from None
                    elif ctype == "str":
                        value = raw
                    elif ctype == "b":
                        value = "TRUE" if raw.strip() == "1" else "FALSE"
                    elif ctype == "e":
                        value = raw.strip()
                    else:
                        value = _numeric_text(raw)
                if isinstance(value, str):
                    value = _clean(value)
                cells[col] = value
            if not cells:
                rows.append([""] * len(BOQ_HEADER))
                continue
            width = max(cells) + 1
            row = [cells.get(i, "") for i in range(width)]
            while row and row[-1] == "":
                row.pop()
            if len(row) < len(BOQ_HEADER):
                row.extend([""] * (len(BOQ_HEADER) - len(row)))
            rows.append(row)
        while rows and not any(row):
            rows.pop()
        return _validate_rows(rows)
