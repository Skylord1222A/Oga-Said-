#!/usr/bin/env python3
"""Keyword BOQ search vs Pinecone BOQ search on the same cases.

Reads saved real-voice extractions from a kill-test JSON (no Deepgram or
Gemini calls), builds each case's query text exactly as app.py does, upserts
the demo BOQ lines into the Pinecone document index, waits until every line is
searchable, then runs keyword_search.search_boq and pinecone_search.search_boq
with the same top-3 limit over the same lines.

Exit codes: 0 = ran and report saved; 2 = config/setup error; 3 = gateway error.
"""
from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import boq  # noqa: E402
import compare  # noqa: E402
import gateway  # noqa: E402
import keyword_search  # noqa: E402
import pinecone_search  # noqa: E402

DEFAULT_BOQ = PROJECT_ROOT / "tests" / "boq-demo.csv"
DEFAULT_CASES_JSON = PROJECT_ROOT / "runs" / "killtest_20261227T001607Z.json"
RUNS_DIR = PROJECT_ROOT / "runs"
TOP_K = 3

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_GATEWAY = 3

CSV_COLUMNS = [
    "file",
    "expected_item",
    "target_line",
    "query_text",
    "keyword_top3",
    "pinecone_top3",
    "keyword_rank",
    "pinecone_rank",
    "keyword_hit_at_1",
    "keyword_hit_at_3",
    "pinecone_hit_at_1",
    "pinecone_hit_at_3",
    "note",
]


def _inside_project(path):
    try:
        Path(path).resolve().relative_to(PROJECT_ROOT)
        return True
    except ValueError:
        return False


def load_boq(path):
    path = Path(path)
    if not path.is_file():
        raise gateway.ConfigError("missing BOQ file: %s" % path)
    try:
        return boq.parse_boq_csv(path.read_text(encoding="utf-8-sig"))
    except boq.BoqError as exc:
        raise gateway.ConfigError("bad BOQ file %s: %s" % (path, exc)) from None


def load_cases(path):
    path = Path(path)
    if not path.is_file():
        raise gateway.ConfigError("missing saved kill-test JSON: %s" % path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        cases = payload["cases"]
    except (ValueError, KeyError, TypeError) as exc:
        raise gateway.ConfigError("bad cases JSON %s: %s" % (path, exc)) from None
    if not isinstance(cases, list) or not cases:
        raise gateway.ConfigError("%s has no cases" % path)
    for case in cases:
        if not isinstance(case, dict) or not case.get("file"):
            raise gateway.ConfigError("%s has a case without a file name" % path)
    return cases


def build_query_text(case):
    """Same join as app.py uses for keyword search."""
    extraction = case.get("extraction") or {}
    transcript = case.get("transcript") or ""
    return " ".join(
        str(value)
        for value in (
            extraction.get("item"),
            extraction.get("location"),
            extraction.get("unit"),
            extraction.get("action"),
            transcript,
        )
        if value
    )


def _contains_in_order(haystack, needle):
    if not needle:
        return False
    width = len(needle)
    if width > len(haystack):
        return False
    return any(haystack[i:i + width] == needle for i in range(len(haystack) - width + 1))


def target_lines(expected_item, boq_lines):
    """BOQ lines whose description contains the expected item tokens in order."""
    tokens = compare.normalize_text(expected_item)
    if not tokens:
        return []
    return [
        int(line["line_no"])
        for line in boq_lines
        if _contains_in_order(compare.normalize_text(line["description"]), tokens)
    ]


def _rank(matches, targets):
    for index, match in enumerate(matches, start=1):
        if match.get("line_no") in targets:
            return index
    return None


def compare_case(case, boq_lines, index=None):
    targets = target_lines(case.get("expected_item"), boq_lines)
    query_text = build_query_text(case)
    keyword_matches = keyword_search.search_boq(query_text, boq_lines, limit=TOP_K)
    pinecone_matches = pinecone_search.search_boq(query_text, index=index, limit=TOP_K)
    keyword_rank = _rank(keyword_matches, set(targets)) if targets else None
    pinecone_rank = _rank(pinecone_matches, set(targets)) if targets else None
    row = {
        "file": case["file"],
        "expected_item": case.get("expected_item"),
        "target_lines": targets,
        "query_text": query_text,
        "keyword": keyword_matches,
        "pinecone": pinecone_matches,
        "keyword_top3": [match["line_no"] for match in keyword_matches],
        "pinecone_top3": [match["line_no"] for match in pinecone_matches],
        "keyword_rank": keyword_rank,
        "pinecone_rank": pinecone_rank,
        "keyword_hit_at_1": None,
        "keyword_hit_at_3": None,
        "pinecone_hit_at_1": None,
        "pinecone_hit_at_3": None,
        "note": "",
    }
    if targets:
        row["keyword_hit_at_1"] = keyword_rank == 1
        row["keyword_hit_at_3"] = keyword_rank is not None and keyword_rank <= TOP_K
        row["pinecone_hit_at_1"] = pinecone_rank == 1
        row["pinecone_hit_at_3"] = pinecone_rank is not None and pinecone_rank <= TOP_K
        if not keyword_matches:
            row["note"] = "keyword found nothing"
        elif not pinecone_matches:
            row["note"] = "pinecone found nothing"
    else:
        row["note"] = "no material in transcript (empty control)"
    return row


def wait_until_searchable(index, boq_lines, timeout=120.0, interval=3.0, sleep=time.sleep, clock=time.monotonic):
    """Poll a broad text query until every BOQ document comes back."""
    broad_query = " ".join(str(line["description"]) for line in boq_lines)
    expected = {str(int(line["line_no"])) for line in boq_lines}
    started = clock()
    found = set()
    while True:
        matches = gateway.pinecone_search_documents(
            broad_query, index=index, top_k=len(boq_lines), field=pinecone_search.TEXT_FIELD
        )
        found = {str(match.get("_id")) for match in matches} & expected
        if len(found) == len(expected):
            return len(found), clock() - started
        if clock() - started >= timeout:
            return len(found), clock() - started
        sleep(interval)


def _summary(rows):
    with_target = [row for row in rows if row["target_lines"]]
    without_target = [row for row in rows if not row["target_lines"]]
    agree_top1 = sum(1 for row in rows if (row["keyword_top3"][:1] or [None])[0] == (row["pinecone_top3"][:1] or [None])[0])
    agree_top3 = sum(1 for row in rows if set(row["keyword_top3"]) == set(row["pinecone_top3"]))
    return {
        "cases_total": len(rows),
        "cases_with_target": len(with_target),
        "cases_without_target": len(without_target),
        "keyword_hit_at_1": sum(1 for row in with_target if row["keyword_hit_at_1"]),
        "keyword_hit_at_3": sum(1 for row in with_target if row["keyword_hit_at_3"]),
        "pinecone_hit_at_1": sum(1 for row in with_target if row["pinecone_hit_at_1"]),
        "pinecone_hit_at_3": sum(1 for row in with_target if row["pinecone_hit_at_3"]),
        "top1_agree": agree_top1,
        "top3_set_agree": agree_top3,
    }


def _fmt_matches(matches):
    if not matches:
        return "-"
    parts = []
    for match in matches:
        score = match.get("score")
        if isinstance(score, float):
            parts.append("%s:%.3f" % (match.get("line_no"), score))
        else:
            parts.append("%s:%s" % (match.get("line_no"), score))
    return " ".join(parts)


def _fmt_hit(row, engine):
    at1 = row[engine + "_hit_at_1"]
    if at1 is None:
        return "empty" if not row["pinecone" if engine == "pinecone" else "keyword"] else "returned"
    return ("HIT@1" if at1 else ("HIT@3" if row[engine + "_hit_at_3"] else "MISS"))


def format_table(rows):
    headers = ["file", "target", "keyword top-3 (line:score)", "pinecone top-3 (line:score)", "keyword", "pinecone", "note"]
    body = []
    for row in rows:
        target = ",".join(str(n) for n in row["target_lines"]) or "-"
        body.append([
            row["file"],
            target,
            _fmt_matches(row["keyword"]),
            _fmt_matches(row["pinecone"]),
            _fmt_hit(row, "keyword"),
            _fmt_hit(row, "pinecone"),
            row["note"],
        ])
    widths = [len(h) for h in headers]
    for line in body:
        for idx, cell in enumerate(line):
            widths[idx] = max(widths[idx], len(cell))

    def render(cells):
        return " | ".join(cells[idx].ljust(widths[idx]) for idx in range(len(cells))).rstrip()

    out = [render(headers), "-+-".join("-" * w for w in widths)]
    out.extend(render(line) for line in body)
    return "\n".join(out)


def _flag(value):
    return "" if value is None else ("yes" if value else "no")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Keyword vs Pinecone BOQ search on the same saved real-voice cases.")
    parser.add_argument("--boq", default=str(DEFAULT_BOQ), help="BOQ CSV (line_no,description,unit,qty,rate_ngn)")
    parser.add_argument("--cases-json", default=str(DEFAULT_CASES_JSON), help="saved kill-test JSON with transcripts and extractions")
    parser.add_argument("--index", default=None, help="Pinecone index name (default: OGASAID_PINECONE_INDEX or oga-said-boq)")
    parser.add_argument("--out-dir", default=str(RUNS_DIR), help="where to save results (must be inside the project)")
    parser.add_argument("--ready-timeout", type=float, default=120.0, help="seconds to wait for documents to become searchable")
    parser.add_argument("--poll-interval", type=float, default=3.0, help="seconds between freshness checks")
    parser.add_argument("--skip-upsert", action="store_true", help="reuse documents already in the index")
    args = parser.parse_args(argv)

    print("project root: %s" % PROJECT_ROOT)
    if not (PROJECT_ROOT / "AGENTS.md").is_file():
        print("CONFIG ERROR: project root mismatch: %s has no AGENTS.md; refusing to continue" % PROJECT_ROOT)
        return EXIT_CONFIG
    if not _inside_project(args.out_dir):
        print("CONFIG ERROR: --out-dir must stay inside the project (%s): %s" % (PROJECT_ROOT, args.out_dir))
        return EXIT_CONFIG

    if not (os.environ.get("PINECONE_GW") or "").strip():
        print("CONFIG ERROR: missing required environment variable PINECONE_GW")
        return EXIT_CONFIG
    try:
        boq_lines = load_boq(args.boq)
        cases = load_cases(args.cases_json)
    except gateway.ConfigError as exc:
        print("CONFIG ERROR: %s" % exc)
        return EXIT_CONFIG

    index = args.index or gateway.pinecone_index()
    print("pinecone index: %s (api version %s, field %r)" % (index, gateway.PINECONE_API_VERSION, pinecone_search.TEXT_FIELD))
    print("boq lines: %d from %s" % (len(boq_lines), Path(args.boq)))
    print("cases: %d from %s" % (len(cases), Path(args.cases_json)))

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    upserted = None
    try:
        if not args.skip_upsert:
            result = pinecone_search.upsert_boq(boq_lines, index=index)
            upserted = result.get("upserted_count")
            print("upserted documents: %s" % upserted)
            if upserted != len(boq_lines):
                print("GATEWAY ERROR: expected upserted_count %d, got %r" % (len(boq_lines), upserted))
                return EXIT_GATEWAY
        print("waiting until every BOQ line is searchable (timeout %ss)..." % args.ready_timeout)
        found, elapsed = wait_until_searchable(
            index, boq_lines, timeout=args.ready_timeout, interval=args.poll_interval
        )
        print("searchable: %d/%d after %.1fs" % (found, len(boq_lines), elapsed))
        if found != len(boq_lines):
            print("GATEWAY ERROR: documents not searchable yet; rerun with --skip-upsert after a minute")
            return EXIT_GATEWAY

        rows = [compare_case(case, boq_lines, index=index) for case in cases]
    except gateway.GatewayError as exc:
        print("GATEWAY ERROR: %s" % exc.message)
        print("saved no report")
        return EXIT_GATEWAY

    summary = _summary(rows)
    print("")
    print(format_table(rows))
    print("")

    json_path = out_dir / ("pinecone_compare_%s.json" % stamp)
    json_path.write_text(
        json.dumps(
            {
                "ran_at_utc": stamp,
                "index": index,
                "api_version": gateway.PINECONE_API_VERSION,
                "text_field": pinecone_search.TEXT_FIELD,
                "top_k": TOP_K,
                "boq_source": str(Path(args.boq).name),
                "cases_source": str(Path(args.cases_json).name),
                "upserted_count": upserted,
                "summary": summary,
                "rows": rows,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    csv_path = out_dir / ("pinecone_compare_%s.csv" % stamp)
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "file": row["file"],
                "expected_item": row["expected_item"] or "",
                "target_line": ",".join(str(n) for n in row["target_lines"]),
                "query_text": row["query_text"],
                "keyword_top3": ",".join(str(n) for n in row["keyword_top3"]),
                "pinecone_top3": ",".join(str(n) for n in row["pinecone_top3"]),
                "keyword_rank": "" if row["keyword_rank"] is None else row["keyword_rank"],
                "pinecone_rank": "" if row["pinecone_rank"] is None else row["pinecone_rank"],
                "keyword_hit_at_1": _flag(row["keyword_hit_at_1"]),
                "keyword_hit_at_3": _flag(row["keyword_hit_at_3"]),
                "pinecone_hit_at_1": _flag(row["pinecone_hit_at_1"]),
                "pinecone_hit_at_3": _flag(row["pinecone_hit_at_3"]),
                "note": row["note"],
            })

    print("cases: %d (%d with a spoken material, %d without)" % (
        summary["cases_total"], summary["cases_with_target"], summary["cases_without_target"]))
    print("keyword  hit@1: %d/%d  hit@3: %d/%d" % (
        summary["keyword_hit_at_1"], summary["cases_with_target"],
        summary["keyword_hit_at_3"], summary["cases_with_target"]))
    print("pinecone hit@1: %d/%d  hit@3: %d/%d" % (
        summary["pinecone_hit_at_1"], summary["cases_with_target"],
        summary["pinecone_hit_at_3"], summary["cases_with_target"]))
    print("top-1 agree: %d/%d  top-3 set agree: %d/%d" % (
        summary["top1_agree"], summary["cases_total"], summary["top3_set_agree"], summary["cases_total"]))
    print("saved table: %s" % csv_path)
    print("saved details: %s" % json_path)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
