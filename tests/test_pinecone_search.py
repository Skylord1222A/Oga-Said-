"""Unit tests for Pinecone BOQ search and the keyword-vs-Pinecone comparison. Offline."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import boq  # noqa: E402
import gateway  # noqa: E402
import pinecone_compare  # noqa: E402
import pinecone_search  # noqa: E402

DEMO_CSV = (Path(__file__).resolve().parent / "boq-demo.csv").read_text(encoding="utf-8")
DEMO_LINES = boq.parse_boq_csv(DEMO_CSV)
BASE = "https://gw.example/pinecone/conn_1"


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


class PineconeSearchTests(unittest.TestCase):
    def test_documents_shape(self):
        docs = pinecone_search.to_documents(DEMO_LINES)
        self.assertEqual(len(docs), 8)
        first = docs[0]
        self.assertEqual(first["_id"], "1")
        self.assertEqual(first["text"], "13A double socket outlet point")
        self.assertEqual(first["line_no"], 1)
        self.assertEqual(first["description"], "13A double socket outlet point")
        self.assertEqual(first["unit"], "no")
        self.assertEqual([doc["_id"] for doc in docs], [str(n) for n in range(1, 9)])

    def test_upsert_request_shape(self):
        fake = FakeHttp([_json(202, {"upserted_count": 8})])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE + "/"}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            result = pinecone_search.upsert_boq(DEMO_LINES)
        self.assertEqual(result, {"upserted_count": 8})
        call = fake.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], BASE + "/indexes/oga-said-boq/namespaces/__default__/documents/upsert")
        self.assertEqual(call["headers"]["X-Pinecone-Api-Version"], "2026-10")
        self.assertEqual(call["headers"]["Content-Type"], "application/json")
        self.assertNotIn("Api-Key", call["headers"])
        sent = json.loads(call["body"].decode("utf-8"))
        self.assertEqual(len(sent["documents"]), 8)
        self.assertEqual(sent["documents"][3]["text"], "PVC pipe 110mm")

    def test_search_request_shape_and_result_mapping(self):
        fake = FakeHttp([_json(200, {
            "matches": [
                {"_id": "1", "line_no": 1.0, "_score": 0.91, "description": "13A double socket outlet point", "unit": "no"},
                {"_id": "doc-x", "line_no": 2, "_score": None, "description": "Six inch sandcrete blocks"},
            ],
            "namespace": "__default__",
            "usage": {"read_units": 1},
        })])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            results = pinecone_search.search_boq("add two sockets for Paulo")
        call = fake.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], BASE + "/indexes/oga-said-boq/namespaces/__default__/documents/search")
        self.assertEqual(call["headers"]["X-Pinecone-Api-Version"], "2026-10")
        sent = json.loads(call["body"].decode("utf-8"))
        self.assertEqual(sent["top_k"], 3)
        self.assertEqual(sent["score_by"], [{"type": "text", "fields": ["text"], "query": "add two sockets for Paulo"}])
        self.assertEqual(sent["include_fields"], ["line_no", "description", "unit"])
        self.assertEqual(results[0], {
            "line_no": 1,
            "description": "13A double socket outlet point",
            "unit": "no",
            "score": 0.91,
        })
        self.assertEqual(results[1]["line_no"], 2)
        self.assertIsNone(results[1]["score"])
        self.assertEqual(results[1]["unit"], "")

    def test_empty_query_makes_no_request(self):
        fake = FakeHttp([])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            self.assertEqual(pinecone_search.search_boq(""), [])
            self.assertEqual(pinecone_search.search_boq("   "), [])
            self.assertEqual(pinecone_search.search_boq(None), [])
        self.assertEqual(fake.calls, [])

    def test_missing_gateway_env_is_config_error(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(gateway.ConfigError):
                pinecone_search.search_boq("cement")

    def test_index_name_override(self):
        fake = FakeHttp([_json(200, {"matches": []})])
        env = {"PINECONE_GW": BASE, "OGASAID_PINECONE_INDEX": "custom-index"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            self.assertEqual(pinecone_search.search_boq("cement"), [])
        self.assertEqual(fake.calls[0]["url"], BASE + "/indexes/custom-index/namespaces/__default__/documents/search")

    def test_gateway_error_hides_gateway_base(self):
        error = gateway.GatewayError(
            401, "POST %s/indexes/oga-said-boq/namespaces/__default__/documents/search -> HTTP 401: Unauthorized" % BASE
        )
        fake = FakeHttp([error])
        with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                mock.patch.object(gateway, "http_request", fake):
            with self.assertRaises(gateway.GatewayError) as caught:
                pinecone_search.search_boq("cement")
        self.assertEqual(caught.exception.status, 401)
        self.assertIn("${PINECONE_GW}", caught.exception.message)
        self.assertNotIn(BASE, caught.exception.message)

    def test_malformed_responses_are_gateway_errors(self):
        cases = [
            (200, b"not json"),
            _json(200, {"unexpected": True}),
            _json(202, {"unexpected": True}),
        ]
        for index, response in enumerate(cases):
            fake = FakeHttp([response])
            with mock.patch.dict(os.environ, {"PINECONE_GW": BASE}, clear=True), \
                    mock.patch.object(gateway, "http_request", fake):
                with self.assertRaises(gateway.GatewayError):
                    if index == len(cases) - 1:
                        pinecone_search.upsert_boq(DEMO_LINES)
                    else:
                        pinecone_search.search_boq("cement")


class CompareHelperTests(unittest.TestCase):
    def test_query_text_matches_app_join(self):
        case = {
            "file": "case02.m4a",
            "transcript": "Add 20 inches of cyst block for fence.",
            "extraction": {
                "action": "add", "item": "cyst block", "quantity": 20, "quantity_type": "additional",
                "unit": "inches", "location": "fence", "who_asked": None,
            },
        }
        self.assertEqual(
            pinecone_compare.build_query_text(case),
            "cyst block fence inches add Add 20 inches of cyst block for fence.",
        )

    def test_target_lines_follow_expected_item(self):
        self.assertEqual(pinecone_compare.target_lines("sockets", DEMO_LINES), [1])
        self.assertEqual(pinecone_compare.target_lines("sharp sand", DEMO_LINES), [3])
        self.assertEqual(pinecone_compare.target_lines("roofing sheets", DEMO_LINES), [8])
        self.assertEqual(pinecone_compare.target_lines("", DEMO_LINES), [])
        self.assertEqual(pinecone_compare.target_lines(None, DEMO_LINES), [])
        self.assertEqual(pinecone_compare.target_lines("chandeliers", DEMO_LINES), [])


class OfflineEndToEndTests(unittest.TestCase):
    """Runs pinecone_compare.main with a fake Pinecone HTTP layer (no network)."""

    def _fake_pinecone(self, calls):
        def handler(method, url, body=None, headers=None, timeout=None):
            calls.append({"method": method, "url": url, "headers": headers or {}, "body": body})
            if url.endswith("/documents/upsert"):
                docs = json.loads(body.decode("utf-8"))["documents"]
                return _json(202, {"upserted_count": len(docs)})
            if url.endswith("/documents/search"):
                sent = json.loads(body.decode("utf-8"))
                query_tokens = set(pinecone_compare.keyword_search.tokenize(sent["score_by"][0]["query"]))
                matches = []
                for line in DEMO_LINES:
                    shared = query_tokens & set(pinecone_compare.keyword_search.tokenize(line["description"]))
                    if shared:
                        matches.append({
                            "_id": str(line["line_no"]),
                            "line_no": line["line_no"],
                            "_score": float(len(shared)),
                            "description": line["description"],
                            "unit": line["unit"],
                        })
                matches.sort(key=lambda item: (-item["_score"], item["line_no"]))
                return _json(200, {"matches": matches[:sent["top_k"]], "namespace": "__default__", "usage": {"read_units": 1}})
            return _json(404, {"error": "unexpected path"})
        return handler

    def _cases_file(self, directory):
        cases = {"passed": 3, "total": 3, "target": 8, "cases": [
            {"file": "case01.m4a", "expected_item": "sockets", "expected_quantity": 2,
             "transcript": "Okay, client say add two sockets for Paulo",
             "extraction": {"action": "add", "item": "sockets", "quantity": 2, "quantity_type": "additional",
                            "unit": None, "location": None, "who_asked": "client"}},
            {"file": "case10.m4a", "expected_item": None, "expected_quantity": "",
             "transcript": "I will call you after lunch.", "extraction": {}},
        ]}
        path = Path(directory) / "cases.json"
        path.write_text(json.dumps(cases), encoding="utf-8")
        return path

    def test_main_runs_and_writes_report(self):
        calls = []
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent.parent) as tmp:
            cases_path = self._cases_file(tmp)
            out_dir = Path(tmp) / "out"
            env = {"PINECONE_GW": BASE}
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(gateway, "http_request", self._fake_pinecone(calls)), \
                    mock.patch("builtins.print"):
                code = pinecone_compare.main([
                    "--cases-json", str(cases_path), "--out-dir", str(out_dir),
                    "--poll-interval", "0", "--ready-timeout", "1",
                ])
            self.assertEqual(code, 0)
            reports = list(out_dir.glob("pinecone_compare_*.json"))
            self.assertEqual(len(reports), 1)
            report = json.loads(reports[0].read_text(encoding="utf-8"))
            self.assertEqual(report["upserted_count"], 8)
            self.assertEqual(report["summary"], {
                "cases_total": 2,
                "cases_with_target": 1,
                "cases_without_target": 1,
                "keyword_hit_at_1": 1,
                "keyword_hit_at_3": 1,
                "pinecone_hit_at_1": 1,
                "pinecone_hit_at_3": 1,
                "top1_agree": 2,
                "top3_set_agree": 2,
            })
            rows = {row["file"]: row for row in report["rows"]}
            self.assertEqual(rows["case01.m4a"]["pinecone_top3"], [1])
            self.assertEqual(rows["case10.m4a"]["pinecone_top3"], [])
            self.assertEqual(rows["case10.m4a"]["note"], "no material in transcript (empty control)")
            self.assertEqual(len(list(out_dir.glob("pinecone_compare_*.csv"))), 1)
            for call in calls:
                self.assertEqual(call["headers"].get("X-Pinecone-Api-Version"), "2026-10")

    def test_main_requires_pinecone_gw(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent.parent) as tmp:
            cases_path = self._cases_file(tmp)
            with mock.patch.dict(os.environ, {}, clear=True), mock.patch("builtins.print"):
                code = pinecone_compare.main(["--cases-json", str(cases_path), "--out-dir", str(Path(tmp) / "out")])
            self.assertEqual(code, pinecone_compare.EXIT_CONFIG)


if __name__ == "__main__":
    unittest.main(verbosity=2)
