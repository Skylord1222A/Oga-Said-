"""Tests for .xlsx BOQ parsing (stdlib-only reader, offline)."""
from decimal import Decimal
import io
from pathlib import Path
import sys
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import boq  # noqa: E402
from xlsx_helper import make_custom_xlsx, make_xlsx  # noqa: E402

HEADER = ["line_no", "description", "unit", "qty", "rate_ngn"]
GOOD_ROWS = [
    HEADER,
    [1, "Cement (50kg bag)", "bag", 200, 8500],
    [2, "6 inch blocks", "piece", 500, "350.50"],
    [3, "Sharp sand", "trip", 12.5, 25000],
]


class XlsxParseTests(unittest.TestCase):
    def test_shared_strings_workbook_matches_csv_math(self):
        lines = boq.parse_boq_xlsx(make_xlsx(GOOD_ROWS))
        self.assertEqual([line["line_no"] for line in lines], [1, 2, 3])
        self.assertEqual(lines[0]["description"], "Cement (50kg bag)")
        self.assertEqual(lines[0]["qty"], Decimal("200"))
        self.assertEqual(lines[0]["rate_kobo"], 850000)
        self.assertEqual(lines[0]["amount_kobo"], 170000000)
        self.assertEqual(lines[1]["rate_kobo"], 35050)
        self.assertEqual(lines[1]["amount_kobo"], 17525000)
        self.assertEqual(lines[2]["qty_text"], "12.5")
        self.assertEqual(lines[2]["amount_kobo"], 31250000)

    def test_inline_strings_and_integer_floats(self):
        lines = boq.parse_boq_xlsx(make_xlsx(GOOD_ROWS, use_shared=False, float_ints=True))
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[0]["qty_text"], "200")
        self.assertEqual(lines[0]["rate_kobo"], 850000)
        self.assertEqual(lines[1]["amount_kobo"], 17525000)

    def test_blank_rows_and_trailing_empty_cells_are_tolerated(self):
        rows = [
            HEADER + [""],
            [],
            [1, "Cement", "bag", 10, 1000, ""],
            [None, None, None, None, None],
        ]
        lines = boq.parse_boq_xlsx(make_xlsx(rows))
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["amount_kobo"], 1000000)

    def test_r_id_picks_referenced_first_sheet(self):
        good_sheet = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>line_no</t></is></c>'
            '<c r="B1" t="inlineStr"><is><t>description</t></is></c>'
            '<c r="C1" t="inlineStr"><is><t>unit</t></is></c>'
            '<c r="D1" t="inlineStr"><is><t>qty</t></is></c>'
            '<c r="E1" t="inlineStr"><is><t>rate_ngn</t></is></c></row>'
            '<row r="2"><c r="A2"><v>1</v></c>'
            '<c r="B2" t="inlineStr"><is><t>Block</t></is></c>'
            '<c r="C2" t="inlineStr"><is><t>piece</t></is></c>'
            '<c r="D2"><v>5</v></c><c r="E2"><v>250.50</v></c></row>'
            "</sheetData></worksheet>"
        )
        bad_sheet = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="inlineStr"><is><t>wrong</t></is></c></row>'
            "</sheetData></worksheet>"
        )
        rels = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/bad.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/good.xml"/>'
            "</Relationships>"
        )
        blob = make_custom_xlsx(
            "worksheets/good.xml",
            "xl/worksheets/good.xml",
            good_sheet,
            sheets_xml='<sheet name="Wanted" sheetId="1" r:id="rId2"/>',
            rels_xml=rels,
        )
        # add the bad worksheet part referenced by rId1 (unused: rId2 must win)
        buffer = io.BytesIO(blob)
        with zipfile.ZipFile(buffer, "a") as archive:
            archive.writestr("xl/worksheets/bad.xml", bad_sheet)
        lines = boq.parse_boq_xlsx(buffer.getvalue())
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["description"], "Block")
        self.assertEqual(lines[0]["rate_kobo"], 25050)

    def test_header_and_row_errors(self):
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(make_xlsx([["line_no", "desc", "unit", "qty", "rate_ngn"], [1, "Cement", "bag", 1, 100]]))
        self.assertIn("header must be exactly", str(ctx.exception))
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(make_xlsx([HEADER, [0, "Cement", "bag", 1, 100], ["x", "Blocks", "piece", 1, 100],
                                          [1, "", "bag", 1, 100], [2, "A", "bag", 1, 100], [2, "B", "bag", 1, 100]]))
        text = str(ctx.exception)
        for expected in ("line_no must be a positive whole number", "duplicate line_no 2",
                         "description is empty"):
            self.assertIn(expected, text)
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(make_xlsx([HEADER, [1, "Cement", "bag", "abc", "1.234"]]))
        self.assertIn("qty must be a positive number", str(ctx.exception))
        self.assertIn("rate_ngn must be naira", str(ctx.exception))
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(make_xlsx([HEADER, [1, "Cement", "bag", 1, 100, "extra"]]))
        self.assertIn("expected 5 columns, got 6", str(ctx.exception))
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(make_xlsx([HEADER]))
        self.assertIn("no data rows", str(ctx.exception))
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(make_xlsx([HEADER, [1, "Cement", "bag", 1]]))
        self.assertIn("rate_ngn must be naira", str(ctx.exception))

    def test_invalid_workbooks_are_rejected(self):
        with self.assertRaises(boq.BoqError):
            boq.parse_boq_xlsx(b"not a zip file at all")
        with self.assertRaises(boq.BoqError):
            boq.parse_boq_xlsx(b"")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(buffer.getvalue())
        self.assertIn("not a valid .xlsx", str(ctx.exception))

        # DTD / entity declarations are refused
        dtd_sheet = (
            '<?xml version="1.0"?><!DOCTYPE worksheet [<!ENTITY x "boom">]>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>'
        )
        blob = make_custom_xlsx("worksheets/sheet1.xml", "xl/worksheets/sheet1.xml", dtd_sheet)
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(blob)
        self.assertIn("DTD", str(ctx.exception))

        # too many zip parts
        buffer = io.BytesIO(make_xlsx(GOOD_ROWS))
        with zipfile.ZipFile(buffer, "a") as archive:
            for i in range(205):
                archive.writestr("extra/part_%03d.xml" % i, "<x/>")
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(buffer.getvalue())
        self.assertIn("too many parts", str(ctx.exception))

        # worksheet target that escapes the archive
        rels_evil = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="../../evil.xml"/>'
            "</Relationships>"
        )
        evil = make_custom_xlsx(
            "../../evil.xml", "xl/worksheets/sheet1.xml", "<worksheet/>",
            sheets_xml='<sheet name="S" sheetId="1" r:id="rId1"/>', rels_xml=rels_evil,
        )
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_xlsx(evil)
        self.assertIn("worksheet missing", str(ctx.exception))


if __name__ == "__main__":
    unittest.main(verbosity=2)
