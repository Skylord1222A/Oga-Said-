"""SQLite storage for the Oga Said core.

Every lookup is scoped by project id. Approval-link and session tokens are
random and only their SHA-256 hash is stored; the plain token is returned to
the caller once and never persisted.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import secrets
import sqlite3

SESSION_TTL_HOURS = 12
LINK_TTL_HOURS = 72
RECEIPT_TTL_HOURS = 72

LINK_DECISIONS = ("approved", "rejected")

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    company_name TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS boq_lines (
    project_id TEXT NOT NULL REFERENCES projects(id),
    line_no INTEGER NOT NULL,
    description TEXT NOT NULL,
    unit TEXT NOT NULL,
    qty TEXT NOT NULL,
    rate_kobo INTEGER NOT NULL,
    amount_kobo INTEGER NOT NULL,
    PRIMARY KEY (project_id, line_no)
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id TEXT NOT NULL REFERENCES projects(id),
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    audio_name TEXT NOT NULL,
    audio_path TEXT NOT NULL,
    transcript TEXT NOT NULL,
    extraction_json TEXT NOT NULL,
    keyword_json TEXT NOT NULL,
    search_engine TEXT NOT NULL DEFAULT 'keyword',
    search_fallback TEXT,
    decision TEXT NOT NULL,
    reason TEXT NOT NULL,
    notes_json TEXT NOT NULL,
    matched_line_no INTEGER,
    matched_description TEXT,
    billable_qty TEXT,
    unit_rate_kobo INTEGER,
    fee_kobo INTEGER NOT NULL DEFAULT 0,
    amount_kobo INTEGER,
    sendable INTEGER NOT NULL DEFAULT 0,
    audio_share INTEGER NOT NULL DEFAULT 0,
    evidence_status TEXT NOT NULL DEFAULT 'none',
    evidence_error TEXT,
    evidence_file_id TEXT,
    evidence_name TEXT,
    audio_fingerprint TEXT,
    idempotency_key TEXT,
    duplicate_override INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS approval_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL REFERENCES requests(id),
    project_id TEXT NOT NULL REFERENCES projects(id),
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    decision TEXT,
    decided_at TEXT,
    client_name TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    csrf_hash TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_requests_project ON requests(project_id, id);
CREATE INDEX IF NOT EXISTS idx_links_request ON approval_links(project_id, request_id, id);
"""


class StoreError(Exception):
    """Generic storage error."""


class ConflictError(StoreError):
    """The operation is not allowed in the current state."""


class NotFoundError(StoreError):
    """The row does not exist (in this project)."""


class LinkError(StoreError):
    """Base for approval-link problems."""

    def __init__(self, message, link=None):
        super().__init__(message)
        self.link = link or {}


class LinkNotFound(LinkError):
    pass


class LinkExpired(LinkError):
    pass


class LinkUsed(LinkError):
    pass


class LinkStale(LinkError):
    """The request was re-priced while the client was looking at the link.

    The request went back to draft (not approved), every open link for it was
    cancelled and nothing was charged; fresh holds the recomputed decision.
    """

    def __init__(self, message, link=None, fresh=None):
        super().__init__(message, link)
        self.fresh = fresh or {}


class QuoteChangedError(ConflictError):
    """Recomputing against approved extras changed the amount (or category).

    old_amount_kobo / new_amount_kobo are integer kobo or None; fresh is the
    recomputed decision that was written onto the request. Nothing was sent.
    """

    def __init__(self, message, old_amount_kobo=None, new_amount_kobo=None, fresh=None):
        super().__init__(message)
        self.old_amount_kobo = old_amount_kobo
        self.new_amount_kobo = new_amount_kobo
        self.fresh = fresh or {}


class DuplicateAudioError(StoreError):
    """The same audio fingerprint was already uploaded to this project."""

    def __init__(self, message="this voice note is already in this project", existing_request_id=None):
        super().__init__(message)
        self.existing_request_id = existing_request_id


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def parse_iso(text: str) -> datetime:
    return datetime.fromisoformat(text)


def hash_token(token: str) -> str:
    return hashlib.sha256(str(token).encode("utf-8")).hexdigest()


def connect(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=15, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    return conn


def init_db(db_path) -> None:
    conn = connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nCOMMIT;")
        _ensure_columns(conn)
        _ensure_indexes(conn)
    finally:
        conn.close()


def _ensure_columns(conn) -> None:
    """Add columns introduced after the first live database."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(requests)").fetchall()}
    if "search_engine" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN search_engine TEXT NOT NULL DEFAULT 'keyword'")
    if "search_fallback" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN search_fallback TEXT")
    if "fee_kobo" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN fee_kobo INTEGER NOT NULL DEFAULT 0")
    if "audio_share" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN audio_share INTEGER NOT NULL DEFAULT 0")
    if "audio_fingerprint" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN audio_fingerprint TEXT")
    if "idempotency_key" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN idempotency_key TEXT")
    if "duplicate_override" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN duplicate_override INTEGER NOT NULL DEFAULT 0")
    project_columns = {row[1] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
    if "company_name" not in project_columns:
        conn.execute("ALTER TABLE projects ADD COLUMN company_name TEXT NOT NULL DEFAULT ''")
    link_columns = {row[1] for row in conn.execute("PRAGMA table_info(approval_links)").fetchall()}
    if "client_name" not in link_columns:
        conn.execute("ALTER TABLE approval_links ADD COLUMN client_name TEXT")
    session_columns = {row[1] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
    if "csrf_hash" not in session_columns:
        conn.execute("ALTER TABLE sessions ADD COLUMN csrf_hash TEXT NOT NULL DEFAULT ''")


def _ensure_indexes(conn) -> None:
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_requests_idem"
        " ON requests(project_id, idempotency_key) WHERE idempotency_key IS NOT NULL"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_requests_audio_fp"
        " ON requests(project_id, audio_fingerprint)"
    )


@contextmanager
def transaction(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


# projects ----------------------------------------------------------------

def _clean_company_name(company_name) -> str:
    clean = " ".join(str(company_name or "").split())
    if len(clean) > 100:
        raise StoreError("company name must be 100 characters or fewer")
    return clean


def create_project(conn, name, now, company_name="") -> str:
    name = " ".join(str(name).split())
    if not name or len(name) > 80:
        raise StoreError("project name must be 1-80 characters")
    clean_company = _clean_company_name(company_name)
    pid = secrets.token_hex(6)
    with transaction(conn):
        conn.execute(
            "INSERT INTO projects (id, name, company_name, created_at) VALUES (?,?,?,?)",
            (pid, name, clean_company, iso(now)),
        )
    return pid


def set_company_name(conn, project_id, company_name) -> None:
    clean = _clean_company_name(company_name)
    with transaction(conn):
        cursor = conn.execute("UPDATE projects SET company_name=? WHERE id=?", (clean, project_id))
        if cursor.rowcount != 1:
            raise NotFoundError("project not found")


def list_projects(conn) -> list[dict]:
    return [dict(row) for row in conn.execute("SELECT * FROM projects ORDER BY created_at, id")]


def get_project(conn, project_id):
    row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    return dict(row) if row else None


# BOQ ---------------------------------------------------------------------

def count_boq(conn, project_id) -> int:
    return conn.execute("SELECT COUNT(*) FROM boq_lines WHERE project_id=?", (project_id,)).fetchone()[0]


def import_boq(conn, project_id, lines) -> None:
    with transaction(conn):
        existing = conn.execute("SELECT COUNT(*) FROM boq_lines WHERE project_id=?", (project_id,)).fetchone()[0]
        if existing:
            raise ConflictError("this project already has a BOQ; import refused")
        for line in lines:
            conn.execute(
                "INSERT INTO boq_lines (project_id, line_no, description, unit, qty, rate_kobo, amount_kobo)"
                " VALUES (?,?,?,?,?,?,?)",
                (
                    project_id,
                    line["line_no"],
                    line["description"],
                    line["unit"],
                    line["qty_text"],
                    line["rate_kobo"],
                    line["amount_kobo"],
                ),
            )


def project_totals(conn, project_id) -> dict:
    """Original BOQ + approved extras = New Contract Sum (integer kobo)."""
    original = conn.execute(
        "SELECT COALESCE(SUM(amount_kobo), 0) FROM boq_lines WHERE project_id=?", (project_id,)
    ).fetchone()[0]
    approved = conn.execute(
        "SELECT COALESCE(SUM(amount_kobo), 0) FROM requests"
        " WHERE project_id=? AND status='approved' AND amount_kobo IS NOT NULL",
        (project_id,),
    ).fetchone()[0]
    original = int(original or 0)
    approved = int(approved or 0)
    return {
        "original_kobo": original,
        "approved_extras_kobo": approved,
        "new_contract_kobo": original + approved,
    }


def approved_extras_by_line(conn, project_id) -> dict:
    """Quantities already approved as MORE_OF_ITEM extras per BOQ line.

    A later "make it 10 total" is measured against BOQ qty + these quantities,
    so a total never re-bills what the client already approved.
    """
    rows = conn.execute(
        "SELECT matched_line_no, billable_qty FROM requests"
        " WHERE project_id=? AND status='approved' AND decision='MORE_OF_ITEM'"
        " AND matched_line_no IS NOT NULL AND billable_qty IS NOT NULL",
        (project_id,),
    ).fetchall()
    totals: dict[int, Decimal] = {}
    for row in rows:
        try:
            qty = Decimal(str(row["billable_qty"]))
        except Exception:
            continue
        if qty <= 0:
            continue
        line_no = int(row["matched_line_no"])
        totals[line_no] = totals.get(line_no, Decimal("0")) + qty
    return totals


def list_boq(conn, project_id) -> list[dict]:
    rows = conn.execute(
        "SELECT line_no, description, unit, qty, rate_kobo, amount_kobo FROM boq_lines WHERE project_id=? ORDER BY line_no",
        (project_id,),
    ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["qty_text"] = item["qty"]
        item["qty"] = Decimal(item["qty_text"])
        out.append(item)
    return out


# requests ----------------------------------------------------------------

def find_request_by_idempotency_key(conn, project_id, idempotency_key):
    key = (idempotency_key or "").strip()
    if not key:
        return None
    row = conn.execute(
        "SELECT * FROM requests WHERE project_id=? AND idempotency_key=? ORDER BY id LIMIT 1",
        (project_id, key),
    ).fetchone()
    return dict(row) if row else None


def find_request_by_audio_fingerprint(conn, project_id, audio_fingerprint):
    if not audio_fingerprint:
        return None
    row = conn.execute(
        "SELECT * FROM requests WHERE project_id=? AND audio_fingerprint=? ORDER BY id LIMIT 1",
        (project_id, audio_fingerprint),
    ).fetchone()
    return dict(row) if row else None


def create_request(conn, project_id, *, audio_name, audio_path, transcript, extraction,
                   keyword_matches, decision, now, search_engine="keyword", search_fallback=None,
                   audio_fingerprint=None, idempotency_key=None, duplicate_override=False) -> int:
    key = (idempotency_key or "").strip() or None
    with transaction(conn):
        if key:
            existing = conn.execute(
                "SELECT id FROM requests WHERE project_id=? AND idempotency_key=? ORDER BY id LIMIT 1",
                (project_id, key),
            ).fetchone()
            if existing:
                return existing["id"]
        if audio_fingerprint and not duplicate_override:
            duplicate = conn.execute(
                "SELECT id FROM requests WHERE project_id=? AND audio_fingerprint=? ORDER BY id LIMIT 1",
                (project_id, audio_fingerprint),
            ).fetchone()
            if duplicate:
                raise DuplicateAudioError(existing_request_id=duplicate["id"])
        cursor = conn.execute(
            "INSERT INTO requests (project_id, created_at, status, audio_name, audio_path, transcript,"
            " extraction_json, keyword_json, search_engine, search_fallback, decision, reason, notes_json,"
            " matched_line_no, matched_description, billable_qty, unit_rate_kobo, amount_kobo, sendable,"
            " audio_fingerprint, idempotency_key, duplicate_override)"
            " VALUES (?,?, 'draft', ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                project_id,
                iso(now),
                audio_name,
                audio_path,
                transcript,
                json.dumps(extraction, ensure_ascii=False),
                json.dumps(keyword_matches, ensure_ascii=False),
                search_engine,
                search_fallback,
                decision["decision"],
                decision["reason"],
                json.dumps(decision.get("notes") or [], ensure_ascii=False),
                decision.get("matched_line_no"),
                decision.get("matched_description"),
                decision.get("billable_qty"),
                decision.get("unit_rate_kobo"),
                decision.get("amount_kobo"),
                1 if decision.get("sendable") else 0,
                audio_fingerprint,
                key,
                1 if duplicate_override else 0,
            ),
        )
        return cursor.lastrowid


def get_request(conn, project_id, request_id):
    row = conn.execute(
        "SELECT * FROM requests WHERE id=? AND project_id=?", (request_id, project_id)
    ).fetchone()
    return dict(row) if row else None


def list_requests(conn, project_id) -> list[dict]:
    rows = conn.execute("SELECT * FROM requests WHERE project_id=? ORDER BY id DESC", (project_id,))
    return [dict(row) for row in rows]


# builder summaries ---------------------------------------------------------

def list_pending_approvals(conn, project_id, now) -> list[dict]:
    """Sent requests still waiting for the client, oldest first.

    The latest link row is the one that counts: an unused link whose
    expires_at is still in the future is waiting; anything else (expired, or
    none at all) is reported as an expired link so the builder resends.
    """
    rows = conn.execute(
        "SELECT r.id AS request_id, r.project_id, r.created_at, r.decision, r.reason,"
        " r.amount_kobo, r.billable_qty, r.matched_line_no, r.matched_description,"
        " r.extraction_json, r.audio_share,"
        " (SELECT l.expires_at FROM approval_links l"
        "   WHERE l.project_id=r.project_id AND l.request_id=r.id"
        "   ORDER BY l.id DESC LIMIT 1) AS link_expires_at,"
        " (SELECT l.created_at FROM approval_links l"
        "   WHERE l.project_id=r.project_id AND l.request_id=r.id"
        "   ORDER BY l.id DESC LIMIT 1) AS link_created_at"
        " FROM requests r"
        " WHERE r.project_id=? AND r.status='sent'"
        " ORDER BY r.id",
        (project_id,),
    ).fetchall()
    pending = []
    for row in rows:
        item = dict(row)
        expires = item.get("link_expires_at")
        try:
            expired = (not expires) or parse_iso(expires) <= now
        except (TypeError, ValueError):
            expired = True
        item["link_expired"] = expired
        item["is_total"] = _is_total_request(item)
        pending.append(item)
    return pending


def list_evidence(conn, *, project_id="", client="", date_from="", date_to="") -> list[dict]:
    """Decided requests with the evidence record saved when the upload ran.

    Filters combine with AND: project_id exact; client is a case-insensitive
    literal substring of the client name recorded with the decision; date_from
    and date_to are inclusive UTC dates (YYYY-MM-DD) on the decision time.
    Nothing is fetched from Box here: the rows come from the local SQLite
    record written at upload time (Box file name/id and status).
    """
    sql = [
        "SELECT r.id AS request_id, r.project_id, p.name AS project_name, p.company_name,"
        " r.status, r.decision AS request_decision, r.reason, r.amount_kobo,"
        " r.matched_line_no, r.matched_description, r.billable_qty, r.extraction_json,"
        " r.evidence_status, r.evidence_file_id, r.evidence_name, r.evidence_error,"
        " l.id AS link_id, l.client_name, l.decided_at, l.decision AS link_decision"
        " FROM requests r"
        " JOIN projects p ON p.id = r.project_id"
        " JOIN approval_links l ON l.id = ("
        "   SELECT l2.id FROM approval_links l2"
        "   WHERE l2.project_id = r.project_id AND l2.request_id = r.id AND l2.used_at IS NOT NULL"
        "   ORDER BY l2.id DESC LIMIT 1)"
        " WHERE r.status IN ('approved', 'rejected')"
    ]
    params = []
    if project_id:
        sql.append(" AND r.project_id = ?")
        params.append(project_id)
    if date_from:
        sql.append(" AND substr(l.decided_at, 1, 10) >= ?")
        params.append(date_from)
    if date_to:
        sql.append(" AND substr(l.decided_at, 1, 10) <= ?")
        params.append(date_to)
    sql.append(" ORDER BY l.decided_at DESC, l.id DESC")
    rows = [dict(row) for row in conn.execute("".join(sql), params).fetchall()]
    if client:
        needle = str(client).casefold()
        rows = [row for row in rows if needle in str(row.get("client_name") or "").casefold()]
    return rows


def set_new_item_price(conn, project_id, request_id, unit_rate_kobo, amount_kobo, fee_kobo=0) -> None:
    with transaction(conn):
        cursor = conn.execute(
            "UPDATE requests SET unit_rate_kobo=?, fee_kobo=?, amount_kobo=?, sendable=1"
            " WHERE id=? AND project_id=? AND status='draft' AND decision='NEW_ITEM'",
            (unit_rate_kobo, fee_kobo, amount_kobo, request_id, project_id),
        )
        if cursor.rowcount != 1:
            raise ConflictError("a unit rate can only be set on a draft NEW_ITEM request")


def update_draft_decision(conn, project_id, request_id, *, extraction, decision, transcript=None) -> None:
    """Builder edit of a draft: store the edited extraction (and transcript if
    given) and the fresh decision (MORE_OF_ITEM is priced from the BOQ again;
    NEW_ITEM/UNSURE have no price and need a custom rate). The request stays a
    draft and is never sent from here."""
    with transaction(conn):
        if transcript is None:
            cursor = conn.execute(
                "UPDATE requests SET extraction_json=?, decision=?, reason=?, notes_json=?,"
                " matched_line_no=?, matched_description=?, billable_qty=?, unit_rate_kobo=?,"
                " fee_kobo=0, amount_kobo=?, sendable=?"
                " WHERE id=? AND project_id=? AND status='draft'",
                (
                    json.dumps(extraction, ensure_ascii=False),
                    decision["decision"],
                    decision["reason"],
                    json.dumps(decision.get("notes") or [], ensure_ascii=False),
                    decision.get("matched_line_no"),
                    decision.get("matched_description"),
                    decision.get("billable_qty"),
                    decision.get("unit_rate_kobo"),
                    decision.get("amount_kobo"),
                    1 if decision.get("sendable") else 0,
                    request_id,
                    project_id,
                ),
            )
        else:
            cursor = conn.execute(
                "UPDATE requests SET extraction_json=?, transcript=?, decision=?, reason=?, notes_json=?,"
                " matched_line_no=?, matched_description=?, billable_qty=?, unit_rate_kobo=?,"
                " fee_kobo=0, amount_kobo=?, sendable=?"
                " WHERE id=? AND project_id=? AND status='draft'",
                (
                    json.dumps(extraction, ensure_ascii=False),
                    transcript,
                    decision["decision"],
                    decision["reason"],
                    json.dumps(decision.get("notes") or [], ensure_ascii=False),
                    decision.get("matched_line_no"),
                    decision.get("matched_description"),
                    decision.get("billable_qty"),
                    decision.get("unit_rate_kobo"),
                    decision.get("amount_kobo"),
                    1 if decision.get("sendable") else 0,
                    request_id,
                    project_id,
                ),
            )
        if cursor.rowcount != 1:
            raise ConflictError("only draft requests can be edited")


# sessions ----------------------------------------------------------------

def create_session_with_csrf(conn, now, ttl_hours=SESSION_TTL_HOURS):
    """Create a builder session. Returns (session_token, csrf_token); only
    their hashes are stored."""
    token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    with transaction(conn):
        conn.execute(
            "INSERT INTO sessions (token_hash, created_at, expires_at, csrf_hash) VALUES (?,?,?,?)",
            (hash_token(token), iso(now), iso(now + timedelta(hours=ttl_hours)), hash_token(csrf_token)),
        )
    return token, csrf_token


def create_session(conn, now, ttl_hours=SESSION_TTL_HOURS) -> str:
    token, _csrf_token = create_session_with_csrf(conn, now, ttl_hours)
    return token


def session_csrf_valid(conn, token, candidate) -> bool:
    """True when candidate matches the CSRF token bound to this session."""
    if not token or not candidate:
        return False
    row = conn.execute(
        "SELECT csrf_hash FROM sessions WHERE token_hash=?", (hash_token(token),)
    ).fetchone()
    if row is None or not row["csrf_hash"]:
        return False
    return hmac.compare_digest(str(row["csrf_hash"]), hash_token(candidate))


def rotate_csrf(conn, token, now) -> str:
    """Bind a fresh CSRF token to an active session; returns the plain token."""
    csrf_token = secrets.token_urlsafe(32)
    with transaction(conn):
        cursor = conn.execute(
            "UPDATE sessions SET csrf_hash=? WHERE token_hash=? AND expires_at > ?",
            (hash_token(csrf_token), hash_token(token), iso(now)),
        )
        if cursor.rowcount != 1:
            raise NotFoundError("session not found")
    return csrf_token


def session_valid(conn, token, now) -> bool:
    if not token:
        return False
    row = conn.execute("SELECT expires_at FROM sessions WHERE token_hash=?", (hash_token(token),)).fetchone()
    if row is None:
        return False
    return now < parse_iso(row["expires_at"])


def touch_session(conn, token, now, ttl_hours=SESSION_TTL_HOURS) -> None:
    """Slide an active session forward from now (12 h idle timeout)."""
    with transaction(conn):
        conn.execute(
            "UPDATE sessions SET expires_at=? WHERE token_hash=?",
            (iso(now + timedelta(hours=ttl_hours)), hash_token(token)),
        )


def delete_session(conn, token) -> None:
    if not token:
        return
    with transaction(conn):
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (hash_token(token),))


# approval links ----------------------------------------------------------

_LINK_SELECT_COLUMNS = """
SELECT l.id AS link_id, l.request_id, l.project_id, l.token_hash,
       l.created_at AS link_created_at, l.expires_at AS link_expires_at,
       l.used_at, l.decision AS link_decision, l.decided_at, l.client_name,
       r.status AS request_status, r.decision AS request_decision, r.reason,
       r.amount_kobo, r.unit_rate_kobo, r.fee_kobo, r.billable_qty, r.matched_line_no,
       r.matched_description, r.transcript, r.extraction_json, r.audio_share,
       r.created_at AS request_created_at, r.audio_name, r.audio_path,
       r.evidence_status, r.evidence_file_id, r.evidence_name, r.evidence_error,
       p.name AS project_name, p.company_name AS company_name
FROM approval_links l
JOIN requests r ON r.id = l.request_id
JOIN projects p ON p.id = l.project_id
"""
_LINK_SELECT = _LINK_SELECT_COLUMNS + "WHERE l.token_hash = ? AND l.project_id = r.project_id\n"


# re-check against approved extras -----------------------------------------

def _request_extraction(req) -> dict:
    try:
        extraction = json.loads(req.get("extraction_json") or "{}")
    except (ValueError, TypeError):
        extraction = {}
    return extraction if isinstance(extraction, dict) else {}


def _is_total_request(req) -> bool:
    return str(_request_extraction(req).get("quantity_type") or "").strip().lower() == "total"


def _same_qty(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except Exception:
        return str(a).strip() == str(b).strip()


def _quote_changed(req, fresh) -> bool:
    """True when the stored quote no longer matches the recomputed decision.

    req is a requests row or a link row (request_decision / request_id). A
    NEW_ITEM keeps the builder's own price, so only a category change counts.
    """
    stored_decision = req.get("request_decision") or req.get("decision")
    if fresh.get("decision") != stored_decision:
        return True
    if stored_decision == "NEW_ITEM":
        return False
    stored_line = req.get("matched_line_no")
    fresh_line = fresh.get("matched_line_no")
    if stored_line is None or fresh_line is None:
        if stored_line is not None or fresh_line is not None:
            return True
    elif int(stored_line) != int(fresh_line):
        return True
    if not _same_qty(req.get("billable_qty"), fresh.get("billable_qty")):
        return True
    return req.get("amount_kobo") != fresh.get("amount_kobo")


def _apply_fresh_decision(conn, project_id, request_id, fresh, *, from_statuses=("draft",), to_draft=False) -> bool:
    fields = (
        "decision=?, reason=?, notes_json=?, matched_line_no=?, matched_description=?,"
        " billable_qty=?, unit_rate_kobo=?, fee_kobo=?, amount_kobo=?, sendable=?"
    )
    params = [
        fresh.get("decision"),
        fresh.get("reason"),
        json.dumps(fresh.get("notes") or [], ensure_ascii=False),
        fresh.get("matched_line_no"),
        fresh.get("matched_description"),
        fresh.get("billable_qty"),
        fresh.get("unit_rate_kobo"),
        fresh.get("fee_kobo") or 0,
        fresh.get("amount_kobo"),
        1 if fresh.get("sendable") else 0,
    ]
    if to_draft:
        fields = "status='draft', " + fields
    marks = ",".join("?" for _ in from_statuses)
    cursor = conn.execute(
        "UPDATE requests SET %s WHERE id=? AND project_id=? AND status IN (%s)" % (fields, marks),
        params + [request_id, project_id] + list(from_statuses),
    )
    return cursor.rowcount == 1


def _cancel_open_links(conn, project_id, request_id, now) -> None:
    conn.execute(
        "UPDATE approval_links SET expires_at=? WHERE project_id=? AND request_id=?"
        " AND used_at IS NULL AND expires_at > ?",
        (iso(now), project_id, request_id, iso(now)),
    )


def _pending_total_request_id(conn, project_id, line_no, exclude_request_id, now):
    """Another sent total-quantity request still waiting on the same BOQ line."""
    if line_no is None:
        return None
    rows = conn.execute(
        "SELECT r.id, r.extraction_json FROM requests r"
        " WHERE r.project_id=? AND r.id<>? AND r.status='sent' AND r.matched_line_no=?"
        " AND EXISTS (SELECT 1 FROM approval_links l WHERE l.project_id=r.project_id"
        "             AND l.request_id=r.id AND l.used_at IS NULL AND l.expires_at > ?)"
        " ORDER BY r.id",
        (project_id, exclude_request_id, line_no, iso(now)),
    ).fetchall()
    for row in rows:
        if _is_total_request({"extraction_json": row["extraction_json"]}):
            return row["id"]
    return None


def _pending_total_message(other_id, line_no) -> str:
    return (
        "request #%d is already waiting for the client's decision on BOQ line %s; "
        "only one total-quantity request per BOQ line can be waiting at a time" % (other_id, line_no)
    )


def send_request(conn, project_id, request_id, now, recompute=None, share_audio=False) -> dict:
    """Create a single-use approval link for a sendable draft request.

    recompute(conn, req_dict) -> fresh rules.decide() result is called inside
    the same IMMEDIATE transaction. If the fresh quote changed (category,
    line, quantity or amount) the draft is refreshed to the fresh quote and
    QuoteChangedError is raised: nothing is sent, nothing is charged. A
    total-quantity request is refused while another total request on the same
    BOQ line is still waiting for the client (one pending total per line).
    """
    token = secrets.token_urlsafe(32)
    expires = now + timedelta(hours=LINK_TTL_HOURS)
    stale = None
    refusal = None
    result = None
    with transaction(conn):
        req = conn.execute(
            "SELECT * FROM requests WHERE id=? AND project_id=?", (request_id, project_id)
        ).fetchone()
        if req is None:
            raise NotFoundError("request not found")
        if req["status"] != "draft":
            raise ConflictError("request is already %s, not draft" % req["status"])
        if (req["decision"] not in ("MORE_OF_ITEM", "NEW_ITEM") or req["amount_kobo"] is None
                or not req["sendable"]):
            raise ConflictError("request is not sendable (%s): %s" % (req["decision"], req["reason"]))
        req_data = dict(req)
        if recompute is not None:
            fresh = recompute(conn, req_data)
            if _quote_changed(req_data, fresh):
                _apply_fresh_decision(conn, project_id, request_id, fresh)
                stale = (req_data["amount_kobo"], fresh)
        if stale is None and _is_total_request(req_data):
            other = _pending_total_request_id(conn, project_id, req_data["matched_line_no"], request_id, now)
            if other is not None:
                refusal = _pending_total_message(other, req_data["matched_line_no"])
        if stale is None and refusal is None:
            cursor = conn.execute(
                "UPDATE requests SET status='sent', audio_share=? WHERE id=? AND project_id=? AND status='draft'",
                (1 if share_audio else 0, request_id, project_id),
            )
            if cursor.rowcount != 1:
                raise ConflictError("request changed state; send refused")
            link_cursor = conn.execute(
                "INSERT INTO approval_links (request_id, project_id, token_hash, created_at, expires_at)"
                " VALUES (?,?,?,?,?)",
                (request_id, project_id, hash_token(token), iso(now), iso(expires)),
            )
            result = {"token": token, "link_id": link_cursor.lastrowid, "created_at": iso(now), "expires_at": iso(expires)}
    if stale is not None:
        raise QuoteChangedError(
            "the price changed against the approved extras (%s -> %s kobo); the draft was updated and nothing was sent"
            % (stale[0], stale[1].get("amount_kobo")),
            old_amount_kobo=stale[0],
            new_amount_kobo=stale[1].get("amount_kobo"),
            fresh=stale[1],
        )
    if refusal is not None:
        raise ConflictError(refusal)
    return result


def get_link(conn, token):
    if not token:
        return None
    row = conn.execute(_LINK_SELECT, (hash_token(token),)).fetchone()
    return dict(row) if row else None


def claim_link(conn, token, decision, now, client_name="", recompute=None) -> dict:
    """Atomically record the client's decision on a single-use link.

    Raises LinkNotFound / LinkExpired / LinkUsed (with only the facts needed
    for the error page). Expired and used links change nothing.

    For an approval, recompute(conn, req_dict) -> fresh rules.decide() result
    is called inside the same IMMEDIATE transaction. If the amount changed
    against approved extras the request is NOT approved (nothing is charged):
    it goes back to draft with the fresh quote, its open links are cancelled
    and LinkStale is raised. A rejection never re-prices.
    """
    if decision not in LINK_DECISIONS:
        raise StoreError("decision must be approved or rejected")
    if not token:
        raise LinkNotFound("invalid link")
    clean_name = " ".join(str(client_name or "").split())
    if not clean_name or len(clean_name) > 100:
        raise StoreError("client name must be 1-100 characters")
    token_hash = hash_token(token)
    link = None
    stale_fresh = None
    conn.execute("BEGIN IMMEDIATE")
    try:
        row = conn.execute(_LINK_SELECT, (token_hash,)).fetchone()
        if row is None:
            raise LinkNotFound("invalid link")
        link = dict(row)
        if link["used_at"] is not None:
            raise LinkUsed("already used", link)
        if now >= parse_iso(link["link_expires_at"]):
            raise LinkExpired("expired", link)
        if link["request_status"] != "sent":
            raise LinkUsed("already decided", link)
        if decision == "approved" and recompute is not None:
            req_data = {
                "id": link["request_id"],
                "project_id": link["project_id"],
                "extraction_json": link["extraction_json"],
                "transcript": link["transcript"],
                "matched_line_no": link["matched_line_no"],
                "request_decision": link["request_decision"],
                "billable_qty": link["billable_qty"],
                "amount_kobo": link["amount_kobo"],
            }
            fresh = recompute(conn, req_data)
            if _quote_changed(req_data, fresh):
                _cancel_open_links(conn, link["project_id"], link["request_id"], now)
                _apply_fresh_decision(
                    conn, link["project_id"], link["request_id"], fresh,
                    from_statuses=("sent",), to_draft=True,
                )
                stale_fresh = fresh
        if stale_fresh is None:
            cursor = conn.execute(
                "UPDATE approval_links SET used_at=?, decision=?, decided_at=?, client_name=?"
                " WHERE id=? AND used_at IS NULL",
                (iso(now), decision, iso(now), clean_name, link["link_id"]),
            )
            if cursor.rowcount != 1:
                raise LinkUsed("already used", link)
            conn.execute(
                "UPDATE requests SET status=? WHERE id=? AND project_id=?",
                (decision, link["request_id"], link["project_id"]),
            )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    if stale_fresh is not None:
        raise LinkStale("price changed", link, fresh=stale_fresh)
    link["used_at"] = iso(now)
    link["link_decision"] = decision
    link["decided_at"] = iso(now)
    link["client_name"] = clean_name
    link["request_status"] = decision
    link["request_decision"] = decision
    return link


def resend_link(conn, project_id, request_id, now, recompute=None) -> dict:
    """Issue a fresh single-use approval link for a still-undecided sent
    request. Older unused links stop working immediately (their expires_at is
    set to now); the recorded decision timestamp stays the new link's.

    With recompute, the quote is re-checked inside the same transaction: if it
    changed, the request goes back to draft with the fresh quote, every open
    link is cancelled and QuoteChangedError is raised (no new link).
    """
    token = secrets.token_urlsafe(32)
    expires = now + timedelta(hours=LINK_TTL_HOURS)
    stale = None
    refusal = None
    result = None
    with transaction(conn):
        req = conn.execute(
            "SELECT * FROM requests WHERE id=? AND project_id=?", (request_id, project_id)
        ).fetchone()
        if req is None:
            raise NotFoundError("request not found")
        if req["status"] != "sent":
            raise ConflictError(
                "only a sent request waiting for the client can get a new link; this one is %s"
                % req["status"]
            )
        req_data = dict(req)
        if recompute is not None:
            fresh = recompute(conn, req_data)
            if _quote_changed(req_data, fresh):
                _cancel_open_links(conn, project_id, request_id, now)
                _apply_fresh_decision(
                    conn, project_id, request_id, fresh, from_statuses=("sent",), to_draft=True
                )
                stale = (req_data["amount_kobo"], fresh)
        if stale is None and _is_total_request(req_data):
            other = _pending_total_request_id(conn, project_id, req_data["matched_line_no"], request_id, now)
            if other is not None:
                refusal = _pending_total_message(other, req_data["matched_line_no"])
        if stale is None and refusal is None:
            _cancel_open_links(conn, project_id, request_id, now)
            link_cursor = conn.execute(
                "INSERT INTO approval_links (request_id, project_id, token_hash, created_at, expires_at)"
                " VALUES (?,?,?,?,?)",
                (request_id, project_id, hash_token(token), iso(now), iso(expires)),
            )
            result = {"token": token, "link_id": link_cursor.lastrowid, "created_at": iso(now), "expires_at": iso(expires)}
    if stale is not None:
        raise QuoteChangedError(
            "the price changed against the approved extras (%s -> %s kobo); the request went back to draft, its links were cancelled and no new link was made"
            % (stale[0], stale[1].get("amount_kobo")),
            old_amount_kobo=stale[0],
            new_amount_kobo=stale[1].get("amount_kobo"),
            fresh=stale[1],
        )
    if refusal is not None:
        raise ConflictError(refusal)
    return result


def latest_link_for_request(conn, project_id, request_id):
    row = conn.execute(
        "SELECT * FROM approval_links WHERE project_id=? AND request_id=? ORDER BY id DESC LIMIT 1",
        (project_id, request_id),
    ).fetchone()
    return dict(row) if row else None


def latest_used_link(conn, project_id, request_id):
    """The decided link row (with full request/project fields) for a request."""
    row = conn.execute(
        _LINK_SELECT_COLUMNS
        + "WHERE l.project_id = ? AND l.request_id = ? AND l.used_at IS NOT NULL"
        + " ORDER BY l.id DESC LIMIT 1\n",
        (project_id, request_id),
    ).fetchone()
    return dict(row) if row else None


def record_evidence(conn, request_id, status, file_id=None, name=None, error=None) -> None:
    with transaction(conn):
        conn.execute(
            "UPDATE requests SET evidence_status=?, evidence_file_id=?, evidence_name=?, evidence_error=? WHERE id=?",
            (status, file_id, name, error, request_id),
        )
