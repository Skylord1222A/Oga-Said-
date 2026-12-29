"""Offline deterministic 100-case adversarial proof for Oga Said (Phase 5).

Stubbed gateways, localhost uvicorn only, no live API calls. Every case is a
real check against the app's own rules/store/web code; nothing is mocked out
except the external providers (Deepgram, Gemini, Box, clock).

Categories (exactly 100 cases):
  D  double billing / concurrent drafts (15)
  P  Pidgin removal and add wording (11)
  S  synonyms / trade slang matching (11)
  U  units (aliases accepted, mismatches refused) (12)
  L  expired / replayed / invalid links (14)
  C  CSRF guards on every builder POST route (12)
  G  gateway error sanitization (no URL / conn id / address / body leaks) (11)
  A  audio-share off / on (7)
  T  pending-total refusal (7)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import os
import sys
import threading
import urllib.parse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

import boq  # noqa: E402
import compare  # noqa: E402
import gateway  # noqa: E402
import rules  # noqa: E402
import store  # noqa: E402
import volume_test as vt  # noqa: E402
from volume_test import (  # noqa: E402
    Client,
    Harness,
    PASSCODE,
    VOL_BOQ_CSV,
    World,
    mk_extraction,
    req,
)

TARGET_CASES = 100
CATS = ("D", "P", "S", "U", "L", "C", "G", "A", "T")

SLANG_BOQ_CSV = (
    "line_no,description,unit,qty,rate_ngn\n"
    "1,Cement (50kg bag),bag,200,8500\n"
    "2,Socket outlet,piece,30,4500\n"
    "3,POP ceiling cornice,m2,40,6500\n"
    "4,Living room floor tiles,box,20,18000\n"
    "5,6 inch blocks,piece,500,350\n"
    "6,Sharp sand,trip,10,25000\n"
    "7,Ballast,tonne,15,60000\n"
    "8,Block laying mortar,m3,5,120000\n"
    "9,P V C pipe,length,20,1250\n"
)

ORIGINAL_KOBO = 905025500
TOTAL_250_KOBO = 42500000
EVIDENCE_OK = {"status": "uploaded", "file_id": "555", "name": "stub-evidence.zip", "error": None}

AUDIO_SEQ = itertools.count(1)


def next_audio(tag="adv"):
    return ("%s-audio-%d" % (tag, next(AUDIO_SEQ))).encode("utf-8")


def raw_post(client, path, fields, headers=None):
    body = urllib.parse.urlencode(fields).encode("utf-8")
    hdrs = {"Content-Type": "application/x-www-form-urlencoded"}
    hdrs.update(headers or {})
    return client.request("POST", path, data=body, headers=hdrs)


def raw_multipart(client, path, files, fields=None):
    content_type, body = gateway.encode_multipart(fields=list(fields or []), files=files)
    return client.request("POST", path, data=body, headers={"Content-Type": content_type})


def request_row(world, rid):
    rows = world.query("SELECT * FROM requests WHERE id=?", (rid,))
    req(rows, "request row %s not found" % rid)
    return rows[0]


def links_for(world, rid):
    return world.query("SELECT * FROM approval_links WHERE request_id=? ORDER BY id", (rid,))


def project_totals(world, pid):
    conn = store.connect(world.db_path)
    try:
        return store.project_totals(conn, pid)
    finally:
        conn.close()


def insert_link(world, pid, rid, token, hours=72):
    conn = store.connect(world.db_path)
    try:
        conn.execute(
            "INSERT INTO approval_links (request_id, project_id, token_hash, created_at, expires_at)"
            " VALUES (?,?,?,?,?)",
            (rid, pid, store.hash_token(token), store.iso(world.clock()),
             store.iso(world.clock() + timedelta(hours=hours))),
        )
    finally:
        conn.close()


def set_status(world, rid, status):
    conn = store.connect(world.db_path)
    try:
        conn.execute("UPDATE requests SET status=? WHERE id=?", (status, rid))
    finally:
        conn.close()


def card_path(pid, rid):
    return "/builder/projects/%s/requests/%d" % (pid, rid)


def make_total_card(world, builder, pid, qty=250, tag="t"):
    transcript = "Make it %s total cement (%s)." % (qty, tag)
    ext = mk_extraction("cement", qty, "total", "bags", "make it total")
    return world.make_card_http(builder, pid, next_audio("tot-" + tag), transcript, ext)


def send_card(builder, card, fields=None):
    return builder.post_form(card + "/send", fields or {})


def _recompute(conn, req_data):
    try:
        extraction = json.loads(req_data.get("extraction_json") or "{}")
    except ValueError:
        extraction = {}
    return rules.decide(
        extraction if isinstance(extraction, dict) else {},
        store.list_boq(conn, req_data["project_id"]),
        transcript=req_data.get("transcript") or "",
        approved_extras=store.approved_extras_by_line(conn, req_data["project_id"]),
    )


# ---------------------------------------------------------------------------
# D: double billing / concurrent drafts (15)
# ---------------------------------------------------------------------------

def gen_double_billing(h):
    world = World()
    try:
        lines = boq.parse_boq_csv(VOL_BOQ_CSV)

        def d01():
            d = rules.decide(mk_extraction("cement", 150, "total", "bags", "make it total"), lines)
            req(d["decision"] == rules.IN_SCOPE, d)
            req(d["amount_kobo"] == 0 and d["billable_qty"] == "0" and d["sendable"] is False, d)
        h.check("D", "rules: stated total 150 within BOQ 200 is IN_SCOPE with nil amount", d01)

        def d02():
            d = rules.decide(mk_extraction("cement", 250, "total", "bags"), lines)
            req(d["decision"] == rules.MORE_OF_ITEM, d)
            req(d["matched_line_no"] == 1 and d["billable_qty"] == "50", d)
            req(d["amount_kobo"] == TOTAL_250_KOBO and d["sendable"] is True, d)
        h.check("D", "rules: stated total 250 against BOQ 200 prices only the 50 excess at the BOQ rate", d02)

        def d03():
            d = rules.decide(
                mk_extraction("cement", 250, "total", "bags"), lines,
                approved_extras={1: Decimal("50")},
            )
            req(d["decision"] == rules.IN_SCOPE, d)
            req(d["amount_kobo"] == 0 and d["billable_qty"] == "0" and d["sendable"] is False, d)
            req("covered quantity 250" in d["reason"] and "BOQ 200 + approved extras 50" in d["reason"], d["reason"])
        h.check("D", "rules: total 250 is IN_SCOPE after 50 was approved as extra (no double billing)", d03)

        def d04():
            d = rules.decide(
                mk_extraction("cement", 300, "total", "bags"), lines,
                approved_extras={1: Decimal("50")},
            )
            req(d["decision"] == rules.MORE_OF_ITEM, d)
            req(d["billable_qty"] == "50" and d["amount_kobo"] == TOTAL_250_KOBO, d)
            req("BOQ 200 + approved extras 50" in d["reason"], d["reason"])
        h.check("D", "rules: total 300 vs covered 250 (BOQ 200 + approved extras 50) prices only 50", d04)

        def d05():
            pid0, _ = world.seed_project("Totals Site")
            t = project_totals(world, pid0)
            req(t["original_kobo"] == ORIGINAL_KOBO and t["approved_extras_kobo"] == 0
                and t["new_contract_kobo"] == ORIGINAL_KOBO, t)
        h.check("D", "totals: fresh project original 905,025,500 kobo, no approved extras", d05)

        builder = world.builder()

        def d06():
            pid, _ = world.seed_project("Double Bill A")
            rid, card = make_total_card(world, builder, pid, tag="a")
            sent = send_card(builder, card)
            req(sent.status == 200, "send -> %s" % sent.status)
            token = World.token_from_sent(sent)
            r = Client(world.base).post_form(
                "/approve/" + token, {"decision": "approved", "client_name": "Ada Client"}
            )
            req(r.status == 200 and "Approval recorded" in r.text, "approve -> %s" % r.status)
            req("Amount: NGN 425,000.00" in r.text, "amount missing on decision page")
            row = request_row(world, rid)
            req(row["status"] == "approved" and row["amount_kobo"] == TOTAL_250_KOBO, row)
            t = project_totals(world, pid)
            req(t["approved_extras_kobo"] == TOTAL_250_KOBO
                and t["new_contract_kobo"] == ORIGINAL_KOBO + TOTAL_250_KOBO, t)
        h.check("D", "web: total 250 approved once adds 425,000.00 to approved extras and new contract sum", d06)

        def d07():
            pid, _ = world.seed_project("Double Bill B")
            rid1, card1 = make_total_card(world, builder, pid, tag="b1")
            rid2, card2 = make_total_card(world, builder, pid, tag="b2")
            sent1 = send_card(builder, card1)
            req(sent1.status == 200, "send1 -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            r = Client(world.base).post_form(
                "/approve/" + token1, {"decision": "approved", "client_name": "Ada Client"}
            )
            req(r.status == 200, "approve1 -> %s" % r.status)
            sent2 = send_card(builder, card2)
            req(sent2.status == 409, "second send -> %s" % sent2.status)
            req("The price changed against the approved extras" in sent2.text, sent2.text[:300])
            req("Nothing was sent" in sent2.text, sent2.text[:300])
            row2 = request_row(world, rid2)
            req(row2["status"] == "draft" and row2["decision"] == rules.IN_SCOPE
                and row2["amount_kobo"] == 0, row2)
            req(len(links_for(world, rid2)) == 0, "second request got a link")
            req(project_totals(world, pid)["approved_extras_kobo"] == TOTAL_250_KOBO, totals_dbg(world, pid))
        h.check("D", "web: duplicate total 250 draft after approval -> 409 price changed, becomes IN_SCOPE 0, no link", d07)

        def d08():
            pid, _ = world.seed_project("Double Bill C")
            rid1, card1 = make_total_card(world, builder, pid, tag="c1")
            rid2, card2 = make_total_card(world, builder, pid, tag="c2")
            sent1 = send_card(builder, card1)
            req(sent1.status == 200, "send1 -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            legacy = "adv-legacy-stale-token-0123456789abcdef"
            set_status(world, rid2, "sent")
            insert_link(world, pid, rid2, legacy)
            c = Client(world.base)
            r1 = c.post_form("/approve/" + token1, {"decision": "approved", "client_name": "Ada Client"})
            req(r1.status == 200, "approve1 -> %s" % r1.status)
            r2 = c.post_form("/approve/" + legacy, {"decision": "approved", "client_name": "Bola Client"})
            req(r2.status == 409, "legacy link -> %s" % r2.status)
            req("Not approved" in r2.text and "price changed" in r2.text, r2.text[:300])
            req("Nothing was approved and nothing was charged" in r2.text, r2.text[:500])
            row2 = request_row(world, rid2)
            req(row2["status"] == "draft" and row2["decision"] == rules.IN_SCOPE
                and row2["amount_kobo"] == 0, row2)
            l2 = links_for(world, rid2)[0]
            req(l2["used_at"] is None and l2["decision"] is None, l2)
            req(l2["expires_at"] == store.iso(world.clock()), l2)
            req(project_totals(world, pid)["approved_extras_kobo"] == TOTAL_250_KOBO, totals_dbg(world, pid))
        h.check("D", "web: stale second approval link -> 409 Not approved, draft IN_SCOPE 0, link cancelled unused, only first charged", d08)

        def d09():
            pid, _ = world.seed_project("Double Bill D")
            rid1, card1 = make_total_card(world, builder, pid, tag="d1")
            sent1 = send_card(builder, card1)
            req(sent1.status == 200, "send -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            r = Client(world.base).post_form(
                "/approve/" + token1, {"decision": "approved", "client_name": "Ada Client"}
            )
            req(r.status == 200, "approve -> %s" % r.status)
            rid2, card2 = make_total_card(world, builder, pid, qty=260, tag="d2")
            row2 = request_row(world, rid2)
            req(row2["decision"] == rules.MORE_OF_ITEM and row2["billable_qty"] == "10"
                and row2["amount_kobo"] == 8500000, row2)
        h.check("D", "web: new total 260 after 50 approved prices only the 10 excess (8,500,000 kobo)", d09)

        def d10():
            pid, _ = world.seed_project("Double Bill E")
            rid1, card1 = world.make_card_http(
                builder, pid, next_audio("d10"),
                "We need 50 extra bags of cement for the rejected extra.",
                mk_extraction("cement", 50, "additional", "bags", "add cement"),
            )
            sent1 = send_card(builder, card1)
            req(sent1.status == 200, "send -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            r = Client(world.base).post_form(
                "/approve/" + token1, {"decision": "rejected", "client_name": "Ada Client"}
            )
            req(r.status == 200 and "Rejection recorded" in r.text, "reject -> %s" % r.status)
            rid2, card2 = make_total_card(world, builder, pid, tag="e2")
            row2 = request_row(world, rid2)
            req(row2["decision"] == rules.MORE_OF_ITEM and row2["billable_qty"] == "50"
                and row2["amount_kobo"] == TOTAL_250_KOBO, row2)
        h.check("D", "web: rejected 50-bag extra does not cover a later total 250 (still 50 excess)", d10)

        def d11():
            pid, _ = world.seed_project("Double Bill F")
            rid1, card1 = world.make_card_http(
                builder, pid, next_audio("d11"),
                "We need 50 extra bags of cement for the pending extra.",
                mk_extraction("cement", 50, "additional", "bags", "add cement"),
            )
            sent1 = send_card(builder, card1)
            req(sent1.status == 200, "send -> %s" % sent1.status)
            rid2, card2 = make_total_card(world, builder, pid, tag="f2")
            row2 = request_row(world, rid2)
            req(row2["decision"] == rules.MORE_OF_ITEM and row2["billable_qty"] == "50"
                and row2["amount_kobo"] == TOTAL_250_KOBO, row2)
        h.check("D", "web: pending (sent, undecided) 50-bag extra does not cover a later total 250", d11)

        def d12():
            pid, _ = world.seed_project("Double Bill G")
            rid, card = make_total_card(world, builder, pid, tag="g1")
            sent = send_card(builder, card)
            token = World.token_from_sent(sent)
            r = Client(world.base).post_form(
                "/approve/" + token, {"decision": "approved", "client_name": "Ada Client"}
            )
            req(r.status == 200, "approve -> %s" % r.status)
            e = builder.post_form(card + "/edit", {
                "item": "cement", "quantity": "5", "quantity_type": "additional",
                "unit": "bags", "action": "add cement", "transcript": "edit",
            })
            req(e.status == 409, "edit -> %s" % e.status)
            req("Only draft requests can be edited; this one is approved." in e.text, e.text[:300])
            row = request_row(world, rid)
            req(row["amount_kobo"] == TOTAL_250_KOBO and row["billable_qty"] == "50"
                and row["status"] == "approved", row)
        h.check("D", "web: editing an approved request -> 409 and changes nothing", d12)

        def d13():
            pid, _ = world.seed_project("Double Bill H")
            rid, card = world.make_card_http(
                builder, pid, next_audio("d13"),
                "Need 5 extra bags of cement.",
                mk_extraction("cement", 5, "additional", "bags", "add cement"),
            )
            row0 = request_row(world, rid)
            req(row0["decision"] == rules.MORE_OF_ITEM and row0["amount_kobo"] == 4250000, row0)
            p = builder.post_form(card + "/price", {"unit_rate_ngn": "100"})
            req(p.status == 409, "price -> %s" % p.status)
            req("A unit rate can only be set on a draft NEW_ITEM request." in p.text, p.text[:300])
            row = request_row(world, rid)
            req(row["amount_kobo"] == 4250000 and row["unit_rate_kobo"] == 850000, row)
        h.check("D", "web: custom unit rate on a MORE_OF_ITEM draft -> 409, amount unchanged", d13)

        def d14():
            pid, _ = world.seed_project("Double Bill I")
            rid, card = make_total_card(world, builder, pid, tag="i1")
            sent = send_card(builder, card)
            token = World.token_from_sent(sent)
            r = Client(world.base).post_form(
                "/approve/" + token, {"decision": "approved", "client_name": "Ada Client"}
            )
            req(r.status == 200, "approve -> %s" % r.status)
            again = send_card(builder, card)
            req(again.status == 409, "second send -> %s" % again.status)
            req("Send refused" in again.text and "request is already approved, not draft" in again.text,
                again.text[:300])
            req(len(links_for(world, rid)) == 1, "link count changed")
        h.check("D", "web: sending an already-approved request -> 409, no second link", d14)

        def d15():
            pid, _ = world.seed_project("Double Bill J")
            rid, card = make_total_card(world, builder, pid, qty=150, tag="j1")
            row = request_row(world, rid)
            req(row["decision"] == rules.IN_SCOPE and row["amount_kobo"] == 0
                and row["sendable"] == 0, row)
            s = send_card(builder, card)
            req(s.status == 409, "send -> %s" % s.status)
            req("Send refused" in s.text and "not sendable (IN_SCOPE)" in s.text, s.text[:300])
            req(len(links_for(world, rid)) == 0, "IN_SCOPE draft got a link")
        h.check("D", "web: sending an IN_SCOPE total 150 draft -> 409, no link", d15)
    finally:
        world.close()


def totals_dbg(world, pid):
    try:
        return project_totals(world, pid)
    except Exception as exc:
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# P: Pidgin removal and add wording (11)
# ---------------------------------------------------------------------------

def gen_pidgin(h):
    world = World()
    try:
        lines = boq.parse_boq_csv(SLANG_BOQ_CSV)

        removal_actions = [
            "comot 5 bags of cement",
            "no need the 5 bags",
            "we no need am again",
            "change am to 10 bags",
            "make we no buy five bags",
            "we go use five bags less",
        ]
        for action in removal_actions:
            def fn(action=action):
                ext = mk_extraction("cement", 5, "additional", "bags", action)
                d = rules.decide(ext, lines)
                req(d["decision"] == rules.UNSURE, d)
                req(d["sendable"] is False and d["amount_kobo"] is None, d)
                req("remove, return or change" in d["reason"] and "in the action" in d["reason"], d["reason"])
            h.check("P", "Pidgin removal action %r -> UNSURE, unpriced, not sendable" % action, fn)

        transcript_cases = [
            ("Forget the five bags of cement", "add cement", "cement", 5, "bags"),
            ("Oga say we no add two sockets again", None, "sockets", 2, "piece"),
            ("return the 5 bags of cement", "add cement", "cement", 5, "bags"),
        ]
        for transcript, action, item, qty, unit in transcript_cases:
            def fn(transcript=transcript, action=action, item=item, qty=qty, unit=unit):
                ext = mk_extraction(item, qty, "additional", unit, action)
                d = rules.decide(ext, lines, transcript=transcript)
                req(d["decision"] == rules.UNSURE, d)
                req(d["sendable"] is False and d["amount_kobo"] is None, d)
                req("remove, return or change" in d["reason"] and "in the transcript" in d["reason"], d["reason"])
            h.check("P", "removal wording in transcript %r -> UNSURE, unpriced, not sendable" % transcript, fn)

        def p10():
            ext = mk_extraction("cement", 20, "unknown", "bags", "Oga say make we add 20 bags")
            d = rules.decide(ext, lines)
            req(d["decision"] == rules.MORE_OF_ITEM, d)
            req(d["sendable"] is True and d["amount_kobo"] == 20 * 850000, d)
            req(any("Pidgin" in n for n in d["notes"]), d["notes"])
            req(any("builder" in n.lower() for n in d["notes"]), d["notes"])
        h.check("P", "Pidgin add wording with unknown quantity type -> additional priced with a builder review note", p10)

        def p11():
            builder = world.builder()
            pid, _ = world.seed_project("Pidgin Removal Site")
            rid, card = world.make_card_http(
                builder, pid, next_audio("pidgin"),
                "Comot 5 bags of cement please",
                mk_extraction("cement", 5, "additional", "bags", "comot am"),
            )
            page = builder.get(card)
            req(page.status == 200, "card -> %s" % page.status)
            req("remove, return or change" in page.text and "in the action" in page.text, "decision text missing")
            row = request_row(world, rid)
            req(row["decision"] == rules.UNSURE and row["sendable"] == 0 and row["amount_kobo"] is None, row)
            s = send_card(builder, card)
            req(s.status == 409 and "not sendable (UNSURE)" in s.text, "send -> %s" % s.status)
            req(len(links_for(world, rid)) == 0, "UNSURE request got a link")
        h.check("P", "web: Pidgin removal voice note shows UNSURE, send refused 409, no link", p11)
    finally:
        world.close()


# ---------------------------------------------------------------------------
# S: synonyms / trade slang (11)
# ---------------------------------------------------------------------------

def gen_synonyms(h):
    lines = boq.parse_boq_csv(SLANG_BOQ_CSV)

    def s01():
        d = rules.decide(mk_extraction("sockets", 6, "additional", "pieces"), lines)
        req(d["decision"] == rules.MORE_OF_ITEM, d)
        req(d["matched_line_no"] == 2 and d["matched_description"] == "Socket outlet", d)
        req(d["amount_kobo"] == 6 * 450000 and d["sendable"] is True, d)
    h.check("S", "rules: 'sockets' matches Socket outlet and is priced at the BOQ rate", s01)

    def s02():
        d = rules.decide(mk_extraction("POP cornice", "12.5", "additional", "m2"), lines)
        req(d["decision"] == rules.MORE_OF_ITEM and d["matched_line_no"] == 3, d)
        req(d["amount_kobo"] == 8125000, d)
    h.check("S", "rules: 'POP cornice' matches POP ceiling cornice (12.5 x 6,500.00)", s02)

    def s03():
        req(compare.item_matches("wall sockets", "Socket outlet"), "wall sockets")
        req(rules.item_matches_line("wall sockets", "Socket outlet"), "rules wall sockets")
    h.check("S", "compare: 'wall sockets' matches Socket outlet", s03)

    def s04():
        req(compare.item_matches("power point", "Socket outlet"), "power point")
        req(compare.item_matches("socket outlets", "Sockets"), "socket outlets reverse")
    h.check("S", "compare: 'power point' and 'socket outlets' match Socket outlet / Sockets", s04)

    def s05():
        req(compare.item_matches("POP cornice", "POP ceiling cornice"), "forward")
        req(compare.item_matches("pop ceiling cornice", "POP cornice"), "reverse")
    h.check("S", "compare: POP cornice <-> POP ceiling cornice both directions", s05)

    def s06():
        req(not compare.item_matches("POP cornice", "POP ceiling"), "over-match POP ceiling")
        req(not rules.item_matches_line("POP cornice", "POP ceiling"), "rules over-match POP ceiling")
    h.check("S", "compare: 'POP cornice' does NOT match plain POP ceiling", s06)

    def s07():
        req(compare.item_matches("parlour", "Living room"), "parlour")
        req(rules.item_matches_line("parlour", "Living room floor tiles"), "rules parlour tiles")
    h.check("S", "compare: 'parlour' matches Living room (and Living room floor tiles)", s07)

    def s08():
        req(compare.item_matches("parlour sockets", "Living room socket outlets"), "parlour sockets")
    h.check("S", "compare: 'parlour sockets' matches Living room socket outlets", s08)

    def s09():
        req(compare.item_matches("sitting room", "Living room"), "sitting room")
        req(compare.item_matches("lounge", "Living room"), "lounge")
    h.check("S", "compare: 'sitting room' and 'lounge' match Living room", s09)

    def s10():
        d = rules.decide(mk_extraction("parlour tiles", 3, "additional", "boxes"), lines)
        req(d["decision"] == rules.MORE_OF_ITEM and d["matched_line_no"] == 4, d)
        req(d["amount_kobo"] == 3 * 1800000, d)
    h.check("S", "rules: 'parlour tiles' matches Living room floor tiles (3 x 18,000.00)", s10)

    def s11():
        pairs = [
            ("sharp sand", "Sand"),
            ("wall tiles", "Floor tiles"),
            ("40kg cement", "Cement (50kg bag)"),
            ("aluminium sheets", "Roofing sheets"),
            ("sockets", "Cement (50kg bag)"),
        ]
        for item, desc in pairs:
            req(not compare.item_matches(item, desc), "%r matched %r" % (item, desc))
    h.check("S", "compare: grades/sizes/other items are NOT over-matched (sharp sand, wall tiles, 40kg, aluminium, sockets)", s11)


# ---------------------------------------------------------------------------
# U: units (12)
# ---------------------------------------------------------------------------

def gen_units(h):
    lines = boq.parse_boq_csv(SLANG_BOQ_CSV)

    def accepted(unit, item, qty, expected_line, amount):
        def fn():
            d = rules.decide(mk_extraction(item, qty, "additional", unit), lines)
            req(d["decision"] == rules.MORE_OF_ITEM, d)
            req(d["matched_line_no"] == expected_line and d["amount_kobo"] == amount, d)
            req(d["sendable"] is True, d)
        return fn

    h.check("U", "unit alias 'pcs' accepted for blocks (piece), 10 x 350.00", accepted("pcs", "6 inch blocks", 10, 5, 350000))
    h.check("U", "unit alias 'nos' accepted for blocks (piece)", accepted("nos", "6 inch blocks", 10, 5, 350000))
    h.check("U", "unit alias 'each' accepted for blocks (piece)", accepted("each", "6 inch blocks", 10, 5, 350000))
    h.check("U", "unit alias 'nr' accepted for blocks (piece)", accepted("nr", "6 inch blocks", 10, 5, 350000))
    h.check("U", "unit alias 'No' (mixed case) accepted for blocks (piece)", accepted("No", "6 inch blocks", 10, 5, 350000))
    h.check("U", "unit alias 'sqm' accepted for POP ceiling cornice (m2), 5 x 6,500.00", accepted("sqm", "POP cornice", 5, 3, 3250000))
    h.check("U", "unit alias 'tons' accepted for Ballast (tonne), 2 x 60,000.00", accepted("tons", "Ballast", 2, 7, 12000000))
    h.check("U", "unit alias 'cum' accepted for Block laying mortar (m3), 3 x 120,000.00", accepted("cum", "Block laying mortar", 3, 8, 36000000))

    def u09():
        cases = [
            ("lengths", "P V C pipe", 5, 9, 625000),
            ("boxes", "Living room floor tiles", 3, 4, 5400000),
            ("trips", "Sharp sand", 2, 6, 5000000),
            ("bags", "Cement", 4, 1, 3400000),
        ]
        for unit, item, qty, line_no, amount in cases:
            d = rules.decide(mk_extraction(item, qty, "additional", unit), lines)
            req(d["decision"] == rules.MORE_OF_ITEM, "%s -> %s" % (unit, d))
            req(d["matched_line_no"] == line_no and d["amount_kobo"] == amount, "%s -> %s" % (unit, d))
    h.check("U", "plural note units (lengths, boxes, trips, bags) accepted against their BOQ line units", u09)

    def mismatch(item, qty, unit, qtype="additional"):
        def fn():
            d = rules.decide(mk_extraction(item, qty, qtype, unit), lines)
            req(d["decision"] == rules.UNSURE, d)
            req("unit mismatch" in d["reason"], d["reason"])
            req(d["amount_kobo"] is None and d["sendable"] is False, d)
        return fn

    h.check("U", "unit mismatch: cement in kg vs BOQ bag -> UNSURE unit mismatch", mismatch("cement", 5, "kg"))
    h.check("U", "unit mismatch: blocks in bag vs BOQ piece -> UNSURE unit mismatch", mismatch("6 inch blocks", 5, "bag"))
    h.check("U", "unit mismatch on a stated total: cement total 250 in kg -> UNSURE (not priced as excess)", mismatch("cement", 250, "kg", "total"))


# ---------------------------------------------------------------------------
# L: expired / replayed / invalid links (14)
# ---------------------------------------------------------------------------

def gen_links(h):
    world = World()
    try:
        pid, lines = world.seed_project("Adversarial Links Site")
        base_ext = mk_extraction("cement", 5, "additional", "bags", "add cement")
        seq = itertools.count(1)

        def fresh_sent():
            return world.seed_sent(pid, lines, base_ext, transcript="Need 5 extra bags of cement #%d." % next(seq))

        def l01():
            rid, token = fresh_sent()
            ev0 = len(world.evidence.calls)
            c = Client(world.base)
            r = c.get("/approve/" + token)
            req(r.status == 200, "GET -> %s" % r.status)
            req("Approve request #%d" % rid in r.text, "title missing")
            req("Approve extra work? Request #%d" % rid in r.text, "heading missing")
            req("Opening this page does not approve anything" in r.text, "note missing")
            row = request_row(world, rid)
            req(row["status"] == "sent", "status changed by GET: %s" % row["status"])
            req(all(l["used_at"] is None for l in links_for(world, rid)), "link used by GET")
            req(len(world.evidence.calls) == ev0, "evidence called by GET")
        h.check("L", "GET approval page on a valid link shows Approve/Reject but records nothing", l01)

        def l02():
            rid, token = fresh_sent()
            world.clock.advance(hours=72)
            c = Client(world.base)
            r = c.get("/approve/" + token)
            req(r.status == 410, "GET -> %s" % r.status)
            req("Link expired" in r.text and "72 hours" in r.text, r.text[:300])
            req(request_row(world, rid)["status"] == "sent", "status changed")
            req(links_for(world, rid)[0]["used_at"] is None, "link used")
        h.check("L", "link at exactly 72 hours is expired on GET (410), request unchanged", l02)

        def l03():
            rid, token = fresh_sent()
            world.clock.advance(hours=72)
            ev0 = len(world.evidence.calls)
            r = Client(world.base).post_form(
                "/approve/" + token, {"decision": "approved", "client_name": "Ada Client"}
            )
            req(r.status == 410, "POST -> %s" % r.status)
            req("expired" in r.text and "Nothing was changed" in r.text, r.text[:300])
            req(request_row(world, rid)["status"] == "sent", "status changed")
            req(links_for(world, rid)[0]["used_at"] is None, "link used")
            req(len(world.evidence.calls) == ev0, "evidence called")
        h.check("L", "expired link POST approve -> 410, nothing changed, no evidence upload", l03)

        def l04():
            rid, token = fresh_sent()
            world.clock.advance(hours=71, minutes=59)
            ev0 = len(world.evidence.calls)
            c = Client(world.base)
            g = c.get("/approve/" + token)
            req(g.status == 200, "GET at 71h59m -> %s" % g.status)
            r = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "Ada Client"})
            req(r.status == 200 and "Approval recorded" in r.text, "POST at 71h59m -> %s" % r.status)
            row = request_row(world, rid)
            req(row["status"] == "approved", row["status"])
            l = links_for(world, rid)[0]
            req(l["used_at"] is not None and l["decision"] == "approved", l)
            req(len(world.evidence.calls) == ev0 + 1, "evidence calls")
        h.check("L", "link at 71h59m is still valid: GET 200, POST approve 200, one evidence upload", l04)

        def l05():
            rid, token = fresh_sent()
            c = Client(world.base)
            r1 = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "Ada Client"})
            req(r1.status == 200, "first -> %s" % r1.status)
            ev0 = len(world.evidence.calls)
            used1 = links_for(world, rid)[0]["used_at"]
            r2 = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "Ada Client"})
            req(r2.status == 410, "replay -> %s" % r2.status)
            req("Already decided" in r2.text and "Nothing was changed" in r2.text, r2.text[:300])
            req(request_row(world, rid)["status"] == "approved", "status changed")
            req(len(world.evidence.calls) == ev0, "evidence called again")
            req(links_for(world, rid)[0]["used_at"] == used1, "used_at changed")
        h.check("L", "replayed POST approve on a used link -> 410 Already decided, no new evidence", l05)

        def l06():
            rid, token = fresh_sent()
            c = Client(world.base)
            first = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "Ada Client"})
            req(first.status == 200, "approve -> %s" % first.status)
            r = c.get("/approve/" + token)
            req(r.status == 410, "GET -> %s" % r.status)
            req("Already decided" in r.text and "cannot be used again" in r.text, r.text[:300])
            req(request_row(world, rid)["status"] == "approved", "status changed")
        h.check("L", "replayed GET on a used link -> 410 Already decided", l06)

        def l07():
            rid, token = fresh_sent()
            c = Client(world.base)
            r1 = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "Ada Client"})
            req(r1.status == 200, "approve -> %s" % r1.status)
            r2 = c.post_form("/approve/" + token, {"decision": "rejected", "client_name": "Ada Client"})
            req(r2.status == 410, "replay reject -> %s" % r2.status)
            req("Already decided" in r2.text, r2.text[:300])
            req(request_row(world, rid)["status"] == "approved", "status changed")
            req(links_for(world, rid)[0]["decision"] == "approved", "decision changed")
        h.check("L", "opposite decision on a used link -> 410, status stays approved", l07)

        def l08():
            rid, token = fresh_sent()
            c = Client(world.base)
            ev0 = len(world.evidence.calls)
            r1 = c.post_form("/approve/" + token, {"decision": "rejected", "client_name": "Ada Client"})
            req(r1.status == 200 and "Rejection recorded" in r1.text, "reject -> %s" % r1.status)
            req(len(world.evidence.calls) == ev0 + 1, "evidence not uploaded on reject")
            r2 = c.post_form("/approve/" + token, {"decision": "rejected", "client_name": "Ada Client"})
            req(r2.status == 410, "replay -> %s" % r2.status)
            req(request_row(world, rid)["status"] == "rejected", "status changed")
            req(len(world.evidence.calls) == ev0 + 1, "evidence called again")
        h.check("L", "rejected link: first POST 200 Rejection recorded, replay 410, status stays rejected", l08)

        def l09():
            rid, old = fresh_sent()
            builder = world.builder()
            r = builder.post_form(card_path(pid, rid) + "/resend", {})
            req(r.status == 200, "resend -> %s" % r.status)
            new = World.token_from_sent(r)
            req(new != old, "resend returned the same token")
            c = Client(world.base)
            req(c.get("/approve/" + old).status == 410, "old link GET not 410")
            req(c.post_form("/approve/" + old, {"decision": "approved", "client_name": "Ada Client"}).status == 410,
                "old link POST not 410")
            req(request_row(world, rid)["status"] == "sent", "request left sent after resend")
            req(c.get("/approve/" + new).status == 200, "new link GET")
            ev0 = len(world.evidence.calls)
            r2 = c.post_form("/approve/" + new, {"decision": "approved", "client_name": "Ada Client"})
            req(r2.status == 200, "new link approve -> %s" % r2.status)
            req(request_row(world, rid)["status"] == "approved", "not approved")
            req(len(world.evidence.calls) == ev0 + 1, "evidence count")
        h.check("L", "resend cancels the old link (410 GET/POST) and the new link works once", l09)

        def l10():
            rid, token = fresh_sent()
            c = Client(world.base)
            ev0 = len(world.evidence.calls)
            r1 = c.get("/approve/adv-not-a-real-token-0123456789")
            req(r1.status == 404 and "not valid" in r1.text, "GET -> %s" % r1.status)
            r2 = c.post_form("/approve/adv-not-a-real-token-0123456789",
                             {"decision": "approved", "client_name": "Ada Client"})
            req(r2.status == 404, "POST -> %s" % r2.status)
            req(request_row(world, rid)["status"] == "sent", "status changed")
            req(links_for(world, rid)[0]["used_at"] is None, "link used")
            req(len(world.evidence.calls) == ev0, "evidence called")
            req(c.get("/approve/" + token).status == 200, "real link broken")
        h.check("L", "unknown token GET/POST -> 404, nothing changed, real link unaffected", l10)

        def l11():
            rid, token = fresh_sent()
            r = Client(world.base).post_form("/approve/" + token, {"decision": "maybe", "client_name": "Ada Client"})
            req(r.status == 400, "POST -> %s" % r.status)
            req("Decision must be approved or rejected. Nothing was changed." in r.text, r.text[:300])
            req(request_row(world, rid)["status"] == "sent", "status changed")
            req(links_for(world, rid)[0]["used_at"] is None, "link used")
            req(Client(world.base).get("/approve/" + token).status == 200, "link broken")
        h.check("L", "invalid decision value -> 400, link remains unused", l11)

        def l12():
            rid, token = fresh_sent()
            ev0 = len(world.evidence.calls)
            c = Client(world.base)
            r1 = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "   "})
            req(r1.status == 400 and "Name required" in r1.text, "blank name -> %s" % r1.status)
            req("Please enter your name (1-100 characters)" in r1.text, r1.text[:300])
            r2 = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "A" * 101})
            req(r2.status == 400 and "Name required" in r2.text, "long name -> %s" % r2.status)
            req(request_row(world, rid)["status"] == "sent", "status changed")
            req(links_for(world, rid)[0]["used_at"] is None, "link used")
            req(len(world.evidence.calls) == ev0, "evidence called")
        h.check("L", "blank or 101-character client name -> 400, link remains unused", l12)

        def l13():
            pid_audio, lines_audio = world.seed_project("Adversarial Audio Link Site")
            rid = world.seed_request(pid_audio, lines_audio, base_ext,
                                     transcript="Need 5 extra bags of cement for audio link.")
            conn = store.connect(world.db_path)
            try:
                link = store.send_request(conn, pid_audio, rid, world.clock(), share_audio=True)
            finally:
                conn.close()
            token = link["token"]
            c = Client(world.base)
            before = c.get("/approve/%s/audio" % token)
            req(before.status == 200 and before.body.startswith(b"RIFF-volume-audio-"),
                "audio before decision -> %s" % before.status)
            r = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "Ada Client"})
            req(r.status == 200, "approve -> %s" % r.status)
            after = c.get("/approve/%s/audio" % token)
            req(after.status == 410 and "Already decided" in after.text, "audio after decision -> %s" % after.status)
        h.check("L", "shared voice-note audio GET is 200 before the decision and 410 after approval", l13)

        def l14():
            rid, token = fresh_sent()
            c = Client(world.base)
            r0 = c.get("/receipt/%s.txt" % token)
            req(r0.status == 409 and "Receipt not ready" in r0.text, "txt before decision -> %s" % r0.status)
            r0p = c.get("/receipt/%s.pdf" % token)
            req(r0p.status == 409, "pdf before decision -> %s" % r0p.status)
            ap = c.post_form("/approve/" + token, {"decision": "approved", "client_name": "Ada Client"})
            req(ap.status == 200, "approve -> %s" % ap.status)
            ev0 = len(world.evidence.calls)
            txt = c.get("/receipt/%s.txt" % token)
            req(txt.status == 200 and "text/plain" in (txt.headers.get("content-type") or ""),
                "txt -> %s %s" % (txt.status, txt.headers.get("content-type")))
            req(len(txt.body) > 0, "empty text receipt")
            pdf = c.get("/receipt/%s.pdf" % token)
            req(pdf.status == 200 and pdf.body.startswith(b"%PDF"), "pdf -> %s" % pdf.status)
            req(request_row(world, rid)["status"] == "approved", "status changed by receipt")
            req(len(world.evidence.calls) == ev0, "receipt triggered evidence")
        h.check("L", "receipts are 409 before a decision and 200 (text + PDF) after approval, no state change", l14)
    finally:
        world.close()


# ---------------------------------------------------------------------------
# C: CSRF guards on builder POST routes (12)
# ---------------------------------------------------------------------------

def gen_csrf(h):
    world = World()
    try:
        b = world.builder()
        sess = b.cookie("oga_session")
        csrf = b.cookie("oga_csrf")

        def project_count():
            return world.query("SELECT COUNT(*) AS n FROM projects")[0]["n"]

        def c01():
            req(len(csrf) >= 20 and len(csrf) != len(""), "no csrf cookie")
            req(len(sess) >= 20, "no session cookie")
            r = b.get("/builder")
            req(r.status == 200, "home -> %s" % r.status)
            req(("name='csrf_token' value='%s'" % csrf) in r.text, "csrf hidden field not found")
        h.check("C", "login sets oga_session + oga_csrf cookies and the home page embeds the CSRF token", c01)

        def c02():
            n0 = project_count()
            r = raw_post(b, "/builder/projects", {"name": "No CSRF"})
            req(r.status == 403, "POST -> %s" % r.status)
            req("Security check failed" in r.text and "missing or wrong" in r.text, r.text[:300])
            req(project_count() == n0, "project created without CSRF token")
        h.check("C", "POST /builder/projects with no form token -> 403, no project created", c02)

        def c03():
            n0 = project_count()
            r = raw_post(b, "/builder/projects", {"name": "Wrong CSRF", "csrf_token": "wrong-" + csrf})
            req(r.status == 403 and "missing or wrong" in r.text, "POST -> %s" % r.status)
            req(project_count() == n0, "project created with wrong CSRF token")
        h.check("C", "POST with a wrong form token -> 403, no project created", c03)

        def c04():
            other = world.builder()
            ocsrf = other.cookie("oga_csrf")
            req(ocsrf and ocsrf != csrf, "two sessions share a CSRF token")
            n0 = project_count()
            r = raw_post(b, "/builder/projects", {"name": "Other CSRF", "csrf_token": ocsrf})
            req(r.status == 403 and "missing or wrong" in r.text, "POST -> %s" % r.status)
            req(project_count() == n0, "project created with another session's token")
        h.check("C", "POST with another session's CSRF token -> 403, no project created", c04)

        def c05():
            pid = world.create_project_http(b, "CSRF BOQ")
            r = raw_multipart(
                b, "/builder/projects/%s/boq" % pid,
                [("file", "boq.csv", "text/csv", VOL_BOQ_CSV.encode("utf-8"))],
            )
            req(r.status == 403 and "Security check failed" in r.text, "upload -> %s" % r.status)
            conn = store.connect(world.db_path)
            try:
                n = store.count_boq(conn, pid)
            finally:
                conn.close()
            req(n == 0, "BOQ lines saved without CSRF: %d" % n)
            pending = world.tmp / "pending"
            req((not pending.exists()) or not any(pending.iterdir()), "pending preview saved without CSRF")
        h.check("C", "multipart BOQ upload with no form token -> 403, nothing staged or saved", c05)

        def c06():
            pid, lines = world.seed_project("CSRF Voice")
            before_calls = len(world.voice.calls)
            audio = next_audio("csrf-voice")
            r = raw_multipart(b, "/builder/projects/%s/requests" % pid, [("audio", "note.wav", "audio/wav", audio)])
            req(r.status == 403 and "Security check failed" in r.text, "upload -> %s" % r.status)
            req(len(world.voice.calls) == before_calls, "transcribe/extract called without CSRF")
            req(len(world.query("SELECT id FROM requests WHERE project_id=?", (pid,))) == 0,
                "request row created without CSRF")
        h.check("C", "multipart voice upload with no form token -> 403, no gateway calls, no request row", c06)

        def c07():
            pid, lines = world.seed_project("CSRF Routes")
            ext = mk_extraction("cement", 5, "additional", "bags", "add cement")
            rid = world.seed_request(pid, lines, ext, transcript="Need 5 extra bags of cement for csrf routes.")
            n0 = project_count()
            ev0 = len(world.evidence.calls)
            voice0 = len(world.voice.calls)
            base = card_path(pid, rid)
            form_routes = [
                ("/builder/projects", {"name": "Should Not Exist"}),
                ("/builder/projects/%s/company" % pid, {"company_name": "Evil Co"}),
                ("/builder/projects/%s/boq/confirm" % pid, {"pending": "fake"}),
                (base + "/edit", {"item": "cement", "quantity": "9", "quantity_type": "additional",
                                  "unit": "bags", "action": "add", "transcript": "x"}),
                (base + "/pick", {"line_no": "2"}),
                (base + "/price", {"unit_rate_ngn": "100"}),
                (base + "/send", {}),
                (base + "/resend", {}),
                (base + "/retry-evidence", {}),
                ("/builder/logout", {}),
            ]
            for path, fields in form_routes:
                r = raw_post(b, path, fields)
                req(r.status == 403 and "Security check failed" in r.text, "%s -> %s" % (path, r.status))
            for path, files in (
                ("/builder/projects/%s/boq" % pid,
                 [("file", "boq.csv", "text/csv", VOL_BOQ_CSV.encode("utf-8"))]),
                ("/builder/projects/%s/requests" % pid,
                 [("audio", "note.wav", "audio/wav", next_audio("csrf-routes"))]),
            ):
                r = raw_multipart(b, path, files)
                req(r.status == 403 and "Security check failed" in r.text, "%s -> %s" % (path, r.status))
            req(project_count() == n0, "project created without CSRF")
            proj = world.query("SELECT company_name FROM projects WHERE id=?", (pid,))[0]
            req(proj["company_name"] == "", "company name changed: %r" % proj["company_name"])
            conn = store.connect(world.db_path)
            try:
                nb = store.count_boq(conn, pid)
            finally:
                conn.close()
            req(nb == len(lines), "boq lines changed: %d" % nb)
            row = request_row(world, rid)
            req(row["status"] == "draft" and row["billable_qty"] == "5"
                and row["amount_kobo"] == 4250000 and row["matched_line_no"] == 1, row)
            req(len(links_for(world, rid)) == 0, "link created without CSRF")
            req(len(world.query("SELECT id FROM requests WHERE project_id=?", (pid,))) == 1,
                "request rows changed without CSRF")
            req(len(world.evidence.calls) == ev0, "evidence called without CSRF")
            req(len(world.voice.calls) == voice0, "voice gateway called without CSRF")
            req(b.get("/builder").status == 200, "session broken by refused logout")
        h.check("C", "all 12 builder POST routes without a form token -> 403 and nothing changed (session survives)", c07)

        def c08():
            pid, lines = world.seed_project("CSRF Anon")
            rid = world.seed_request(pid, lines, mk_extraction("cement", 5, "additional", "bags", "add cement"),
                                     transcript="anon seed note")
            anon = Client(world.base)
            n0 = project_count()
            r1 = anon.post_form("/builder/projects", {"name": "Anon"})
            req(r1.status == 401 and "Login required" in r1.text, "projects -> %s" % r1.status)
            r2 = anon.post_form("/builder/logout", {})
            req(r2.status == 401, "logout -> %s" % r2.status)
            r3 = anon.post_form(card_path(pid, rid) + "/send", {})
            req(r3.status == 401 and "Login required" in r3.text, "send -> %s" % r3.status)
            req(project_count() == n0, "anonymous user created a project")
            req(request_row(world, rid)["status"] == "draft" and len(links_for(world, rid)) == 0,
                "anonymous user changed state")
        h.check("C", "anonymous POSTs (projects, logout, send) -> 401 Login required, nothing changed", c08)

        def c09():
            b2 = world.builder()
            sess2, csrf2 = b2.cookie("oga_session"), b2.cookie("oga_csrf")
            n0 = project_count()
            c = Client(world.base)
            r = raw_post(c, "/builder/projects", {"name": "No Cookie", "csrf_token": csrf2},
                         headers={"Cookie": "oga_session=%s" % sess2})
            req(r.status == 403, "POST -> %s" % r.status)
            req("missing or expired" in r.text, r.text[:300])
            req(project_count() == n0, "project created without the csrf cookie")
        h.check("C", "valid session with the oga_csrf cookie removed -> 403 missing or expired", c09)

        def c10():
            b3 = world.builder()
            sess3, csrf3 = b3.cookie("oga_session"), b3.cookie("oga_csrf")
            n0 = project_count()
            c = Client(world.base)
            r = raw_post(
                c, "/builder/projects", {"name": "Tampered", "csrf_token": csrf3},
                headers={"Cookie": "oga_session=%s; oga_csrf=%s" % (sess3, "tampered-" + csrf3)},
            )
            req(r.status == 403 and "missing or expired" in r.text, "POST -> %s" % r.status)
            req(project_count() == n0, "project created with tampered csrf cookie")
        h.check("C", "tampered oga_csrf cookie with valid session + form token -> 403 missing or expired", c10)

        def c11():
            b4 = world.builder()
            old_sess, old_csrf = b4.cookie("oga_session"), b4.cookie("oga_csrf")
            r = b4.login(PASSCODE)
            req(r.status == 303, "re-login -> %s" % r.status)
            new_sess, new_csrf = b4.cookie("oga_session"), b4.cookie("oga_csrf")
            req(new_sess != old_sess and new_csrf != old_csrf, "re-login did not rotate session/CSRF")
            n0 = project_count()
            r1 = raw_post(b4, "/builder/projects", {"name": "Old CSRF", "csrf_token": old_csrf})
            req(r1.status == 403 and "missing or wrong" in r1.text, "old token POST -> %s" % r1.status)
            req(project_count() == n0, "old token created a project")
            r2 = b4.post_form("/builder/projects", {"name": "After Relogin"})
            req(r2.status == 303, "new token POST -> %s" % r2.status)
            req(project_count() == n0 + 1, "new token did not create a project")
        h.check("C", "re-login rotates session + CSRF: old token 403, new token creates project (303)", c11)

        def c12():
            b5 = world.builder()
            s5, c5 = b5.cookie("oga_session"), b5.cookie("oga_csrf")
            r = b5.post_form("/builder/logout", {})
            req(r.status == 303, "logout -> %s" % r.status)
            n0 = project_count()
            c = Client(world.base)
            r1 = raw_post(c, "/builder/projects", {"name": "After Logout", "csrf_token": c5},
                          headers={"Cookie": "oga_session=%s; oga_csrf=%s" % (s5, c5)})
            req(r1.status == 401 and "Login required" in r1.text, "stale cookie POST -> %s" % r1.status)
            req(project_count() == n0, "project created after logout")
            req(b5.get("/builder").status == 303, "logged-out client still reaches the builder home")
        h.check("C", "logout (303) invalidates the session; replaying old session+CSRF cookies -> 401", c12)
    finally:
        world.close()


# ---------------------------------------------------------------------------
# G: gateway error sanitization (11)
# ---------------------------------------------------------------------------

def gen_gateway(h):
    world = World()
    try:
        def g01():
            raw = "conn_int_abc123: POST https://gw.example/x failed: HTTP 502: provider-body-leak"
            out = gateway.sanitize_text(raw)
            req("[connection]" in out and "[gateway]" in out and "HTTP 502" in out, out)
            for leak in ("conn_int_abc123", "gw.example", "provider-body-leak", "https://"):
                req(leak not in out, "%r leaked in %r" % (leak, out))
        h.check("G", "sanitize_text: connector URL -> [gateway], conn id -> [connection], body dropped after HTTP code", g01)

        def g02():
            raw = ("dial tcp 10.20.30.40:8080: i/o timeout; lookup api.deepgram.internal:443: no such host; "
                   "dial localhost:9000 refused")
            out = gateway.sanitize_text(raw)
            req("[address]" in out, out)
            for leak in ("10.20.30.40", "deepgram.internal", "localhost", ":8080", ":443", ":9000"):
                req(leak not in out, "%r leaked in %r" % (leak, out))
        h.check("G", "sanitize_text: IPv4, *.internal and localhost hosts -> [address]", g02)

        def g03():
            raw = 'Authorization: Bearer sk-live-abcdef123456 rejected; upstream body {"detail": "secret"}'
            out = gateway.sanitize_text(raw)
            req("Bearer [redacted]" in out, out)
            req("sk-live-abcdef123456" not in out and "detail" not in out and "secret" not in out
                and "{" not in out, out)
            out2 = gateway.sanitize_text("request failed api_key=sk-test-123456 rejected")
            req("[redacted]" in out2 and "sk-test-123456" not in out2, out2)
        h.check("G", "sanitize_text: Bearer and api_key secrets redacted, raw JSON bodies cut", g03)

        def g04():
            raw = "conn_int_abc123: POST https://gw.example/x failed: HTTP 502: provider-body-leak"
            once = gateway.sanitize_text(raw)
            req(gateway.sanitize_text(once) == once, "not idempotent: %r -> %r" % (once, gateway.sanitize_text(once)))
            req(gateway.sanitize_text("") == "" and gateway.sanitize_text(None) == "", "empty handling")
            req(len(gateway.sanitize_text("A" * 1000)) <= 300, "default cap exceeded")
            short = gateway.sanitize_text("B" * 500, limit=50)
            req(len(short) <= 50 and short.endswith("..."), short)
        h.check("G", "sanitize_text is idempotent, empty-safe and bounded by the 300 / limit cap", g04)

        def g05():
            exc = gateway.GatewayError(
                502,
                "deepgram gateway request failed at https://gw.example/conn_abc/secret-body: HTTP 502: provider-body-leak",
            )
            req(exc.status == 502, exc.status)
            for leak in ("gw.example", "conn_abc", "secret-body", "provider-body-leak"):
                req(leak not in exc.message and leak not in str(exc), "leak %r in %r" % (leak, exc.message))
            req("[gateway]" in exc.message and "HTTP 502" in exc.message, exc.message)
            req(str(exc) == exc.message, "str(exc) differs from message")
        h.check("G", "GatewayError sanitizes its message (no URL / conn id / body) and keeps HTTP 502", g05)

        def g06():
            raw = ("deepgram said no at conn_secret9 https://gw.example/x from 10.20.30.40 host deepgram.internal: "
                   "HTTP 502: provider-body-leak")
            audio = next_audio("g-try")
            world.voice.add(audio, "try leak transcript", gateway.GatewayError(502, raw))
            n0 = len(world.query("SELECT id FROM requests"))
            c = Client(world.base)
            r = c.post_multipart("/try", [("audio", "note.wav", "audio/wav", audio)])
            req(r.status == 502, "POST /try -> %s" % r.status)
            req("Voice note failed" in r.text, "title missing")
            req("[gateway]" in r.text and "[connection]" in r.text and "[address]" in r.text
                and "HTTP 502" in r.text, r.text[:600])
            for leak in ("gw.example", "conn_secret9", "provider-body-leak", "10.20.30.40", "deepgram.internal"):
                req(leak not in r.text, "leak %r on /try page" % leak)
            req(len(world.query("SELECT id FROM requests")) == n0, "rows created by /try")
            tmp_try = world.tmp / "try"
            req((not tmp_try.exists()) or not any(tmp_try.iterdir()), "temp audio left behind")
        h.check("G", "demo /try gateway error: 502 masked page, no leak, no leftover temp audio", g06)

        def g07():
            pid, lines = world.seed_project("Gateway Upload Site")
            raw = "gemini rejected at conn_gem7 https://gem.example/y from 192.168.1.50: HTTP 502: provider-json-leak"
            audio = next_audio("g-upload")
            world.voice.add(audio, "builder leak transcript", gateway.GatewayError(502, raw))
            b = world.builder()
            r = b.post_multipart("/builder/projects/%s/requests" % pid, [("audio", "note.wav", "audio/wav", audio)])
            req(r.status == 502, "upload -> %s" % r.status)
            req("Voice note failed" in r.text and "Gateway error" in r.text, "title missing")
            req("[gateway]" in r.text and "[connection]" in r.text and "[address]" in r.text
                and "HTTP 502" in r.text, r.text[:600])
            for leak in ("gem.example", "conn_gem7", "provider-json-leak", "192.168.1.50"):
                req(leak not in r.text, "leak %r on upload page" % leak)
            req(len(world.query("SELECT id FROM requests WHERE project_id=?", (pid,))) == 0,
                "request row created on failed upload")
        h.check("G", "builder voice upload gateway error: 502 masked page, no leak, no request row", g07)

        def g08():
            b = world.builder()
            pid, lines = world.seed_project("Gateway Search Site")
            ext = mk_extraction("cement", 5, "additional", "bags", "add cement")
            audio = next_audio("g-search")
            transcript = "Need 5 extra bags of cement for search leak."

            def boom(method, url, body=None, headers=None, timeout=None):
                raise RuntimeError(
                    "POST https://pc-gw.example/pinecone/conn_pc77/query from 172.16.0.9 failed: "
                    "HTTP 502: provider-body-search-leak"
                )

            with mock.patch.dict(os.environ, {"PINECONE_GW": "https://pc-gw.example/pinecone/conn_pc77"}), \
                    mock.patch.object(gateway, "http_request", boom):
                rid, card = world.make_card_http(b, pid, audio, transcript, ext)
            row = request_row(world, rid)
            req(row["search_engine"] == "keyword", row["search_engine"])
            fb = row["search_fallback"] or ""
            req("[gateway]" in fb and "[address]" in fb, fb)
            leaks = ("pc-gw.example", "conn_pc77", "172.16.0.9", "provider-body-search-leak")
            for leak in leaks:
                req(leak not in fb, "leak %r in search_fallback %r" % (leak, fb))
            page = b.get(card)
            req(page.status == 200 and "fell back from Pinecone" in page.text, "fallback note missing")
            req("[gateway]" in page.text and "[address]" in page.text, "masked reason missing on card")
            for leak in leaks:
                req(leak not in page.text, "leak %r on card page" % leak)
        h.check("G", "Pinecone search failure falls back to keyword with masked reason in DB and card, no leak", g08)

        def g09():
            b = world.builder()
            pid, lines = world.seed_project("Gateway Evidence Site")
            ext = mk_extraction("cement", 5, "additional", "bags", "add cement")
            rid = world.seed_request(pid, lines, ext, transcript="Need 5 extra bags of cement for evidence.")
            conn = store.connect(world.db_path)
            try:
                link = store.send_request(conn, pid, rid, world.clock())
            finally:
                conn.close()
            token = link["token"]
            ev0 = len(world.evidence.calls)
            world.evidence.result = RuntimeError(
                "Box upload failed: POST https://box-gw.example/upload conn_box7 from 10.9.8.7: "
                "HTTP 502: provider-box-leak"
            )
            try:
                r = Client(world.base).post_form(
                    "/approve/" + token, {"decision": "approved", "client_name": "Ada Client"}
                )
            finally:
                world.evidence.result = dict(EVIDENCE_OK)
            req(r.status == 200 and "Approval recorded" in r.text, "approve -> %s" % r.status)
            req(len(world.evidence.calls) == ev0 + 1, "evidence not attempted")
            row = request_row(world, rid)
            req(row["status"] == "approved" and row["evidence_status"] == "failed", row)
            err = row["evidence_error"] or ""
            req("evidence upload error" in err and "[gateway]" in err and "[connection]" in err
                and "[address]" in err and "HTTP 502" in err, err)
            leaks = ("box-gw.example", "conn_box7", "provider-box-leak", "10.9.8.7")
            for leak in leaks:
                req(leak not in err and leak not in r.text, "leak %r" % leak)
            card = b.get(card_path(pid, rid))
            req(card.status == 200 and "Evidence: failed" in card.text, "Evidence: failed missing on card")
            for leak in leaks:
                req(leak not in card.text, "leak %r on card" % leak)
        h.check("G", "Box evidence exception: decision 200 recorded, error masked in DB/page/card, Evidence: failed", g09)

        def g10():
            pid, lines = world.seed_project("Gateway Helper Site")
            ext = mk_extraction("cement", 5, "additional", "bags", "add cement")
            rid = world.seed_request(pid, lines, ext, transcript="Need 5 extra bags of cement for helper evidence.")
            conn = store.connect(world.db_path)
            try:
                link = store.send_request(conn, pid, rid, world.clock())
            finally:
                conn.close()
            token = link["token"]
            ev0 = len(world.evidence.calls)
            world.evidence.result = {
                "status": "failed", "file_id": None, "name": None,
                "error": "Box gateway said: https://box-gw.example/q conn_box9 from 10.7.7.7: HTTP 502: helper-body-leak",
            }
            try:
                r = Client(world.base).post_form(
                    "/approve/" + token, {"decision": "approved", "client_name": "Ada Client"}
                )
            finally:
                world.evidence.result = dict(EVIDENCE_OK)
            req(r.status == 200, "approve -> %s" % r.status)
            req(len(world.evidence.calls) == ev0 + 1, "evidence not attempted")
            row = request_row(world, rid)
            err = row["evidence_error"] or ""
            req(row["evidence_status"] == "failed", row["evidence_status"])
            req("[gateway]" in err and "[connection]" in err and "[address]" in err and "HTTP 502" in err, err)
            req("Box upload failed" in r.text, "evidence failure text missing on decision page")
            for leak in ("box-gw.example", "conn_box9", "helper-body-leak", "10.7.7.7"):
                req(leak not in err and leak not in r.text, "leak %r" % leak)
        h.check("G", "Box evidence helper error string: stored and shown masked on the decision page, no leak", g10)

        def g11():
            b = world.builder()
            pid, lines = world.seed_project("Gateway Planted Site")
            ext = mk_extraction("cement", 5, "additional", "bags", "add cement")
            rid = world.seed_request(pid, lines, ext, transcript="Need 5 extra bags of cement for planted url.")
            conn = store.connect(world.db_path)
            try:
                conn.execute(
                    "UPDATE requests SET search_engine='keyword', search_fallback=? WHERE id=?",
                    ("oops https://planted.example/conn_x1 from 10.1.2.3: HTTP 502: provider-planted-leak", rid),
                )
            finally:
                conn.close()
            page = b.get(card_path(pid, rid))
            req(page.status == 200 and "fell back from Pinecone" in page.text, "fallback note missing")
            req("[gateway]" in page.text and "[address]" in page.text, "fallback not masked on card")
            for leak in ("planted.example", "conn_x1", "10.1.2.3", "provider-planted-leak"):
                req(leak not in page.text, "leak %r on card" % leak)
        h.check("G", "raw URL planted in DB search_fallback is re-masked on the review card page", g11)
    finally:
        world.close()


# ---------------------------------------------------------------------------
# A: audio-share off / on (7)
# ---------------------------------------------------------------------------

def gen_audio_share(h):
    world = World()
    try:
        b = world.builder()
        ext = mk_extraction("cement", 5, "additional", "bags", "add cement")
        state = {}

        pid, _ = world.seed_project("Audio Share Off")
        audio_off = b"adv-share-off-audio-1"
        transcript_off = "Need 5 extra bags of cement for audio off."
        rid, card = world.make_card_http(b, pid, audio_off, transcript_off, ext)

        def a01():
            page = b.get(card)
            req(page.status == 200, "card -> %s" % page.status)
            req("name='share_audio' value='1'" in page.text, "share_audio checkbox missing")
            req("Let the client hear the voice note (optional)" in page.text, "checkbox label missing")
            req("Voice note sharing is off by default." in page.text, "default-off note missing")
            req("The written transcript is never shown to the client." in page.text, "transcript note missing")
        h.check("A", "review card: optional share_audio checkbox, off by default, transcript never shown to client", a01)

        def a02():
            sent = send_card(b, card)
            req(sent.status == 200, "send -> %s" % sent.status)
            req("The voice note is not shared with the client." in sent.text, "send page note missing")
            state["token_off"] = World.token_from_sent(sent)
            req(request_row(world, rid)["audio_share"] == 0, "audio_share not 0")
        h.check("A", "send without share_audio: page says voice note is not shared, row audio_share = 0", a02)

        def a03():
            token = state["token_off"]
            c = Client(world.base)
            page = c.get("/approve/" + token)
            req(page.status == 200, "client page -> %s" % page.status)
            req("/audio" not in page.text, "audio element shown while sharing is off")
            req(transcript_off not in page.text, "transcript shown to client")
            audio = c.get("/approve/%s/audio" % token)
            req(audio.status == 404 and "No voice note is shared on this link." in audio.text,
                "audio GET off -> %s" % audio.status)
        h.check("A", "off link: client page has no audio element or transcript, audio GET -> 404", a03)

        pid_on, _ = world.seed_project("Audio Share On")
        audio_on = b"adv-share-on-audio-1"
        transcript_on = "Need 5 extra bags of cement for audio on."
        rid_on, card_on = world.make_card_http(b, pid_on, audio_on, transcript_on, ext)

        def a04():
            sent = send_card(b, card_on, {"share_audio": "1"})
            req(sent.status == 200, "send -> %s" % sent.status)
            req("The client can play the voice note on this link." in sent.text, "send page on-note missing")
            state["token_on"] = World.token_from_sent(sent)
            req(request_row(world, rid_on)["audio_share"] == 1, "audio_share not 1")
            card_page = b.get(card_on)
            req("Voice note sharing: <strong>on (the client can play the voice note)</strong>" in card_page.text,
                "card on-state text missing")
        h.check("A", "send with share_audio=1: page/row say the client can play the voice note", a04)

        def a05():
            token = state["token_on"]
            c = Client(world.base)
            page = c.get("/approve/" + token)
            req(page.status == 200, "client page -> %s" % page.status)
            req(("src='/approve/%s/audio'" % token) in page.text, "audio element missing on client page")
            req("Voice note (optional)" in page.text, "voice note label missing")
            req("The written transcript is not shown." in page.text, "transcript note missing")
            req(transcript_on not in page.text, "transcript shown to client")
            audio = c.get("/approve/%s/audio" % token)
            req(audio.status == 200, "audio GET on -> %s" % audio.status)
            req(audio.body == audio_on, "audio bytes differ")
        h.check("A", "on link: client page embeds /audio and audio GET returns the exact stored bytes (no transcript)", a05)

        def a06():
            old = state["token_on"]
            r = b.post_form(card_on + "/resend", {})
            req(r.status == 200, "resend -> %s" % r.status)
            new = World.token_from_sent(r)
            req(new != old, "resend did not rotate the token")
            req(request_row(world, rid_on)["audio_share"] == 1, "audio_share lost on resend")
            c = Client(world.base)
            req(c.get("/approve/" + old).status == 410, "old on link still opens")
            req(c.get("/approve/%s/audio" % old).status == 410, "old on link audio still opens")
            req(c.get("/approve/%s/audio" % new).status == 200, "new on link audio not shared")
            req(c.get("/approve/%s/audio" % new).body == audio_on, "new link audio bytes differ")
            req(("src='/approve/%s/audio'" % new) in c.get("/approve/" + new).text, "new page missing audio element")
        h.check("A", "resend keeps sharing on: old link/audio 410, new link audio 200 with same bytes", a06)

        def a07():
            pid_c, _ = world.seed_project("Audio Share Off Two")
            audio_c = b"adv-share-off-audio-2"
            transcript_c = "Need 5 extra bags of cement for audio off two."
            rid_c, card_c = world.make_card_http(b, pid_c, audio_c, transcript_c, ext)
            sent = send_card(b, card_c)
            req(sent.status == 200, "send -> %s" % sent.status)
            old = World.token_from_sent(sent)
            r = b.post_form(card_c + "/resend", {})
            req(r.status == 200, "resend -> %s" % r.status)
            new = World.token_from_sent(r)
            req(request_row(world, rid_c)["audio_share"] == 0, "audio_share flipped on resend")
            c = Client(world.base)
            page = c.get("/approve/" + new)
            req(page.status == 200 and "/audio" not in page.text, "off page shows audio after resend")
            req(transcript_c not in page.text, "transcript shown after resend")
            a = c.get("/approve/%s/audio" % new)
            req(a.status == 404 and "No voice note is shared on this link." in a.text,
                "audio GET after resend -> %s" % a.status)
            req(c.get("/approve/" + old).status == 410, "old off link still opens")
        h.check("A", "resend of an off link stays off: new page has no /audio, audio GET 404, old link 410", a07)
    finally:
        world.close()


# ---------------------------------------------------------------------------
# T: pending-total refusal (7)
# ---------------------------------------------------------------------------

def gen_pending_total(h):
    world = World()
    try:
        b = world.builder()

        def t01():
            pid, _ = world.seed_project("Pending Total A")
            rid1, card1 = make_total_card(world, b, pid, tag="t01a")
            rid2, card2 = make_total_card(world, b, pid, tag="t01b")
            sent1 = send_card(b, card1)
            req(sent1.status == 200, "send1 -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            sent2 = send_card(b, card2)
            req(sent2.status == 409, "send2 -> %s" % sent2.status)
            req("Send refused" in sent2.text, sent2.text[:300])
            req("is already waiting for the client&#x27;s decision on BOQ line 1" in sent2.text, sent2.text[:500])
            req("only one total-quantity request per BOQ line can be waiting at a time" in sent2.text,
                sent2.text[:600])
            row2 = request_row(world, rid2)
            req(row2["status"] == "draft", row2["status"])
            req(len(links_for(world, rid2)) == 0, "refused total got a link")
            req(len(links_for(world, rid1)) == 1, "first total lost its link")
            req(Client(world.base).get("/approve/" + token1).status == 200, "first link broken")
        h.check("T", "second total 250 on the same BOQ line is refused (409) while the first is waiting; no link", t01)

        def t02():
            pid, _ = world.seed_project("Pending Total B")
            rid_a, card_a = make_total_card(world, b, pid, tag="t02a")
            rid_b, card_b = make_total_card(world, b, pid, tag="t02b")
            sent_a = send_card(b, card_a)
            req(sent_a.status == 200, "send a -> %s" % sent_a.status)
            token_a = World.token_from_sent(sent_a)
            legacy_b = "adv-legacy-resend-token-0123456789"
            set_status(world, rid_b, "sent")
            insert_link(world, pid, rid_b, legacy_b)
            r = b.post_form(card_b + "/resend", {})
            req(r.status == 409, "resend -> %s" % r.status)
            req("Resend refused" in r.text, r.text[:300])
            req("is already waiting for the client&#x27;s decision on BOQ line 1" in r.text, r.text[:500])
            links_b = links_for(world, rid_b)
            req(len(links_b) == 1, "resend created another link")
            c = Client(world.base)
            req(c.get("/approve/" + legacy_b).status == 200, "legacy link was cancelled by refused resend")
            req(c.get("/approve/" + token_a).status == 200, "waiting link broken")
        h.check("T", "resend of a total link is refused (409) while another total on the same BOQ line waits", t02)

        def t03():
            pid, _ = world.seed_project("Pending Total C")
            rid1, card1 = make_total_card(world, b, pid, tag="t03a")
            rid2, card2 = make_total_card(world, b, pid, tag="t03b")
            sent1 = send_card(b, card1)
            req(sent1.status == 200, "send1 -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            rej = Client(world.base).post_form(
                "/approve/" + token1, {"decision": "rejected", "client_name": "Ada Client"}
            )
            req(rej.status == 200 and "Rejection recorded" in rej.text, "reject -> %s" % rej.status)
            sent2 = send_card(b, card2)
            req(sent2.status == 200, "send2 after rejection -> %s" % sent2.status)
            token2 = World.token_from_sent(sent2)
            req(Client(world.base).get("/approve/" + token2).status == 200, "second link not valid")
        h.check("T", "pending-total slot is freed after the client rejects: second total 250 send succeeds", t03)

        def t04():
            pid, _ = world.seed_project("Pending Total D")
            rid1, card1 = make_total_card(world, b, pid, tag="t04a")
            rid2, card2 = make_total_card(world, b, pid, tag="t04b")
            sent1 = send_card(b, card1)
            req(sent1.status == 200, "send1 -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            world.clock.advance(hours=72)
            b2 = world.builder()
            sent2 = send_card(b2, card2)
            req(sent2.status == 200, "send2 after expiry -> %s" % sent2.status)
            token2 = World.token_from_sent(sent2)
            c = Client(world.base)
            req(c.get("/approve/" + token1).status == 410, "expired first link still opens")
            req(c.get("/approve/" + token2).status == 200, "second link not valid")
        h.check("T", "pending-total slot is freed after the 72-hour expiry: second total 250 send succeeds", t04)

        def t05():
            pid, lines = world.seed_project("Pending Total Race")
            ext = mk_extraction("cement", 250, "total", "bags", "make it total")
            rid1 = world.seed_request(pid, lines, ext, transcript="Make it 250 total cement (race a).")
            rid2 = world.seed_request(pid, lines, ext, transcript="Make it 250 total cement (race b).")
            outcomes = {}
            barrier = threading.Barrier(2)

            def worker(rid, key):
                conn = store.connect(world.db_path)
                try:
                    barrier.wait(timeout=10)
                    try:
                        store.send_request(conn, pid, rid, world.clock(), recompute=_recompute)
                        outcomes[key] = "ok"
                    except store.ConflictError:
                        outcomes[key] = "conflict"
                finally:
                    conn.close()

            t1 = threading.Thread(target=worker, args=(rid1, "a"))
            t2 = threading.Thread(target=worker, args=(rid2, "b"))
            t1.start()
            t2.start()
            t1.join(20)
            t2.join(20)
            req(not t1.is_alive() and not t2.is_alive(), "worker threads did not finish")
            req(sorted(outcomes.values()) == ["conflict", "ok"], outcomes)
            rows = world.query("SELECT id, status FROM requests WHERE project_id=?", (pid,))
            req(sum(1 for r in rows if r["status"] == "sent") == 1, rows)
            req(len(world.query("SELECT id FROM approval_links WHERE project_id=?", (pid,))) == 1, "link count")
        h.check("T", "concurrent send_request on two total drafts (two connections): exactly one wins, 1 sent, 1 link", t05)

        def t06():
            bb = world.builder()  # t04 advanced the clock 72h; the earlier session has expired
            pid, _ = world.seed_project("Pending Total E")
            rid1, card1 = make_total_card(world, bb, pid, tag="t06a")
            sent1 = send_card(bb, card1)
            req(sent1.status == 200, "send line1 -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            ext2 = mk_extraction("6 inch blocks", 600, "total", "pieces", "make it total")
            rid2, card2 = world.make_card_http(bb, pid, next_audio("t06b"), "Make it 600 total blocks.", ext2)
            row2 = request_row(world, rid2)
            req(row2["decision"] == rules.MORE_OF_ITEM and row2["billable_qty"] == "100"
                and row2["amount_kobo"] == 3505000, row2)
            sent2 = send_card(bb, card2)
            req(sent2.status == 200, "send line2 -> %s" % sent2.status)
            token2 = World.token_from_sent(sent2)
            c = Client(world.base)
            req(c.get("/approve/" + token2).status == 200, "line 2 link not valid")
            req(c.get("/approve/" + token1).status == 200, "line 1 link broken")
        h.check("T", "a total on a different BOQ line (line 2 blocks) is allowed while line 1 total waits", t06)

        def t07():
            bb = world.builder()  # t04 advanced the clock 72h; the earlier session has expired
            pid, _ = world.seed_project("Pending Total F")
            rid1, card1 = make_total_card(world, bb, pid, tag="t07a")
            sent1 = send_card(bb, card1)
            req(sent1.status == 200, "send total -> %s" % sent1.status)
            token1 = World.token_from_sent(sent1)
            rid2, card2 = world.make_card_http(
                bb, pid, next_audio("t07b"), "Need 5 extra bags of cement for a concurrent additional.",
                mk_extraction("cement", 5, "additional", "bags", "add cement"),
            )
            sent2 = send_card(bb, card2)
            req(sent2.status == 200, "send additional -> %s" % sent2.status)
            token2 = World.token_from_sent(sent2)
            row2 = request_row(world, rid2)
            req(row2["status"] == "sent" and row2["amount_kobo"] == 4250000, row2)
            c = Client(world.base)
            req(c.get("/approve/" + token2).status == 200, "additional link not valid")
            req(c.get("/approve/" + token1).status == 200, "total link broken")
        h.check("T", "an additional (non-total) request on the same BOQ line is allowed while a total waits", t07)
    finally:
        world.close()


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def summarize(cases):
    cats = {}
    for c in cases:
        entry = cats.setdefault(c["category"], {"total": 0, "passed": 0, "failed": 0})
        entry["total"] += 1
        entry["passed" if c["passed"] else "failed"] += 1
    return cats


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline deterministic 100-case adversarial proof for Oga Said.")
    parser.add_argument("--out-dir", default=str(PROJECT_ROOT / "runs"),
                        help="directory for JSON/CSV artifacts (default: runs/)")
    args = parser.parse_args(argv)

    if not vt.HAVE_WEB:
        print("CONFIG ERROR: FastAPI/uvicorn not installed in this Python; run with the project venv (.venv).")
        return 2

    h = Harness()
    setup_error = None
    try:
        gen_double_billing(h)
        gen_pidgin(h)
        gen_synonyms(h)
        gen_units(h)
        gen_links(h)
        gen_csrf(h)
        gen_gateway(h)
        gen_audio_share(h)
        gen_pending_total(h)
    except Exception:
        import traceback
        setup_error = traceback.format_exc()

    total = len(h.cases)
    passed = sum(1 for c in h.cases if c["passed"])
    failed_cases = [c for c in h.cases if not c["passed"]]
    cats = summarize(h.cases)
    ids = [c["id"] for c in h.cases]
    unique = len(set(ids)) == len(ids)

    print("Oga Said adversarial proof (offline/stubbed; no live API calls)")
    print("Date (UTC): %s" % datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    for cat in CATS:
        c = cats.get(cat, {"total": 0, "passed": 0, "failed": 0})
        print("  %s: %d/%d passed (%d failed)" % (cat, c["passed"], c["total"], c["failed"]))
    print("TOTAL PASSED: %d/%d | FAILED: %d | unique_ids: %s" % (passed, total, len(failed_cases), unique))
    if setup_error:
        print("SETUP ERROR:\n" + setup_error)
    if failed_cases:
        print("FAILURES:")
        for c in failed_cases:
            print("  %s [%s] %s -- %s" % (c["id"], c["category"], c["description"], c["detail"]))
    if total != TARGET_CASES or not unique:
        print("CONFIG ERROR: expected exactly %d unique cases, generated %d (unique=%s)."
              % (TARGET_CASES, total, unique))
        exit_code = 2
    elif setup_error:
        exit_code = 2
    elif failed_cases:
        exit_code = 1
    else:
        exit_code = 0
    print("ADVERSARIAL TEST: %s" % ("PASS" if exit_code == 0 else ("FAIL" if exit_code == 1 else "CONFIG ERROR")))
    print("EXIT CODE: %d" % exit_code)

    out_dir = Path(args.out_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        json_path = out_dir / ("adversarial_test_%s.json" % ts)
        csv_path = out_dir / ("adversarial_test_%s.csv" % ts)
        payload = {
            "run_at_utc": datetime.now(timezone.utc).isoformat(),
            "label": "offline/stubbed (no live API calls)",
            "target_cases": TARGET_CASES,
            "total": total,
            "passed": passed,
            "failed": len(failed_cases),
            "exit_code": exit_code,
            "categories": cats,
            "failures": failed_cases,
            "cases": h.cases,
        }
        json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        with csv_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["case_id", "category", "description", "passed", "detail"])
            for c in h.cases:
                writer.writerow([c["id"], c["category"], c["description"],
                                 "PASS" if c["passed"] else "FAIL", c["detail"]])
        print("ARTIFACTS:")
        print("  %s sha256=%s" % (json_path, hashlib.sha256(json_path.read_bytes()).hexdigest()))
        print("  %s sha256=%s" % (csv_path, hashlib.sha256(csv_path.read_bytes()).hexdigest()))
    except Exception as exc:
        print("ARTIFACT WARNING: could not write artifacts: %s" % exc)

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
