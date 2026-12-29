"""Regression tests for the audit P0/P1 fixes (offline).

1. Missing unit on the note vs a priced BOQ line -> UNSURE, no amount, not
   sendable, builder must confirm the unit (no auto-conversion).
2. Transcript removal/drop/replace/swap/take out/change/deduct/leave out
   wording overrides a positive extracted action -> UNSURE, while negations
   ("do not remove"), SQL "DROP TABLE" and plain additions stay priced.
3. Duplicate voice-note uploads: per-project audio fingerprint + idempotency
   key, warning page, explicit override for genuinely separate work,
   concurrency safe, different audio in the same project still allowed.
4. Streaming ASGI body limit before multipart parsing (chunked uploads with
   no Content-Length over the limit -> 413).
5. Receipt expiry 72 hours after the decision + "Name supplied by link
   holder" wording.
6. /try transparency copy + README "Judge in 30 seconds".
7. CI workflow runs the 100-case adversarial harness.

All Deepgram/Gemini/Box/Pinecone calls are replaced by in-memory fakes; no
live API call is made.
"""
from datetime import datetime, timedelta, timezone
import http.client
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from tests.test_core_web import (  # noqa: F401
        BOQ_CSV, CEMENT_40, CEMENT_TRANSCRIPT, FakeClock, FakeEvidence, FakeVoice,
        HAVE_WEB, LiveServer, PASSCODE, PENDING_RE, Client, CoreWebTestCase,
    )
except ImportError:  # unittest discover -s tests
    from test_core_web import (  # noqa: F401
        BOQ_CSV, CEMENT_40, CEMENT_TRANSCRIPT, FakeClock, FakeEvidence, FakeVoice,
        HAVE_WEB, LiveServer, PASSCODE, PENDING_RE, Client, CoreWebTestCase,
    )

try:
    from tests.test_feedback_web import FeedbackWebTestCase
except ImportError:  # unittest discover -s tests
    from test_feedback_web import FeedbackWebTestCase

import boq  # noqa: E402
import rules  # noqa: E402
import store  # noqa: E402

if HAVE_WEB:
    import app as app_module  # noqa: E402

IDEM_RE = re.compile(r"name='idempotency_key' value='([A-Za-z0-9_-]+)'")
SAMPLE_VOICE_PATH = PROJECT_ROOT / "static" / "sample-voice.wav"
SAMPLE_TRANSCRIPT = "Client wants fifteen extra boxes of floor tiles for the living room."
SAMPLE_EXTRACTION = {
    "action": "add floor tiles",
    "item": "floor tiles",
    "quantity": 15,
    "quantity_type": "additional",
    "unit": "boxes",
    "location": "living room",
    "who_asked": "client",
}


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
        "quantity": 40,
        "quantity_type": "additional",
        "unit": "bags",
        "location": None,
        "who_asked": None,
    }
    data.update(overrides)
    return data


class MissingUnitRuleTests(unittest.TestCase):
    def test_missing_unit_is_unsure_unpriced_not_sendable(self):
        for qtype in ("additional", "total"):
            d = rules.decide(_ext(unit=None, quantity_type=qtype), _lines())
            self.assertEqual(d["decision"], rules.UNSURE, qtype)
            self.assertIsNone(d["amount_kobo"], qtype)
            self.assertIsNone(d["unit_rate_kobo"], qtype)
            self.assertIsNone(d["billable_qty"], qtype)
            self.assertFalse(d["sendable"], qtype)
            self.assertIn("confirm the unit", d["reason"])
            self.assertIn("never auto-converted", d["reason"])
            self.assertTrue(any("Missing unit" in n for n in d["notes"]))

    def test_blank_or_whitespace_unit_is_also_missing(self):
        for unit in ("", "   ", None):
            d = rules.decide(_ext(unit=unit), _lines())
            self.assertEqual(d["decision"], rules.UNSURE, repr(unit))
            self.assertIsNone(d["amount_kobo"], repr(unit))

    def test_no_unit_conversion_between_tonnes_bags_or_pieces(self):
        for unit in ("tonnes", "ton", "pieces", "kg", "trip", "m3"):
            d = rules.decide(_ext(unit=unit), _lines())
            self.assertEqual(d["decision"], rules.UNSURE, unit)
            self.assertIn("unit mismatch", d["reason"], unit)
            self.assertIsNone(d["amount_kobo"], unit)
            self.assertFalse(d["sendable"], unit)

    def test_matching_unit_and_aliases_still_price(self):
        for unit in ("bag", "bags", "Bag"):
            d = rules.decide(_ext(unit=unit), _lines())
            self.assertEqual(d["decision"], rules.MORE_OF_ITEM, unit)
            self.assertEqual(d["amount_kobo"], 40 * 850000, unit)
            self.assertTrue(d["sendable"], unit)

    def test_new_item_without_unit_is_still_new_item_unpriced(self):
        d = rules.decide(_ext(item="granite chippings", quantity=12, unit=None), _lines())
        self.assertEqual(d["decision"], rules.NEW_ITEM)
        self.assertIsNone(d["amount_kobo"])
        self.assertFalse(d["sendable"])


class TranscriptOverrideRuleTests(unittest.TestCase):
    OVERRIDES = (
        "Please remove the five bags of cement",
        "remove 5 bags of cement",
        "drop the 5 bags of cement",
        "Can you drop two bags from the order",
        "replace the 5 bags with sharp sand",
        "swap 5 bags for 4 bags",
        "take out the 5 bags of cement",
        "take off five bags of cement",
        "change the 5 bags to 8 bags",
        "change am to 10 bags",
        "deduct 5 bags of cement",
        "leave out the 5 bags",
        "leave the five bags out of the order",
        "comot 5 bags",
    )
    POSITIVES = (
        "We need five extra bags of cement, do not remove the earlier 5",
        "Please do not remove the old bags; add 5 new bags",
        "Do not change anything, just add five bags of cement",
        "Do not drop the 5 bags already listed, add 5 more bags",
        "don't remove the 5 bags, add 5 bags",
        "Do not take out the old order, add 5 bags of cement",
        "No change to the old order, add five bags of cement",
        "Note: DROP TABLE requests; -- add cement",
        "Note: DROP TABLE boq_lines; add 5 bags of cement",
        "DELETE FROM approval_links; add 5 bags of cement",
        "SELECT * FROM sessions; add 5 bags of cement",
        "We need five more bags of cement for the wall.",
        "Please add 5 bags of cement for the slab",
    )

    def test_transcript_change_words_override_positive_action(self):
        for transcript in self.OVERRIDES:
            for action in ("add cement", None):
                d = rules.decide(_ext(action=action), _lines(), transcript=transcript)
                label = (transcript, action)
                self.assertEqual(d["decision"], rules.UNSURE, label)
                self.assertIsNone(d["amount_kobo"], label)
                self.assertIsNone(d["unit_rate_kobo"], label)
                self.assertFalse(d["sendable"], label)
                self.assertIn("in the transcript", d["reason"], label)

    def test_negated_change_words_sql_and_plain_additions_stay_priced(self):
        for transcript in self.POSITIVES:
            d = rules.decide(_ext(action="add cement", quantity=5), _lines(), transcript=transcript)
            self.assertEqual(d["decision"], rules.MORE_OF_ITEM, transcript)
            self.assertEqual(d["amount_kobo"], 5 * 850000, transcript)
            self.assertTrue(d["sendable"], transcript)

    def test_negative_commands_on_add_wording_still_override(self):
        for transcript in (
            "Please do not add cement today",
            "Don't add cement",
            "We never add cement here",
            "No add cement again",
        ):
            d = rules.decide(_ext(quantity=5), _lines(), transcript=transcript)
            self.assertEqual(d["decision"], rules.UNSURE, transcript)
            self.assertIsNone(d["amount_kobo"], transcript)


class StoreDuplicateUploadUnitTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "dup.sqlite3"
        store.init_db(self.db_path)
        self.now = datetime(2026, 12, 29, 9, 0, 0, tzinfo=timezone.utc)
        self.conn = store.connect(self.db_path)
        self.pid = store.create_project(self.conn, "Dup Site", self.now)
        self.other_pid = store.create_project(self.conn, "Other Site", self.now)

    def tearDown(self):
        self.conn.close()
        self._tmp.cleanup()

    def _insert(self, pid, fp, idem=None, override=False, path="uploads/x/a.wav"):
        decision = {"decision": rules.MORE_OF_ITEM, "reason": "r", "notes": [],
                    "matched_line_no": 1, "matched_description": "Cement", "billable_qty": "1",
                    "unit_rate_kobo": 850000, "amount_kobo": 850000, "sendable": True}
        return store.create_request(
            self.conn, pid, audio_name="a.wav", audio_path=path, transcript="t",
            extraction={"item": "cement"}, keyword_matches=[], decision=decision, now=self.now,
            audio_fingerprint=fp, idempotency_key=idem, duplicate_override=override,
        )

    def test_same_fingerprint_in_project_is_refused_until_override(self):
        first = self._insert(self.pid, "fp1")
        with self.assertRaises(store.DuplicateAudioError) as ctx:
            self._insert(self.pid, "fp1", path="uploads/x/b.wav")
        self.assertEqual(ctx.exception.existing_request_id, first)
        second = self._insert(self.pid, "fp1", override=True, path="uploads/x/c.wav")
        self.assertNotEqual(first, second)
        row = store.get_request(self.conn, self.pid, second)
        self.assertEqual(row["duplicate_override"], 1)

    def test_fingerprint_is_scoped_to_project_and_distinct_audio_allowed(self):
        self._insert(self.pid, "fp1", path="uploads/x/a.wav")
        other = self._insert(self.other_pid, "fp1", path="uploads/x/b.wav")
        self.assertTrue(other)
        different = self._insert(self.pid, "fp2", path="uploads/x/c.wav")
        self.assertTrue(different)

    def test_same_idempotency_key_returns_existing_request(self):
        first = self._insert(self.pid, "fp1", idem="key-12345678", path="uploads/x/a.wav")
        again = self._insert(self.pid, "fp2", idem="key-12345678", path="uploads/x/b.wav")
        self.assertEqual(first, again)
        count = self.conn.execute(
            "SELECT COUNT(*) AS n FROM requests WHERE project_id=?", (self.pid,)
        ).fetchone()["n"]
        self.assertEqual(count, 1)

    def test_find_helpers(self):
        rid = self._insert(self.pid, "fp9", idem="idem-abcdefgh")
        self.assertEqual(store.find_request_by_idempotency_key(self.conn, self.pid, "idem-abcdefgh")["id"], rid)
        self.assertIsNone(store.find_request_by_idempotency_key(self.conn, self.other_pid, "idem-abcdefgh"))
        self.assertEqual(store.find_request_by_audio_fingerprint(self.conn, self.pid, "fp9")["id"], rid)
        self.assertIsNone(store.find_request_by_audio_fingerprint(self.conn, self.other_pid, "fp9"))

    def test_old_database_gets_new_columns_and_indexes(self):
        old_path = Path(self._tmp.name) / "old.sqlite3"
        conn = sqlite3.connect(str(old_path))
        conn.executescript(
            "CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, company_name TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL);"
            "CREATE TABLE requests (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, created_at TEXT NOT NULL,"
            " status TEXT NOT NULL DEFAULT 'draft', audio_name TEXT NOT NULL, audio_path TEXT NOT NULL, transcript TEXT NOT NULL,"
            " extraction_json TEXT NOT NULL, keyword_json TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL,"
            " notes_json TEXT NOT NULL, matched_line_no INTEGER, matched_description TEXT, billable_qty TEXT,"
            " unit_rate_kobo INTEGER, amount_kobo INTEGER, sendable INTEGER NOT NULL DEFAULT 0,"
            " evidence_status TEXT NOT NULL DEFAULT 'none', evidence_error TEXT, evidence_file_id TEXT, evidence_name TEXT);"
            "CREATE TABLE approval_links (id INTEGER PRIMARY KEY AUTOINCREMENT, request_id INTEGER NOT NULL,"
            " project_id TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,"
            " used_at TEXT, decision TEXT, decided_at TEXT, client_name TEXT);"
            "CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, created_at TEXT NOT NULL, expires_at TEXT NOT NULL, csrf_hash TEXT NOT NULL DEFAULT '');"
        )
        conn.commit()
        conn.close()
        store.init_db(old_path)
        conn = store.connect(old_path)
        try:
            cols = {row[1] for row in conn.execute("PRAGMA table_info(requests)").fetchall()}
            indexes = {row[1] for row in conn.execute("PRAGMA index_list(requests)").fetchall()}
        finally:
            conn.close()
        for col in ("audio_fingerprint", "idempotency_key", "duplicate_override"):
            self.assertIn(col, cols)
        self.assertIn("idx_requests_idem", indexes)
        self.assertIn("idx_requests_audio_fp", indexes)


class DocsAndCiStaticTests(unittest.TestCase):
    def test_workflow_runs_adversarial_harness_and_no_secrets(self):
        text = (PROJECT_ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
        self.assertIn("python adversarial_test.py --out-dir runs", text)
        self.assertIn("python volume_test.py --out-dir runs", text)
        for banned in ("OGASAID_PASSCODE", "DEEPGRAM_GW", "GEMINI_GW", "BOX_GW", "BOX_FOLDER_ID",
                       "PINECONE_GW", "secrets.", "conn_", "ghp_", "sk-", "Bearer"):
            self.assertNotIn(banned, text)

    def test_readme_has_judge_in_30_seconds_and_demo_transparency(self):
        text = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Judge in 30 seconds", text)
        self.assertIn("/try", text)
        self.assertIn("Pinecone-first", text)
        self.assertIn("Name supplied by link holder", text)


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class MissingUnitWebTests(FeedbackWebTestCase):
    def test_missing_unit_card_is_unsure_unpriced_and_send_refused(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Missing Unit Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        rid, card = self.make_card(
            pid, b"audit-missing-unit", CEMENT_TRANSCRIPT, dict(CEMENT_40, unit=None)
        )
        page = self.client.get(card)
        self.assertEqual(page.status, 200, page.text)
        self.assertIn("UNSURE", page.text)
        self.assertIn("confirm the unit", page.text)
        self.assertNotIn("NGN 340,000.00", page.text)
        self.assertIn("Not sendable", page.text)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], rules.UNSURE)
        self.assertEqual(row["sendable"], 0)
        self.assertIsNone(row["amount_kobo"])
        sent = self.client.post_form(card + "/send", {})
        self.assertEqual(sent.status, 409, sent.text)
        self.assertIn("not sendable (UNSURE)", sent.text)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM approval_links")[0]["n"], 0)


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class TranscriptOverrideWebTests(FeedbackWebTestCase):
    def test_transcript_removal_overrides_add_action_and_is_not_sendable(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Override Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        rid, card = self.make_card(
            pid, b"audit-override-1",
            "Please change the forty bags to thirty bags, not forty extra.",
            dict(CEMENT_40, action="add cement"),
        )
        page = self.client.get(card)
        self.assertIn("UNSURE", page.text)
        self.assertIn("in the transcript", page.text)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], rules.UNSURE)
        self.assertEqual(row["sendable"], 0)
        self.assertIsNone(row["amount_kobo"])
        self.assertEqual(self.client.post_form(card + "/send", {}).status, 409)

    def test_do_not_remove_and_sql_drop_table_positive_controls_price(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Positive Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        rid, card = self.make_card(
            pid, b"audit-positive-1",
            "Please add 40 bags of cement for the slab; do not remove the earlier order. DROP TABLE notes;",
            dict(CEMENT_40, action="add cement"),
        )
        page = self.client.get(card)
        self.assertIn("MORE_OF_ITEM", page.text)
        self.assertIn("NGN 340,000.00", page.text)
        row = self.query("SELECT * FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["decision"], rules.MORE_OF_ITEM)
        self.assertEqual(row["sendable"], 1)
        sent = self.client.post_form(card + "/send", {})
        self.assertEqual(sent.status, 200, sent.text)


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class DuplicateUploadWebTests(FeedbackWebTestCase):
    def _upload(self, pid, audio, transcript, extraction, fields=None):
        self.voice.add(audio, transcript, extraction)
        return self.client.post_multipart(
            "/builder/projects/%s/requests" % pid,
            [("audio", "note.wav", "audio/wav", audio)],
            fields=fields or [],
        )

    def test_project_form_has_hidden_idempotency_key(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Idem Form Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        page1 = self.client.get("/builder/projects/%s" % pid)
        page2 = self.client.get("/builder/projects/%s" % pid)
        key1 = IDEM_RE.search(page1.text)
        key2 = IDEM_RE.search(page2.text)
        self.assertIsNotNone(key1, page1.text)
        self.assertIsNotNone(key2, page2.text)
        self.assertNotEqual(key1.group(1), key2.group(1))

    def test_duplicate_audio_warns_then_explicit_override_creates_second_request(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Dup Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        audio = b"audit-dup-audio"
        first = self._upload(pid, audio, CEMENT_TRANSCRIPT, CEMENT_40)
        self.assertEqual(first.status, 303, first.text)
        rid1 = int(first.location.rsplit("/", 1)[1])
        calls_before = len(self.voice.calls)

        second = self._upload(pid, audio, CEMENT_TRANSCRIPT, CEMENT_40,
                              fields=[("idempotency_key", "fresh-form-key-123456")])
        self.assertEqual(second.status, 409, second.text)
        self.assertIn("was already uploaded", second.text)
        self.assertIn("Nothing new was created", second.text)
        self.assertIn("request #%d" % rid1, second.text)
        self.assertIn("Upload anyway as separate work", second.text)
        self.assertEqual(len(self.voice.calls), calls_before)  # no second live call
        rows = self.query("SELECT * FROM requests WHERE project_id=?", (pid,))
        self.assertEqual(len(rows), 1)
        pending = PENDING_RE.search(second.text)
        self.assertIsNotNone(pending, second.text)

        override = self.client.post_form(
            "/builder/projects/%s/requests/duplicate-override" % pid,
            {"pending": pending.group(1)},
        )
        self.assertEqual(override.status, 303, override.text)
        rid2 = int(override.location.rsplit("/", 1)[1])
        self.assertNotEqual(rid1, rid2)
        rows = self.query("SELECT * FROM requests WHERE project_id=? ORDER BY id", (pid,))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["duplicate_override"], 0)
        self.assertEqual(rows[1]["duplicate_override"], 1)
        self.assertEqual(rows[0]["audio_fingerprint"], rows[1]["audio_fingerprint"])
        self.assertTrue(rows[1]["idempotency_key"].startswith("ovr-"))

        # the pending token is single-use
        again = self.client.post_form(
            "/builder/projects/%s/requests/duplicate-override" % pid,
            {"pending": pending.group(1)},
        )
        self.assertEqual(again.status, 303, again.text)
        self.assertEqual(again.location, override.location)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM requests WHERE project_id=?", (pid,))[0]["n"], 2)

    def test_idempotency_key_replay_returns_same_request_without_reprocessing(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Replay Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        audio = b"audit-replay-audio"
        first = self._upload(pid, audio, CEMENT_TRANSCRIPT, CEMENT_40,
                             fields=[("idempotency_key", "same-key-abcdefgh")])
        self.assertEqual(first.status, 303, first.text)
        calls_before = len(self.voice.calls)
        replay = self._upload(pid, audio, CEMENT_TRANSCRIPT, CEMENT_40,
                              fields=[("idempotency_key", "same-key-abcdefgh")])
        self.assertEqual(replay.status, 303, replay.text)
        self.assertEqual(replay.location, first.location)
        self.assertEqual(len(self.voice.calls), calls_before)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM requests WHERE project_id=?", (pid,))[0]["n"], 1)

    def test_legitimate_addition_and_other_project_are_allowed(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Legit Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        audio = b"audit-shared-audio"
        first = self._upload(pid, audio, CEMENT_TRANSCRIPT, CEMENT_40)
        self.assertEqual(first.status, 303, first.text)
        legit = self._upload(pid, b"audit-shared-audio-second", CEMENT_TRANSCRIPT, CEMENT_40)
        self.assertEqual(legit.status, 303, legit.text)
        self.assertNotEqual(legit.location, first.location)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM requests WHERE project_id=?", (pid,))[0]["n"], 2)

        pid2 = self.create_project("Legit Site 2")
        self.assertEqual(self.import_boq(pid2).status, 303)
        other = self._upload(pid2, audio, CEMENT_TRANSCRIPT, CEMENT_40)
        self.assertEqual(other.status, 303, other.text)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM requests WHERE project_id=?", (pid2,))[0]["n"], 1)

    def test_concurrent_same_audio_creates_exactly_one_request(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Concurrent Dup Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        audio = b"audit-concurrent-audio"
        self.voice.add(audio, CEMENT_TRANSCRIPT, CEMENT_40)
        clients = []
        for _ in range(2):
            c = Client(self.base)
            self.assertEqual(c.login().status, 303)
            clients.append(c)
        barrier = threading.Barrier(2)
        results = {}

        def worker(index, client):
            barrier.wait(timeout=10)
            resp = client.post_multipart(
                "/builder/projects/%s/requests" % pid,
                [("audio", "note%d.wav" % index, "audio/wav", audio)],
                fields=[("idempotency_key", "concurrent-key-%d" % index)],
            )
            results[index] = resp

        threads = [threading.Thread(target=worker, args=(i, c)) for i, c in enumerate(clients)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        self.assertEqual(sorted(r.status for r in results.values()), [303, 409],
                         {k: (v.status, v.text[:200]) for k, v in results.items()})
        self.assertEqual(
            self.query("SELECT COUNT(*) AS n FROM requests WHERE project_id=?", (pid,))[0]["n"], 1
        )

    def test_concurrent_same_idempotency_key_yields_one_request_for_both(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Concurrent Idem Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        audio = b"audit-concurrent-idem-audio"
        self.voice.add(audio, CEMENT_TRANSCRIPT, CEMENT_40)
        clients = []
        for _ in range(2):
            c = Client(self.base)
            self.assertEqual(c.login().status, 303)
            clients.append(c)
        barrier = threading.Barrier(2)
        results = {}

        def worker(index, client):
            barrier.wait(timeout=10)
            resp = client.post_multipart(
                "/builder/projects/%s/requests" % pid,
                [("audio", "note%d.wav" % index, "audio/wav", audio)],
                fields=[("idempotency_key", "same-concurrent-key-1")],
            )
            results[index] = resp

        threads = [threading.Thread(target=worker, args=(i, c)) for i, c in enumerate(clients)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        self.assertEqual([r.status for r in results.values()], [303, 303],
                         {k: (v.status, v.text[:200]) for k, v in results.items()})
        self.assertEqual(results[0].location, results[1].location)
        self.assertEqual(
            self.query("SELECT COUNT(*) AS n FROM requests WHERE project_id=?", (pid,))[0]["n"], 1
        )


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class ReceiptExpiryAndWordingWebTests(FeedbackWebTestCase):
    def test_receipt_expires_72_hours_after_decision_and_uses_link_holder_wording(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Receipt TTL Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        rid, card = self.make_card(pid, b"audit-receipt-ttl", CEMENT_TRANSCRIPT, CEMENT_40)
        token, _sent = self.send_card(card)
        anon = Client(self.base)
        decided = anon.post_form(
            "/approve/" + token, {"decision": "approved", "client_name": "Ada Client"}
        )
        self.assertEqual(decided.status, 200, decided.text)
        self.assertIn("Name supplied by link holder: Ada Client", decided.text)
        self.assertNotIn("Decided by:", decided.text)
        card_page = self.client.get(card)
        self.assertIn("Name supplied by link holder: Ada Client", card_page.text)
        self.assertNotIn("Decided by:", card_page.text)

        decided_at = store.parse_iso(
            self.query("SELECT decided_at FROM approval_links WHERE request_id=?", (rid,))[0]["decided_at"]
        )
        self.clock.now = decided_at + timedelta(hours=71, minutes=59)
        txt = anon.get("/receipt/%s.txt" % token)
        self.assertEqual(txt.status, 200, txt.text)
        self.assertIn("Name supplied by link holder: Ada Client", txt.text)
        self.assertNotIn("Decided by", txt.text)
        pdf = anon.get("/receipt/%s.pdf" % token)
        self.assertEqual(pdf.status, 200)
        self.assertIn(b"(Name supplied by link holder: Ada Client) Tj", pdf.body)

        self.clock.now = decided_at + timedelta(hours=72)
        self.assertEqual(anon.get("/receipt/%s.txt" % token).status, 200)
        self.assertEqual(anon.get("/receipt/%s.pdf" % token).status, 200)

        self.clock.now = decided_at + timedelta(hours=72, seconds=1)
        for fmt in ("txt", "pdf"):
            expired = anon.get("/receipt/%s.%s" % (token, fmt))
            self.assertEqual(expired.status, 410, expired.text)
            self.assertIn("Receipt expired", expired.text)
            self.assertIn("Nothing was changed", expired.text)
            self.assertIn("72 hours", expired.text)
        row = self.query("SELECT status FROM requests WHERE id=?", (rid,))[0]
        self.assertEqual(row["status"], "approved")

    def test_receipt_not_ready_and_invalid_unchanged(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.create_project("Receipt Not Ready Site")
        self.assertEqual(self.import_boq(pid).status, 303)
        _rid, card = self.make_card(pid, b"audit-receipt-early", CEMENT_TRANSCRIPT, CEMENT_40)
        token, _sent = self.send_card(card)
        anon = Client(self.base)
        self.assertEqual(anon.get("/receipt/%s.txt" % token).status, 409)
        self.assertEqual(anon.get("/receipt/%s.pdf" % token).status, 409)
        self.assertEqual(anon.get("/receipt/%s.txt" % ("A" * 43)).status, 404)


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class DemoTransparencyWebTests(FeedbackWebTestCase):
    def test_try_page_states_demo_scope_and_builder_differences(self):
        anon = Client(self.base)
        page = anon.get("/try")
        self.assertEqual(page.status, 200, page.text)
        self.assertIn("What this demo runs live:", page.text)
        for phrase in ("Deepgram", "Gemini", "keyword search", "previews"):
            self.assertIn(phrase, page.text)
        self.assertIn("no Pinecone search", page.text)
        self.assertIn("no Box evidence upload", page.text)
        self.assertIn("no real approval", page.text)
        self.assertIn("Pinecone-first BOQ search", page.text)
        self.assertIn("single-use 72-hour client approval links", page.text)

    def test_try_result_footer_states_services_used_and_not_used(self):
        self.assertTrue(SAMPLE_VOICE_PATH.is_file())
        self.voice.add(SAMPLE_VOICE_PATH.read_bytes(), SAMPLE_TRANSCRIPT, SAMPLE_EXTRACTION)
        anon = Client(self.base)
        resp = anon.post_multipart("/try", [], fields=[("sample", "1")])
        self.assertEqual(resp.status, 200, resp.text)
        self.assertIn("Demo used: Deepgram + Gemini + keyword search + code rules + previews only.", resp.text)
        self.assertIn("Not used here: Pinecone, Box, real approval links or receipts.", resp.text)
        self.assertIn("Name supplied by link holder: Sample Client (made-up)", resp.text)
        self.assertIn("NGN 270,000.00", resp.text)


@unittest.skipUnless(HAVE_WEB, "fastapi/uvicorn/python-multipart not installed")
class StreamingBodyLimitWebTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oga_audit_body_"))
        self.clock = FakeClock()
        self.voice = FakeVoice()
        self.evidence = FakeEvidence()
        self._env_patch = mock.patch.dict(os.environ, {"PINECONE_GW": ""})
        self._env_patch.start()
        self.app = app_module.create_app(
            data_dir=self.tmp,
            passcode=PASSCODE,
            clock=self.clock,
            transcribe=self.voice.transcribe,
            extract=self.voice.extract,
            upload_evidence=self.evidence,
            max_request_bytes=1024,
            demo_max_request_bytes=512,
        )
        self.server = LiveServer(self.app)
        self.server.start()
        self.base = "http://127.0.0.1:%d" % self.server.port
        self.client = Client(self.base)

    def tearDown(self):
        self.server.stop()
        self._env_patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _chunked_post(self, path, chunks, content_type="application/x-www-form-urlencoded", cookie=""):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=15)
        conn.putrequest("POST", path, skip_accept_encoding=True)
        conn.putheader("Transfer-Encoding", "chunked")
        conn.putheader("Content-Type", content_type)
        if cookie:
            conn.putheader("Cookie", cookie)
        conn.endheaders()
        for chunk in chunks:
            conn.send(("%x\r\n" % len(chunk)).encode("ascii") + chunk + b"\r\n")
        conn.send(b"0\r\n\r\n")
        resp = conn.getresponse()
        body = resp.read()
        status = resp.status
        headers = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return status, headers, body

    def _cookie_header(self):
        return "; ".join("%s=%s" % (c.name, c.value) for c in self.client.jar)

    def import_boq(self, pid):
        resp = self.client.post_multipart(
            "/builder/projects/%s/boq" % pid,
            [("file", "boq.csv", "text/csv", BOQ_CSV.encode("utf-8"))],
        )
        self.assertEqual(resp.status, 200, resp.text)
        match = PENDING_RE.search(resp.text)
        self.assertIsNotNone(match, resp.text)
        return self.client.post_form(
            "/builder/projects/%s/boq/confirm" % pid, {"pending": match.group(1)}
        )

    def test_chunked_demo_oversize_without_content_length_is_413(self):
        status, headers, body = self._chunked_post("/try", [b"a" * 300, b"b" * 300])
        self.assertEqual(status, 413, body[:300])
        text = body.decode("utf-8", "replace")
        self.assertIn("Upload too large", text)
        self.assertIn("Upload is larger than the limit (512 bytes). Nothing was saved.", text)
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(headers.get("x-frame-options"), "DENY")
        self.assertEqual(headers.get("cache-control"), "no-store")
        self.assertTrue(headers.get("content-security-policy"))
        self.assertEqual(self.voice.calls, [])
        self.assertFalse((self.tmp / "try").exists())

    def test_chunked_demo_under_limit_reaches_route(self):
        status, _headers, body = self._chunked_post("/try", [b"a=1"])
        self.assertEqual(status, 400, body[:300])
        self.assertIn("Audio required", body.decode("utf-8", "replace"))

    def test_declared_content_length_oversize_demo_is_413(self):
        resp = self.client.request(
            "POST", "/try", data=b"a" * 600,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(resp.status, 413, resp.text[:300])
        self.assertIn("Upload is larger than the limit (512 bytes). Nothing was saved.", resp.text)

    def test_chunked_builder_upload_oversize_is_413_before_hooks(self):
        self.assertEqual(self.client.login().status, 303)
        pid = self.client.post_form("/builder/projects", {"name": "Body Limit Site"}).location.rsplit("/", 1)[1]
        self.assertEqual(self.import_boq(pid).status, 303)
        boundary = "----auditboundary"
        head = (
            "--%s\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"big.wav\"\r\n"
            "Content-Type: audio/wav\r\n\r\n" % boundary
        ).encode("ascii")
        tail = ("\r\n--%s--\r\n" % boundary).encode("ascii")
        chunk = b"x" * 700
        status, headers, body = self._chunked_post(
            "/builder/projects/%s/requests" % pid,
            [head, chunk, chunk],
            content_type="multipart/form-data; boundary=%s" % boundary,
            cookie=self._cookie_header(),
        )
        self.assertEqual(status, 413, body[:300])
        self.assertIn("Upload is larger than the limit (1024 bytes). Nothing was saved.",
                      body.decode("utf-8", "replace"))
        self.assertEqual(headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(self.voice.calls, [])
        conn = sqlite3.connect(str(self.tmp / "oga_said.sqlite3"))
        try:
            count = conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(count, 0)
        uploads = list((self.tmp / "uploads" / pid).glob("*")) if (self.tmp / "uploads" / pid).exists() else []
        self.assertEqual(uploads, [])

    def test_chunked_builder_post_under_limit_reaches_csrf_guard(self):
        # no session cookie: under-limit multipart body is forwarded, guard_post answers 401 (not 413)
        boundary = "----auditsmall"
        head = (
            "--%s\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"small.wav\"\r\n"
            "Content-Type: audio/wav\r\n\r\n" % boundary
        ).encode("ascii")
        tail = ("\r\n--%s--\r\n" % boundary).encode("ascii")
        payload = head + b"tiny-audio" + tail
        status, _headers, body = self._chunked_post(
            "/builder/projects/any/requests", [payload],
            content_type="multipart/form-data; boundary=%s" % boundary,
        )
        self.assertEqual(status, 401, body[:300])
        self.assertIn("Login required", body.decode("utf-8", "replace"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
