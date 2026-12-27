#!/usr/bin/env python3
"""Oga Said Box check: prove the Box folder path, then upload one small text file.

Order matters: the folder is read back from Box and its path is proven BEFORE
anything is written. If OGASAID_BOX_FOLDER_NAME or OGASAID_BOX_FOLDER_PATH is set and does not
match what Box reports, the script stops without uploading.

Exit codes: 0 = folder proven and upload succeeded (or --dry-run proved it);
2 = config error or folder mismatch (nothing uploaded); 3 = gateway/Box error.
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
import urllib.parse
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import gateway  # noqa: E402

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_GATEWAY = 3


def _inside_project(path):
    try:
        Path(path).resolve().relative_to(PROJECT_ROOT)
        return True
    except ValueError:
        return False


def _norm_path(path):
    text = "/" + "/".join(part for part in str(path).strip().split("/") if part)
    return "/" if text == "/" else text.casefold()


def folder_lookup_url(box_gw, folder_id):
    template = gateway.optional_env("OGASAID_BOX_FOLDER_API_PATH", gateway.BOX_FOLDER_PATH_TEMPLATE)
    if "{folder_id}" in template:
        suffix = template.replace("{folder_id}", folder_id)
    else:
        suffix = template.rstrip("/") + "/" + folder_id
    return gateway.gw_url(box_gw, suffix) + "?" + urllib.parse.urlencode(
        {"fields": "name,type,path_collection,item_count"}
    )


def prove_folder(box_gw, folder_id):
    url = folder_lookup_url(box_gw, folder_id)
    status, raw = gateway.http_request("GET", url, headers={"Accept": "application/json"})
    try:
        payload = json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        raise gateway.GatewayError(
            status,
            "Box folder response is not JSON (%s): %s" % (exc, raw.decode("utf-8", "replace")[:400]),
        ) from None
    if not isinstance(payload, dict) or payload.get("type") != "folder":
        raise gateway.GatewayError(
            status,
            "Box answered but %s is not a folder: %s" % (folder_id, json.dumps(payload)[:400]),
        )
    entries = ((payload.get("path_collection") or {}).get("entries") or [])
    names = [
        str(entry.get("name", ""))
        for entry in entries
        if isinstance(entry, dict) and str(entry.get("id", "")) != "0" and entry.get("name")
    ]
    name = str(payload.get("name") or "")
    if str(payload.get("id")) == "0":
        proven_path = "/"
    else:
        proven_path = "/" + "/".join(names + ([name] if name else []))
    return url, payload, proven_path


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Oga Said Box check: prove BOX_FOLDER_ID's folder path, then upload one small text file."
    )
    parser.add_argument("--dry-run", action="store_true", help="prove the folder path and print the upload URL; do not upload")
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT / "runs"), help="where to save the local file/response (inside the project)")
    args = parser.parse_args(argv)

    print("project root: %s" % PROJECT_ROOT)
    if not (PROJECT_ROOT / "AGENTS.md").is_file():
        print("CONFIG ERROR: project root mismatch: %s has no AGENTS.md; refusing to write anything" % PROJECT_ROOT)
        return EXIT_CONFIG
    if not _inside_project(args.out_dir):
        print("CONFIG ERROR: --out-dir must stay inside the project (%s): %s" % (PROJECT_ROOT, args.out_dir))
        return EXIT_CONFIG

    try:
        box_gw = gateway.require_env("BOX_GW")
        folder_id = gateway.require_env("BOX_FOLDER_ID")
    except gateway.ConfigError as exc:
        print("CONFIG ERROR: %s" % exc)
        return EXIT_CONFIG
    if not folder_id.isdigit():
        print("CONFIG ERROR: BOX_FOLDER_ID must be the numeric Box folder id (it contains non-digits)")
        return EXIT_CONFIG

    # 1. Prove the folder path before writing anything.
    try:
        folder_url, folder, proven_path = prove_folder(box_gw, folder_id)
    except gateway.GatewayError as exc:
        print("BOX FOLDER CHECK FAILED: %s" % exc.message)
        print(
            "nothing was uploaded. Check BOX_GW, BOX_FOLDER_ID, the connector access policy "
            "(allowed endpoints) and compare the path with the connector page."
        )
        return EXIT_GATEWAY
    print("box folder lookup: GET %s" % folder_url)
    print(
        "box folder proven: id=%s name=%s path=%s items=%s"
        % (folder.get("id"), folder.get("name"), proven_path, folder.get("item_count"))
    )

    expected_name = gateway.optional_env("OGASAID_BOX_FOLDER_NAME", "")
    expected_path = gateway.optional_env("OGASAID_BOX_FOLDER_PATH", "")
    mismatches = []
    if expected_name and str(folder.get("name") or "") != expected_name:
        mismatches.append("OGASAID_BOX_FOLDER_NAME expected %r but Box says %r" % (expected_name, folder.get("name")))
    if expected_path and _norm_path(expected_path) != _norm_path(proven_path):
        mismatches.append("OGASAID_BOX_FOLDER_PATH expected %r but Box says %r" % (expected_path, proven_path))
    if mismatches:
        for line in mismatches:
            print("FOLDER MISMATCH: %s" % line)
        print("STOPPING: nothing was uploaded. Fix BOX_FOLDER_ID or the expectation env var and rerun.")
        return EXIT_CONFIG

    upload_url = gateway.gw_url(box_gw, gateway.optional_env("OGASAID_BOX_UPLOAD_PATH", gateway.BOX_UPLOAD_PATH))
    print("box upload URL: POST %s" % upload_url)
    if args.dry_run:
        print("DRY RUN: folder proven, nothing uploaded")
        return EXIT_OK

    # 2. Write one small local text file inside the project, then upload it.
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    upload_name = "oga-said-box-check-%s.txt" % stamp
    content = (
        "Oga Said box_check\n"
        "project: oga-said\n"
        "written_utc: %s\n"
        "proof: Sprites Box connector upload into folder id %s (%s)\n"
        % (stamp, folder_id, proven_path)
    ).encode("utf-8")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    local_path = out_dir / upload_name
    local_path.write_bytes(content)
    print("local file: %s (%d bytes)" % (local_path, len(content)))

    attributes = json.dumps({"name": upload_name, "parent": {"id": folder_id}})
    content_type, body = gateway.encode_multipart(
        fields=[("attributes", attributes)],
        files=[("file", upload_name, "text/plain", content)],
    )
    try:
        status, raw = gateway.http_request(
            "POST", upload_url, body=body, headers={"Content-Type": content_type, "Accept": "application/json"}
        )
    except gateway.GatewayError as exc:
        print("BOX UPLOAD FAILED: %s" % exc.message)
        return EXIT_GATEWAY

    text = raw.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
        pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
    except ValueError:
        parsed = None
        pretty = text
    print("box upload HTTP %s" % status)
    print(pretty)

    result_path = out_dir / ("box_check_%s.json" % stamp)
    result_path.write_text(
        json.dumps(
            {
                "status": status,
                "upload_name": upload_name,
                "folder_id": folder_id,
                "folder_path": proven_path,
                "response": parsed if parsed is not None else text,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print("saved: %s" % result_path)
    if 200 <= status < 300:
        print("BOX CHECK: PASS")
        return EXIT_OK
    print("BOX CHECK: FAIL")
    return EXIT_GATEWAY


if __name__ == "__main__":
    sys.exit(main())
