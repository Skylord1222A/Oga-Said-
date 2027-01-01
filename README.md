# Oga Said

**A builder's voice note becomes a priced, client-approved variation — transcribed by Deepgram, read by Gemini, approved through a single-use 72-hour link, with the evidence already in Box. Built for small builders everywhere, tested with real Nigerian site voice notes (8/10).**

Small builders everywhere quote from a priced list — a BOQ, a contract, a priced schedule — and then agree extras the same way: spoken on site, in a voice note, in English or in the local trade slang. The paper trail comes later, if at all. Oga Said takes that voice note (*"Client wants 15 box floor tile extra."*, *"We need two tip of sharp sand for plaster."*), prices it against the BOQ in the BOQ's own unit, lets the builder check it, sends the client a single-use approval link, and files the audio, transcript, price and decision in Box — before the work starts.

- **The loop is general** — any small builder with a priced list needs "hear it → price it → client says yes → evidence kept". Nothing here depends on one country: matching handles English, Pidgin and trade slang, and money is NGN (integer kobo) today.
- **Tested with real Nigerian site voice notes (8/10)** — the speech kill test used real Nigerian site voice notes (8/10; both misses came from the transcript, not tuned since) and every live end-to-end run used Nigerian building terms and Pidgin. The 10-builder feedback is self-reported, role-only field feedback: there was no pilot programme, no paying users and no revenue. Details in [Builder validation](#builder-validation-role-only-no-names) and [`docs/proofs.md`](docs/proofs.md).
- **Live app:** https://fierce-amber-dragon-cam6c.sprites.app/builder/login — builder passcode submitted separately, never stored in this repo.
- **Public demo (no passcode):** https://fierce-amber-dragon-cam6c.sprites.app/try — upload one voice note against a made-up sample BOQ; nothing is saved or sent.
- **Judging without the passcode:** open `/try`, read the code and tests, and reproduce everything offline with the commands at the end.
- **Demo video:** https://youtube.com/shorts/YXw2w0Yq8w8
- **X post:** https://x.com/Dannyart_/status/2138403854320545823

## Judge in 30 seconds

1. **Open the public demo:** https://fierce-amber-dragon-cam6c.sprites.app/try and press **"Use the sample voice note"** (or upload a short clip). It runs **Deepgram + Gemini + keyword search + code rules + previews only** against the made-up sample BOQ. The demo does **not** use Pinecone, does **not** upload to Box, does **not** create a real approval link or receipt, and saves/sends nothing. The sample previews show the receipt wording **"Name supplied by link holder: Sample Client (made-up)"**.
2. **See the builder workflow difference:** in the builder app (passcode) BOQ suggestions are **Pinecone-first** (keyword fallback on error), every approved/rejected decision uploads an evidence pack to **Box**, and the client decides through a real **single-use 72-hour approval link** with downloadable text/PDF receipts. Flow: voice note → transcript → extraction → BOQ suggestions → code decision → builder review → client link → Box evidence.
3. **Read the evidence:** [`docs/proofs.md`](docs/proofs.md) has every live and offline result with dates, exact counts and artifact hashes.
4. **Reproduce offline in 3 commands** (fake Deepgram/Gemini/Box/Pinecone, real FastAPI + SQLite on 127.0.0.1; no live API calls, no secrets):
   ```bash
   python -m unittest discover -s tests -p "test_*.py" -v
   python volume_test.py --out-dir runs
   python adversarial_test.py --out-dir runs
   ```
5. **Read the code that decides money:** `rules.py` (code decides `MORE_OF_ITEM` / `NEW_ITEM` / `IN_SCOPE` / `UNSURE` and every kobo amount), `store.py` (SQLite, single-use links, approved-extras ledger), `app.py` (routes, CSRF, streaming body limit), `receipt.py` (branded text/PDF receipts).

## Proof at a glance

| Proof | Date (UTC) | Live / Offline | Exact result |
| - | - | - | - |
| Full suite + harnesses, submission-blocker fix build (373 tests) | 2026-12-30 | **Offline** (fake/stub gateways, no live calls) | **373/373 OK**, exit 0 — local venv 438.705 s (0 skipped), plain `py -3` **238 OK + 135 skipped** (32.558 s), Sprite `.venv` **373/373 OK** (37.753 s); `volume_test.py` **1000/1000 PASS**, 0 failed, exit 0 (2026-12-30T00:56:11Z, seed 20261228); `adversarial_test.py` **100/100 PASS**, 0 failed, exit 0 (00:57:42Z) — `docs/proofs.md` §3.18 |
| Submission-blocker build deploy + restart + external live check | 2026-12-30 00:58:04 UTC restart (Sprite clock), 01:05:32 UTC GETs | **Live** Sprite systemd + public GETs | active (running), `MainPID=1351`, `NRestarts=0`, `ActiveEnterTimestamp=2026-12-30 00:58:04 UTC`; login 200, `/try` 200, `/static/recorder.js` 200, `/builder` + `/builder/evidence` 303 → login, `/receipt/not-a-real-token.txt` 404; all 6 `/try` transparency markers present; local = Sprite SHA-256 for changed files — `docs/proofs.md` §2.21 |
| Cold boot verified 31 Dec 2026 — Sprite cold stop/start via the official Sprites API, commit `fe2a0dc` | 2026-12-31 01:50:31–01:50:42 UTC (02:50:31–02:50:42 WAT) | **Live** (Sprites lifecycle API + public GETs) | **Cold boot verified 31 Dec 2026, Sprite cold stop/start** (`POST /v1/sprites/fierce-amber-dragon/stop {"cold":true}` → `stopped/cold`, then `POST /start` → `vm from=stopped`); **downtime 8 seconds from stop completion** (10 s from stop request) to first 200; **systemd `oga-said` started itself on boot** — active (running), `MainPID=30` (before 1351), `NRestarts=0`, `ActiveEnterTimestamp=2026-12-31 01:43:27 UTC` (Sprite clock, 1 s after boot); `/try` and `/builder/login` returned 200 on the first poll; **no manual service start**; nothing deleted (Sprite, data, connectors, secrets intact) — `docs/proofs.md` §2.22 |
| GitHub Actions CI on commit `e3da22c` (run `52650835393`) | 2026-12-30 01:01:04–01:02:20 | **Offline** (CI, fake gateways, no secrets/env) | **success** — job "Offline suite + 1000-case harness" (Python 3.12): offline test suite (373 tests), 1000-case volume harness and 100-case adversarial harness steps all success; job "Unit tests without the web stack" (Python 3.14) success — `docs/proofs.md` §3.20 |
| Live E2E #6 — audit P0/P1 fix build, scripted, sanitized | 2026-12-29 22:43–22:51 | **Live** Deepgram + Gemini + Pinecone + Box | **90/90 checks PASS**, exit 0 on attempt 4 (project `ed823ee85cc1`, requests #21–#23; Box zips for #21/#22; receipt PDF 1,496 bytes; client audio 91,998 bytes) — `docs/proofs.md` §2.20 |
| Confusing-BOQ benchmark #3 — Pinecone vs keyword, project-scoped, live Pinecone, 50 made-up phrases vs 50-line made-up BOQ | 2026-12-29 | **Live** Pinecone only (no voice calls; phrases and BOQ are made-up) | **keyword 49/50 hit@1, 50/50 hit@3; Pinecone 50/50 hit@1, 50/50 hit@3**; top-1 agree 48/50, top-3 set agree 30/50; primary line at top-1: keyword 49/50, Pinecone 49/50 — exit 0 on the first attempt (`docs/proofs.md` §2.18) |
| Users / revenue | 2026-12-28 | Field feedback (role-only, no names) | **10 builders replied, 8 completed approval/rejection, 1 stopped, 1 dashboard-only; stated willingness to pay ₦2,000–15,000 per month; zero paying users, zero revenue** |
| Earlier builds (Phase 2–5, Live E2E #1–#6, benchmarks #1–#2, CI runs) | 2026-12-26–29 | Live + Offline | every row, errata and hash: [`docs/proofs.md`](docs/proofs.md) §1, §2, §3 and appendix §9 |

Full tables, errata, artifacts and reproduction steps: [`docs/proofs.md`](docs/proofs.md).

## Builder validation (role-only, no names)

**10 builders replied, 8 completed approval/rejection, 1 stopped, 1 dashboard-only; stated willingness to pay ₦2,000–15,000 per month; zero paying users, zero revenue.** This is self-reported field feedback, not usage data; there was no pilot programme; no names, business names or contact details are kept.

- **Main pains reported:** verbal extras agreed on site; unpaid or argued variations cited at ₦65,000–520,000.
- **Main requests (all built):** in-app recording, `.csv`/`.xlsx` BOQ preview import, WhatsApp share, branded receipts, approved-extras total, Pidgin/trade-slang handling.

## What Pinecone does here — and what the benchmark honestly shows

**Pinecone returns BOQ suggestions only (top 3). It never sets a match, a price or a decision.** The index `oga-said-boq` is a Pinecone 2026-10 **full-text (BM25) document index**, not an embedding model: each BOQ line is one document (`text`, `line_no`, `description`, `unit`, `project_id`, `_id = "<project_id>:<line_no>"`), searches are filtered by `project_id`, and the app falls back to keyword search (shared-token count) on any error, timeout or empty result. The card says which engine answered. The code rules decide the line and the price.

| Benchmark | BOQ | Cases | Keyword hit@1 | Keyword hit@3 | Pinecone hit@1 | Pinecone hit@3 |
| - | - | - | - | - | - | - |
| #1, 2026-12-27, live index, 8 made-up lines, 1 obvious match per phrase | `tests/boq-demo.csv` | 10 (9 with a target line + 1 empty control) | 9/9 | 9/9 | 9/9 | 9/9 |
| #2, 2026-12-29, live index, project-scoped, 20 made-up lines with near-duplicates (single vs double socket, 20mm vs 110mm pipe, sharp vs plaster sand, cement vs white cement, …) | `tests/boq-confusing.csv`, targets by hand in `tests/boq-confusing-targets.csv` | 10 real-voice transcripts (9 with target lines + 1 empty control) | 9/9 | 9/9 | 8/9 | 9/9 |
| #3, 2026-12-29, live index, project-scoped, 50 made-up near-duplicate lines (6 cements, 6 sands across trip/tonne, 7 blocks, 6 tiles, 6 paints, 4 roofing sheets, 3 cables, 8 pipes, 3 sockets) | `tests/boq-phrases-50.csv`, targets by hand in `tests/boq-phrases-50-targets.csv` | 50 **made-up** text phrases (no voice recordings; extractions hand-written in `tests/boq-phrases-50-cases.json`) | 49/50 | 50/50 | 50/50 | 50/50 |

- **What hit@1 / hit@3 mean:** hit@1 = the first suggestion is one of the case's target lines; hit@3 = any of the top 3 is. "Target lines" are lines a builder would accept for that phrase (e.g. both `13A double socket outlet point` and `13A single socket outlet point` for case01's "sockets"); the *primary* line is the intended one, and primary-line hit@1 is reported separately because on near-duplicates the sibling can legitimately rank first. Exact per-case tables: `docs/proofs.md` §2.16 and §2.18.
- **Benchmark #1 hit a ceiling.** On an 8-line list where every transcript shares an obvious word with exactly one line, both engines scored 9/9 hit@1 and 9/9 hit@3. A benchmark on which both engines are perfect **cannot separate them and is not evidence that Pinecone is better** — nor that keyword is better.
- **Benchmark #2 favoured keyword at hit@1 by one case** — keyword 9/9 vs Pinecone 8/9 (both 9/9 hit@3; Pinecone's one miss was case03 "sharp sand for plaster", target still in the top 3). On the hand-picked primary line at top-1: keyword 8/9 vs Pinecone 2/9, partly keyword's lower-line tie-break.
- **Benchmark #3 points the other way at hit@1 by one case** — Pinecone **50/50 hit@1, 50/50 hit@3**; keyword **49/50 hit@1, 50/50 hit@3**; both put a target line in the top 3 for every phrase.
- **Why keep Pinecone at all?** It is the primary suggestion engine because BM25 weights rare words above common ones, which is the usual way to rank longer price lists; the keyword fallback keeps the app working whenever Pinecone is down or its index is not ready. The three benchmarks are reported exactly as measured and are **mixed**: #1 is at ceiling, #2 favoured keyword at hit@1 by one case, #3 favoured Pinecone at hit@1 by one case. Nothing here shows Pinecone is better — nor that keyword is.

## Fresh in the submission-blocker build (2026-12-30)

1. **Spoken removal phrases → `UNSURE`, no amount, not sendable** — "We no go use the five bags again", "Cut five bags from the cement", "Five bags of cement don finish, abeg no charge am" in the transcript or the action now override a positive extracted action: `UNSURE`, no amount, `sendable=false`, send refused (409). Positive controls still price: "add five bags" → NGN 42,500.00, "client wants fifteen extra boxes" (floor tiles) → NGN 270,000.00. Covered by `tests/test_submission_blockers.py`.
2. **Unusually large quantity → `UNSURE` with a warning** — a quantity more than 20× the BOQ line quantity (or, for a stated total, more than 20× the covered quantity) is `UNSURE` with no amount, no rate and not sendable, e.g. 10 million bags of cement (int, `"10000000"`, `"10,000,000"`). Boundary: on a 200-bag line, 4,000 still prices, 4,001 goes to `UNSURE`. Covered by `tests/test_submission_blockers.py`.
3. **README trimmed** — long history and old proof tables moved to [`docs/proofs.md`](docs/proofs.md) §9; claims corrected to "tested with real Nigerian site voice notes (8/10)", no pilot, no paying users, no revenue; Deepgram + Box lead the pitch; Pinecone benchmark kept honest and mixed; `/try` transparency unchanged.
4. **Repo metadata prepared, not applied** — `docs/repo-metadata.md` holds the corrected description, 18 topics and the exact `gh repo edit` command; `gh` is not installed in the build environment, so the owner applies it.

## How it works

1. **Builder login** — passcode only, `HttpOnly`/`SameSite=Lax`/`Secure`-behind-HTTPS session cookie, 12 h sliding session; 10 wrong attempts per 15 min per IP → 429.
2. **BOQ import** — `.csv` or `.xlsx`, whole-file validation, preview with line count + total, nothing saved until Confirm.
3. **Voice note** — hold-to-record or upload; Deepgram `nova-3` transcribes, Gemini `gemini-3.5-flash-lite` extracts fixed JSON at temperature 0. Transcript and CSV text are data, never instructions.
4. **BOQ suggestions** — Pinecone returns the closest BOQ lines (top 3, project-scoped) as suggestions only; any error/timeout/empty result falls back to keyword search and the card says which engine answered. **Code rules decide the match and the price** (`rules.decide` over the project's SQLite BOQ); neither the model nor the search engine ever sets a price.
5. **Decision in code** — `MORE_OF_ITEM` / `NEW_ITEM` / `IN_SCOPE` / `UNSURE`, money in integer kobo; the model never sets a price. Totals measure against BOQ qty + approved extra qty; removal wording returns `UNSURE`; missing units, unit mismatches and unusually large quantities (more than 20× the BOQ/covered qty) return `UNSURE`.
6. **Review, edit, pick, price** — plain-words card, editable fields and transcript, pick from shown BOQ lines, custom rate + optional fee; drafts only.
7. **Send, approve, evidence** — single-use 72 h link (only its SHA-256 hash is stored), WhatsApp share, GET never approves, client name required, replay/expiry → 410; the price is re-checked against the approved extras in the same DB transaction at send and again at approval, and a changed amount is refused (never sent, never approved); a zip with audio, transcript, price, decision and manifest goes to Box, retryable if the upload failed.
8. **Track and find** — the project dashboard lists pending approvals (waiting vs expired); `/builder/evidence` searches the saved evidence records by project, client and decision date (builder-only).

## Honest limits

- **Real-voice accuracy is 8/10 on n=10** (tested with real Nigerian site voice notes, recorded 2026-12-27; both misses came from the transcript, not tuned since).
- **No pilot, no paying users, no revenue.** The 10-builder validation is self-reported, role-only field feedback; the new fixes were tested offline and in live E2E runs, not re-tested with those builders.
- **The submission-blocker build (2026-12-30) changed only `rules.py` and docs** — the new removal phrases and the 20× large-quantity rule are proven by the offline suite and both harnesses (and the Sprite suite + external GETs on the deployed build); no new live voice E2E was run on this build.
- **The benchmarks are small and made-up on purpose** — 10 real-voice transcripts against 8-line and 20-line made-up BOQs, and 50 made-up text phrases against a 50-line made-up BOQ (no real client BOQ or price list is in this repo). Benchmark #1 is at ceiling (both engines 9/9); #2 favoured keyword at hit@1 by one case; #3 favoured Pinecone at hit@1 by one case (both 50/50 at hit@3). They are reported exactly as measured and are not a claim that one engine beats the other.
- **The 100-case adversarial proof and the 1000-case harness are offline** — they drive the real FastAPI app, SQLite, rules and sanitizer with fake/stub gateways; they do not test live provider behaviour.
- **Rate limits are in-memory and per-process** — a Sprite restart resets them; the right-most `X-Forwarded-For` entry is trusted because the platform edge appends the real client address.
- **Single shared builder passcode**, no per-user accounts; every builder POST form carries a per-session CSRF token (double-submit cookie bound to the session hash), so a page without the token changes nothing.
- **Cold boot verified 31 Dec 2026** — Sprite cold stop/start through the official Sprites API, systemd `oga-said` started itself on boot (no manual service start), downtime 8 seconds from stop completion, `/try` and `/builder/login` returned 200 (`docs/proofs.md` §2.22); kill/restart recovery was proven earlier with SIGKILL and `systemctl restart`.
- **Live coverage** = E2E #1–#6 plus the external live checks. Reject, expiry by the clock, Box-failure retry, login lockout, 413, near-simultaneous sends/approvals, pending-approvals summary, evidence search filters, receipt expiry and edit-after-approval are covered by offline tests with fakes/stub gateways; E2E #5/#6 cover CSRF refusals, approve, hidden transcript/reason, name required, audio off-by-default and on-when-chosen, resend, pick, edit, ledger, pending-total refusal, stale-price refusal, missing-unit UNSURE, duplicate upload 409 + override, receipt wording, `/try` upload, sample and transparency.
- **In-app recording was not tested on a real phone microphone**; the live E2E used uploaded real voice recordings.
- **The Try demo spends real Deepgram/Gemini quota** (bounded by its hourly limits); **Pinecone indexing is asynchronous** (a note uploaded immediately after BOQ import may fall back to keyword search). The built-in sample clip is synthetic Windows SAPI TTS and says "extra" on purpose: an earlier wording ("We need fifteen boxes of floor tiles...") was read live as an unclear quantity type and showed no price.
- **The evidence search reads the app's saved records**, not Box itself: it finds what was uploaded (file name, file id, status) and the sanitized failure reason when an upload failed; it does not browse the Box folder.
- **Receipts are plain** (stdlib text + ASCII-only PDF, no logo); **WhatsApp share** only opens the `wa.me` composer; **custom rates/fees** are entered by the builder.
- **Private data is not in this repo**: real recordings, SQLite data, uploads, `runs/`, gateway URLs, folder settings and the passcode are excluded.
- Quantities more than 20× the BOQ line quantity are held as UNSURE and cannot currently be confirmed in the app; split very large extras into smaller requests.

## Tech, repo map, reproduce (last)

Python 3.12 local / 3.14 on Sprite; FastAPI + uvicorn + SQLite; server-rendered HTML with one static script (`static/recorder.js`, strict CSP); stdlib-only connector client, `.xlsx` reader and PDF writer. External services only through Sprites connectors: Deepgram `nova-3` (transcription), Box (evidence upload), Gemini `gemini-3.5-flash-lite` (extraction), Pinecone 2026-10 Documents API (BOQ suggestions, keyword fallback). Deployed as one systemd unit on Sprite `fierce-amber-dragon` (port 8080, secrets only in a 0600 `service.env` outside the repo). CI: `.github/workflows/tests.yml` (GitHub Actions, no secrets).

| path | what it is |
| - | - |
| `app.py` | login/sessions/limits, dashboard totals + pending approvals, BOQ preview+confirm, recorder UI, review card/edit/pick/price, send/resend, `/try` demo, approval page + audio, receipts, retry evidence, `/builder/evidence` search |
| `rules.py`, `compare.py`, `keyword_search.py`, `money.py`, `boq.py` | deterministic matching + aliases, decision rules (ledger, removal, units, large-quantity guard), kobo math, BOQ parsing |
| `store.py`, `evidence.py`, `receipt.py`, `gateway.py` | SQLite storage (hashed tokens, extras ledger, client name, pending/evidence queries), evidence zip + Box upload, text/PDF receipts, connector client |
| `boq_search.py`, `pinecone_search.py`, `static/recorder.js`, `static/sample-voice.wav` | Pinecone-first search with keyword fallback (project-scoped), hold-to-record script, built-in `/try` sample clip (synthetic TTS) |
| `volume_test.py`, `adversarial_test.py`, `tests/` | 1000-case offline/stubbed harness; 100-case targeted offline adversarial harness (double billing, Pidgin removal, synonyms, units, links, CSRF, gateway sanitization, audio share, pending-total); offline unit + web tests (incl. `tests/test_audit_fixes.py`, `tests/test_submission_blockers.py`, made-up BOQs `tests/boq-confusing*.csv` and `tests/boq-phrases-50*` labelled made-up) |
| `pinecone_compare.py`, `killtest.py` | keyword-vs-Pinecone benchmark (explicit targets, project-scoped, primary-line hit@1); speech kill test |
| `tools/make_audio.ps1`, `docs/proofs.md`, `docs/repo-metadata.md`, `deploy/oga-said.service`, `.github/workflows/tests.yml`, `AGENTS.md` | regenerates the synthetic clips; every run with dates, labels, counts, hashes (+ §9 appendix with the README history); repo description/topics to apply; systemd unit (no secrets); CI workflow; build rules + current state |

```bash
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"   # 373 tests, exit 0
py -3 -m unittest discover -s tests -p "test_*.py"                        # 238 OK + 135 skipped, exit 0
./.venv/Scripts/python.exe volume_test.py --out-dir runs                  # 1000/1000 PASS, exit 0
./.venv/Scripts/python.exe adversarial_test.py --out-dir runs             # 100/100 PASS, exit 0
```
