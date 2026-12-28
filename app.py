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
MAX_CSV_BYTES = boq.MAX_BOQ_CSV_BYTES
MAX_XLSX_BYTES = boq.MAX_BOQ_XLSX_BYTES
MAX_AUDIO_BYTES = 20 * 1024 * 1024
PENDING_TTL_MINUTES = 30
PENDING_KEEP_MINUTES = 60
RECORDER_JS = PROJECT_ROOT / "static" / "recorder.js"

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


def _fee_text(fee_kobo) -> str:
    if isinstance(fee_kobo, int) and not isinstance(fee_kobo, bool) and fee_kobo > 0:
        return format_kobo(fee_kobo)
    return "none"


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
    brand = "<h2>%s</h2>" % esc(company) if company else ""
    rows = []
    if company:
        rows.append(("Company", company))
    rows.extend([
        ("Project", link.get("project_name")),
        ("Work claimed", item),
        ("Matched BOQ line", ("line %s: %s" % (link.get("matched_line_no"), link.get("matched_description"))) if link.get("matched_line_no") else "none (new item)"),
        ("Billable quantity", qty_line),
        ("Unit rate", format_kobo(link["unit_rate_kobo"]) if isinstance(link.get("unit_rate_kobo"), int) else "not set"),
        ("Rework/chasing fee", _fee_text(link.get("fee_kobo"))),
        ("Amount", _amount_text(link.get("amount_kobo"))),
        ("What was said", link.get("transcript") or "(empty)"),
        ("Builder's note on the decision", link.get("reason")),
        ("Requested at", link.get("request_created_at") or link.get("link_created_at")),
        ("Link sent at", link.get("link_created_at")),
        ("Link expires", link.get("link_expires_at")),
    ])
    return (
        "%s<h2>Approve extra work? Request #%d</h2>"
        "<p>Please check the work and amount below, then choose <strong>Approve</strong> or <strong>Reject</strong>.</p>"
        "<div class='card'>%s</div>"
        "<p class='muted'>Opening this page does not approve anything. "
        "Choose below. This single-use link expires %s and can be used once. "
        "A receipt can be downloaded after you choose.</p>"
        "<form method='post' action='/approve/%s'>"
        "<button type='submit' name='decision' value='approved' class='big'>Approve</button>"
        "<button type='submit' name='decision' value='rejected' class='big'>Reject</button>"
        "</form>"
    ) % (
        brand,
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
    pending_dir = data_dir / "pending"
    pending_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "oga_said.sqlite3"
    store.init_db(db_path)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings

    def db():
        return store.connect(db_path)

    def cookie_secure(request: Request) -> bool:
        proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
        return proto == "https" or request.url.scheme == "https"

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Content-Security-Policy", CSP)
        response.headers.setdefault("Cache-Control", "no-store")
        path = request.url.path
        token = request.cookies.get(SESSION_COOKIE)
        if token and path not in ("/builder/login", "/builder/logout") and not path.startswith(
            ("/approve/", "/receipt/", "/static/")
        ):
            conn = db()
            try:
                now = settings.clock()
                if store.session_valid(conn, token, now):
                    store.touch_session(conn, token, now)
                    response.set_cookie(
                        SESSION_COOKIE,
                        token,
                        max_age=store.SESSION_TTL_HOURS * 3600,
                        httponly=True,
                        samesite="lax",
                        path="/",
                        secure=cookie_secure(request),
                    )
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
            secure=cookie_secure(request),
        )
        return response

    @app.get("/static/recorder.js")
    def recorder_script():
        try:
            source = RECORDER_JS.read_bytes()
        except OSError:
            return Response("not found", status_code=404, media_type="text/plain")
        return Response(source, media_type="application/javascript")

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
            "<label>Project name <input name='name' maxlength='80' required></label><br>"
            "<label>Company name (shown on approval page and receipts) "
            "<input name='company_name' maxlength='100'></label><br>"
            "<button type='submit' class='big'>Create project</button></form>"
            "<form method='post' action='/builder/logout'><button type='submit'>Log out</button></form>"
        ) % rows
        return page("Builder", body)

    @app.post("/builder/projects")
    def create_project(request: Request, name: str = Form(""), company_name: str = Form("")):
        refused = guard(request, is_post=True)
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
    def set_company(request: Request, pid: str, company_name: str = Form("")):
        refused = guard(request, is_post=True)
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
        finally:
            conn.close()
        parts = [
            "<h2>Project: %s</h2><p class='muted'>Project id: %s</p>" % (esc(project["name"]), esc(pid)),
            "<form method='post' action='/builder/projects/%s/company'>"
            "<label>Company name (shown on approval page and receipts) "
            "<input name='company_name' maxlength='100' value='%s'></label> "
            "<button type='submit'>Save company name</button></form>"
            % (esc(pid), esc(project.get("company_name") or "")),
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
                "<form method='post' action='/builder/projects/%s/boq' enctype='multipart/form-data'>"
                "<input type='file' name='file' accept='.csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' required> "
                "<button type='submit' class='big'>Preview BOQ</button></form>"
                "<p class='muted'>Accept .csv and .xlsx. First row header: line_no,description,unit,qty,rate_ngn. "
                "You will see a preview before anything is saved.</p>" % esc(pid)
            )
        parts.append(
            "<h3>New voice note</h3>"
            "<div class='card'><form id='voice-form' method='post' action='/builder/projects/%s/requests' enctype='multipart/form-data'>"
            "<div class='recorder'>"
            "<button type='button' id='rec-btn' class='big'>Hold to record</button> "
            "<span id='rec-status' class='muted'>Hold the button and speak, or upload a file below.</span><br>"
            "<audio id='rec-audio' controls hidden></audio>"
            "</div>"
            "<label>Or upload a voice note file "
            "<input type='file' name='audio' id='audio-file' accept='audio/*' required></label><br>"
            "<button type='submit' class='big'>Upload voice note</button>"
            "</form></div>"
            "<script src=\"/static/recorder.js\" defer></script>" % esc(pid)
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
    def import_boq(request: Request, pid: str, file: UploadFile = File(...)):
        refused = guard(request, is_post=True)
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
            "<input type='hidden' name='pending' value='%s'>"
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
            esc(token),
            PENDING_TTL_MINUTES,
            esc(pid),
        )
        return page("BOQ preview", body, status_code=200)

    @app.post("/builder/projects/{pid}/boq/confirm")
    def confirm_boq(request: Request, pid: str, pending: str = Form("")):
        refused = guard(request, is_post=True)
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
                    "<form method='post' action='/builder/projects/%s/requests/%d/price'>"
                    "<label>Custom unit rate (NGN) <input name='unit_rate_ngn' inputmode='decimal' required></label><br>"
                    "<label>Rework/chasing fee (NGN, optional) <input name='rework_fee_ngn' inputmode='decimal'></label><br>"
                    "<button type='submit' class='big'>Set price</button></form>"
                    % (
                        esc(req["billable_qty"] or ""),
                        esc(extraction.get("unit") or "units"),
                        esc(pid),
                        req["id"],
                    )
                )
            if req["sendable"] and req["amount_kobo"] is not None:
                actions.append(
                    "<form method='post' action='/builder/projects/%s/requests/%d/send'>"
                    "<button type='submit' class='big'>Send to client for approval</button></form>"
                    % (esc(pid), req["id"])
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
                "<form method='post' action='/builder/projects/%s/requests/%d/edit'>" % (esc(pid), req["id"])
                + _field("Item / work (plain words)", "item", extraction.get("item"), " maxlength='200'")
                + _field("Quantity (number)", "quantity", extraction.get("quantity"), " inputmode='decimal' maxlength='30'")
                + "<label>Quantity is <select name='quantity_type'>%s</select></label><br>" % qtype_options
                + _field("Unit (bags, pieces, trips...)", "unit", extraction.get("unit"), " maxlength='40'")
                + _field("Where on site", "location", extraction.get("location"), " maxlength='120'")
                + _field("What was asked to do", "action", extraction.get("action"), " maxlength='300'")
                + _field("Who asked", "who_asked", extraction.get("who_asked"), " maxlength='120'")
                + "<button type='submit' class='big'>Save and re-check</button></form>"
                "<p class='muted'>Saving re-checks the BOQ rules and keeps this request as a draft. "
                "Nothing is sent automatically.</p>"
            )
            parts.append("<div class='card'><h3>Check or edit the details</h3>%s</div>" % edit_form)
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
    ):
        refused = guard(request, is_post=True)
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
            decision = rules.decide(edited, boq_lines)
            try:
                store.update_draft_decision(conn, pid, rid, extraction=edited, decision=decision)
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

    @app.post("/builder/projects/{pid}/requests/{rid}/price")
    def price_request(
        request: Request,
        pid: str,
        rid: int,
        unit_rate_ngn: str = Form(""),
        rework_fee_ngn: str = Form(""),
    ):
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
            project_name = project["name"]
            company_name = project.get("company_name") or ""
        finally:
            conn.close()
        base = str(request.base_url).rstrip("/")
        url = "%s/approve/%s" % (base, link["token"])
        share_who = ("%s (%s)" % (company_name, project_name)) if company_name else project_name
        share_text = (
            "Oga Said: please approve or reject this extra work for %s. "
            "Amount: %s. Single-use link (expires %s): %s"
            % (share_who, _amount_text(req.get("amount_kobo")), link["expires_at"], url)
        )
        wa_url = "https://wa.me/?text=" + urllib.parse.quote(share_text, safe="")
        body = (
            "<h2>Approval link created for request #%d</h2>"
            "<p>Send this single-use link to the client. It expires %s (72 hours) and works once.</p>"
            "<p class='amount'><a href='%s'>%s</a></p>"
            "<p><a class='share' href='%s' target='_blank' rel='noopener noreferrer'>Share on WhatsApp</a></p>"
            "<p class='muted'>This link is shown only now; only a hash is stored. "
            "Opening the link never approves &mdash; the client must press Approve or Reject.</p>"
            "<p><a href='/builder/projects/%s/requests/%d'>Back to review card</a></p>"
            % (rid, esc(link["expires_at"]), esc(url), esc(url), esc(wa_url), esc(pid), rid)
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
                "company_name": link.get("company_name") or "",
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
        receipt_links = (
            "<p><a href='/receipt/%s.txt'>Download text receipt</a> &nbsp; "
            "<a href='/receipt/%s.pdf'>Download PDF receipt</a></p>" % (esc(token), esc(token))
        )
        company = (link.get("company_name") or "").strip()
        brand = "<h2>%s</h2>" % esc(company) if company else ""
        body = (
            "%s<h2>%s recorded</h2>"
            "<p>Request #%d &mdash; %s.</p>"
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

    return app
