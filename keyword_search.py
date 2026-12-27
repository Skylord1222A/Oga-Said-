"""Deterministic keyword search over a project's BOQ lines (no Pinecone yet).

Returns up to 3 closest lines by shared tokens. Text is treated as data only.
"""
from __future__ import annotations

import compare

TOP_K = 3

STOPWORDS = frozenset("""
a an the and or but of for to in on at by with from as is are was were be been being
we i you he she it they them us our your his her their its this that these those
need needs needed add adds added more extra total order ordered get got please
will would can could should shall may might must have has had do does did not no
yes ok okay just now there here so then than up out about into over after before
say says said call back hello hi hey
""".split())


def tokenize(text) -> list[str]:
    if not text:
        return []
    return [token for token in compare.normalize_text(str(text)) if token not in STOPWORDS]


def search_boq(query_text, boq_lines, limit=TOP_K) -> list[dict]:
    """Rank BOQ lines by how many query tokens their description shares.

    Ties break by lower line_no. Lines with no shared token are omitted.
    """
    query_tokens = set(tokenize(query_text))
    if not query_tokens:
        return []
    ranked = []
    for line in boq_lines:
        shared = query_tokens & set(tokenize(line["description"]))
        if not shared:
            continue
        ranked.append({
            "line_no": line["line_no"],
            "description": line["description"],
            "unit": line["unit"],
            "qty_text": line.get("qty_text", ""),
            "rate_kobo": line["rate_kobo"],
            "amount_kobo": line["amount_kobo"],
            "score": len(shared),
            "matched_terms": sorted(shared),
        })
    ranked.sort(key=lambda item: (-item["score"], item["line_no"]))
    return ranked[:limit]
