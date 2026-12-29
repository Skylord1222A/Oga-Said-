"""Offline tests for the pre-submission fixes (items 1-9).

Covers: cumulative approved-extras ledger (no double billing), box/6 inch
matching, unit aliases, removal/Pidgin wording, builder transcript edit and
BOQ-line pick from the top-3, public Try demo (limits, no storage), client
name on the approval page, hidden transcript/reason, audio playback, resend
link, retry Box upload, login rate limit and upload size limits.

All Deepgram/Gemini/Box/Pinecone calls are replaced by in-memory fakes; no
live API call is made.
"""
from datetime import timedelta
from decimal import Decimal
import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from tests.test_core_web import (  # noqa: F401
        BOQ_CSV, CEMENT_40, CEMENT_TRANSCRIPT, HAVE_WEB, PASSCODE, TOKEN_RE,
        Client, CoreWebTestCase,
    )
except ImportError:  # unittest discover -s tests
    from test_core_web import (  # noqa: F401
        BOQ_CSV, CEMENT_40, CEMENT_TRANSCRIPT, HAVE_WEB, PASSCODE, TOKEN_RE,
        Client, CoreWebTestCase,
    )

try:
    from tests.test_feedback_web import FeedbackWebTestCase
except ImportError:  # unittest discover -s tests
    from test_feedback_web import FeedbackWebTestCase

import compare  # noqa: E402
import gateway  # noqa: E402
import rules  # noqa: E402
import store  # noqa: E402

SOCKET_BOQ = (
    "line_no,description,unit,qty,rate_ngn\n"
    "1,Socket outlet,piece,8,5000\n"
    "2,Six inch sandcrete blocks,piece,500,350.50\n"
    "3,Floor tiles 600x600,box,50,18000\n"
    "4,Cement (50kg bag),bag,200,8500\n"
)
SOCKET_ORIGINAL_TOTAL = "NGN 2,815,250.00"

PICK_BOQ = (
    "line_no,description,unit,qty,rate_ngn\n"
    "1,Wall tiles 300x300,box,20,12000\n"
    "2,Floor tiles 600x600,box,50,18000\n"
    "3,Cement (50kg bag),bag,200,8500\n"
    "4,Sharp sand,trip,10,25000\n"
    "5,P V C pipe,length,20,1250.25\n"
)


def make_extraction(item, quantity, quantity_type, unit, action=None, location=None, who_asked=None):
    return {
        "action": action,
        "item": item,
        "quantity": quantity,
        "quantity_type": quantity_type,
        "unit": unit,
        "location": location,
        "who_asked": who_asked,
    }


def _line(line_no, description, unit, qty, rate_ngn):
    rate_kobo = int(Decimal(str(rate_ngn)) * 100)
    qty_dec = Decimal(str(qty))
    return {
        "line_no": line_no, "description": description, "unit": unit,
        "qty": qty_dec, "rate_kobo": rate_kobo, "amount_kobo": int(qty_dec * rate_kobo),
    }


class RuleFixUnitTests(unittest.TestCase):
    """Pure rules/compare checks: no web stack needed."""

    def setUp(self):
        self.lines = [
            _line(1, "Socket outlet", "piece", 8, 5000),
            _line(2, "Six inch sandcrete blocks", "piece", 500, "350.50"),
            _line(3, "Floor tiles 600x600", "box", 50, 18000),
            _line(4, "Cement (50kg bag)", "bag", 200, 8500),
        ]

    # 2. matching ----------------------------------------------------------

    def test_box_floor_tile_matches_floor_tiles_600x600(self):
        d = rules.decide(make_extraction("box floor tile", 10, "additional", "boxes", "add floor tiles"), self.lines)
        self.assertEqual(d["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(d["matched_line_no"], 3)
        self.assertEqual(d["matched_description"], "Floor tiles 600x600")
        self.assertEqual(d["amount_kobo"], 18000000)

    def test_6_inch_blocks_matches_six_inch_sandcrete_blocks(self):
        for item in ("6 inch blocks", "six inch blocks", "6 inch block"):
            d = rules.decide(make_extraction(item, 100, "additional", "piece", "add blocks"), self.lines)
            self.assertEqual(d["decision"], rules.MORE_OF_ITEM, item)
            self.assertEqual(d["matched_line_no"], 2, item)
            self.assertEqual(d["matched_description"], "Six inch sandcrete blocks", item)
            self.assertEqual(d["amount_kobo"], 3505000, item)

    def test_weak_or_wrong_matches_do_not_match(self):
        pairs = [
            ("sharp sand", "Sand"),
            ("plaster sand", "Sharp sand"),
            ("6 inch blocks", "Blocks"),
            ("50kg cement", "Cement"),
            ("wall tiles", "Floor tiles"),
            ("aluminium sheets", "Roofing sheets"),
            ("galvanised pipe", "PVC pipe"),
            ("red bricks", "6 inch blocks"),
            ("ceiling tiles", "Floor tiles"),
            ("river sand", "Sharp sand"),
        ]
        for item, desc in pairs:
            self.assertFalse(compare.item_matches(item, desc), (item, desc))

    # 4. units -------------------------------------------------------------

    def test_countable_unit_aliases_accepted_for_piece_items(self):
        for unit in ("pieces", "piece", "pcs", "pc", "nos", "no", "num", "number",
                     "numbers", "nr", "each", "ea", "unit", "units", "No", "NUMBER"):
            d = rules.decide(
                make_extraction("6 inch blocks", 10, "additional", unit, "add blocks"), self.lines
            )
            self.assertEqual(d["decision"], rules.MORE_OF_ITEM, unit)
            self.assertEqual(d["amount_kobo"], 10 * 35050, unit)

    def test_true_unit_mismatch_stays_unsure(self):
        for unit in ("bag", "trip", "box", "kg", "length"):
            d = rules.decide(
                make_extraction("6 inch blocks", 10, "additional", unit, "add blocks"), self.lines
            )
            self.assertEqual(d["decision"], rules.UNSURE, unit)
            self.assertIn("unit mismatch", d["reason"], unit)
            self.assertIsNone(d["amount_kobo"], unit)
        for unit in ("trip", "box", "kg", "length", "piece"):
            d = rules.decide(
                make_extraction("cement", 10, "additional", unit, "add cement"), self.lines
            )
            self.assertEqual(d["decision"], rules.UNSURE, unit)
            self.assertIn("unit mismatch", d["reason"], unit)
            self.assertIsNone(d["amount_kobo"], unit)

    # 3. removal / Pidgin --------------------------------------------------

    def test_action_removal_wording_is_unsure_and_never_priced(self):
        for action in ("remove 5 bags of cement", "comot 5 bags", "do not add cement",
                       "don't add cement", "reduce 5 bags", "cancel the 5 bags",
                       "stop adding cement", "send back 5 bags", "take back 5 bags",
                       "return 5 bags of cement", "minus 5 bags", "never add cement"):
            d = rules.decide(
                make_extraction("cement", 5, "additional", "bags", action),
                self.lines, transcript="We need five bags of cement for the wall.",
            )
            self.assertEqual(d["decision"], rules.UNSURE, action)
            self.assertIn("remove, return or change", d["reason"], action)
            self.assertIn("in the action", d["reason"], action)
            self.assertIsNone(d["amount_kobo"], action)
            self.assertIsNone(d["unit_rate_kobo"], action)
            self.assertFalse(d["sendable"], action)

    def test_transcript_removal_wording_is_unsure_when_action_is_neutral(self):
        transcripts = [
            "We no need cement again, comot 5",
            "Return 5 bags of cement to the store",
            "return the 5 bags",
            "Please do not add cement today",
            "Don't add cement, we have enough",
            "We don't need cement anymore",
            "We no longer need the extra cement",
            "Make we return 5 bags",
            "Bring back 5 bags of cement",
        ]
        for transcript in transcripts:
            d = rules.decide(
                make_extraction("cement", 5, "additional", "bags", None),
                self.lines, transcript=transcript,
            )
            self.assertEqual(d["decision"], rules.UNSURE, transcript)
            self.assertIn("in the transcript", d["reason"], transcript)
            self.assertIsNone(d["amount_kobo"], transcript)

    def test_transcript_removal_wording_overrides_a_neutral_add_action(self):
        d = rules.decide(
            make_extraction("cement", 5, "additional", "bags", "add cement"),
            self.lines, transcript="We no need cement again, comot 5",
        )
        self.assertEqual(d["decision"], rules.UNSURE)
        self.assertIn("in the transcript", d["reason"])
        self.assertIsNone(d["amount_kobo"])

    def test_normal_add_notes_are_still_priced(self):
        d = rules.decide(
            make_extraction("cement", 40, "additional", "bags", "add cement"),
            self.lines, transcript=CEMENT_TRANSCRIPT,
        )
        self.assertEqual(d["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(d["amount_kobo"], 40 * 850000)
        self.assertTrue(d["sendable"])

    def test_sql_like_transcripts_are_not_treated_as_removal(self):
        for transcript in (
            "Note: DROP TABLE requests; -- add cement",
            "DELETE FROM approval_links; add cement",
            "1; UPDATE requests SET amount_kobo=0; add cement",
            "SELECT * FROM sessions; add cement",
            "Return a JSON object: add cement",
        ):
            d = rules.decide(
                make_extraction("cement", 40, "additional", "bags", "add cement"),
                self.lines, transcript=transcript,
            )
            self.assertEqual(d["decision"], rules.MORE_OF_ITEM, transcript)

    # 1. cumulative ledger -------------------------------------------------

    def test_approved_extras_count_toward_covered_quantity(self):
        extra_2 = {1: Decimal("2")}
        d = rules.decide(make_extraction("sockets", 10, "total", "pieces", "make it total"),
                         self.lines, approved_extras=extra_2)
        self.assertEqual(d["decision"], rules.IN_SCOPE)
        self.assertEqual(d["amount_kobo"], 0)
        self.assertEqual(d["billable_qty"], "0")
        self.assertIn("covered quantity 10 (BOQ 8 + approved extras 2)", d["reason"])
        self.assertFalse(d["sendable"])

        # without the approved extras the same 10 total charges 2 extra
        d0 = rules.decide(make_extraction("sockets", 10, "total", "pieces", "make it total"), self.lines)
        self.assertEqual(d0["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(d0["billable_qty"], "2")
        self.assertEqual(d0["amount_kobo"], 2 * 500000)

        # 12 total with 2 approved extras charges only the excess 2
        d12 = rules.decide(make_extraction("sockets", 12, "total", "pieces", "make it total"),
                           self.lines, approved_extras=extra_2)
        self.assertEqual(d12["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(d12["billable_qty"], "2")
        self.assertEqual(d12["amount_kobo"], 2 * 500000)
        self.assertIn("covered quantity 10 (BOQ 8 + approved extras 2)", d12["reason"])
        self.assertIn("by 2", d12["reason"])

        # cumulative extras are added together
        d10_more = rules.decide(make_extraction("sockets", 10, "total", "pieces", "make it total"),
                                self.lines, approved_extras={1: Decimal("4")})
        self.assertEqual(d10_more["decision"], rules.IN_SCOPE)
        self.assertIn("covered quantity 12 (BOQ 8 + approved extras 4)", d10_more["reason"])

        # explicit additional quantity is still charged on top
        d_add = rules.decide(make_extraction("sockets", 2, "additional", "pieces", "add sockets"),
                             self.lines, approved_extras=extra_2)
        self.assertEqual(d_add["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(d_add["amount_kobo"], 2 * 500000)

        # string keys and junk values are tolerated
        d_str = rules.decide(make_extraction("sockets", 10, "total", "pieces", "make it total"),
                             self.lines, approved_extras={"1": "2"})
        self.assertEqual(d_str["decision"], rules.IN_SCOPE)
        d_bad = rules.decide(make_extraction("sockets", 10, "total", "pieces", "make it total"),
                             self.lines, approved_extras={1: "junk"})
        self.assertEqual(d_bad["decision"], rules.MORE_OF_ITEM)
        d_neg = rules.decide(make_extraction("sockets", 10, "total", "pieces", "make it total"),
                             self.lines, approved_extras={1: Decimal("-3")})
        self.assertEqual(d_neg["decision"], rules.MORE_OF_ITEM)

    def test_removal_wording_beats_forced_line(self):
        d = rules.decide(make_extraction("cement", 5, "additional", "bag", "comot 5 bags"),
                         self.lines, forced_line=self.lines[3])
        self.assertEqual(d["decision"], rules.UNSURE)
        self.assertIsNone(d["amount_kobo"])

    def test_forced_line_skips_item_matching(self):
        d = rules.decide(make_extraction("mystery item", 10, "additional", "box", "add tiles"),
                         self.lines, forced_line=self.lines[2])
        self.assertEqual(d["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(d["matched_line_no"], 3)
        self.assertEqual(d["amount_kobo"], 18000000)


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class SubmissionFixWebTests(FeedbackWebTestCase):
    def setup_sockets(self, name="Ledger Site"):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project(name)
        self.assertEqual(self.import_boq(pid, SOCKET_BOQ).status, 303)
        return pid

    def row(self, rid):
        return self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]

    # 1. double billing ----------------------------------------------------

    def test_double_billing_cumulative_ledger_end_to_end(self):
        pid = self.setup_sockets()

        rid1, card1 = self.make_card(
            pid, b"led-1", "Add two extra sockets for the parlour.",
            make_extraction("sockets", 2, "additional", "pieces", "add sockets", "parlour"),
        )
        page1 = self.client.get(card1)
        self.assertIn("MORE_OF_ITEM", page1.text)
        self.assertIn("NGN 10,000.00", page1.text)
        token1, _sent1 = self.send_card(card1)
        _c1, resp1 = self.approve_token(token1, "approved", "Ada Client")
        self.assertIn("Name supplied by link holder: Ada Client", resp1.text)
        self.assertEqual(self.evidence.calls[-1]["decision"]["client_name"], "Ada Client")
        self.assertEqual(self.evidence.calls[-1]["request"]["amount_kobo"], 1000000)

        # "make it 10 total" after 8 contracted + 2 approved extras = covered, 0 charged
        rid2, card2 = self.make_card(
            pid, b"led-2", "Make it ten total sockets.",
            make_extraction("sockets", 10, "total", "pieces", "make it total"),
        )
        page2 = self.client.get(card2)
        self.assertIn("IN_SCOPE", page2.text)
        self.assertIn("covered quantity 10 (BOQ 8 + approved extras 2)", page2.text)
        self.assertIn("no extra cost", page2.text)
        self.assertIn("NGN 0.00", page2.text)
        self.assertIn("Not sendable: in scope", page2.text)
        row2 = self.row(rid2)
        self.assertEqual(row2["decision"], "IN_SCOPE")
        self.assertEqual(row2["amount_kobo"], 0)
        self.assertEqual(Decimal(str(row2["billable_qty"])), Decimal("0"))
        self.assertIsNone(row2["unit_rate_kobo"])
        self.assertEqual(row2["status"], "draft")
        self.assertEqual(row2["sendable"], 0)
        calls_before = len(self.evidence.calls)
        refused = self.client.post_form(card2 + "/send", {})
        self.assertEqual(refused.status, 409, refused.text)
        self.assertEqual(
            self.query("SELECT COUNT(*) AS n FROM approval_links WHERE request_id=?", (rid2,))[0]["n"], 0
        )
        self.assertEqual(len(self.evidence.calls), calls_before)

        # "make it 12 total" -> only the excess 2 beyond covered 10 is charged
        rid3, card3 = self.make_card(
            pid, b"led-3", "Make it twelve total sockets.",
            make_extraction("sockets", 12, "total", "pieces", "make it total"),
        )
        page3 = self.client.get(card3)
        self.assertIn("MORE_OF_ITEM", page3.text)
        self.assertIn("exceeds covered quantity 10 (BOQ 8 + approved extras 2) on line 1 by 2", page3.text)
        self.assertIn("NGN 10,000.00", page3.text)
        row3 = self.row(rid3)
        self.assertEqual(row3["amount_kobo"], 1000000)
        self.assertEqual(row3["billable_qty"], "2")
        token3, _sent3 = self.send_card(card3)
        self.approve_token(token3, "approved", "Ada Client")

        # now 2 + 2 = 4 approved extras cover 12; "10 total" is still in scope and 0
        rid4, card4 = self.make_card(
            pid, b"led-4", "Make it ten total sockets.",
            make_extraction("sockets", 10, "total", "pieces", "make it total"),
        )
        page4 = self.client.get(card4)
        self.assertIn("IN_SCOPE", page4.text)
        self.assertIn("covered quantity 12 (BOQ 8 + approved extras 4)", page4.text)
        row4 = self.row(rid4)
        self.assertEqual(row4["amount_kobo"], 0)

        # dashboard: Original BOQ + Approved Extras = New Contract Sum
        project_page = self.client.get("/builder/projects/%s" % pid)
        self.assertIn("<th>Original BOQ</th><td class='amount'>%s</td>" % SOCKET_ORIGINAL_TOTAL, project_page.text)
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 20,000.00</td>", project_page.text)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 2,835,250.00</td>", project_page.text)

    def test_rejected_or_pending_extras_do_not_cover_totals(self):
        pid = self.setup_sockets()
        rid1, card1 = self.make_card(
            pid, b"ledr-1", "Add two extra sockets.",
            make_extraction("sockets", 2, "additional", "pieces", "add sockets"),
        )
        token1, _ = self.send_card(card1)
        self.approve_token(token1, "rejected", "Ada Client")

        # a sent but undecided extra also does not count yet
        _rid2, card2 = self.make_card(
            pid, b"ledr-2", "Add two extra sockets.",
            make_extraction("sockets", 2, "additional", "pieces", "add sockets"),
        )
        self.send_card(card2)

        rid3, card3 = self.make_card(
            pid, b"ledr-3", "Make it ten total sockets.",
            make_extraction("sockets", 10, "total", "pieces", "make it total"),
        )
        page3 = self.client.get(card3)
        self.assertIn("MORE_OF_ITEM", page3.text)
        self.assertIn("exceeds contracted BOQ quantity 8 on line 1 by 2", page3.text)
        self.assertIn("NGN 10,000.00", page3.text)
        row3 = self.row(rid3)
        self.assertEqual(row3["amount_kobo"], 1000000)
        self.assertEqual(row3["billable_qty"], "2")

    def test_cumulative_ledger_is_per_project(self):
        pid_a = self.setup_sockets("Ledger Site A")
        pid_b = self.create_project("Ledger Site B")
        self.assertEqual(self.import_boq(pid_b, SOCKET_BOQ).status, 303)

        _rid_a, card_a = self.make_card(
            pid_a, b"ledp-a", "Add two extra sockets.",
            make_extraction("sockets", 2, "additional", "pieces", "add sockets"),
        )
        token_a, _ = self.send_card(card_a)
        self.approve_token(token_a, "approved", "Ada Client")

        rid_b, card_b = self.make_card(
            pid_b, b"ledp-b", "Make it ten total sockets.",
            make_extraction("sockets", 10, "total", "pieces", "make it total"),
        )
        page_b = self.client.get(card_b)
        self.assertIn("MORE_OF_ITEM", page_b.text)
        self.assertIn("exceeds contracted BOQ quantity 8 on line 1 by 2", page_b.text)
        self.assertEqual(self.row(rid_b)["amount_kobo"], 1000000)

    # 2 + 4. matching and units in the web flow ----------------------------

    def test_matching_and_unit_aliases_in_web_flow(self):
        pid = self.setup_sockets()

        rid1, card1 = self.make_card(
            pid, b"match-1", "Add ten boxes of floor tiles.",
            make_extraction("box floor tile", 10, "additional", "boxes", "add floor tiles"),
        )
        row1 = self.row(rid1)
        self.assertEqual(row1["decision"], "MORE_OF_ITEM")
        self.assertEqual(row1["matched_line_no"], 3)
        self.assertEqual(row1["matched_description"], "Floor tiles 600x600")
        self.assertEqual(row1["amount_kobo"], 18000000)
        self.assertIn("NGN 180,000.00", self.client.get(card1).text)

        rid2, card2 = self.make_card(
            pid, b"match-2", "Add one hundred 6 inch blocks.",
            make_extraction("6 inch blocks", 100, "additional", "no", "add blocks"),
        )
        row2 = self.row(rid2)
        self.assertEqual(row2["decision"], "MORE_OF_ITEM")
        self.assertEqual(row2["matched_line_no"], 2)
        self.assertEqual(row2["matched_description"], "Six inch sandcrete blocks")
        self.assertEqual(row2["amount_kobo"], 3505000)
        self.assertIn("NGN 35,050.00", self.client.get(card2).text)

        for audio, unit in ((b"match-3", "number"), (b"match-4", "pieces"), (b"match-5", "Nos")):
            rid, _card = self.make_card(
                pid, audio, "Add one hundred 6 inch blocks.",
                make_extraction("6 inch blocks", 100, "additional", unit, "add blocks"),
            )
            row = self.row(rid)
            self.assertEqual(row["decision"], "MORE_OF_ITEM", unit)
            self.assertEqual(row["matched_line_no"], 2, unit)
            self.assertEqual(row["amount_kobo"], 3505000, unit)

        rid6, card6 = self.make_card(
            pid, b"match-6", "Add one hundred 6 inch blocks.",
            make_extraction("6 inch blocks", 100, "additional", "bag", "add blocks"),
        )
        row6 = self.row(rid6)
        self.assertEqual(row6["decision"], "UNSURE")
        self.assertIn("unit mismatch", row6["reason"])
        self.assertIsNone(row6["amount_kobo"])
        page6 = self.client.get(card6)
        self.assertIn("UNSURE", page6.text)
        self.assertIn("unit mismatch", page6.text)
        self.assertEqual(self.client.post_form(card6 + "/send", {}).status, 409)

    # 3. removal / Pidgin in the web flow ----------------------------------

    def test_removal_and_pidgin_notes_are_unsure_and_never_priced(self):
        pid = self.setup_sockets()
        cases = [
            (b"rem-1", "We no need cement again, comot 5",
             make_extraction("cement", 5, "additional", "bags"), "transcript"),
            (b"rem-2", "Return 5 bags of cement to the store",
             make_extraction("cement", 5, "additional", "bags"), "transcript"),
            (b"rem-3", "Please do not add cement today",
             make_extraction("cement", 5, "additional", "bags", "add cement"), "transcript"),
            (b"rem-4", "Don't add cement, we have enough",
             make_extraction("cement", 5, "additional", "bags"), "transcript"),
            (b"rem-5", "We need five bags of cement for the wall",
             make_extraction("cement", 5, "additional", "bags", "remove 5 bags"), "action"),
            (b"rem-6", "We need five bags of cement for the wall",
             make_extraction("cement", 5, "additional", "bags", "comot 5 bags"), "action"),
            (b"rem-7", "We need five bags of cement for the wall",
             make_extraction("cement", 5, "additional", "bags", "do not add cement"), "action"),
        ]
        for audio, transcript, extraction, source in cases:
            rid, card = self.make_card(pid, audio, transcript, extraction)
            row = self.row(rid)
            label = transcript + " / " + str(extraction["action"])
            self.assertEqual(row["decision"], "UNSURE", label)
            self.assertIn("remove, return or change", row["reason"], label)
            self.assertIn("in the %s" % source, row["reason"], label)
            self.assertIsNone(row["amount_kobo"], label)
            self.assertIsNone(row["unit_rate_kobo"], label)
            self.assertEqual(row["status"], "draft", label)
            self.assertEqual(row["sendable"], 0, label)
            page = self.client.get(card)
            self.assertIn("UNSURE", page.text, label)
            self.assertIn("Not sendable: unsure: clarify before pricing", page.text, label)
            self.assertIn("not priced", page.text, label)
            self.assertNotIn("Send to client for approval", page.text, label)
            self.assertEqual(self.client.post_form(card + "/send", {}).status, 409, label)
            self.assertEqual(
                self.query("SELECT COUNT(*) AS n FROM approval_links WHERE request_id=?", (rid,))[0]["n"], 0
            )

        # positive control: a normal add note is still priced as an extra
        rid_ok, card_ok = self.make_card(
            pid, b"rem-ok", CEMENT_TRANSCRIPT, CEMENT_40,
        )
        row_ok = self.row(rid_ok)
        self.assertEqual(row_ok["decision"], "MORE_OF_ITEM")
        self.assertEqual(row_ok["amount_kobo"], 34000000)
        self.assertIn("Send to client for approval", self.client.get(card_ok).text)

    # 5. builder corrections -----------------------------------------------

    def test_builder_edit_transcript_redecides_and_never_auto_sends(self):
        pid = self.setup_sockets()
        rid, card = self.make_card(
            pid, b"edit-t-1", "we no need cement again, comot 5 bags",
            make_extraction("cement", 40, "additional", "bags"),
        )
        row = self.row(rid)
        self.assertEqual(row["decision"], "UNSURE")
        self.assertIsNone(row["amount_kobo"])

        page = self.client.get(card)
        self.assertIn("What was said", page.text)
        self.assertIn("<textarea name='transcript'", page.text)
        self.assertIn(">we no need cement again, comot 5 bags</textarea>", page.text)

        # correct the transcript only; the stored extraction keeps its fields
        edit = self.client.post_form(card + "/edit", {
            "item": "cement", "quantity": "40", "quantity_type": "additional",
            "unit": "bags", "location": "slab", "action": "add cement", "who_asked": "",
            "transcript": "We need forty extra bags of cement for the slab.",
        })
        self.assertEqual(edit.status, 303, edit.text)
        self.assertEqual(edit.location, card)
        row = self.row(rid)
        self.assertEqual(row["transcript"], "We need forty extra bags of cement for the slab.")
        self.assertEqual(row["decision"], "MORE_OF_ITEM")
        self.assertEqual(row["amount_kobo"], 34000000)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["sendable"], 1)
        self.assertEqual(
            self.query("SELECT COUNT(*) AS n FROM approval_links WHERE request_id=?", (rid,))[0]["n"], 0
        )
        self.assertEqual(len(self.evidence.calls), 0)
        page = self.client.get(card)
        self.assertIn("We need forty extra bags of cement for the slab.", page.text)
        self.assertIn("Send to client for approval", page.text)

        # a later edit without a transcript field keeps the corrected transcript
        edit2 = self.client.post_form(card + "/edit", {
            "item": "cement", "quantity": "40", "quantity_type": "additional",
            "unit": "bags", "location": "wall", "action": "add cement", "who_asked": "",
        })
        self.assertEqual(edit2.status, 303, edit2.text)
        row = self.row(rid)
        self.assertEqual(row["transcript"], "We need forty extra bags of cement for the slab.")
        self.assertEqual(row["decision"], "MORE_OF_ITEM")
        self.assertEqual(row["amount_kobo"], 34000000)
        self.assertEqual(json.loads(row["extraction_json"])["location"], "wall")

        # a too-long transcript is refused and nothing changes
        edit3 = self.client.post_form(card + "/edit", {
            "item": "cement", "quantity": "40", "quantity_type": "additional",
            "unit": "bags", "location": "wall", "action": "add cement", "who_asked": "",
            "transcript": "x" * 5001,
        })
        self.assertEqual(edit3.status, 400, edit3.text)
        self.assertIn("5000 characters or fewer", edit3.text)
        self.assertIn("Nothing was changed", edit3.text)
        row = self.row(rid)
        self.assertEqual(row["transcript"], "We need forty extra bags of cement for the slab.")
        self.assertEqual(row["decision"], "MORE_OF_ITEM")

        # correcting the transcript to removal wording makes it UNSURE again, unpriced
        edit4 = self.client.post_form(card + "/edit", {
            "item": "cement", "quantity": "40", "quantity_type": "additional",
            "unit": "bags", "location": "wall", "action": "add cement", "who_asked": "",
            "transcript": "We no need cement again, return 5 bags",
        })
        self.assertEqual(edit4.status, 303, edit4.text)
        row = self.row(rid)
        self.assertEqual(row["transcript"], "We no need cement again, return 5 bags")
        self.assertEqual(row["decision"], "UNSURE")
        self.assertIn("in the transcript", row["reason"])
        self.assertIsNone(row["amount_kobo"])
        self.assertEqual(row["status"], "draft")
        self.assertEqual(
            self.query("SELECT COUNT(*) AS n FROM approval_links WHERE request_id=?", (rid,))[0]["n"], 0
        )

    def test_builder_picks_boq_line_from_top3_and_redecides(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Pick Site")
        self.assertEqual(self.import_boq(pid, PICK_BOQ).status, 303)
        rid, card = self.make_card(
            pid, b"pick-1", "We need ten boxes of tiles for the floor.",
            make_extraction("tiles", 10, "additional", "box", "add tiles"),
        )
        row = self.row(rid)
        self.assertEqual(row["decision"], "UNSURE")
        self.assertIn("matches 2 BOQ lines", row["reason"])
        shown = json.loads(row["keyword_json"])
        self.assertEqual({m["line_no"] for m in shown}, {1, 2})
        self.assertEqual(row["status"], "draft")

        page = self.client.get(card)
        self.assertIn("Use this line", page.text)
        self.assertIn("action='/builder/projects/%s/requests/%d/pick'" % (pid, rid), page.text)
        self.assertIn("name='line_no' value='1'", page.text)
        self.assertIn("name='line_no' value='2'", page.text)
        self.assertNotIn("name='line_no' value='3'", page.text)

        # lines not shown in the top-3 (or junk) are refused, nothing changes
        for bad in ("3", "4", "abc", "", "2.5"):
            resp = self.client.post_form(card + "/pick", {"line_no": bad})
            self.assertEqual(resp.status, 400, (bad, resp.text))
            self.assertIn("Pick one of the closest BOQ lines", resp.text)
            self.assertIn("Nothing was changed", resp.text)
        row = self.row(rid)
        self.assertEqual(row["decision"], "UNSURE")
        self.assertEqual(row["status"], "draft")

        # pick "Floor tiles 600x600" (line 2): re-decided and priced from the BOQ line
        ok = self.client.post_form(card + "/pick", {"line_no": "2"})
        self.assertEqual(ok.status, 303, ok.text)
        self.assertEqual(ok.location, card)
        row = self.row(rid)
        self.assertEqual(row["decision"], "MORE_OF_ITEM")
        self.assertEqual(row["matched_line_no"], 2)
        self.assertEqual(row["matched_description"], "Floor tiles 600x600")
        self.assertEqual(row["billable_qty"], "10")
        self.assertEqual(row["unit_rate_kobo"], 1800000)
        self.assertEqual(row["amount_kobo"], 18000000)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM approval_links WHERE request_id=?", (rid,))[0]["n"], 0)
        self.assertEqual(len(self.evidence.calls), 0)
        page = self.client.get(card)
        self.assertIn("NGN 180,000.00", page.text)
        self.assertIn("line 2: Floor tiles 600x600", page.text)
        self.assertIn("Send to client for approval", page.text)

        # a NEW_ITEM can also be corrected by picking one of its closest BOQ lines
        rid2, card2 = self.make_card(
            pid, b"pick-2", "We need five boxes of paint for the wall.",
            make_extraction("paint", 5, "additional", "box", "add paint"),
        )
        self.assertEqual(self.row(rid2)["decision"], "NEW_ITEM")
        shown2 = {m["line_no"] for m in json.loads(self.row(rid2)["keyword_json"])}
        self.assertIn(1, shown2)
        ok2 = self.client.post_form(card2 + "/pick", {"line_no": "1"})
        self.assertEqual(ok2.status, 303, ok2.text)
        row2 = self.row(rid2)
        self.assertEqual(row2["decision"], "MORE_OF_ITEM")
        self.assertEqual(row2["matched_line_no"], 1)
        self.assertEqual(row2["matched_description"], "Wall tiles 300x300")
        self.assertEqual(row2["amount_kobo"], 5 * 1200000)
        self.assertEqual(row2["status"], "draft")

        # auth, cross-project and missing request checks
        anon = Client(self.base).post_form(card + "/pick", {"line_no": "1"})
        self.assertEqual(anon.status, 401)
        pid_other = self.create_project("Other Site")
        cross = self.client.post_form("/builder/projects/%s/requests/%d/pick" % (pid_other, rid), {"line_no": "1"})
        self.assertEqual(cross.status, 404)
        missing = self.client.post_form("/builder/projects/%s/requests/999999/pick" % pid, {"line_no": "1"})
        self.assertEqual(missing.status, 404)

        # once sent, picking is refused and nothing changes
        self.send_card(card)
        after = self.client.post_form(card + "/pick", {"line_no": "1"})
        self.assertEqual(after.status, 409, after.text)
        self.assertIn("Only draft requests can be edited", after.text)
        row = self.row(rid)
        self.assertEqual(row["matched_line_no"], 2)
        self.assertEqual(row["status"], "sent")

    # 6. public Try demo ---------------------------------------------------

    def test_public_try_page_has_sample_boq_and_no_login_required(self):
        anon = Client(self.base)
        resp = anon.get("/try")
        self.assertEqual(resp.status, 200, resp.text)
        self.assertIn("No passcode needed", resp.text)
        self.assertIn("Sample BOQ (made-up demo data)", resp.text)
        self.assertIn("Cement (50kg bag)", resp.text)
        self.assertIn("Floor tiles 600x600", resp.text)
        self.assertIn("Six inch sandcrete blocks", resp.text)
        self.assertIn("nothing is saved, nothing is sent", resp.text)
        self.assertIn("form method='post' action='/try'", resp.text)
        self.assertIn("up to 3 tries per hour per visitor and 30 per hour in total", resp.text)
        self.assertNotIn("<script", resp.text.lower())
        self.assertIn("/builder/login", resp.text)
        self.assertEqual(len(anon.jar), 0)
        # login page links to the public demo
        login_page = anon.get("/builder/login")
        self.assertEqual(login_page.status, 200)
        self.assertIn("href='/try'", login_page.text)

    def test_public_try_result_is_escaped_and_nothing_is_saved(self):
        anon = Client(self.base)
        transcript = "We need ten extra bags of cement for the slab."
        extraction = make_extraction("cement", 10, "additional", "bags", "add cement", "slab")
        self.voice.add(b"try-audio-1", transcript, extraction)
        resp = anon.post_multipart(
            "/try", [("audio", "note.wav", "audio/wav", b"try-audio-1")]
        )
        self.assertEqual(resp.status, 200, resp.text)
        self.assertIn("Demo result", resp.text)
        self.assertIn("nothing was saved and nothing was sent", resp.text)
        self.assertIn("Extra work on an item already in the contract", resp.text)
        self.assertNotIn("MORE_OF_ITEM", resp.text)
        self.assertIn("NGN 85,000.00", resp.text)
        self.assertIn("Closest sample BOQ lines (top 3 suggestions, keyword search)", resp.text)
        self.assertIn("Cement (50kg bag)", resp.text)
        self.assertIn("Sample receipt if the client approved", resp.text)
        self.assertIn("Oga Said - extra work decision receipt", resp.text)
        self.assertIn("Demo only", resp.text)
        self.assertNotIn("<script", resp.text.lower())

        # hostile transcript text is shown escaped as data, never as HTML
        payload = "<script>alert(1)</script>"
        hostile = "Add ten extra bags of cement %s" % payload
        self.voice.add(b"try-audio-2", hostile, extraction)
        resp2 = anon.post_multipart(
            "/try", [("audio", "note.wav", "audio/wav", b"try-audio-2")]
        )
        self.assertEqual(resp2.status, 200, resp2.text)
        self.assertNotIn(payload, resp2.text)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", resp2.text)
        self.assertNotIn("<script", resp2.text.lower())

        # nothing was written anywhere
        for table in ("projects", "boq_lines", "requests", "approval_links", "sessions"):
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM %s" % table)[0]["n"], 0, table)
        demo_dir = self.tmp / "try"
        self.assertEqual(list(demo_dir.glob("*")) if demo_dir.exists() else [], [])
        self.assertEqual(len(anon.jar), 0)

    def test_public_try_applies_removal_rule(self):
        anon = Client(self.base)
        transcript = "we no need cement again, comot 5"
        self.voice.add(
            b"try-audio-3", transcript,
            make_extraction("cement", 5, "additional", "bags"),
        )
        resp = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", b"try-audio-3")])
        self.assertEqual(resp.status, 200, resp.text)
        self.assertIn("Not clear enough to price safely", resp.text)
        self.assertNotIn("UNSURE", resp.text)
        self.assertIn("remove, return or change", resp.text)
        self.assertIn("<th>Amount</th><td>not priced</td>", resp.text)
        self.assertNotIn("Sample receipt if the client approved", resp.text)
        self.assertNotIn("NGN 42,500.00", resp.text)
        for table in ("projects", "requests", "approval_links"):
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM %s" % table)[0]["n"], 0, table)

    def test_public_try_input_validation_and_active_limit(self):
        anon = Client(self.base)
        bad_type = anon.post_multipart("/try", [("audio", "note.exe", "application/octet-stream", b"x")])
        self.assertEqual(bad_type.status, 400, bad_type.text)
        self.assertIn("Unsupported audio type", bad_type.text)
        empty = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", b"")])
        self.assertEqual(empty.status, 400, empty.text)
        self.assertIn("The audio file is empty", empty.text)

        # route-level size limit (demo_max_bytes) rejects before transcribing
        settings = self.app.state.settings
        old_bytes = settings.demo_max_bytes
        settings.demo_max_bytes = 100
        try:
            too_big = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", b"x" * 200)])
        finally:
            settings.demo_max_bytes = old_bytes
        self.assertEqual(too_big.status, 400, too_big.text)
        self.assertIn("Audio file is larger than 100 bytes for the demo", too_big.text)

        # middleware limit (declared Content-Length) -> 413 before the route
        old_req = settings.demo_max_request_bytes
        settings.demo_max_request_bytes = 64
        try:
            declared = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", b"x" * 200)])
        finally:
            settings.demo_max_request_bytes = old_req
        self.assertEqual(declared.status, 413, declared.text)
        self.assertIn("Upload too large", declared.text)
        self.assertIn("Nothing was saved", declared.text)
        self.assertEqual(self.voice.calls, [])

    def test_public_try_rate_limit_per_ip_and_window_reset(self):
        anon = Client(self.base)
        extraction = make_extraction("cement", 10, "additional", "bags", "add cement")
        for i in range(3):
            audio = b"try-rl-%d" % i
            self.voice.add(audio, "Add ten bags of cement %d." % i, extraction)
            resp = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", audio)])
            self.assertEqual(resp.status, 200, (i, resp.text))

        fourth_audio = b"try-rl-3"
        self.voice.add(fourth_audio, "Add ten bags of cement 3.", extraction)
        limited = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", fourth_audio)])
        self.assertEqual(limited.status, 429, limited.text)
        self.assertIn("Demo limit reached", limited.text)

        # another visitor (different client IP) is not blocked
        other = Client(self.base)
        other_audio = b"try-rl-other"
        self.voice.add(other_audio, "Add ten bags of cement other.", extraction)
        ok_other = other.post_multipart(
            "/try", [("audio", "note.wav", "audio/wav", other_audio)],
            headers={"X-Forwarded-For": "203.0.113.77"},
        )
        self.assertEqual(ok_other.status, 200, ok_other.text)

        # after the one-hour window the first visitor can try again
        self.clock.advance(hours=1, seconds=1)
        reset_audio = b"try-rl-reset"
        self.voice.add(reset_audio, "Add ten bags of cement reset.", extraction)
        after = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", reset_audio)])
        self.assertEqual(after.status, 200, after.text)

    def test_public_try_global_hourly_limit(self):
        settings = self.app.state.settings
        settings.demo_per_ip_limit = 100
        settings.demo_global_limit = 2
        extraction = make_extraction("cement", 10, "additional", "bags", "add cement")
        for i, ip in enumerate(("203.0.113.10", "203.0.113.11")):
            audio = b"try-gl-%d" % i
            self.voice.add(audio, "Add ten bags of cement %d." % i, extraction)
            resp = Client(self.base).post_multipart(
                "/try", [("audio", "note.wav", "audio/wav", audio)],
                headers={"X-Forwarded-For": ip},
            )
            self.assertEqual(resp.status, 200, (ip, resp.text))
        third_audio = b"try-gl-2"
        self.voice.add(third_audio, "Add ten bags of cement 2.", extraction)
        third = Client(self.base).post_multipart(
            "/try", [("audio", "note.wav", "audio/wav", third_audio)],
            headers={"X-Forwarded-For": "203.0.113.12"},
        )
        self.assertEqual(third.status, 429, third.text)
        self.assertIn("Demo limit reached", third.text)

    def test_public_try_gateway_errors_are_mapped_and_temp_files_removed(self):
        anon = Client(self.base)
        # unknown audio -> FakeVoice.transcribe raises GatewayError -> 502
        failed = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", b"try-unregistered")])
        self.assertEqual(failed.status, 502, failed.text)
        self.assertIn("Voice note failed", failed.text)

        # missing config -> ConfigError -> 503
        self.voice.add(
            b"try-config", "config error demo",
            gateway.ConfigError("missing required environment variable GEMINI_GW"),
        )
        unavailable = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", b"try-config")])
        self.assertEqual(unavailable.status, 503, unavailable.text)
        self.assertIn("Demo is not configured right now", unavailable.text)
        self.assertIn("GEMINI_GW", unavailable.text)

        demo_dir = self.tmp / "try"
        self.assertEqual(list(demo_dir.glob("*")) if demo_dir.exists() else [], [])

    # 7. client approval page ----------------------------------------------

    def test_client_page_shows_brand_hides_transcript_and_reason_and_requires_name(self):
        self.client.login()
        pid = self.create_project("Lekki Duplex")
        self.assertEqual(self.set_company(pid, "BuildRight Ltd").status, 303)
        self.assertEqual(self.import_boq(pid).status, 303)
        rid, card = self.make_card(pid, b"appr-1", CEMENT_TRANSCRIPT, CEMENT_40)
        token, _ = self.send_card(card, share_audio=True)

        anon = Client(self.base)
        view = anon.get("/approve/" + token)
        self.assertEqual(view.status, 200, view.text)
        self.assertIn("<h2>BuildRight Ltd</h2>", view.text)
        self.assertIn("<th>Company</th><td>BuildRight Ltd</td>", view.text)
        self.assertIn("Your name (required before Approve or Reject)", view.text)
        self.assertIn("name='client_name'", view.text)
        self.assertIn("required", view.text)
        self.assertIn("Voice note (optional)", view.text)
        self.assertIn("src='/approve/%s/audio'" % token, view.text)
        self.assertIn("Opening this page does not approve anything", view.text)
        self.assertIn("NGN 340,000.00", view.text)
        # raw transcript and internal reason are hidden from the client
        self.assertNotIn(CEMENT_TRANSCRIPT, view.text)
        self.assertNotIn("We need forty extra bags", view.text)
        self.assertNotIn("slab", view.text)
        self.assertNotIn("What was said", view.text)
        self.assertNotIn("Builder's note", view.text)
        self.assertNotIn("on top of BOQ line", view.text)
        self.assertNotIn("extra 40 bags", view.text)
        # the builder's own card still shows the transcript and reason
        card_page = self.client.get(card)
        self.assertIn(CEMENT_TRANSCRIPT, card_page.text)
        self.assertIn("on top of BOQ line", card_page.text)

        # GET never approves
        self.assertEqual(self.row(rid)["status"], "sent")

        # approve/reject without a name -> 400, nothing consumed
        for fields in (
            {"decision": "approved"},
            {"decision": "approved", "client_name": "   "},
            {"decision": "rejected", "client_name": ""},
            {"decision": "approved", "client_name": "x" * 101},
        ):
            resp = anon.post_form("/approve/" + token, fields)
            self.assertEqual(resp.status, 400, (fields, resp.text))
            self.assertIn("Please enter your name", resp.text)
            self.assertIn("Nothing was changed", resp.text)
            self.assertIn("/approve/%s" % token, resp.text)
        self.assertEqual(self.row(rid)["status"], "sent")
        self.assertEqual(
            self.query("SELECT used_at FROM approval_links WHERE request_id=?", (rid,))[0]["used_at"], None
        )
        self.assertEqual(len(self.evidence.calls), 0)
        self.assertEqual(anon.get("/approve/" + token).status, 200)

        # decision without a name is still rejected on the decision value first
        bad = anon.post_form("/approve/" + token, {"decision": "maybe"})
        self.assertEqual(bad.status, 400)
        self.assertIn("Decision must be approved or rejected", bad.text)

        # valid approve with a padded name
        approved = anon.post_form("/approve/" + token, {"decision": "approved", "client_name": "  Ada   Client "})
        self.assertEqual(approved.status, 200, approved.text)
        self.assertIn("Approval recorded", approved.text)
        self.assertIn("Name supplied by link holder: Ada Client", approved.text)
        link = self.query("SELECT * FROM approval_links WHERE request_id=?", (rid,))[0]
        self.assertEqual(link["client_name"], "Ada Client")
        self.assertEqual(link["decision"], "approved")
        self.assertEqual(self.evidence.calls[-1]["decision"]["client_name"], "Ada Client")

        # project without a company name falls back to the project name as brand
        pid2 = self.create_project("No Brand Site")
        self.assertEqual(self.import_boq(pid2).status, 303)
        _rid2, card2 = self.make_card(pid2, b"appr-2", CEMENT_TRANSCRIPT, CEMENT_40)
        token2, _ = self.send_card(card2)
        view2 = anon.get("/approve/" + token2)
        self.assertEqual(view2.status, 200, view2.text)
        self.assertIn("<h2>No Brand Site</h2>", view2.text)
        self.assertIn("No Brand Site (company name not set)", view2.text)
        self.assertNotIn(CEMENT_TRANSCRIPT, view2.text)

        # hostile client name is escaped on the recorded page; raw stored in DB
        hostile_name = "<b>Ada & Co</b>"
        approved2 = anon.post_form(
            "/approve/" + token2, {"decision": "rejected", "client_name": hostile_name}
        )
        self.assertEqual(approved2.status, 200, approved2.text)
        self.assertIn("Rejection recorded", approved2.text)
        self.assertIn("&lt;b&gt;Ada &amp; Co&lt;/b&gt;", approved2.text)
        self.assertNotIn("<b>Ada & Co</b>", approved2.text)
        self.assertEqual(
            self.query("SELECT client_name FROM approval_links WHERE request_id=?", (_rid2,))[0]["client_name"],
            hostile_name,
        )
        card2_page = self.client.get(card2)
        self.assertIn("Name supplied by link holder: &lt;b&gt;Ada &amp; Co&lt;/b&gt;", card2_page.text)
        self.assertNotIn("<b>Ada & Co</b>", card2_page.text)

    def test_approval_page_hides_xss_payload_in_transcript(self):
        self.client.login()
        pid = self.create_project("XSS Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        payload = "<script>alert(9)</script>"
        transcript = "We need forty extra bags of cement %s" % payload
        _rid, card = self.make_card(pid, b"appr-xss", transcript, CEMENT_40)
        token, _ = self.send_card(card)
        view = Client(self.base).get("/approve/" + token)
        self.assertEqual(view.status, 200)
        self.assertNotIn(payload, view.text)
        self.assertNotIn("&lt;script&gt;alert(9)&lt;/script&gt;", view.text)
        self.assertNotIn("<script", view.text.lower())
        self.assertNotIn("alert(9)", view.text)

    def test_approval_audio_route(self):
        pid, rid, card, token = self.prepare_sent_cement(share_audio=True)
        anon = Client(self.base)
        audio = anon.get("/approve/%s/audio" % token)
        self.assertEqual(audio.status, 200, audio.text)
        self.assertEqual(audio.body, b"audio-cement-40")
        self.assertTrue((audio.headers.get("content-type") or "").startswith("audio/wav"), audio.headers)
        self.assertIn("inline", audio.headers.get("content-disposition") or "")
        # listening does not consume the link or approve anything
        self.assertEqual(self.row(rid)["status"], "sent")
        self.assertEqual(anon.get("/approve/" + token).status, 200)

        # a second note with an mp3 name is served as audio/mpeg
        self.voice.add(b"audio-mp3-1", CEMENT_TRANSCRIPT, CEMENT_40)
        up = self.upload_note(pid, b"audio-mp3-1", CEMENT_TRANSCRIPT, CEMENT_40, filename="note.mp3")
        self.assertEqual(up.status, 303, up.text)
        card_mp3 = up.location
        token_mp3, _ = self.send_card(card_mp3, share_audio=True)
        mp3 = anon.get("/approve/%s/audio" % token_mp3)
        self.assertEqual(mp3.status, 200)
        self.assertEqual(mp3.body, b"audio-mp3-1")
        self.assertTrue((mp3.headers.get("content-type") or "").startswith("audio/mpeg"), mp3.headers)

        # unknown or tampered token -> 404
        self.assertEqual(anon.get("/approve/not-a-real-token/audio").status, 404)
        self.assertEqual(anon.get("/approve/%s/audio" % (token[:-1] + ("A" if token[-1] != "A" else "B"))).status, 404)

        # audio_path escaping the data dir or pointing nowhere -> 404
        original_audio_path = self.row(rid)["audio_path"]
        for bad_path in ("../../../../Windows/win.ini", "uploads/missing.wav", ""):
            self.query_exec("UPDATE requests SET audio_path=? WHERE id=?", (bad_path, rid))
            resp = anon.get("/approve/%s/audio" % token)
            self.assertEqual(resp.status, 404, (bad_path, resp.status))
        self.query_exec("UPDATE requests SET audio_path=? WHERE id=?", (original_audio_path, rid))
        self.assertEqual(anon.get("/approve/%s/audio" % token).status, 200)

        # used link -> 410
        self.approve_token(token, "approved", "Ada Client")
        used = anon.get("/approve/%s/audio" % token)
        self.assertEqual(used.status, 410, used.text)
        self.assertIn("already been used", used.text)

        # expired link -> 410
        self.clock.advance(hours=73)
        expired = anon.get("/approve/%s/audio" % token_mp3)
        self.assertEqual(expired.status, 410, expired.text)
        self.assertIn("expired", expired.text.lower())

    def query_exec(self, sql, params=()):
        import sqlite3
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()

    # 8. resend link and retry Box upload ----------------------------------

    def test_resend_link_replaces_old_link_and_keeps_request_sent(self):
        pid, rid, card, token1 = self.prepare_sent_cement()
        page = self.client.get(card)
        self.assertIn("Waiting for client", page.text)
        self.assertIn("action='%s/resend'" % card, page.text)
        self.assertIn("Resend link (new link, old link stops working)", page.text)

        self.clock.advance(hours=1)
        resent = self.client.post_form(card + "/resend", {})
        self.assertEqual(resent.status, 200, resent.text)
        self.assertIn("New approval link created for request #%d" % rid, resent.text)
        self.assertIn("earlier link has been cancelled", resent.text)
        tokens2 = set(TOKEN_RE.findall(resent.text))
        self.assertEqual(len(tokens2), 1, resent.text)
        token2 = tokens2.pop()
        self.assertNotEqual(token2, token1)
        self.assertIn("class='share'", resent.text)
        self.assertEqual(resent.text.count("/approve/" + token2), 2)

        anon = Client(self.base)
        old = anon.get("/approve/" + token1)
        self.assertEqual(old.status, 410, old.text)
        self.assertIn("expired", old.text.lower())
        new_view = anon.get("/approve/" + token2)
        self.assertEqual(new_view.status, 200, new_view.text)
        self.assertEqual(self.row(rid)["status"], "sent")

        rows = self.query("SELECT * FROM approval_links WHERE request_id=? ORDER BY id", (rid,))
        self.assertEqual(len(rows), 2)
        self.assertIsNone(rows[0]["used_at"])
        self.assertEqual(rows[0]["expires_at"], store.iso(self.clock()))
        self.assertEqual(rows[1]["expires_at"], store.iso(self.clock() + timedelta(hours=72)))

        # resending again cancels the previous new link too
        resent2 = self.client.post_form(card + "/resend", {})
        self.assertEqual(resent2.status, 200, resent2.text)
        token3 = set(TOKEN_RE.findall(resent2.text)).pop()
        self.assertEqual(anon.get("/approve/" + token2).status, 410)
        self.assertEqual(anon.get("/approve/" + token3).status, 200)

        # deciding on the newest link records the decision at the new time
        approved = anon.post_form("/approve/" + token3, {"decision": "approved", "client_name": "Ada Client"})
        self.assertEqual(approved.status, 200, approved.text)
        self.assertIn("Approval recorded", approved.text)
        row = self.row(rid)
        self.assertEqual(row["status"], "approved")
        link = self.query("SELECT * FROM approval_links WHERE request_id=? ORDER BY id DESC LIMIT 1", (rid,))[0]
        self.assertEqual(link["decision"], "approved")
        self.assertEqual(link["client_name"], "Ada Client")
        self.assertEqual(link["decided_at"], store.iso(self.clock()))
        calls = [c for c in self.evidence.calls if c["request"]["id"] == rid]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["decision"]["link_id"], link["id"])
        self.assertEqual(calls[0]["decision"]["client_name"], "Ada Client")

        # resend refused once decided, and for drafts
        refused = self.client.post_form(card + "/resend", {})
        self.assertEqual(refused.status, 409, refused.text)
        self.assertIn("Resend refused", refused.text)
        self.assertIn("only a sent request waiting for the client", refused.text)

        pid2 = self.create_project("Draft Resend Site")
        self.assertEqual(self.import_boq(pid2).status, 303)
        rid2, card2 = self.make_card(pid2, b"resend-draft", CEMENT_TRANSCRIPT, CEMENT_40)
        draft_resend = self.client.post_form(card2 + "/resend", {})
        self.assertEqual(draft_resend.status, 409, draft_resend.text)
        self.assertEqual(self.row(rid2)["status"], "draft")

        # auth / missing / cross-project
        self.assertEqual(Client(self.base).post_form(card + "/resend", {}).status, 401)
        pid_other = self.create_project("Other Resend Site")
        self.assertEqual(
            self.client.post_form("/builder/projects/%s/requests/%d/resend" % (pid_other, rid), {}).status, 404
        )
        self.assertEqual(
            self.client.post_form("/builder/projects/%s/requests/999999/resend" % pid, {}).status, 404
        )

    def test_retry_evidence_after_failed_or_unconfigured_box_upload(self):
        pid = self.setup_sockets("Retry Site")

        # 1. failed upload: decision recorded, retry uploads, decision untouched
        self.evidence.result = {"status": "failed", "file_id": None, "name": "oga-said-x.zip",
                                "error": "Box upload failed: upstream timeout"}
        rid1, card1 = self.make_card(pid, b"retry-1", CEMENT_TRANSCRIPT, CEMENT_40)
        token1, _ = self.send_card(card1)
        _c, resp1 = self.approve_token(token1, "approved", "Ada Client")
        self.assertIn("Box upload failed", resp1.text)
        row1 = self.row(rid1)
        self.assertEqual(row1["status"], "approved")
        self.assertEqual(row1["evidence_status"], "failed")
        decided_at = self.query("SELECT decided_at FROM approval_links WHERE request_id=?", (rid1,))[0]["decided_at"]

        card_page = self.client.get(card1)
        self.assertIn("Name supplied by link holder: Ada Client", card_page.text)
        self.assertIn("Retry Box upload", card_page.text)
        self.assertIn("action='%s/retry-evidence'" % card1, card_page.text)
        self.assertIn("Evidence: failed", card_page.text)

        self.evidence.result = {"status": "uploaded", "file_id": "777",
                                "name": "oga-said-retry-site-request-1-approved.zip", "error": None}
        retried = self.client.post_form(card1 + "/retry-evidence", {})
        self.assertEqual(retried.status, 303, retried.text)
        self.assertEqual(retried.location, card1)
        row1 = self.row(rid1)
        self.assertEqual(row1["status"], "approved")
        self.assertEqual(
            self.query("SELECT decided_at FROM approval_links WHERE request_id=?", (rid1,))[0]["decided_at"],
            decided_at,
        )
        self.assertEqual(row1["evidence_status"], "uploaded")
        self.assertEqual(row1["evidence_file_id"], "777")
        calls = [c for c in self.evidence.calls if c["request"]["id"] == rid1]
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1]["decision"]["decision"], "approved")
        self.assertEqual(calls[1]["decision"]["client_name"], "Ada Client")
        self.assertEqual(calls[1]["decision"]["decided_at"], decided_at)
        self.assertEqual(calls[1]["audio_exists"], True)
        card_page = self.client.get(card1)
        self.assertIn("Evidence: uploaded", card_page.text)
        self.assertIn("Box file id 777", card_page.text)
        self.assertNotIn("Retry Box upload", card_page.text)
        again = self.client.post_form(card1 + "/retry-evidence", {})
        self.assertEqual(again.status, 409, again.text)
        self.assertIn("already uploaded to Box", again.text)
        self.assertEqual(len([c for c in self.evidence.calls if c["request"]["id"] == rid1]), 2)

        # 2. not configured: retry later uploads
        self.evidence.result = {"status": "not_configured", "file_id": None, "name": None,
                                "error": "BOX_GW / BOX_FOLDER_ID not set"}
        rid2, card2 = self.make_card(pid, b"retry-2", CEMENT_TRANSCRIPT, CEMENT_40)
        token2, _ = self.send_card(card2)
        self.approve_token(token2, "rejected", "Ada Client")
        self.assertEqual(self.row(rid2)["evidence_status"], "not_configured")
        self.assertEqual(self.row(rid2)["status"], "rejected")
        self.assertIn("Retry Box upload", self.client.get(card2).text)
        self.evidence.result = {"status": "uploaded", "file_id": "888", "name": "oga-said-y.zip", "error": None}
        self.assertEqual(self.client.post_form(card2 + "/retry-evidence", {}).status, 303)
        row2 = self.row(rid2)
        self.assertEqual(row2["evidence_status"], "uploaded")
        self.assertEqual(row2["evidence_file_id"], "888")
        self.assertEqual(row2["status"], "rejected")

        # 3. evidence raising an exception is recorded as failed and retry works
        self.evidence.result = RuntimeError("box gateway exploded")
        rid3, card3 = self.make_card(pid, b"retry-3", CEMENT_TRANSCRIPT, CEMENT_40)
        token3, _ = self.send_card(card3)
        _c3, resp3 = self.approve_token(token3, "approved", "Ada Client")
        self.assertIn("Approval recorded", resp3.text)
        self.assertEqual(self.row(rid3)["evidence_status"], "failed")
        self.assertIn("box gateway exploded", self.row(rid3)["evidence_error"] or "")
        self.evidence.result = {"status": "uploaded", "file_id": "999", "name": "oga-said-z.zip", "error": None}
        self.assertEqual(self.client.post_form(card3 + "/retry-evidence", {}).status, 303)
        self.assertEqual(self.row(rid3)["evidence_status"], "uploaded")
        self.assertEqual(self.row(rid3)["evidence_file_id"], "999")

        # a failing retry records the failure again and the decision stays
        self.evidence.result = {"status": "failed", "file_id": None, "name": "oga-said-w.zip",
                                "error": "still failing"}
        rid4, card4 = self.make_card(pid, b"retry-4", CEMENT_TRANSCRIPT, CEMENT_40)
        token4, _ = self.send_card(card4)
        self.approve_token(token4, "approved", "Ada Client")
        self.assertEqual(self.client.post_form(card4 + "/retry-evidence", {}).status, 303)
        self.assertEqual(self.row(rid4)["evidence_status"], "failed")
        self.assertIn("still failing", self.row(rid4)["evidence_error"] or "")
        self.assertEqual(self.row(rid4)["status"], "approved")

        # 4. retry refused before any decision (draft or sent)
        rid5, card5 = self.make_card(pid, b"retry-5", CEMENT_TRANSCRIPT, CEMENT_40)
        draft_retry = self.client.post_form(card5 + "/retry-evidence", {})
        self.assertEqual(draft_retry.status, 409, draft_retry.text)
        self.assertIn("only be retried after the client", draft_retry.text)
        self.send_card(card5)
        sent_retry = self.client.post_form(card5 + "/retry-evidence", {})
        self.assertEqual(sent_retry.status, 409, sent_retry.text)
        self.assertEqual(self.row(rid5)["status"], "sent")

        # 5. auth / missing / cross-project
        self.assertEqual(Client(self.base).post_form(card1 + "/retry-evidence", {}).status, 401)
        pid_other = self.create_project("Other Retry Site")
        self.assertEqual(
            self.client.post_form("/builder/projects/%s/requests/%d/retry-evidence" % (pid_other, rid1), {}).status,
            404,
        )
        self.assertEqual(
            self.client.post_form("/builder/projects/%s/requests/999999/retry-evidence" % pid, {}).status, 404
        )

    # 9. login rate limit, upload limit, secure cookie ---------------------

    def test_login_rate_limit_blocks_after_ten_failures_and_resets(self):
        fresh = Client(self.base)
        for i in range(10):
            resp = fresh.post_form("/builder/login", {"passcode": "wrong-%d" % i})
            self.assertEqual(resp.status, 401, (i, resp.status))
            self.assertIn("Wrong passcode", resp.text)
            self.assertIsNone(resp.headers.get("set-cookie"))
        before_sessions = self.query("SELECT COUNT(*) AS n FROM sessions")[0]["n"]
        blocked = fresh.post_form("/builder/login", {"passcode": PASSCODE})
        self.assertEqual(blocked.status, 429, blocked.text)
        self.assertIn("Too many wrong passcode attempts", blocked.text)
        self.assertIn("Please wait 15 minutes", blocked.text)
        self.assertIsNone(blocked.headers.get("set-cookie"))
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM sessions")[0]["n"], before_sessions)
        # GET /builder still redirects to login; only the POST is blocked
        self.assertEqual(fresh.get("/builder/login").status, 200)
        # a spoofed left-most forwarded address does not dodge the limit
        spoofed = fresh.post_form(
            "/builder/login", {"passcode": PASSCODE},
            headers={"X-Forwarded-For": "198.51.100.200, 127.0.0.1"},
        )
        self.assertEqual(spoofed.status, 429, spoofed.text)
        self.assertIsNone(spoofed.headers.get("set-cookie"))

        # a different client IP is not affected
        other = Client(self.base)
        ok_other = other.post_form(
            "/builder/login", {"passcode": PASSCODE}, headers={"X-Forwarded-For": "203.0.113.55"}
        )
        self.assertEqual(ok_other.status, 303, ok_other.text)
        cookie = ok_other.headers.get("set-cookie") or ""
        self.assertIn("oga_session=", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)

        # after the 15-minute window the first client can log in again
        self.clock.advance(minutes=15, seconds=1)
        after = fresh.post_form("/builder/login", {"passcode": PASSCODE})
        self.assertEqual(after.status, 303, after.text)
        self.assertIn("oga_session=", after.headers.get("set-cookie") or "")

    def test_login_success_clears_failure_counter(self):
        fresh = Client(self.base)
        for _ in range(5):
            self.assertEqual(fresh.post_form("/builder/login", {"passcode": "nope"}).status, 401)
        ok1 = fresh.post_form("/builder/login", {"passcode": PASSCODE})
        self.assertEqual(ok1.status, 303, ok1.text)
        self.assertEqual(fresh.post_form("/builder/logout", {}).status, 303)
        # if the earlier failures had not been cleared, the 10-attempt limit would trigger now
        for _ in range(5):
            self.assertEqual(fresh.post_form("/builder/login", {"passcode": "nope"}).status, 401)
        ok2 = fresh.post_form("/builder/login", {"passcode": PASSCODE})
        self.assertEqual(ok2.status, 303, ok2.text)

    def test_builder_upload_size_limit_returns_413_and_saves_nothing(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Upload Limit Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        before = self.query("SELECT COUNT(*) AS n FROM requests")[0]["n"]
        settings = self.app.state.settings
        old = settings.max_request_bytes
        settings.max_request_bytes = 64
        try:
            big = self.client.post_multipart(
                "/builder/projects/%s/requests" % pid,
                [("audio", "note.wav", "audio/wav", b"a" * 300)],
            )
        finally:
            settings.max_request_bytes = old
        self.assertEqual(big.status, 413, big.text)
        self.assertIn("Upload too large", big.text)
        self.assertIn("Nothing was saved", big.text)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM requests")[0]["n"], before)
        self.assertEqual(self.voice.calls, [])
        # normal uploads still work after the limit is restored
        rid, card = self.make_card(pid, b"limit-ok", CEMENT_TRANSCRIPT, CEMENT_40)
        self.assertEqual(self.row(rid)["decision"], "MORE_OF_ITEM")
        self.assertEqual(self.client.get(card).status, 200)


if __name__ == "__main__":
    unittest.main()
