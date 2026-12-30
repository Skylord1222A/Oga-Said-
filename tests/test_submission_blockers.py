"""Regression tests for the final submission blockers.

1. Spoken removal phrases ("We no go use ...", "Cut ... from ...",
   "don finish, abeg no charge am") must go to UNSURE with no amount and not
   be sendable, while "add five bags" and "fifteen extra boxes" still price.
2. A quantity far above the BOQ line (10 million bags) must be UNSURE with no
   amount and a warning, not a huge priced bill.
"""
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from tests.test_core_web import CEMENT_40, CEMENT_TRANSCRIPT, HAVE_WEB  # noqa: F401
except ImportError:  # unittest discover -s tests
    from test_core_web import CEMENT_40, CEMENT_TRANSCRIPT, HAVE_WEB  # noqa: F401

try:
    from tests.test_feedback_web import FeedbackWebTestCase
except ImportError:  # unittest discover -s tests
    from test_feedback_web import FeedbackWebTestCase

import boq  # noqa: E402
import rules  # noqa: E402


def _lines():
    return boq.parse_boq_csv(
        "line_no,description,unit,qty,rate_ngn\n"
        "1,Cement (50kg bag),bag,200,8500\n"
        "2,6 inch blocks,piece,500,350.50\n"
        "3,Sharp sand,trip,10,25000\n"
        "4,Floor tiles,box,50,18000\n"
    )


def _ext(**overrides):
    data = {
        "action": "add cement",
        "item": "cement",
        "quantity": 5,
        "quantity_type": "additional",
        "unit": "bags",
    }
    data.update(overrides)
    return data


REMOVAL_TRANSCRIPTS = (
    "We no go use the five bags again",
    "Cut five bags from the cement",
    "Five bags of cement don finish, abeg no charge am",
)


class RemovalPhraseRuleTests(unittest.TestCase):
    def assert_removal_unsure(self, d, label):
        self.assertEqual(d["decision"], rules.UNSURE, label)
        self.assertFalse(d["sendable"], label)
        self.assertIsNone(d["amount_kobo"], label)
        self.assertIsNone(d["unit_rate_kobo"], label)
        self.assertIsNone(d["billable_qty"], label)
        self.assertIn("remove, return or change work", d["reason"], label)
        self.assertIn("deduction", d["reason"], label)

    def test_removal_phrases_in_transcript_override_add_action(self):
        for transcript in REMOVAL_TRANSCRIPTS:
            d = rules.decide(_ext(), _lines(), transcript=transcript)
            self.assert_removal_unsure(d, transcript)
            self.assertIn("in the transcript", d["reason"], transcript)

    def test_removal_wording_in_action_is_also_unsure(self):
        actions = (
            "no go use the five bags again",
            "cut five bags from the cement",
            "no charge for the cement",
        )
        for action in actions:
            d = rules.decide(_ext(action=action), _lines(), transcript=CEMENT_TRANSCRIPT)
            self.assert_removal_unsure(d, action)
            self.assertIn("in the action", d["reason"], action)

    def test_positive_controls_still_price(self):
        add_five = rules.decide(
            _ext(action="add cement", quantity=5),
            _lines(),
            transcript="Add five bags of cement for the slab.",
        )
        self.assertEqual(add_five["decision"], rules.MORE_OF_ITEM)
        self.assertTrue(add_five["sendable"])
        self.assertEqual(add_five["amount_kobo"], 5 * 850000)

        we_go_use = rules.decide(
            _ext(action="add cement", quantity=5),
            _lines(),
            transcript="We go use five bags of cement for the decking.",
        )
        self.assertEqual(we_go_use["decision"], rules.MORE_OF_ITEM)
        self.assertTrue(we_go_use["sendable"])
        self.assertEqual(we_go_use["amount_kobo"], 5 * 850000)

        fifteen_boxes = rules.decide(
            _ext(action="add floor tiles", item="floor tiles", quantity=15, unit="boxes"),
            _lines(),
            transcript="Client wants fifteen extra boxes of floor tiles for the living room.",
        )
        self.assertEqual(fifteen_boxes["decision"], rules.MORE_OF_ITEM)
        self.assertTrue(fifteen_boxes["sendable"])
        self.assertEqual(fifteen_boxes["amount_kobo"], 15 * 1800000)


class LargeQuantityRuleTests(unittest.TestCase):
    def assert_large_unsure(self, d, label):
        self.assertEqual(d["decision"], rules.UNSURE, label)
        self.assertFalse(d["sendable"], label)
        self.assertIsNone(d["amount_kobo"], label)
        self.assertIsNone(d["unit_rate_kobo"], label)
        self.assertIsNone(d["billable_qty"], label)
        self.assertIn("unusually large", d["reason"], label)
        self.assertTrue(any("Unusually large quantity" in n for n in d["notes"]), label)

    def test_ten_million_additional_quantity_is_unsure(self):
        for raw in (10000000, "10000000", "10,000,000"):
            d = rules.decide(_ext(quantity=raw), _lines(), transcript="add ten million bags of cement")
            self.assert_large_unsure(d, repr(raw))
            self.assertEqual(d["matched_line_no"], 1, repr(raw))

    def test_ten_million_total_quantity_is_unsure(self):
        d = rules.decide(
            _ext(quantity=10000000, quantity_type="total"), _lines(), transcript="total is ten million bags"
        )
        self.assert_large_unsure(d, "total")
        self.assertIn("the covered quantity", d["reason"])

    def test_large_quantity_boundary_and_normal_totals_still_price(self):
        within = rules.decide(_ext(quantity=4000), _lines(), transcript="add four thousand bags")
        self.assertEqual(within["decision"], rules.MORE_OF_ITEM)
        self.assertTrue(within["sendable"])
        self.assertEqual(within["amount_kobo"], 4000 * 850000)

        over = rules.decide(_ext(quantity=4001), _lines(), transcript="add four thousand and one bags")
        self.assert_large_unsure(over, "4001")

        total_within = rules.decide(
            _ext(quantity=200, quantity_type="total"), _lines(), transcript="total is two hundred bags"
        )
        self.assertEqual(total_within["decision"], rules.IN_SCOPE)
        self.assertEqual(total_within["amount_kobo"], 0)

        total_excess = rules.decide(
            _ext(quantity=400, quantity_type="total"), _lines(), transcript="total is four hundred bags"
        )
        self.assertEqual(total_excess["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(total_excess["amount_kobo"], 200 * 850000)


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class SubmissionBlockerWebTests(FeedbackWebTestCase):
    def test_removal_phrase_card_is_unsure_unpriced_and_send_refused(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Removal Phrase Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        rid, card = self.make_card(
            pid, b"blocker-removal-1",
            "Five bags of cement don finish, abeg no charge am",
            dict(CEMENT_40, action="add cement"),
        )
        page = self.client.get(card)
        self.assertEqual(page.status, 200, page.text)
        self.assertIn("UNSURE", page.text)
        self.assertIn("in the transcript", page.text)
        self.assertIn("Not sendable", page.text)
        self.assertNotIn("NGN 340,000.00", page.text)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], rules.UNSURE)
        self.assertEqual(row["sendable"], 0)
        self.assertIsNone(row["amount_kobo"])
        sent = self.client.post_form(card + "/send", {})
        self.assertEqual(sent.status, 409, sent.text)
        self.assertIn("not sendable (UNSURE)", sent.text)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM approval_links")[0]["n"], 0)

    def test_ten_million_card_is_unsure_warning_and_send_refused(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Large Quantity Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        rid, card = self.make_card(
            pid, b"blocker-large-1",
            "Add ten million bags of cement for the slab",
            dict(CEMENT_40, quantity=10000000),
        )
        page = self.client.get(card)
        self.assertEqual(page.status, 200, page.text)
        self.assertIn("UNSURE", page.text)
        self.assertIn("unusually large", page.text)
        self.assertIn("Not sendable", page.text)
        self.assertNotIn("NGN 85,000,000,000.00", page.text)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], rules.UNSURE)
        self.assertEqual(row["sendable"], 0)
        self.assertIsNone(row["amount_kobo"])
        sent = self.client.post_form(card + "/send", {})
        self.assertEqual(sent.status, 409, sent.text)
        self.assertIn("not sendable (UNSURE)", sent.text)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM approval_links")[0]["n"], 0)


if __name__ == "__main__":
    unittest.main()
