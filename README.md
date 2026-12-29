# Oga Said

**A builder's voice note becomes a priced, client-approved variation — with the evidence already in Box. Built for small builders everywhere, proven on a Nigerian building site.**

Small builders everywhere quote from a priced list — a BOQ, a contract, a priced schedule — and then agree extras the same way: spoken on site, in a voice note, in English or in the local trade slang. The paper trail comes later, if at all. Oga Said takes that voice note (*"Client wants 15 box floor tile extra."*, *"We need two tip of sharp sand for plaster."*), prices it against the BOQ in the BOQ's own unit, lets the builder check it, sends the client a single-use approval link, and files the audio, transcript, price and decision in Box — before the work starts.

- **The loop is general** — any small builder with a priced list needs "hear it → price it → client says yes → evidence kept". Nothing here depends on one country: matching handles English, Pidgin and trade slang, and money is NGN (integer kobo) today.
- **The proof is Nigerian** — 10 real builders replied to the pilot, real Nigerian site voice notes were recorded for the speech kill test (8/10), and every live end-to-end run used Nigerian building terms. Details in [Builder validation](#builder-validation-role-only-no-names) and [`docs/proofs.md`](docs/proofs.md).
- **Live app:** https://fierce-amber-dragon-cam6c.sprites.app/builder/login — builder passcode submitted separately, never stored in this repo.
- **Public demo (no passcode):** https://fierce-amber-dragon-cam6c.sprites.app/try — upload one voice note against a made-up sample BOQ; nothing is saved or sent.
- **Judging without the passcode:** open `/try`, read the code and tests, and reproduce everything offline with the commands at the end.

## Proof first

| Proof | Date (UTC) | Live / Offline | Exact result |
| - | - | - | - |
| Full automated test suite + 1000-case rerun, Phase 4 code | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **332/332 OK**, exit 0 — local venv (459.803 s), Sprite `.venv` **332/332 OK** (34.065 s); plain `py -3`: 217 OK + 115 web tests skipped (11.757 s), exit 0; `volume_test.py` **1000/1000 PASS**, 0 failed, exit 0 (2026-12-29T03:27:45Z) |
| Confusing-BOQ benchmark — Pinecone vs keyword, project-scoped, live Pinecone | 2026-12-29 | **Live** Pinecone (existing real-voice transcripts, no new voice calls) | **keyword 9/9 hit@1, 9/9 hit@3; Pinecone 8/9 hit@1, 9/9 hit@3**; top-1 agree 4/10, top-3 set agree 9/10; primary line at top-1: keyword 8/9, Pinecone 2/9 — exit 0 on attempt 2 (attempt 1: 10 s upsert gateway timeout, exit 3) |
| Phase 4 deploy + restart + live check | 2026-12-29 | **Live** Sprite systemd | active, `MainPID=3892`, `NRestarts=0`; external login 200, `/try` 200, `/static/recorder.js` 200, `/builder` + `/builder/evidence` 303 → login; authenticated read-only live check **16/16** (11 evidence records in the live DB, 2 for project `7e6ef9e955c0`) |
| Full automated test suite + 1000-case rerun, Phase 3 code | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **305/305 OK**, exit 0 — local venv (344.311 s), Sprite `.venv` **305/305 OK** (27.814 s); plain `py -3`: 206 OK + 99 web tests skipped (10.338 s), exit 0; `volume_test.py` **1000/1000 PASS**, 0 failed, exit 0 (2026-12-29T02:47:43Z) |
| Live E2E #5 — financial-correctness + judge-demo build, scripted, sanitized | 2026-12-29 02:32:57–02:33:34 | **Live** Deepgram + Gemini + Pinecone + Box | **83/83 checks PASS**, exit 0 on attempt 3 (project `7e6ef9e955c0`) — details below; attempt 1 hit a transient 502 on the 2nd voice upload, attempt 2 (82/83) exposed the old sample-clip wording, fixed by a new sample clip |
| Deploy + restart of the Phase 3 build | 2026-12-29 02:32:39 | **Live** Sprite systemd | active, `MainPID=3427`, `NRestarts=0`; local login 200, external login 200, external `/try` 200, `/static/recorder.js` 200 |
| Earlier live runs | 2026-12-26/27/28 + 2026-12-29 01:04 | **Live** | TTS kill test **10/10**; real Nigerian voice **8/10**; Pinecone vs keyword (8-line demo BOQ) **9/9 hit@1 and 9/9 hit@3** each, top-1 agree **10/10**; Box folder proof + upload **HTTP 201**; Live E2E #1–#4 (core, Pinecone-first, builder-feedback build **28/28**, pre-submission build **60/60**); SIGKILL recovery → new PID in ~2 s |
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
- Earlier runs (2026-12-27 23:26Z, 2026-12-28 01:36Z, 2026-12-29 01:19Z, 02:25Z and 02:47Z) were also 1000/1000 PASS, exit 0. Phase 4 rerun: see [`docs/proofs.md`](docs/proofs.md) §6.

Full tables, errata, artifacts and reproduction steps: [`docs/proofs.md`](docs/proofs.md).

## What Pinecone does here — and what the benchmark honestly shows

**Pinecone returns BOQ suggestions only (top 3). It never sets a match, a price or a decision.** The index `oga-said-boq` is a Pinecone 2026-10 **full-text (BM25) document index**, not an embedding model: each BOQ line is one document (`text`, `line_no`, `description`, `unit`, `project_id`, `_id = "<project_id>:<line_no>"`), searches are filtered by `project_id`, and the app falls back to keyword search (shared-token count) on any error, timeout or empty result. The card says which engine answered. The code rules decide the line and the price.

| Benchmark | BOQ | Cases | Keyword hit@1 | Keyword hit@3 | Pinecone hit@1 | Pinecone hit@3 |
| - | - | - | - | - | - | - |
| #1, 2026-12-27, live index, 8 made-up lines, 1 obvious match per phrase | `tests/boq-demo.csv` | 10 (9 with a target line + 1 empty control) | 9/9 | 9/9 | 9/9 | 9/9 |
| #2, 2026-12-29, live index, project-scoped, 20 made-up lines with near-duplicates (single vs double socket, 20mm vs 110mm pipe, sharp vs plaster sand, cement vs white cement, …) | `tests/boq-confusing.csv`, targets by hand in `tests/boq-confusing-targets.csv` | 10 (9 with target lines + 1 empty control) | 9/9 | 9/9 | 8/9 | 9/9 |

- **What hit@1 / hit@3 mean:** hit@1 = the first suggestion is one of the case's target lines; hit@3 = any of the top 3 is. "Target lines" are lines a builder would accept for that phrase (e.g. both `13A double socket outlet point` and `13A single socket outlet point` for case01's "sockets"); the *primary* line is the intended one, and primary-line hit@1 is reported separately because on near-duplicates the sibling can legitimately rank first (e.g. the single socket above the double socket).
- **Benchmark #1 hit a ceiling.** On an 8-line list where every transcript shares an obvious word with exactly one line, both engines scored 9/9 hit@1 and 9/9 hit@3 and agreed on top-1 in 10/10 cases (top-3 set in 10/10; the empty control "I will call you after lunch." returned nothing for both). A benchmark on which both engines are perfect **cannot separate them and is not evidence that Pinecone is better** — nor that keyword is better.
- **Benchmark #2 was built to break the ceiling** — same 10 real-voice transcripts, a made-up 20-line BOQ with near-duplicate lines, hand-labelled targets, project-scoped documents on the live index so no unrelated project rows can leak in. **Keyword scored higher than Pinecone here**: 9/9 vs 8/9 hit@1 (both 9/9 hit@3). Pinecone's one top-1 miss was case03 ("sharp sand for plaster"): BM25 put `Plaster sand` first (12.200) and `Sharp sand` second (6.307), so the target was still in the top 3. On the hand-picked primary line at top-1 it was keyword 8/9 vs Pinecone 2/9 — partly tie-breaking: keyword breaks score ties by the lower line number, and the primary line is the lower one in 8 of the 9 target cases. Exact per-case results and caveats: [`docs/proofs.md`](docs/proofs.md) §2.16.
- **Why keep Pinecone at all?** It is the primary suggestion engine because BM25 weights rare words above common ones, which is the usual way to rank longer price lists; the keyword fallback keeps the app working whenever Pinecone is down or its index is not ready. The benchmark is reported exactly as measured — on these two made-up BOQs keyword matched or beat Pinecone, so nothing here shows Pinecone is better.

## Builder validation (role-only, no names)

**10 builders replied, 8 completed approval/rejection, 1 stopped, 1 dashboard-only; stated willingness to pay ₦2,000–15,000 per month; zero paying users, zero revenue.** This is self-reported field feedback, not usage data; no names, business names or contact details are kept.

- **Main pains reported:** verbal extras agreed on site; unpaid or argued variations cited at ₦65,000–520,000.
- **Main requests (all built):** in-app recording, `.csv`/`.xlsx` BOQ preview import, WhatsApp share, branded receipts, approved-extras total, Pidgin/trade-slang handling.

## What changed in the Phase 4 build (2026-12-29)

1. **GitHub Actions tests workflow** — `.github/workflows/tests.yml` runs the full offline suite (real FastAPI + SQLite, fake gateways) **and** the 1000-case harness on Python 3.12 with `requirements.txt`, plus a no-install unit pass (web classes skip) on Python 3.14. No secrets, no gateway env vars: CI uses fakes only.
2. **Repo metadata + updated AGENTS.md** — `AGENTS.md` keeps the original PRODUCT and RULES word for word and now describes the built flow, where things live, and the pre-commit checks. The repo description and 18 topics are prepared in [`docs/repo-metadata.md`](docs/repo-metadata.md); the build environment has no `gh` CLI or GitHub credentials, so the owner applies them (the doc has the exact command and the verify step).
3. **Pending approvals on the dashboard** — the project page lists every sent request still waiting for a client decision: what it is, quantity, amount, whether the link is still open or expired (72 h), and the total waiting. The approval link/token is never stored in plain form or shown; an expired row points to the request page's Resend button. The home page shows the pending count per project. Opening a link (GET) still never approves. At live-check time every sent request on the live DB had already been decided, so the live check saw the empty state (0 pending); the list, totals, expiry flag and resend flow are covered by the offline web tests (8 tests in `tests/test_phase4.py`).
4. **Box evidence search, builder-only** — `/builder/evidence` lists the evidence records saved when Box uploads ran (project, client name, decision, what, decided time in UTC, amount, Box file name + file id or the sanitized failure reason) and filters by project (exact), client name (contains, any case) and decision date range (inclusive, UTC). It searches a copy of the app's own SQLite records and says so on the page — it does not call Box live. Anonymous visitors are redirected to login; bad filters get 400/404; all text is escaped.
5. **Confusing-BOQ Pinecone vs keyword benchmark** — `pinecone_compare.py` learned explicit target lines (`--targets-csv`), project-scoped documents (`--project-id`) and primary-line hit@1; benchmark #2 uses a 20-line near-duplicate made-up BOQ and the same 10 real-voice transcripts. Exact results and caveats above and in [`docs/proofs.md`](docs/proofs.md) §2.16.
6. **Global pitch** — this README now opens with the general problem (small builders everywhere) and the Nigerian site proof, and keeps the role-only validation wording exactly unchanged.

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
8. **Track and find** — the project dashboard lists pending approvals (waiting vs expired); `/builder/evidence` searches the saved evidence records by project, client and decision date (builder-only).

## Honest limits

- **Real-voice accuracy is 8/10 on n=10** (recorded 2026-12-27; both misses came from the transcript, not tuned since).
- **No paying users, no revenue.** The 10-builder validation is self-reported, role-only feedback; the new fixes were tested offline and in live E2E runs, not re-tested with those builders.
- **The benchmark is small and made-up on purpose** — 10 transcripts against 8-line and 20-line made-up BOQs (no real client BOQ or price list is in this repo). Benchmark #1 is at ceiling (both engines 9/9); benchmark #2 is reported exactly as measured and is not a claim that Pinecone beats keyword search.
- **Rate limits are in-memory and per-process** — a Sprite restart resets them; the right-most `X-Forwarded-For` entry is trusted because the platform edge appends the real client address.
- **Single shared builder passcode**, no per-user accounts; every builder POST form carries a per-session CSRF token (double-submit cookie bound to the session hash), so a page without the token changes nothing.
- **Cold boot untested**; kill/restart recovery was proven with SIGKILL and `systemctl restart`.
- **Live coverage** = E2E #1–#5, plus the Phase 4 deploy and live check. Reject, expiry by the clock, Box-failure retry, login lockout, 413, near-simultaneous sends/approvals, pending-approvals summary, evidence search filters and edit-after-approval are covered by offline tests with fakes/stub gateways (the 83-check E2E covers CSRF refusals, approve, hidden transcript/reason, name required, audio off-by-default and on-when-chosen, resend, pick, edit, ledger, pending-total refusal, stale-price refusal, `/try` upload and sample).
- **In-app recording was not tested on a real phone microphone**; the live E2E used uploaded real voice recordings.
- **The Try demo spends real Deepgram/Gemini quota** (bounded by its hourly limits); **Pinecone indexing is asynchronous** (a note uploaded immediately after BOQ import may fall back to keyword search). The built-in sample clip is synthetic Windows SAPI TTS and says "extra" on purpose: an earlier wording ("We need fifteen boxes of floor tiles...") was read live as an unclear quantity type and showed no price.
- **The evidence search reads the app's saved records**, not Box itself: it finds what was uploaded (file name, file id, status) and the sanitized failure reason when an upload failed; it does not browse the Box folder.
- **Receipts are plain** (stdlib text + ASCII-only PDF, no logo); **WhatsApp share** only opens the `wa.me` composer; **custom rates/fees** are entered by the builder.
- **Private data is not in this repo**: real recordings, SQLite data, uploads, `runs/`, gateway URLs, folder settings and the passcode are excluded.

## Tech, repo map, reproduce (last)

Python 3.12 local / 3.14 on Sprite; FastAPI + uvicorn + SQLite; server-rendered HTML with one static script (`static/recorder.js`, strict CSP); stdlib-only connector client, `.xlsx` reader and PDF writer. External services only through Sprites connectors: Deepgram `nova-3`, Gemini `gemini-3.5-flash-lite`, Pinecone 2026-10 Documents API, Box upload. Deployed as one systemd unit on Sprite `fierce-amber-dragon` (port 8080, secrets only in a 0600 `service.env` outside the repo). CI: `.github/workflows/tests.yml` (GitHub Actions, no secrets).

| path | what it is |
| - | - |
| `app.py` | login/sessions/limits, dashboard totals + pending approvals, BOQ preview+confirm, recorder UI, review card/edit/pick/price, send/resend, `/try` demo, approval page + audio, receipts, retry evidence, `/builder/evidence` search |
| `rules.py`, `compare.py`, `keyword_search.py`, `money.py`, `boq.py` | deterministic matching + aliases, decision rules (ledger, removal, units), kobo math, BOQ parsing |
| `store.py`, `evidence.py`, `receipt.py`, `gateway.py` | SQLite storage (hashed tokens, extras ledger, client name, pending/evidence queries), evidence zip + Box upload, text/PDF receipts, connector client |
| `boq_search.py`, `pinecone_search.py`, `static/recorder.js`, `static/sample-voice.wav` | Pinecone-first search with keyword fallback (project-scoped), hold-to-record script, built-in `/try` sample clip (synthetic TTS) |
| `volume_test.py`, `tests/` | 1000-case offline/stubbed harness; offline unit + web tests (incl. `tests/test_phase4.py`, made-up BOQs `tests/boq-confusing.csv` + `tests/boq-confusing-targets.csv`) |
| `pinecone_compare.py`, `killtest.py` | keyword-vs-Pinecone benchmark (explicit targets, project-scoped, primary-line hit@1); speech kill test |
| `tools/make_audio.ps1`, `docs/proofs.md`, `docs/repo-metadata.md`, `deploy/oga-said.service`, `.github/workflows/tests.yml`, `AGENTS.md` | regenerates the synthetic clips; every run with dates, labels, counts, hashes; repo description/topics to apply; systemd unit (no secrets); CI workflow; build rules + current state |

```bash
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"   # 332 tests, exit 0
py -3 -m unittest discover -s tests -p "test_*.py"                        # offline unit tests, web classes skipped, exit 0
./.venv/Scripts/python.exe volume_test.py --out-dir runs                  # 1000/1000 PASS, exit 0
```
