"""Pure comparison logic for the Oga Said kill test. No network, no I/O.

A case passes only when the expected item AND the expected quantity both match.
Expected values come from tests/cases.csv (blank cell = not said = null).
Got values come from the Gemini extraction JSON.
"""
from __future__ import annotations

import re


def _singularize(token):
    if len(token) <= 3:
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith(("xes", "ches", "shes", "sses")):
        return token[:-2]
    if token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def normalize_text(value):
    """Lowercase, strip punctuation, join split acronyms ("P V C" -> "pvc"),
    singularize simple plurals. Returns a list of tokens."""
    if value is None:
        return []
    text = str(value).lower().strip()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    raw = text.split()

    tokens = []
    run = []
    for tok in raw:
        if len(tok) == 1 and tok.isalpha():
            run.append(tok)
            continue
        if run:
            tokens.append("".join(run) if len(run) >= 2 else run[0])
            run = []
        tokens.append(tok)
    if run:
        tokens.append("".join(run) if len(run) >= 2 else run[0])

    return [_singularize(t) for t in tokens]


def _contains(haystack, needle):
    if not needle or len(needle) > len(haystack):
        return False
    width = len(needle)
    return any(haystack[i:i + width] == needle for i in range(len(haystack) - width + 1))


def item_matches(expected_item, got_item):
    """Expected tokens must equal the got tokens or appear in order inside them.
    e.g. expected "tiles" matches got "floor tiles"; expected "sharp sand" does
    NOT match got "sand" (material grade was said and must not be dropped)."""
    expected = normalize_text(expected_item)
    got = normalize_text(got_item)
    if not expected:
        return not got
    if not got:
        return False
    return got == expected or _contains(got, expected)


def normalize_quantity(value):
    """Numbers, numeric strings and blanks -> int/float/None. Unparseable text
    (e.g. "forty") is returned as lowercase text so it never equals a number."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else value
    text = str(value).strip().lower().replace(",", "")
    if text in ("", "null", "none", "n/a", "na", "-", "--"):
        return None
    try:
        number = float(text)
    except ValueError:
        return text
    return int(number) if number.is_integer() else number


def quantity_matches(expected_qty, got_qty):
    if isinstance(expected_qty, bool) or isinstance(got_qty, bool):
        return False
    return normalize_quantity(expected_qty) == normalize_quantity(got_qty)


def compare_case(expected_item, expected_qty, got_item, got_qty):
    item_ok = item_matches(expected_item, got_item)
    qty_ok = quantity_matches(expected_qty, got_qty)
    failed_on = []
    if not item_ok:
        failed_on.append("item")
    if not qty_ok:
        failed_on.append("quantity")
    return {
        "passed": item_ok and qty_ok,
        "item_ok": item_ok,
        "quantity_ok": qty_ok,
        "failed_on": failed_on,
    }
