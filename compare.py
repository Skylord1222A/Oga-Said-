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


def _subsequence(haystack, needle):
    """True when every needle token appears in haystack, in order (gaps allowed)."""
    if not needle or len(needle) > len(haystack):
        return False
    remaining = iter(haystack)
    return all(token in remaining for token in needle)


# Packaging / counting words said with an item ("box floor tile", "5 bags of
# cement") are not part of the material name, so they are ignored on both
# sides while grades and sizes ("sharp", "6 inch", "40kg") still must match.
_PACKAGING_WORDS = frozenset({
    "box", "bag", "sack", "pack", "packet", "pkt", "carton", "tin", "roll",
    "piece", "pc", "pcs", "nos", "unit", "each", "set",
})


def _strip_packaging(tokens):
    stripped = tuple(t for t in tokens if t not in _PACKAGING_WORDS)
    return stripped or tuple(tokens)


# Trade-slang / Pidgin wording -> plain BOQ wording (both directions are tried
# as phrase substitutions on normalized tokens; sizes and grades still have to
# match because only these exact phrases are rewritten).
_ALIAS_SUBSTITUTIONS = (
    (("pop", "cornice"), ("pop", "ceiling", "cornice")),
    (("pop",), ("pop", "ceiling")),
    (("parlour",), ("living", "room")),
    (("parlor",), ("living", "room")),
    (("sitting", "room"), ("living", "room")),
    (("lounge",), ("living", "room")),
    (("socket",), ("socket", "outlet")),
    (("wall", "socket"), ("socket", "outlet")),
    (("power", "point"), ("socket", "outlet")),
)


def _replace_phrase(seq, pattern, replacement):
    width = len(pattern)
    for i in range(len(seq) - width + 1):
        if seq[i:i + width] == pattern:
            yield seq[:i] + replacement + seq[i + width:]


def _alias_variants(tokens):
    start = tuple(tokens)
    seen = {start}
    frontier = [start]
    for _ in range(3):
        nxt = []
        for seq in frontier:
            for pattern, replacement in _ALIAS_SUBSTITUTIONS:
                for left, right in ((pattern, replacement), (replacement, pattern)):
                    for new_seq in _replace_phrase(seq, left, right):
                        if new_seq not in seen:
                            seen.add(new_seq)
                            nxt.append(new_seq)
        frontier = nxt
        if not frontier:
            break
    return seen


def item_matches(expected_item, got_item):
    """Expected tokens must appear in order inside the got tokens (adjacent or
    with extra words between, e.g. "6 inch blocks" in "Six inch sandcrete
    blocks") or equal them. e.g. expected "tiles" matches got "floor tiles";
    expected "sharp sand" does NOT match got "sand" (material grade was said
    and must not be dropped). Packaging/counting words ("box", "bag") are
    ignored on both sides. Trade slang is expanded with fixed phrase aliases
    (sockets, POP cornice, parlour) before the same ordered match is applied."""
    expected = normalize_text(expected_item)
    got = normalize_text(got_item)
    if not expected:
        return not got
    if not got:
        return False
    got_variants = _alias_variants(list(_strip_packaging(got)))
    for exp in _alias_variants(list(_strip_packaging(expected))):
        for variant in got_variants:
            if variant == exp or _contains(variant, exp) or _subsequence(variant, exp):
                return True
    return False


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
