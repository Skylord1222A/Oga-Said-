"""BOQ matching for the app: Pinecone first, keyword fallback.

Pinecone is tried first for every voice note. Any Pinecone problem (missing
gateway env, HTTP error, timeout, malformed response, unexpected exception)
or an empty Pinecone result falls back to the local keyword search so a
review card can always be produced. Decisions and money stay in code
(rules.decide over the project's SQLite BOQ lines); search only ranks the
closest BOQ lines shown on the review card.
"""
from __future__ import annotations

import gateway
import keyword_search
import pinecone_search

TOP_K = 3
ENGINE_PINECONE = "pinecone"
ENGINE_KEYWORD = "keyword"


def _reason_text(exc):
    text = getattr(exc, "message", None)
    if not text:
        text = str(exc) or type(exc).__name__
    text = " ".join(str(text).split())
    try:
        base = gateway.pinecone_base()
    except gateway.ConfigError:
        base = ""
    if base:
        text = text.replace(base, "${PINECONE_GW}")
    return text[:300]


def index_project_boq(project_id, boq_lines, index=None, timeout=None):
    """Best-effort upsert of a project's BOQ lines into Pinecone.

    Never raises: BOQ import must succeed even if Pinecone is unavailable.
    Returns {"indexed": bool, "upserted_count": int|None, "error": str|None}.
    """
    try:
        result = pinecone_search.upsert_project_boq(project_id, boq_lines, index=index, timeout=timeout)
        return {"indexed": True, "upserted_count": result.get("upserted_count"), "error": None}
    except Exception as exc:
        return {"indexed": False, "upserted_count": None, "error": _reason_text(exc)}


def _card_match(line, score):
    return {
        "line_no": line["line_no"],
        "description": line["description"],
        "unit": line["unit"],
        "qty_text": line.get("qty_text", ""),
        "rate_kobo": line["rate_kobo"],
        "amount_kobo": line["amount_kobo"],
        "score": score,
        "matched_terms": [],
    }


def _map_matches(raw_matches, boq_lines, limit):
    """Keep only lines that exist in this project's BOQ; money comes from SQLite."""
    by_line = {}
    for line in boq_lines:
        by_line[int(line["line_no"])] = line
    mapped = []
    seen = set()
    for match in raw_matches:
        line_no = match.get("line_no")
        if not isinstance(line_no, int) or isinstance(line_no, bool) or line_no in seen:
            continue
        line = by_line.get(line_no)
        if line is None:
            continue
        seen.add(line_no)
        mapped.append(_card_match(line, match.get("score")))
        if len(mapped) >= limit:
            break
    return mapped


def find_boq_matches(query_text, project_id, boq_lines, index=None, limit=TOP_K, timeout=None):
    """Pinecone first; on any Pinecone failure or empty result, keyword search.

    Returns {"matches": [...], "engine": "pinecone"|"keyword", "fallback_reason": str|None}.
    """
    reason = None
    try:
        raw = pinecone_search.search_boq(
            query_text,
            index=index,
            limit=limit,
            project_id=project_id,
            timeout=timeout,
        )
        matches = _map_matches(raw, boq_lines, limit)
        if matches:
            return {"matches": matches, "engine": ENGINE_PINECONE, "fallback_reason": None}
        reason = "pinecone returned no usable matches"
    except Exception as exc:
        reason = _reason_text(exc)
    matches = keyword_search.search_boq(query_text, boq_lines, limit=limit)
    return {"matches": matches, "engine": ENGINE_KEYWORD, "fallback_reason": reason}
