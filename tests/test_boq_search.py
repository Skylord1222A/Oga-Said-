"""Unit tests for project-scoped Pinecone BOQ search and keyword fallback. Offline."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boq  # noqa: E402
import boq_search  # noqa: E402
import gateway  # noqa: E402
import keyword_search  # noqa: E402
import pinecone_search  # noqa: E402
import store  # noqa: E402

DEMO_CSV = (Path(__file__).resolve().parent / "boq-demo.csv").read_text(encoding="utf-8")
DEMO_LINES = boq.parse_boq_csv(DEMO_CSV)
BASE = "https://gw.example/pinecone/conn_1"
PID_A = "aaaa1111bbbb"
PID_B = "cccc2222dddd"


class FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, url, body=None, headers=None, timeout=None):
        self.calls.append({"method": method, "url": url, "body": body, "headers": headers or {}, "timeout": timeout})
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _json(status, payload):
    return status, json.dumps(payload).encode("utf-8")


def _match(doc_id, line_no, score, project_id=None, **extra):
    item = {"_id": doc_id, "line_no": line_no, "_score": score, "description": "from index", "unit": "idx"}
    if project_id is not None:
        item["project_id"] = project_id
    item.update(extra)
    return item


class ProjectDocumentTests(unittest.TestCase):
    def test_project_documents_are_scoped_and_legacy_shape_kept(self):
        docs = pinecone_search.to_documents(DEMO_LINES, project_id=PID_A)
        self.assertEqual(len(docs), 8)
        self.assertEqual(docs[0]["_id"], PID_A + ":1")
        self.assertEqual(docs[0]["project_id"], PID_A)
        self.assertEqual(docs[0]["text"], "13A double socket outlet point")
        self.assertEqual(docs[0]["line_no"], 1)
        self.assertEqual(docs[0]["unit"], "no")
        self.assertEqual([d["_id"] for d in docs], ["%s:%d" % (PID_A, n) for n in range(1, 9)])

        legacy = pinecone_search.to_documents(DEMO_LINES)
        self.assertEqual([d["_id"] for d in legacy], [str(n) for n in range(1, 9)])
        self.assertNotIn("project_id", legacy[0])

    def test_invalid_project_id_is_rejected(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            for bad in ("", "../x", "a b", "x" * 65, "pid:1"):
                with self.assertRaises(ValueError):
                    pinecone_search.upsert_project_boq(bad, DEMO_LINES)
                with self.assertRaises(ValueError):
                    pinecone_search.search_boq("cement", project_id=bad)

    def test_project_upsert_request_shape(self):
        fake = FakeHttp([_json(202, {"upserted_count": 8})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = pinecone_search.upsert_project_boq(PID_A, DEMO_LINES)
        self.assertEqual(result, {"upserted_count": 8})
        call = fake.calls[0]
        self.assertEqual(call["url"], BASE + "/indexes/oga-said-boq/namespaces/__default__/documents/upsert")
        self.assertEqual(call["timeout"], 10.0)
        self.assertEqual(call["headers"]["X-Pinecone-Api-Version"], "2026-10")
        sent = json.loads(call["body"].decode("utf-8"))["documents"]
        self.assertEqual(len(sent), 8)
        self.assertEqual(sent[2]["_id"], PID_A + ":3")
        self.assertEqual(sent[2]["project_id"], PID_A)
        self.assertEqual(sent[2]["text"], "Sharp sand")

    def test_project_search_request_shape_filter_and_timeout(self):
        fake = FakeHttp([_json(200, {"matches": [
            _match(PID_A + ":3", 3.0, 4.1, project_id=PID_A, description="Sharp sand", unit="trip"),
        ]})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            results = pinecone_search.search_boq("sharp sand", project_id=PID_A)
        self.assertEqual(results, [{"line_no": 3, "description": "Sharp sand", "unit": "trip", "score": 4.1}])
        call = fake.calls[0]
        self.assertEqual(call["url"], BASE + "/indexes/oga-said-boq/namespaces/__default__/documents/search")
        self.assertEqual(call["timeout"], 5.0)
        sent = json.loads(call["body"].decode("utf-8"))
        self.assertEqual(sent["filter"], {"project_id": {"$eq": PID_A}})
        self.assertEqual(sent["include_fields"], ["line_no", "description", "unit", "project_id"])
        self.assertEqual(sent["top_k"], 3)
        self.assertEqual(sent["score_by"], [{"type": "text", "fields": ["text"], "query": "sharp sand"}])

    def test_project_search_drops_foreign_and_malformed_matches(self):
        matches = [
            _match(PID_B + ":1", 1, 9.0, project_id=PID_B),          # other project
            _match("1", 1, 8.0),                                      # legacy unowned doc
            _match(PID_A + ":2", 2, 7.0, project_id=PID_B),          # id says A, owner says B
            _match(PID_A + ":5", 5, None, project_id=PID_A, description="Floor tiles", unit="box"),
        ]
        fake = FakeHttp([_json(200, {"matches": matches})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            results = pinecone_search.search_boq("tiles", project_id=PID_A)
        self.assertEqual(results, [{"line_no": 5, "description": "Floor tiles", "unit": "box", "score": None}])

    def test_project_search_reads_line_no_from_id_when_field_missing(self):
        fake = FakeHttp([_json(200, {"matches": [
            {"_id": PID_A + ":4", "_score": 2.5, "project_id": PID_A, "description": "PVC pipe 110mm", "unit": "length"},
        ]})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            results = pinecone_search.search_boq("pvc pipe", project_id=PID_A)
        self.assertEqual([r["line_no"] for r in results], [4])

    def test_project_search_empty_query_makes_no_request(self):
        fake = FakeHttp([])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            self.assertEqual(pinecone_search.search_boq("  ", project_id=PID_A), [])
        self.assertEqual(fake.calls, [])

    def test_project_search_gateway_error_masks_base(self):
        error = gateway.GatewayError(
            401, "POST %s/indexes/oga-said-boq/namespaces/__default__/documents/search -> HTTP 401: Unauthorized" % BASE
        )
        fake = FakeHttp([error])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            with self.assertRaises(gateway.GatewayError) as caught:
                pinecone_search.search_boq("cement", project_id=PID_A)
        self.assertIn("[gateway]", caught.exception.message)
        self.assertIn("HTTP 401", caught.exception.message)
        self.assertNotIn(BASE, caught.exception.message)
        self.assertNotIn("conn_1", caught.exception.message)


class IndexHelperTests(unittest.TestCase):
    def test_index_project_boq_success(self):
        fake = FakeHttp([_json(202, {"upserted_count": 8})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.index_project_boq(PID_A, DEMO_LINES)
        self.assertEqual(result, {"indexed": True, "upserted_count": 8, "error": None})

    def test_index_project_boq_gateway_error_is_non_fatal_and_masked(self):
        fake = FakeHttp([gateway.GatewayError(
            500, "POST %s/indexes/oga-said-boq/namespaces/__default__/documents/upsert -> HTTP 500: down" % BASE
        )])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.index_project_boq(PID_A, DEMO_LINES)
        self.assertFalse(result["indexed"])
        self.assertIsNone(result["upserted_count"])
        self.assertIn("HTTP 500", result["error"])
        self.assertIn("[gateway]", result["error"])
        self.assertNotIn(BASE, result["error"])
        self.assertNotIn("conn_1", result["error"])

    def test_index_project_boq_missing_env_is_non_fatal(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            result = boq_search.index_project_boq(PID_A, DEMO_LINES)
        self.assertFalse(result["indexed"])
        self.assertIn("PINECONE_GW", result["error"])

    def test_index_project_boq_unexpected_exception_is_non_fatal(self):
        fake = FakeHttp([RuntimeError("boom at %s" % BASE)])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.index_project_boq(PID_A, DEMO_LINES)
        self.assertFalse(result["indexed"])
        self.assertIn("boom", result["error"])
        self.assertNotIn(BASE, result["error"])


class FindMatchesTests(unittest.TestCase):
    def test_pinecone_success_is_mapped_to_project_db_lines(self):
        matches = [
            _match(PID_A + ":1", 1, 3.25, project_id=PID_A, description="TAMPERED", unit="evil"),
            _match(PID_A + ":7", 7, 1.5, project_id=PID_A),
            _match(PID_A + ":999", 999, 0.5, project_id=PID_A),
        ]
        fake = FakeHttp([_json(200, {"matches": matches})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.find_boq_matches("two sockets and cement", PID_A, DEMO_LINES)
        self.assertEqual(result["engine"], "pinecone")
        self.assertIsNone(result["fallback_reason"])
        self.assertEqual([m["line_no"] for m in result["matches"]], [1, 7])
        first = result["matches"][0]
        self.assertEqual(first["description"], "13A double socket outlet point")
        self.assertEqual(first["unit"], "no")
        self.assertEqual(first["qty_text"], "8")
        self.assertEqual(first["rate_kobo"], 1850000)
        self.assertEqual(first["amount_kobo"], 14800000)
        self.assertEqual(first["score"], 3.25)
        self.assertEqual(first["matched_terms"], [])
        sent = json.loads(fake.calls[0]["body"].decode("utf-8"))
        self.assertEqual(sent["filter"], {"project_id": {"$eq": PID_A}})
        self.assertEqual(fake.calls[0]["timeout"], 5.0)

    def test_timeout_falls_back_to_keyword(self):
        error = gateway.GatewayError(
            0, "POST %s/indexes/oga-said-boq/namespaces/__default__/documents/search -> timed out after 5.0s" % BASE
        )
        fake = FakeHttp([error])
        query = "add more cement 50kg bag"
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.find_boq_matches(query, PID_A, DEMO_LINES)
        self.assertEqual(result["engine"], "keyword")
        self.assertIn("timed out after 5.0s", result["fallback_reason"])
        self.assertIn("[gateway]", result["fallback_reason"])
        self.assertNotIn(BASE, result["fallback_reason"])
        self.assertNotIn("conn_1", result["fallback_reason"])
        self.assertNotIn("pinecone/conn", result["fallback_reason"])
        self.assertEqual(result["matches"], keyword_search.search_boq(query, DEMO_LINES))
        self.assertEqual(result["matches"][0]["line_no"], 7)
        self.assertEqual(result["matches"][0]["matched_terms"], ["50kg", "cement"])

    def test_http_error_falls_back_to_keyword(self):
        fake = FakeHttp([gateway.GatewayError(
            503, "POST %s/indexes/oga-said-boq/namespaces/__default__/documents/search -> HTTP 503: unavailable" % BASE
        )])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.find_boq_matches("cement", PID_A, DEMO_LINES)
        self.assertEqual(result["engine"], "keyword")
        self.assertIn("HTTP 503", result["fallback_reason"])
        self.assertEqual(result["matches"][0]["line_no"], 7)

    def test_missing_pinecone_env_falls_back_to_keyword(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            result = boq_search.find_boq_matches("cement", PID_A, DEMO_LINES)
        self.assertEqual(result["engine"], "keyword")
        self.assertIn("PINECONE_GW", result["fallback_reason"])
        self.assertEqual(result["matches"][0]["line_no"], 7)
        self.assertEqual(result["matches"][0]["rate_kobo"], 980000)

    def test_empty_pinecone_result_falls_back_to_keyword(self):
        fake = FakeHttp([_json(200, {"matches": []})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.find_boq_matches("cement", PID_A, DEMO_LINES)
        self.assertEqual(result["engine"], "keyword")
        self.assertEqual(result["fallback_reason"], "pinecone returned no usable matches")
        self.assertEqual(result["matches"][0]["line_no"], 7)

    def test_empty_pinecone_and_no_keyword_matches_returns_empty(self):
        fake = FakeHttp([_json(200, {"matches": []})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.find_boq_matches("zzzz", PID_A, DEMO_LINES)
        self.assertEqual(result["engine"], "keyword")
        self.assertEqual(result["matches"], [])
        self.assertEqual(result["fallback_reason"], "pinecone returned no usable matches")

    def test_foreign_only_matches_are_dropped_and_keyword_takes_over(self):
        matches = [_match(PID_B + ":1", 1, 9.0, project_id=PID_B, description="Cement 50kg", unit="bag")]
        fake = FakeHttp([_json(200, {"matches": matches})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.find_boq_matches("cement", PID_A, DEMO_LINES)
        self.assertEqual(result["engine"], "keyword")
        self.assertEqual(result["fallback_reason"], "pinecone returned no usable matches")
        self.assertEqual(result["matches"][0]["line_no"], 7)
        self.assertEqual(result["matches"][0]["rate_kobo"], 980000)

    def test_unexpected_exception_falls_back_and_masks_base(self):
        fake = FakeHttp([RuntimeError("kaput talking to %s" % BASE)])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.find_boq_matches("cement", PID_A, DEMO_LINES)
        self.assertEqual(result["engine"], "keyword")
        self.assertIn("kaput", result["fallback_reason"])
        self.assertNotIn(BASE, result["fallback_reason"])
        self.assertEqual(result["matches"][0]["line_no"], 7)

    def test_blank_query_skips_pinecone_and_returns_keyword_result(self):
        fake = FakeHttp([])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = boq_search.find_boq_matches("   ", PID_A, DEMO_LINES)
        self.assertEqual(fake.calls, [])
        self.assertEqual(result["engine"], "keyword")
        self.assertEqual(result["matches"], [])


class StoreMigrationTests(unittest.TestCase):
    def test_init_db_adds_search_columns_to_an_existing_requests_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.sqlite3"
            conn = sqlite3.connect(str(path))
            conn.executescript(
                "CREATE TABLE requests ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL, created_at TEXT NOT NULL,"
                "status TEXT NOT NULL DEFAULT 'draft', audio_name TEXT NOT NULL, audio_path TEXT NOT NULL,"
                "transcript TEXT NOT NULL, extraction_json TEXT NOT NULL, keyword_json TEXT NOT NULL,"
                "decision TEXT NOT NULL, reason TEXT NOT NULL, notes_json TEXT NOT NULL, matched_line_no INTEGER,"
                "matched_description TEXT, billable_qty TEXT, unit_rate_kobo INTEGER, amount_kobo INTEGER,"
                "sendable INTEGER NOT NULL DEFAULT 0, evidence_status TEXT NOT NULL DEFAULT 'none',"
                "evidence_error TEXT, evidence_file_id TEXT, evidence_name TEXT);"
                "INSERT INTO requests (project_id, created_at, audio_name, audio_path, transcript,"
                "extraction_json, keyword_json, decision, reason, notes_json)"
                " VALUES ('p1','2026-12-27T00:00:00+00:00','a.wav','uploads/a.wav','t','{}','[]','UNSURE','r','[]');"
            )
            conn.commit()
            conn.close()

            store.init_db(path)
            store.init_db(path)  # idempotent

            conn = sqlite3.connect(str(path))
            conn.row_factory = sqlite3.Row
            try:
                columns = {row[1] for row in conn.execute("PRAGMA table_info(requests)").fetchall()}
                row = dict(conn.execute("SELECT search_engine, search_fallback FROM requests").fetchone())
            finally:
                conn.close()
            self.assertIn("search_engine", columns)
            self.assertIn("search_fallback", columns)
            self.assertEqual(row["search_engine"], "keyword")
            self.assertIsNone(row["search_fallback"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
