# Oga Said

**A builder's voice note becomes a priced, client-approved variation — with the evidence already in Box.**

On a Nigerian building site the extras are spoken, not written: *"Client wants 15 box floor tile extra."* Oga Said hears that note, prices it against the signed BOQ, lets the builder check it, sends the client a single-use approval link, and files the audio, transcript, price and decision in Box — before the tiles are ordered.

- **Live app:** https://fierce-amber-dragon-cam6c.sprites.app/builder/login — builder passcode submitted separately, never stored in this repo.
- **Public demo (no passcode):** https://fierce-amber-dragon-cam6c.sprites.app/try — upload one voice note against a made-up sample BOQ; nothing is saved or sent.
- **Judging without the passcode:** open `/try`, read the code and tests, and reproduce everything offline with the commands at the end.

## Proof first

| Proof | Date (UTC) | Live / Offline | Exact result |
| - | - | - | - |
| Full automated test suite + 1000-case rerun, final code | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **305/305 OK**, exit 0 — local venv (344.311 s), Sprite `.venv` **305/305 OK** (27.814 s); plain `py -3`: 206 OK + 99 web tests skipped (10.338 s), exit 0; `volume_test.py` **1000/1000 PASS**, 0 failed, exit 0 (2026-12-29T02:47:43Z) |
| Live E2E #5 — financial-correctness + judge-demo build, scripted, sanitized | 2026-12-29 02:32:57–02:33:34 | **Live** Deepgram + Gemini + Pinecone + Box | **83/83 checks PASS**, exit 0 on attempt 3 (project `7e6ef9e955c0`) — details below; attempt 1 hit a transient 502 on the 2nd voice upload, attempt 2 (82/83) exposed the old sample-clip wording, fixed by a new sample clip |
| Deploy + restart of the final build | 2026-12-29 02:32:39 | **Live** Sprite systemd | active, `MainPID=3427`, `NRestarts=0`; local login 200, external login 200, external `/try` 200, `/static/recorder.js` 200 |
| Earlier live runs | 2026-12-26/27/28 + 2026-12-29 01:04 | **Live** | TTS kill test **10/10**; real Nigerian voice **8/10**; Pinecone vs keyword **9/9 hit@1** each, top-1 agree **10/10**; Box folder proof + upload **HTTP 201**; Live E2E #1–#4 (core, Pinecone-first, builder-feedback build **28/28**, pre-submission build **60/60**); SIGKILL recovery → new PID in ~2 s |
| Users / revenue | 2026-12-28 | Field feedback (role-only, no names) | **10 builders replied, 8 completed approval/rejection, 1 stopped, 1 dashboard-only; stated WTP ₦2,000–15,000/month; zero paying users, zero revenue** |

**Live E2E #5 (project `7e6ef9e955c0`, sanitized script `runs/e2e_submission.py`, 5 voice calls, 2 Box uploads):**
- **CSRF:** login sets the `oga_csrf` cookie; the builder page carries the hidden token; a builder POST and a multipart BOQ upload without the token → **403 Security check failed**, nothing changed.
- CSV BOQ preview (nothing saved) → confirm 5 lines, NGN 3,168,000.00.
- Request #11 (`case01.m4a`): `MORE_OF_ITEM`, socket outlet 2 extra, NGN 37,000.00, `search_engine=pinecone` no fallback; "Let the client hear the voice note" is **off by default**. Transcript `"we no need sockets again, comot 5"` → `UNSURE`, never sent; action `"We go use five bags less"` → `UNSURE`, unpriced; 5001-char edit → **400**; restored → NGN 37,000.00. Send → resend: old link **410** on GET and POST, both link rows `audio_share=0`.
- Client page: brand "Chinedu Builders Ltd", transcript and reason hidden, `Your name` required (POST without name → **400**), **no** audio player (route **404**), GET never approves. Approve as "Ada Client" → receipts `.txt`/`.pdf` (1,471 bytes), Box zip `oga-said-7e6ef9e955c0-request-11-approved.zip` (file id `2685298603124`), replay **410**; edit and resend after approval → refused.
- Request #12 (`case05.m4a`): `MORE_OF_ITEM`, floor tiles 15 extra, NGN 247,500.00. Removal action / `"comot 5 floor tiles again"` → `UNSURE`; `"tiles"` 45 total → `UNSURE` (matches lines 2 and 3); non-shown pick → **400**; pick "Floor tiles 600x600" → excess 5 = NGN 82,500.00. "make it 10 total" → `IN_SCOPE`, NGN 0.00, not sendable; "12 total" → `MORE_OF_ITEM`, excess 2 = NGN 37,000.00. **Send with audio sharing on** → sent page and card say the client can play the voice note; client page shows "Voice note (optional)", `/approve/<link>/audio` → **200** `audio/mp4` 91,998 bytes; GET never approves. Approve as "Ada Client" → Box zip `oga-said-7e6ef9e955c0-request-12-approved.zip` (file id `2685301125034`).
- **Pending-total + stale price (the double-billing fix, live):** Request #13 (`case01.m4a`) edited to "12 total" → `MORE_OF_ITEM` excess 2 = NGN 37,000.00, draft. Its send while #12 was waiting → **409 Send refused** ("request #12 is already waiting for the client's decision on BOQ line 1; only one total-quantity request per BOQ line can be waiting at a time"). After #12 was approved (extras 2 → 4), sending #13 → **409 Price changed** ("was NGN 37,000.00, now NGN 0.00"), nothing sent, draft refreshed to `IN_SCOPE` NGN 0.00 ("within the covered quantity 12 (BOQ 8 + approved extras 4)"), kept as draft, no link, not sendable. Final dashboard: **Original BOQ 3,168,000.00 + Approved Extras 74,000.00 = New Contract Sum 3,242,000.00**.
- Public `/try`: upload `case05.m4a` → `MORE_OF_ITEM`, NGN 270,000.00, plain words, client-card and receipt previews, no internal codes, no cookies, DB row counts unchanged, temp dir empty. **Sample button** (new clip) → `MORE_OF_ITEM`, line 2 Floor tiles 600x600, **NGN 270,000.00**, client-card preview ("Sample Builders Ltd (demo)") and receipt preview ("Decided by: Sample Client (made-up)", "Amount: NGN 270,000.00"), no cookie, nothing saved.

Attempt 1 of E2E #5 (project `b8f9d907a3f2`) passed 48/49 checks up to request 7's approval and Box upload (file id `2685287540680`), then the 2nd voice upload returned **502** (transient gateway error; no product change). Attempt 2 (project `c213079dc420`) passed **82/83**: the only failure was `try_sample_result` — live Deepgram transcribed the old sample clip as "We need 15 boxes of floor tiles for the living room." and Gemini read the quantity type as unclear, so the demo showed "not clear enough to price safely", no price and no previews. Fixed by replacing `static/sample-voice.wav` with a clip that says "Client wants fifteen extra boxes of floor tiles for the living room." (same Windows SAPI TTS, regenerated by `tools/make_audio.ps1`), updating the `/try` copy and the tests; attempt 3 passed 83/83.

### Lower-priority proof: 1000 stubbed cases (offline)

- **1000 stubbed cases — 1000/1000 PASS, 0 failed, exit 0** (`volume_test.py`, 2026-12-29T02:47:43Z, seed 20261228, rerun on the final code): rules `R 300`, matching `M 110`, kobo `K 120`, security/links `S 130`, auth/isolation `A 160`, injection/XSS `I 120`, pipeline/UI `P 60`. Deterministic stubbed cases (fake voice/evidence/Pinecone, real FastAPI + SQLite on 127.0.0.1): **no live API calls**, so this is not live-voice accuracy.
- Earlier runs (2026-12-27 23:26Z, 2026-12-28 01:36Z, 2026-12-29 01:19Z, 02:25Z and 02:47Z) were also 1000/1000 PASS, exit 0. Artifacts and SHA-256 hashes: [`docs/proofs.md`](docs/proofs.md) §6.

Full tables, errata, artifacts and reproduction steps: [`docs/proofs.md`](docs/proofs.md).

## Builder validation (role-only, no names)

**10 builders replied, 8 completed approval/rejection, 1 stopped before the client link, 1 dashboard-only; stated willingness to pay ₦2,000–15,000 per month; zero paying users, zero revenue.** This is self-reported field feedback, not usage data; no names, business names or contact details are kept.

- **Main pains reported:** verbal extras agreed on site; unpaid or argued variations cited at ₦65,000–520,000.
- **Main requests (all built):** in-app recording, `.csv`/`.xlsx` BOQ preview import, WhatsApp share, branded receipts, approved-extras total, Pidgin/trade-slang handling.

## What changed in the financial-correctness + judge-demo build (Phase 3, 2026-12-29)

1. **Total-quantity drafts can never bill twice** — the price is recomputed against the approved extras (BOQ qty + approved extra qty per line) **in the same DB transaction** when the builder sends and again when the client approves. If the amount changed, the send is refused (**409 Price changed**, nothing sent) and the draft is updated for the builder to re-check and resend; the approval is refused (**409 Not approved — the price changed**, nothing approved, nothing charged), the link is cancelled and the request goes back to draft. Only **one pending total-quantity request per BOQ line** can wait for a client decision at a time (a second send → **409 Send refused**); a rejected or expired request frees the slot. Edit, pick, price, resend and send after a decision are refused.
2. **Gateway errors are sanitized everywhere** — no connector URL, internal address, connection id, bearer/API key or provider response body reaches a page, a DB row or a log line (`[gateway]`, `[address]`, `[connection]`, `[redacted]` placeholders, ≤ 300 chars). Pinecone fallback reasons and Box evidence errors are stored masked too.
3. **More removal phrases → `UNSURE`, never charged** — "We go use five bags less", "Forget the five bags of cement", "Make we no buy that five bags cement", "Oga say we no add two sockets again" count as deduction wording in **both** the extracted action and the raw transcript: `UNSURE`, no amount, not sendable.
4. **Public `/try` sample button + previews** — "Use the sample voice note" runs a built-in synthetic clip (`static/sample-voice.wav`: a client asks for fifteen extra boxes of floor tiles for the living room; the clip says "extra" so the live extractor prices it as an addition rather than an unclear quantity), shows the decision in plain words (no internal codes or raw timestamps), a preview of the client approval card and a preview of the receipt the client would get. Nothing is saved or sent.
5. **Client audio sharing is the builder's choice** — checkbox on the send form ("Let the client hear the voice note (optional)"), **off by default**, stated clearly on the sent and decided cards; the client page shows the player only when the builder chose on, `/approve/<link>/audio` answers **404** otherwise, and the written transcript is never shown.
6. **CSRF tokens on builder POSTs** — every builder POST (multipart uploads, send, resend, logout, edits, picks, pricing) needs the per-session token that matches the `oga_csrf` cookie; missing, wrong or another session's token → **403 Security check failed**, nothing changed. Client approval links, receipts and `/try` need no token.
7. **Pinecone wording** — search returns BOQ **suggestions** (top 3); code rules decide the match and the price. Validation wording kept exactly: 10 builders replied, 8 completed approval/rejection, 1 stopped, 1 dashboard-only, WTP stated, zero paying users/revenue.

## What changed in the final pre-submission build (Phase 2, 2026-12-29)

1. **No double billing** — approved extras count toward the covered quantity (BOQ qty + approved extra qty per line, cumulative). 8 contracted sockets + 2 approved extra + "make it 10 total" → `IN_SCOPE`, NGN 0.00; "12 total" charges only the 2 over 10.
2. **Matching** — "box floor tile" matches "Floor tiles 600x600"; "6 inch blocks" matches "Six inch sandcrete blocks" (packaging words stripped, number words and Pidgin/trade aliases handled).
3. **Removal / Pidgin wording** — "we no need cement again, comot 5", "return 5 bags", "do not add", "stop adding" in the **action or the transcript** → `UNSURE` deduction prompt, never priced as extra.
4. **Units** — pieces/pc/pcs/nos/no/num/number/each/unit accepted for countable BOQ items; a true mismatch (bag vs trip, box, kg, length, piece) stays `UNSURE`.
5. **Builder correction** — edit quantity/type/unit/action **and transcript** (≤ 5000 chars) on a draft and re-check; pick one of the shown top-3 BOQ lines ("Use this line"); custom rate + rework/chasing fee for `NEW_ITEM`. Every correction re-runs code rules and stays a draft — **never auto-sent**.
6. **Public Try demo** (`/try`, no passcode) — same voice pipeline and code rules against a sample made-up BOQ; nothing saved or sent; limits 3 tries/hour/visitor, 30/hour in total, 5 MB per file, 413 on oversized uploads, **429** when limited.
7. **Client approval page** — builder/company name as the brand, client must enter a name (1–100 chars) before Approve/Reject, raw transcript and internal reason hidden, optional voice-note playback (`/approve/<link>/audio`), 72 h single-use link.
8. **Resend + retry** — resend creates a new link and cancels the old one (old link 410); failed/not-configured Box evidence can be retried after the decision without changing it.
9. **Limits** — login blocked for 15 min after 10 wrong passcodes (right-most `X-Forwarded-For` used), request body limit 25 MB → 413, BOQ/audio upload limits, `Secure` cookie flag behind HTTPS.
10. **Kept from the builder-feedback build** — hold-to-record voice note (upload fallback), CSV/XLSX BOQ preview+confirm, WhatsApp share link, branded text + PDF receipts after the decision, and Original BOQ + Approved Extras = New Contract Sum.

## How it works

1. **Builder login** — passcode only, `HttpOnly`/`SameSite=Lax`/`Secure`-behind-HTTPS session cookie, 12 h sliding session; 10 wrong attempts per 15 min per IP → 429.
2. **BOQ import** — `.csv` or `.xlsx`, whole-file validation, preview with line count + total, nothing saved until Confirm.
3. **Voice note** — hold-to-record or upload; Deepgram `nova-3` transcribes, Gemini `gemini-3.5-flash-lite` extracts fixed JSON at temperature 0. Transcript and CSV text are data, never instructions.
4. **BOQ suggestions** — Pinecone returns the closest BOQ lines (top 3, project-scoped) as suggestions only; any error/timeout/empty result falls back to keyword search and the card says which engine answered. **Code rules decide the match and the price** (`rules.decide` over the project's SQLite BOQ); neither the model nor the search engine ever sets a price.
5. **Decision in code** — `MORE_OF_ITEM` / `NEW_ITEM` / `IN_SCOPE` / `UNSURE`, money in integer kobo; the model never sets a price. Totals measure against BOQ qty + approved extra qty; removal wording returns `UNSURE`.
6. **Review, edit, pick, price** — plain-words card, editable fields and transcript, pick from shown BOQ lines, custom rate + optional fee; drafts only.
7. **Send, approve, evidence** — single-use 72 h link (only its SHA-256 hash is stored), WhatsApp share, GET never approves, client name required, replay/expiry → 410; the price is re-checked against the approved extras in the same DB transaction at send and again at approval, and a changed amount is refused (never sent, never approved); a zip with audio, transcript, price, decision and manifest goes to Box, retryable if the upload failed.

## Honest limits

- **Real-voice accuracy is 8/10 on n=10** (recorded 2026-12-27; both misses came from the transcript, not tuned since).
- **No paying users, no revenue.** The 10-builder validation is self-reported, role-only feedback; the new fixes were tested offline and in one live E2E, not re-tested with those builders.
- **Rate limits are in-memory and per-process** — a Sprite restart resets them; the right-most `X-Forwarded-For` entry is trusted because the platform edge appends the real client address.
- **Single shared builder passcode**, no per-user accounts; every builder POST form carries a per-session CSRF token (double-submit cookie bound to the session hash), so a page without the token changes nothing.
- **Cold boot untested**; kill/restart recovery was proven with SIGKILL and `systemctl restart`.
- **Live coverage** = E2E #1–#5. Reject, expiry by the clock, Box-failure retry, login lockout, 413, near-simultaneous sends/approvals and edit-after-approval are covered by offline tests with fakes/stub gateways (the 83-check E2E covers CSRF refusals, approve, hidden transcript/reason, name required, audio off-by-default and on-when-chosen, resend, pick, edit, ledger, pending-total refusal, stale-price refusal, `/try` upload and sample).
- **In-app recording was not tested on a real phone microphone**; the live E2E used uploaded real voice recordings.
- **The Try demo spends real Deepgram/Gemini quota** (bounded by its hourly limits); **Pinecone indexing is asynchronous** (a note uploaded immediately after BOQ import may fall back to keyword search). The built-in sample clip is synthetic Windows SAPI TTS and says "extra" on purpose: an earlier wording ("We need fifteen boxes of floor tiles...") was read live as an unclear quantity type and showed no price.
- **Receipts are plain** (stdlib text + ASCII-only PDF, no logo); **WhatsApp share** only opens the `wa.me` composer; **custom rates/fees** are entered by the builder.
- **Private data is not in this repo**: real recordings, SQLite data, uploads, `runs/`, gateway URLs, folder settings and the passcode are excluded.

## Tech, repo map, reproduce (last)

Python 3.12 local / 3.14 on Sprite; FastAPI + uvicorn + SQLite; server-rendered HTML with one static script (`static/recorder.js`, strict CSP); stdlib-only connector client, `.xlsx` reader and PDF writer. External services only through Sprites connectors: Deepgram `nova-3`, Gemini `gemini-3.5-flash-lite`, Pinecone 2026-10 Documents API, Box upload. Deployed as one systemd unit on Sprite `fierce-amber-dragon` (port 8080, secrets only in a 0600 `service.env` outside the repo).

| path | what it is |
| - | - |
| `app.py` | login/sessions/limits, dashboard totals, BOQ preview+confirm, recorder UI, review card/edit/pick/price, send/resend, `/try` demo, approval page + audio, receipts, retry evidence |
| `rules.py`, `compare.py`, `keyword_search.py`, `money.py`, `boq.py` | deterministic matching + aliases, decision rules (ledger, removal, units), kobo math, BOQ parsing |
| `store.py`, `evidence.py`, `receipt.py`, `gateway.py` | SQLite storage (hashed tokens, extras ledger, client name), evidence zip + Box upload, text/PDF receipts, connector client |
| `boq_search.py`, `pinecone_search.py`, `static/recorder.js`, `static/sample-voice.wav` | Pinecone-first search with keyword fallback, hold-to-record script, built-in `/try` sample clip (synthetic TTS) |
| `volume_test.py`, `tests/` | 1000-case offline/stubbed harness; 305 offline tests (35 in `tests/test_submission_fixes.py`, 25 in `tests/test_phase3.py`) |
| `tools/make_audio.ps1`, `docs/proofs.md`, `deploy/oga-said.service` | regenerates the synthetic clips incl. the sample clip; every run with dates, labels, counts, hashes; systemd unit (no secrets) |

```bash
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"   # 305 tests, exit 0
py -3 -m unittest discover -s tests -p "test_*.py"                        # 206 OK + 99 skipped, exit 0
./.venv/Scripts/python.exe volume_test.py --out-dir runs                  # 1000/1000 PASS, exit 0
```
