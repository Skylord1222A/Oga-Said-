"""Unit tests for evidence.py (Box evidence zip + connector upload). Offline.

Box is a local stub HTTP gateway here; no live Box call is made. The env vars
BOX_GW / BOX_FOLDER_ID point at the stub for the duration of each test.
"""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import evidence  # noqa: E402

ENV_KEYS = ("BOX_GW", "BOX_FOLDER_ID", "OGASAID_BOX_FOLDER_NAME", "OGASAID_BOX_FOLDER_PATH")

FOLDER_OK = {
    "type": "folder",
    "id": "123",
    "name": "Oga Said",
    "item_count": 0,
    "path_collection": {
        "entries": [
            {"type": "folder", "id": "0", "name": "All Files"},
        ],
        "total_count": 1,
    },
}


class BoxStub(BaseHTTPRequestHandler):
    mode = "ok"
    requests = []

    def log_message(self, fmt, *args):
        return

    def _send(self, status, payload):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        BoxStub.requests.append({"method": "GET", "path": self.path, "body": b""})
        if BoxStub.mode == "folder_404":
            return self._send(404, {"type": "error", "status": 404, "message": "Not Found (stub)"})
        if BoxStub.mode == "folder_not_folder":
            return self._send(200, {"type": "file", "id": "123", "name": "Oga Said"})
        if self.path.startswith("/gw/box/conn_b/2.0/folders/123"):
            return self._send(200, FOLDER_OK)
        return self._send(404, {"error": "no stub route", "path": self.path})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        BoxStub.requests.append(
            {"method": "POST", "path": self.path, "body": body, "content_type": self.headers.get("Content-Type", "")}
        )
        if BoxStub.mode == "upload_500":
            return self._send(500, {"type": "error", "status": 500, "message": "Box exploded (stub)"})
        if BoxStub.mode == "upload_garbage":
            return self._send(201, b"<html>not json</html>")
        if self.path == "/gw/box/conn_b/upload/files/content":
            return self._send(201, {"total_count": 1, "entries": [{"type": "file", "id": "555", "name": "stub.zip"}]})
        return self._send(404, {"error": "no stub route", "path": self.path})


def make_row(**overrides):
    row = {
        "id": 7,
        "project_id": "abc123def456",
        "created_at": "2026-12-27T09:00:00+00:00",
        "status": "sent",
        "audio_name": "note.wav",
        "audio_path": "uploads/abc123def456/deadbeef.wav",
        "transcript": "We need forty extra bags of cement for the slab.",
        "extraction_json": json.dumps({
            "action": None, "item": "cement", "quantity": 40, "quantity_type": "additional",
            "unit": "bags", "location": "slab", "who_asked": None,
        }),
        "keyword_json": json.dumps([{"line_no": 1, "description": "Cement (50kg bag)", "score": 2}]),
        "search_engine": "pinecone",
        "search_fallback": None,
        "decision": "MORE_OF_ITEM",
        "reason": "extra 40 bag on top of BOQ line 1 (Cement (50kg bag)) at NGN 8,500.00 each",
        "notes_json": "[]",
        "matched_line_no": 1,
        "matched_description": "Cement (50kg bag)",
        "billable_qty": "40",
        "unit_rate_kobo": 850000,
        "amount_kobo": 34000000,
        "sendable": 1,
        "evidence_status": "none",
        "evidence_error": None,
        "evidence_file_id": None,
        "evidence_name": None,
    }
    row.update(overrides)
    return row


DECISION_INFO = {
    "decision": "approved",
    "decided_at": "2026-12-27T10:00:00+00:00",
    "project_name": "Lekki Duplex",
    "link_id": 3,
}


class BuildZipTests(unittest.TestCase):
    def test_zip_contents_and_manifest(self):
        audio = b"RIFF-fake-wav-bytes"
        name, blob, manifest = evidence.build_evidence_zip(make_row(), audio, DECISION_INFO)
        self.assertEqual(name, "oga-said-abc123def456-request-7-approved.zip")
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            names = set(archive.namelist())
            self.assertEqual(
                names,
                {"audio/note.wav", "transcript.txt", "price.json", "decision.json", "manifest.json"},
            )
            self.assertEqual(archive.read("audio/note.wav"), audio)
            self.assertEqual(
                archive.read("transcript.txt").decode("utf-8"),
                "We need forty extra bags of cement for the slab.",
            )
            price = json.loads(archive.read("price.json").decode("utf-8"))
            self.assertEqual(price["decision"], "MORE_OF_ITEM")
            self.assertEqual(price["amount_kobo"], 34000000)
            self.assertEqual(price["amount_ngn"], "NGN 340,000.00")
            self.assertEqual(price["billable_qty"], "40")
            self.assertEqual(price["unit_rate_kobo"], 850000)
            self.assertEqual(price["project_name"], "Lekki Duplex")
            self.assertEqual(price["extraction"]["item"], "cement")
            self.assertEqual(price["keyword_matches"][0]["line_no"], 1)
            self.assertEqual(price["search_engine"], "pinecone")
            self.assertIsNone(price["search_fallback"])
            decision = json.loads(archive.read("decision.json").decode("utf-8"))
            self.assertEqual(decision["decision"], "approved")
            self.assertEqual(decision["decided_at"], "2026-12-27T10:00:00+00:00")
            stored_manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            self.assertEqual(stored_manifest, manifest)
            for file_name, digest in manifest["files"].items():
                self.assertEqual(hashlib.sha256(archive.read(file_name)).hexdigest(), digest)
            self.assertNotIn("manifest.json", manifest["files"])

    def test_audio_name_cannot_escape_the_zip_folder(self):
        row = make_row(audio_name="../../evil.wav")
        name, blob, manifest = evidence.build_evidence_zip(row, b"x", DECISION_INFO)
        with zipfile.ZipFile(io.BytesIO(blob)) as archive:
            self.assertIn("audio/evil.wav", archive.namelist())
            self.assertTrue(all(".." not in entry for entry in archive.namelist()))
        self.assertIn("audio/evil.wav", manifest["files"])


class UploadEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), BoxStub)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%d" % cls.port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        BoxStub.mode = "ok"
        BoxStub.requests = []
        self.saved_env = {key: os.environ.get(key) for key in ENV_KEYS}
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ["BOX_GW"] = self.base + "/gw/box/conn_b"
        os.environ["BOX_FOLDER_ID"] = "123"
        self.tmp = Path(tempfile.mkdtemp(prefix="oga_said_evidence_"))
        self.audio_path = self.tmp / "note.wav"
        self.audio_path.write_bytes(b"RIFF-fake-wav-bytes")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        for key, value in self.saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _posts(self):
        return [r for r in BoxStub.requests if r["method"] == "POST"]

    def test_upload_ok_proves_folder_first_then_posts_zip(self):
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "uploaded", result)
        self.assertEqual(result["file_id"], "555")
        self.assertEqual(result["name"], "oga-said-abc123def456-request-7-approved.zip")
        self.assertEqual([r["method"] for r in BoxStub.requests], ["GET", "POST"])
        get_path = BoxStub.requests[0]["path"]
        self.assertIn("/gw/box/conn_b/2.0/folders/123?", get_path)
        self.assertIn("fields=name%2Ctype%2Cpath_collection%2Citem_count", get_path)
        post = self._posts()[0]
        self.assertEqual(post["path"], "/gw/box/conn_b/upload/files/content")
        self.assertTrue(post["content_type"].startswith("multipart/form-data; boundary="))
        body = post["body"]
        self.assertIn(b'name="attributes"', body)
        self.assertIn(b'"name": "oga-said-abc123def456-request-7-approved.zip"', body)
        self.assertIn(b'"parent": {"id": "123"}', body)
        self.assertIn(b'name="file"; filename="oga-said-abc123def456-request-7-approved.zip"', body)
        self.assertIn(b"Content-Type: application/zip", body)
        self.assertIn(b"PK\x03\x04", body)

    def test_matching_expectations_still_upload(self):
        os.environ["OGASAID_BOX_FOLDER_NAME"] = "Oga Said"
        os.environ["OGASAID_BOX_FOLDER_PATH"] = "/Oga Said"
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "uploaded", result)
        self.assertEqual(len(self._posts()), 1)

    def test_folder_name_mismatch_stops_before_upload(self):
        os.environ["OGASAID_BOX_FOLDER_NAME"] = "Evidence"
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "failed")
        self.assertIn("name mismatch", result["error"])
        self.assertEqual(self._posts(), [])
        self.assertEqual(len(BoxStub.requests), 1)

    def test_folder_path_mismatch_stops_before_upload(self):
        os.environ["OGASAID_BOX_FOLDER_PATH"] = "/Oga Said/Evidence"
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "failed")
        self.assertIn("path mismatch", result["error"])
        self.assertEqual(self._posts(), [])

    def test_folder_lookup_404_fails_without_upload(self):
        BoxStub.mode = "folder_404"
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "failed")
        self.assertIn("folder lookup failed", result["error"])
        self.assertEqual(self._posts(), [])

    def test_folder_lookup_not_a_folder_fails(self):
        BoxStub.mode = "folder_not_folder"
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self._posts(), [])

    def test_upload_http_500_is_failed(self):
        BoxStub.mode = "upload_500"
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "failed")
        self.assertIn("HTTP 500", result["error"])
        self.assertEqual(len(self._posts()), 1)

    def test_unexpected_box_response_is_failed(self):
        BoxStub.mode = "upload_garbage"
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "failed")
        self.assertIn("unexpected Box response", result["error"])

    def test_missing_env_is_not_configured_and_makes_no_calls(self):
        os.environ.pop("BOX_GW", None)
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "not_configured")
        self.assertEqual(BoxStub.requests, [])

        os.environ["BOX_GW"] = self.base + "/gw/box/conn_b"
        os.environ.pop("BOX_FOLDER_ID", None)
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "not_configured")
        self.assertEqual(BoxStub.requests, [])

    def test_non_numeric_folder_id_fails_without_calls(self):
        os.environ["BOX_FOLDER_ID"] = "abc"
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.audio_path)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(BoxStub.requests, [])

    def test_missing_audio_file_fails_before_upload(self):
        result = evidence.upload_evidence_pack(make_row(), DECISION_INFO, self.tmp / "missing.wav")
        self.assertEqual(result["status"], "failed")
        self.assertIn("cannot read audio", result["error"])
        self.assertEqual(self._posts(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
