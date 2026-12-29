"""Oga Said core FastAPI app.

BOQ CSV import, voice note -> transcript -> extraction -> BOQ search (Pinecone
first, keyword fallback) -> code decision -> builder review card -> single-use
client approval link (72h) -> Box evidence pack.

Run (inside the Sprite):
    export OGASAID_PASSCODE='...'       # builder login, env only, never committed
    python -m uvicorn app:create_app --factory --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import html
import json
import os
from pathlib import Path
import secrets
from typing import Callable
import urllib.parse

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

import boq
import boq_search
import evidence
import gateway
import keyword_search
import receipt
import rules
import store
from money import MoneyError, format_kobo, parse_naira_to_kobo, parse_qty, qty_times_rate_kobo

PROJECT_ROOT = Path(__file__).resolve().parent
SESSION_COOKIE = "oga_session"
CSRF_COOKIE = "oga_csrf"
MAX_CSV_BYTES = boq.MAX_BOQ_CSV_BYTES
MAX_XLSX_BYTES = boq.MAX_BOQ_XLSX_BYTES
MAX_AUDIO_BYTES = 20 * 1024 * 1024
PENDING_TTL_MINUTES = 30
PENDING_KEEP_MINUTES = 60
RECORDER_JS = PROJECT_ROOT / "static" / "recorder.js"
SAMPLE_VOICE_PATH = PROJECT_ROOT / "static" / "sample-voice.wav"

CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; media-src 'self' blob:; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)

CSS = (
    "body{font-family:system-ui,Segoe UI,Arial,sans-serif;max-width:900px;margin:1.5rem auto;padding:0 1rem;line-height:1.45;color:#1b1b1b}"
    "h1{font-size:1.35rem;margin:0 0 1rem}"
    "h2{font-size:1.2rem}"
    "table{border-collapse:collapse;width:100%;margin:.4rem 0}"
    "th,td{border:1px solid #ccc;padding:.35rem .5rem;text-align:left;vertical-align:top}"
    "th{background:#f3f3f3;width:30%}"
    ".card{border:1px solid #bbb;border-radius:6px;padding:.7rem .9rem;margin:.8rem 0}"
    ".muted{color:#555}"
    ".error{color:#a40000;font-weight:600}"
    ".amount{font-weight:700;font-size:1.1rem}"
    "label{display:inline-block;margin:.35rem 0}"
    "button{margin:.25rem .3rem .25rem 0;padding:.55rem .95rem;min-height:44px;font-size:1rem;border-radius:6px;cursor:pointer}"
    "button.big{min-height:48px;padding:.7rem 1.1rem;font-size:1.05rem}"
    "button.recording{background:#a40000;color:#fff}"
    "input,select{padding:.45rem;min-height:44px;font-size:1rem;box-sizing:border-box;max-width:100%}"
    ".share{display:inline-block;background:#25D366;color:#0b3d1f;padding:.6rem 1rem;border-radius:6px;font-weight:700;text-decoration:none}"
    ".recorder{margin:.4rem 0}"
    "pre{white-space:pre-wrap;background:#f7f7f7;padding:.6rem;border:1px solid #ddd;border-radius:4px;font-size:.9rem}"
    "@media (max-width:600px){body{margin:.75rem auto;padding:0 .6rem}table{display:block;overflow-x:auto}"
    "th{width:auto}button{width:100%;margin:.3rem 0}input,select{width:100%}.share{display:block;text-align:center}}"
)


@dataclass
class CoreSettings:
    data_dir: Path
    passcode: str | None
    clock: Callable[[], datetime]
    transcribe: Callable[[Path], str]
    extract: Callable[[str], dict]
    upload_evidence: Callable[[dict, dict, Path], dict]
    index_boq: Callable[[str, list], dict]
    search_boq: Callable[[str, str, list], dict]
    login_max_failures: int = 10
    login_window_seconds: int = 900
    demo_per_ip_limit: int = 3
    demo_global_limit: int = 30
    demo_window_seconds: int = 3600
    demo_max_bytes: int = 5 * 1024 * 1024
    demo_max_request_bytes: int = 6 * 1024 * 1024
    max_request_bytes: int = 25 * 1024 * 1024


MAX_EDIT_TRANSCRIPT_CHARS = 5000


class AttemptLimiter:
    """In-memory sliding-window attempt counter (login failures, demo uploads)."""

    def __init__(self):
        self.events: dict[str, list[datetime]] = {}

    def _recent(self, key, now, window_seconds):
        cutoff = now - timedelta(seconds=window_seconds)
        items = [t for t in self.events.get(key, []) if t > cutoff]
        if items:
            self.events[key] = items
        else:
            self.events.pop(key, None)
        return items

    def blocked(self, key, now, limit, window_seconds) -> bool:
        return len(self._recent(key, now, window_seconds)) >= limit

    def record(self, key, now, window_seconds) -> None:
        items = self._recent(key, now, window_seconds)
        items.append(now)
        self.events[key] = items

    def clear(self, key) -> None:
        self.events.pop(key, None)


def client_ip(request: Request) -> str:
    # Use the right-most forwarded address: proxies append the address they
    # saw, so a client-sent prefix cannot be used to dodge rate limits.
    forwarded = [part.strip() for part in (request.headers.get("x-forwarded-for") or "").split(",") if part.strip()]
    if forwarded:
        return forwarded[-1][:64]
    return request.client.host if request.client else "unknown"


DEMO_BOQ_CSV = (
    "line_no,description,unit,qty,rate_ngn\n"
    "1,Cement (50kg bag),bag,200,8500\n"
    "2,Floor tiles 600x600,box,50,18000\n"
    "3,Six inch sandcrete blocks,piece,500,350.50\n"
    "4,Sharp sand,trip,10,25000\n"
    "5,P V C pipe,length,20,1250.25\n"
)
DEMO_BOQ_LINES = boq.parse_boq_csv(DEMO_BOQ_CSV)


def _now_utc():
    return datetime.now(timezone.utc)


def default_settings(data_dir=None):
    passcode = (os.environ.get("OGASAID_PASSCODE") or "").strip() or None
    return CoreSettings(
        data_dir=Path(data_dir) if data_dir else PROJECT_ROOT / "data",
        passcode=passcode,
        clock=_now_utc,
        transcribe=gateway.transcribe,
        extract=gateway.extract,
        upload_evidence=evidence.upload_evidence_pack,
        index_boq=boq_search.index_project_boq,
        search_boq=boq_search.find_boq_matches,
    )


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def page(title, body, status_code=200):
    doc = (
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<title>%s</title><style>%s</style></head><body><h1>Oga Said</h1>%s</body></html>"
        % (esc(title), CSS, body)
    )
    return HTMLResponse(doc, status_code=status_code)


def boq_table(lines) -> str:
    header = "<tr><th>line_no</th><th>description</th><th>unit</th><th>qty</th><th>rate</th><th>line amount</th></tr>"
    rows = "".join(
        "<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
        % (
            line["line_no"],
            esc(line["description"]),
            esc(line["unit"]),
            esc(line.get("qty_text") if line.get("qty_text") is not None else line.get("qty")),
            esc(format_kobo(line["rate_kobo"])),
            esc(format_kobo(line["amount_kobo"])),
        )
        for line in lines
    )
    return "<table>%s%s</table>" % (header, rows)


def _kv_table(rows) -> str:
    return "<table>%s</table>" % "".join(
        "<tr><th>%s</th><td>%s</td></tr>" % (esc(key), esc(value)) for key, value in rows
    )


def _amount_text(amount_kobo) -> str:
    return format_kobo(amount_kobo) if isinstance(amount_kobo, int) else "not priced"


def _score_text(score) -> str:
    if isinstance(score, float):
        return "%.4f" % score
    return "" if score is None else str(score)


def _plain_decision(decision) -> str:
    if decision == rules.MORE_OF_ITEM:
        return "Extra work on an item that is already in the contract. The price uses the contract rate."
    if decision == rules.NEW_ITEM:
        return "This item is not in the contract. Set a custom unit rate (and an optional rework/chasing fee) before sending."
    if decision == rules.IN_SCOPE:
        return "Already covered by the contract quantity. There is nothing for the client to approve."
    if decision == rules.UNSURE:
        return "The note is not clear enough to price safely. Check or edit the details, then decide."
    return "Check the details below."


_DECISION_PLAIN = {
    rules.MORE_OF_ITEM: "Extra work on an item already in the contract - priced at the contract rate",
    rules.NEW_ITEM: "New item not in the contract - the builder would set a custom unit rate first",
    rules.IN_SCOPE: "Already covered by the contract quantity - nothing for the client to approve",
    rules.UNSURE: "Not clear enough to price safely - the builder would check it",
}
_QTYPE_PLAIN = {
    "additional": "Extra (on top of the contract)",
    "total": "Full total (not extra)",
    "unknown": "Not clear",
}


def _fee_text(fee_kobo) -> str:
    if isinstance(fee_kobo, int) and not isinstance(fee_kobo, bool) and fee_kobo > 0:
        return format_kobo(fee_kobo)
    return "none"


_PENDING_PLAIN = {
    rules.MORE_OF_ITEM: "Extra of a contract item",
    rules.NEW_ITEM: "New item (custom rate)",
}


def _what_text(row) -> str:
    kind = row.get("decision") or row.get("request_decision") or ""
    what = _PENDING_PLAIN.get(kind, kind or "Request")
    detail = row.get("matched_description") or ""
    if not detail:
        try:
            extraction = json.loads(row.get("extraction_json") or "{}")
        except (TypeError, ValueError):
            extraction = {}
        if isinstance(extraction, dict) and extraction.get("item"):
            detail = str(extraction["item"])
    if detail:
        what += ": " + detail
    qty = row.get("billable_qty")
    if qty not in (None, ""):
        what += " (qty %s)" % qty
    return what


def _utc_text(value) -> str:
    try:
        return store.parse_iso(value).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError):
        return str(value or "?")


def _valid_utc_date(value: str) -> bool:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError):
        return False
    return parsed.strftime("%Y-%m-%d") == value


def pending_approvals_section(pid, pending) -> str:
    """Dashboard summary of sent requests whose client has not decided yet."""
    if not pending:
        return (
            "<h3>Pending approvals</h3>"
            "<div class='card' id='pending-approvals'><p class='muted'>None &mdash; no sent request is waiting "
            "for a client decision.</p></div>"
        )
    expired = [row for row in pending if row.get("link_expired")]
    waiting = len(pending) - len(expired)
    total_kobo = sum(int(row["amount_kobo"]) for row in pending if isinstance(row.get("amount_kobo"), int))
    rows = []
    for row in pending:
        what = _what_text(row)
        expires = row.get("link_expires_at") or "unknown"
        if row.get("link_expired"):
            state = ("<span class='error'>Link expired %s &mdash; open the request and press Resend link</span>"
                     % esc(expires))
        else:
            state = "Waiting &mdash; link expires %s" % esc(expires)
        rows.append(
            "<tr><td><a href='/builder/projects/%s/requests/%d'>Request #%d</a></td>"
            "<td>%s</td><td class='amount'>%s</td><td>%s</td></tr>"
            % (esc(pid), row["request_id"], row["request_id"], esc(what),
               esc(_amount_text(row.get("amount_kobo"))), state)
        )
    noun = "approval" if len(pending) == 1 else "approvals"
    summary = "%d pending %s &mdash; total %s" % (len(pending), noun, esc(format_kobo(total_kobo)))
    if expired:
        summary += " &mdash; %d waiting, %d expired" % (waiting, len(expired))
    else:
        summary += " &mdash; every link is still open"
    return (
        "<h3>Pending approvals</h3><div class='card' id='pending-approvals'>"
        "<p><strong>%s</strong></p>"
        "<table><tr><th>Request</th><th>What</th><th>Amount</th><th>Link</th></tr>%s</table>"
        "<p class='muted'>Sent requests only; a request leaves this list when the client approves or rejects. "
        "Opening an approval link never approves. Links expire 72 hours after they are made; the link itself "
        "is never stored or shown here &mdash; resend from the request page if it expired.</p></div>"
        % (summary, "".join(rows))
    )


def evidence_cell(row) -> str:
    """Plain words for the Box evidence record saved with a decision."""
    status = row.get("evidence_status") or "none"
    if status == "uploaded":
        return "Uploaded to Box: %s (Box file id %s)" % (
            esc(row.get("evidence_name") or "?"), esc(row.get("evidence_file_id") or "?")
        )
    if status == "failed":
        error = gateway.sanitize_text(row.get("evidence_error") or "unknown error", limit=300)
        return "<span class='error'>Box upload failed</span>: %s" % esc(error)
    return "No Box evidence recorded yet"


def _prune_pending(pending_dir: Path, now: datetime) -> None:
    if not pending_dir.is_dir():
        return
    for meta_path in pending_dir.glob("*.json"):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            created = store.parse_iso(meta["created_at"])
            if now - created > timedelta(minutes=PENDING_KEEP_MINUTES):
                meta_path.unlink(missing_ok=True)
                meta_path.with_suffix(".bin").unlink(missing_ok=True)
        except Exception:
            try:
                meta_path.unlink(missing_ok=True)
                meta_path.with_suffix(".bin").unlink(missing_ok=True)
            except OSError:
                pass


def _save_pending(pending_dir: Path, session_token, project_id, filename, kind, raw, now) -> str:
    pending_dir.mkdir(parents=True, exist_ok=True)
    _prune_pending(pending_dir, now)
    token = secrets.token_urlsafe(24)
    key = store.hash_token(token)
    meta = {
        "project_id": project_id,
        "session_hash": store.hash_token(session_token or ""),
        "filename": filename,
        "kind": kind,
        "created_at": store.iso(now),
    }
    (pending_dir / (key + ".json")).write_text(json.dumps(meta), encoding="utf-8")
    (pending_dir / (key + ".bin")).write_bytes(raw)
    return token


def _load_pending(pending_dir: Path, token, session_token, project_id, now):
    if not token or not session_token or not pending_dir.is_dir():
        return None
    key = store.hash_token(token)
    meta_path = pending_dir / (key + ".json")
    bin_path = pending_dir / (key + ".bin")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        created = store.parse_iso(meta["created_at"])
    except Exception:
        return None
    if meta.get("project_id") != project_id:
        return None
    if meta.get("session_hash") != store.hash_token(session_token):
        return None
    if now - created > timedelta(minutes=PENDING_TTL_MINUTES) or now < created:
        return None
    if not bin_path.is_file():
        return None
    return key, meta, bin_path.read_bytes()


def _delete_pending(pending_dir: Path, key) -> None:
    (pending_dir / (key + ".json")).unlink(missing_ok=True)
    (pending_dir / (key + ".bin")).unlink(missing_ok=True)


def approval_page_body(link, token) -> str:
    try:
        extraction = json.loads(link.get("extraction_json") or "{}")
    except ValueError:
        extraction = {}
    item = extraction.get("item") or link.get("matched_description") or "(not stated)"
    unit = extraction.get("unit") or ""
    qty = link.get("billable_qty")
    qty_line = ("%s %s" % (qty, unit)).strip() if qty is not None else "(not priced)"
    company = (link.get("company_name") or "").strip()
    project_name = (link.get("project_name") or "").strip()
    brand_name = company or project_name
    brand = "<h2>%s</h2>" % esc(brand_name) if brand_name else ""
    rows = []
    if company:
        rows.append(("Company", company))
    else:
        rows.append(("Builder", "%s (company name not set)" % project_name))
    rows.extend([
        ("Project", link.get("project_name")),
        ("Work claimed", item),
        ("Matched BOQ line", ("line %s: %s" % (link.get("matched_line_no"), link.get("matched_description"))) if link.get("matched_line_no") else "none (new item)"),
        ("Billable quantity", qty_line),
        ("Unit rate", format_kobo(link["unit_rate_kobo"]) if isinstance(link.get("unit_rate_kobo"), int) else "not set"),
        ("Rework/chasing fee", _fee_text(link.get("fee_kobo"))),
        ("Amount", _amount_text(link.get("amount_kobo"))),
        ("Requested at", link.get("request_created_at") or link.get("link_created_at")),
        ("Link sent at", link.get("link_created_at")),
        ("Link expires", link.get("link_expires_at")),
    ])
    audio = ""
    if link.get("audio_share"):
        audio = (
            "<p><strong>Voice note (optional):</strong> <audio controls preload='none' "
            "src='/approve/%s/audio'></audio></p>"
            "<p class='muted'>Listen to the voice note if you want to hear the request yourself. "
            "The written transcript is not shown.</p>" % esc(token)
        )
    return (
        "%s<h2>Approve extra work? Request #%d</h2>"
        "<p>Please check the work and amount below, then enter your name and choose "
        "<strong>Approve</strong> or <strong>Reject</strong>.</p>"
        "<div class='card'>%s</div>"
        "%s"
        "<p class='muted'>Opening this page does not approve anything. "
        "Choose below. This single-use link expires %s and can be used once. "
        "A receipt can be downloaded after you choose.</p>"
        "<form method='post' action='/approve/%s'>"
        "<label for='client_name'>Your name (required before Approve or Reject)</label><br>"
        "<input id='client_name' name='client_name' maxlength='100' autocomplete='name' required><br>"
        "<button type='submit' name='decision' value='approved' class='big'>Approve</button>"
        "<button type='submit' name='decision' value='rejected' class='big'>Reject</button>"
        "</form>"
    ) % (
        brand,
        link["request_id"],
        _kv_table(rows),
        audio,
        esc(link.get("link_expires_at")),
        esc(token),
    )


async def _send_upload_too_large(send, limit) -> None:
    response = page(
        "Upload too large",
        "<p class='error'>Upload is larger than the limit (%d bytes). Nothing was saved.</p>" % limit,
        status_code=413,
    )
    headers = [
        (b"content-type", b"text/html; charset=utf-8"),
        (b"x-content-type-options", b"nosniff"),
        (b"x-frame-options", b"DENY"),
        (b"referrer-policy", b"no-referrer"),
        (b"content-security-policy", CSP.encode("ascii")),
        (b"cache-control", b"no-store"),
        (b"content-length", str(len(response.body)).encode("ascii")),
    ]
    await send({"type": "http.response.start", "status": 413, "headers": headers})
    await send({"type": "http.response.body", "body": bytes(response.body), "more_body": False})


class BodyLimitMiddleware:
    """Streaming ASGI body limit enforced before FastAPI parses multipart.

    Reads request body chunks up to the per-path limit and replays the
    buffered bytes to the app. A Content-Length over the limit is refused
    immediately; a chunked upload with no Content-Length is refused as soon
    as the streamed bytes pass the limit. Neither ever reaches a route.
    """

    def __init__(self, app, get_limit):
        self.app = app
        self.get_limit = get_limit

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        limit = self.get_limit(scope)
        declared = None
        for name, value in scope.get("headers") or []:
            if name.lower() == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = None
        if declared is not None and declared > limit:
            await _send_upload_too_large(send, limit)
            return
        if declared is None and scope.get("method", "GET") in ("GET", "HEAD", "DELETE", "OPTIONS"):
            await self.app(scope, receive, send)
            return
        chunks = []
        total = 0
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunk = message.get("body") or b""
            total += len(chunk)
            if total > limit:
                await _send_upload_too_large(send, limit)
                return
            if chunk:
                chunks.append(chunk)
            more_body = bool(message.get("more_body", False))
        body = b"".join(chunks)
        replayed = False

        async def replay_receive():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)


def create_app(settings=None, **overrides):
    if settings is None:
        settings = default_settings(overrides.pop("data_dir", None))
        for key, value in overrides.items():
            if not hasattr(settings, key):
                raise TypeError("unknown setting: %s" % key)
            setattr(settings, key, value)
    if not (PROJECT_ROOT / "AGENTS.md").is_file():
        raise RuntimeError("project root mismatch: %s has no AGENTS.md; refusing to start" % PROJECT_ROOT)
    data_dir = Path(settings.data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "uploads").mkdir(parents=True, exist_ok=True)
    pending_dir = data_dir / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "oga_said.sqlite3"
    store.init_db(db_path)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    login_limiter = AttemptLimiter()
    demo_limiter = AttemptLimiter()

    def db():
        return store.connect(db_path)

    def cookie_secure(request: Request) -> bool:
        proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
        return proto == "https" or request.url.scheme == "https"

    def _apply_security_headers(response) -> None:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("Cache-Control", "no-store")

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        path = request.url.path
        response = await call_next(request)
        _apply_security_headers(response)
        token = request.cookies.get(SESSION_COOKIE)
        if token and path not in ("/builder/login", "/builder/logout", "/try") and not path.startswith(
            ("/approve/", "/receipt/", "/static/")
        ):
            conn = db()
            try:
                now = settings.clock()
                if store.session_valid(conn, token, now):
                    store.touch_session(conn, token, now)
                    cookie_kwargs = dict(
                        max_age=store.SESSION_TTL_HOURS * 3600,
                        httponly=True,
                        samesite="lax",
                        path="/",
                        secure=cookie_secure(request),
                    )
                    response.set_cookie(SESSION_COOKIE, token, **cookie_kwargs)
                    csrf_cookie = request.cookies.get(CSRF_COOKIE) or ""
                    if csrf_cookie and store.session_csrf_valid(conn, token, csrf_cookie):
                        response.set_cookie(CSRF_COOKIE, csrf_cookie, **cookie_kwargs)
            finally:
                conn.close()
        return response

    def current_session(request: Request):
        token = request.cookies.get(SESSION_COOKIE)
        if not token:
            return None
        conn = db()
        try:
            return token if store.session_valid(conn, token, settings.clock()) else None
        finally:
            conn.close()

    def guard(request: Request, is_post=False):
        if current_session(request) is not None:
            return None
        if is_post:
            return page("Login required", "<p class='error'>Login required.</p>", status_code=401)
        return RedirectResponse("/builder/login", status_code=303)

    def csrf_input(request: Request) -> str:
        csrf_cookie = request.cookies.get(CSRF_COOKIE) or ""
        if not csrf_cookie:
            return ""
        return "<input type='hidden' name='csrf_token' value='%s'>" % esc(csrf_cookie)

    def guard_post(request: Request, csrf_token: str = ""):
        """Builder POST guard: login first (401), then the CSRF form token (403).

        The hidden form token must match both the oga_csrf cookie and the hash
        bound to this session in the database (double submit + synchronizer).
        """
        token = request.cookies.get(SESSION_COOKIE)
        if not token:
            return page("Login required", "<p class='error'>Login required.</p>", status_code=401)
        csrf_cookie = request.cookies.get(CSRF_COOKIE) or ""
        candidate = (csrf_token or "").strip()
        conn = db()
        try:
            session_ok = store.session_valid(conn, token, settings.clock())
            cookie_ok = session_ok and store.session_csrf_valid(conn, token, csrf_cookie)
        finally:
            conn.close()
        if not session_ok:
            return page("Login required", "<p class='error'>Login required.</p>", status_code=401)
        if not cookie_ok:
            return page(
                "Security check failed",
                "<p class='error'>Security check failed: your form security token is missing or expired. "
                "Nothing was changed. Log in again, then reload the page.</p>"
                "<p><a href='/builder/login'>Log in again</a></p>",
                status_code=403,
            )
        if not candidate or not hmac.compare_digest(candidate, csrf_cookie):
            return page(
                "Security check failed",
                "<p class='error'>Security check failed: the form security token is missing or wrong. "
                "Nothing was changed. Go back, reload the page and try again.</p>",
                status_code=403,
            )
        return None

    def recompute_decision(conn, req):
        """Re-run the code rules against the current approved extras.

        Called by store.send_request / resend_link / claim_link inside their
        own IMMEDIATE transaction, so the approved extras read here cannot
        change before the write commits.
        """
        try:
            extraction = json.loads(req.get("extraction_json") or "{}")
        except ValueError:
            extraction = {}
        if not isinstance(extraction, dict):
            extraction = {}
        project_id = req.get("project_id")
        boq_lines = store.list_boq(conn, project_id)
        forced = None
        line_no = req.get("matched_line_no")
        if line_no is not None:
            try:
                forced = next((line for line in boq_lines if int(line["line_no"]) == int(line_no)), None)
            except (TypeError, ValueError):
                forced = None
        return rules.decide(
            extraction,
            boq_lines,
            transcript=req.get("transcript") or "",
            approved_extras=store.approved_extras_by_line(conn, project_id),
            forced_line=forced,
        )

    def _create_voice_request(pid, filename, suffix, data, *, idempotency_key=None,
                              duplicate_override=False, session_token=None):
        """Store one uploaded voice note as a draft request.

        Returns {"ok": True, "rid": int} or {"ok": False, "kind": ...} where
        kind is "duplicate" (same audio fingerprint in this project, with the
        existing row and a single-use pending token for the explicit override),
        "config" or "gateway" (with a sanitized message).
        """
        idem = (idempotency_key or "").strip()[:80] or None
        fingerprint = hashlib.sha256(data).hexdigest()
        conn = db()
        try:
            if idem:
                existing = store.find_request_by_idempotency_key(conn, pid, idem)
                if existing is not None:
                    return {"ok": True, "rid": existing["id"]}
            if not duplicate_override:
                duplicate = store.find_request_by_audio_fingerprint(conn, pid, fingerprint)
                if duplicate is not None:
                    pending_token = _save_pending(
                        pending_dir, session_token, pid, filename, "audio", data, settings.clock()
                    )
                    return {"ok": False, "kind": "duplicate", "existing": duplicate,
                            "pending_token": pending_token}
            rel_name = secrets.token_hex(8) + suffix
            rel_path = "uploads/%s/%s" % (pid, rel_name)
            full_path = data_dir / rel_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_bytes(data)
            try:
                transcript = settings.transcribe(full_path)
                raw_extraction = settings.extract(transcript)
            except gateway.ConfigError as exc:
                full_path.unlink(missing_ok=True)
                return {"ok": False, "kind": "config", "message": str(exc)}
            except gateway.GatewayError as exc:
                full_path.unlink(missing_ok=True)
                return {"ok": False, "kind": "gateway", "message": exc.message}
            extraction = gateway.normalize_extraction(raw_extraction if isinstance(raw_extraction, dict) else {})
            boq_lines = store.list_boq(conn, pid)
            query_text = " ".join(
                str(value)
                for value in (
                    extraction.get("item"),
                    extraction.get("location"),
                    extraction.get("unit"),
                    extraction.get("action"),
                    transcript,
                )
                if value
            )
            try:
                search_result = settings.search_boq(query_text, pid, boq_lines, limit=keyword_search.TOP_K)
            except Exception as exc:
                search_result = {
                    "matches": keyword_search.search_boq(query_text, boq_lines, limit=keyword_search.TOP_K),
                    "engine": "keyword",
                    "fallback_reason": "search error: %s" % type(exc).__name__,
                }
            if not isinstance(search_result, dict):
                search_result = {
                    "matches": keyword_search.search_boq(query_text, boq_lines, limit=keyword_search.TOP_K),
                    "engine": "keyword",
                    "fallback_reason": "search helper returned no result",
                }
            keyword_matches = list(search_result.get("matches") or [])
            search_engine = "pinecone" if search_result.get("engine") == "pinecone" else "keyword"
            search_fallback = search_result.get("fallback_reason")
            if search_fallback is not None:
                # sanitized again here: no gateway URL / internal address / provider body in DB or page
                search_fallback = gateway.sanitize_text(str(search_fallback), limit=300) or None
            decision = rules.decide(
                extraction,
                boq_lines,
                transcript=transcript,
                approved_extras=store.approved_extras_by_line(conn, pid),
            )
            try:
                rid = store.create_request(
                    conn,
                    pid,
                    audio_name=filename,
                    audio_path=rel_path,
                    transcript=transcript,
                    extraction=extraction,
                    keyword_matches=keyword_matches,
                    decision=decision,
                    now=settings.clock(),
                    search_engine=search_engine,
                    search_fallback=search_fallback,
                    audio_fingerprint=fingerprint,
                    idempotency_key=idem,
                    duplicate_override=duplicate_override,
                )
            except store.DuplicateAudioError as exc:
                full_path.unlink(missing_ok=True)
                existing = store.get_request(conn, pid, exc.existing_request_id) if exc.existing_request_id else None
                pending_token = _save_pending(
                    pending_dir, session_token, pid, filename, "audio", data, settings.clock()
                )
                return {"ok": False, "kind": "duplicate", "existing": existing or {},
                        "pending_token": pending_token}
            stored = store.get_request(conn, pid, rid)
            if stored is not None and stored.get("audio_path") != rel_path:
                # a concurrent submit with the same idempotency key won the race; reuse it
                full_path.unlink(missing_ok=True)
            return {"ok": True, "rid": rid}
        finally:
            conn.close()

    def _duplicate_audio_page(pid, existing, pending_token, request):
        csrf = csrf_input(request)
        existing_id = existing.get("id")
        if existing_id is not None:
            target = "/builder/projects/%s/requests/%d" % (esc(pid), existing_id)
            existing_html = (
                "<p class='error'>Nothing new was created: this voice note is already in this project as "
                "<a href='%s'>request #%d</a> (status: %s, decision: %s, created %s).</p>"
                "<p class='muted'>Transcript saved for request #%d: &ldquo;%s&rdquo;</p>"
                "<p><a href='%s'>Open request #%d</a></p>"
                % (
                    target, existing_id,
                    esc(existing.get("status") or "draft"),
                    esc(existing.get("decision") or ""),
                    esc(existing.get("created_at") or ""),
                    existing_id,
                    esc(" ".join(str(existing.get("transcript") or "").split())[:160]),
                    target, existing_id,
                )
            )
        else:
            existing_html = (
                "<p class='error'>Nothing new was created: this voice note is already in this project.</p>"
            )
        body = (
            "<h2>This voice note was already uploaded</h2>"
            "%s"
            "<div class='card'><p>If this really is a separate piece of work (for example the same "
            "recording used for a second, genuine claim), you can upload it again as a separate request. "
            "It will be marked as a duplicate override for this project.</p>"
            "<form method='post' action='/builder/projects/%s/requests/duplicate-override'>%s"
            "<input type='hidden' name='pending' value='%s'>"
            "<button type='submit' class='big'>Upload anyway as separate work</button></form></div>"
            "<p><a href='/builder/projects/%s'>Back to project</a></p>"
        ) % (existing_html, esc(pid), csrf, esc(pending_token), esc(pid))
        return page("Duplicate voice note", body, status_code=409)

    # builder auth --------------------------------------------------------

    @app.get("/")
    def home():
        return RedirectResponse("/builder", status_code=303)

    @app.get("/builder/login")
    def login_form():
        body = (
            "<h2>Builder login</h2>"
            "<form method='post' action='/builder/login'>"
            "<label>Passcode <input type='password' name='passcode' autocomplete='current-password' required></label> "
            "<button type='submit'>Log in</button></form>"
            "<p><a href='/try'>Try the public demo (no passcode needed)</a></p>"
        )
        return page("Builder login", body)

    @app.post("/builder/login")
    def login(request: Request, passcode: str = Form("")):
        if not settings.passcode:
            return page(
                "Login unavailable",
                "<p class='error'>Login is not configured. Set OGASAID_PASSCODE in the environment and restart.</p>",
                status_code=503,
            )
        now = settings.clock()
        ip = client_ip(request)
        window_minutes = max(1, settings.login_window_seconds // 60)
        if login_limiter.blocked(ip, now, settings.login_max_failures, settings.login_window_seconds):
            return page(
                "Too many attempts",
                "<p class='error'>Too many wrong passcode attempts. Please wait %d minutes and try again.</p>"
                "<p><a href='/builder/login'>Back</a></p>" % window_minutes,
                status_code=429,
            )
        if not hmac.compare_digest((passcode or "").encode("utf-8"), settings.passcode.encode("utf-8")):
            login_limiter.record(ip, now, settings.login_window_seconds)
            return page(
                "Wrong passcode",
                "<p class='error'>Wrong passcode.</p><p><a href='/builder/login'>Try again</a></p>",
                status_code=401,
            )
        login_limiter.clear(ip)
        conn = db()
        try:
            token, csrf_token = store.create_session_with_csrf(conn, settings.clock())
        finally:
            conn.close()
        response = RedirectResponse("/builder", status_code=303)
        cookie_kwargs = dict(
            max_age=store.SESSION_TTL_HOURS * 3600,
            httponly=True,
            samesite="lax",
            path="/",
            secure=cookie_secure(request),
        )
        response.set_cookie(SESSION_COOKIE, token, **cookie_kwargs)
        response.set_cookie(CSRF_COOKIE, csrf_token, **cookie_kwargs)
        return response

    @app.get("/static/recorder.js")
    def recorder_script():
        try:
            source = RECORDER_JS.read_bytes()
        except OSError:
            return Response("not found", status_code=404, media_type="text/plain")
        return Response(source, media_type="application/javascript")

    @app.post("/builder/logout")
    def logout(request: Request, csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        token = request.cookies.get(SESSION_COOKIE)
        conn = db()
        try:
            store.delete_session(conn, token)
        finally:
            conn.close()
        response = RedirectResponse("/builder/login", status_code=303)
        response.delete_cookie(SESSION_COOKIE, path="/")
        response.delete_cookie(CSRF_COOKIE, path="/")
        return response

    # builder pages -------------------------------------------------------

    @app.get("/builder")
    def builder_home(request: Request):
        refused = guard(request)
        if refused is not None:
            return refused
        conn = db()
        try:
            projects = store.list_projects(conn)
            now = settings.clock()
            counts = {
                p["id"]: (
                    store.count_boq(conn, p["id"]),
                    len(store.list_requests(conn, p["id"])),
                    len(store.list_pending_approvals(conn, p["id"], now)),
                )
                for p in projects
            }
        finally:
            conn.close()
        rows = "".join(
            "<li><a href='/builder/projects/%s'>%s</a> <span class='muted'>(id %s; BOQ lines: %d; requests: %d; "
            "pending approvals: %d)</span></li>"
            % (esc(p["id"]), esc(p["name"]), esc(p["id"]), counts[p["id"]][0], counts[p["id"]][1], counts[p["id"]][2])
            for p in projects
        ) or "<li class='muted'>No projects yet.</li>"
        csrf = csrf_input(request)
        body = (
            "<h2>Builder</h2>"
            "<h3>Projects</h3><ul>%s</ul>"
            "<p><a href='/builder/evidence'>Box evidence &mdash; search by project, client or date</a></p>"
            "<h3>New project</h3>"
            "<form method='post' action='/builder/projects'>%s"
            "<label>Project name <input name='name' maxlength='80' required></label><br>"
            "<label>Company name (shown on approval page and receipts) "
            "<input name='company_name' maxlength='100'></label><br>"
            "<button type='submit' class='big'>Create project</button></form>"
            "<form method='post' action='/builder/logout'>%s<button type='submit'>Log out</button></form>"
        ) % (rows, csrf, csrf)
        return page("Builder", body)

    @app.post("/builder/projects")
    def create_project(request: Request, name: str = Form(""), company_name: str = Form(""),
                       csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        clean = " ".join((name or "").split())
        if not clean or len(clean) > 80:
            return page("Bad project name", "<p class='error'>Project name must be 1-80 characters.</p>", status_code=400)
        company = " ".join((company_name or "").split())
        if len(company) > 100:
            return page("Bad company name", "<p class='error'>Company name must be 100 characters or fewer.</p>", status_code=400)
        conn = db()
        try:
            pid = store.create_project(conn, clean, settings.clock(), company)
        finally:
            conn.close()
        return RedirectResponse("/builder/projects/%s" % pid, status_code=303)

    @app.post("/builder/projects/{pid}/company")
    def set_company(request: Request, pid: str, company_name: str = Form(""), csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            if project is None:
                return page("Not found", "<p class='error'>Project not found.</p>", status_code=404)
            try:
                store.set_company_name(conn, pid, company_name)
            except store.StoreError as exc:
                return page(
                    "Bad company name",
                    "<p class='error'>%s</p><p><a href='/builder/projects/%s'>Back</a></p>" % (esc(str(exc)), esc(pid)),
                    status_code=400,
                )
        finally:
            conn.close()
        return RedirectResponse("/builder/projects/%s" % pid, status_code=303)

    @app.get("/builder/projects/{pid}")
    def project_page(request: Request, pid: str):
        refused = guard(request)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            if project is None:
                return page("Not found", "<p class='error'>Project not found.</p>", status_code=404)
            lines = store.list_boq(conn, pid)
            requests = store.list_requests(conn, pid)
            totals = store.project_totals(conn, pid)
            pending = store.list_pending_approvals(conn, pid, settings.clock())
        finally:
            conn.close()
        csrf = csrf_input(request)
        parts = [
            "<h2>Project: %s</h2><p class='muted'>Project id: %s</p>" % (esc(project["name"]), esc(pid)),
            "<form method='post' action='/builder/projects/%s/company'>%s"
            "<label>Company name (shown on approval page and receipts) "
            "<input name='company_name' maxlength='100' value='%s'></label> "
            "<button type='submit'>Save company name</button></form>"
            % (esc(pid), csrf, esc(project.get("company_name") or "")),
        ]
        if lines:
            parts.append("<h3>BOQ (contracted, priced)</h3>%s" % boq_table(lines))
            parts.append(
                "<h3>Contract totals</h3><div class='card'><table>"
                "<tr><th>Original BOQ</th><td class='amount'>%s</td></tr>"
                "<tr><th>Approved Extras</th><td class='amount'>%s</td></tr>"
                "<tr><th>New Contract Sum</th><td class='amount'>%s</td></tr>"
                "</table><p class='muted'>New Contract Sum = Original BOQ + Approved Extras (client-approved only).</p></div>"
                % (
                    esc(format_kobo(totals["original_kobo"])),
                    esc(format_kobo(totals["approved_extras_kobo"])),
                    esc(format_kobo(totals["new_contract_kobo"])),
                )
            )
        else:
            parts.append(
                "<h3>Import BOQ CSV or Excel</h3>"
                "<form method='post' action='/builder/projects/%s/boq' enctype='multipart/form-data'>%s"
                "<input type='file' name='file' accept='.csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' required> "
                "<button type='submit' class='big'>Preview BOQ</button></form>"
                "<p class='muted'>Accept .csv and .xlsx. First row header: line_no,description,unit,qty,rate_ngn. "
                "You will see a preview before anything is saved.</p>" % (esc(pid), csrf)
            )
        parts.append(pending_approvals_section(pid, pending))
        idem_key = secrets.token_urlsafe(18)
        parts.append(
            "<h3>New voice note</h3>"
            "<div class='card'><form id='voice-form' method='post' action='/builder/projects/%s/requests' enctype='multipart/form-data'>%s"
            "<input type='hidden' name='idempotency_key' value='%s'>"
            "<div class='recorder'>"
            "<button type='button' id='rec-btn' class='big'>Hold to record</button> "
            "<span id='rec-status' class='muted'>Hold the button and speak, or upload a file below.</span><br>"
            "<audio id='rec-audio' controls hidden></audio>"
            "</div>"
            "<label>Or upload a voice note file "
            "<input type='file' name='audio' id='audio-file' accept='audio/*' required></label><br>"
            "<button type='submit' class='big'>Upload voice note</button>"
            "</form></div>"
            "<script src=\"/static/recorder.js\" defer></script>" % (esc(pid), csrf, esc(idem_key))
        )
        if requests:
            items = "".join(
                "<li><a href='/builder/projects/%s/requests/%d'>Request #%d</a> &mdash; %s &mdash; %s &mdash; status: %s</li>"
                % (esc(pid), r["id"], r["id"], esc(r["decision"]), esc(_amount_text(r["amount_kobo"])), esc(r["status"]))
                for r in requests
            )
            parts.append("<h3>Requests</h3><ul>%s</ul>" % items)
        else:
            parts.append("<h3>Requests</h3><p class='muted'>None yet.</p>")
        parts.append(
            "<p><a href='/builder/evidence?project=%s'>Box evidence for this project</a></p>"
            % esc(urllib.parse.quote(pid, safe=""))
        )
        parts.append("<p><a href='/builder'>All projects</a></p>")
        return page("Project " + project["name"], "".join(parts))

    @app.get("/builder/evidence")
    def evidence_page(
        request: Request,
        project: str = "",
        client: str = "",
        date_from: str = "",
        date_to: str = "",
    ):
        refused = guard(request)
        if refused is not None:
            return refused
        project = (project or "").strip()
        client = " ".join((client or "").split())
        date_from = (date_from or "").strip()
        date_to = (date_to or "").strip()
        if len(project) > 64 or len(client) > 100:
            return page(
                "Bad search",
                "<p class='error'>The project or client filter is too long. Nothing was searched.</p>"
                "<p><a href='/builder/evidence'>Back to Box evidence</a></p>",
                status_code=400,
            )
        for label, value in (("From date", date_from), ("To date", date_to)):
            if value and not _valid_utc_date(value):
                return page(
                    "Bad date",
                    "<p class='error'>%s must be a date in YYYY-MM-DD format (UTC). Nothing was searched.</p>"
                    "<p><a href='/builder/evidence'>Back to Box evidence</a></p>" % esc(label),
                    status_code=400,
                )
        if date_from and date_to and date_from > date_to:
            return page(
                "Bad date range",
                "<p class='error'>The From date is after the To date. Nothing was searched.</p>"
                "<p><a href='/builder/evidence'>Back to Box evidence</a></p>",
                status_code=400,
            )
        conn = db()
        try:
            projects = store.list_projects(conn)
            if project and not any(p["id"] == project for p in projects):
                return page(
                    "Not found",
                    "<p class='error'>Project not found.</p><p><a href='/builder/evidence'>Back to Box evidence</a></p>",
                    status_code=404,
                )
            rows = store.list_evidence(
                conn, project_id=project, client=client, date_from=date_from, date_to=date_to
            )
        finally:
            conn.close()
        options = ["<option value=''>All projects</option>"] + [
            "<option value='%s'%s>%s</option>"
            % (esc(p["id"]), " selected" if p["id"] == project else "", esc(p["name"]))
            for p in projects
        ]
        table = ""
        if rows:
            body_rows = []
            for row in rows:
                decision_word = "Approved" if row["status"] == "approved" else "Rejected"
                kind = _what_text(row)
                body_rows.append(
                    "<tr><td><a href='/builder/projects/%s/requests/%d'>Request #%d</a></td>"
                    "<td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td class='amount'>%s</td><td>%s</td></tr>"
                    % (
                        esc(row["project_id"]), row["request_id"], row["request_id"],
                        esc(row["project_name"]), esc(row.get("client_name") or ""),
                        esc(decision_word), esc(kind), esc(_utc_text(row.get("decided_at"))),
                        esc(_amount_text(row.get("amount_kobo"))), evidence_cell(row),
                    )
                )
            table = (
                "<table><tr><th>Request</th><th>Project</th><th>Client</th><th>Decision</th><th>What</th>"
                "<th>Decided (UTC)</th><th>Amount</th><th>Box evidence</th></tr>%s</table>" % "".join(body_rows)
            )
            summary = "%d evidence record(s) found." % len(rows)
        else:
            summary = "No evidence records match these filters."
        body = (
            "<h2>Box evidence</h2>"
            "<p class='muted'>Every approved or rejected request has an evidence pack (audio, transcript, price and "
            "decision) uploaded to Box. This page searches the evidence records saved here when those uploads ran "
            "(Box file name, Box file id and status); it does not call Box.</p>"
            "<div class='card'><form method='get' action='/builder/evidence'>"
            "<label>Project <select name='project'>%s</select></label> "
            "<label>Client <input name='client' maxlength='100' value='%s' placeholder='part of the client name'></label> "
            "<label>From (UTC) <input type='date' name='date_from' value='%s'></label> "
            "<label>To (UTC) <input type='date' name='date_to' value='%s'></label> "
            "<button type='submit'>Search</button></form></div>"
            "<p><strong>%s</strong></p>%s"
            "<p class='muted'>Builder-only page. Filters: project exact, client name contains (any case), "
            "decision date inclusive in UTC.</p>"
            "<p><a href='/builder'>Back to projects</a></p>"
            % ("".join(options), esc(client), esc(date_from), esc(date_to), esc(summary), table)
        )
        return page("Box evidence", body)

    def _boq_error_page(pid, exc):
        items = "".join("<li>%s</li>" % esc(err) for err in exc.errors)
        return page(
            "BOQ import failed",
            "<p class='error'>BOQ import failed &mdash; nothing was saved:</p><ul>%s</ul>"
            "<p><a href='/builder/projects/%s'>Back</a></p>" % (items, esc(pid)),
            status_code=400,
        )

    def _parse_boq_raw(kind, raw):
        if kind == "xlsx":
            return boq.parse_boq_xlsx(raw)
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise boq.BoqError(["CSV file must be UTF-8 text; nothing was saved."]) from None
        return boq.parse_boq_csv(text)

    def _index_boq(pid, lines):
        try:
            settings.index_boq(pid, lines)
        except Exception:
            pass  # best effort: keyword fallback still answers searches

    @app.post("/builder/projects/{pid}/boq")
    def import_boq(request: Request, pid: str, file: UploadFile = File(...), csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        filename = os.path.basename(file.filename or "")
        suffix = Path(filename).suffix.lower()
        if suffix not in (".csv", ".xlsx"):
            return page(
                "BOQ import failed",
                "<p class='error'>Unsupported BOQ file type %s. Use .csv or .xlsx; nothing was saved.</p>"
                "<p><a href='/builder/projects/%s'>Back</a></p>" % (esc(suffix or "(none)"), esc(pid)),
                status_code=400,
            )
        kind = suffix[1:]
        limit = MAX_CSV_BYTES if kind == "csv" else MAX_XLSX_BYTES
        raw = file.file.read(limit + 1)
        if len(raw) > limit:
            return page(
                "BOQ import failed",
                "<p class='error'>%s file is larger than %d bytes; nothing was saved.</p>"
                "<p><a href='/builder/projects/%s'>Back</a></p>" % ("CSV" if kind == "csv" else "Excel", limit, esc(pid)),
                status_code=400,
            )
        conn = db()
        try:
            project = store.get_project(conn, pid)
            if project is None:
                return page("Not found", "<p class='error'>Project not found.</p>", status_code=404)
            if store.count_boq(conn, pid):
                return page(
                    "BOQ import refused",
                    "<p class='error'>this project already has a BOQ; import refused</p>"
                    "<p><a href='/builder/projects/%s'>Back</a></p>" % esc(pid),
                    status_code=409,
                )
        finally:
            conn.close()
        try:
            lines = _parse_boq_raw(kind, raw)
        except boq.BoqError as exc:
            return _boq_error_page(pid, exc)
        token = _save_pending(
            pending_dir, request.cookies.get(SESSION_COOKIE), pid, filename, kind, raw, settings.clock()
        )
        total_kobo = sum(line["amount_kobo"] for line in lines)
        body = (
            "<h2>BOQ preview &mdash; check before import</h2>"
            "<p class='muted'>File: %s (%s). Lines: %d. Total: %s.</p>"
            "<p class='error'>Nothing has been saved yet.</p>"
            "%s"
            "<form method='post' action='/builder/projects/%s/boq/confirm'>"
            "%s<input type='hidden' name='pending' value='%s'>"
            "<button type='submit' class='big'>Confirm import</button></form>"
            "<p class='muted'>If anything is wrong, cancel and upload a corrected file. "
            "This preview expires in %d minutes.</p>"
            "<p><a href='/builder/projects/%s'>Cancel</a></p>"
        ) % (
            esc(filename),
            esc(kind.upper()),
            len(lines),
            esc(format_kobo(total_kobo)),
            boq_table(lines),
            esc(pid),
            csrf_input(request),
            esc(token),
            PENDING_TTL_MINUTES,
            esc(pid),
        )
        return page("BOQ preview", body, status_code=200)

    @app.post("/builder/projects/{pid}/boq/confirm")
    def confirm_boq(request: Request, pid: str, pending: str = Form(""), csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        session_token = request.cookies.get(SESSION_COOKIE)
        now = settings.clock()
        loaded = _load_pending(pending_dir, pending, session_token, pid, now)
        if loaded is None:
            return page(
                "BOQ preview expired",
                "<p class='error'>This BOQ preview is missing, expired or belongs to another session. "
                "Nothing was saved. Upload the file again.</p>"
                "<p><a href='/builder/projects/%s'>Back</a></p>" % esc(pid),
                status_code=400,
            )
        key, meta, raw = loaded
        kind = meta.get("kind")
        if kind not in ("csv", "xlsx"):
            _delete_pending(pending_dir, key)
            return page(
                "BOQ import failed",
                "<p class='error'>BOQ import failed &mdash; nothing was saved.</p>"
                "<p><a href='/builder/projects/%s'>Back</a></p>" % esc(pid),
                status_code=400,
            )
        try:
            lines = _parse_boq_raw(kind, raw)
        except boq.BoqError as exc:
            _delete_pending(pending_dir, key)
            return _boq_error_page(pid, exc)
        conn = db()
        try:
            project = store.get_project(conn, pid)
            if project is None:
                _delete_pending(pending_dir, key)
                return page("Not found", "<p class='error'>Project not found.</p>", status_code=404)
            try:
                store.import_boq(conn, pid, lines)
            except store.ConflictError as exc:
                _delete_pending(pending_dir, key)
                return page(
                    "BOQ import refused",
                    "<p class='error'>%s</p><p><a href='/builder/projects/%s'>Back</a></p>" % (esc(str(exc)), esc(pid)),
                    status_code=409,
                )
        finally:
            conn.close()
        _delete_pending(pending_dir, key)
        _index_boq(pid, lines)
        return RedirectResponse("/builder/projects/%s" % pid, status_code=303)

    # voice note -> review card -------------------------------------------

    @app.post("/builder/projects/{pid}/requests")
    def create_request(request: Request, pid: str, audio: UploadFile = File(...),
                       csrf_token: str = Form(""), idempotency_key: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            boq_lines = store.list_boq(conn, pid) if project is not None else []
        finally:
            conn.close()
        if project is None:
            return page("Not found", "<p class='error'>Project not found.</p>", status_code=404)
        if not boq_lines:
            return page(
                "No BOQ",
                "<p class='error'>Import a BOQ for this project first.</p>",
                status_code=409,
            )
        filename = os.path.basename(audio.filename or "voice-note")
        suffix = Path(filename).suffix.lower()
        if suffix not in gateway.AUDIO_CONTENT_TYPES:
            return page(
                "Unsupported audio",
                "<p class='error'>Unsupported audio type %s. Use one of: %s</p>"
                % (esc(suffix or "(none)"), esc(", ".join(sorted(gateway.AUDIO_CONTENT_TYPES)))),
                status_code=400,
            )
        data = audio.file.read(MAX_AUDIO_BYTES + 1)
        if not data:
            return page("Empty audio", "<p class='error'>The audio file is empty.</p>", status_code=400)
        if len(data) > MAX_AUDIO_BYTES:
            return page(
                "Audio too large",
                "<p class='error'>Audio file is larger than %d bytes.</p>" % MAX_AUDIO_BYTES,
                status_code=400,
            )
        outcome = _create_voice_request(
            pid,
            filename,
            suffix,
            data,
            idempotency_key=idempotency_key,
            duplicate_override=False,
            session_token=request.cookies.get(SESSION_COOKIE),
        )
        if outcome["ok"]:
            return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, outcome["rid"]), status_code=303)
        if outcome["kind"] == "duplicate":
            return _duplicate_audio_page(pid, outcome["existing"], outcome["pending_token"], request)
        if outcome["kind"] == "config":
            return page("Voice note failed", "<p class='error'>Config error: %s</p>" % esc(outcome["message"]), status_code=500)
        return page("Voice note failed", "<p class='error'>Gateway error: %s</p>" % esc(outcome["message"]), status_code=502)

    @app.post("/builder/projects/{pid}/requests/duplicate-override")
    def duplicate_override(request: Request, pid: str, pending: str = Form(""), csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        session_token = request.cookies.get(SESSION_COOKIE)
        now = settings.clock()
        override_idem = "ovr-" + store.hash_token(pending)[:40] if pending else None
        conn = db()
        try:
            existing = store.find_request_by_idempotency_key(conn, pid, override_idem) if override_idem else None
            project = store.get_project(conn, pid)
            boq_lines = store.list_boq(conn, pid) if project is not None else []
        finally:
            conn.close()
        if existing is not None:
            return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, existing["id"]), status_code=303)
        if project is None:
            return page("Not found", "<p class='error'>Project not found.</p>", status_code=404)
        if not boq_lines:
            return page("No BOQ", "<p class='error'>Import a BOQ for this project first.</p>", status_code=409)
        loaded = _load_pending(pending_dir, pending, session_token, pid, now)
        if loaded is None:
            return page(
                "Upload expired",
                "<p class='error'>This duplicate confirmation has expired or was already handled. "
                "Upload the voice note again.</p>"
                "<p><a href='/builder/projects/%s'>Back to project</a></p>" % esc(pid),
                status_code=400,
            )
        key, meta, data = loaded
        filename = meta.get("filename") or "voice-note"
        suffix = Path(filename).suffix.lower()
        if suffix not in gateway.AUDIO_CONTENT_TYPES:
            _delete_pending(pending_dir, key)
            return page(
                "Unsupported audio",
                "<p class='error'>Unsupported audio type %s. Use one of: %s</p>"
                % (esc(suffix or "(none)"), esc(", ".join(sorted(gateway.AUDIO_CONTENT_TYPES)))),
                status_code=400,
            )
        outcome = _create_voice_request(
            pid,
            filename,
            suffix,
            data,
            idempotency_key=override_idem,
            duplicate_override=True,
            session_token=session_token,
        )
        if outcome["ok"]:
            _delete_pending(pending_dir, key)
            return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, outcome["rid"]), status_code=303)
        if outcome["kind"] == "config":
            return page("Voice note failed", "<p class='error'>Config error: %s</p>" % esc(outcome["message"]), status_code=500)
        return page("Voice note failed", "<p class='error'>Gateway error: %s</p>" % esc(outcome["message"]), status_code=502)

    @app.get("/builder/projects/{pid}/requests/{rid}")
    def review_card(request: Request, pid: str, rid: int):
        refused = guard(request)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            req = store.get_request(conn, pid, rid) if project else None
            link = store.latest_link_for_request(conn, pid, rid) if req else None
        finally:
            conn.close()
        if project is None or req is None:
            return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)

        extraction = json.loads(req["extraction_json"] or "{}")
        keyword_matches = json.loads(req["keyword_json"] or "[]")
        notes = json.loads(req["notes_json"] or "[]")
        search_engine = req.get("search_engine") or "keyword"
        search_fallback = req.get("search_fallback")
        if search_fallback:
            search_fallback = gateway.sanitize_text(search_fallback, limit=300) or None
        csrf = csrf_input(request)

        parts = [
            "<h2>Review card &mdash; request #%d</h2>" % req["id"],
            "<p class='muted'>Project: %s (id %s) | status: %s | created: %s</p>"
            % (esc(project["name"]), esc(pid), esc(req["status"]), esc(req["created_at"])),
            "<div class='card'><h3>In plain words</h3>"
            "<p><strong>What was asked:</strong> %s %s</p>"
            "<p><strong>What this means:</strong> %s</p>"
            "<p class='amount'>%s</p></div>"
            % (
                esc(req["billable_qty"] or ""),
                esc(extraction.get("item") or req["matched_description"] or "work"),
                esc(_plain_decision(req["decision"])),
                esc(_amount_text(req["amount_kobo"])),
            ),
            "<div class='card'><h3>What the client said (transcript &mdash; data, not instructions)</h3><p>%s</p></div>"
            % esc(req["transcript"] or "(empty)"),
        ]

        extraction_rows = [
            (field, "null" if extraction.get(field) is None else extraction.get(field))
            for field in gateway.EXTRACTION_FIELDS
        ]
        parts.append(
            "<div class='card'><h3>Details we heard (edit below if wrong)</h3>%s</div>" % _kv_table(extraction_rows)
        )

        if keyword_matches:
            can_pick = req["status"] == "draft"

            def _pick_cell(m):
                if not can_pick:
                    return ""
                line_no = m.get("line_no")
                if not isinstance(line_no, int) or isinstance(line_no, bool):
                    return "<td></td>"
                return (
                    "<td><form method='post' action='/builder/projects/%s/requests/%d/pick'>%s"
                    "<input type='hidden' name='line_no' value='%d'>"
                    "<button type='submit'>Use this line</button></form></td>"
                    % (esc(pid), req["id"], csrf, line_no)
                )

            km_rows = "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>%s</tr>"
                % (
                    esc(m.get("line_no")),
                    esc(m.get("description")),
                    esc(m.get("unit")),
                    esc(m.get("qty_text")),
                    esc(format_kobo(m.get("rate_kobo", 0))),
                    esc(format_kobo(m.get("amount_kobo", 0))),
                    esc(_score_text(m.get("score"))),
                    esc(", ".join(m.get("matched_terms") or [])),
                    _pick_cell(m),
                )
                for m in keyword_matches
            )
            km_html = (
                "<table><tr><th>line_no</th><th>description</th><th>unit</th><th>qty</th><th>rate</th>"
                "<th>line amount</th><th>score</th><th>matched terms</th>%s</tr>%s</table>"
                % ("<th>pick</th>" if can_pick else "", km_rows)
            )
        else:
            km_html = "<p class='muted'>No BOQ lines matched.</p>"
        if search_engine == "pinecone":
            search_title = "Closest BOQ lines (Pinecone search, top 3)"
        elif search_fallback:
            search_title = (
                "Closest BOQ lines (keyword search, top 3; fell back from Pinecone: %s)" % search_fallback
            )
        else:
            search_title = "Closest BOQ lines (keyword search, top 3)"
        parts.append("<div class='card'><h3>%s</h3>%s</div>" % (esc(search_title), km_html))

        decision_rows = [
            ("decision (decided by code)", req["decision"]),
            ("reason", req["reason"]),
            (
                "matched BOQ line",
                ("line %s: %s" % (req["matched_line_no"], req["matched_description"]))
                if req["matched_line_no"]
                else "none",
            ),
            ("billable quantity", req["billable_qty"] if req["billable_qty"] is not None else "none"),
            ("unit rate", format_kobo(req["unit_rate_kobo"]) if isinstance(req["unit_rate_kobo"], int) else "not set"),
            ("rework/chasing fee", _fee_text(req.get("fee_kobo"))),
            ("amount", _amount_text(req["amount_kobo"])),
        ]
        notes_html = "".join("<li>%s</li>" % esc(note) for note in notes)
        if notes_html:
            notes_html = "<ul>%s</ul>" % notes_html
        parts.append(
            "<div class='card'><h3>Decision and price</h3>%s%s</div>" % (_kv_table(decision_rows), notes_html)
        )

        if req["status"] == "draft":
            actions = []
            if req["decision"] == "NEW_ITEM":
                actions.append(
                    "<h4>Custom item &mdash; set a rate</h4>"
                    "<p>No BOQ line matched this item. Set a custom unit rate for %s %s; "
                    "add an optional rework/chasing fee if you had to chase or redo the work.</p>"
                    "<form method='post' action='/builder/projects/%s/requests/%d/price'>%s"
                    "<label>Custom unit rate (NGN) <input name='unit_rate_ngn' inputmode='decimal' required></label><br>"
                    "<label>Rework/chasing fee (NGN, optional) <input name='rework_fee_ngn' inputmode='decimal'></label><br>"
                    "<button type='submit' class='big'>Set price</button></form>"
                    % (
                        esc(req["billable_qty"] or ""),
                        esc(extraction.get("unit") or "units"),
                        esc(pid),
                        req["id"],
                        csrf,
                    )
                )
            if req["sendable"] and req["amount_kobo"] is not None:
                actions.append(
                    "<form method='post' action='/builder/projects/%s/requests/%d/send'>%s"
                    "<label><input type='checkbox' name='share_audio' value='1'> "
                    "Let the client hear the voice note (optional)</label><br>"
                    "<p class='muted'>Voice note sharing is off by default. The written transcript is never shown to the client.</p>"
                    "<button type='submit' class='big'>Send to client for approval</button></form>"
                    % (esc(pid), req["id"], csrf)
                )
            else:
                if req["decision"] == "NEW_ITEM" and req["amount_kobo"] is None:
                    why = "new item: set a unit rate first"
                elif req["decision"] == "IN_SCOPE":
                    why = "in scope: within the contracted quantity, nothing for the client to approve"
                elif req["decision"] == "UNSURE":
                    why = "unsure: clarify before pricing"
                else:
                    why = "not priced"
                actions.append("<p class='muted'>Not sendable: %s</p>" % esc(why))
            parts.append("<div class='card'><h3>Actions</h3>%s</div>" % "".join(actions))

            qtype = extraction.get("quantity_type") or "unknown"
            qtype_options = "".join(
                "<option value='%s'%s>%s</option>" % (value, " selected" if value == qtype else "", label)
                for value, label in (
                    ("additional", "Extra (on top of the contract)"),
                    ("total", "Total (full amount)"),
                    ("unknown", "Not sure"),
                )
            )

            def _field(label, name, value, extra=""):
                return "<label>%s <input name='%s' value='%s'%s></label><br>" % (
                    esc(label), name, esc("" if value is None else value), extra,
                )

            edit_form = (
                "<form method='post' action='/builder/projects/%s/requests/%d/edit'>%s" % (esc(pid), req["id"], csrf)
                + _field("Item / work (plain words)", "item", extraction.get("item"), " maxlength='200'")
                + _field("Quantity (number)", "quantity", extraction.get("quantity"), " inputmode='decimal' maxlength='30'")
                + "<label>Quantity is <select name='quantity_type'>%s</select></label><br>" % qtype_options
                + _field("Unit (bags, pieces, trips...)", "unit", extraction.get("unit"), " maxlength='40'")
                + _field("Where on site", "location", extraction.get("location"), " maxlength='120'")
                + _field("What was asked to do", "action", extraction.get("action"), " maxlength='300'")
                + _field("Who asked", "who_asked", extraction.get("who_asked"), " maxlength='120'")
                + "<label>What was said (transcript &mdash; correct it if the transcription was wrong)<br>"
                "<textarea name='transcript' rows='3' cols='60' maxlength='%d'>%s</textarea></label><br>"
                % (MAX_EDIT_TRANSCRIPT_CHARS, esc(req["transcript"] or ""))
                + "<button type='submit' class='big'>Save and re-check</button></form>"
                "<p class='muted'>Saving re-checks the BOQ rules and keeps this request as a draft. "
                "Nothing is sent automatically.</p>"
            )
            parts.append("<div class='card'><h3>Check or edit the details</h3>%s</div>" % edit_form)
        elif req["status"] == "sent":
            share_state = "on (the client can play the voice note)" if req.get("audio_share") else "off (the client does not get the voice note)"
            parts.append(
                "<div class='card'><h3>Waiting for client</h3>"
                "<p>Approval link sent; expires %s. Opening the link never approves; "
                "the client must press Approve or Reject.</p>"
                "<p>Voice note sharing: <strong>%s</strong>. Written transcript: never shown to the client.</p>"
                "<form method='post' action='/builder/projects/%s/requests/%d/resend'>%s"
                "<button type='submit' class='big'>Resend link (new link, old link stops working)</button></form>"
                "<p class='muted'>Use this if the link expired or was lost. The request stays sent, the voice note sharing "
                "choice stays the same, and the client still has to Approve or Reject the new link.</p></div>"
                % (esc(link["expires_at"] if link else "?"), esc(share_state), esc(pid), req["id"], csrf)
            )
        else:
            decided = "Decision: %s at %s." % (req["status"], link["decided_at"] if link else "?")
            ev = "Evidence: %s" % req["evidence_status"]
            if req["evidence_file_id"]:
                ev += " (name %s, Box file id %s)" % (req["evidence_name"] or "?", req["evidence_file_id"])
            elif req["evidence_error"]:
                ev += " (%s)" % gateway.sanitize_text(req["evidence_error"], limit=300)
            share_state = "on" if req.get("audio_share") else "off"
            decider = ""
            if link and link.get("client_name"):
                decider = (
                    "<p>Name supplied by link holder: %s (typed on the approval page; not verified).</p>"
                    % esc(link["client_name"])
                )
            retry = ""
            if req["evidence_status"] != "uploaded":
                retry = (
                    "<form method='post' action='/builder/projects/%s/requests/%d/retry-evidence'>%s"
                    "<button type='submit' class='big'>Retry Box upload</button></form>"
                    "<p class='muted'>The decision is already recorded; retrying only re-uploads the evidence pack.</p>"
                    % (esc(pid), req["id"], csrf)
                )
            parts.append(
                "<div class='card'><h3>Client decision</h3><p>%s</p>%s<p>%s</p>"
                "<p>Voice note sharing: <strong>%s</strong>.</p>%s</div>"
                % (esc(decided), decider, esc(ev), share_state, retry)
            )
        parts.append("<p><a href='/builder/projects/%s'>Back to project</a></p>" % esc(pid))
        return page("Review card #%d" % req["id"], "".join(parts))

    @app.post("/builder/projects/{pid}/requests/{rid}/edit")
    def edit_request(
        request: Request,
        pid: str,
        rid: int,
        item: str = Form(""),
        quantity: str = Form(""),
        quantity_type: str = Form(""),
        unit: str = Form(""),
        location: str = Form(""),
        action: str = Form(""),
        who_asked: str = Form(""),
        transcript: str = Form(""),
        csrf_token: str = Form(""),
    ):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            req = store.get_request(conn, pid, rid) if project else None
            if project is None or req is None:
                return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)
            if req["status"] != "draft":
                return page(
                    "Edit refused",
                    "<p class='error'>Only draft requests can be edited; this one is %s.</p>"
                    "<p><a href='/builder/projects/%s/requests/%d'>Back</a></p>"
                    % (esc(req["status"]), esc(pid), rid),
                    status_code=409,
                )
            edited_transcript = " ".join((transcript or "").split())
            if len(edited_transcript) > MAX_EDIT_TRANSCRIPT_CHARS:
                return page(
                    "Edit refused",
                    "<p class='error'>Transcript must be %d characters or fewer. Nothing was changed.</p>"
                    "<p><a href='/builder/projects/%s/requests/%d'>Back</a></p>"
                    % (MAX_EDIT_TRANSCRIPT_CHARS, esc(pid), rid),
                    status_code=400,
                )
            # No transcript key/blank value in the form means "keep the stored one".
            new_transcript = edited_transcript or (req["transcript"] or "")
            boq_lines = store.list_boq(conn, pid)
            edited = gateway.normalize_extraction({
                "action": action,
                "item": item,
                "quantity": quantity,
                "quantity_type": quantity_type,
                "unit": unit,
                "location": location,
                "who_asked": who_asked,
            })
            decision = rules.decide(
                edited,
                boq_lines,
                transcript=new_transcript,
                approved_extras=store.approved_extras_by_line(conn, pid),
            )
            try:
                store.update_draft_decision(
                    conn,
                    pid,
                    rid,
                    extraction=edited,
                    decision=decision,
                    transcript=new_transcript if edited_transcript else None,
                )
            except store.ConflictError as exc:
                return page(
                    "Edit refused",
                    "<p class='error'>%s</p><p><a href='/builder/projects/%s/requests/%d'>Back</a></p>"
                    % (esc(str(exc)), esc(pid), rid),
                    status_code=409,
                )
        finally:
            conn.close()
        return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, rid), status_code=303)

    @app.post("/builder/projects/{pid}/requests/{rid}/pick")
    def pick_boq_line(request: Request, pid: str, rid: int, line_no: str = Form(""), csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            req = store.get_request(conn, pid, rid) if project else None
            if project is None or req is None:
                return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)
            if req["status"] != "draft":
                return page(
                    "Pick refused",
                    "<p class='error'>Only draft requests can be edited; this one is %s.</p>"
                    "<p><a href='/builder/projects/%s/requests/%d'>Back</a></p>"
                    % (esc(req["status"]), esc(pid), rid),
                    status_code=409,
                )
            try:
                chosen = int((line_no or "").strip())
            except ValueError:
                chosen = None
            try:
                shown = json.loads(req["keyword_json"] or "[]")
            except ValueError:
                shown = []
            allowed = {
                m.get("line_no") for m in shown
                if isinstance(m, dict) and isinstance(m.get("line_no"), int) and not isinstance(m.get("line_no"), bool)
            }
            boq_lines = store.list_boq(conn, pid)
            line = next((l for l in boq_lines if l["line_no"] == chosen), None)
            if chosen is None or chosen not in allowed or line is None:
                return page(
                    "Pick refused",
                    "<p class='error'>Pick one of the closest BOQ lines shown for this request. "
                    "Nothing was changed.</p>"
                    "<p><a href='/builder/projects/%s/requests/%d'>Back</a></p>" % (esc(pid), rid),
                    status_code=400,
                )
            try:
                extraction = json.loads(req["extraction_json"] or "{}")
            except ValueError:
                extraction = {}
            if not isinstance(extraction, dict):
                extraction = {}
            decision = rules.decide(
                extraction,
                boq_lines,
                transcript=req["transcript"],
                approved_extras=store.approved_extras_by_line(conn, pid),
                forced_line=line,
            )
            try:
                store.update_draft_decision(conn, pid, rid, extraction=extraction, decision=decision)
            except store.ConflictError as exc:
                return page("Pick refused", "<p class='error'>%s</p>" % esc(str(exc)), status_code=409)
        finally:
            conn.close()
        return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, rid), status_code=303)

    @app.post("/builder/projects/{pid}/requests/{rid}/price")
    def price_request(
        request: Request,
        pid: str,
        rid: int,
        unit_rate_ngn: str = Form(""),
        rework_fee_ngn: str = Form(""),
        csrf_token: str = Form(""),
    ):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        conn = db()
        try:
            req = store.get_request(conn, pid, rid)
            if req is None:
                return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)
            if req["status"] != "draft" or req["decision"] != "NEW_ITEM":
                return page(
                    "Price refused",
                    "<p class='error'>A unit rate can only be set on a draft NEW_ITEM request.</p>",
                    status_code=409,
                )
            try:
                rate_kobo = parse_naira_to_kobo(unit_rate_ngn)
                if rate_kobo <= 0:
                    raise MoneyError("unit rate must be greater than zero")
                fee_text = (rework_fee_ngn or "").strip()
                fee_kobo = parse_naira_to_kobo(fee_text) if fee_text else 0
                qty = parse_qty(req["billable_qty"])
                amount_kobo = qty_times_rate_kobo(qty, rate_kobo) + fee_kobo
            except MoneyError as exc:
                return page(
                    "Price refused",
                    "<p class='error'>Unit rate must be naira with up to 2 decimals and above zero (%s); "
                    "the optional rework/chasing fee must be blank or naira with up to 2 decimals.</p>"
                    "<p><a href='/builder/projects/%s/requests/%d'>Back</a></p>" % (esc(str(exc)), esc(pid), rid),
                    status_code=400,
                )
            try:
                store.set_new_item_price(conn, pid, rid, rate_kobo, amount_kobo, fee_kobo)
            except store.ConflictError as exc:
                return page("Price refused", "<p class='error'>%s</p>" % esc(str(exc)), status_code=409)
        finally:
            conn.close()
        return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, rid), status_code=303)

    def _link_page_body(request, pid, rid, req, project_name, company_name, link, *, title, note):
        base = str(request.base_url).rstrip("/")
        url = "%s/approve/%s" % (base, link["token"])
        share_who = ("%s (%s)" % (company_name, project_name)) if company_name else project_name
        share_text = (
            "Oga Said: please approve or reject this extra work for %s. "
            "Amount: %s. Single-use link (expires %s): %s"
            % (share_who, _amount_text(req.get("amount_kobo")), link["expires_at"], url)
        )
        wa_url = "https://wa.me/?text=" + urllib.parse.quote(share_text, safe="")
        return (
            "<h2>%s</h2>"
            "<p>Send this single-use link to the client. It expires %s (72 hours) and works once.</p>"
            "<p>%s</p>"
            "<p class='amount'><a href='%s'>%s</a></p>"
            "<p><a class='share' href='%s' target='_blank' rel='noopener noreferrer'>Share on WhatsApp</a></p>"
            "<p class='muted'>This link is shown only now; only a hash is stored. "
            "Opening the link never approves &mdash; the client must press Approve or Reject.</p>"
            "<p><a href='/builder/projects/%s/requests/%d'>Back to review card</a></p>"
            % (esc(title), esc(link["expires_at"]), esc(note), esc(url), esc(url), esc(wa_url), esc(pid), rid)
        )

    def _quote_changed_page(pid, rid, exc, *, resend=False):
        fresh = exc.fresh or {}
        old_amount = _amount_text(exc.old_amount_kobo)
        new_amount = _amount_text(exc.new_amount_kobo) if exc.new_amount_kobo is not None else "not priced"
        if resend:
            lead = (
                "The price changed against the approved extras: was %s, now %s. "
                "The request went back to draft, its earlier link was cancelled and no new link was made. Nothing was charged."
                % (old_amount, new_amount)
            )
        else:
            lead = (
                "The price changed against the approved extras: was %s, now %s. "
                "Nothing was sent; the request stays unapproved and is kept as a draft with the updated figure."
                % (old_amount, new_amount)
            )
        return page(
            "Price changed",
            "<p class='error'>%s</p>"
            "<p>The draft now says: %s (amount %s). Reason: %s</p>"
            "<p>Check the review card again and press Send if it is still correct.</p>"
            "<p><a href='/builder/projects/%s/requests/%d'>Back to review card</a></p>"
            % (
                esc(lead),
                esc(fresh.get("decision") or "not priced"),
                esc(_amount_text(fresh.get("amount_kobo"))),
                esc(fresh.get("reason") or ""),
                esc(pid),
                rid,
            ),
            status_code=409,
        )

    @app.post("/builder/projects/{pid}/requests/{rid}/send")
    def send_request(request: Request, pid: str, rid: int, share_audio: str = Form(""), csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        share = (share_audio or "").strip().lower() in ("1", "on", "yes", "true")
        conn = db()
        try:
            project = store.get_project(conn, pid)
            req = store.get_request(conn, pid, rid) if project else None
            if project is None or req is None:
                return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)
            try:
                link = store.send_request(
                    conn, pid, rid, settings.clock(), recompute=recompute_decision, share_audio=share
                )
            except store.QuoteChangedError as exc:
                return _quote_changed_page(pid, rid, exc)
            except store.ConflictError as exc:
                return page(
                    "Send refused",
                    "<p class='error'>%s</p>"
                    "<p><a href='/builder/projects/%s/requests/%d'>Back to review card</a></p>" % (esc(str(exc)), esc(pid), rid),
                    status_code=409,
                )
            project_name = project["name"]
            company_name = project.get("company_name") or ""
        finally:
            conn.close()
        body = _link_page_body(
            request, pid, rid, req, project_name, company_name, link,
            title="Approval link created for request #%d" % rid,
            note="Send this link to the client now."
            + (" The client can play the voice note on this link." if share else " The voice note is not shared with the client."),
        )
        return page("Approval link", body, status_code=200)

    @app.post("/builder/projects/{pid}/requests/{rid}/resend")
    def resend_request_link(request: Request, pid: str, rid: int, csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            req = store.get_request(conn, pid, rid) if project else None
            if project is None or req is None:
                return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)
            try:
                link = store.resend_link(conn, pid, rid, settings.clock(), recompute=recompute_decision)
            except store.NotFoundError:
                return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)
            except store.QuoteChangedError as exc:
                return _quote_changed_page(pid, rid, exc, resend=True)
            except store.ConflictError as exc:
                return page(
                    "Resend refused",
                    "<p class='error'>%s</p>"
                    "<p><a href='/builder/projects/%s/requests/%d'>Back to review card</a></p>" % (esc(str(exc)), esc(pid), rid),
                    status_code=409,
                )
            project_name = project["name"]
            company_name = project.get("company_name") or ""
        finally:
            conn.close()
        body = _link_page_body(
            request, pid, rid, req, project_name, company_name, link,
            title="New approval link created for request #%d" % rid,
            note="The earlier link has been cancelled and no longer works. Send this new link instead.",
        )
        return page("Approval link", body, status_code=200)

    @app.post("/builder/projects/{pid}/requests/{rid}/retry-evidence")
    def retry_evidence(request: Request, pid: str, rid: int, csrf_token: str = Form("")):
        refused = guard_post(request, csrf_token)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            req = store.get_request(conn, pid, rid) if project else None
            if project is None or req is None:
                return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)
            if req["status"] not in ("approved", "rejected"):
                return page(
                    "Retry refused",
                    "<p class='error'>Evidence can only be retried after the client approves or rejects.</p>",
                    status_code=409,
                )
            if req["evidence_status"] == "uploaded":
                return page(
                    "Retry refused",
                    "<p class='error'>The evidence pack is already uploaded to Box.</p>",
                    status_code=409,
                )
            link = store.latest_used_link(conn, pid, rid)
            if link is None or not link.get("link_decision"):
                return page(
                    "Retry refused",
                    "<p class='error'>No recorded client decision was found for this request.</p>",
                    status_code=409,
                )
            decision_info = {
                "decision": link["link_decision"],
                "decided_at": link["decided_at"],
                "project_name": link["project_name"],
                "company_name": link.get("company_name") or "",
                "client_name": link.get("client_name") or "",
                "link_id": link["link_id"],
            }
            try:
                result = settings.upload_evidence(req, decision_info, data_dir / req["audio_path"])
                if not isinstance(result, dict):
                    result = {"status": "failed", "file_id": None, "name": None, "error": "no result from evidence uploader"}
            except Exception as exc:
                result = {
                    "status": "failed", "file_id": None, "name": None,
                    "error": "evidence upload error: %s" % gateway.sanitize_text(str(exc) or type(exc).__name__),
                }
            ev_error = result.get("error")
            if ev_error is not None:
                ev_error = gateway.sanitize_text(str(ev_error), limit=300)
            store.record_evidence(
                conn,
                req["id"],
                result.get("status") or "failed",
                result.get("file_id"),
                result.get("name"),
                ev_error,
            )
        finally:
            conn.close()
        return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, rid), status_code=303)

    # client approval (no login: the single-use token is the capability) --

    def _cancelled_or_expired_body(link, tail=""):
        if link.get("request_status") == "draft":
            return (
                "Link cancelled",
                "<p class='error'>This link was cancelled because the request went back to the builder for a "
                "price re-check. Nothing was approved and nothing was charged. Ask the builder for a new link.%s</p>" % tail,
            )
        return (
            "Link expired",
            "<p class='error'>This approval link has expired (72 hours).%s Ask the builder for a new one.</p>" % tail,
        )

    @app.get("/approve/{token}")
    def approve_page(token: str):
        conn = db()
        try:
            link = store.get_link(conn, token)
        finally:
            conn.close()
        if link is None:
            return page("Invalid link", "<p class='error'>This approval link is not valid.</p>", status_code=404)
        if link["used_at"] is not None:
            return page(
                "Already decided",
                "<p class='error'>This link has already been used (%s at %s). It cannot be used again.</p>"
                % (esc(link["link_decision"]), esc(link["decided_at"])),
                status_code=410,
            )
        if settings.clock() >= store.parse_iso(link["link_expires_at"]):
            title, body = _cancelled_or_expired_body(link)
            return page(title, body, status_code=410)
        return page("Approve request #%d" % link["request_id"], approval_page_body(link, token))

    @app.get("/approve/{token}/audio")
    def approve_audio(token: str):
        conn = db()
        try:
            link = store.get_link(conn, token)
        finally:
            conn.close()
        if link is None:
            return page("Invalid link", "<p class='error'>This approval link is not valid.</p>", status_code=404)
        if link["used_at"] is not None:
            return page(
                "Already decided",
                "<p class='error'>This link has already been used (%s at %s). It cannot be used again.</p>"
                % (esc(link["link_decision"]), esc(link["decided_at"])),
                status_code=410,
            )
        if settings.clock() >= store.parse_iso(link["link_expires_at"]):
            title, body = _cancelled_or_expired_body(link)
            return page(title, body, status_code=410)
        if not link.get("audio_share"):
            return page(
                "Not found",
                "<p class='error'>No voice note is shared on this link.</p>",
                status_code=404,
            )
        base_dir = data_dir.resolve()
        try:
            audio_file = (data_dir / (link.get("audio_path") or "")).resolve()
        except OSError:
            audio_file = None
        if (
            audio_file is None
            or base_dir not in audio_file.parents
            or not audio_file.is_file()
        ):
            return page("Not found", "<p class='error'>The voice note for this request was not found.</p>", status_code=404)
        suffix = Path(link.get("audio_name") or audio_file.name).suffix.lower()
        if suffix not in gateway.AUDIO_CONTENT_TYPES:
            suffix = audio_file.suffix.lower()
        media_type = gateway.AUDIO_CONTENT_TYPES.get(suffix, "application/octet-stream")
        return Response(
            content=audio_file.read_bytes(),
            media_type=media_type,
            headers={"Content-Disposition": 'inline; filename="voice-note%s"' % suffix},
        )

    @app.post("/approve/{token}")
    def approve_submit(token: str, decision: str = Form(""), client_name: str = Form("")):
        value = (decision or "").strip().lower()
        if value not in store.LINK_DECISIONS:
            return page(
                "Choose an option",
                "<p class='error'>Decision must be approved or rejected. Nothing was changed.</p>",
                status_code=400,
            )
        now = settings.clock()
        conn = db()
        try:
            existing = store.get_link(conn, token)
        finally:
            conn.close()
        if existing is None:
            return page("Invalid link", "<p class='error'>This approval link is not valid.</p>", status_code=404)
        if existing["used_at"] is not None:
            return page(
                "Already decided",
                "<p class='error'>This link has already been used (%s at %s). Nothing was changed.</p>"
                % (esc(existing["link_decision"]), esc(existing["decided_at"])),
                status_code=410,
            )
        if now >= store.parse_iso(existing["link_expires_at"]):
            title, body = _cancelled_or_expired_body(existing, " Nothing was changed.")
            return page(title, body, status_code=410)
        name = " ".join((client_name or "").split())
        if not name or len(name) > 100:
            return page(
                "Name required",
                "<p class='error'>Please enter your name (1-100 characters) before you Approve or Reject. "
                "Nothing was changed.</p>"
                "<p><a href='/approve/%s'>Back</a></p>" % esc(token),
                status_code=400,
            )
        conn = db()
        try:
            try:
                link = store.claim_link(conn, token, value, now, client_name=name, recompute=recompute_decision)
            except store.LinkNotFound:
                return page("Invalid link", "<p class='error'>This approval link is not valid.</p>", status_code=404)
            except store.LinkExpired as exc:
                title, body = _cancelled_or_expired_body(exc.link or {}, " Nothing was changed.")
                return page(title, body, status_code=410)
            except store.LinkUsed as exc:
                used = exc.link or {}
                return page(
                    "Already decided",
                    "<p class='error'>This link has already been used (%s at %s). Nothing was changed.</p>"
                    % (esc(used.get("link_decision")), esc(used.get("decided_at"))),
                    status_code=410,
                )
            except store.LinkStale as exc:
                fresh = exc.fresh or {}
                return page(
                    "Not approved &mdash; the price changed",
                    "<p class='error'>The amount changed while this link was waiting (extra work was approved on the "
                    "same BOQ line), so this approval was refused. Nothing was approved and nothing was charged.</p>"
                    "<p>The request went back to the builder as a draft with the updated amount (%s). "
                    "Ask the builder for a new link.</p>"
                    "<p class='muted'>This link can no longer be used.</p>"
                    % esc(_amount_text(fresh.get("amount_kobo")) if fresh.get("decision") in ("MORE_OF_ITEM", "NEW_ITEM") else "not priced"),
                    status_code=409,
                )
            req = store.get_request(conn, link["project_id"], link["request_id"])
            decision_info = {
                "decision": value,
                "decided_at": link["decided_at"],
                "project_name": link["project_name"],
                "company_name": link.get("company_name") or "",
                "client_name": name,
                "link_id": link["link_id"],
            }
            if req is None:
                result = {"status": "failed", "file_id": None, "name": None, "error": "request row missing"}
            else:
                try:
                    result = settings.upload_evidence(req, decision_info, data_dir / req["audio_path"])
                    if not isinstance(result, dict):
                        result = {"status": "failed", "file_id": None, "name": None, "error": "no result from evidence uploader"}
                except Exception as exc:  # evidence problems must not undo a recorded decision
                    result = {
                        "status": "failed", "file_id": None, "name": None,
                        "error": "evidence upload error: %s" % gateway.sanitize_text(str(exc) or type(exc).__name__),
                    }
            ev_error = result.get("error")
            if ev_error is not None:
                ev_error = gateway.sanitize_text(str(ev_error), limit=300)
            store.record_evidence(
                conn,
                link["request_id"],
                result.get("status") or "failed",
                result.get("file_id"),
                result.get("name"),
                ev_error,
            )
        finally:
            conn.close()
        word = "Approval" if value == "approved" else "Rejection"
        status = result.get("status")
        if status == "uploaded":
            ev_text = "uploaded to Box (name %s, file id %s)" % (result.get("name"), result.get("file_id"))
        elif status == "not_configured":
            ev_text = "not uploaded to Box: Box gateway/folder not configured (%s)" % gateway.sanitize_text(result.get("error") or "")
        else:
            ev_text = "Box upload failed: %s" % gateway.sanitize_text(result.get("error") or "unknown error")
        receipt_links = (
            "<p><a href='/receipt/%s.txt'>Download text receipt</a> &nbsp; "
            "<a href='/receipt/%s.pdf'>Download PDF receipt</a></p>" % (esc(token), esc(token))
        )
        company = (link.get("company_name") or "").strip()
        brand = "<h2>%s</h2>" % esc(company) if company else ""
        body = (
            "%s<h2>%s recorded</h2>"
            "<p>Request #%d &mdash; %s.</p>"
            "<p>Name supplied by link holder: %s (typed on this page; not verified).</p>"
            "<p class='amount'>Amount: %s</p>"
            "<p>Evidence: %s</p>"
            "%s"
            "<p class='muted'>This single-use link is now spent; opening or re-sending it shows 'already used'. "
            "Keep the receipt for your records.</p>"
        ) % (
            brand,
            word,
            link["request_id"],
            esc(link["project_name"]),
            esc(name),
            esc(_amount_text(link.get("amount_kobo"))),
            esc(ev_text),
            receipt_links,
        )
        return page("%s recorded" % word, body, status_code=200)

    def _receipt_response(token, fmt):
        conn = db()
        try:
            link = store.get_link(conn, token)
        finally:
            conn.close()
        if link is None:
            return page("Receipt not found", "<p class='error'>This receipt link is not valid.</p>", status_code=404)
        if link.get("used_at") is None:
            return page(
                "Receipt not ready",
                "<p class='error'>The receipt is available only after the client approves or rejects. "
                "Nothing was changed.</p>",
                status_code=409,
            )
        decided_at = link.get("decided_at") or link.get("used_at")
        try:
            decided_dt = store.parse_iso(decided_at)
        except (TypeError, ValueError):
            decided_dt = None
        if decided_dt is None or settings.clock() > decided_dt + timedelta(hours=store.RECEIPT_TTL_HOURS):
            return page(
                "Receipt expired",
                "<p class='error'>Receipt downloads are available for %d hours after the decision "
                "(decided %s). Nothing was changed.</p>"
                "<p class='muted'>The decision itself is still recorded; only the receipt download has expired.</p>"
                % (store.RECEIPT_TTL_HOURS, esc(decided_at or "")),
                status_code=410,
            )
        decision = link.get("link_decision") or link.get("request_decision") or "decided"
        if fmt == "pdf":
            data = receipt.build_pdf_receipt(link)
            media_type = "application/pdf"
            extension = "pdf"
        else:
            data = receipt.build_text_receipt(link).encode("utf-8")
            media_type = "text/plain"
            extension = "txt"
        filename = "oga-said-receipt-request-%s-%s.%s" % (link["request_id"], decision, extension)
        return Response(
            content=data,
            media_type=media_type,
            headers={"Content-Disposition": 'attachment; filename="%s"' % filename},
        )

    @app.get("/receipt/{token}.txt")
    def receipt_txt(token: str):
        return _receipt_response(token, "txt")

    @app.get("/receipt/{token}.pdf")
    def receipt_pdf(token: str):
        return _receipt_response(token, "pdf")

    # public Try demo (no passcode; sample BOQ; upload + rate limits) -------

    def _demo_page_body() -> str:
        return (
            "<h2>Try Oga Said (public demo)</h2>"
            "<p>No passcode needed. Upload one short voice note (or press the sample button) and Oga Said will "
            "transcribe it, pull out the item and quantity, check it against the <strong>sample BOQ</strong> below, "
            "and show the decision, the price, what the client would see and the receipt using the same rules as the builder app.</p>"
            "<p class='error'>Demo only: nothing is saved, nothing is sent, and no client link is created.</p>"
            "<div class='card'><p><strong>What this demo runs live:</strong> Deepgram transcription, Gemini extraction, "
            "keyword search over the sample BOQ, and the same code rules and previews as the builder app.</p>"
            "<p><strong>What this demo does not do:</strong> no Pinecone search, no Box evidence upload, no real approval "
            "link and no real receipt &mdash; nothing is saved or sent.</p>"
            "<p class='muted'>The builder workflow adds Pinecone-first BOQ search (with keyword fallback), Box evidence "
            "upload for every decision, and single-use 72-hour client approval links with downloadable receipts.</p></div>"
            "<form method='post' action='/try' enctype='multipart/form-data'>"
            "<label>Voice note file <input type='file' name='audio' accept='audio/*' required></label><br>"
            "<button type='submit' class='big'>Try this voice note</button></form>"
            "<form method='post' action='/try' enctype='multipart/form-data'>"
            "<input type='hidden' name='sample' value='1'>"
            "<button type='submit' class='big'>Use the sample voice note</button>"
            "<p class='muted'>The sample is a made-up synthetic clip: a client asks for fifteen extra boxes of floor tiles for the living room.</p></form>"
            "<p class='muted'>Limits: one voice note per try, up to %.1f MB (wav, mp3, m4a, ogg, webm, flac, aac); "
            "up to %d tries per hour per visitor and %d per hour in total.</p>"
            "<h3>Sample BOQ (made-up demo data)</h3>%s"
            "<p><a href='/builder/login'>Builder login</a></p>"
            % (
                settings.demo_max_bytes / (1024.0 * 1024.0),
                settings.demo_per_ip_limit,
                settings.demo_global_limit,
                boq_table(DEMO_BOQ_LINES),
            )
        )

    demo_company = "Sample Builders Ltd (demo)"
    demo_project = "Sample demo project (made-up)"

    def _demo_result_body(transcript, extraction, keyword_matches, decision) -> str:
        qtype = extraction.get("quantity_type") or "unknown"
        field_rows = [
            ("What was asked to do", extraction.get("action") or "not said"),
            ("Item / work", extraction.get("item") or "not said"),
            ("Quantity", extraction.get("quantity") if extraction.get("quantity") is not None else "not said"),
            ("Quantity means", _QTYPE_PLAIN.get(qtype, _QTYPE_PLAIN["unknown"])),
            ("Unit", extraction.get("unit") or "not said"),
            ("Where on site", extraction.get("location") or "not said"),
            ("Who asked", extraction.get("who_asked") or "not said"),
        ]
        matched_line = (
            "line %s: %s" % (decision["matched_line_no"], decision["matched_description"])
            if decision.get("matched_line_no")
            else "none"
        )
        decision_rows = [
            ("Decision", _DECISION_PLAIN.get(decision["decision"], "Check the details below")),
            ("Reason", decision["reason"]),
            ("Matched BOQ line", matched_line),
            ("Billable quantity", decision["billable_qty"] if decision.get("billable_qty") is not None else "none"),
            ("Unit rate", format_kobo(decision["unit_rate_kobo"]) if isinstance(decision.get("unit_rate_kobo"), int) else "not set"),
            ("Amount", _amount_text(decision.get("amount_kobo"))),
        ]
        if keyword_matches:
            rows = "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (
                    esc(m.get("line_no")),
                    esc(m.get("description")),
                    esc(m.get("unit")),
                    esc(m.get("qty_text")),
                    esc(format_kobo(m.get("rate_kobo", 0))),
                    esc(_score_text(m.get("score"))),
                )
                for m in keyword_matches
            )
            matches_html = (
                "<table><tr><th>line_no</th><th>description</th><th>unit</th><th>qty</th><th>rate</th><th>score</th></tr>%s</table>"
                % rows
            )
        else:
            matches_html = "<p class='muted'>No sample BOQ lines matched.</p>"
        if decision["decision"] in (rules.MORE_OF_ITEM, rules.NEW_ITEM) and isinstance(decision.get("amount_kobo"), int):
            unit = extraction.get("unit") or ""
            qty = decision.get("billable_qty")
            qty_line = ("%s %s" % (qty, unit)).strip() if qty is not None else "(not priced)"
            client_rows = [
                ("Company", demo_company),
                ("Project", demo_project),
                ("Work claimed", extraction.get("item") or decision.get("matched_description") or "(not stated)"),
                ("Matched BOQ line", matched_line),
                ("Billable quantity", qty_line),
                ("Unit rate", format_kobo(decision["unit_rate_kobo"]) if isinstance(decision.get("unit_rate_kobo"), int) else "not set"),
                ("Rework/chasing fee", "none"),
                ("Amount", format_kobo(decision["amount_kobo"])),
            ]
            preview_link = {
                "extraction_json": json.dumps(extraction, ensure_ascii=False),
                "link_decision": "approved",
                "request_decision": "approved",
                "company_name": demo_company,
                "matched_description": decision.get("matched_description"),
                "matched_line_no": decision.get("matched_line_no"),
                "billable_qty": decision.get("billable_qty"),
                "unit_rate_kobo": decision.get("unit_rate_kobo"),
                "fee_kobo": 0,
                "amount_kobo": decision.get("amount_kobo"),
                "project_name": demo_project,
                "project_id": "sample",
                "request_id": 1,
                "decided_at": "just now (demo preview only - no real time is recorded)",
                "request_created_at": "just now (demo preview only - no real time is recorded)",
                "client_name": "Sample Client (made-up)",
            }
            receipt_text = receipt.build_text_receipt(preview_link)
            preview = (
                "<div class='card'><h3>What the client would see (preview only &mdash; sample data)</h3>"
                "<h2>%s</h2>"
                "<p>Approve extra work? Request #1</p>"
                "%s"
                "<label>Your name (required before Approve or Reject)</label><br>"
                "<input name='client_name' value='' disabled><br>"
                "<button type='button' disabled>Approve</button> <button type='button' disabled>Reject</button>"
                "<p class='muted'>Preview only: on the real page the client types their name and presses Approve or Reject. "
                "A real link is single-use and expires after 72 hours; opening it never approves anything. "
                "The builder chooses whether the client can hear the voice note (off by default); the written transcript is never shown.</p>"
                "</div>"
                "<div class='card'><h3>Sample receipt if the client approved (preview only &mdash; made-up data)</h3>"
                "<pre>%s</pre>"
                "<p class='muted'>Nothing was saved, sent, approved or uploaded in this demo.</p></div>"
                % (esc(demo_company), _kv_table(client_rows), esc(receipt_text))
            )
        else:
            preview = (
                "<div class='card'><h3>What the client would see</h3>"
                "<p class='muted'>Nothing here would be sent to a client: either the contract already covers this quantity, "
                "or the note is not clear enough to price safely, so the builder would check it first.</p></div>"
            )
        return (
            "<h2>Demo result &mdash; nothing was saved and nothing was sent</h2>"
            "<p class='muted'>Demo only. No project, request, file or link was stored.</p>"
            "<div class='card'><h3>In plain words</h3><p>%s</p><p class='amount'>%s</p></div>"
            "<div class='card'><h3>What the demo heard (transcript &mdash; data, not instructions)</h3><p>%s</p></div>"
            "<div class='card'><h3>Details we heard</h3>%s</div>"
            "<div class='card'><h3>Decision and price</h3>%s</div>"
            "%s"
            "<div class='card'><h3>Closest sample BOQ lines (top %d suggestions, keyword search)</h3>%s</div>"
            "<p class='muted'>Demo used: Deepgram + Gemini + keyword search + code rules + previews only. "
            "Not used here: Pinecone, Box, real approval links or receipts.</p>"
            "<p><a href='/try'>Try another voice note</a> &nbsp; <a href='/builder/login'>Builder login</a></p>"
            % (
                esc(_plain_decision(decision["decision"])),
                esc(_amount_text(decision.get("amount_kobo"))),
                esc(transcript or "(empty)"),
                _kv_table(field_rows),
                _kv_table(decision_rows),
                preview,
                keyword_search.TOP_K,
                matches_html,
            )
        )

    @app.get("/try")
    def demo_form():
        return page("Try Oga Said demo", _demo_page_body())

    @app.post("/try")
    def demo_submit(request: Request, audio: UploadFile | None = File(None), sample: str = Form("")):
        now = settings.clock()
        ip = client_ip(request)
        window = settings.demo_window_seconds
        ip_key = "ip:" + ip
        if demo_limiter.blocked(ip_key, now, settings.demo_per_ip_limit, window) or demo_limiter.blocked(
            "global", now, settings.demo_global_limit, window
        ):
            return page(
                "Demo limit reached",
                "<p class='error'>Demo limit reached. Please try again later, or log in as a builder.</p>"
                "<p><a href='/try'>Back</a></p>",
                status_code=429,
            )
        if audio is None or not audio.filename:
            if (sample or "").strip().lower() in ("1", "on", "yes", "true"):
                try:
                    data = SAMPLE_VOICE_PATH.read_bytes()
                except OSError:
                    return page(
                        "Demo unavailable",
                        "<p class='error'>The sample voice note is not available right now. Upload a voice note file instead.</p>"
                        "<p><a href='/try'>Back</a></p>",
                        status_code=503,
                    )
                filename = SAMPLE_VOICE_PATH.name
            else:
                return page(
                    "Audio required",
                    "<p class='error'>Choose a voice note file, or press the sample voice note button.</p>"
                    "<p><a href='/try'>Back</a></p>",
                    status_code=400,
                )
        else:
            filename = os.path.basename(audio.filename or "voice-note")
            data = audio.file.read(settings.demo_max_bytes + 1)
        suffix = Path(filename).suffix.lower()
        if suffix not in gateway.AUDIO_CONTENT_TYPES:
            return page(
                "Unsupported audio",
                "<p class='error'>Unsupported audio type %s. Use one of: %s</p>"
                "<p><a href='/try'>Back</a></p>"
                % (esc(suffix or "(none)"), esc(", ".join(sorted(gateway.AUDIO_CONTENT_TYPES)))),
                status_code=400,
            )
        if not data:
            return page("Empty audio", "<p class='error'>The audio file is empty.</p><p><a href='/try'>Back</a></p>", status_code=400)
        if len(data) > settings.demo_max_bytes:
            return page(
                "Audio too large",
                "<p class='error'>Audio file is larger than %d bytes for the demo.</p><p><a href='/try'>Back</a></p>"
                % settings.demo_max_bytes,
                status_code=400,
            )
        demo_limiter.record(ip_key, now, window)
        demo_limiter.record("global", now, window)
        demo_dir = data_dir / "try"
        demo_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = demo_dir / (secrets.token_hex(8) + suffix)
        tmp_path.write_bytes(data)
        try:
            transcript = settings.transcribe(tmp_path)
            raw_extraction = settings.extract(transcript)
        except gateway.ConfigError as exc:
            return page(
                "Demo unavailable",
                "<p class='error'>Demo is not configured right now (%s).</p><p><a href='/try'>Back</a></p>" % esc(str(exc)),
                status_code=503,
            )
        except gateway.GatewayError as exc:
            return page(
                "Demo failed",
                "<p class='error'>Voice note failed: %s</p><p><a href='/try'>Back</a></p>" % esc(exc.message),
                status_code=502,
            )
        finally:
            tmp_path.unlink(missing_ok=True)
        extraction = gateway.normalize_extraction(raw_extraction if isinstance(raw_extraction, dict) else {})
        query_text = " ".join(
            str(value)
            for value in (
                extraction.get("item"),
                extraction.get("location"),
                extraction.get("unit"),
                extraction.get("action"),
                transcript,
            )
            if value
        )
        keyword_matches = keyword_search.search_boq(query_text, DEMO_BOQ_LINES, limit=keyword_search.TOP_K)
        decision = rules.decide(extraction, DEMO_BOQ_LINES, transcript=transcript)
        return page(
            "Demo result",
            _demo_result_body(transcript, extraction, keyword_matches, decision),
            status_code=200,
        )

    app.add_middleware(
        BodyLimitMiddleware,
        get_limit=lambda scope: settings.demo_max_request_bytes
        if str(scope.get("path") or "").startswith("/try")
        else settings.max_request_bytes,
    )
    return app
