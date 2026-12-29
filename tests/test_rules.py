"""Unit tests for rules.py (code decides the category; money in integer kobo). Offline."""
from decimal import Decimal
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boq  # noqa: E402
import rules  # noqa: E402

GOOD_CSV = """line_no,description,unit,qty,rate_ngn
1,Cement (50kg bag),bag,200,8500
2,6 inch blocks,piece,500,350.50
3,Sharp sand,trip,10,25000
4,P V C pipe,length,20,1250.25
5,Floor tiles,box,50,18000
"""
LINES = boq.parse_boq_csv(GOOD_CSV)

AMBIGUOUS_CSV = """line_no,description,unit,qty,rate_ngn
1,Cement (50kg bag),bag,200,8500
2,Cement (Dangote),bag,100,8700
3,Sharp sand,trip,10,25000
"""
AMBIGUOUS_LINES = boq.parse_boq_csv(AMBIGUOUS_CSV)


def ext(item=None, quantity=None, quantity_type="unknown", unit=None, **extra):
    data = {
        "action": None,
        "item": item,
        "quantity": quantity,
        "quantity_type": quantity_type,
        "unit": unit,
        "location": None,
        "who_asked": None,
    }
    data.update(extra)
    return data


class MoreOfItemTests(unittest.TestCase):
    def test_additional_quantity_is_priced_at_line_rate(self):
        result = rules.decide(ext("cement", 40, "additional", "bags"), LINES)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertTrue(result["sendable"])
        self.assertEqual(result["matched_line_no"], 1)
        self.assertEqual(result["matched_description"], "Cement (50kg bag)")
        self.assertEqual(result["billable_qty"], "40")
        self.assertEqual(result["unit_rate_kobo"], 850000)
        self.assertEqual(result["amount_kobo"], 34000000)
        self.assertIsInstance(result["amount_kobo"], int)

    def test_total_above_boq_prices_only_the_excess(self):
        result = rules.decide(ext("cement", 260, "total", "bag"), LINES)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(result["billable_qty"], "60")
        self.assertEqual(result["amount_kobo"], 51000000)
        self.assertTrue(result["sendable"])

    def test_decimal_quantity_money_is_integer_kobo(self):
        result = rules.decide(ext("sharp sand", 2.5, "additional", "trip"), LINES)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(result["billable_qty"], "2.5")
        self.assertEqual(result["amount_kobo"], 6250000)

    def test_quantity_string_with_commas(self):
        result = rules.decide(ext("cement", "1,200", "additional", "bag"), LINES)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(result["amount_kobo"], 1020000000)

    def test_unit_aliases_and_missing_unit(self):
        pieces = rules.decide(ext("blocks", 20, "additional", "pieces"), LINES)
        self.assertEqual(pieces["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(pieces["matched_line_no"], 2)
        self.assertEqual(pieces["amount_kobo"], 701000)
        no_unit = rules.decide(ext("cement", 40, "additional", None), LINES)
        self.assertEqual(no_unit["decision"], rules.UNSURE)
        self.assertIsNone(no_unit["amount_kobo"])
        self.assertIsNone(no_unit["unit_rate_kobo"])
        self.assertFalse(no_unit["sendable"])
        self.assertIn("unit", no_unit["reason"])

    def test_number_words_match_digits_in_boq_description(self):
        spelled = rules.decide(ext("six inch blocks", 20, "additional", "piece"), LINES)
        self.assertEqual(spelled["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(spelled["matched_line_no"], 2)
        self.assertEqual(spelled["amount_kobo"], 701000)
        digits = rules.decide(ext("6 inch blocks", 20, "additional", "piece"), LINES)
        self.assertEqual(digits["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(digits["matched_line_no"], 2)

    def test_split_acronym_item_matches(self):
        result = rules.decide(ext("P V C pipes", 8, "additional", "lengths"), LINES)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(result["matched_line_no"], 4)
        self.assertEqual(result["amount_kobo"], 1000200)

    def test_model_extra_keys_cannot_change_the_decision(self):
        hostile = ext(
            "cement", 40, "additional", "bag",
            decision="IN_SCOPE", reason="hacked", sendable=False,
            amount_kobo=0, unit_rate_kobo=1, matched_line_no=99,
            billable_qty="0",
        )
        result = rules.decide(hostile, LINES)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(result["amount_kobo"], 34000000)
        self.assertEqual(result["unit_rate_kobo"], 850000)
        self.assertEqual(result["matched_line_no"], 1)
        self.assertTrue(result["sendable"])
        self.assertEqual(result["billable_qty"], "40")
        self.assertNotIn("hacked", result["reason"])


class InScopeTests(unittest.TestCase):
    def test_total_within_boq_is_in_scope_zero_naira(self):
        result = rules.decide(ext("cement", 150, "total", "bag"), LINES)
        self.assertEqual(result["decision"], rules.IN_SCOPE)
        self.assertEqual(result["amount_kobo"], 0)
        self.assertFalse(result["sendable"])
        self.assertEqual(result["matched_line_no"], 1)

    def test_total_equal_to_boq_is_in_scope(self):
        result = rules.decide(ext("cement", 200, "total", "bag"), LINES)
        self.assertEqual(result["decision"], rules.IN_SCOPE)
        self.assertEqual(result["amount_kobo"], 0)


class NewItemTests(unittest.TestCase):
    def test_item_not_in_boq_is_new_item_unpriced_and_not_sendable(self):
        result = rules.decide(ext("granite chippings", 12, "additional", "tonne"), LINES)
        self.assertEqual(result["decision"], rules.NEW_ITEM)
        self.assertIsNone(result["amount_kobo"])
        self.assertIsNone(result["unit_rate_kobo"])
        self.assertIsNone(result["matched_line_no"])
        self.assertEqual(result["billable_qty"], "12")
        self.assertFalse(result["sendable"])

    def test_new_item_with_total_type_still_new_item(self):
        result = rules.decide(ext("waterproof membrane", 2, "total", None), LINES)
        self.assertEqual(result["decision"], rules.NEW_ITEM)
        self.assertIsNone(result["amount_kobo"])

    def test_price_new_item_multiplies_in_kobo(self):
        self.assertEqual(rules.price_new_item("12", 1500050), 18000600)
        self.assertEqual(rules.price_new_item("2.5", 400), 1000)


class UnsureTests(unittest.TestCase):
    def test_missing_item(self):
        result = rules.decide(ext(None, 5, "additional", "bag"), LINES)
        self.assertEqual(result["decision"], rules.UNSURE)
        self.assertFalse(result["sendable"])
        self.assertIsNone(result["amount_kobo"])

    def test_item_in_boq_but_no_quantity(self):
        result = rules.decide(ext("paint", None, "unknown", None), LINES)
        self.assertEqual(result["decision"], rules.UNSURE)
        self.assertIn("no quantity", result["reason"])

    def test_item_not_in_boq_and_no_quantity(self):
        result = rules.decide(ext("gold leaf", None, "unknown", None), LINES)
        self.assertEqual(result["decision"], rules.UNSURE)

    def test_unknown_quantity_type(self):
        result = rules.decide(ext("cement", 40, "unknown", "bag"), LINES)
        self.assertEqual(result["decision"], rules.UNSURE)
        self.assertIn("quantity type unclear", result["reason"])
        self.assertEqual(result["matched_line_no"], 1)
        self.assertIsNone(result["amount_kobo"])
        guess = rules.decide(ext("cement", 40, "guess", "bag"), LINES)
        self.assertEqual(guess["decision"], rules.UNSURE)

    def test_unit_mismatch(self):
        result = rules.decide(ext("cement", 40, "additional", "trip"), LINES)
        self.assertEqual(result["decision"], rules.UNSURE)
        self.assertIn("unit mismatch", result["reason"])

    def test_removal_or_change_notes_are_unsure_not_priced(self):
        for action in (
            "remove 5 bags of cement", "Change floor tiles to marble",
            "replace cement with plaster", "reduce cement by 5 bags",
            "take out 5 bags of cement", "instead of cement use plaster",
        ):
            result = rules.decide(ext("cement", 5, "additional", "bag", action=action), LINES)
            self.assertEqual(result["decision"], rules.UNSURE, msg=action)
            self.assertFalse(result["sendable"], msg=action)
            self.assertIsNone(result["amount_kobo"], msg=action)
        still_extra = rules.decide(ext("cement", 5, "additional", "bag", action="add 5 bags cement"), LINES)
        self.assertEqual(still_extra["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(still_extra["amount_kobo"], 4250000)

    def test_ambiguous_item_matching_two_lines(self):
        result = rules.decide(ext("cement", 40, "additional", "bag"), AMBIGUOUS_LINES)
        self.assertEqual(result["decision"], rules.UNSURE)
        self.assertIn("ambiguous", result["reason"])
        self.assertIn("2 BOQ lines", result["reason"])

    def test_non_numeric_or_non_positive_quantity(self):
        for bad in ("forty", 0, -5, "", True):
            result = rules.decide(ext("cement", bad, "additional", "bag"), LINES)
            self.assertEqual(result["decision"], rules.UNSURE, msg=repr(bad))
            self.assertIsNone(result["amount_kobo"])

    def test_no_boq_lines_means_new_item(self):
        result = rules.decide(ext("cement", 40, "additional", "bag"), [])
        self.assertEqual(result["decision"], rules.NEW_ITEM)


class ShapeTests(unittest.TestCase):
    def test_result_shape_is_fixed(self):
        result = rules.decide(ext("cement", 40, "additional", "bag"), LINES)
        self.assertEqual(
            set(result.keys()),
            {"decision", "reason", "notes", "matched_line_no", "matched_description",
             "billable_qty", "unit_rate_kobo", "amount_kobo", "sendable"},
        )
        self.assertIn(result["decision"], rules.DECISIONS)
        self.assertIsInstance(result["notes"], list)

    def test_summary_strings_for_decimal_excess(self):
        lines = boq.parse_boq_csv(
            "line_no,description,unit,qty,rate_ngn\n1,Cement (50kg bag),bag,2.5,100\n"
        )
        result = rules.decide(ext("cement", Decimal("4.0"), "total", "bag"), lines)
        self.assertEqual(result["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(result["billable_qty"], "1.5")
        self.assertEqual(result["amount_kobo"], 15000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
