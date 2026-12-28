# Oga Said

**A builder's voice note becomes a priced, client-approved variation — with the evidence already in Box.**

On a Nigerian building site the extras are spoken, not written: *"Client wants 15 box floor tile extra."* Oga Said hears that note, prices it against the signed BOQ, lets the builder check it, sends the client a single-use approval link, and files the audio, transcript, price and decision in Box — before the tiles are ordered.

---

## Judge in 30 seconds

**Live app:** https://fierce-amber-dragon-cam6c.sprites.app/builder/login

1. **Open the link** — the builder login page loads from the Sprite (port 8080, systemd service). No Fly.io account needed. If you are judging, the builder passcode is submitted separately and is never stored in this repo.
2. **Sign in → open "Demo Duplex - Ibadan"** — the BOQ (8 priced lines) and Request #1: a real Nigerian voice note (*"Okay, client say add two sockets for Paulo"*) turned into `MORE_OF_ITEM`, 2 × NGN 18,500.00 = **NGN 37,000.00**, status `approved`, evidence `uploaded` to Box.
3. **Check the audit trail** — the review card shows the transcript, extracted JSON, the closest BOQ lines, the code-computed price, the single-use link state, and the Box evidence file name. The approval link is one-way and single-use: replaying it returns **410**.
4. **See the proofs** — every live run, offline test and reproduction command is in [`docs/proofs.md`](docs/proofs.md).

Without the passcode you can still verify the public login page loads, inspect the source and test suite, and reproduce everything offline.

---

## Proof table (true numbers, labelled)

| Proof | Date | Live / Offline | Exact result |
| - | - | - | - |
| Speech + extraction kill test, clean TTS clips (made-up data) | 2026-12-26 | **Live** Deepgram + Gemini | **10/10 PASS**, target ≥ 8, exit 0 |
| Speech + extraction kill test, real Nigerian voice recordings (not TTS) | 2026-12-27 | **Live** Deepgram + Gemini | **8/10 PASS**, target ≥ 8, exit 0 |
| Pinecone vs keyword BOQ search on the same 10 real-voice cases | 2026-12-27 | **Live** Pinecone connector | Both **9/9 hit@1** on the 9 material cases; empty control empty; top-1 agree **10/10**; exit 0 |
| Volume + adversarial harness — 1000 deterministic cases | 2026-12-28 (23:26Z 27 Dec) | **Offline/stubbed** (fake voice/evidence/Pinecone; real FastAPI + SQLite on 127.0.0.1; no live API calls) | **1000/1000 PASS**, **0 failed**, exit 0 — R 300, M 110, K 120, S 130, A 160, I 120, P 60 |
| Full automated test suite | 2026-12-28 (23:2xZ 27 Dec) | **Offline** (fake/stub gateways; no live calls) | **185/185 OK**, exit 0 (local venv), **185/185 OK**, exit 0 (Sprite), `py -3`: 160 OK, 25 skipped, exit 0 |
| Box folder proof + upload check | 2026-12-26 | **Live** Box connector | Folder `/Oga Said` proven before writing; upload **HTTP 201**; `BOX CHECK: PASS`, exit 0 |
| Live E2E #1 (core flow, browser) | 2026-12-27 | **Live** Deepgram + Gemini + Box | Real voice → `MORE_OF_ITEM` **NGN 37,000.00** → Send → phone **approved** → Box zip uploaded |
| Live E2E #2 (Pinecone first, with fallback) | 2026-12-27 | **Live** Deepgram + Gemini + Pinecone + Box | `search_engine=pinecone`, no fallback → `MORE_OF_ITEM` **NGN 37,000.00** → approved → Box evidence uploaded → replay **410**; script exit 0 |
| Service kill / restart recovery | 2026-12-27 | **Live** Sprite systemd | `SIGKILL` → systemd restarted new PID in ~2 s, `NRestarts=1`, local + external login 200; manual restart also 200 |
| Cold boot (Sprite reboot) | — | **Not tested** | Boot-time recovery is unverified — stated as a limit |
| Users / revenue | 2026-12-28 | Field feedback (role-only, no names) | **10 builders replied**; 8 completed approval/rejection, 1 stopped before client link, 1 dashboard-only; stated WTP **₦2,000–15,000/month**; **0 paying users, 0 revenue** |

The 1000-case run found and fixed one real rule bug: removal/change instructions (e.g. *"remove 5 bags of cement"*) were previously priced as `MORE_OF_ITEM`; `rules.decide` now returns `UNSURE` (not sendable) for them, with a regression test. The fix was deployed to the Sprite (PID 2027, `NRestarts=0`, login 200 local + external).

Full tables per case, artifacts, exit codes, errata and reproduction steps: [`docs/proofs.md`](docs/proofs.md).

---

## Builder validation (role-only, no names)

Pre-pilot feedback from builders. It is recorded **role-only — no builder names, business names or contact details** are kept in this repo or docs. Numbers below are as reported by the builders; they are feedback, not usage or revenue.

| Measure | Reported result |
| - | - |
| Builders who replied | **10** |
| Completed approval/rejection | **8** |
| Stopped before client link | **1** |
| Dashboard-only | **1** |
| Stated willingness to pay | **₦2,000–15,000 per month** |
| Paying users / revenue | **0 / ₦0** |

**Main pains reported:**
- Verbal extras agreed on site.
- Unpaid or argued variations, cited at **₦65,000–520,000**.

**Main requests:**
- In-app voice recording
- Excel BOQ import (current app imports CSV)
- WhatsApp share
- Branded PDF receipt
- Approved-extras total
- Pidgin / trade-slang handling

---

## Who it is for, and the business

**Customer:** small and mid-size Nigerian builders, their site managers and quantity surveyors. They run projects on WhatsApp voice notes and a priced BOQ (Bill of Quantities), and lose money where verbal extras meet paper contracts.

**Pain:**
- Extra work is agreed on site by voice, then forgotten or disputed at settlement.
- A site manager cannot price a variation on the spot without the BOQ rate.
- Clients hesitate to pay for extras they never formally approved.
- No clean evidence trail when a variation is challenged.

**What Oga Said does:** turns the voice note into a priced variation against the contracted BOQ, keeps the model out of the money decision (deterministic rules, integer kobo), gets a single-use client approval, and archives audio + transcript + price + decision in Box.

**Business model (hypothesis, not yet revenue):** per-active-project SaaS for builders/QS teams, with a WhatsApp Business intake in production; later a small fee per approved variation or an enterprise tier for developers with many sites. Next step after the hackathon is paid pilots with small Lagos/Ibadan/Abuja builders. **Zero paying users and zero revenue today.** Stated willingness to pay from the 10 validation replies is ₦2,000–15,000/month; that is a stated figure, not revenue.

---

## How it works

1. **Builder login** — passcode only, server-side session cookie, 12 h expiry.
2. **BOQ import** — CSV `line_no,description,unit,qty,rate_ngn`, validated atomically, stored per project.
3. **Voice note** — Deepgram `nova-3` transcribes; Gemini `gemini-3.5-flash-lite` extracts fixed JSON (`action`, `item`, `quantity`, `quantity_type`, `unit`, `location`, `who_asked`) at temperature 0. Transcript and CSV text are treated as data, never instructions.
4. **BOQ search** — Pinecone Documents (BM25) first, project-scoped by `project_id` filter and `_id = "<project_id>:<line_no>"`, top 3. Any Pinecone error, timeout or empty result falls back to deterministic keyword search; the review card names the engine used.
5. **Decision in code, not the model** — `MORE_OF_ITEM`, `NEW_ITEM`, `IN_SCOPE`, `UNSURE`; money in integer kobo (half-up). The model never sets a price or an amount. Removal/change wording in the note (e.g. "remove", "replace", "reduce") is never priced as extra work — it returns `UNSURE` for the builder to clarify.
6. **Builder reviews and sends** — Send creates a single-use approval link, 72 h expiry; only a SHA-256 hash is stored.
7. **Client approves or rejects** — opening the link (GET) never approves; only an explicit POST decision counts; replay or expiry → 410.
8. **Evidence to Box** — a zip with `audio/`, `transcript.txt`, `price.json`, `decision.json`, `manifest.json` (SHA-256 per file) is uploaded into the proven `/Oga Said` folder even if the decision path has already been recorded.

---

## Honest limits

- **Real-voice accuracy is 8/10 on n=10.** Both misses came from the recording/transcript: case03's transcript says "two tip" where the expected answer is 3, and case07's transcript is garbled enough that Gemini returned `null`. Extraction was not tuned after the run, and the run was not repeated.
- **No paying users, no revenue.** 10 builders replied in pre-pilot validation (role-only, no names): 8 completed approval/rejection, 1 stopped before the client link, 1 dashboard-only; stated WTP ₦2,000–15,000/month. No pilots or production usage yet.
- **Builder validation is self-reported feedback, not usage data.** The pain range (unpaid/argued variations ₦65,000–520,000) and the feature requests (in-app recording, Excel BOQ import, WhatsApp share, branded PDF receipt, approved-extras total, Pidgin/trade-slang handling) are as reported by those 10 builders; none of the requested features beyond CSV BOQ import is built yet.
- **Validation is role-only.** No builder names, business names or contact details are recorded in the repo or docs.
- **Cold boot untested.** Kill/restart recovery was proven with SIGKILL and `systemctl restart`; the Sprite itself was not rebooted.
- **Live path coverage.** The live E2E covered the approve path. Reject, `NEW_ITEM` pricing and Box-failure behaviour are covered only by offline tests with fakes/stub gateways.
- **Single shared builder passcode**, no per-user accounts, no CSRF tokens (mitigated by `SameSite=Lax` cookie and POST-only mutations), no rate limiting, no app-level HTTPS termination (the platform edge terminates TLS).
- **Pinecone indexing is asynchronous.** A voice note uploaded immediately after BOQ import may fall back to keyword search; the engine and reason are recorded on the request.
- **Private data is not in this repo.** Real voice recordings, the SQLite database, uploads, `runs/` artifacts, gateway URLs and the passcode are excluded. The TTS test clips are git-ignored too and can be regenerated with `tools/make_audio.ps1`; bring your own recordings for a real test.

---

## Tech (last)

- **Runtime:** Python (3.12 local / 3.14 on Sprite), FastAPI 0.168.5, uvicorn 0.58.0, SQLite (WAL-free simple file, `BEGIN IMMEDIATE` for state changes), server-rendered HTML with **no JavaScript**, stdlib-only connector client.
- **External services (all through Fly.io Sprites connectors, no API keys in code/env):** Deepgram `nova-3`, Google Gemini `gemini-3.5-flash-lite`, Pinecone 2026-10 Documents API (`oga-said-boq` index, BM25 `text` field), Box Content API upload.
- **Deployment:** one Sprite (`fierce-amber-dragon`), systemd unit `deploy/oga-said.service`, port 8080, secrets only in a 0600 `service.env` outside the repo, `--no-access-log` so approval tokens never reach logs.
- **Verification:** 185 offline tests (unit + stub-gateway pipeline + adversarial web tests) plus a deterministic 1000-case offline/stubbed volume + adversarial harness (`volume_test.py`), and the live runs recorded in [`docs/proofs.md`](docs/proofs.md).

### Repository map

| path | what it is |
| - | - |
| `app.py` | FastAPI app: login, BOQ import, voice-note review card, approval link, evidence |
| `gateway.py` | stdlib Sprites connector client (Deepgram, Gemini, Box, Pinecone) |
| `boq_search.py` | Pinecone-first BOQ matching with keyword fallback |
| `pinecone_search.py` | project-scoped Pinecone document upsert/search (2026-10 API) |
| `pinecone_compare.py` | keyword vs Pinecone comparison on saved cases |
| `keyword_search.py`, `compare.py`, `rules.py`, `money.py`, `boq.py` | deterministic matching, decision rules and kobo math |
| `store.py`, `evidence.py` | SQLite storage, hashed tokens, evidence zip + Box upload |
| `killtest.py`, `box_check.py` | speech kill test and Box folder/upload check |
| `volume_test.py` | deterministic 1000-case offline/stubbed volume + adversarial harness (rules, kobo, matching, fallback, auth/links, injection, isolation) |
| `deploy/oga-said.service` | systemd unit (no secrets) |
| `tests/` | 185 offline tests; stub gateways, no network |
| `tools/make_audio.ps1` | regenerates the made-up TTS clips |
| `docs/proofs.md` | every run: date, live/offline label, exact counts, reproduction |

### Quick reproduce (offline)

```bash
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py" -v   # 185 tests, exit 0
py -3 -m unittest discover -s tests -p "test_*.py"                            # 160 OK, 25 skipped, exit 0
./.venv/Scripts/python.exe volume_test.py --out-dir runs                      # 1000/1000 PASS, exit 0
```
