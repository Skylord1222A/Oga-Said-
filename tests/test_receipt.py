"""Unit tests for receipt.py (text + minimal PDF, offline)."""
import json
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import receipt  # noqa: E402

LINK = {
    "link_id": 3,
    "request_id": 7,
    "project_id": "abc123def456",
    "link_created_at": "2026-12-27T09:05:00+00:00",
    "link_expires_at": "2026-12-30T09:05:00+00:00",
    "used_at": "2026-12-27T10:00:00+00:00",
    "link_decision": "approved",
    "decided_at": "2026-12-27T10:00:00+00:00",
    "request_status": "approved",
    "request_decision": "approved",
    "reason": "extra 40 bag on top of BOQ line 1",
    "amount_kobo": 34005000,
    "unit_rate_kobo": 850000,
    "fee_kobo": 5000,
    "billable_qty": "40",
    "matched_line_no": 1,
    "matched_description": "Cement (50kg bag)",
    "transcript": "We need forty extra bags of cement for the slab.",
    "extraction_json": json.dumps({"item": "cement", "unit": "bags"}),
    "request_created_at": "2026-12-27T09:00:00+00:00",
    "project_name": "Lekki Duplex",
    "company_name": "Chinedu Builders Ltd",
    "client_name": "Ada Client",
}


def pdf_objects(blob: bytes):
    """Parse the xref table and return {number: body} after checking offsets."""
    text = blob.decode("latin-1")
    start = int(re.search(r"startxref\n(\d+)\n%%EOF\s*$", text).group(1))
    self_xref = text[start:]
    assert self_xref.startswith("xref\n"), self_xref[:20]
    lines = self_xref.splitlines()
    count = int(lines[1].split()[1])
    entries = lines[2:2 + count]
    objects = {}
    for number, entry in enumerate(entries):
        if number == 0:
            assert entry.startswith("0000000000 65535 f"), entry
            continue
        offset = int(entry.split()[0])
        start_text = blob[offset:offset + 40].decode("latin-1")
        assert start_text.startswith("%d 0 obj\n" % number), (number, start_text[:20])
        end = blob.index(b"endobj", offset)
        objects[number] = blob[offset:end].decode("latin-1")
    return objects


class TextReceiptTests(unittest.TestCase):
    def test_text_receipt_has_brand_decision_timestamp_amount_and_no_token(self):
        text = receipt.build_text_receipt(LINK)
        for expected in (
            "Chinedu Builders Ltd", "Oga Said - extra work decision receipt",
            "Project: Lekki Duplex (id abc123def456)", "Request: #7",
            "Decision: APPROVED", "Decided at: 2026-12-27T10:00:00+00:00",
            "Name supplied by link holder: Ada Client",
            "Requested at: 2026-12-27T09:00:00+00:00",
            "Work claimed: cement", "Matched BOQ line: line 1: Cement (50kg bag)",
            "Billable quantity: 40 bags", "Unit rate: NGN 8,500.00",
            "Rework/chasing fee: NGN 50.00", "Amount: NGN 340,050.00",
        ):
            self.assertIn(expected, text)
        self.assertNotIn("token", text.lower())
        self.assertNotIn("forty extra bags", text)  # raw transcript is not on the receipt
        self.assertNotIn("What was said", text)
        self.assertNotIn("Builder's note", text)

    def test_rejection_and_no_company_no_fee(self):
        link = dict(LINK, link_decision="rejected", decided_at="2026-12-28T08:30:00+00:00",
                    company_name="", client_name="", fee_kobo=0, amount_kobo=34000000)
        text = receipt.build_text_receipt(link)
        self.assertIn("Decision: REJECTED", text)
        self.assertIn("Decided at: 2026-12-28T08:30:00+00:00", text)
        self.assertIn("Rework/chasing fee: none", text)
        self.assertTrue(text.startswith("Oga Said - extra work decision receipt"))
        self.assertNotIn("Name supplied by link holder", text)

    def test_new_item_without_matched_line(self):
        link = dict(LINK, matched_line_no=None, matched_description=None,
                    extraction_json=json.dumps({"item": "chandelier", "unit": "piece"}))
        text = receipt.build_text_receipt(link)
        self.assertIn("Work claimed: chandelier", text)
        self.assertIn("Matched BOQ line: none (new item)", text)


class PdfReceiptTests(unittest.TestCase):
    def test_pdf_structure_offsets_and_text(self):
        blob = receipt.build_pdf_receipt(LINK)
        self.assertTrue(blob.startswith(b"%PDF-1.4\n"))
        self.assertTrue(blob.endswith(b"%%EOF\n"))
        objects = pdf_objects(blob)
        self.assertEqual(set(objects), {1, 2, 3, 4, 5, 6})
        self.assertIn("/Type /Catalog", objects[1])
        self.assertIn("/Type /Pages /Kids [3 0 R] /Count 1", objects[2])
        self.assertIn("/Type /Page", objects[3])
        self.assertIn("/BaseFont /Helvetica", objects[4])
        self.assertIn("/BaseFont /Helvetica-Bold", objects[5])
        self.assertIn("/Length %d" % len(blob.split(b"stream\n", 1)[1].split(b"endstream", 1)[0]), objects[6])
        content = objects[6]
        self.assertIn("(Chinedu Builders Ltd) Tj", content)
        self.assertIn("(Decision: APPROVED) Tj", content)
        self.assertIn("(Amount: NGN 340,050.00) Tj", content)
        self.assertIn("(Decided at: 2026-12-27T10:00:00+00:00) Tj", content)
        self.assertIn("(Name supplied by link holder: Ada Client) Tj", content)
        self.assertIn("(Oga Said - extra work decision receipt) Tj", content)
        self.assertNotIn("forty extra bags", content)
        self.assertNotIn("What was said", content)
        self.assertNotIn("token", content.lower())

    def test_pdf_escapes_parentheses_backslash_and_non_ascii(self):
        link = dict(LINK, company_name="A (B) \\ C & Sons", project_name="Caf\u00e9 \u20a6 Site")
        blob = receipt.build_pdf_receipt(link)
        self.assertTrue(blob.startswith(b"%PDF-1.4"))
        obj = pdf_objects(blob)[6]
        self.assertIn("(A \\(B\\) \\\\ C & Sons) Tj", obj)
        self.assertIn("Caf? ? Site", obj)  # non-ASCII replaced so the PDF stays valid
        obj.encode("ascii")
        self.assertTrue(blob.startswith(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"))

    def test_long_fields_are_truncated_with_note(self):
        link = dict(LINK, project_name="word " * 2000)
        blob = receipt.build_pdf_receipt(link)
        obj = pdf_objects(blob)[6]
        self.assertIn("truncated; see price.json", obj)
        self.assertLess(len(blob), 8000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
