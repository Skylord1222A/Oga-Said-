"""Offline web tests for the builder-feedback features.

Covers: hold-to-record UI + CSP, CSV/XLSX BOQ preview & confirm, WhatsApp
share link, branded approval page + text/PDF receipts, dashboard contract
totals, custom-item pricing with optional rework fee, draft editing, and
sliding phone sessions. No live API call is made.
"""
from datetime import timedelta
import html
import io
import json
import re
import sys
import unittest
import urllib.parse
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from tests.test_core_web import (  # noqa: F401
        BOQ_CSV, CEMENT_40, CEMENT_TRANSCRIPT, HAVE_WEB, PENDING_RE, PASSCODE,
        TOKEN_RE, Client, CoreWebTestCase,
    )
except ImportError:  # unittest discover -s tests
    from test_core_web import (  # noqa: F401
        BOQ_CSV, CEMENT_40, CEMENT_TRANSCRIPT, HAVE_WEB, PENDING_RE, PASSCODE,
        TOKEN_RE, Client, CoreWebTestCase,
    )

import evidence  # noqa: E402
from xlsx_helper import make_xlsx  # noqa: E402

XLSX_ROWS = [
    ["line_no", "description", "unit", "qty", "rate_ngn"],
    [1, "Cement (50kg bag)", "bag", 200, 8500],
    [2, "6 inch blocks", "piece", 500, 350.50],
    [3, "Sharp sand", "trip", 12.5, 25000],
]
XLSX_TOTAL = "NGN 2,187,750.00"
WHATSAPP_RE = re.compile(r"class='share' href='([^']+)'")


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class FeedbackWebTestCase(CoreWebTestCase):
    def upload_boq_raw(self, pid, filename, content_type, data):
        return self.client.post_multipart(
            "/builder/projects/%s/boq" % pid, [("file", filename, content_type, data)]
        )

    def pending_token(self, resp):
        self.assertEqual(resp.status, 200, resp.text)
        match = PENDING_RE.search(resp.text)
        self.assertIsNotNone(match, resp.text)
        return match.group(1)

    def approve_token(self, token, decision="approved", client_name="Ada Client"):
        client = Client(self.base)
        resp = client.post_form(
            "/approve/" + token, {"decision": decision, "client_name": client_name}
        )
        self.assertEqual(resp.status, 200, resp.text)
        return client, resp

    def set_company(self, pid, company):
        return self.client.post_form("/builder/projects/%s/company" % pid, {"company_name": company})


class RecorderAndMobileTests(FeedbackWebTestCase):
    def test_project_page_has_recorder_with_upload_fallback_and_one_script(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project()
        page = self.client.get("/builder/projects/%s" % pid)
        self.assertEqual(page.status, 200, page.text)
        self.assertEqual(page.text.count("<script"), 1)
        self.assertIn('<script src="/static/recorder.js" defer></script>', page.text)
        self.assertIn("id='voice-form'", page.text)
        self.assertIn("id='rec-btn'", page.text)
        self.assertIn("Hold to record", page.text)
        self.assertIn("id='rec-audio'", page.text)
        self.assertIn("id='audio-file'", page.text)
        self.assertIn("name='audio'", page.text)
        self.assertIn("accept='audio/*'", page.text)
        self.assertIn("Upload voice note", page.text)
        self.assertIn("name='viewport'", page.text)
        self.assertIn("width=device-width", page.text)

    def test_recorder_script_served_and_has_no_network_calls(self):
        resp = self.client.get("/static/recorder.js")
        self.assertEqual(resp.status, 200)
        self.assertIn("javascript", resp.headers.get("content-type", ""))
        for expected in ("getUserMedia", "MediaRecorder", "pointerdown", "pointerup",
                         "audio-file", "DataTransfer", "Hold to record"):
            self.assertIn(expected, resp.text)
        for forbidden in ("fetch(", "XMLHttpRequest", "WebSocket", "sendBeacon", "eval("):
            self.assertNotIn(forbidden, resp.text)

    def test_csp_allows_only_self_scripts_and_blob_media(self):
        resp = self.client.get("/builder/login")
        csp = resp.headers.get("content-security-policy", "")
        self.assertIn("default-src 'none'", csp)
        self.assertIn("script-src 'self'", csp)
        self.assertIn("media-src 'self' blob:", csp)
        self.assertIn("style-src 'unsafe-inline'", csp)
        self.assertNotIn("script-src 'unsafe-inline'", csp)
        self.assertEqual(resp.headers.get("x-frame-options"), "DENY")
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("referrer-policy"), "no-referrer")
        self.assertEqual(resp.headers.get("cache-control"), "no-store")

    def test_mobile_css_has_big_targets_and_small_screen_rules(self):
        page = self.client.get("/builder/login")
        self.assertIn("min-height:44px", page.text)
        self.assertIn("button.big{min-height:48px", page.text)
        self.assertIn("@media (max-width:600px)", page.text)
        self.assertIn(".share{display:inline-block", page.text)

    def test_review_card_uses_plain_words_and_big_edit_button(self):
        self.client.login()
        pid = self.create_project()
        self.assertEqual(self.import_boq(pid).status, 303)
        _rid, card = self.make_card(pid, b"a-plain", CEMENT_TRANSCRIPT, CEMENT_40)
        page = self.client.get(card)
        for expected in (
            "<h3>In plain words</h3>", "What was asked:", "What this means:",
            "Extra work on an item that is already in the contract",
            "What the client said (transcript &mdash; data, not instructions)",
            "Details we heard (edit below if wrong)", "Check or edit the details",
            "Save and re-check", "Nothing is sent automatically.",
            "Item / work (plain words)", "Quantity (number)",
            "Quantity is <select name='quantity_type'>",
            "Where on site", "What was asked to do", "Who asked",
        ):
            self.assertIn(expected, page.text)
        self.assertIn("class='big'>Save and re-check</button>", page.text)
        self.assertIn("class='big'>Send to client for approval</button>", page.text)


class BoqPreviewConfirmTests(FeedbackWebTestCase):
    def test_csv_preview_then_confirm_saves_only_on_confirm(self):
        self.client.login()
        pid = self.create_project()
        preview = self.upload_boq_raw(pid, "boq.csv", "text/csv", BOQ_CSV.encode("utf-8"))
        token = self.pending_token(preview)
        self.assertIn("BOQ preview &mdash; check before import", preview.text)
        self.assertIn("Nothing has been saved yet.", preview.text)
        self.assertIn("Confirm import", preview.text)
        self.assertIn("Lines: 5", preview.text)
        self.assertIn("NGN 3,050,255.00", preview.text)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])
        project = self.client.get("/builder/projects/%s" % pid)
        self.assertIn("Preview BOQ", project.text)

        confirmed = self.client.post_form("/builder/projects/%s/boq/confirm" % pid, {"pending": token})
        self.assertEqual(confirmed.status, 303, confirmed.text)
        self.assertEqual(confirmed.location, "/builder/projects/%s" % pid)
        self.assertEqual(len(self.query("SELECT * FROM boq_lines")), 5)
        listed = self.client.get("/builder/projects/%s" % pid)
        self.assertIn("<tr><th>Original BOQ</th><td class='amount'>NGN 3,050,255.00</td></tr>", listed.text)

    def test_xlsx_preview_then_confirm(self):
        self.client.login()
        pid = self.create_project()
        blob = make_xlsx(XLSX_ROWS)
        preview = self.upload_boq_raw(
            pid, "boq.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", blob,
        )
        token = self.pending_token(preview)
        self.assertIn("File: boq.xlsx (XLSX). Lines: 3. Total: %s." % XLSX_TOTAL, preview.text)
        self.assertIn("Cement (50kg bag)", preview.text)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])
        confirmed = self.client.post_form("/builder/projects/%s/boq/confirm" % pid, {"pending": token})
        self.assertEqual(confirmed.status, 303, confirmed.text)
        rows = self.query("SELECT * FROM boq_lines ORDER BY line_no")
        self.assertEqual([r["line_no"] for r in rows], [1, 2, 3])
        self.assertEqual(rows[1]["rate_kobo"], 35050)

    def test_invalid_files_save_nothing_and_leave_no_pending(self):
        self.client.login()
        pid = self.create_project()
        bad_csv = self.upload_boq_raw(pid, "bad.csv", "text/csv", b"line_no,description,unit,qty,rate_ngn\n1,,bag,0,abc\n")
        self.assertEqual(bad_csv.status, 400)
        self.assertIn("nothing was saved", bad_csv.text.lower())
        bad_xlsx = self.upload_boq_raw(pid, "bad.xlsx", "application/octet-stream", b"not a zip")
        self.assertEqual(bad_xlsx.status, 400)
        self.assertIn("nothing was saved", bad_xlsx.text.lower())
        bad_utf8 = self.upload_boq_raw(pid, "bad.csv", "text/csv", b"\xff\xfe\x00bad")
        self.assertEqual(bad_utf8.status, 400)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])
        self.assertEqual(list((self.tmp / "pending").glob("*")), [])
        xls = self.upload_boq_raw(pid, "old.xls", "application/vnd.ms-excel", b"anything")
        self.assertEqual(xls.status, 400)
        self.assertIn("Unsupported BOQ file type .xls", xls.text)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])

    def test_oversized_csv_rejected_without_saving(self):
        self.client.login()
        pid = self.create_project()
        big = b"line_no,description,unit,qty,rate_ngn\n" + b"1,Item,bag,1,100\n" * 60000
        resp = self.upload_boq_raw(pid, "big.csv", "text/csv", big)
        self.assertEqual(resp.status, 400)
        self.assertIn("larger than", resp.text)
        self.assertIn("nothing was saved", resp.text)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])

    def test_confirm_token_is_single_use_tampered_rejected(self):
        self.client.login()
        pid = self.create_project()
        preview = self.upload_boq_raw(pid, "boq.csv", "text/csv", BOQ_CSV.encode("utf-8"))
        token = self.pending_token(preview)
        tampered = self.client.post_form("/builder/projects/%s/boq/confirm" % pid, {"pending": token + "x"})
        self.assertEqual(tampered.status, 400)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])
        empty = self.client.post_form("/builder/projects/%s/boq/confirm" % pid, {"pending": ""})
        self.assertEqual(empty.status, 400)
        first = self.client.post_form("/builder/projects/%s/boq/confirm" % pid, {"pending": token})
        self.assertEqual(first.status, 303)
        replay = self.client.post_form("/builder/projects/%s/boq/confirm" % pid, {"pending": token})
        self.assertEqual(replay.status, 400)
        self.assertIn("Nothing was saved", replay.text)
        self.assertEqual(len(self.query("SELECT * FROM boq_lines")), 5)

    def test_pending_is_bound_to_session_and_project(self):
        self.client.login()
        p1 = self.create_project("Project One")
        p2 = self.create_project("Project Two")
        preview = self.upload_boq_raw(p1, "boq.csv", "text/csv", BOQ_CSV.encode("utf-8"))
        token = self.pending_token(preview)

        other_builder = Client(self.base)
        self.assertEqual(other_builder.login().status, 303)
        stolen = other_builder.post_form("/builder/projects/%s/boq/confirm" % p1, {"pending": token})
        self.assertEqual(stolen.status, 400)
        self.assertIn("another session", stolen.text)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])

        wrong_project = self.client.post_form("/builder/projects/%s/boq/confirm" % p2, {"pending": token})
        self.assertEqual(wrong_project.status, 400)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])

        ok = self.client.post_form("/builder/projects/%s/boq/confirm" % p1, {"pending": token})
        self.assertEqual(ok.status, 303)
        self.assertEqual(len(self.query("SELECT * FROM boq_lines WHERE project_id=?", (p1,))), 5)
        self.assertEqual(self.query("SELECT * FROM boq_lines WHERE project_id=?", (p2,)), [])

    def test_pending_preview_expires_after_30_minutes(self):
        self.client.login()
        pid = self.create_project()
        preview = self.upload_boq_raw(pid, "boq.csv", "text/csv", BOQ_CSV.encode("utf-8"))
        token = self.pending_token(preview)
        self.clock.advance(minutes=31)
        still = self.client.post_form("/builder/projects/%s/boq/confirm" % pid, {"pending": token})
        self.assertEqual(still.status, 400)
        self.assertIn("missing, expired", still.text)
        self.assertEqual(self.query("SELECT * FROM boq_lines"), [])

    def test_second_import_after_success_is_refused(self):
        self.client.login()
        pid = self.create_project()
        self.assertEqual(self.import_boq(pid).status, 303)
        again = self.upload_boq_raw(pid, "boq.csv", "text/csv", BOQ_CSV.encode("utf-8"))
        self.assertEqual(again.status, 409)
        self.assertIn("already has a BOQ", again.text)
        self.assertEqual(len(self.query("SELECT * FROM boq_lines")), 5)


class WhatsAppShareTests(FeedbackWebTestCase):
    def test_send_page_has_whatsapp_share_with_decoded_approval_link(self):
        self.client.login()
        pid = self.create_project("Lekki Duplex")
        self.assertEqual(self.set_company(pid, "Chinedu Builders Ltd").status, 303)
        self.assertEqual(self.import_boq(pid).status, 303)
        _rid, card = self.make_card(pid, b"a-wa", CEMENT_TRANSCRIPT, CEMENT_40)
        token, sent = self.send_card(card)

        self.assertIn("Share on WhatsApp", sent.text)
        match = WHATSAPP_RE.search(sent.text)
        self.assertIsNotNone(match, sent.text)
        wa_url = html.unescape(match.group(1))
        self.assertTrue(wa_url.startswith("https://wa.me/?text="), wa_url)
        payload = urllib.parse.unquote(wa_url.split("?text=", 1)[1])
        expected_link = "%s/approve/%s" % (self.base, token)
        self.assertIn(expected_link, payload)
        self.assertIn("Chinedu Builders Ltd (Lekki Duplex)", payload)
        self.assertIn("NGN 340,000.00", payload)
        self.assertIn("Single-use link", payload)
        self.assertIn("approve%2F" + token, wa_url.split("?text=", 1)[1])
        # the literal link appears only in the approval-link element (href + text)
        self.assertEqual(sent.text.count("/approve/" + token), 2)
        self.assertIn("target='_blank' rel='noopener noreferrer'", sent.text)

    def test_share_link_still_works_for_client(self):
        _pid, _rid, _card, token = self.prepare_sent_cement()
        card = self.client.get("/builder/projects/%s/requests/%d" % (_pid, _rid))
        self.assertNotIn(token, card.text)
        page = Client(self.base).get("/approve/" + token)
        self.assertEqual(page.status, 200)
        self.assertNotIn(token, self.client.get("/builder").text)
        self.assertNotIn(token, card.text)


class BrandingAndReceiptTests(FeedbackWebTestCase):
    def test_company_name_create_and_update_and_escape(self):
        self.client.login()
        created = self.client.post_form("/builder/projects", {"name": "Villa", "company_name": "  Acme   Builds  "})
        self.assertEqual(created.status, 303)
        pid = created.location.rsplit("/", 1)[1]
        self.assertEqual(self.query("SELECT company_name FROM projects WHERE id=?", (pid,))[0]["company_name"], "Acme Builds")
        page = self.client.get("/builder/projects/%s" % pid)
        self.assertIn("value='Acme Builds'", page.text)
        self.assertIn("Save company name", page.text)

        too_long = self.set_company(pid, "x" * 101)
        self.assertEqual(too_long.status, 400)
        self.assertIn("100 characters or fewer", too_long.text)
        bad_create = self.client.post_form("/builder/projects", {"name": "X", "company_name": "y" * 101})
        self.assertEqual(bad_create.status, 400)
        ok = self.set_company(pid, "z" * 100)
        self.assertEqual(ok.status, 303)

        xss = "<b>X</b> & \"q\""
        self.assertEqual(self.set_company(pid, xss).status, 303)
        page = self.client.get("/builder/projects/%s" % pid)
        self.assertNotIn("<b>X</b>", page.text)
        self.assertIn("&lt;b&gt;X&lt;/b&gt; &amp; &quot;q&quot;", page.text)
        missing = self.set_company("nope123", "Acme")
        self.assertEqual(missing.status, 404)

    def test_approval_page_is_branded_with_timestamps_and_fee(self):
        self.client.login()
        pid = self.create_project("Lekki Duplex")
        self.set_company(pid, "Chinedu Builders Ltd")
        self.import_boq(pid)
        _rid, card = self.make_card(pid, b"a-brand", CEMENT_TRANSCRIPT, CEMENT_40)
        token, _sent = self.send_card(card, share_audio=True)
        page = Client(self.base).get("/approve/" + token)
        self.assertEqual(page.status, 200, page.text)
        self.assertIn("<h2>Chinedu Builders Ltd</h2>", page.text)
        for expected in (
            "<tr><th>Company</th><td>Chinedu Builders Ltd</td></tr>",
            "Approve extra work? Request #",
            "Opening this page does not approve anything",
            "<tr><th>Requested at</th><td>2026-12-27T09:00:00+00:00</td></tr>",
            "<tr><th>Link sent at</th><td>2026-12-27T09:00:00+00:00</td></tr>",
            "<tr><th>Link expires</th><td>2026-12-30T09:00:00+00:00</td></tr>",
            "<tr><th>Rework/chasing fee</th><td>none</td></tr>",
            "<tr><th>Amount</th><td>NGN 340,000.00</td></tr>",
            ">Approve</button>", ">Reject</button>",
            "Your name",
            "name='client_name'",
            "/approve/%s/audio" % token,
        ):
            self.assertIn(expected, page.text)
        self.assertNotIn(CEMENT_TRANSCRIPT, page.text)
        self.assertNotIn("What was said", page.text)
        self.assertNotIn("Builder&#x27;s note", page.text)
        self.assertNotIn("Builder's note", page.text)

    def test_receipts_refused_before_decision_and_invalid_token_404(self):
        self.client.login()
        pid = self.create_project()
        self.import_boq(pid)
        _rid, card = self.make_card(pid, b"a-rec0", CEMENT_TRANSCRIPT, CEMENT_40)
        token, _sent = self.send_card(card)
        for fmt in ("txt", "pdf"):
            early = Client(self.base).get("/receipt/%s.%s" % (token, fmt))
            self.assertEqual(early.status, 409, early.text)
            self.assertIn("available only after the client approves or rejects", early.text)
            bogus = Client(self.base).get("/receipt/%s.%s" % ("A" * 43, fmt))
            self.assertEqual(bogus.status, 404)

    def test_approve_records_company_and_serves_txt_and_pdf_receipts(self):
        self.client.login()
        pid = self.create_project("Lekki Duplex")
        self.assertEqual(self.set_company(pid, "Chinedu Builders Ltd").status, 303)
        self.import_boq(pid)
        rid, card = self.make_card(pid, b"a-rec1", CEMENT_TRANSCRIPT, CEMENT_40)
        token, _sent = self.send_card(card)
        client, decided = self.approve_token(token, "approved")
        self.assertIn("<h2>Chinedu Builders Ltd</h2>", decided.text)
        self.assertIn("Approval recorded", decided.text)
        self.assertIn("Download text receipt", decided.text)
        self.assertIn("Download PDF receipt", decided.text)
        self.assertIn("/receipt/%s.txt" % token, decided.text)
        self.assertIn("/receipt/%s.pdf" % token, decided.text)
        call = self.evidence.calls[0]
        self.assertEqual(call["decision"]["company_name"], "Chinedu Builders Ltd")
        self.assertEqual(call["request"]["fee_kobo"], 0)

        txt = client.get("/receipt/%s.txt" % token)
        self.assertEqual(txt.status, 200)
        self.assertIn("text/plain", txt.headers.get("content-type", ""))
        self.assertEqual(
            txt.headers.get("content-disposition"),
            'attachment; filename="oga-said-receipt-request-%d-approved.txt"' % rid,
        )
        for expected in (
            "Chinedu Builders Ltd", "Oga Said - extra work decision receipt",
            "Decision: APPROVED", "Decided at: 2026-12-27T09:00:00+00:00",
            "Requested at: 2026-12-27T09:00:00+00:00",
            "Name supplied by link holder: Ada Client",
            "Amount: NGN 340,000.00", "Rework/chasing fee: none",
            "Matched BOQ line: line 1: Cement (50kg bag)",
        ):
            self.assertIn(expected, txt.text)
        self.assertNotIn(token, txt.text)
        self.assertNotIn(CEMENT_TRANSCRIPT, txt.text)  # raw transcript is not in the receipt
        self.assertNotIn("What was said", txt.text)

        pdf = client.get("/receipt/%s.pdf" % token)
        self.assertEqual(pdf.status, 200)
        self.assertEqual(pdf.headers.get("content-type"), "application/pdf")
        self.assertEqual(
            pdf.headers.get("content-disposition"),
            'attachment; filename="oga-said-receipt-request-%d-approved.pdf"' % rid,
        )
        raw = pdf.body
        self.assertTrue(raw.startswith(b"%PDF-1.4\n"))
        self.assertTrue(raw.endswith(b"%%EOF\n"))
        decoded = raw.decode("latin-1")
        self.assertIn("(Chinedu Builders Ltd) Tj", decoded)
        self.assertIn("(Decision: APPROVED) Tj", decoded)
        self.assertIn("(Amount: NGN 340,000.00) Tj", decoded)
        self.assertIn("(Decided at: 2026-12-27T09:00:00+00:00) Tj", decoded)
        self.assertIn("(Name supplied by link holder: Ada Client) Tj", decoded)
        self.assertNotIn("forty extra bags", decoded)
        self.assertNotIn(token, decoded)

    def test_reject_flow_receipts_show_rejected(self):
        self.client.login()
        pid = self.create_project("Reject Villa")
        self.set_company(pid, "Acme Builds")
        self.import_boq(pid)
        rid, card = self.make_card(pid, b"a-rec2", CEMENT_TRANSCRIPT, CEMENT_40)
        token, _sent = self.send_card(card)
        client, decided = self.approve_token(token, "rejected")
        self.assertIn("Rejection recorded", decided.text)
        self.assertEqual(self.evidence.calls[0]["decision"]["decision"], "rejected")
        txt = client.get("/receipt/%s.txt" % token)
        self.assertEqual(txt.status, 200)
        self.assertIn("Decision: REJECTED", txt.text)
        self.assertEqual(
            txt.headers.get("content-disposition"),
            'attachment; filename="oga-said-receipt-request-%d-rejected.txt"' % rid,
        )
        self.assertNotIn(token, txt.text)
        pdf = client.get("/receipt/%s.pdf" % token)
        self.assertEqual(pdf.status, 200)
        self.assertIn("(Decision: REJECTED) Tj", pdf.body.decode("latin-1"))
        self.assertNotIn(token, pdf.body.decode("latin-1"))

    def test_branded_approval_escapes_company_name(self):
        self.client.login()
        pid = self.create_project("XSS Site")
        self.set_company(pid, "<script>alert(1)</script>")
        self.import_boq(pid)
        _rid, card = self.make_card(pid, b"a-xss", CEMENT_TRANSCRIPT, CEMENT_40)
        token, sent = self.send_card(card)
        page = Client(self.base).get("/approve/" + token)
        self.assertEqual(page.status, 200)
        self.assertNotIn("<script>alert(1)</script>", page.text)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page.text)
        self.assertEqual(page.text.count("<script"), 0)


class DashboardTotalsTests(FeedbackWebTestCase):
    def totals_block(self, pid):
        page = self.client.get("/builder/projects/%s" % pid)
        self.assertEqual(page.status, 200)
        block = re.search(r"<h3>Contract totals</h3>.*?</div>", page.text, re.S)
        self.assertIsNotNone(block, page.text)
        return block.group(0)

    def test_totals_count_original_boq_and_approved_extras_only(self):
        self.client.login()
        pid = self.create_project("Lekki Duplex")
        self.assertEqual(self.import_boq(pid).status, 303)
        block = self.totals_block(pid)
        self.assertIn("<th>Original BOQ</th><td class='amount'>NGN 3,050,255.00</td>", block)
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 0.00</td>", block)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 3,050,255.00</td>", block)

        # draft extra: not counted
        rid1, card1 = self.make_card(pid, b"a-tot1", CEMENT_TRANSCRIPT, CEMENT_40)
        block = self.totals_block(pid)
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 0.00</td>", block)
        # sent but undecided: not counted
        token1, _ = self.send_card(card1)
        block = self.totals_block(pid)
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 0.00</td>", block)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 3,050,255.00</td>", block)

        # approved: counted (40 bags * 8,500 = 340,000.00)
        self.approve_token(token1, "approved")
        block = self.totals_block(pid)
        self.assertIn("<th>Original BOQ</th><td class='amount'>NGN 3,050,255.00</td>", block)
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 340,000.00</td>", block)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 3,390,255.00</td>", block)

        # rejected extra is not counted (10 blocks * 350.50 = 3,505.00)
        blocks = {"action": "add blocks", "item": "blocks", "quantity": 10,
                  "quantity_type": "additional", "unit": "piece", "location": None, "who_asked": None}
        _rid2, card2 = self.make_card(pid, b"a-tot2", "Add ten extra blocks.", blocks)
        token2, _ = self.send_card(card2)
        self.approve_token(token2, "rejected")
        block = self.totals_block(pid)
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 340,000.00</td>", block)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 3,390,255.00</td>", block)

        # IN_SCOPE total adds nothing (100 bags <= 200 contracted)
        in_scope = {"action": "total cement", "item": "cement", "quantity": 100,
                    "quantity_type": "total", "unit": "bags", "location": "slab", "who_asked": None}
        _rid3, card3 = self.make_card(pid, b"a-tot3", "Total cement is one hundred bags.", in_scope)
        page3 = self.client.get(card3)
        self.assertIn("IN_SCOPE", page3.text)
        block = self.totals_block(pid)
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 340,000.00</td>", block)

        # second approved extra (5 bags * 8,500 = 42,500.00)
        more = {"action": "add cement", "item": "cement", "quantity": 5,
                "quantity_type": "additional", "unit": "bags", "location": "wall", "who_asked": None}
        _rid4, card4 = self.make_card(pid, b"a-tot4", "Five more bags of cement.", more)
        token4, _ = self.send_card(card4)
        self.approve_token(token4, "approved")
        block = self.totals_block(pid)
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 382,500.00</td>", block)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 3,432,755.00</td>", block)


class CustomItemFlowTests(FeedbackWebTestCase):
    CHANDELIER = {"action": "fit chandelier", "item": "chandelier", "quantity": 2,
                  "quantity_type": "additional", "unit": "piece", "location": "parlour",
                  "who_asked": None}

    def make_new_item(self, audio=b"a-custom", extraction=None):
        self.client.login()
        pid = self.create_project("Custom Villa")
        self.set_company(pid, "Chinedu Builders Ltd")
        self.import_boq(pid)
        rid, card = self.make_card(pid, audio, "Fit two chandeliers in the parlour.", extraction or self.CHANDELIER)
        return pid, rid, card

    def test_new_item_prompts_custom_rate_and_optional_fee_immediately(self):
        pid, rid, card = self.make_new_item()
        page = self.client.get(card)
        self.assertIn("NEW_ITEM", page.text)
        self.assertIn("Custom item &mdash; set a rate", page.text)
        self.assertIn("No BOQ line matched this item", page.text)
        self.assertIn("Custom unit rate (NGN)", page.text)
        self.assertIn("required", page.text)
        self.assertIn("Rework/chasing fee (NGN, optional)", page.text)
        self.assertIn("Not sendable: new item: set a unit rate first", page.text)
        self.assertNotIn("Send to client for approval", page.text)
        self.assertIn("not priced", page.text)

    def test_invalid_rates_and_fees_are_refused_and_nothing_changes(self):
        pid, rid, card = self.make_new_item()
        price_url = "/builder/projects/%s/requests/%d/price" % (pid, rid)
        for fields in (
            {"unit_rate_ngn": "", "rework_fee_ngn": ""},
            {"unit_rate_ngn": "abc", "rework_fee_ngn": ""},
            {"unit_rate_ngn": "0", "rework_fee_ngn": ""},
            {"unit_rate_ngn": "-5", "rework_fee_ngn": ""},
            {"unit_rate_ngn": "1.234", "rework_fee_ngn": ""},
            {"unit_rate_ngn": "75000", "rework_fee_ngn": "1.234"},
            {"unit_rate_ngn": "75000", "rework_fee_ngn": "-10"},
        ):
            resp = self.client.post_form(price_url, {k: str(v) for k, v in fields.items()})
            self.assertEqual(resp.status, 400, (fields, resp.text))
            self.assertIn("Price refused", resp.text)
            row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
            self.assertEqual(row["status"], "draft")
            self.assertIsNone(row["amount_kobo"])
            self.assertIsNone(row["unit_rate_kobo"])
            self.assertEqual(row["fee_kobo"], 0)
        self.assertEqual(self.query("SELECT * FROM approval_links"), [])
        missing = self.client.post_form("/builder/projects/%s/requests/999/price" % pid, {"unit_rate_ngn": "10"})
        self.assertEqual(missing.status, 404)

    def test_rate_plus_optional_fee_prices_card_sends_and_receipts(self):
        pid, rid, card = self.make_new_item()
        priced = self.client.post_form(
            "/builder/projects/%s/requests/%d/price" % (pid, rid),
            {"unit_rate_ngn": "75000.50", "rework_fee_ngn": "5000"},
        )
        self.assertEqual(priced.status, 303, priced.text)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["unit_rate_kobo"], 7500050)
        self.assertEqual(row["fee_kobo"], 500000)
        self.assertEqual(row["amount_kobo"], 15500100)
        self.assertEqual(row["sendable"], 1)
        page = self.client.get(card)
        self.assertIn("NGN 155,001.00", page.text)
        self.assertIn("<tr><th>unit rate</th><td>NGN 75,000.50</td></tr>", page.text)
        self.assertIn("<tr><th>rework/chasing fee</th><td>NGN 5,000.00</td></tr>", page.text)
        self.assertIn("Send to client for approval", page.text)

        token, sent = self.send_card(card)
        wa = html.unescape(WHATSAPP_RE.search(sent.text).group(1))
        self.assertIn("NGN 155,001.00", urllib.parse.unquote(wa.split("?text=", 1)[1]))
        approval = Client(self.base).get("/approve/" + token)
        self.assertEqual(approval.status, 200)
        self.assertIn("<tr><th>Rework/chasing fee</th><td>NGN 5,000.00</td></tr>", approval.text)
        self.assertIn("<tr><th>Amount</th><td>NGN 155,001.00</td></tr>", approval.text)
        self.assertIn("<tr><th>Matched BOQ line</th><td>none (new item)</td></tr>", approval.text)
        client, decided = self.approve_token(token, "approved")
        call = self.evidence.calls[0]
        self.assertEqual(call["request"]["fee_kobo"], 500000)
        self.assertEqual(call["request"]["amount_kobo"], 15500100)
        self.assertEqual(call["decision"]["company_name"], "Chinedu Builders Ltd")
        zip_name, blob, _manifest = evidence.build_evidence_zip(call["request"], b"audio", call["decision"])
        self.assertIn("-approved.zip", zip_name)
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            price = json.loads(archive.read("price.json"))
        self.assertEqual(price["fee_kobo"], 500000)
        self.assertEqual(price["unit_rate_kobo"], 7500050)
        self.assertEqual(price["amount_kobo"], 15500100)
        self.assertEqual(price["company_name"], "Chinedu Builders Ltd")

        receipt = client.get("/receipt/%s.txt" % token)
        self.assertIn("Rework/chasing fee: NGN 5,000.00", receipt.text)
        self.assertIn("Amount: NGN 155,001.00", receipt.text)
        self.assertIn("Matched BOQ line: none (new item)", receipt.text)

    def test_blank_fee_means_no_fee(self):
        pid, rid, card = self.make_new_item()
        priced = self.client.post_form(
            "/builder/projects/%s/requests/%d/price" % (pid, rid),
            {"unit_rate_ngn": "75000", "rework_fee_ngn": ""},
        )
        self.assertEqual(priced.status, 303)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["fee_kobo"], 0)
        self.assertEqual(row["amount_kobo"], 15000000)
        page = self.client.get(card)
        self.assertIn("<tr><th>rework/chasing fee</th><td>none</td></tr>", page.text)
        self.assertIn("NGN 150,000.00", page.text)

    def test_price_refused_for_non_new_item_and_after_send(self):
        self.client.login()
        pid = self.create_project()
        self.import_boq(pid)
        rid, card = self.make_card(pid, b"a-notnew", CEMENT_TRANSCRIPT, CEMENT_40)
        resp = self.client.post_form("/builder/projects/%s/requests/%d/price" % (pid, rid), {"unit_rate_ngn": "100"})
        self.assertEqual(resp.status, 409)
        self.assertIn("draft NEW_ITEM", resp.text)

        pid2, rid2, card2 = self.make_new_item(b"a-custom2")
        self.assertEqual(
            self.client.post_form("/builder/projects/%s/requests/%d/price" % (pid2, rid2), {"unit_rate_ngn": "100"}).status,
            303,
        )
        self.send_card(card2)
        after = self.client.post_form("/builder/projects/%s/requests/%d/price" % (pid2, rid2), {"unit_rate_ngn": "200"})
        self.assertEqual(after.status, 409)
        self.assertEqual(self.query("SELECT unit_rate_kobo FROM requests WHERE id=?", (rid2,))[0]["unit_rate_kobo"], 10000)
        self.assertEqual(len(self.query("SELECT * FROM approval_links WHERE request_id=?", (rid2,))), 1)


class EditFlowTests(FeedbackWebTestCase):
    def edit_fields(self, **overrides):
        fields = {
            "item": "chandelier", "quantity": "2", "quantity_type": "additional",
            "unit": "piece", "location": "parlour", "action": "fit chandelier", "who_asked": "",
        }
        fields.update(overrides)
        return fields

    def test_edit_reruns_rules_keeps_draft_and_never_creates_link(self):
        self.client.login()
        pid = self.create_project()
        self.import_boq(pid)
        rid, card = self.make_card(pid, b"a-edit1", CEMENT_TRANSCRIPT, CEMENT_40)
        resp = self.client.post_form(card + "/edit", self.edit_fields())
        self.assertEqual(resp.status, 303, resp.text)
        self.assertEqual(resp.location, card)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["decision"], "NEW_ITEM")
        self.assertIsNone(row["amount_kobo"])
        self.assertEqual(row["sendable"], 0)
        self.assertEqual(row["transcript"], CEMENT_TRANSCRIPT)  # transcript is kept as evidence
        self.assertEqual(self.query("SELECT * FROM approval_links"), [])
        page = self.client.get(card)
        self.assertIn("NEW_ITEM", page.text)
        self.assertIn("Custom item &mdash; set a rate", page.text)
        self.assertNotIn("Send to client for approval", page.text)

        # editing back to cement re-runs rules and prices it again from the BOQ rate
        back = self.client.post_form(card + "/edit", {
            "item": "cement", "quantity": "40", "quantity_type": "additional", "unit": "bags",
            "location": "slab", "action": "add cement", "who_asked": "",
        })
        self.assertEqual(back.status, 303)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], "MORE_OF_ITEM")
        self.assertEqual(row["amount_kobo"], 34000000)
        self.assertEqual(row["sendable"], 1)
        self.assertEqual(self.query("SELECT * FROM approval_links"), [])
        page = self.client.get(card)
        self.assertIn("NGN 340,000.00", page.text)
        self.assertIn("Send to client for approval", page.text)

        # removal wording turns it into UNSURE, not sendable
        removed = self.client.post_form(card + "/edit", self.edit_fields(
            item="cement", quantity="40", unit="bags", action="remove the extra cement"))
        self.assertEqual(removed.status, 303)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], "UNSURE")
        self.assertEqual(row["sendable"], 0)
        self.assertIsNone(row["amount_kobo"])
        page = self.client.get(card)
        self.assertIn("Not sendable: unsure: clarify before pricing", page.text)

    def test_edit_resets_custom_price_and_fee(self):
        self.client.login()
        pid = self.create_project()
        self.import_boq(pid)
        chandelier = {"action": "fit chandelier", "item": "chandelier", "quantity": 2,
                      "quantity_type": "additional", "unit": "piece", "location": "parlour", "who_asked": None}
        rid, card = self.make_card(pid, b"a-edit2", "Fit two chandeliers.", chandelier)
        self.assertEqual(
            self.client.post_form("/builder/projects/%s/requests/%d/price" % (pid, rid),
                                  {"unit_rate_ngn": "75000", "rework_fee_ngn": "5000"}).status,
            303,
        )
        edited = self.client.post_form(card + "/edit", self.edit_fields(quantity="3"))
        self.assertEqual(edited.status, 303)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["decision"], "NEW_ITEM")
        self.assertEqual(row["billable_qty"], "3")
        self.assertIsNone(row["unit_rate_kobo"])
        self.assertIsNone(row["amount_kobo"])
        self.assertEqual(row["fee_kobo"], 0)
        self.assertEqual(row["sendable"], 0)
        page = self.client.get(card)
        self.assertIn("Not sendable: new item: set a unit rate first", page.text)
        self.assertIn("Custom item &mdash; set a rate", page.text)

    def test_edit_to_total_within_boq_is_in_scope(self):
        self.client.login()
        pid = self.create_project()
        self.import_boq(pid)
        rid, card = self.make_card(pid, b"a-edit3", CEMENT_TRANSCRIPT, CEMENT_40)
        resp = self.client.post_form(card + "/edit", {
            "item": "cement", "quantity": "100", "quantity_type": "total", "unit": "bags",
            "location": "slab", "action": "cement total", "who_asked": "",
        })
        self.assertEqual(resp.status, 303)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], "IN_SCOPE")
        self.assertEqual(row["amount_kobo"], 0)
        self.assertEqual(row["sendable"], 0)
        page = self.client.get(card)
        self.assertIn("in scope: within the contracted quantity", page.text)

    def test_edit_form_is_escaped(self):
        self.client.login()
        pid = self.create_project()
        self.import_boq(pid)
        xss = {"action": "add <script>alert(1)</script>", "item": "<img src=x onerror=alert(1)>",
               "quantity": 5, "quantity_type": "additional", "unit": "bags",
               "location": "slab", "who_asked": None}
        rid, card = self.make_card(pid, b"a-edit4", "Injected note", xss)
        page = self.client.get(card)
        self.assertNotIn("<script>alert(1)</script>", page.text)
        self.assertNotIn("<img src=x", page.text)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", page.text)
        self.assertEqual(page.text.count("<script"), 0)

    def test_edit_refused_after_send_and_cross_project(self):
        self.client.login()
        pid, rid, card, _token = self.prepare_sent_cement()
        refused = self.client.post_form(card + "/edit", self.edit_fields())
        self.assertEqual(refused.status, 409)
        self.assertIn("Only draft requests can be edited; this one is sent.", refused.text)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], "MORE_OF_ITEM")
        self.assertEqual(row["amount_kobo"], 34000000)

        pid2 = self.create_project("Other Site")
        cross = self.client.post_form("/builder/projects/%s/requests/%d/edit" % (pid2, rid), self.edit_fields())
        self.assertEqual(cross.status, 404)
        row_after = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row_after["decision"], "MORE_OF_ITEM")
        self.assertEqual(json.loads(row_after["extraction_json"])["item"], "cement")

    def test_edit_requires_login(self):
        self.client.login()
        pid = self.create_project()
        self.import_boq(pid)
        rid, card = self.make_card(pid, b"a-edit5", CEMENT_TRANSCRIPT, CEMENT_40)
        anon = Client(self.base)
        resp = anon.post_form(card + "/edit", self.edit_fields())
        self.assertEqual(resp.status, 401)
        self.assertEqual(anon.get(card).status, 303)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], "MORE_OF_ITEM")


class SessionSlidingTests(FeedbackWebTestCase):
    def test_activity_slides_session_and_idle_12h_expires(self):
        login = self.client.login()
        self.assertEqual(login.status, 303)
        token_hash = self.query("SELECT token_hash FROM sessions")[0]["token_hash"]
        exp0 = self.query("SELECT expires_at FROM sessions WHERE token_hash=?", (token_hash,))[0]["expires_at"]
        self.assertEqual(exp0, "2026-12-27T21:00:00+00:00")

        # 11 hours later: still valid, and the page request slides expiry forward
        self.clock.advance(hours=11)
        active = self.client.get("/builder")
        self.assertEqual(active.status, 200)
        exp1 = self.query("SELECT expires_at FROM sessions WHERE token_hash=?", (token_hash,))[0]["expires_at"]
        self.assertEqual(exp1, "2026-12-28T08:00:00+00:00")
        cookies = [html.unescape(c) for c in active.headers.get_all("Set-Cookie") or []]
        session_cookie = [c for c in cookies if "oga_session=" in c]
        self.assertEqual(len(session_cookie), 1, cookies)
        self.assertIn("Max-Age=43200", session_cookie[0])
        self.assertIn("HttpOnly", session_cookie[0])
        self.assertIn("SameSite=lax", session_cookie[0])
        self.assertNotIn("Secure", session_cookie[0])

        # another 11 hours (22h after login, 11h since last activity): still valid
        self.clock.advance(hours=11)
        still = self.client.get("/builder")
        self.assertEqual(still.status, 200)
        exp2 = self.query("SELECT expires_at FROM sessions WHERE token_hash=?", (token_hash,))[0]["expires_at"]
        self.assertEqual(exp2, "2026-12-28T19:00:00+00:00")

        # 13 hours with no activity (past the 12h idle limit): session is dead
        self.clock.advance(hours=13)
        expired = self.client.get("/builder")
        self.assertEqual(expired.status, 303)
        self.assertEqual(expired.location, "/builder/login")
        self.assertEqual(self.client.get("/builder").location, "/builder/login")

    def test_exact_12h_idle_is_expired(self):
        self.client.login()
        self.clock.advance(hours=12)
        self.assertEqual(self.client.get("/builder").status, 303)
        self.assertEqual(self.client.get("/builder").location, "/builder/login")

    def test_approve_and_receipt_requests_never_slide_builder_session(self):
        self.client.login()
        pid = self.create_project()
        self.import_boq(pid)
        _rid, card = self.make_card(pid, b"a-slide", CEMENT_TRANSCRIPT, CEMENT_40)
        token, _sent = self.send_card(card)
        token_hash = self.query("SELECT token_hash FROM sessions")[0]["token_hash"]
        before = self.query("SELECT expires_at FROM sessions WHERE token_hash=?", (token_hash,))[0]["expires_at"]
        self.clock.advance(hours=5)
        client = Client(self.base)
        self.assertEqual(client.get("/approve/" + token).status, 200)
        self.assertEqual(client.get("/static/recorder.js").status, 200)
        self.assertEqual(client.get("/builder/login").status, 200)
        after = self.query("SELECT expires_at FROM sessions WHERE token_hash=?", (token_hash,))[0]["expires_at"]
        self.assertEqual(before, after)
        # the builder's own cookie was not refreshed by another client's requests
        self.clock.advance(hours=7)
        self.assertEqual(self.client.get("/builder").status, 303)

    def test_secure_cookie_flag_when_https_forwarded(self):
        fresh = Client(self.base)
        body = urllib.parse.urlencode({"passcode": PASSCODE}).encode()
        direct = fresh.request(
            "POST", "/builder/login", data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(direct.status, 303)
        cookies = [html.unescape(c) for c in direct.headers.get_all("Set-Cookie") or []]
        login_cookie = [c for c in cookies if "oga_session=" in c][0]
        self.assertIn("HttpOnly", login_cookie)
        self.assertNotIn("Secure", login_cookie)

        # behind the HTTPS proxy the refreshed session cookie carries Secure
        refreshed = fresh.get("/builder", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(refreshed.status, 200)
        cookies2 = [html.unescape(c) for c in refreshed.headers.get_all("Set-Cookie") or []]
        refresh_cookie = [c for c in cookies2 if "oga_session=" in c]
        self.assertEqual(len(refresh_cookie), 1, cookies2)
        self.assertIn("Secure", refresh_cookie[0])
        self.assertIn("HttpOnly", refresh_cookie[0])
        self.assertIn("SameSite=lax", refresh_cookie[0])

        # a fresh login behind the HTTPS proxy is Secure right away
        proxied = Client(self.base)
        login = proxied.request(
            "POST", "/builder/login", data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded", "X-Forwarded-Proto": "https"},
        )
        self.assertEqual(login.status, 303)
        cookies3 = [html.unescape(c) for c in login.headers.get_all("Set-Cookie") or []]
        proxied_cookie = [c for c in cookies3 if "oga_session=" in c][0]
        self.assertIn("Secure", proxied_cookie)
        self.assertIn("HttpOnly", proxied_cookie)

    def test_wrong_passcode_still_refused_without_session(self):
        fresh = Client(self.base)
        resp = fresh.login("wrong-passcode")
        self.assertEqual(resp.status, 401)
        self.assertIn("Wrong passcode", resp.text)
        self.assertEqual(self.query("SELECT * FROM sessions"), [])
        self.assertEqual(fresh.get("/builder").status, 303)


if __name__ == "__main__":
    unittest.main(verbosity=2)
