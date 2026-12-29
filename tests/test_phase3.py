"""Offline tests for the Phase 3 financial-correctness and demo fixes.

Covers: concurrent/duplicate total-quantity drafts (recompute at send and at
approval in one transaction, one pending total per BOQ line), gateway error
sanitization (pages, DB rows, fallback reasons), removal phrases in the action
and in the transcript, the /try sample voice note with client and receipt
previews in plain words, builder-chosen client audio sharing (default off,
transcript always hidden) and CSRF tokens on builder POSTs.

All Deepgram/Gemini/Box/Pinecone calls are replaced by in-memory fakes; no
live API call is made.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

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

try:
    from tests.test_submission_fixes import SOCKET_BOQ, SOCKET_ORIGINAL_TOTAL, make_extraction, _line
except ImportError:  # unittest discover -s tests
    from test_submission_fixes import SOCKET_BOQ, SOCKET_ORIGINAL_TOTAL, make_extraction, _line

import boq  # noqa: E402
import gateway  # noqa: E402
import rules  # noqa: E402
import store  # noqa: E402

if HAVE_WEB:
    import app as app_module  # noqa: E402

SAMPLE_VOICE_PATH = PROJECT_ROOT / "static" / "sample-voice.wav"
SAMPLE_TRANSCRIPT = "Client wants fifteen extra boxes of floor tiles for the living room."
SAMPLE_EXTRACTION = make_extraction("floor tiles", 15, "additional", "boxes", "add floor tiles", "living room", "client")

REMOVAL_PHRASES = (
    "We go use five bags less",
    "Forget the five bags of cement",
    "Make we no buy that five bags cement",
    "Oga say we no add two sockets again",
)


class GatewaySanitizeUnitTests(unittest.TestCase):
    def test_sanitize_text_masks_url_conn_id_and_provider_body(self):
        raw = ("POST https://gw.example/connectors/conn_int_abc123/deepgram -> HTTP 502: "
               "<html>provider-secret-body</html>")
        cleaned = gateway.sanitize_text(raw)
        self.assertIn("HTTP 502", cleaned)
        self.assertIn("[gateway]", cleaned)
        for leak in ("gw.example", "conn_int_abc123", "provider-secret-body", "<html>"):
            self.assertNotIn(leak, cleaned, leak)

    def test_sanitize_text_masks_ip_and_internal_hosts(self):
        for raw, leak in (
            ("dial tcp 10.20.30.40:8080: i/o timeout", "10.20.30.40"),
            ("connect ECONNREFUSED 192.168.1.20", "192.168.1.20"),
            ("lookup api.deepgram.internal:443: no such host", "api.deepgram.internal"),
            ("dial localhost:9000: connection refused", "localhost"),
            ("proxy 127.0.0.1:3128 refused", "127.0.0.1"),
        ):
            cleaned = gateway.sanitize_text(raw)
            self.assertIn("[address]", cleaned, raw)
            self.assertNotIn(leak, cleaned, raw)

    def test_sanitize_text_masks_secrets_and_trailing_json_body(self):
        cleaned = gateway.sanitize_text(
            'Authorization: Bearer sk-live-abcdef123456 api_key=supersecret {"error": "provider-detail"}'
        )
        self.assertNotIn("sk-live-abcdef123456", cleaned)
        self.assertNotIn("supersecret", cleaned)
        self.assertNotIn("provider-detail", cleaned)
        self.assertNotIn("{", cleaned)
        self.assertIn("[redacted]", cleaned)

    def test_sanitize_text_is_idempotent_bounded_and_safe_for_empty(self):
        samples = [
            "POST https://gw.example/x -> HTTP 401: Unauthorized",
            "dial tcp 10.0.0.5:80 refused",
            "Bearer abc.def.ghi key=xyz",
            "plain message",
            "",
            None,
            "x" * 1000,
        ]
        for raw in samples:
            once = gateway.sanitize_text(raw)
            self.assertEqual(gateway.sanitize_text(once), once, raw)
            self.assertLessEqual(len(once), 300, raw)
        self.assertEqual(gateway.sanitize_text(""), "")

    def test_gateway_error_always_sanitizes_its_message(self):
        exc = gateway.GatewayError(
            502, 'POST https://gw.example/connectors/conn_9/run -> HTTP 502: {"detail": "body-leak"}'
        )
        self.assertIn("HTTP 502", exc.message)
        self.assertIn("[gateway]", exc.message)
        for leak in ("gw.example", "conn_9", "body-leak"):
            self.assertNotIn(leak, exc.message, leak)
            self.assertNotIn(leak, str(exc), leak)


class RemovalPhraseUnitTests(unittest.TestCase):
    def setUp(self):
        self.lines = [
            _line(1, "Socket outlet", "piece", 8, 5000),
            _line(2, "Cement (50kg bag)", "bag", 200, 8500),
        ]

    def test_removal_phrases_in_action_are_unsure_never_priced(self):
        for phrase in REMOVAL_PHRASES:
            for item, qty, unit in (("cement", 5, "bags"), ("sockets", 2, "pieces")):
                d = rules.decide(
                    make_extraction(item, qty, "additional", unit, phrase),
                    self.lines, transcript="We need %d %s for the wall." % (qty, unit),
                )
                label = (phrase, item)
                self.assertEqual(d["decision"], rules.UNSURE, label)
                self.assertIsNone(d["amount_kobo"], label)
                self.assertIsNone(d["unit_rate_kobo"], label)
                self.assertFalse(d["sendable"], label)
                self.assertIn("remove, return or change", d["reason"], label)
                self.assertIn("in the action", d["reason"], label)

    def test_removal_phrases_in_transcript_are_unsure_never_priced(self):
        for phrase in REMOVAL_PHRASES:
            for action in (None, "add cement"):
                d = rules.decide(
                    make_extraction("cement", 5, "additional", "bags", action),
                    self.lines, transcript=phrase,
                )
                label = (phrase, action)
                self.assertEqual(d["decision"], rules.UNSURE, label)
                self.assertIsNone(d["amount_kobo"], label)
                self.assertIsNone(d["unit_rate_kobo"], label)
                self.assertFalse(d["sendable"], label)
                self.assertIn("remove, return or change", d["reason"], label)
                self.assertIn("in the transcript", d["reason"], label)

    def test_normal_addition_is_still_priced(self):
        d = rules.decide(
            make_extraction("cement", 5, "additional", "bags", "add cement"),
            self.lines, transcript="We need five more bags of cement for the wall.",
        )
        self.assertEqual(d["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(d["amount_kobo"], 5 * 850000)
        self.assertTrue(d["sendable"])


class StoreLedgerUnitTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "ledger.sqlite3"
        store.init_db(self.db_path)
        self.now = datetime(2026, 12, 27, 9, 0, 0, tzinfo=timezone.utc)
        self.conn = store.connect(self.db_path)
        self.pid = store.create_project(self.conn, "Ledger Site", self.now)
        store.import_boq(self.conn, self.pid, boq.parse_boq_csv(SOCKET_BOQ))

    def tearDown(self):
        self.conn.close()
        self._tmp.cleanup()

    @staticmethod
    def recompute(conn, req):
        extraction = json.loads(req.get("extraction_json") or "{}")
        boq_lines = store.list_boq(conn, req["project_id"])
        forced = None
        if req.get("matched_line_no") is not None:
            forced = next(
                (line for line in boq_lines if int(line["line_no"]) == int(req["matched_line_no"])), None
            )
        return rules.decide(
            extraction, boq_lines, transcript=req.get("transcript") or "",
            approved_extras=store.approved_extras_by_line(conn, req["project_id"]),
            forced_line=forced,
        )

    def _total_request(self, qty):
        transcript = "Make it %d total sockets." % qty
        extraction = make_extraction("sockets", qty, "total", "pieces", "make it total")
        decision = rules.decide(
            extraction, store.list_boq(self.conn, self.pid), transcript=transcript,
            approved_extras=store.approved_extras_by_line(self.conn, self.pid),
        )
        return store.create_request(
            self.conn, self.pid, audio_name="n.wav", audio_path="uploads/%s/n.wav" % self.pid,
            transcript=transcript, extraction=extraction, keyword_matches=[],
            decision=decision, now=self.now,
        )

    def test_concurrent_send_request_on_two_connections_allows_one_pending_total(self):
        rid1 = self._total_request(10)
        rid2 = self._total_request(10)
        c1, c2 = store.connect(self.db_path), store.connect(self.db_path)
        barrier = threading.Barrier(2)
        out = {}

        def fire(name, conn, rid):
            barrier.wait(timeout=10)
            try:
                res = store.send_request(conn, self.pid, rid, self.now, recompute=self.recompute)
                out[name] = ("ok", res["link_id"])
            except store.StoreError as exc:
                out[name] = (type(exc).__name__, str(exc))

        threads = [
            threading.Thread(target=fire, args=("a", c1, rid1)),
            threading.Thread(target=fire, args=("b", c2, rid2)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        c1.close()
        c2.close()
        self.assertEqual(sorted(v[0] for v in out.values()), ["ConflictError", "ok"], out)
        refused = next(v[1] for v in out.values() if v[0] == "ConflictError")
        self.assertIn("already waiting for the client's decision on BOQ line 1", refused)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM approval_links").fetchone()[0], 1)
        sent = self.conn.execute("SELECT id FROM requests WHERE status='sent'").fetchall()
        self.assertEqual(len(sent), 1)

    def test_send_refreshes_stale_quote_and_keeps_draft(self):
        rid1 = self._total_request(10)
        rid2 = self._total_request(10)
        link1 = store.send_request(self.conn, self.pid, rid1, self.now, recompute=self.recompute)
        with self.assertRaises(store.ConflictError) as caught:
            store.send_request(self.conn, self.pid, rid2, self.now, recompute=self.recompute)
        self.assertIn("already waiting", str(caught.exception))
        self.assertEqual(store.get_request(self.conn, self.pid, rid2)["status"], "draft")

        store.claim_link(
            self.conn, link1["token"], "approved", self.now, client_name="Ada Client", recompute=self.recompute
        )
        self.assertEqual(store.approved_extras_by_line(self.conn, self.pid), {1: Decimal("2")})
        with self.assertRaises(store.QuoteChangedError) as stale:
            store.send_request(self.conn, self.pid, rid2, self.now, recompute=self.recompute)
        self.assertEqual(stale.exception.old_amount_kobo, 1000000)
        self.assertEqual(stale.exception.new_amount_kobo, 0)
        self.assertEqual(stale.exception.fresh["decision"], "IN_SCOPE")
        row2 = store.get_request(self.conn, self.pid, rid2)
        self.assertEqual(row2["status"], "draft")
        self.assertEqual(row2["decision"], "IN_SCOPE")
        self.assertEqual(row2["amount_kobo"], 0)
        self.assertEqual(row2["sendable"], 0)
        self.assertIn("covered quantity 10 (BOQ 8 + approved extras 2)", row2["reason"])
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM approval_links WHERE request_id=?", (rid2,)).fetchone()[0], 0
        )
        self.assertEqual(store.project_totals(self.conn, self.pid)["approved_extras_kobo"], 1000000)

    def test_claim_link_recomputes_and_refuses_stale_approval(self):
        rid1 = self._total_request(10)
        rid2 = self._total_request(10)
        link1 = store.send_request(self.conn, self.pid, rid1, self.now, recompute=self.recompute)
        token2 = "legacy-token-for-store-test-1234567890"
        with store.transaction(self.conn):
            self.conn.execute("UPDATE requests SET status='sent' WHERE id=?", (rid2,))
            self.conn.execute(
                "INSERT INTO approval_links (request_id, project_id, token_hash, created_at, expires_at)"
                " VALUES (?,?,?,?,?)",
                (rid2, self.pid, store.hash_token(token2), store.iso(self.now),
                 store.iso(self.now + timedelta(hours=72))),
            )
        store.claim_link(
            self.conn, link1["token"], "approved", self.now, client_name="Ada Client", recompute=self.recompute
        )
        with self.assertRaises(store.LinkStale) as stale:
            store.claim_link(
                self.conn, token2, "approved", self.now, client_name="Ada Client", recompute=self.recompute
            )
        self.assertEqual(stale.exception.fresh["decision"], "IN_SCOPE")
        row2 = store.get_request(self.conn, self.pid, rid2)
        self.assertEqual(row2["status"], "draft")
        self.assertEqual(row2["decision"], "IN_SCOPE")
        self.assertEqual(row2["amount_kobo"], 0)
        link_row = self.conn.execute(
            "SELECT used_at, decision, expires_at FROM approval_links WHERE request_id=?", (rid2,)
        ).fetchone()
        self.assertIsNone(link_row["used_at"])
        self.assertIsNone(link_row["decision"])
        self.assertEqual(link_row["expires_at"], store.iso(self.now))
        self.assertEqual(store.project_totals(self.conn, self.pid)["approved_extras_kobo"], 1000000)


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class Phase3WebTests(FeedbackWebTestCase):
    def setup_sockets(self, name="Ledger Site"):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project(name)
        self.assertEqual(self.import_boq(pid, SOCKET_BOQ).status, 303)
        return pid

    def row(self, rid):
        return self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]

    def links(self, rid):
        return self.query("SELECT * FROM approval_links WHERE request_id=? ORDER BY id", (rid,))

    def query_exec(self, sql, params=()):
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute(sql, params)
            conn.commit()
        finally:
            conn.close()

    def total_card(self, pid, audio, qty, name="sockets", unit="pieces"):
        return self.make_card(
            pid, audio, "Make it %d total %s." % (qty, name),
            make_extraction(name, qty, "total", unit, "make it total"),
        )

    def raw_post(self, path, fields, client=None):
        client = client or self.client
        body = urllib.parse.urlencode(fields).encode("utf-8")
        return client.request(
            "POST", path, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}
        )

    def raw_multipart(self, path, files, client=None):
        client = client or self.client
        content_type, body = gateway.encode_multipart(fields=[], files=files)
        return client.request("POST", path, data=body, headers={"Content-Type": content_type})

    # 1. double billing / concurrent total-quantity drafts ------------------

    def test_two_total_ten_drafts_never_bill_twice(self):
        pid = self.setup_sockets()
        rid1, card1 = self.total_card(pid, b"p3-tot-1", 10)
        rid2, card2 = self.total_card(pid, b"p3-tot-2", 10)
        for rid in (rid1, rid2):
            row = self.row(rid)
            self.assertEqual(row["decision"], "MORE_OF_ITEM")
            self.assertEqual(row["billable_qty"], "2")
            self.assertEqual(row["amount_kobo"], 1000000)
            self.assertEqual(row["status"], "draft")

        token1, sent1 = self.send_card(card1)
        self.assertIn("The voice note is not shared with the client.", sent1.text)

        # the second total-10 draft is refused: one pending total per BOQ line
        refused = self.client.post_form(card2 + "/send", {})
        self.assertEqual(refused.status, 409, refused.text)
        self.assertIn("Send refused", refused.text)
        self.assertIn(
            "request #%d is already waiting for the client&#x27;s decision on BOQ line 1" % rid1, refused.text
        )
        self.assertIn("only one total-quantity request per BOQ line can be waiting at a time", refused.text)
        self.assertEqual(self.row(rid2)["status"], "draft")
        self.assertEqual(self.row(rid2)["sendable"], 1)
        self.assertEqual(self.links(rid2), [])
        self.assertEqual(len(self.evidence.calls), 0)

        client = Client(self.base)
        decided = client.post_form("/approve/" + token1, {"decision": "approved", "client_name": "Ada Client"})
        self.assertEqual(decided.status, 200, decided.text)
        self.assertIn("Approval recorded", decided.text)
        self.assertEqual(self.row(rid1)["status"], "approved")
        self.assertEqual(len(self.evidence.calls), 1)
        self.assertEqual(self.evidence.calls[0]["request"]["amount_kobo"], 1000000)
        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 10,000.00</td>", dashboard)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 2,825,250.00</td>", dashboard)

        # sending the second draft now recomputes against the approved extra
        stale = self.client.post_form(card2 + "/send", {})
        self.assertEqual(stale.status, 409, stale.text)
        self.assertIn("Price changed", stale.text)
        self.assertIn("was NGN 10,000.00, now NGN 0.00", stale.text)
        self.assertIn("The draft now says: IN_SCOPE (amount NGN 0.00)", stale.text)
        self.assertIn("Nothing was sent", stale.text)
        row2 = self.row(rid2)
        self.assertEqual(row2["status"], "draft")
        self.assertEqual(row2["decision"], "IN_SCOPE")
        self.assertEqual(row2["amount_kobo"], 0)
        self.assertEqual(row2["billable_qty"], "0")
        self.assertEqual(row2["sendable"], 0)
        self.assertIn("covered quantity 10 (BOQ 8 + approved extras 2)", row2["reason"])
        self.assertEqual(self.links(rid2), [])
        self.assertEqual(len(self.evidence.calls), 1)
        again = self.client.post_form(card2 + "/send", {})
        self.assertEqual(again.status, 409, again.text)
        self.assertIn("Send refused", again.text)
        self.assertEqual(len(self.evidence.calls), 1)
        card2_page = self.client.get(card2)
        self.assertIn("IN_SCOPE", card2_page.text)
        self.assertIn("covered quantity 10 (BOQ 8 + approved extras 2)", card2_page.text)

        # a later total-12 draft charges only the 2 sockets beyond covered 10, once
        rid3, card3 = self.total_card(pid, b"p3-tot-3", 12)
        page3 = self.client.get(card3)
        self.assertIn("exceeds covered quantity 10 (BOQ 8 + approved extras 2) on line 1 by 2", page3.text)
        token3, _sent3 = self.send_card(card3)
        _c3, resp3 = self.approve_token(token3, "approved", "Ada Client")
        self.assertIn("Approval recorded", resp3.text)
        row3 = self.row(rid3)
        self.assertEqual(row3["status"], "approved")
        self.assertEqual(row3["billable_qty"], "2")
        self.assertEqual(row3["amount_kobo"], 1000000)
        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 20,000.00</td>", dashboard)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 2,835,250.00</td>", dashboard)
        approved_rows = self.query(
            "SELECT id FROM requests WHERE project_id=? AND status='approved' ORDER BY id", (pid,)
        )
        self.assertEqual([r["id"] for r in approved_rows], [rid1, rid3])
        self.assertEqual(len(self.evidence.calls), 2)

        rid4, _card4 = self.total_card(pid, b"p3-tot-4", 12)
        row4 = self.row(rid4)
        self.assertEqual(row4["decision"], "IN_SCOPE")
        self.assertEqual(row4["amount_kobo"], 0)
        self.assertIn("covered quantity 12 (BOQ 8 + approved extras 4)", row4["reason"])

    def test_near_simultaneous_sends_of_two_total_drafts_create_only_one_link(self):
        pid = self.setup_sockets()
        rid1, card1 = self.total_card(pid, b"p3-race-1", 10)
        rid2, card2 = self.total_card(pid, b"p3-race-2", 10)
        c1, c2 = Client(self.base), Client(self.base)
        self.assertEqual(c1.login().status, 303)
        self.assertEqual(c2.login().status, 303)
        barrier = threading.Barrier(2)
        results = {}

        def fire(name, client, card):
            barrier.wait(timeout=10)
            resp = client.post_form(card + "/send", {})
            results[name] = (resp.status, resp.text)

        threads = [
            threading.Thread(target=fire, args=("a", c1, card1)),
            threading.Thread(target=fire, args=("b", c2, card2)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        statuses = sorted(status for status, _text in results.values())
        self.assertEqual(statuses, [200, 409], {k: (v[0], v[1][:300]) for k, v in results.items()})
        loser = next(text for status, text in results.values() if status == 409)
        self.assertIn("only one total-quantity request per BOQ line can be waiting at a time", loser)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM approval_links")[0]["n"], 1)
        sent_rows = self.query("SELECT id FROM requests WHERE project_id=? AND status='sent'", (pid,))
        self.assertEqual(len(sent_rows), 1)
        self.assertEqual(
            sorted(self.row(rid)[ "status"] for rid in (rid1, rid2)), ["draft", "sent"]
        )
        self.assertEqual(len(self.evidence.calls), 0)

    def test_near_simultaneous_approvals_of_legacy_total_links_charge_once(self):
        pid = self.setup_sockets()
        rid1, card1 = self.total_card(pid, b"p3-appr-1", 10)
        token1, _sent = self.send_card(card1)

        # legacy bad state from before the fix: a second total-10 also sent
        rid2, card2 = self.total_card(pid, b"p3-appr-2", 10)
        dup_token = "legacy-dup-token-" + "x" * 24
        self.query_exec("UPDATE requests SET status='sent' WHERE id=?", (rid2,))
        self.query_exec(
            "INSERT INTO approval_links (request_id, project_id, token_hash, created_at, expires_at)"
            " VALUES (?,?,?,?,?)",
            (rid2, pid, store.hash_token(dup_token), store.iso(self.clock()),
             store.iso(self.clock() + timedelta(hours=72))),
        )
        self.assertEqual(Client(self.base).get("/approve/" + dup_token).status, 200)

        c1, c2 = Client(self.base), Client(self.base)
        barrier = threading.Barrier(2)
        results = {}

        def fire(name, client, token):
            barrier.wait(timeout=10)
            resp = client.post_form("/approve/" + token, {"decision": "approved", "client_name": "Ada Client"})
            results[name] = (token, resp.status, resp.text)

        threads = [
            threading.Thread(target=fire, args=("a", c1, token1)),
            threading.Thread(target=fire, args=("b", c2, dup_token)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        statuses = sorted(r[1] for r in results.values())
        self.assertEqual(statuses, [200, 409], {k: (v[1], v[2][:300]) for k, v in results.items()})
        winner_tok, _ws, winner_text = next(r for r in results.values() if r[1] == 200)
        loser_tok, _ls, loser_text = next(r for r in results.values() if r[1] == 409)
        self.assertIn("Approval recorded", winner_text)
        self.assertIn("The amount changed while this link was waiting", loser_text)
        self.assertIn("Nothing was approved and nothing was charged", loser_text)
        self.assertIn("not priced", loser_text)

        # exactly one approval, one evidence upload, extras counted once
        approved = [rid for rid in (rid1, rid2) if self.row(rid)["status"] == "approved"]
        self.assertEqual(len(approved), 1)
        loser_rid = rid1 if loser_tok == token1 else rid2
        self.assertNotEqual(loser_rid, approved[0])
        row_loser = self.row(loser_rid)
        self.assertEqual(row_loser["status"], "draft")
        self.assertEqual(row_loser["decision"], "IN_SCOPE")
        self.assertEqual(row_loser["amount_kobo"], 0)
        self.assertEqual(row_loser["sendable"], 0)
        self.assertEqual(row_loser["evidence_status"], "none")
        self.assertEqual(len(self.evidence.calls), 1)
        self.assertEqual(self.evidence.calls[0]["request"]["id"], approved[0])
        links = self.links(loser_rid)
        self.assertEqual(len(links), 1)
        self.assertIsNone(links[0]["used_at"])
        self.assertIsNone(links[0]["decision"])
        self.assertEqual(links[0]["expires_at"], store.iso(self.clock()))

        cancelled = Client(self.base).get("/approve/" + loser_tok)
        self.assertEqual(cancelled.status, 410, cancelled.text)
        self.assertIn("Link cancelled", cancelled.text)
        self.assertIn("Nothing was approved and nothing was charged", cancelled.text)
        replay = Client(self.base).post_form(
            "/approve/" + loser_tok, {"decision": "approved", "client_name": "Ada Client"}
        )
        self.assertEqual(replay.status, 410, replay.text)
        self.assertEqual(len(self.evidence.calls), 1)

        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 10,000.00</td>", dashboard)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 2,825,250.00</td>", dashboard)
        again = self.client.post_form("/builder/projects/%s/requests/%d/send" % (pid, loser_rid), {})
        self.assertEqual(again.status, 409, again.text)
        self.assertIn("Send refused", again.text)

    def test_approval_refused_when_price_changed_while_link_waited(self):
        pid = self.setup_sockets()
        rid_tot, card_tot = self.total_card(pid, b"p3-stale-tot", 10)
        token_tot, _ = self.send_card(card_tot)
        rid_add, card_add = self.make_card(
            pid, b"p3-stale-add", "Add two extra sockets.",
            make_extraction("sockets", 2, "additional", "pieces", "add sockets"),
        )
        token_add, _ = self.send_card(card_add)
        self.approve_token(token_add, "approved", "Ada Client")
        self.assertEqual(len(self.evidence.calls), 1)

        client = Client(self.base)
        view = client.get("/approve/" + token_tot)  # opening never approves
        self.assertEqual(view.status, 200, view.text)
        self.assertIn("NGN 10,000.00", view.text)
        self.assertEqual(self.row(rid_tot)["status"], "sent")

        stale = client.post_form("/approve/" + token_tot, {"decision": "approved", "client_name": "Ada Client"})
        self.assertEqual(stale.status, 409, stale.text)
        self.assertIn("The amount changed while this link was waiting", stale.text)
        self.assertIn("so this approval was refused", stale.text)
        self.assertIn("Nothing was approved and nothing was charged", stale.text)
        self.assertIn("went back to the builder as a draft with the updated amount (not priced)", stale.text)
        self.assertIn("This link can no longer be used.", stale.text)
        row = self.row(rid_tot)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["decision"], "IN_SCOPE")
        self.assertEqual(row["amount_kobo"], 0)
        self.assertEqual(row["sendable"], 0)
        self.assertEqual(row["evidence_status"], "none")
        self.assertIn("covered quantity 10 (BOQ 8 + approved extras 2)", row["reason"])
        self.assertEqual(len(self.evidence.calls), 1)  # no upload for the refused approval
        links = self.links(rid_tot)
        self.assertEqual(len(links), 1)
        self.assertIsNone(links[0]["used_at"])
        self.assertIsNone(links[0]["decision"])
        self.assertEqual(links[0]["expires_at"], store.iso(self.clock()))

        cancelled = client.get("/approve/" + token_tot)
        self.assertEqual(cancelled.status, 410, cancelled.text)
        self.assertIn("Link cancelled", cancelled.text)
        replay = client.post_form("/approve/" + token_tot, {"decision": "rejected", "client_name": "Ada Client"})
        self.assertEqual(replay.status, 410, replay.text)
        self.assertEqual(len(self.evidence.calls), 1)

        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 10,000.00</td>", dashboard)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 2,825,250.00</td>", dashboard)
        card_page = self.client.get(card_tot)
        self.assertIn("IN_SCOPE", card_page.text)
        self.assertIn("covered quantity 10 (BOQ 8 + approved extras 2)", card_page.text)
        self.assertNotIn("Send to client for approval", card_page.text)

    def test_rejection_is_never_re_priced(self):
        pid = self.setup_sockets()
        rid_tot, card_tot = self.total_card(pid, b"p3-rej-tot", 10)
        token_tot, _ = self.send_card(card_tot)
        rid_add, card_add = self.make_card(
            pid, b"p3-rej-add", "Add two extra sockets.",
            make_extraction("sockets", 2, "additional", "pieces", "add sockets"),
        )
        token_add, _ = self.send_card(card_add)
        self.approve_token(token_add, "approved", "Ada Client")

        rejected = Client(self.base).post_form(
            "/approve/" + token_tot, {"decision": "rejected", "client_name": "Ada Client"}
        )
        self.assertEqual(rejected.status, 200, rejected.text)
        self.assertIn("Rejection recorded", rejected.text)
        self.assertEqual(self.row(rid_tot)["status"], "rejected")
        self.assertEqual(len(self.evidence.calls), 2)
        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 10,000.00</td>", dashboard)
        self.assertIn("<th>New Contract Sum</th><td class='amount'>NGN 2,825,250.00</td>", dashboard)

    def test_resend_rechecks_quote_and_returns_stale_request_to_draft(self):
        pid = self.setup_sockets()
        rid_total, card_total = self.total_card(pid, b"p3-resend-tot", 10)
        token_total, _ = self.send_card(card_total)
        rid_add, card_add = self.make_card(
            pid, b"p3-resend-add", "Add two extra sockets.",
            make_extraction("sockets", 2, "additional", "pieces", "add sockets"),
        )
        token_add, _ = self.send_card(card_add)
        _c, resp_add = self.approve_token(token_add, "approved", "Ada Client")
        self.assertIn("Approval recorded", resp_add.text)
        self.assertEqual(len(self.evidence.calls), 1)

        self.clock.advance(minutes=30)
        resent = self.client.post_form(card_total + "/resend", {})
        self.assertEqual(resent.status, 409, resent.text)
        self.assertIn("Price changed", resent.text)
        self.assertIn("went back to draft", resent.text)
        self.assertIn("its earlier link was cancelled and no new link was made", resent.text)
        self.assertIn("was NGN 10,000.00, now NGN 0.00", resent.text)
        row = self.row(rid_total)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["decision"], "IN_SCOPE")
        self.assertEqual(row["amount_kobo"], 0)
        self.assertEqual(row["sendable"], 0)
        links = self.links(rid_total)
        self.assertEqual(len(links), 1)  # no new link was made
        self.assertEqual(links[0]["expires_at"], store.iso(self.clock()))
        old = Client(self.base).get("/approve/" + token_total)
        self.assertEqual(old.status, 410, old.text)
        self.assertIn("Link cancelled", old.text)
        self.assertIn("Nothing was approved and nothing was charged", old.text)
        old_post = Client(self.base).post_form(
            "/approve/" + token_total, {"decision": "approved", "client_name": "Ada Client"}
        )
        self.assertEqual(old_post.status, 410, old_post.text)
        self.assertEqual(len(self.evidence.calls), 1)
        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 10,000.00</td>", dashboard)
        again = self.client.post_form(card_total + "/resend", {})
        self.assertEqual(again.status, 409, again.text)
        self.assertIn("Resend refused", again.text)

    def test_reject_and_expiry_free_the_pending_total_slot(self):
        pid = self.setup_sockets()
        rid1, card1 = self.total_card(pid, b"p3-free-1", 10)
        rid2, card2 = self.total_card(pid, b"p3-free-2", 10)
        rid3, card3 = self.total_card(pid, b"p3-free-3", 10)
        token1, _ = self.send_card(card1)

        rejected = Client(self.base).post_form(
            "/approve/" + token1, {"decision": "rejected", "client_name": "Ada Client"}
        )
        self.assertEqual(rejected.status, 200, rejected.text)
        self.assertIn("Rejection recorded", rejected.text)
        self.assertEqual(self.row(rid1)["status"], "rejected")
        self.assertEqual(len(self.evidence.calls), 1)
        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 0.00</td>", dashboard)
        # a rejected total does not cover anything: the next draft still charges 2
        self.assertEqual(self.row(rid2)["amount_kobo"], 1000000)
        token2, _ = self.send_card(card2)
        blocked = self.client.post_form(card3 + "/send", {})
        self.assertEqual(blocked.status, 409, blocked.text)
        self.assertIn("request #%d is already waiting" % rid2, blocked.text)

        # after 72h the waiting link expires and frees the slot
        self.clock.advance(hours=73)
        self.assertEqual(self.client.login().status, 303)  # the 12h session expired too
        expired = Client(self.base).get("/approve/" + token2)
        self.assertEqual(expired.status, 410, expired.text)
        self.assertIn("expired", expired.text.lower())
        expired_post = Client(self.base).post_form(
            "/approve/" + token2, {"decision": "approved", "client_name": "Ada Client"}
        )
        self.assertEqual(expired_post.status, 410, expired_post.text)
        token3, _ = self.send_card(card3)
        self.assertEqual(self.row(rid3)["status"], "sent")
        self.assertEqual(len(self.evidence.calls), 1)
        _c, ok3 = self.approve_token(token3, "approved", "Ada Client")
        self.assertIn("Approval recorded", ok3.text)
        self.assertEqual(self.row(rid3)["status"], "approved")
        self.assertEqual(len(self.evidence.calls), 2)
        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 10,000.00</td>", dashboard)

    def test_edit_pick_resend_send_after_approval_are_refused_and_totals_unchanged(self):
        pid = self.setup_sockets()
        rid, card = self.total_card(pid, b"p3-edit-1", 10)
        token, _ = self.send_card(card)
        self.approve_token(token, "approved", "Ada Client")
        dashboard_line = "<th>Approved Extras</th><td class='amount'>NGN 10,000.00</td>"
        self.assertIn(dashboard_line, self.client.get("/builder/projects/%s" % pid).text)

        edit = self.client.post_form(card + "/edit", {
            "item": "sockets", "quantity": "20", "quantity_type": "total",
            "unit": "pieces", "location": "", "action": "make it total", "who_asked": "",
        })
        self.assertEqual(edit.status, 409, edit.text)
        self.assertIn("Only draft requests can be edited", edit.text)
        pick = self.client.post_form(card + "/pick", {"line_no": "1"})
        self.assertEqual(pick.status, 409, pick.text)
        resend = self.client.post_form(card + "/resend", {})
        self.assertEqual(resend.status, 409, resend.text)
        self.assertIn("Resend refused", resend.text)
        send = self.client.post_form(card + "/send", {})
        self.assertEqual(send.status, 409, send.text)
        self.assertIn("Send refused", send.text)
        self.assertIn("not draft", send.text)

        row = self.row(rid)
        self.assertEqual(row["status"], "approved")
        self.assertEqual(row["amount_kobo"], 1000000)
        self.assertEqual(row["billable_qty"], "2")
        self.assertEqual(row["matched_line_no"], 1)
        self.assertEqual(len(self.evidence.calls), 1)
        self.assertEqual(len(self.links(rid)), 1)
        self.assertIn(dashboard_line, self.client.get("/builder/projects/%s" % pid).text)
        rid2, _card2 = self.total_card(pid, b"p3-edit-2", 10)
        self.assertEqual(self.row(rid2)["decision"], "IN_SCOPE")
        self.assertEqual(self.row(rid2)["amount_kobo"], 0)

    # 2. gateway error sanitization -----------------------------------------

    def test_gateway_errors_and_search_fallback_are_sanitized_in_pages_and_db(self):
        pid = self.setup_sockets()
        leaks = ("gw.example", "conn_secret9", "provider-body-leak", "10.20.30.40", "deepgram.internal")

        # 1) /try: gateway error text is masked on the page
        anon = Client(self.base)
        raw_voice = ("POST https://gw.example/connectors/conn_secret9/listen -> HTTP 502: "
                     '{"err":"provider-body-leak"} at 10.20.30.40 (api.deepgram.internal)')
        self.voice.add(b"p3-leak-voice", "leak", gateway.GatewayError(502, raw_voice))
        demo = anon.post_multipart("/try", [("audio", "note.wav", "audio/wav", b"p3-leak-voice")])
        self.assertEqual(demo.status, 502, demo.text)
        self.assertIn("Voice note failed", demo.text)
        self.assertIn("[gateway]", demo.text)
        self.assertIn("HTTP 502", demo.text)
        for leak in leaks:
            self.assertNotIn(leak, demo.text, leak)

        # 2) builder upload: same masked message, no row saved
        before = self.query("SELECT COUNT(*) AS n FROM requests")[0]["n"]
        self.voice.add(b"p3-leak-voice-b", "leak", gateway.GatewayError(502, raw_voice))
        up = self.client.post_multipart(
            "/builder/projects/%s/requests" % pid, [("audio", "note.wav", "audio/wav", b"p3-leak-voice-b")]
        )
        self.assertEqual(up.status, 502, up.text)
        self.assertIn("[gateway]", up.text)
        for leak in leaks:
            self.assertNotIn(leak, up.text, leak)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM requests")[0]["n"], before)

        # 3) search fallback reason stored and shown is masked
        fallback = RuntimeError("reset talking to https://pc-gw.example/pinecone/conn_pc77/query from 172.16.0.9")
        with mock.patch.dict(os.environ, {"PINECONE_GW": "https://pc-gw.example/pinecone/conn_pc77"}), \
                mock.patch.object(gateway, "http_request", side_effect=fallback):
            rid, card = self.make_card(pid, b"p3-leak-fallback", CEMENT_TRANSCRIPT, CEMENT_40)
        row = self.row(rid)
        self.assertEqual(row["search_engine"], "keyword")
        self.assertIsNotNone(row["search_fallback"])
        self.assertIn("[gateway]", row["search_fallback"])
        self.assertIn("[address]", row["search_fallback"])
        for leak in ("pc-gw.example", "conn_pc77", "172.16.0.9"):
            self.assertNotIn(leak, row["search_fallback"], leak)
        card_page = self.client.get(card).text
        self.assertIn("fell back from Pinecone", card_page)
        for leak in ("pc-gw.example", "conn_pc77", "172.16.0.9"):
            self.assertNotIn(leak, card_page, leak)

        # 4) Box evidence failure text in DB, decision page and review card is masked
        self.evidence.result = RuntimeError(
            'POST https://box-gw.example/connectors/conn_box7/files -> HTTP 502: '
            '{"message":"provider-detail"} (10.9.8.7)'
        )
        token, _sent = self.send_card(card)
        decided = Client(self.base).post_form(
            "/approve/" + token, {"decision": "approved", "client_name": "Ada Client"}
        )
        self.assertEqual(decided.status, 200, decided.text)
        row = self.row(rid)
        self.assertEqual(row["evidence_status"], "failed")
        err = row["evidence_error"] or ""
        self.assertIn("evidence upload error", err)
        self.assertIn("[gateway]", err)
        self.assertIn("HTTP 502", err)
        card_after = self.client.get(card).text
        self.assertIn("Evidence: failed", card_after)
        for leak in ("box-gw.example", "conn_box7", "provider-detail", "10.9.8.7"):
            self.assertNotIn(leak, err, leak)
            self.assertNotIn(leak, decided.text, leak)
            self.assertNotIn(leak, card_after, leak)

        # 5) a helper error string is masked before storage too
        self.evidence.result = {
            "status": "failed", "file_id": None, "name": None,
            "error": "Box said no at https://box-gw.example/upload conn_box7 ip 10.9.8.7",
        }
        rid2, card2 = self.make_card(pid, b"p3-leak-ev2", CEMENT_TRANSCRIPT, CEMENT_40)
        token2, _ = self.send_card(card2)
        decided2 = Client(self.base).post_form(
            "/approve/" + token2, {"decision": "rejected", "client_name": "Ada Client"}
        )
        self.assertEqual(decided2.status, 200, decided2.text)
        err2 = self.row(rid2)["evidence_error"] or ""
        self.assertIn("[gateway]", err2)
        self.assertIn("[connection]", err2)
        self.assertIn("[address]", err2)
        for leak in ("box-gw.example", "conn_box7", "10.9.8.7"):
            self.assertNotIn(leak, err2, leak)
            self.assertNotIn(leak, decided2.text, leak)

        # 6) defense in depth: a raw URL planted in the DB is masked on the card
        rid3, card3 = self.make_card(pid, b"p3-leak-db", CEMENT_TRANSCRIPT, CEMENT_40)
        self.query_exec(
            "UPDATE requests SET search_fallback=? WHERE id=?",
            ("raw https://planted.example/connectors/conn_x1 -> HTTP 500: secret-body", rid3),
        )
        page3 = self.client.get(card3).text
        self.assertIn("[gateway]", page3)
        for leak in ("planted.example", "conn_x1", "secret-body"):
            self.assertNotIn(leak, page3, leak)

    # 3. removal phrases in the web flow ------------------------------------

    def test_removal_phrases_are_unsure_and_never_charged_in_web_flow(self):
        pid = self.setup_sockets()
        cases = []
        for i, phrase in enumerate(REMOVAL_PHRASES):
            cases.append((b"p3-rem-a-%d" % i, "We need five bags of cement for the wall.",
                          make_extraction("cement", 5, "additional", "bags", phrase), "action"))
            cases.append((b"p3-rem-t-%d" % i, phrase,
                          make_extraction("cement", 5, "additional", "bags", None), "transcript"))
            cases.append((b"p3-rem-n-%d" % i, phrase,
                          make_extraction("cement", 5, "additional", "bags", "add cement"), "transcript"))
        for audio, transcript, extraction, source in cases:
            rid, card = self.make_card(pid, audio, transcript, extraction)
            row = self.row(rid)
            label = "%r / %r / %r" % (transcript, extraction["action"], source)
            self.assertEqual(row["decision"], "UNSURE", label)
            self.assertIsNone(row["amount_kobo"], label)
            self.assertIsNone(row["unit_rate_kobo"], label)
            self.assertEqual(row["status"], "draft", label)
            self.assertEqual(row["sendable"], 0, label)
            self.assertIn("remove, return or change", row["reason"], label)
            self.assertIn("in the %s" % source, row["reason"], label)
            page = self.client.get(card)
            self.assertIn("The note is not clear enough to price safely", page.text, label)
            self.assertIn("Not sendable: unsure: clarify before pricing", page.text, label)
            self.assertNotIn("Send to client for approval", page.text, label)
            refused = self.client.post_form(card + "/send", {})
            self.assertEqual(refused.status, 409, label)
            self.assertEqual(len(self.links(rid)), 0, label)
        self.assertEqual(len(self.evidence.calls), 0)
        dashboard = self.client.get("/builder/projects/%s" % pid).text
        self.assertIn("<th>Approved Extras</th><td class='amount'>NGN 0.00</td>", dashboard)

    # 4. /try sample voice note + previews ----------------------------------

    def test_try_sample_button_runs_sample_audio_with_client_and_receipt_preview(self):
        anon = Client(self.base)
        form = anon.get("/try")
        self.assertEqual(form.status, 200, form.text)
        self.assertIn("action='/try'", form.text)
        self.assertIn("name='sample' value='1'", form.text)
        self.assertIn("Use the sample voice note", form.text)
        self.assertIn("made-up synthetic clip", form.text)
        self.assertIn("fifteen extra boxes of floor tiles", form.text)

        self.assertTrue(SAMPLE_VOICE_PATH.is_file(), SAMPLE_VOICE_PATH)
        sample_bytes = SAMPLE_VOICE_PATH.read_bytes()
        self.assertEqual(sample_bytes[:4], b"RIFF")
        self.assertEqual(sample_bytes[8:12], b"WAVE")
        self.voice.add(sample_bytes, SAMPLE_TRANSCRIPT, SAMPLE_EXTRACTION)
        resp = anon.post_multipart("/try", [], fields=[("sample", "1")])
        self.assertEqual(resp.status, 200, resp.text)
        self.assertIn("Demo result", resp.text)
        self.assertIn("What the demo heard", resp.text)
        self.assertIn(SAMPLE_TRANSCRIPT, resp.text)
        self.assertIn("Extra work on an item already in the contract", resp.text)
        self.assertIn("Extra (on top of the contract)", resp.text)
        self.assertIn("NGN 270,000.00", resp.text)  # 15 boxes x NGN 18,000 (built-in demo BOQ)
        # internal codes and raw timestamps are replaced by plain words
        for code in ("MORE_OF_ITEM", "NEW_ITEM", "IN_SCOPE", "UNSURE", "quantity_type",
                     "matched_line_no", "2026-12-27", "T09:00:00"):
            self.assertNotIn(code, resp.text, code)
        # mock client approval + receipt preview
        self.assertIn("What the client would see (preview only", resp.text)
        self.assertIn("<h2>Sample Builders Ltd (demo)</h2>", resp.text)
        self.assertIn("Sample demo project (made-up)", resp.text)
        self.assertIn("<input name='client_name' value='' disabled>", resp.text)
        self.assertIn("<button type='button' disabled>Approve</button>", resp.text)
        self.assertIn("<button type='button' disabled>Reject</button>", resp.text)
        self.assertIn("Sample receipt if the client approved", resp.text)
        self.assertIn("<pre>", resp.text)
        self.assertIn("Oga Said - extra work decision receipt", resp.text)
        self.assertIn("Decision: APPROVED", resp.text)
        self.assertIn("Name supplied by link holder: Sample Client (made-up)", resp.text)
        self.assertIn("Amount: NGN 270,000.00", resp.text)
        self.assertIn("just now (demo preview only - no real time is recorded)", resp.text)
        self.assertIn("Closest sample BOQ lines (top 3 suggestions, keyword search)", resp.text)
        self.assertNotIn("<script", resp.text.lower())
        # nothing stored, no files left behind, no cookies set
        for table in ("projects", "boq_lines", "requests", "approval_links", "sessions"):
            self.assertEqual(self.query("SELECT COUNT(*) AS n FROM %s" % table)[0]["n"], 0, table)
        self.assertEqual(len(anon.jar), 0)
        demo_dir = self.tmp / "try"
        self.assertEqual(list(demo_dir.glob("*")) if demo_dir.exists() else [], [])

    def test_try_requires_file_or_sample_and_reports_missing_sample(self):
        anon = Client(self.base)
        empty = anon.post_multipart("/try", [], fields=[])
        self.assertEqual(empty.status, 400, empty.text)
        self.assertIn("Choose a voice note file, or press the sample voice note button.", empty.text)
        with mock.patch.object(app_module, "SAMPLE_VOICE_PATH", self.tmp / "no-such-sample.wav"):
            missing = anon.post_multipart("/try", [], fields=[("sample", "1")])
        self.assertEqual(missing.status, 503, missing.text)
        self.assertIn("The sample voice note is not available right now.", missing.text)
        self.assertEqual(self.voice.calls, [])
        self.assertEqual(len(anon.jar), 0)

    # 5. client audio sharing -----------------------------------------------

    def test_client_audio_sharing_is_off_by_default_and_on_only_when_chosen(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Audio Choice Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        rid, card = self.make_card(pid, b"p3-audio-1", CEMENT_TRANSCRIPT, CEMENT_40)
        card_page = self.client.get(card)
        self.assertEqual(card_page.status, 200)
        self.assertIn("name='share_audio' value='1'", card_page.text)
        self.assertIn("Let the client hear the voice note (optional)", card_page.text)
        self.assertIn("Voice note sharing is off by default.", card_page.text)
        self.assertIn("The written transcript is never shown to the client.", card_page.text)
        self.assertIn("Send to client for approval", card_page.text)

        # default off: no player on the client page, the audio route refuses
        token, sent = self.send_card(card)
        self.assertIn("The voice note is not shared with the client.", sent.text)
        anon = Client(self.base)
        view = anon.get("/approve/" + token)
        self.assertEqual(view.status, 200, view.text)
        self.assertNotIn("/audio", view.text)
        self.assertNotIn("Voice note", view.text)
        self.assertNotIn("Listen to the voice note", view.text)
        self.assertNotIn(CEMENT_TRANSCRIPT, view.text)
        self.assertNotIn("We need forty extra bags", view.text)
        audio = anon.get("/approve/%s/audio" % token)
        self.assertEqual(audio.status, 404, audio.text)
        self.assertIn("No voice note is shared on this link.", audio.text)
        self.assertEqual(self.row(rid)["audio_share"], 0)
        sent_card = self.client.get(card)
        self.assertIn("Voice note sharing: <strong>off (the client does not get the voice note)</strong>", sent_card.text)
        self.assertIn("Written transcript: never shown to the client.", sent_card.text)

        # explicit on: player shown, audio served, transcript still hidden
        rid2, card2 = self.make_card(pid, b"p3-audio-2", CEMENT_TRANSCRIPT, CEMENT_40)
        token2, sent2 = self.send_card(card2, share_audio=True)
        self.assertIn("The client can play the voice note on this link.", sent2.text)
        view2 = anon.get("/approve/" + token2)
        self.assertEqual(view2.status, 200, view2.text)
        self.assertIn("Voice note (optional)", view2.text)
        self.assertIn("src='/approve/%s/audio'" % token2, view2.text)
        self.assertIn("Listen to the voice note if you want to hear the request yourself.", view2.text)
        self.assertIn("The written transcript is not shown.", view2.text)
        self.assertNotIn(CEMENT_TRANSCRIPT, view2.text)
        self.assertNotIn("We need forty extra bags", view2.text)
        self.assertNotIn("What was said", view2.text)
        audio2 = anon.get("/approve/%s/audio" % token2)
        self.assertEqual(audio2.status, 200, audio2.text)
        self.assertEqual(audio2.body, b"p3-audio-2")
        self.assertEqual(self.row(rid2)["audio_share"], 1)
        sent_card2 = self.client.get(card2)
        self.assertIn("Voice note sharing: <strong>on (the client can play the voice note)</strong>", sent_card2.text)

        # resending keeps the builder's choice; the old off link stays without audio
        resent = self.client.post_form(card2 + "/resend", {})
        self.assertEqual(resent.status, 200, resent.text)
        token3 = set(TOKEN_RE.findall(resent.text)).pop()
        view3 = anon.get("/approve/" + token3)
        self.assertEqual(view3.status, 200, view3.text)
        self.assertIn("src='/approve/%s/audio'" % token3, view3.text)
        self.assertEqual(anon.get("/approve/%s/audio" % token3).status, 200)
        self.assertEqual(anon.get("/approve/%s/audio" % token).status, 404)

    # 6. CSRF tokens on builder POSTs ---------------------------------------

    def test_builder_posts_require_matching_csrf_token(self):
        pid = self.setup_sockets()
        rid, card = self.make_card(pid, b"p3-csrf-1", CEMENT_TRANSCRIPT, CEMENT_40)
        csrf = self.client.cookie("oga_csrf")
        self.assertTrue(csrf and len(csrf) >= 20)
        home = self.client.get("/builder").text
        self.assertIn("name='csrf_token' value='%s'" % csrf, home)
        card_page = self.client.get(card).text
        self.assertIn(
            "<form method='post' action='%s/send'><input type='hidden' name='csrf_token' value='%s'>" % (card, csrf),
            card_page,
        )

        projects_before = self.query("SELECT COUNT(*) AS n FROM projects")[0]["n"]
        resp = self.raw_post("/builder/projects", {"name": "No Token"})
        self.assertEqual(resp.status, 403, resp.text)
        self.assertIn("Security check failed", resp.text)
        self.assertIn("Nothing was changed", resp.text)
        resp = self.raw_post("/builder/projects", {"name": "Wrong Token", "csrf_token": "wrong-" + "a" * 24})
        self.assertEqual(resp.status, 403, resp.text)
        self.assertIn("the form security token is missing or wrong", resp.text)
        other = Client(self.base)
        self.assertEqual(other.login().status, 303)
        other_csrf = other.cookie("oga_csrf")
        self.assertNotEqual(other_csrf, csrf)
        resp = self.raw_post("/builder/projects", {"name": "Cross Session", "csrf_token": other_csrf})
        self.assertEqual(resp.status, 403, resp.text)
        self.assertIn("the form security token is missing or wrong", resp.text)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM projects")[0]["n"], projects_before)

        # multipart uploads without the token write nothing
        boq_raw = self.raw_multipart(
            "/builder/projects/%s/boq" % pid, [("file", "boq.csv", "text/csv", BOQ_CSV.encode())]
        )
        self.assertEqual(boq_raw.status, 403, boq_raw.text)
        self.assertEqual(list((self.tmp / "pending").glob("*")), [])
        self.assertEqual(
            self.query("SELECT COUNT(*) AS n FROM boq_lines WHERE project_id=?", (pid,))[0]["n"], 4
        )
        calls_before = len(self.voice.calls)
        voice_raw = self.raw_multipart(
            "/builder/projects/%s/requests" % pid, [("audio", "note.wav", "audio/wav", b"p3-csrf-voice")]
        )
        self.assertEqual(voice_raw.status, 403, voice_raw.text)
        self.assertEqual(len(self.voice.calls), calls_before)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM requests")[0]["n"], 1)

        # every state-changing builder POST refuses a missing token and changes nothing
        raw_routes = [
            ("/builder/projects/%s/company" % pid, {"company_name": "Hijack Ltd"}),
            ("/builder/projects/%s/boq/confirm" % pid, {"pending": "abc"}),
            ("/builder/projects/%s/requests/%d/edit" % (pid, rid), {
                "item": "cement", "quantity": "99", "quantity_type": "additional",
                "unit": "bags", "action": "add cement",
            }),
            ("/builder/projects/%s/requests/%d/pick" % (pid, rid), {"line_no": "1"}),
            ("/builder/projects/%s/requests/%d/price" % (pid, rid), {"unit_rate_ngn": "100"}),
            ("/builder/projects/%s/requests/%d/send" % (pid, rid), {}),
            ("/builder/projects/%s/requests/%d/resend" % (pid, rid), {}),
            ("/builder/projects/%s/requests/%d/retry-evidence" % (pid, rid), {}),
        ]
        for path, fields in raw_routes:
            resp = self.raw_post(path, fields)
            self.assertEqual(resp.status, 403, (path, resp.text))
            self.assertIn("Security check failed", resp.text, path)
        row = self.row(rid)
        self.assertEqual(row["status"], "draft")
        self.assertEqual(row["amount_kobo"], 34000000)
        self.assertEqual(row["billable_qty"], "40")
        self.assertEqual(json.loads(row["extraction_json"])["quantity"], 40)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM approval_links")[0]["n"], 0)
        self.assertEqual(
            self.query("SELECT company_name FROM projects WHERE id=?", (pid,))[0]["company_name"], ""
        )
        self.assertEqual(len(self.evidence.calls), 0)

        # logout without the token keeps the session
        resp = self.raw_post("/builder/logout", {})
        self.assertEqual(resp.status, 403, resp.text)
        self.assertEqual(self.client.get("/builder").status, 200)

        # a session without the csrf cookie is refused until the builder logs in again
        for c in list(self.client.jar):
            if c.name == "oga_csrf":
                self.client.jar.clear(c.domain, c.path, c.name)
        resp = self.raw_post("/builder/projects", {"name": "No Cookie", "csrf_token": csrf})
        self.assertEqual(resp.status, 403, resp.text)
        self.assertIn("missing or expired", resp.text)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM projects")[0]["n"], projects_before)
        self.assertEqual(self.client.get("/builder").status, 200)  # session itself is still valid

        # re-login restores a working token; the form works and logout works with it
        self.assertEqual(self.client.login().status, 303)
        self.assertTrue(self.client.cookie("oga_csrf"))
        ok = self.client.post_form("/builder/projects", {"name": "After Login"})
        self.assertEqual(ok.status, 303, ok.text)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM projects")[0]["n"], projects_before + 1)
        self.assertEqual(self.client.post_form("/builder/logout", {}).status, 303)
        self.assertEqual(self.client.get("/builder").status, 303)

        # anonymous builder POSTs are still 401 even without a token
        anon = Client(self.base)
        self.assertEqual(self.raw_post("/builder/projects", {"name": "Anon"}, client=anon).status, 401)
        self.assertEqual(self.raw_post("/builder/logout", {}, client=anon).status, 401)
        self.assertEqual(
            self.raw_post("/builder/projects/%s/requests/%d/send" % (pid, rid), {}, client=anon).status, 401
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
