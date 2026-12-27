"""Unit tests for money.py (integer kobo arithmetic). Offline."""
from decimal import Decimal
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import money  # noqa: E402


class NairaParseTests(unittest.TestCase):
    def test_plain_and_decimal_amounts(self):
        self.assertEqual(money.parse_naira_to_kobo("8500"), 850000)
        self.assertEqual(money.parse_naira_to_kobo("8,500.50"), 850050)
        self.assertEqual(money.parse_naira_to_kobo("0.05"), 5)
        self.assertEqual(money.parse_naira_to_kobo("0"), 0)
        self.assertEqual(money.parse_naira_to_kobo("1,234,567.89"), 123456789)
        self.assertEqual(money.parse_naira_to_kobo("12.3"), 1230)
        self.assertEqual(money.parse_naira_to_kobo(" 350.50 "), 35050)

    def test_rejects_bad_amounts(self):
        bad_values = ["", "abc", "-5", "1.234", "1,23", "1e3", "1 000", "5.", ".5", "1,0000",
                      "12,34.00", None, True, 12.5, "₦500"]
        for bad in bad_values:
            with self.assertRaises(money.MoneyError, msg=repr(bad)):
                money.parse_naira_to_kobo(bad)


class FormatKoboTests(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(money.format_kobo(0), "NGN 0.00")
        self.assertEqual(money.format_kobo(850000), "NGN 8,500.00")
        self.assertEqual(money.format_kobo(34000000), "NGN 340,000.00")
        self.assertEqual(money.format_kobo(123456789), "NGN 1,234,567.89")
        self.assertEqual(money.format_kobo(5), "NGN 0.05")
        self.assertEqual(money.format_kobo(-250), "-NGN 2.50")

    def test_rejects_non_integer(self):
        for bad in (1.5, "100", None, True):
            with self.assertRaises(money.MoneyError, msg=repr(bad)):
                money.format_kobo(bad)


class QuantityTests(unittest.TestCase):
    def test_parse_qty(self):
        self.assertEqual(money.parse_qty("40"), Decimal("40"))
        self.assertEqual(money.parse_qty("12.5"), Decimal("12.5"))
        self.assertEqual(money.parse_qty("1,200"), Decimal("1200"))
        self.assertEqual(money.parse_qty(40), Decimal("40"))
        self.assertEqual(money.parse_qty(2.5), Decimal("2.5"))
        self.assertEqual(money.parse_qty(Decimal("3.25")), Decimal("3.25"))

    def test_parse_qty_rejects(self):
        for bad in ("0", "-3", "abc", "forty", "", None, True, "6 inch", "0.0", "1e3"):
            with self.assertRaises(money.MoneyError, msg=repr(bad)):
                money.parse_qty(bad)

    def test_qty_text_strips_trailing_zeros(self):
        self.assertEqual(money.qty_text(Decimal("40.00")), "40")
        self.assertEqual(money.qty_text(Decimal("12.50")), "12.5")
        self.assertEqual(money.qty_text(Decimal("0.5")), "0.5")

    def test_qty_times_rate_rounds_half_up(self):
        self.assertEqual(money.qty_times_rate_kobo(Decimal("40"), 850000), 34000000)
        self.assertEqual(money.qty_times_rate_kobo(Decimal("2.5"), 333), 833)  # 832.5 -> 833
        self.assertEqual(money.qty_times_rate_kobo(Decimal("0.5"), 1), 1)
        self.assertEqual(money.qty_times_rate_kobo(Decimal("2.5"), 1), 3)  # half-up, not banker's
        self.assertEqual(money.qty_times_rate_kobo(Decimal("3"), 0), 0)
        self.assertIsInstance(money.qty_times_rate_kobo(Decimal("40"), 850000), int)

    def test_qty_times_rate_rejects_bad_rate(self):
        for bad in (1.5, "850000", None, True, -1):
            with self.assertRaises(money.MoneyError, msg=repr(bad)):
                money.qty_times_rate_kobo(Decimal("40"), bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
