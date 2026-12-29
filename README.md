# Oga Said

**A builder's voice note becomes a priced, client-approved variation — with the evidence already in Box.**

On a Nigerian building site the extras are spoken, not written: *"Client wants 15 box floor tile extra."* Oga Said hears that note, prices it against the signed BOQ, lets the builder check it, sends the client a single-use approval link, and files the audio, transcript, price and decision in Box — before the tiles are ordered.

- **Live app:** https://fierce-amber-dragon-cam6c.sprites.app/builder/login — builder passcode submitted separately, never stored in this repo.
- **Public demo (no passcode):** https://fierce-amber-dragon-cam6c.sprites.app/try — upload one voice note against a made-up sample BOQ; nothing is saved or sent.
- **Judging without the passcode:** open `/try`, read the code and tests, and reproduce everything offline with the commands at the end.

## Proof first

| Proof | Date (UTC) | Live / Offline | Exact result |
| - | - | - | - |
| Full automated test suite, final code | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **280/280 OK**, exit 0 — local venv (246.857 s), Sprite `.venv` **280/280 OK** (22.843 s); plain `py -3`: 195 OK + 85 web tests skipped, exit 0 |
| Live E2E #4 — final build, scripted, sanitized | 2026-12-29 | **Live** Deepgram + Gemini + Pinecone + Box | **60/60 checks PASS**, exit 0 — details below |
| Deploy + restart of the final build | 2026-12-29 00:50:26 | **Live** Sprite systemd | active, `MainPID=2428`, `NRestarts=0`; local login 200, external login 200, external `/try` 200, `/static/recorder.js` 200 |
| Earlier live runs | 2026-12-26/27/28 | **Live** | TTS kill test **10/10**; real Nigerian voice **8/10**; Pinecone vs keyword **9/9 hit@1** each, top-1 agree **10/10**; Box folder proof + upload **HTTP 201**; Live E2E #1–#3 (core, Pinecone-first, builder-feedback build **28/28**); SIGKILL recovery → new PID in ~2 s |
| Users / revenue | 2026-12-28 | Field feedback (role-only, no names) | **10 builders replied, 8 completed approval/rejection, 1 stopped, 1 dashboard-only; stated WTP ₦2,000–15,000/month; zero paying users, zero revenue** |

**Live E2E #4 (project `8df053ed0526`, sanitized script `runs/e2e_submission.py`, 3 voice calls):**
- CSV BOQ preview (nothing saved) → confirm 5 lines, NGN 3,168,000.00.
- Request #5 (`case01.m4a`): `MORE_OF_ITEM`, socket outlet 2 extra, NGN 37,000.00, `search_engine=pinecone` no fallback. Transcript edited to `"we no need sockets again, comot 5"` → `UNSURE`, unpriced, never sent; restored → NGN 37,000.00 again. Send → resend: old link **410** on GET and POST, new link works.
- Client page: brand "Chinedu Builders Ltd", transcript and internal reason hidden, `Your name` required (POST without name → **400**), optional voice-note audio **200** `audio/mp4`; GET page/audio never approves. Approve as "Ada Client" → receipt `.txt`/`.pdf` with "Decided by: Ada Client", Box zip `oga-said-8df053ed0526-request-5-approved.zip` (file id `2685164858346`), replay **410**.
- Request #6 (`case05.m4a`): `MORE_OF_ITEM`, floor tiles 15 extra, NGN 247,500.00. Action `"do not add floor tiles"` → `UNSURE`; transcript `"comot 5 floor tiles again"` → `UNSURE` (`'comot' in the transcript`). Item `"tiles"` 45 total → `UNSURE` (matches lines 2 and 3); pick of a non-shown line → **400**; pick "Floor tiles 600x600" → `MORE_OF_ITEM`, excess 5 = NGN 82,500.00, draft.
- **Cumulative ledger:** sockets "make it 10 total" → `IN_SCOPE`, **NGN 0.00** ("within the covered quantity 10 (BOQ 8 + approved extras 2)"), send refused **409**, no link; "12 total" → `MORE_OF_ITEM`, excess 2 = NGN 37,000.00 only. Approve as "Ada Client" → Box zip `oga-said-8df053ed0526-request-6-approved.zip` (file id `2685164968446`). Dashboard: **Original BOQ 3,168,000.00 + Approved Extras 74,000.00 = New Contract Sum 3,242,000.00**.
- Public `/try`: page 200 with sample BOQ and limits, no login; POST `case05.m4a` → `MORE_OF_ITEM`, line 2 Floor tiles 600x600, **NGN 270,000.00**, no session cookie, DB row counts unchanged, temp files removed.

Attempt 1 of E2E #4 (project `dd7d3eb98980`) returned **502** on the first voice upload (transient gateway error); a direct sanitized gateway diagnostic right after returned `TRANSCRIBE_OK`, `EXTRACT_OK`; the retry above passed 60/60.

### Lower-priority proof: 1000 stubbed cases (offline)

- **1000 stubbed cases — 1000/1000 PASS, 0 failed, exit 0** (`volume_test.py`, 2026-12-29T01:19:11Z, seed 20261228, rerun on the final code): rules `R 300`, matching `M 110`, kobo `K 120`, security/links `S 130`, auth/isolation `A 160`, injection/XSS `I 120`, pipeline/UI `P 60`. Deterministic stubbed cases (fake voice/evidence/Pinecone, real FastAPI + SQLite on 127.0.0.1): **no live API calls**, so this is not live-voice accuracy.
- Earlier runs (2026-12-27 23:26Z and 2026-12-28 01:36Z) were also 1000/1000 PASS, exit 0. Artifacts and SHA-256 hashes: [`docs/proofs.md`](docs/proofs.md) §6.

Full tables, errata, artifacts and reproduction steps: [`docs/proofs.md`](docs/proofs.md).

## Builder validation (role-only, no names)

**10 builders replied, 8 completed approval/rejection, 1 stopped before the client link, 1 dashboard-only; stated willingness to pay ₦2,000–15,000 per month; zero paying users, zero revenue.** This is self-reported field feedback, not usage data; no names, business names or contact details are kept.

- **Main pains reported:** verbal extras agreed on site; unpaid or argued variations cited at ₦65,000–520,000.
- **Main requests (all built):** in-app recording, `.csv`/`.xlsx` BOQ preview import, WhatsApp share, branded receipts, approved-extras total, Pidgin/trade-slang handling.

## What changed in the final pre-submission build (2026-12-29)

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
4. **BOQ search** — Pinecone first, project-scoped, top 3; any error/timeout/empty result falls back to keyword search and the card says which engine answered.
5. **Decision in code** — `MORE_OF_ITEM` / `NEW_ITEM` / `IN_SCOPE` / `UNSURE`, money in integer kobo; the model never sets a price. Totals measure against BOQ qty + approved extra qty; removal wording returns `UNSURE`.
6. **Review, edit, pick, price** — plain-words card, editable fields and transcript, pick from shown BOQ lines, custom rate + optional fee; drafts only.
7. **Send, approve, evidence** — single-use 72 h link (only its SHA-256 hash is stored), WhatsApp share, GET never approves, client name required, replay/expiry → 410; a zip with audio, transcript, price, decision and manifest goes to Box, retryable if the upload failed.

## Honest limits

- **Real-voice accuracy is 8/10 on n=10** (recorded 2026-12-27; both misses came from the transcript, not tuned since).
- **No paying users, no revenue.** The 10-builder validation is self-reported, role-only feedback; the new fixes were tested offline and in one live E2E, not re-tested with those builders.
- **Rate limits are in-memory and per-process** — a Sprite restart resets them; the right-most `X-Forwarded-For` entry is trusted because the platform edge appends the real client address.
- **Single shared builder passcode**, no per-user accounts, no CSRF tokens (mitigated by `SameSite=Lax` and POST-only mutations).
- **Cold boot untested**; kill/restart recovery was proven with SIGKILL and `systemctl restart`.
- **Live coverage** = E2E #1–#4. Reject, expiry by the clock, Box-failure retry, login lockout and 413 are covered by offline tests with fakes/stub gateways (the 60-check E2E covers approve, hidden transcript/reason, name required, audio route, resend, pick, edit, ledger, `/try`).
- **In-app recording was not tested on a real phone microphone**; the live E2E used uploaded real voice recordings.
- **The Try demo spends real Deepgram/Gemini quota** (bounded by its hourly limits); **Pinecone indexing is asynchronous** (a note uploaded immediately after BOQ import may fall back to keyword search).
- **Receipts are plain** (stdlib text + ASCII-only PDF, no logo); **WhatsApp share** only opens the `wa.me` composer; **custom rates/fees** are entered by the builder.
- **Private data is not in this repo**: real recordings, SQLite data, uploads, `runs/`, gateway URLs, folder settings and the passcode are excluded.

## Tech, repo map, reproduce (last)

Python 3.12 local / 3.14 on Sprite; FastAPI + uvicorn + SQLite; server-rendered HTML with one static script (`static/recorder.js`, strict CSP); stdlib-only connector client, `.xlsx` reader and PDF writer. External services only through Sprites connectors: Deepgram `nova-3`, Gemini `gemini-3.5-flash-lite`, Pinecone 2026-10 Documents API, Box upload. Deployed as one systemd unit on Sprite `fierce-amber-dragon` (port 8080, secrets only in a 0600 `service.env` outside the repo).

| path | what it is |
| - | - |
| `app.py` | login/sessions/limits, dashboard totals, BOQ preview+confirm, recorder UI, review card/edit/pick/price, send/resend, `/try` demo, approval page + audio, receipts, retry evidence |
| `rules.py`, `compare.py`, `keyword_search.py`, `money.py`, `boq.py` | deterministic matching + aliases, decision rules (ledger, removal, units), kobo math, BOQ parsing |
| `store.py`, `evidence.py`, `receipt.py`, `gateway.py` | SQLite storage (hashed tokens, extras ledger, client name), evidence zip + Box upload, text/PDF receipts, connector client |
| `boq_search.py`, `pinecone_search.py`, `static/recorder.js` | Pinecone-first search with keyword fallback, hold-to-record script |
| `volume_test.py`, `tests/` | 1000-case offline/stubbed harness; 280 offline tests (35 new for this build in `tests/test_submission_fixes.py`) |
| `docs/proofs.md`, `deploy/oga-said.service` | every run with dates, labels, counts, hashes; systemd unit (no secrets) |

```bash
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"   # 280 tests, exit 0
py -3 -m unittest discover -s tests -p "test_*.py"                        # 195 OK + 85 skipped, exit 0
./.venv/Scripts/python.exe volume_test.py --out-dir runs                  # 1000/1000 PASS, exit 0
```
