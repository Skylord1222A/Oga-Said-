"""Unit tests for keyword_search.py (deterministic top-3 BOQ keyword match). Offline."""
from decimal import Decimal
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boq  # noqa: E402
import keyword_search  # noqa: E402

GOOD_CSV = """line_no,description,unit,qty,rate_ngn
1,Cement (50kg bag),bag,200,8500
2,6 inch blocks,piece,500,350.50
3,Sharp sand,trip,10,25000
4,P V C pipe,length,20,1250.25
5,Floor tiles,box,50,18000
6,Roofing sheets,piece,50000,1500
7,Paint (emulsion),litre,100,2500
"""
LINES = boq.parse_boq_csv(GOOD_CSV)


class TokenizeTests(unittest.TestCase):
    def test_stopwords_removed_plurals_and_acronyms_joined(self):
        tokens = keyword_search.tokenize("We need forty extra bags of cement for the slab")
        self.assertEqual(tokens, ["forty", "bag", "cement", "slab"])
        self.assertEqual(keyword_search.tokenize("P V C pipes"), ["pvc", "pipe"])

    def test_empty_and_none(self):
        self.assertEqual(keyword_search.tokenize(None), [])
        self.assertEqual(keyword_search.tokenize(""), [])
        self.assertEqual(keyword_search.tokenize("we need the extra total"), [])


class SearchTests(unittest.TestCase):
    def test_best_match_first(self):
        results = keyword_search.search_boq("We need forty extra bags of cement for the slab", LINES)
        self.assertEqual(results[0]["line_no"], 1)
        self.assertEqual(results[0]["description"], "Cement (50kg bag)")
        self.assertEqual(results[0]["score"], 2)
        self.assertEqual(results[0]["matched_terms"], ["bag", "cement"])

    def test_roofing_sheets_tops(self):
        results = keyword_search.search_boq(
            "We need thirty pieces of roofing sheets to finish the roof", LINES
        )
        self.assertEqual(results[0]["line_no"], 6)
        self.assertEqual(results[0]["matched_terms"], ["roofing", "sheet"])

    def test_limit_is_three_and_ties_break_by_line_no(self):
        results = keyword_search.search_boq("cement bag block piece sand trip pipe length", LINES)
        self.assertEqual(len(results), 3)
        scores = [item["score"] for item in results]
        self.assertEqual(scores, sorted(scores, reverse=True))
        ties = [item for item in results if item["score"] == results[-1]["score"]]
        self.assertEqual([item["line_no"] for item in ties], sorted(item["line_no"] for item in ties))

    def test_limit_argument(self):
        results = keyword_search.search_boq("cement bag block piece", LINES, limit=1)
        self.assertEqual(len(results), 1)

    def test_no_match_and_empty_query(self):
        self.assertEqual(keyword_search.search_boq("gold plated chandeliers", LINES), [])
        self.assertEqual(keyword_search.search_boq("we need the extra", LINES), [])
        self.assertEqual(keyword_search.search_boq("", LINES), [])

    def test_result_fields_and_determinism(self):
        first = keyword_search.search_boq("sharp sand cement", LINES)
        second = keyword_search.search_boq("sharp sand cement", LINES)
        self.assertEqual(first, second)
        for item in first:
            for key in ("line_no", "description", "unit", "qty_text", "rate_kobo", "amount_kobo", "score", "matched_terms"):
                self.assertIn(key, item)
        self.assertEqual([item["line_no"] for item in first[:2]], [3, 1])
        self.assertIsInstance(first[0]["rate_kobo"], int)

    def test_search_is_scoped_to_the_lines_it_is_given(self):
        only_sand = [line for line in LINES if line["line_no"] == 3]
        results = keyword_search.search_boq("cement sharp sand", only_sand)
        self.assertEqual([item["line_no"] for item in results], [3])


if __name__ == "__main__":
    unittest.main(verbosity=2)
