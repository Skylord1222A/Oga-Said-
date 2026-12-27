"""End-to-end PLUMBING test against a local stub gateway.

NO live APIs are called here. The stub stands in for the Sprites gateway
(Deepgram, Gemini, Box) so the CLI scripts, env handling, URL building, HTTP
plumbing, table output and exit codes can be exercised offline. Results from
this test are MOCK plumbing results only and say nothing about real
transcription or extraction quality.
"""
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRANSCRIPT_A = "We need forty extra bags of cement for the slab."
TRANSCRIPT_B = "We need paint for the living room."
TRANSCRIPT_C = "Hello, I will call you back after lunch."

EXTRACTIONS = {
    TRANSCRIPT_A: {
        "action": "add cement",
        "item": "cement",
        "quantity": 40,
        "quantity_type": "additional",
        "unit": "bags",
        "location": "slab",
        "who_asked": None,
    },
    TRANSCRIPT_B: {
        "action": None,
        "item": "paint",
        "quantity": None,
        "quantity_type": "unknown",
        "unit": None,
        "location": "living room",
        "who_asked": None,
    },
    TRANSCRIPT_C: {
        "action": None,
        "item": None,
        "quantity": None,
        "quantity_type": "unknown",
        "unit": None,
        "location": None,
        "who_asked": None,
    },
}


class StubHandler(BaseHTTPRequestHandler):
    requests = []
    hash_to_transcript = {}

    def log_message(self, fmt, *args):
        return

    def _send(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        StubHandler.requests.append({"method": "GET", "path": self.path, "body": b""})
        if self.path.startswith("/gw/forbidden/"):
            return self._send(403, {"error": "endpoint not allowed (stub)"})
        if self.path.startswith("/gw/box/") and "/2.0/folders/123" in self.path:
            return self._send(
                200,
                {
                    "type": "folder",
                    "id": "123",
                    "name": "Evidence",
                    "item_count": 0,
                    "path_collection": {
                        "entries": [
                            {"type": "folder", "id": "0", "name": "All Files"},
                            {"type": "folder", "id": "55", "name": "Oga Said"},
                        ],
                        "total_count": 2,
                    },
                },
            )
        if self.path.startswith("/gw/box/") and "/2.0/folders/" in self.path:
            return self._send(404, {"type": "error", "status": 404, "message": "Not Found (stub)"})
        return self._send(404, {"error": "no stub route", "path": self.path})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        StubHandler.requests.append(
            {
                "method": "POST",
                "path": self.path,
                "body": body,
                "content_type": self.headers.get("Content-Type", ""),
            }
        )
        if self.path.startswith("/gw/forbidden/"):
            return self._send(403, {"error": "endpoint not allowed (stub)"})
        if self.path.startswith("/gw/deepgram/") and "/v1/listen" in self.path:
            transcript = StubHandler.hash_to_transcript.get(hashlib.sha256(body).hexdigest())
            if transcript is None:
                return self._send(400, {"error": "unknown stub audio"})
            return self._send(
                200,
                {"results": {"channels": [{"alternatives": [{"transcript": transcript, "confidence": 0.99}]}]}},
            )
        if self.path.startswith("/gw/gemini/") and ":generateContent" in self.path:
            request = json.loads(body.decode("utf-8"))
            user_text = request["contents"][0]["parts"][0]["text"]
            transcript = json.loads(user_text[user_text.index("{"):])["transcript"]
            extraction = EXTRACTIONS.get(
                transcript,
                {"action": None, "item": None, "quantity": None, "quantity_type": "unknown", "unit": None, "location": None, "who_asked": None},
            )
            return self._send(200, {"candidates": [{"content": {"parts": [{"text": json.dumps(extraction)}]}}]})
        if self.path.startswith("/gw/box/") and self.path.endswith("/upload/files/content"):
            return self._send(201, {"total_count": 1, "entries": [{"type": "file", "id": "777", "name": "stub-upload.txt"}]})
        return self._send(404, {"error": "no stub route", "path": self.path})


class StubGatewayTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%d" % cls.port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        StubHandler.requests = []
        StubHandler.hash_to_transcript = {}
        self.tempdir = Path(tempfile.mkdtemp(prefix="oga_said_stub_"))
        self.out_dirs = []

    def tearDown(self):
        shutil.rmtree(self.tempdir, ignore_errors=True)
        for path in self.out_dirs:
            shutil.rmtree(path, ignore_errors=True)

    # helpers -------------------------------------------------------------

    def _env(self, **overrides):
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("OGASAID_")
            and k not in ("DEEPGRAM_GW", "GEMINI_GW", "BOX_GW", "BOX_FOLDER_ID")
        }
        env.update(overrides)
        return env

    def _out_dir(self, name):
        path = PROJECT_ROOT / "runs" / ("_stub_test_%s_%d" % (name, os.getpid()))
        self.out_dirs.append(path)
        return str(path)

    def _run(self, script, args, env):
        return subprocess.run(
            [sys.executable, str(PROJECT_ROOT / script)] + args,
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )

    def _make_cases(self, rows):
        """rows: [(filename, bytes_payload, transcript_or_None, expected_item, expected_qty)]"""
        audio_dir = self.tempdir / "audio"
        audio_dir.mkdir(exist_ok=True)
        lines = ["file,item,quantity"]
        for filename, payload, transcript, item, qty in rows:
            (audio_dir / filename).write_bytes(payload)
            if transcript is not None:
                StubHandler.hash_to_transcript[hashlib.sha256(payload).hexdigest()] = transcript
            lines.append("%s,%s,%s" % (filename, item, qty))
        cases = self.tempdir / "cases.csv"
        cases.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return str(cases), str(audio_dir)

    def _ten_passing_rows(self):
        rows = []
        for i in range(1, 9):
            rows.append(("clip%02d.wav" % i, ("stub-audio-%d" % i).encode(), TRANSCRIPT_A, "cement", "40"))
        rows.append(("clip09.wav", b"stub-audio-9", TRANSCRIPT_B, "paint", ""))
        rows.append(("clip10.wav", b"stub-audio-10", TRANSCRIPT_C, "", ""))
        return rows

    # killtest ------------------------------------------------------------

    def test_killtest_all_pass_exit_0(self):
        cases, audio = self._make_cases(self._ten_passing_rows())
        out_dir = self._out_dir("kill_pass")
        result = self._run(
            "killtest.py",
            ["--cases", cases, "--audio-dir", audio, "--out-dir", out_dir],
            self._env(
                DEEPGRAM_GW=self.base + "/gw/deepgram/conn_stub",
                GEMINI_GW=self.base + "/gw/gemini/conn_stub",
            ),
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("TOTAL PASSED: 10/10", result.stdout)
        self.assertIn("KILL TEST: PASS", result.stdout)

        csv_files = list(Path(out_dir).glob("killtest_*.csv"))
        self.assertEqual(len(csv_files), 1)
        with csv_files[0].open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(row["pass_fail"] == "PASS" for row in rows))
        self.assertEqual(rows[0]["transcript"], TRANSCRIPT_A)
        self.assertEqual(rows[9]["got_item"], "")
        self.assertEqual(rows[9]["got_quantity"], "")

        # every request went to the stub gateway with the expected path and no auth header
        deepgram = [r for r in StubHandler.requests if "/gw/deepgram/" in r["path"]]
        gemini = [r for r in StubHandler.requests if "/gw/gemini/" in r["path"]]
        self.assertEqual(len(deepgram), 10)
        self.assertEqual(len(gemini), 10)
        self.assertIn("/v1/listen?", deepgram[0]["path"])
        self.assertIn("model=nova-3", deepgram[0]["path"])
        self.assertIn("smart_format=true", deepgram[0]["path"])
        self.assertIn("/v1beta/models/gemini-3.5-flash-lite:generateContent", gemini[0]["path"])
        self.assertTrue(deepgram[0]["content_type"].startswith("audio/wav"))

    def test_killtest_below_target_exit_1(self):
        rows = self._ten_passing_rows()
        for idx in (0, 1, 2):
            rows[idx] = (rows[idx][0], rows[idx][1], rows[idx][2], "cement", "999")
        cases, audio = self._make_cases(rows)
        out_dir = self._out_dir("kill_fail")
        result = self._run(
            "killtest.py",
            ["--cases", cases, "--audio-dir", audio, "--out-dir", out_dir],
            self._env(
                DEEPGRAM_GW=self.base + "/gw/deepgram/conn_stub",
                GEMINI_GW=self.base + "/gw/gemini/conn_stub",
            ),
        )
        self.assertEqual(result.returncode, 1, msg=result.stdout + result.stderr)
        self.assertIn("TOTAL PASSED: 7/10", result.stdout)
        self.assertIn("KILL TEST: FAIL", result.stdout)
        self.assertIn("wrong quantity", result.stdout)

    def test_killtest_missing_env_exit_2_and_no_network(self):
        cases, audio = self._make_cases(self._ten_passing_rows())
        result = self._run("killtest.py", ["--cases", cases, "--audio-dir", audio], self._env())
        self.assertEqual(result.returncode, 2, msg=result.stdout + result.stderr)
        self.assertIn("env DEEPGRAM_GW: MISSING", result.stdout)
        self.assertIn("env GEMINI_GW: MISSING", result.stdout)
        self.assertEqual(StubHandler.requests, [])

    def test_killtest_check_config_exit_0_no_calls(self):
        cases, audio = self._make_cases(self._ten_passing_rows())
        result = self._run(
            "killtest.py",
            ["--check-config", "--cases", cases, "--audio-dir", audio],
            self._env(
                DEEPGRAM_GW=self.base + "/gw/deepgram/conn_stub",
                GEMINI_GW=self.base + "/gw/gemini/conn_stub",
            ),
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("CONFIG OK", result.stdout)
        self.assertIn("/gw/deepgram/conn_stub/v1/listen", result.stdout)
        self.assertIn("/gw/gemini/conn_stub/v1beta/models/gemini-3.5-flash-lite:generateContent", result.stdout)
        self.assertEqual(StubHandler.requests, [])

    def test_killtest_gateway_403_aborts_exit_3(self):
        cases, audio = self._make_cases(self._ten_passing_rows())
        out_dir = self._out_dir("kill_403")
        result = self._run(
            "killtest.py",
            ["--cases", cases, "--audio-dir", audio, "--out-dir", out_dir],
            self._env(
                DEEPGRAM_GW=self.base + "/gw/deepgram/conn_stub",
                GEMINI_GW=self.base + "/gw/forbidden/gemini/conn_stub",
            ),
        )
        self.assertEqual(result.returncode, 3, msg=result.stdout + result.stderr)
        self.assertIn("GATEWAY ERROR", result.stdout)
        self.assertIn("ABORTED after 0 of 10 cases", result.stdout)
        self.assertEqual(list(Path(out_dir).glob("killtest_*.csv")), [])

    def test_killtest_missing_audio_reported_as_fail(self):
        rows = self._ten_passing_rows()
        cases, audio = self._make_cases(rows)
        (Path(audio) / "clip03.wav").unlink()
        out_dir = self._out_dir("kill_missing_audio")
        result = self._run(
            "killtest.py",
            ["--check-config", "--cases", cases, "--audio-dir", audio],
            self._env(
                DEEPGRAM_GW=self.base + "/gw/deepgram/conn_stub",
                GEMINI_GW=self.base + "/gw/gemini/conn_stub",
            ),
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("MISSING AUDIO (1): clip03.wav", result.stdout)

    # box_check -----------------------------------------------------------

    def test_box_check_success_exit_0(self):
        out_dir = self._out_dir("box_ok")
        result = self._run(
            "box_check.py",
            ["--out-dir", out_dir],
            self._env(
                BOX_GW=self.base + "/gw/box/conn_stub",
                BOX_FOLDER_ID="123",
                OGASAID_BOX_FOLDER_NAME="Evidence",
                OGASAID_BOX_FOLDER_PATH="/Oga Said/Evidence",
            ),
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("box folder proven: id=123 name=Evidence path=/Oga Said/Evidence", result.stdout)
        self.assertIn("box upload HTTP 201", result.stdout)
        self.assertIn('"id": "777"', result.stdout)
        self.assertIn("BOX CHECK: PASS", result.stdout)

        gets = [r for r in StubHandler.requests if r["method"] == "GET"]
        posts = [r for r in StubHandler.requests if r["method"] == "POST"]
        self.assertEqual(len(gets), 1)
        self.assertIn("/2.0/folders/123?", gets[0]["path"])
        self.assertEqual(len(posts), 1)
        self.assertTrue(posts[0]["path"].endswith("/upload/files/content"))
        self.assertTrue(posts[0]["content_type"].startswith("multipart/form-data; boundary="))
        body = posts[0]["body"]
        self.assertIn(b'name="attributes"', body)
        self.assertIn(b'"parent": {"id": "123"}', body)
        self.assertIn(b'name="file"; filename="oga-said-box-check-', body)
        self.assertIn(b"proof: Sprites Box connector upload into folder id 123 (/Oga Said/Evidence)", body)
        self.assertEqual(len(list(Path(out_dir).glob("box_check_*.json"))), 1)

    def test_box_check_folder_mismatch_stops_before_upload(self):
        out_dir = self._out_dir("box_mismatch")
        result = self._run(
            "box_check.py",
            ["--out-dir", out_dir],
            self._env(
                BOX_GW=self.base + "/gw/box/conn_stub",
                BOX_FOLDER_ID="123",
                OGASAID_BOX_FOLDER_NAME="Wrong Folder",
            ),
        )
        self.assertEqual(result.returncode, 2, msg=result.stdout + result.stderr)
        self.assertIn("FOLDER MISMATCH", result.stdout)
        self.assertIn("STOPPING", result.stdout)
        posts = [r for r in StubHandler.requests if r["method"] == "POST"]
        self.assertEqual(posts, [])
        self.assertFalse(Path(out_dir).exists())

    def test_box_check_path_mismatch_stops_before_upload(self):
        result = self._run(
            "box_check.py",
            ["--out-dir", self._out_dir("box_path_mismatch")],
            self._env(
                BOX_GW=self.base + "/gw/box/conn_stub",
                BOX_FOLDER_ID="123",
                OGASAID_BOX_FOLDER_PATH="/Oga Said/Other",
            ),
        )
        self.assertEqual(result.returncode, 2, msg=result.stdout + result.stderr)
        self.assertIn("OGASAID_BOX_FOLDER_PATH expected", result.stdout)
        self.assertEqual([r for r in StubHandler.requests if r["method"] == "POST"], [])

    def test_box_check_dry_run_no_upload(self):
        result = self._run(
            "box_check.py",
            ["--dry-run", "--out-dir", self._out_dir("box_dry")],
            self._env(BOX_GW=self.base + "/gw/box/conn_stub", BOX_FOLDER_ID="123"),
        )
        self.assertEqual(result.returncode, 0, msg=result.stdout + result.stderr)
        self.assertIn("DRY RUN", result.stdout)
        self.assertEqual([r for r in StubHandler.requests if r["method"] == "POST"], [])

    def test_box_check_unknown_folder_exit_3_no_upload(self):
        result = self._run(
            "box_check.py",
            ["--out-dir", self._out_dir("box_404")],
            self._env(BOX_GW=self.base + "/gw/box/conn_stub", BOX_FOLDER_ID="999"),
        )
        self.assertEqual(result.returncode, 3, msg=result.stdout + result.stderr)
        self.assertIn("BOX FOLDER CHECK FAILED", result.stdout)
        self.assertIn("nothing was uploaded", result.stdout)
        self.assertEqual([r for r in StubHandler.requests if r["method"] == "POST"], [])

    def test_box_check_non_numeric_folder_id_exit_2(self):
        result = self._run(
            "box_check.py",
            ["--out-dir", self._out_dir("box_badid")],
            self._env(BOX_GW=self.base + "/gw/box/conn_stub", BOX_FOLDER_ID="abc"),
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(StubHandler.requests, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
