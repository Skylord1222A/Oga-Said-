"""Box evidence pack for Oga Said.

After the client decides, the request's audio, transcript, price and decision
are zipped in memory and uploaded to Box through the Sprites Box connector.
The folder path is proven before any write; on mismatch or error nothing is
uploaded. The audio never leaves the Sprite except to Box, through the gateway.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import zipfile

import box_check
import gateway
from money import format_kobo

# Box connector uploads are capped at 50 MiB including multipart overhead.
MAX_EVIDENCE_ZIP_BYTES = 45 * 1024 * 1024


class EvidenceError(RuntimeError):
    """Folder proof failed; nothing was uploaded."""


def build_evidence_zip(request_row, audio_bytes, decision_info):
    """Build the evidence zip in memory. Returns (zip_name, zip_bytes, manifest)."""
    request_id = request_row["id"]
    project_id = request_row["project_id"]
    client_decision = decision_info["decision"]
    decided_at = decision_info["decided_at"]
    try:
        extraction = json.loads(request_row.get("extraction_json") or "{}")
    except ValueError:
        extraction = {}
    try:
        keyword_matches = json.loads(request_row.get("keyword_json") or "[]")
    except ValueError:
        keyword_matches = []
    audio_name = os.path.basename(request_row.get("audio_name") or "audio.bin")
    amount_kobo = request_row.get("amount_kobo")

    price = {
        "project_id": project_id,
        "project_name": decision_info.get("project_name"),
        "company_name": decision_info.get("company_name") or "",
        "request_id": request_id,
        "decision": request_row.get("decision"),
        "reason": request_row.get("reason"),
        "matched_line_no": request_row.get("matched_line_no"),
        "matched_description": request_row.get("matched_description"),
        "billable_qty": request_row.get("billable_qty"),
        "unit_rate_kobo": request_row.get("unit_rate_kobo"),
        "fee_kobo": request_row.get("fee_kobo") or 0,
        "amount_kobo": amount_kobo,
        "amount_ngn": format_kobo(amount_kobo) if isinstance(amount_kobo, int) else None,
        "extraction": extraction,
        "keyword_matches": keyword_matches,
        "search_engine": request_row.get("search_engine") or "keyword",
        "search_fallback": request_row.get("search_fallback"),
        "request_created_at": request_row.get("created_at"),
    }
    decision = {
        "project_id": project_id,
        "request_id": request_id,
        "decision": client_decision,
        "decided_at": decided_at,
        "client_name": decision_info.get("client_name") or "",
        "via": "single-use approval link",
    }

    files = [
        ("audio/" + audio_name, audio_bytes),
        ("transcript.txt", (request_row.get("transcript") or "").encode("utf-8")),
        ("price.json", json.dumps(price, indent=2, ensure_ascii=False).encode("utf-8")),
        ("decision.json", json.dumps(decision, indent=2, ensure_ascii=False).encode("utf-8")),
    ]
    manifest = {
        "project_id": project_id,
        "request_id": request_id,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in files},
    }
    files.append(("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")))

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files:
            archive.writestr(name, data)
    zip_name = "oga-said-%s-request-%s-%s.zip" % (project_id, request_id, client_decision)
    return zip_name, buffer.getvalue(), manifest


def _prove_folder(box_gw, folder_id):
    try:
        _url, folder, proven_path = box_check.prove_folder(box_gw, folder_id)
    except gateway.GatewayError as exc:
        raise EvidenceError("Box folder lookup failed: %s" % exc.message) from None
    expected_name = gateway.optional_env("OGASAID_BOX_FOLDER_NAME", "")
    expected_path = gateway.optional_env("OGASAID_BOX_FOLDER_PATH", "")
    if expected_name and str(folder.get("name") or "") != expected_name:
        raise EvidenceError(
            "Box folder name mismatch: expected %r but Box says %r" % (expected_name, folder.get("name"))
        )
    if expected_path and box_check._norm_path(expected_path) != box_check._norm_path(proven_path):
        raise EvidenceError(
            "Box folder path mismatch: expected %r but Box says %r" % (expected_path, proven_path)
        )
    return proven_path


def upload_evidence_pack(request_row, decision_info, audio_path):
    """Upload one evidence zip to Box. Never raises for Box problems.

    Returns {"status": "uploaded"|"failed"|"not_configured", "file_id", "name", "error"}.
    """
    box_gw = gateway.optional_env("BOX_GW")
    folder_id = gateway.optional_env("BOX_FOLDER_ID")
    if not box_gw or not folder_id:
        return {"status": "not_configured", "file_id": None, "name": None,
                "error": "BOX_GW / BOX_FOLDER_ID not set"}
    if not folder_id.isdigit():
        return {"status": "failed", "file_id": None, "name": None,
                "error": "BOX_FOLDER_ID is not numeric"}

    try:
        proven_path = _prove_folder(box_gw, folder_id)
    except EvidenceError as exc:
        return {"status": "failed", "file_id": None, "name": None, "error": str(exc)}

    try:
        audio_bytes = Path(audio_path).read_bytes()
    except OSError:
        return {"status": "failed", "file_id": None, "name": None,
                "error": "cannot read audio file (missing or unreadable)"}
    try:
        zip_name, zip_bytes, _manifest = build_evidence_zip(request_row, audio_bytes, decision_info)
    except Exception:
        return {"status": "failed", "file_id": None, "name": None,
                "error": "could not build the evidence zip"}
    if len(zip_bytes) > MAX_EVIDENCE_ZIP_BYTES:
        return {"status": "failed", "file_id": None, "name": zip_name,
                "error": "evidence zip is too large for the Box connector"}

    upload_url = gateway.gw_url(box_gw, gateway.optional_env("OGASAID_BOX_UPLOAD_PATH", gateway.BOX_UPLOAD_PATH))
    attributes = json.dumps({"name": zip_name, "parent": {"id": folder_id}})
    content_type, body = gateway.encode_multipart(
        fields=[("attributes", attributes)],
        files=[("file", zip_name, "application/zip", zip_bytes)],
    )
    try:
        status, raw = gateway.http_request(
            "POST", upload_url, body=body, headers={"Content-Type": content_type, "Accept": "application/json"}
        )
    except gateway.GatewayError as exc:
        return {"status": "failed", "file_id": None, "name": zip_name,
                "error": gateway.sanitize_text(exc.message)}

    text = raw.decode("utf-8", "replace")
    try:
        parsed = json.loads(text)
        file_id = str(parsed["entries"][0]["id"])
    except (ValueError, KeyError, IndexError, TypeError):
        return {"status": "failed", "file_id": None, "name": zip_name,
                "error": "unexpected Box response from the upload gateway"}
    if 200 <= status < 300:
        return {"status": "uploaded", "file_id": file_id, "name": zip_name, "error": None,
                "folder_path": proven_path}
    return {"status": "failed", "file_id": file_id, "name": zip_name,
            "error": "Box upload HTTP %s" % status}
