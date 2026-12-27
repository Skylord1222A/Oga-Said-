"""Unit tests for boq.py (BOQ CSV import validation, atomic). Offline."""
from decimal import Decimal
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boq  # noqa: E402

GOOD_CSV = """line_no,description,unit,qty,rate_ngn
1,Cement (50kg bag),bag,200,8500
2,6 inch blocks,piece,500,"350.50"
3,Sharp sand,trip,10,25000
4,P V C pipe,length,20,1250.25
"""


class BoqParseTests(unittest.TestCase):
    def test_good_csv_rows_and_kobo_math(self):
        lines = boq.parse_boq_csv(GOOD_CSV)
        self.assertEqual(len(lines), 4)
        self.assertEqual([line["line_no"] for line in lines], [1, 2, 3, 4])
        cement = lines[0]
        self.assertEqual(cement["description"], "Cement (50kg bag)")
        self.assertEqual(cement["unit"], "bag")
        self.assertEqual(cement["qty"], Decimal("200"))
        self.assertEqual(cement["qty_text"], "200")
        self.assertEqual(cement["rate_kobo"], 850000)
        self.assertEqual(cement["amount_kobo"], 170000000)
        self.assertEqual(lines[1]["rate_kobo"], 35050)
        self.assertEqual(lines[1]["amount_kobo"], 17525000)
        self.assertEqual(lines[3]["amount_kobo"], 2500500)

    def test_bom_blank_lines_and_spaces_tolerated(self):
        csv_text = '\ufeffline_no, description , unit , qty , rate_ngn\r\n\r\n1, Cement , bag , 10 ,"1,000"\r\n\r\n'
        lines = boq.parse_boq_csv(csv_text)
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["description"], "Cement")
        self.assertEqual(lines[0]["unit"], "bag")
        self.assertEqual(lines[0]["rate_kobo"], 100000)
        self.assertEqual(lines[0]["amount_kobo"], 1000000)

    def test_quoted_comma_in_description_and_decimal_qty(self):
        csv_text = (
            "line_no,description,unit,qty,rate_ngn\n"
            '1,"Cement, Dangote 50kg",bag,2.5,8500\n'
        )
        lines = boq.parse_boq_csv(csv_text)
        self.assertEqual(lines[0]["description"], "Cement, Dangote 50kg")
        self.assertEqual(lines[0]["qty_text"], "2.5")
        self.assertEqual(lines[0]["amount_kobo"], 2125000)

    def test_boq_text_is_kept_as_data(self):
        csv_text = "line_no,description,unit,qty,rate_ngn\n1,<script>alert(1)</script>,bag,1,100\n"
        lines = boq.parse_boq_csv(csv_text)
        self.assertEqual(lines[0]["description"], "<script>alert(1)</script>")


class BoqValidationTests(unittest.TestCase):
    def assert_boq_error(self, csv_text, fragment):
        with self.assertRaises(boq.BoqError, msg=csv_text) as ctx:
            boq.parse_boq_csv(csv_text)
        joined = " | ".join(ctx.exception.errors)
        self.assertIn(fragment, joined)

    def test_header_must_match_exactly(self):
        self.assert_boq_error("", "empty BOQ file")
        self.assert_boq_error("line_no,description,unit,qty\n1,x,bag,1,100\n", "header must be exactly")
        self.assert_boq_error("line_no,description,unit,qty,rate_ngn,extra\n1,x,bag,1,100,z\n", "header must be exactly")
        self.assert_boq_error("line_no,name,unit,qty,rate_ngn\n1,x,bag,1,100\n", "header must be exactly")

    def test_header_only_is_rejected(self):
        self.assert_boq_error("line_no,description,unit,qty,rate_ngn\n", "no data rows")

    def test_all_row_errors_are_collected_atomically(self):
        csv_text = (
            "line_no,description,unit,qty,rate_ngn\n"
            "abc,Missing line no,bag,1,100\n"
            "2,,bag,1,100\n"
            "3,No unit,,1,100\n"
            "4,Zero qty,bag,0,100\n"
            "5,Text qty,bag,ten,100\n"
            "6,Bad rate,bag,1,1.234\n"
            "7,Negative rate,bag,1,-5\n"
            "8,Short row,bag,1\n"
            "8,Duplicate line no,bag,1,100\n"
            "8,Duplicate again,bag,1,100\n"
        )
        with self.assertRaises(boq.BoqError) as ctx:
            boq.parse_boq_csv(csv_text)
        errors = "\n".join(ctx.exception.errors)
        self.assertIn("row 2: line_no must be a positive whole number", errors)
        self.assertIn("row 3: description is empty", errors)
        self.assertIn("row 4: unit is empty", errors)
        self.assertIn("row 5: qty must be a positive number", errors)
        self.assertIn("row 6: qty must be a positive number", errors)
        self.assertIn("row 7: rate_ngn must be naira", errors)
        self.assertIn("row 8: rate_ngn must be naira", errors)
        self.assertIn("row 9: expected 5 columns", errors)
        self.assertIn("row 11: duplicate line_no 8", errors)
        self.assertNotIn("row 10: duplicate", errors)

    def test_zero_line_no_rejected(self):
        self.assert_boq_error("line_no,description,unit,qty,rate_ngn\n0,Zero line,bag,1,100\n", "line_no must be a positive whole number")


if __name__ == "__main__":
    unittest.main(verbosity=2)
