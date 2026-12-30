"""Deterministic decision rules for Oga Said.

The model only extracts fields (item, quantity, quantity_type, unit, ...).
This module -- plain code -- decides MORE_OF_ITEM / NEW_ITEM / IN_SCOPE /
UNSURE and computes money in integer kobo. Extra keys from the model are
ignored; only item, quantity, quantity_type and unit affect pricing. The
action text is also checked for removal/change wording, which is never
priced as extra work (it goes to UNSURE instead).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

import compare
from money import MoneyError, format_kobo, parse_qty, qty_text, qty_times_rate_kobo

MORE_OF_ITEM = "MORE_OF_ITEM"
NEW_ITEM = "NEW_ITEM"
IN_SCOPE = "IN_SCOPE"
UNSURE = "UNSURE"
DECISIONS = (MORE_OF_ITEM, NEW_ITEM, IN_SCOPE, UNSURE)
QUANTITY_TYPES = ("additional", "total", "unknown")

_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
    "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11",
    "twelve": "12", "thirteen": "13", "fourteen": "14", "fifteen": "15",
    "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19",
    "twenty": "20",
}

_UNIT_ALIASES = {
    "pc": "piece", "pcs": "piece", "piece": "piece", "pieces": "piece",
    "nos": "piece", "no": "piece", "num": "piece", "number": "piece", "numbers": "piece",
    "nr": "piece", "each": "piece", "ea": "piece", "unit": "piece", "units": "piece",
    "sqm": "m2", "m2": "m2", "squaremetre": "m2", "squaremeter": "m2",
    "cum": "m3", "m3": "m3", "cubicmetre": "m3",
    "kgs": "kg", "kilogram": "kg", "kilograms": "kg",
    "ton": "tonne", "tons": "tonne", "tonnes": "tonne",
}


def _clean_text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _numbers_as_digits(text):
    return " ".join(_NUMBER_WORDS.get(token, token) for token in compare.normalize_text(text))


def item_matches_line(item, line_description) -> bool:
    if compare.item_matches(item, line_description):
        return True
    return compare.item_matches(_numbers_as_digits(item), _numbers_as_digits(line_description))


def _norm_unit(unit) -> str:
    text = " ".join(compare.normalize_text(unit))
    return _UNIT_ALIASES.get(text, text)


_CHANGE_PREFIXES = (
    "remov", "delet", "chang", "replac", "swap", "reduc", "cancel", "deduct",
    "amend", "modif", "revert", "correct", "credit", "refund", "omit", "omiss",
    "subtract", "substitut", "switch", "drop", "alter", "decreas", "revers",
    "comot", "minus", "less", "forget",
)
_CHANGE_PHRASES = (
    ("take", "out"), ("take", "off"), ("instead", "of"), ("no", "longer"),
    ("no", "need"), ("not", "need"), ("no", "dey"), ("waka", "comot"),
    ("do", "not"), ("don", "t"), ("never", "add"), ("not", "add"), ("stop", "add"),
    ("stop", "adding"), ("send", "back"), ("take", "back"), ("bring", "back"),
    ("give", "back"), ("no", "add"), ("no", "buy"), ("no", "put"),
    ("no", "go", "use"), ("no", "charge"),
)
# Transcript-side change wording. "do not remove/change/drop ..." is a
# positive instruction, so action phrases are skipped when negated, and SQL
# "DROP TABLE" data is never read as a deduction word.
_TRANSCRIPT_NEGATIVE_COMMAND_PHRASES = (
    ("no", "need"), ("not", "need"), ("no", "longer"), ("no", "dey"),
    ("never", "add"), ("not", "add"), ("stop", "add"), ("stop", "adding"),
    ("don", "t", "add"), ("don", "t", "need"), ("don", "t", "put"),
    ("don", "t", "buy"), ("no", "add"), ("no", "buy"), ("no", "put"),
    ("not", "buy"), ("not", "put"), ("never", "put"), ("never", "buy"),
)
# Spoken removal wording that does not use a change prefix: "we no go use the
# five bags again", "abeg no charge am". Positive "we go use five bags" and
# "add five bags" do not contain these phrases.
_TRANSCRIPT_CHANGE_PHRASES = (
    ("no", "go", "use"), ("no", "charge"),
)
_TRANSCRIPT_ACTION_PHRASES = (
    ("send", "back"), ("take", "back"), ("bring", "back"),
    ("give", "back"), ("waka", "comot"),
)
_TRANSCRIPT_CHANGE_PREFIXES = (
    "comot", "remove", "remov", "deduct", "cancel", "subtract", "reduc", "minus",
    "less", "forget", "drop", "replac", "swap", "chang", "delet", "omit", "omiss",
    "amend", "modif", "revers", "credit", "refund", "decreas",
)
_SQL_WORDS_AFTER_DROP = (
    "table", "tables", "database", "databases", "schema", "schemas",
    "index", "indexes", "view", "views", "column", "columns", "constraint",
    "constraints", "trigger", "triggers", "if", "temp", "temporary",
)
# Nigerian Pidgin add wording: only used to resolve an "unknown" quantity_type
# when the action clearly says "let us add ...". Builder review stays mandatory.
_PIDGIN_ADD_PHRASES = (
    ("oga", "say", "make", "we", "add"), ("make", "we", "add"),
    ("oga", "say", "make", "we", "put"), ("make", "we", "put"),
    ("abeg", "add"), ("add", "am"), ("join", "am"), ("add", "small"),
)


def _phrase_intent(tokens, phrases):
    width = len(tokens)
    for phrase in phrases:
        n = len(phrase)
        for i in range(width - n + 1):
            if tuple(tokens[i:i + n]) == phrase:
                return " ".join(phrase)
    return None


def _negated_before(tokens, index):
    if index <= 0:
        return False
    prev = tokens[index - 1]
    if prev in ("not", "no", "never", "dont", "without"):
        return True
    if prev == "t" and index >= 2 and tokens[index - 2] in ("don", "doesn", "didn", "isn", "aren", "won", "can"):
        return True
    return False


def _return_intent(tokens):
    """'return 5 bags' / 'return the 5 bags' -> deduction wording."""
    width = len(tokens)
    for i, token in enumerate(tokens):
        if token != "return":
            continue
        if _negated_before(tokens, i):
            continue
        nxt = tokens[i + 1] if i + 1 < width else ""
        if nxt.isdigit():
            return "return " + nxt
        if nxt in ("the", "those", "that", "dis", "dese", "di") and i + 2 < width and tokens[i + 2].isdigit():
            return "return %s %s" % (nxt, tokens[i + 2])
    return None


def _cut_from_intent(tokens):
    """'cut five bags from the cement' -> deduction wording."""
    width = len(tokens)
    for i, token in enumerate(tokens):
        if token != "cut":
            continue
        if _negated_before(tokens, i):
            continue
        if "from" in tokens[i + 1:i + 6]:
            return "cut ... from"
    return None


def _change_intent(action):
    tokens = compare.normalize_text(action)
    found = _phrase_intent(tokens, _CHANGE_PHRASES)
    if found:
        return found
    for token in tokens:
        for prefix in _CHANGE_PREFIXES:
            if token.startswith(prefix):
                return token
    return _cut_from_intent(tokens) or _return_intent(tokens)


def _transcript_change_intent(transcript):
    tokens = compare.normalize_text(transcript)
    found = _phrase_intent(tokens, _TRANSCRIPT_NEGATIVE_COMMAND_PHRASES)
    if found:
        return found
    found = _phrase_intent(tokens, _TRANSCRIPT_CHANGE_PHRASES)
    if found:
        return found
    width = len(tokens)
    for i in range(width):
        token = tokens[i]
        for prefix in _TRANSCRIPT_CHANGE_PREFIXES:
            if token.startswith(prefix):
                if _negated_before(tokens, i):
                    break
                if token.startswith("drop") and i + 1 < width and tokens[i + 1] in _SQL_WORDS_AFTER_DROP:
                    break
                if token.startswith("delet") and i + 1 < width and tokens[i + 1] == "from":
                    break
                return token
    for phrase in _TRANSCRIPT_ACTION_PHRASES:
        n = len(phrase)
        for i in range(width - n + 1):
            if tuple(tokens[i:i + n]) == phrase and not _negated_before(tokens, i):
                return " ".join(phrase)
    for i, token in enumerate(tokens):
        if token in ("leave", "leaving", "left", "take") and not _negated_before(tokens, i):
            window = tokens[i + 1:i + 6]
            if token == "take":
                if "out" in window:
                    return "take out"
                if "off" in window:
                    return "take off"
            elif "out" in window:
                return token + " out"
    found = _cut_from_intent(tokens)
    if found:
        return found
    return _return_intent(tokens)


def _pidgin_add_intent(action):
    tokens = tuple(compare.normalize_text(action))
    width = len(tokens)
    for phrase in _PIDGIN_ADD_PHRASES:
        n = len(phrase)
        for i in range(width - n + 1):
            if tokens[i:i + n] == phrase:
                return " ".join(phrase)
    return None


def _result(decision, reason, *, matched_line=None, billable_qty=None, unit_rate_kobo=None,
            amount_kobo=None, sendable=False, notes=None) -> dict:
    return {
        "decision": decision,
        "reason": reason,
        "notes": list(notes or []),
        "matched_line_no": matched_line["line_no"] if matched_line else None,
        "matched_description": matched_line["description"] if matched_line else None,
        "billable_qty": qty_text(billable_qty) if billable_qty is not None else None,
        "unit_rate_kobo": unit_rate_kobo,
        "amount_kobo": amount_kobo,
        "sendable": bool(sendable),
    }


# A spoken quantity more than this many times the BOQ line quantity (or the
# covered quantity for a stated total) is treated as a likely mis-hearing.
_LARGE_QTY_MULTIPLE = Decimal("20")


def _unusually_large(qty, base_qty):
    base = base_qty if base_qty and base_qty > 0 else Decimal("1")
    return qty > base * _LARGE_QTY_MULTIPLE


def _large_qty_result(line, qty, base_qty, base_label):
    base = base_qty if base_qty and base_qty > 0 else Decimal("1")
    return _result(
        UNSURE,
        "quantity %s %s is unusually large: %s on line %d is %s %s and this is more than %d times that; "
        "the builder must confirm it before this can be priced"
        % (qty_text(qty), line["unit"], base_label, line["line_no"], qty_text(base), line["unit"],
           int(_LARGE_QTY_MULTIPLE)),
        matched_line=line,
        notes=["Unusually large quantity: confirmation required from the builder before sending."],
    )


def decide(extraction: dict, boq_lines: list[dict], transcript=None,
           approved_extras=None, forced_line=None) -> dict:
    """Decide the category for one extraction against the project's BOQ lines.

    transcript: the raw note text, checked (narrowly) for remove/return wording
    in addition to the extracted action.
    approved_extras: {line_no: Decimal} of quantities already approved as
    MORE_OF_ITEM on this project, so a later "total" is measured against the
    covered quantity (BOQ + approved extras) and never billed twice.
    forced_line: a BOQ line the builder picked; skips item matching.
    """
    item = _clean_text(extraction.get("item"))
    unit = _clean_text(extraction.get("unit"))
    qtype = str(extraction.get("quantity_type") or "").strip().lower()
    if qtype not in QUANTITY_TYPES:
        qtype = "unknown"
    raw_qty = extraction.get("quantity")

    if item is None:
        return _result(UNSURE, "no item was recognised in the note; nothing to price")

    action = _clean_text(extraction.get("action"))
    change = _change_intent(action) if action else None
    source = "action"
    if not change and transcript:
        change = _transcript_change_intent(transcript)
        source = "transcript"
    if change:
        return _result(
            UNSURE,
            "the note asks to remove, return or change work (%r in the %s); treat it as a deduction — "
            "clarify the revised quantity with the builder" % (change, source),
        )

    if forced_line is not None:
        matches = [forced_line]
    else:
        matches = [line for line in boq_lines if item_matches_line(item, line["description"])]

    if raw_qty is None:
        if matches:
            return _result(UNSURE, "item %r is in the BOQ, but no quantity was said" % item)
        return _result(UNSURE, "item %r is not in the BOQ and no quantity was said" % item)

    try:
        qty = parse_qty(raw_qty)
    except MoneyError:
        return _result(UNSURE, "quantity %r is not a positive number" % (raw_qty,))

    if not matches:
        return _result(
            NEW_ITEM,
            "item %r is not in this project's BOQ; %s %s needs a unit rate from the builder"
            % (item, qty_text(qty), unit or "units"),
            billable_qty=qty,
            notes=["New item: the builder must set a unit rate before this can be sent."],
        )

    if len(matches) > 1:
        line_numbers = ", ".join(str(line["line_no"]) for line in matches[:6])
        return _result(
            UNSURE,
            "item %r matches %d BOQ lines (line %s); ambiguous, ask which one"
            % (item, len(matches), line_numbers),
        )

    line = matches[0]
    line_qty = line["qty"] if isinstance(line["qty"], Decimal) else Decimal(str(line["qty"]))
    unit_amount = format_kobo(line["rate_kobo"])

    if line.get("unit"):
        if unit is None:
            return _result(
                UNSURE,
                "no unit was said but BOQ line %d is priced per %r; the builder must confirm the unit "
                "before this can be priced (units are never auto-converted)" % (line["line_no"], line["unit"]),
                matched_line=line,
                notes=["Missing unit: confirmation required from the builder before sending."],
            )
        if _norm_unit(unit) != _norm_unit(line["unit"]):
            return _result(
                UNSURE,
                "unit mismatch: the note says %r but BOQ line %d is priced per %r"
                % (unit, line["line_no"], line["unit"]),
                matched_line=line,
            )

    pidgin_note = None
    if qtype == "unknown" and action:
        pidgin = _pidgin_add_intent(action)
        if pidgin:
            qtype = "additional"
            pidgin_note = (
                "Pidgin add wording (%r) treated as an additional quantity; "
                "the builder must review this card before sending." % pidgin
            )

    if qtype == "unknown":
        return _result(
            UNSURE,
            "quantity type unclear: the note does not say whether %s %s is extra or the total"
            % (qty_text(qty), line["unit"]),
            matched_line=line,
        )

    if qtype == "additional":
        if _unusually_large(qty, line_qty):
            return _large_qty_result(line, qty, line_qty, "the BOQ quantity")
        amount = qty_times_rate_kobo(qty, line["rate_kobo"])
        return _result(
            MORE_OF_ITEM,
            "extra %s %s on top of BOQ line %d (%s) at %s each"
            % (qty_text(qty), line["unit"], line["line_no"], line["description"], unit_amount),
            matched_line=line,
            billable_qty=qty,
            unit_rate_kobo=line["rate_kobo"],
            amount_kobo=amount,
            sendable=True,
            notes=[pidgin_note] if pidgin_note else None,
        )

    # qtype == "total": measure against the covered quantity = BOQ qty plus
    # quantities already approved as extras on this line (no double billing).
    extra = Decimal("0")
    if approved_extras:
        raw_extra = approved_extras.get(line["line_no"])
        if raw_extra is None:
            raw_extra = approved_extras.get(str(line["line_no"]), 0)
        try:
            extra = Decimal(str(raw_extra))
        except InvalidOperation:
            extra = Decimal("0")
        if extra < 0:
            extra = Decimal("0")
    covered = line_qty + extra
    if _unusually_large(qty, covered):
        return _large_qty_result(line, qty, covered, "the covered quantity")
    if extra > 0:
        covered_text = "%s (BOQ %s + approved extras %s)" % (
            qty_text(covered), qty_text(line_qty), qty_text(extra)
        )
    else:
        covered_text = qty_text(line_qty)
    if qty <= covered:
        reason = (
            "stated total %s %s is within the covered quantity %s on line %d; no extra cost"
            % (qty_text(qty), line["unit"], covered_text, line["line_no"])
            if extra > 0
            else "stated total %s %s is within the contracted BOQ quantity %s on line %d; no extra cost"
            % (qty_text(qty), line["unit"], qty_text(line_qty), line["line_no"])
        )
        return _result(
            IN_SCOPE,
            reason,
            matched_line=line,
            billable_qty=Decimal("0"),
            amount_kobo=0,
        )
    excess = qty - covered
    amount = qty_times_rate_kobo(excess, line["rate_kobo"])
    if extra > 0:
        reason = (
            "stated total %s %s exceeds covered quantity %s on line %d by %s; excess priced at %s each"
            % (qty_text(qty), line["unit"], covered_text, line["line_no"], qty_text(excess), unit_amount)
        )
    else:
        reason = (
            "stated total %s %s exceeds contracted BOQ quantity %s on line %d by %s; excess priced at %s each"
            % (qty_text(qty), line["unit"], qty_text(line_qty), line["line_no"], qty_text(excess), unit_amount)
        )
    return _result(
        MORE_OF_ITEM,
        reason,
        matched_line=line,
        billable_qty=excess,
        unit_rate_kobo=line["rate_kobo"],
        amount_kobo=amount,
        sendable=True,
    )


def price_new_item(billable_qty, unit_rate_kobo: int) -> int:
    """Amount in kobo for a NEW_ITEM once the builder sets the unit rate."""
    return qty_times_rate_kobo(parse_qty(billable_qty), unit_rate_kobo)
