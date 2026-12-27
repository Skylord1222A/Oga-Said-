#!/usr/bin/env python3
"""Oga Said kill test: speech note -> transcript -> fixed JSON (item, quantity).

For each row of tests/cases.csv the audio file in tests/audio/ is transcribed
with Deepgram and the transcript is sent to Gemini for extraction, both
through Sprites Connector gateway URLs taken from env vars. The transcript is
passed to Gemini as data, never as instructions. Item and quantity are
compared with the expected values; a case passes only when BOTH are right.

Exit codes: 0 = ran, at least 8 passed; 1 = ran, fewer than 8 passed;
2 = config/setup error (no API calls); 3 = gateway error (aborted).
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import gateway  # noqa: E402
from compare import compare_case  # noqa: E402

TARGET_PASS = 8
CASES_CSV = PROJECT_ROOT / "tests" / "cases.csv"
AUDIO_DIR = PROJECT_ROOT / "tests" / "audio"
REAL_CASES_CSV = PROJECT_ROOT / "tests" / "audio-real" / "cases-real.csv"
REAL_AUDIO_DIR = PROJECT_ROOT / "tests" / "audio-real"
SUITES = {
    "synthetic": (CASES_CSV, AUDIO_DIR),
    "real": (REAL_CASES_CSV, REAL_AUDIO_DIR),
}
RUNS_DIR = PROJECT_ROOT / "runs"

EXIT_PASS = 0
EXIT_BELOW_TARGET = 1
EXIT_CONFIG = 2
EXIT_GATEWAY = 3

FATAL_GATEWAY_STATUSES = (0, 401, 403, 404)
CASES_HEADER = ["file", "item", "quantity"]
CSV_COLUMNS = [
    "file",
    "transcript",
    "expected_item",
    "expected_quantity",
    "got_item",
    "got_quantity",
    "got_quantity_type",
    "pass_fail",
    "fail_reason",
]


def _inside_project(path):
    try:
        Path(path).resolve().relative_to(PROJECT_ROOT)
        return True
    except ValueError:
        return False


def load_cases(path):
    path = Path(path)
    if not path.is_file():
        raise gateway.ConfigError("missing cases file: %s" % path)
    cases = []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        header = [h.strip() for h in (reader.fieldnames or [])]
        if header != CASES_HEADER:
            raise gateway.ConfigError(
                "%s header must be exactly %s (got %s)" % (path, ",".join(CASES_HEADER), ",".join(header) or "empty")
            )
        for lineno, row in enumerate(reader, start=2):
            if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
                continue
            name = (row.get("file") or "").strip()
            if not name or "/" in name or "\\" in name or ".." in name:
                raise gateway.ConfigError("%s:%d: bad file value %r" % (path, lineno, name))
            item = (row.get("item") or "").strip() or None
            quantity = (row.get("quantity") or "").strip()
            cases.append({"file": name, "expected_item": item, "expected_quantity": quantity})
    if not cases:
        raise gateway.ConfigError("%s has no cases" % path)
    return cases


def _qty_text(value):
    if value is None:
        return ""
    return str(value)


def execute(cases, audio_dir):
    """Run every case in order. Returns (rows, details, fatal_error)."""
    rows = []
    details = []
    for case in cases:
        audio_path = Path(audio_dir) / case["file"]
        row = {
            "file": case["file"],
            "transcript": "",
            "expected_item": case["expected_item"] or "",
            "expected_quantity": case["expected_quantity"],
            "got_item": "",
            "got_quantity": "",
            "got_quantity_type": "",
            "pass_fail": "FAIL",
            "fail_reason": "",
        }
        detail = {
            "file": case["file"],
            "expected_item": case["expected_item"],
            "expected_quantity": case["expected_quantity"],
            "transcript": None,
            "extraction": None,
            "error": None,
        }
        details.append(detail)

        if not audio_path.is_file():
            row["fail_reason"] = "missing audio file"
            detail["error"] = "missing audio file: %s" % audio_path
            rows.append(row)
            continue

        try:
            transcript = gateway.transcribe(audio_path)
        except gateway.GatewayError as exc:
            if exc.status in FATAL_GATEWAY_STATUSES:
                return rows, details, exc
            row["fail_reason"] = "deepgram error: %s" % exc.message
            detail["error"] = exc.message
            rows.append(row)
            continue
        except gateway.ConfigError as exc:
            row["fail_reason"] = "config error: %s" % exc
            detail["error"] = str(exc)
            rows.append(row)
            continue

        row["transcript"] = transcript
        detail["transcript"] = transcript

        try:
            extraction = gateway.extract(transcript)
        except gateway.GatewayError as exc:
            if exc.status in FATAL_GATEWAY_STATUSES:
                return rows, details, exc
            row["fail_reason"] = "gemini error: %s" % exc.message
            detail["error"] = exc.message
            rows.append(row)
            continue

        detail["extraction"] = extraction
        row["got_item"] = "" if extraction["item"] is None else extraction["item"]
        row["got_quantity"] = _qty_text(extraction["quantity"])
        row["got_quantity_type"] = extraction["quantity_type"]

        verdict = compare_case(
            case["expected_item"], case["expected_quantity"], extraction["item"], extraction["quantity"]
        )
        row["pass_fail"] = "PASS" if verdict["passed"] else "FAIL"
        if not verdict["passed"]:
            row["fail_reason"] = "wrong " + " and ".join(verdict["failed_on"])
        rows.append(row)
    return rows, details, None


def _display(value):
    text = "" if value is None else str(value).strip()
    return text if text else "null"


def _fmt_expected(row):
    return "item=%s qty=%s" % (_display(row["expected_item"]), _display(row["expected_quantity"]))


def _fmt_got(row):
    return "item=%s qty=%s" % (_display(row["got_item"]), _display(row["got_quantity"]))


def format_table(rows):
    headers = ["file", "transcript", "expected", "got", "pass/fail", "note"]
    body = [
        [
            row["file"],
            row["transcript"] or "-",
            _fmt_expected(row),
            _fmt_got(row),
            row["pass_fail"],
            row["fail_reason"],
        ]
        for row in rows
    ]
    widths = [len(h) for h in headers]
    for line in body:
        for idx, cell in enumerate(line):
            widths[idx] = max(widths[idx], len(cell))

    def render(cells):
        return " | ".join(cells[idx].ljust(widths[idx]) for idx in range(len(cells))).rstrip()

    out = [render(headers), "-+-".join("-" * w for w in widths)]
    out.extend(render(line) for line in body)
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Oga Said speech kill test (Deepgram + Gemini through Sprites connectors; target >= 8/10)."
    )
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="print env/file checks and the URLs that would be called; makes no API calls",
    )
    parser.add_argument(
        "--suite",
        choices=sorted(SUITES),
        default="synthetic",
        help="synthetic = TTS clips in tests/audio with tests/cases.csv; real = recordings in tests/audio-real with cases-real.csv",
    )
    parser.add_argument("--cases", default=None, help="cases CSV (file,item,quantity); overrides the suite default")
    parser.add_argument("--audio-dir", default=None, help="directory holding the audio files; overrides the suite default")
    parser.add_argument("--out-dir", default=str(RUNS_DIR), help="where to save results (must be inside the project)")
    args = parser.parse_args(argv)
    suite_cases, suite_audio = SUITES[args.suite]
    if args.cases is None:
        args.cases = str(suite_cases)
    if args.audio_dir is None:
        args.audio_dir = str(suite_audio)

    print("project root: %s" % PROJECT_ROOT)
    if not (PROJECT_ROOT / "AGENTS.md").is_file():
        print("CONFIG ERROR: project root mismatch: %s has no AGENTS.md; refusing to continue" % PROJECT_ROOT)
        return EXIT_CONFIG
    if not _inside_project(args.out_dir):
        print("CONFIG ERROR: --out-dir must stay inside the project (%s): %s" % (PROJECT_ROOT, args.out_dir))
        return EXIT_CONFIG

    try:
        cases = load_cases(Path(args.cases))
    except gateway.ConfigError as exc:
        print("CONFIG ERROR: %s" % exc)
        return EXIT_CONFIG

    audio_dir = Path(args.audio_dir)
    print("suite: %s" % args.suite)
    print("cases: %d from %s" % (len(cases), Path(args.cases)))
    print("audio dir: %s" % audio_dir)

    config_ok = True
    for name in ("DEEPGRAM_GW", "GEMINI_GW"):
        present = bool((os.environ.get(name) or "").strip())
        print("env %s: %s" % (name, "SET" if present else "MISSING"))
        config_ok = config_ok and present
    print(
        "deepgram model: %s (language %s, smart_format true)"
        % (
            gateway.optional_env("OGASAID_DEEPGRAM_MODEL", gateway.DEFAULT_DEEPGRAM_MODEL),
            gateway.optional_env("OGASAID_DEEPGRAM_LANGUAGE", gateway.DEFAULT_DEEPGRAM_LANGUAGE),
        )
    )
    print("gemini model: %s" % gateway.optional_env("OGASAID_GEMINI_MODEL", gateway.DEFAULT_GEMINI_MODEL))

    try:
        if (os.environ.get("DEEPGRAM_GW") or "").strip():
            print("deepgram request URL: %s" % gateway.deepgram_url())
        if (os.environ.get("GEMINI_GW") or "").strip():
            print("gemini request URL: %s" % gateway.gemini_url())
    except gateway.ConfigError as exc:
        print("CONFIG ERROR: %s" % exc)
        config_ok = False

    missing = [case["file"] for case in cases if not (audio_dir / case["file"]).is_file()]
    if missing:
        config_ok = False
        print("MISSING AUDIO (%d): %s" % (len(missing), ", ".join(missing)))
        print(
            "hint: synthetic clips come from tools/make_audio.ps1 on Windows; "
            "for real recordings put the files listed in cases-real.csv into %s" % audio_dir
        )

    if not config_ok:
        return EXIT_CONFIG
    if args.check_config:
        print("CONFIG OK (config check only: no API calls made, no results)")
        return EXIT_PASS

    rows, details, fatal = execute(cases, audio_dir)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if fatal is not None:
        error_path = out_dir / ("killtest_%s_error.json" % stamp)
        error_path.write_text(
            json.dumps(
                {
                    "error": fatal.message,
                    "status": fatal.status,
                    "processed": len(rows),
                    "total": len(cases),
                    "details": details,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print("GATEWAY ERROR: %s" % fatal.message)
        print(
            "ABORTED after %d of %d cases; no table saved. Check the connector access policy "
            "(Sprite name prefix/label, allowed endpoints) and that you are running inside the Sprite."
            % (len(rows), len(cases))
        )
        print("saved error detail: %s" % error_path)
        return EXIT_GATEWAY

    print("")
    print(format_table(rows))
    print("")

    passed = sum(1 for row in rows if row["pass_fail"] == "PASS")
    total = len(rows)

    csv_path = out_dir / ("killtest_%s.csv" % stamp)
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row[key] for key in CSV_COLUMNS})

    json_path = out_dir / ("killtest_%s.json" % stamp)
    json_path.write_text(
        json.dumps(
            {"passed": passed, "total": total, "target": TARGET_PASS, "cases": details},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("saved table: %s" % csv_path)
    print("saved details: %s" % json_path)
    print("TOTAL PASSED: %d/%d (target >= %d)" % (passed, total, TARGET_PASS))
    if passed >= TARGET_PASS:
        print("KILL TEST: PASS")
        return EXIT_PASS
    print("KILL TEST: FAIL (do not add Pinecone yet)")
    return EXIT_BELOW_TARGET


if __name__ == "__main__":
    sys.exit(main())
