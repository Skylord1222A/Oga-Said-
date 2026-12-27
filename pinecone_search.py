"""Pinecone BOQ search: BM25 full-text search over a project's BOQ lines.

Each BOQ line is stored as a Pinecone document in the `oga-said-boq` document
index (one `text` string field with full-text search) and ranked with a
`text` score_by clause through the 2026-10 Documents API. Description text
is treated as data only.

Project-scoped documents use `_id` = "<project_id>:<line_no>" and carry a
`project_id` metadata field; project searches always filter on that field and
only accept results whose id belongs to the requested project.
"""
from __future__ import annotations

import re

import gateway

TOP_K = 3
TEXT_FIELD = "text"
INCLUDE_FIELDS = ("line_no", "description", "unit")
DEFAULT_SEARCH_TIMEOUT = 5.0
DEFAULT_UPSERT_TIMEOUT = 10.0
PROJECT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _check_project_id(project_id):
    text = "" if project_id is None else str(project_id)
    if not PROJECT_ID_RE.match(text):
        raise ValueError("invalid project id for Pinecone: %r" % (project_id,))
    return text


def project_doc_id(project_id, line_no):
    return "%s:%d" % (_check_project_id(project_id), int(line_no))


def to_documents(boq_lines, project_id=None):
    """One Pinecone document per BOQ line.

    Without project_id (used by pinecone_compare.py) `_id` is the line_no as
    a string. With project_id `_id` is "<project_id>:<line_no>" and the
    document carries a `project_id` filter field.
    """
    documents = []
    if project_id is not None:
        project_id = _check_project_id(project_id)
    for line in boq_lines:
        line_no = int(line["line_no"])
        doc = {
            "_id": str(line_no) if project_id is None else project_doc_id(project_id, line_no),
            TEXT_FIELD: str(line["description"]),
            "line_no": line_no,
            "description": str(line["description"]),
            "unit": str(line.get("unit") or ""),
        }
        if project_id is not None:
            doc["project_id"] = project_id
        documents.append(doc)
    return documents


def upsert_boq(boq_lines, index=None, timeout=None):
    return gateway.pinecone_upsert_documents(to_documents(boq_lines), index=index, timeout=timeout)


def upsert_project_boq(project_id, boq_lines, index=None, timeout=DEFAULT_UPSERT_TIMEOUT):
    """Upsert one project's BOQ lines, isolated by project_id."""
    project_id = _check_project_id(project_id)
    documents = to_documents(boq_lines, project_id=project_id)
    return gateway.pinecone_upsert_documents(
        documents, index=index, timeout=DEFAULT_UPSERT_TIMEOUT if timeout is None else timeout
    )


def _match_line_no(match, project_id=None):
    value = match.get("line_no")
    if isinstance(value, (int, float)) and not isinstance(value, bool) and float(value).is_integer():
        return int(value)
    doc_id = match.get("_id")
    if isinstance(doc_id, str):
        if project_id is not None:
            prefix = str(project_id) + ":"
            if doc_id.startswith(prefix):
                doc_id = doc_id[len(prefix):]
        if doc_id.isdigit():
            return int(doc_id)
    return None


def _belongs_to_project(match, project_id):
    doc_id = match.get("_id")
    if not (isinstance(doc_id, str) and doc_id.startswith(project_id + ":")):
        return False
    owner = match.get("project_id")
    if owner is not None and str(owner) != project_id:
        return False
    return True


def search_boq(query_text, index=None, limit=TOP_K, project_id=None, timeout=None):
    """Top BOQ lines by Pinecone BM25 score, best first.

    With project_id the search body carries a project_id filter, project_id is
    included in the returned fields, and any match whose id or project_id does
    not belong to that project is dropped.
    """
    if query_text is None or not str(query_text).strip():
        return []
    project = None if project_id is None else _check_project_id(project_id)
    filter_clause = None
    include_fields = INCLUDE_FIELDS
    if project is not None:
        filter_clause = {"project_id": {"$eq": project}}
        include_fields = INCLUDE_FIELDS + ("project_id",)
    matches = gateway.pinecone_search_documents(
        str(query_text),
        index=index,
        top_k=limit,
        field=TEXT_FIELD,
        include_fields=include_fields,
        filter=filter_clause,
        timeout=DEFAULT_SEARCH_TIMEOUT if timeout is None else timeout,
    )
    results = []
    for match in matches:
        if project is not None and not _belongs_to_project(match, project):
            continue
        line_no = _match_line_no(match, project_id=project)
        score = match.get("_score")
        results.append({
            "line_no": line_no,
            "description": str(match.get("description") or ""),
            "unit": str(match.get("unit") or ""),
            "score": float(score) if isinstance(score, (int, float)) and not isinstance(score, bool) else None,
        })
        if len(results) >= limit:
            break
    return results
