"""Unit tests for the kill-test comparison logic (compare.py). Pure, offline."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from compare import (  # noqa: E402
    compare_case,
    item_matches,
    normalize_quantity,
    normalize_text,
    quantity_matches,
)


class NormalizeTextTests(unittest.TestCase):
    def test_lowercase_and_punctuation(self):
        self.assertEqual(normalize_text("Roofing-Sheets!"), ["roofing", "sheet"])

    def test_plurals(self):
        self.assertEqual(normalize_text("bags of cement"), ["bag", "of", "cement"])
        self.assertEqual(normalize_text("boxes"), ["box"])
        self.assertEqual(normalize_text("tiles"), ["tile"])

    def test_words_ending_in_s_are_not_mangled(self):
        self.assertEqual(normalize_text("glass cross bus"), ["glass", "cross", "bus"])

    def test_split_acronym_joined(self):
        self.assertEqual(normalize_text("P V C pipe"), ["pvc", "pipe"])

    def test_none_and_blank(self):
        self.assertEqual(normalize_text(None), [])
        self.assertEqual(normalize_text("   "), [])


class ItemMatchTests(unittest.TestCase):
    def test_exact(self):
        self.assertTrue(item_matches("cement", "cement"))

    def test_case_and_punctuation_insensitive(self):
        self.assertTrue(item_matches("Roofing Sheets", "roofing-sheets."))

    def test_plural_expected_singular_got(self):
        self.assertTrue(item_matches("blocks", "block"))

    def test_singular_expected_plural_got(self):
        self.assertTrue(item_matches("tile", "tiles"))

    def test_boxes_singularised(self):
        self.assertTrue(item_matches("boxes", "box"))

    def test_got_has_extra_words(self):
        self.assertTrue(item_matches("cement", "bags of cement"))

    def test_got_more_specific_than_expected(self):
        self.assertTrue(item_matches("tiles", "floor tiles"))
        self.assertTrue(item_matches("blocks", "6 inch blocks"))

    def test_split_acronym_matches_joined(self):
        self.assertTrue(item_matches("PVC pipe", "P V C pipe"))

    def test_wrong_item_fails(self):
        self.assertFalse(item_matches("cement", "sand"))

    def test_got_drops_grade_fails(self):
        self.assertFalse(item_matches("sharp sand", "sand"))

    def test_missing_got_fails(self):
        self.assertFalse(item_matches("cement", None))
        self.assertFalse(item_matches("cement", ""))

    def test_expected_none_matches_only_none(self):
        self.assertTrue(item_matches(None, None))
        self.assertTrue(item_matches("", None))
        self.assertFalse(item_matches(None, "cement"))


class QuantityMatchTests(unittest.TestCase):
    def test_equal_numbers(self):
        self.assertTrue(quantity_matches("40", 40))
        self.assertTrue(quantity_matches("40", 40.0))
        self.assertTrue(quantity_matches(40, "40"))
        self.assertTrue(quantity_matches("40", "40.0"))

    def test_thousands_separator(self):
        self.assertTrue(quantity_matches("1,200", 1200))

    def test_null_and_blank_are_the_same(self):
        self.assertTrue(quantity_matches("", None))
        self.assertTrue(quantity_matches(None, None))
        self.assertTrue(quantity_matches("", "null"))

    def test_null_is_not_zero(self):
        self.assertFalse(quantity_matches("", 0))
        self.assertFalse(quantity_matches(0, None))

    def test_wrong_numbers(self):
        self.assertFalse(quantity_matches(40, 41))
        self.assertFalse(quantity_matches(40, 40.5))

    def test_number_word_does_not_match_number(self):
        self.assertFalse(quantity_matches(40, "forty"))
        self.assertEqual(normalize_quantity("forty"), "forty")

    def test_number_with_unit_text_does_not_match(self):
        self.assertFalse(quantity_matches(40, "40 bags"))

    def test_bool_never_matches(self):
        self.assertFalse(quantity_matches(None, True))
        self.assertFalse(quantity_matches(1, True))


class CompareCaseTests(unittest.TestCase):
    def test_pass_needs_both_right(self):
        verdict = compare_case("cement", "40", "cement", 40)
        self.assertTrue(verdict["passed"])
        self.assertEqual(verdict["failed_on"], [])

    def test_item_right_quantity_wrong(self):
        verdict = compare_case("cement", "40", "cement", 45)
        self.assertFalse(verdict["passed"])
        self.assertEqual(verdict["failed_on"], ["quantity"])

    def test_item_wrong_quantity_right(self):
        verdict = compare_case("cement", "40", "sand", 40)
        self.assertFalse(verdict["passed"])
        self.assertEqual(verdict["failed_on"], ["item"])

    def test_both_wrong(self):
        verdict = compare_case("cement", "40", "sand", None)
        self.assertFalse(verdict["passed"])
        self.assertEqual(verdict["failed_on"], ["item", "quantity"])

    def test_nothing_said_matches_nothing_extracted(self):
        verdict = compare_case("", "", None, None)
        self.assertTrue(verdict["passed"])

    def test_nothing_said_but_model_invented_item_fails(self):
        verdict = compare_case("", "", "cement", None)
        self.assertFalse(verdict["passed"])
        self.assertEqual(verdict["failed_on"], ["item"])

    def test_nothing_said_but_model_invented_quantity_fails(self):
        verdict = compare_case("paint", "", "paint", 5)
        self.assertFalse(verdict["passed"])
        self.assertEqual(verdict["failed_on"], ["quantity"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
