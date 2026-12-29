"""Branded text and PDF receipts for Oga Said client decisions.

Built with the standard library only. A receipt is available only after the
single-use approval link has been decided on, and never contains the link
token itself.
"""
from __future__ import annotations

import json

from money import format_kobo


def _kobo_text(value):
    return format_kobo(value) if isinstance(value, int) and not isinstance(value, bool) else "not set"


def receipt_lines(link) -> list[str]:
    """Plain-text receipt lines for one decided request (link row from store)."""
    try:
        extraction = json.loads(link.get("extraction_json") or "{}")
    except ValueError:
        extraction = {}
    if not isinstance(extraction, dict):
        extraction = {}
    decision = link.get("link_decision") or link.get("request_decision") or link.get("request_status") or ""
    company = link.get("company_name") or ""
    item = extraction.get("item") or link.get("matched_description") or "(not stated)"
    unit = extraction.get("unit") or ""
    qty = link.get("billable_qty")
    qty_line = ("%s %s" % (qty, unit)).strip() if qty is not None else "(not priced)"
    if link.get("matched_line_no"):
        matched = "line %s: %s" % (link.get("matched_line_no"), link.get("matched_description"))
    else:
        matched = "none (new item)"
    lines = []
    if company:
        lines.append(company)
    client_name = " ".join(str(link.get("client_name") or "").split())
    lines.extend([
        "Oga Said - extra work decision receipt",
        "",
        "Project: %s (id %s)" % (link.get("project_name") or "", link.get("project_id") or ""),
        "Request: #%s" % link.get("request_id"),
        "Decision: %s" % str(decision).upper(),
        "Decided at: %s" % (link.get("decided_at") or ""),
        "Requested at: %s" % (link.get("request_created_at") or link.get("link_created_at") or ""),
    ])
    if client_name:
        lines.append("Name supplied by link holder: %s" % client_name)
    lines.extend([
        "",
        "Work claimed: %s" % item,
        "Matched BOQ line: %s" % matched,
        "Billable quantity: %s" % qty_line,
        "Unit rate: %s" % _kobo_text(link.get("unit_rate_kobo")),
        "Rework/chasing fee: %s" % (_kobo_text(link.get("fee_kobo")) if link.get("fee_kobo") else "none"),
        "Amount: %s" % _kobo_text(link.get("amount_kobo")),
        "",
        "Recorded via the single-use approval link. Opening the link never approves; "
        "only the client's Approve or Reject choice is recorded.",
    ])
    return lines


def build_text_receipt(link) -> str:
    return "\n".join(receipt_lines(link)) + "\n"


def _pdf_escape(text) -> str:
    ascii_text = " ".join(str(text).split()).encode("ascii", "replace").decode("ascii")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text, width=86):
    text = " ".join(str(text).split())
    if not text:
        return [""]
    words = text.split(" ")
    out = []
    current = ""
    for word in words:
        while len(word) > width:
            if current:
                out.append(current)
                current = ""
            out.append(word[:width])
            word = word[width:]
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            out.append(current)
            current = word
    if current or not out:
        out.append(current)
    return out


def build_pdf_receipt(link) -> bytes:
    """Minimal valid PDF 1.4 (Helvetica), stdlib only, ASCII text."""
    lines = receipt_lines(link)
    styled = []
    for index, line in enumerate(lines):
        bold = index == 0 or line.startswith("Decision:") or line.startswith("Amount:")
        for part in _wrap(line):
            styled.append((part, bold))
    max_lines = 52
    if len(styled) > max_lines:
        styled = styled[:max_lines - 1] + [("(truncated; see price.json in the evidence pack)", False)]

    content = ["BT", "50 800 Td", "15 TL"]
    current_font = None
    for text, bold in styled:
        font = "/F2 12 Tf" if bold else "/F1 10 Tf"
        if font != current_font:
            content.append(font)
            current_font = font
        content.append("(%s) Tj" % _pdf_escape(text))
        content.append("T*")
    content.append("ET")
    stream = ("\n".join(content) + "\n").encode("ascii")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"endstream",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += ("%d 0 obj\n" % number).encode("ascii")
        out += body
        out += b"\nendobj\n"
    xref_offset = len(out)
    out += ("xref\n0 %d\n" % (len(objects) + 1)).encode("ascii")
    out += b"0000000000 65535 f\r\n"
    for offset in offsets:
        out += ("%010d 00000 n\r\n" % offset).encode("ascii")
    out += (
        "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref_offset)
    ).encode("ascii")
    return bytes(out)
