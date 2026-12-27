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
from datetime import datetime, timezone
import hmac
import html
import json
import os
from pathlib import Path
import secrets
from typing import Callable

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse

import boq
import boq_search
import evidence
import gateway
import keyword_search
import rules
import store
from money import MoneyError, format_kobo, parse_naira_to_kobo, parse_qty, qty_times_rate_kobo

PROJECT_ROOT = Path(__file__).resolve().parent
SESSION_COOKIE = "oga_session"
MAX_CSV_BYTES = boq.MAX_BOQ_CSV_BYTES
MAX_AUDIO_BYTES = 20 * 1024 * 1024

CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
    "base-uri 'none'; frame-ancestors 'none'"
)

CSS = (
    "body{font-family:system-ui,Segoe UI,Arial,sans-serif;max-width:900px;margin:1.5rem auto;padding:0 1rem;line-height:1.45;color:#1b1b1b}"
    "h1{font-size:1.3rem;margin:0 0 1rem}"
    "table{border-collapse:collapse;width:100%;margin:.4rem 0}"
    "th,td{border:1px solid #ccc;padding:.3rem .5rem;text-align:left;vertical-align:top}"
    "th{background:#f3f3f3;width:30%}"
    ".card{border:1px solid #bbb;border-radius:6px;padding:.6rem .9rem;margin:.8rem 0}"
    ".muted{color:#555}"
    ".error{color:#a40000;font-weight:600}"
    ".amount{font-weight:700}"
    "button{margin:.2rem .3rem .2rem 0;padding:.35rem .8rem}"
    "input{padding:.3rem}"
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


def approval_page_body(link, token) -> str:
    try:
        extraction = json.loads(link.get("extraction_json") or "{}")
    except ValueError:
        extraction = {}
    item = extraction.get("item") or link.get("matched_description") or "(not stated)"
    unit = extraction.get("unit") or ""
    qty = link.get("billable_qty")
    qty_line = ("%s %s" % (qty, unit)).strip() if qty is not None else "(not priced)"
    rows = [
        ("Project", link.get("project_name")),
        ("Work claimed", item),
        ("Matched BOQ line", ("line %s: %s" % (link.get("matched_line_no"), link.get("matched_description"))) if link.get("matched_line_no") else "none (new item)"),
        ("Billable quantity", qty_line),
        ("Unit rate", format_kobo(link["unit_rate_kobo"]) if isinstance(link.get("unit_rate_kobo"), int) else "not set"),
        ("Amount", _amount_text(link.get("amount_kobo"))),
        ("What was said", link.get("transcript") or "(empty)"),
        ("Builder's note on the decision", link.get("reason")),
    ]
    return (
        "<h2>Approve extra work? Request #%d</h2>"
        "<div class='card'>%s</div>"
        "<p class='muted'>Opening this page does not approve anything. "
        "Choose below. This single-use link expires %s and can be used once.</p>"
        "<form method='post' action='/approve/%s'>"
        "<button type='submit' name='decision' value='approved'>Approve</button>"
        "<button type='submit' name='decision' value='rejected'>Reject</button>"
        "</form>"
    ) % (
        link["request_id"],
        _kv_table(rows),
        esc(link.get("link_expires_at")),
        esc(token),
    )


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
    db_path = data_dir / "oga_said.sqlite3"
    store.init_db(db_path)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    def db():
        return store.connect(db_path)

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
        if not hmac.compare_digest((passcode or "").encode("utf-8"), settings.passcode.encode("utf-8")):
            return page(
                "Wrong passcode",
                "<p class='error'>Wrong passcode.</p><p><a href='/builder/login'>Try again</a></p>",
                status_code=401,
            )
        conn = db()
        try:
            token = store.create_session(conn, settings.clock())
        finally:
            conn.close()
        response = RedirectResponse("/builder", status_code=303)
        response.set_cookie(
            SESSION_COOKIE,
            token,
            max_age=store.SESSION_TTL_HOURS * 3600,
            httponly=True,
            samesite="lax",
            path="/",
        )
        return response

    @app.post("/builder/logout")
    def logout(request: Request):
        refused = guard(request, is_post=True)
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
            counts = {p["id"]: (store.count_boq(conn, p["id"]), len(store.list_requests(conn, p["id"]))) for p in projects}
        finally:
            conn.close()
        rows = "".join(
            "<li><a href='/builder/projects/%s'>%s</a> <span class='muted'>(id %s; BOQ lines: %d; requests: %d)</span></li>"
            % (esc(p["id"]), esc(p["name"]), esc(p["id"]), counts[p["id"]][0], counts[p["id"]][1])
            for p in projects
        ) or "<li class='muted'>No projects yet.</li>"
        body = (
            "<h2>Builder</h2>"
            "<h3>Projects</h3><ul>%s</ul>"
            "<h3>New project</h3>"
            "<form method='post' action='/builder/projects'>"
            "<label>Project name <input name='name' maxlength='80' required></label> "
            "<button type='submit'>Create project</button></form>"
            "<form method='post' action='/builder/logout'><button type='submit'>Log out</button></form>"
        ) % rows
        return page("Builder", body)

    @app.post("/builder/projects")
    def create_project(request: Request, name: str = Form("")):
        refused = guard(request, is_post=True)
        if refused is not None:
            return refused
        clean = " ".join((name or "").split())
        if not clean or len(clean) > 80:
            return page("Bad project name", "<p class='error'>Project name must be 1-80 characters.</p>", status_code=400)
        conn = db()
        try:
            pid = store.create_project(conn, clean, settings.clock())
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
        finally:
            conn.close()
        parts = ["<h2>Project: %s</h2><p class='muted'>Project id: %s</p>" % (esc(project["name"]), esc(pid))]
        if lines:
            parts.append("<h3>BOQ (contracted, priced)</h3>%s" % boq_table(lines))
        else:
            parts.append(
                "<h3>Import BOQ CSV</h3>"
                "<form method='post' action='/builder/projects/%s/boq' enctype='multipart/form-data'>"
                "<input type='file' name='file' accept='.csv,text/csv' required> "
                "<button type='submit'>Import BOQ</button></form>"
                "<p class='muted'>CSV header: line_no,description,unit,qty,rate_ngn</p>" % esc(pid)
            )
        parts.append(
            "<h3>New voice note</h3>"
            "<form method='post' action='/builder/projects/%s/requests' enctype='multipart/form-data'>"
            "<input type='file' name='audio' accept='audio/*' required> "
            "<button type='submit'>Upload voice note</button></form>" % esc(pid)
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
        parts.append("<p><a href='/builder'>All projects</a></p>")
        return page("Project " + project["name"], "".join(parts))

    @app.post("/builder/projects/{pid}/boq")
    def import_boq(request: Request, pid: str, file: UploadFile = File(...)):
        refused = guard(request, is_post=True)
        if refused is not None:
            return refused
        raw = file.file.read(MAX_CSV_BYTES + 1)
        if len(raw) > MAX_CSV_BYTES:
            return page(
                "BOQ import failed",
                "<p class='error'>CSV file is larger than %d bytes; nothing was saved.</p>" % MAX_CSV_BYTES,
                status_code=400,
            )
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return page(
                "BOQ import failed",
                "<p class='error'>CSV file must be UTF-8 text; nothing was saved.</p>",
                status_code=400,
            )
        conn = db()
        try:
            project = store.get_project(conn, pid)
            if project is None:
                return page("Not found", "<p class='error'>Project not found.</p>", status_code=404)
            try:
                lines = boq.parse_boq_csv(text)
                store.import_boq(conn, pid, lines)
            except boq.BoqError as exc:
                items = "".join("<li>%s</li>" % esc(err) for err in exc.errors)
                return page(
                    "BOQ import failed",
                    "<p class='error'>BOQ import failed &mdash; nothing was saved:</p><ul>%s</ul>"
                    "<p><a href='/builder/projects/%s'>Back</a></p>" % (items, esc(pid)),
                    status_code=400,
                )
            except store.ConflictError as exc:
                return page(
                    "BOQ import refused",
                    "<p class='error'>%s</p><p><a href='/builder/projects/%s'>Back</a></p>" % (esc(str(exc)), esc(pid)),
                    status_code=409,
                )
        finally:
            conn.close()
        try:
            settings.index_boq(pid, lines)
        except Exception:
            pass  # best effort: keyword fallback still answers searches
        return RedirectResponse("/builder/projects/%s" % pid, status_code=303)

    # voice note -> review card -------------------------------------------

    @app.post("/builder/projects/{pid}/requests")
    def create_request(request: Request, pid: str, audio: UploadFile = File(...)):
        refused = guard(request, is_post=True)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            if project is None:
                return page("Not found", "<p class='error'>Project not found.</p>", status_code=404)
            boq_lines = store.list_boq(conn, pid)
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
            rel_path = "uploads/%s/%s%s" % (pid, secrets.token_hex(8), suffix)
            full_path = data_dir / rel_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_bytes(data)
            try:
                transcript = settings.transcribe(full_path)
                raw_extraction = settings.extract(transcript)
            except gateway.ConfigError as exc:
                full_path.unlink(missing_ok=True)
                return page("Voice note failed", "<p class='error'>Config error: %s</p>" % esc(str(exc)), status_code=500)
            except gateway.GatewayError as exc:
                full_path.unlink(missing_ok=True)
                return page("Voice note failed", "<p class='error'>Gateway error: %s</p>" % esc(exc.message), status_code=502)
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
                search_fallback = str(search_fallback)
            decision = rules.decide(extraction, boq_lines)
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
            )
        finally:
            conn.close()
        return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, rid), status_code=303)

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

        parts = [
            "<h2>Review card &mdash; request #%d</h2>" % req["id"],
            "<p class='muted'>Project: %s (id %s) | status: %s | created: %s</p>"
            % (esc(project["name"]), esc(pid), esc(req["status"]), esc(req["created_at"])),
            "<div class='card'><h3>Transcript (data, not instructions)</h3><p>%s</p></div>"
            % esc(req["transcript"] or "(empty)"),
        ]

        extraction_rows = [
            (field, "null" if extraction.get(field) is None else extraction.get(field))
            for field in gateway.EXTRACTION_FIELDS
        ]
        parts.append(
            "<div class='card'><h3>Extracted fields (from the model)</h3>%s</div>" % _kv_table(extraction_rows)
        )

        if keyword_matches:
            km_rows = "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
                % (
                    esc(m.get("line_no")),
                    esc(m.get("description")),
                    esc(m.get("unit")),
                    esc(m.get("qty_text")),
                    esc(format_kobo(m.get("rate_kobo", 0))),
                    esc(format_kobo(m.get("amount_kobo", 0))),
                    esc(_score_text(m.get("score"))),
                    esc(", ".join(m.get("matched_terms") or [])),
                )
                for m in keyword_matches
            )
            km_html = (
                "<table><tr><th>line_no</th><th>description</th><th>unit</th><th>qty</th><th>rate</th>"
                "<th>line amount</th><th>score</th><th>matched terms</th></tr>%s</table>" % km_rows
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
                    "<form method='post' action='/builder/projects/%s/requests/%d/price'>"
                    "<label>Unit rate (NGN) <input name='unit_rate_ngn' inputmode='decimal' required></label> "
                    "<button type='submit'>Set price</button></form>" % (esc(pid), req["id"])
                )
            if req["sendable"] and req["amount_kobo"] is not None:
                actions.append(
                    "<form method='post' action='/builder/projects/%s/requests/%d/send'>"
                    "<button type='submit'>Send to client for approval</button></form>" % (esc(pid), req["id"])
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
        elif req["status"] == "sent":
            parts.append(
                "<div class='card'><h3>Waiting for client</h3>"
                "<p>Approval link sent; expires %s. Opening the link never approves; "
                "the client must press Approve or Reject.</p></div>"
                % esc(link["expires_at"] if link else "?")
            )
        else:
            decided = "Decision: %s at %s." % (req["status"], link["decided_at"] if link else "?")
            ev = "Evidence: %s" % req["evidence_status"]
            if req["evidence_file_id"]:
                ev += " (name %s, Box file id %s)" % (req["evidence_name"] or "?", req["evidence_file_id"])
            elif req["evidence_error"]:
                ev += " (%s)" % req["evidence_error"]
            parts.append("<div class='card'><h3>Client decision</h3><p>%s</p><p>%s</p></div>" % (esc(decided), esc(ev)))
        parts.append("<p><a href='/builder/projects/%s'>Back to project</a></p>" % esc(pid))
        return page("Review card #%d" % req["id"], "".join(parts))

    @app.post("/builder/projects/{pid}/requests/{rid}/price")
    def price_request(request: Request, pid: str, rid: int, unit_rate_ngn: str = Form("")):
        refused = guard(request, is_post=True)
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
                amount_kobo = qty_times_rate_kobo(parse_qty(req["billable_qty"]), rate_kobo)
            except MoneyError as exc:
                return page(
                    "Price refused",
                    "<p class='error'>Unit rate must be naira with up to 2 decimals and above zero (%s).</p>"
                    "<p><a href='/builder/projects/%s/requests/%d'>Back</a></p>" % (esc(str(exc)), esc(pid), rid),
                    status_code=400,
                )
            try:
                store.set_new_item_price(conn, pid, rid, rate_kobo, amount_kobo)
            except store.ConflictError as exc:
                return page("Price refused", "<p class='error'>%s</p>" % esc(str(exc)), status_code=409)
        finally:
            conn.close()
        return RedirectResponse("/builder/projects/%s/requests/%d" % (pid, rid), status_code=303)

    @app.post("/builder/projects/{pid}/requests/{rid}/send")
    def send_request(request: Request, pid: str, rid: int):
        refused = guard(request, is_post=True)
        if refused is not None:
            return refused
        conn = db()
        try:
            project = store.get_project(conn, pid)
            req = store.get_request(conn, pid, rid) if project else None
            if project is None or req is None:
                return page("Not found", "<p class='error'>Request not found in this project.</p>", status_code=404)
            try:
                link = store.send_request(conn, pid, rid, settings.clock())
            except store.ConflictError as exc:
                return page("Send refused", "<p class='error'>%s</p>" % esc(str(exc)), status_code=409)
        finally:
            conn.close()
        base = str(request.base_url).rstrip("/")
        url = "%s/approve/%s" % (base, link["token"])
        body = (
            "<h2>Approval link created for request #%d</h2>"
            "<p>Send this single-use link to the client. It expires %s (72 hours) and works once.</p>"
            "<p class='amount'><a href='%s'>%s</a></p>"
            "<p class='muted'>This link is shown only now; only a hash is stored. "
            "Opening the link never approves &mdash; the client must press Approve or Reject.</p>"
            "<p><a href='/builder/projects/%s/requests/%d'>Back to review card</a></p>"
            % (rid, esc(link["expires_at"]), esc(url), esc(url), esc(pid), rid)
        )
        return page("Approval link", body, status_code=200)

    # client approval (no login: the single-use token is the capability) --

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
            return page(
                "Link expired",
                "<p class='error'>This approval link has expired (72 hours). Ask the builder for a new one.</p>",
                status_code=410,
            )
        return page("Approve request #%d" % link["request_id"], approval_page_body(link, token))

    @app.post("/approve/{token}")
    def approve_submit(token: str, decision: str = Form("")):
        value = (decision or "").strip().lower()
        if value not in store.LINK_DECISIONS:
            return page(
                "Choose an option",
                "<p class='error'>Decision must be approved or rejected. Nothing was changed.</p>",
                status_code=400,
            )
        conn = db()
        try:
            try:
                link = store.claim_link(conn, token, value, settings.clock())
            except store.LinkNotFound:
                return page("Invalid link", "<p class='error'>This approval link is not valid.</p>", status_code=404)
            except store.LinkExpired as exc:
                return page(
                    "Link expired",
                    "<p class='error'>This approval link has expired (72 hours). Nothing was changed.</p>",
                    status_code=410,
                )
            except store.LinkUsed as exc:
                used = exc.link or {}
                return page(
                    "Already decided",
                    "<p class='error'>This link has already been used (%s at %s). Nothing was changed.</p>"
                    % (esc(used.get("link_decision")), esc(used.get("decided_at"))),
                    status_code=410,
                )
            req = store.get_request(conn, link["project_id"], link["request_id"])
            decision_info = {
                "decision": value,
                "decided_at": link["decided_at"],
                "project_name": link["project_name"],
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
                    result = {"status": "failed", "file_id": None, "name": None, "error": "evidence upload error: %s" % exc}
            store.record_evidence(
                conn,
                link["request_id"],
                result.get("status") or "failed",
                result.get("file_id"),
                result.get("name"),
                result.get("error"),
            )
        finally:
            conn.close()
        word = "Approval" if value == "approved" else "Rejection"
        status = result.get("status")
        if status == "uploaded":
            ev_text = "uploaded to Box (name %s, file id %s)" % (result.get("name"), result.get("file_id"))
        elif status == "not_configured":
            ev_text = "not uploaded to Box: Box gateway/folder not configured (%s)" % (result.get("error") or "")
        else:
            ev_text = "Box upload failed: %s" % (result.get("error") or "unknown error")
        body = (
            "<h2>%s recorded</h2>"
            "<p>Request #%d &mdash; %s.</p>"
            "<p class='amount'>Amount: %s</p>"
            "<p>Evidence: %s</p>"
            "<p class='muted'>This single-use link is now spent; opening or re-sending it shows 'already used'.</p>"
        ) % (
            word,
            link["request_id"],
            esc(link["project_name"]),
            esc(_amount_text(link.get("amount_kobo"))),
            esc(ev_text),
        )
        return page("%s recorded" % word, body, status_code=200)

    return app
