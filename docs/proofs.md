# Oga Said — proofs, test batches and reproduction

Every number on this page comes from a recorded run on 2026-12-26/27 (UTC).
Nothing is estimated or invented. Each batch is labelled **Live** (real
Deepgram / Gemini / Pinecone / Box through Fly.io Sprites connectors) or
**Offline** (local fakes, stub gateways, temp SQLite, no network).

Raw artifacts live in the git-ignored `runs/` directory; their SHA-256 hashes
are listed at the end so copies can be checked.

---

## 1. Summary

| Batch | Date (UTC) | Label | Result | Exit |
| - | - | - | - | - |
| Kill test, made-up TTS clips, `gemini-3.1-pro-preview` | 2026-12-26 23:49:33 | Live | 0/10 PASS (Gemini HTTP 429) | table saved as FAIL |
| Kill test, made-up TTS clips, `gemini-2.5-flash` (2 tries) | 2026-12-26 23:52:53, 23:53:46 | Live | aborted after 0 of 10 (Gemini HTTP 404) | gateway error, no table |
| Kill test, made-up TTS clips, `gemini-3.5-flash-lite` | 2026-12-26 23:54:31 | Live | **10/10 PASS** (target ≥ 8) | **0** |
| Box folder proof + upload (`box_check.py`) | 2026-12-26 23:55:11 | Live | folder proven, upload HTTP 201, `BOX CHECK: PASS` | **0** |
| Kill test, real Nigerian voice, `gemini-3.5-flash-lite` | 2026-12-27 00:16:07 | Live | **8/10 PASS** (target ≥ 8) | **0** |
| Live E2E #1 — browser flow (keyword search era) | 2026-12-27 00:33:57–00:38:57 | Live | `MORE_OF_ITEM` NGN 37,000, approved, Box zip uploaded | manual browser flow (no CLI exit) |
| Keyword vs Pinecone comparison on 10 real-voice cases | 2026-12-27 01:00:20 | Live | keyword 9/9 hit@1, Pinecone 9/9 hit@1, top-1 agree 10/10 | **0** |
| Persistent systemd service: start, SIGKILL recovery, manual restart | 2026-12-27 22:24–22:26 | Live | active, login 200 local + external, wrong passcode 401 | — |
| Stage 2 deploy (Pinecone-first app) + restart | 2026-12-27 22:38:03 | Live | active PID 1518, login 200 local + external, DB migrated | — |
| Live E2E #2 — Pinecone first, with fallback | 2026-12-27 22:40:28 | Live | `search_engine=pinecone`, `MORE_OF_ITEM` NGN 37,000, approved, Box zip uploaded, replay 410 | **0** |
| Automated test suite, local Windows venv | 2026-12-27 | Offline | **184/184 OK** | **0** |
| Automated test suite, plain `py -3` (no FastAPI) | 2026-12-27 | Offline | 159 OK, **25 skipped** | **0** |
| Automated test suite, Sprite `~/oga-said/.venv` | 2026-12-27 | Offline | **184/184 OK** | **0** |
| Secret/private-file scan + ignore audit | 2026-12-27 | Offline | clean (see §5) | — |
| Cold boot (Sprite reboot) | — | — | **not tested** | — |

---

## 2. Live batches

### 2.1 Kill test on made-up TTS clips — 2026-12-26, Live

Clips: `tests/audio/case01.wav` … `case10.wav`, clean Windows SAPI TTS
(**made-up data**, not real voice). Target: at least 8 of 10 cases with both
item **and** quantity correct.

Three model attempts inside Sprite `fierce-amber-dragon`
(`OGASAID_GEMINI_MODEL` changed between runs):

| UTC | model | outcome | artifact (`runs/`) |
| - | - | - | - |
| 23:49:33 | `gemini-3.1-pro-preview` (connector example) | 10/10 cases hit Gemini HTTP 429 RESOURCE_EXHAUSTED (free-tier quota 0) → **0/10 PASS**, table saved as FAIL | `killtest_20261226T234933Z.csv/.json` |
| 23:52:53, 23:53:46 | `gemini-2.5-flash` | Gemini HTTP 404: model no longer available to new users, message points to `gemini-3.5-flash-lite`; aborted after 0 of 10, no table | `killtest_20261226T235253Z_error.json`, `killtest_20261226T235346Z_error.json` |
| 23:54:31 | `gemini-3.5-flash-lite` | **10/10 PASS**, exit **0** | `killtest_20261226T235431Z.csv/.json` |

Resulting default: `gateway.DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"`
(asserted in tests).

Per-case result of the passing run:

| file | transcript | expected | got | pass |
| - | - | - | - | - |
| case01.wav | We need 40 extra bags of cement for the slab. | cement / 40 | cement / 40 | PASS |
| case02.wav | Please add 20 pieces of six inch blocks for the boundary wall. | blocks / 20 | six inch blocks / 20 | PASS |
| case03.wav | We need three trips of sharp sand for the plastering. | sharp sand / 3 | sharp sand / 3 | PASS |
| case04.wav | Add eight lengths of PVC pipe for the bathroom. | pvc pipe / 8 | PVC pipe / 8 | PASS |
| case05.wav | We need 15 boxes of floor tiles for the living room. | tiles / 15 | floor tiles / 15 | PASS |
| case06.wav | We need paint for the living room. | paint / — | paint / — | PASS |
| case07.wav | Order 20 bags of cement. That is the total we need. | cement / 20 | cement / 20 | PASS |
| case08.wav | The plumber says we need five more bags of cement for the soak away. | cement / 5 | cement / 5 | PASS |
| case09.wav | We need 30 pieces of roofing sheets to finish the roof. | roofing sheets / 30 | roofing sheets / 30 | PASS |
| case10.wav | Hello. I will call you back after lunch. | — / — | — / — | PASS |

### 2.2 Box folder proof + upload — 2026-12-26 23:55:11, Live

- `box_check.py --dry-run` → exit 0 (folder proven, nothing written).
- `box_check.py` → folder `id=451509481798`, path `/Oga Said` proven before
  writing; upload **HTTP 201**; file name `oga-said-box-check-20261226T235511Z.txt`,
  file id `2681507300836`; `BOX CHECK: PASS`, exit **0**.
- Artifacts: `runs/box_check_20261226T235511Z.json`,
  `runs/oga-said-box-check-20261226T235511Z.txt`.

### 2.3 Kill test on real Nigerian voice — 2026-12-27 00:16:07, Live

Clips: `tests/audio-real/case01.m4a` … `case10.m4a` + `cases-real.csv`
(real recorded Nigerian voice notes, **not TTS**, not made-up). These files
are private and are **not** in this repo. One pass, not rerun:
`python3 killtest.py --suite real` with `OGASAID_GEMINI_MODEL=gemini-3.5-flash-lite`.
Console captured `KILLTEST_EXIT=0`.

| file | transcript | expected | got | result | reason |
| - | - | - | - | - | - |
| case01.m4a | Okay, client say add two sockets for Paulo | sockets / 2 | sockets / 2 | PASS | |
| case02.m4a | Add 20 inches of cyst block for fence. | blocks / 20 | cyst block / 20 | PASS | |
| case03.m4a | We need two tip of sharp sand for plaster. | sharp sand / 3 | sharp sand / 2 | **FAIL** | wrong quantity |
| case04.m4a | Lumbar c at eight length pvc pipe | pvc pipe / 8 | PVC pipe / 8 | PASS | |
| case05.m4a | Client wants 15 box floor tile extra | floor tiles / 15 | floor tile / 15 | PASS | |
| case06.m4a | Migwe had paint form. Quality never clear. | paint / — | paint / — | PASS | |
| case07.m4a | Mid-arm ten socket doctor no be 10 extra | sockets / 10 | — / — | **FAIL** | wrong item and quantity |
| case08.m4a | Add five ml bag bag cement of cement for soak cover | cement / 5 | cement / 5 | PASS | |
| case09.m4a | We need 30 woof sheets woofing sheets to finish the woof | roofing sheets / 30 | roofing sheets / 30 | PASS | |
| case10.m4a | I will call you after lunch. | — / — | — / — | PASS | |

**TOTAL PASSED: 8/10 (target ≥ 8) — KILL TEST: PASS — exit 0.**
Both misses trace to the Deepgram transcript (ASR "two tip" for an expected 3;
garbled case07). Extraction rules were not changed afterwards. Artifacts:
`runs/killtest_20261227T001607Z.csv/.json`.

### 2.4 Live E2E #1 — browser flow — 2026-12-27 00:33:57–00:38:57, Live

Run through the public Sprite URL with real Deepgram, Gemini and Box. At this
time the app used keyword search; Pinecone was not yet wired into the app.

| step | live result |
| - | - |
| Create project 00:33:57 | id `ff815775b6a3`, name `Demo Duplex - Ibadan` |
| BOQ import | 8 lines from `tests/boq-demo.csv` (double socket, blocks, sharp sand, PVC pipe, floor tiles, emulsion paint, cement, roofing sheets) |
| Voice note 00:36:19 `case01.m4a` | transcript "Okay, client say add two sockets for Paulo"; extraction `action=add, item=sockets, quantity=2, quantity_type=additional, unit=null, location=null, who_asked=client` |
| Search + decision | keyword match line 1 "13A double socket outlet point"; `MORE_OF_ITEM`: 2 × NGN 18,500.00 = **NGN 37,000.00** (3,700,000 kobo); sendable |
| Send 00:38:15 | single-use link created, expires 2026-12-30T00:38:15Z (72 h) |
| `GET /approve/<token>` | HTTP 200 several times (browser + link-preview); link not consumed |
| `POST /approve/<token>` 00:38:57 (phone) | HTTP 200; decision `approved`; link used; request `approved` |
| Box evidence | `evidence_status=uploaded`, file id `2681563295527`, name `oga-said-ff815775b6a3-request-1-approved.zip`; downloaded back: 76,328 bytes, sha1 `5a8a291147d6cdf943bf3312be2a24969dbea6e5`, entries `audio/case01.m4a`, `transcript.txt`, `price.json`, `decision.json`, `manifest.json` |

Not exercised live in this pass: Reject branch, `NEW_ITEM` pricing,
evidence-failure path (covered offline; see §3).

### 2.5 Keyword vs Pinecone comparison — 2026-12-27 01:00:20, Live

- Index `oga-said-boq` created through the connector: document schema, field
  `text` with `full_text_search` (English stemming + stop words), BM25 only,
  no embedding model.
- 8 BOQ lines upserted from `tests/boq-demo.csv` (`upserted_count: 8`).
- Queries: saved transcripts + extractions from the real-voice kill-test run
  (no new Deepgram/Gemini calls); query text built exactly as the app builds
  it. Same 8 BOQ lines, same top-3 limit for both engines.
- Command: `.venv/bin/python pinecone_compare.py --out-dir runs` inside the
  Sprite console; `PINECONE_COMPARE_EXIT=0`.

| file | target line | keyword top-3 | Pinecone top-3 | keyword | Pinecone |
| - | - | - | - | - | - |
| case01.m4a | 1 | 1 | 1 | HIT@1 | HIT@1 |
| case02.m4a | 2 | 2 | 2 | HIT@1 | HIT@1 |
| case03.m4a | 3 | 3 | 3 | HIT@1 | HIT@1 |
| case04.m4a | 4 | 4 | 4 | HIT@1 | HIT@1 |
| case05.m4a | 5 | 5 | 5 | HIT@1 | HIT@1 |
| case06.m4a | 6 | 6 | 6 | HIT@1 | HIT@1 |
| case07.m4a | 1 | 1 | 1 | HIT@1 | HIT@1 |
| case08.m4a | 7 | 7 | 7 | HIT@1 | HIT@1 |
| case09.m4a | 8 | 8 | 8 | HIT@1 | HIT@1 |
| case10.m4a | — | — | — | empty | empty |

Summary: 10 cases (9 with a spoken material, 1 empty control); keyword hit@1
9/9, hit@3 9/9; Pinecone hit@1 9/9, hit@3 9/9; top-1 agree 10/10; top-3 set
agree 10/10. Artifacts: `runs/pinecone_compare_20261227T010020Z.csv/.json`,
`runs/pinecone_compare_run.log`.

### 2.6 Stage 1 — persistent service on Sprite — 2026-12-27 22:24–22:26, Live

- Unit `deploy/oga-said.service` installed at
  `/etc/systemd/system/oga-said.service`, enabled; uvicorn on `0.0.0.0:8080`
  with `--no-access-log`; `Restart=always`, `RestartSec=2`.
- Secrets only in `/home/sprite/.config/oga-said/service.env` (dir 0700, file
  0600, outside repo, loaded via `EnvironmentFile=`); unit file contains zero
  secret lines.
- Old console `nohup` uvicorn (PID 900) stopped. systemd started PID 1344 at
  22:24:41Z: local `/builder/login` 200, external login 200, wrong passcode
  POST 401, journal 5 lines with 0 gateway/passcode hits,
  `/proc/1344/environ` had all 9 variable names (names only checked).
- **SIGKILL recovery:** kill PID 1344 at 22:25:12Z → systemd restarted PID
  1433 at 22:25:14Z (`ActiveState=active`, `SubState=running`,
  `NRestarts=1`); local login 200, wrong passcode 401, external login 200.
- **Manual restart:** `systemctl restart oga-said.service` → PID 1477, active,
  local + external login 200.
- **Cold boot was NOT tested** (the Sprite was not rebooted).

### 2.7 Stage 2 deploy — Pinecone first with keyword fallback — 2026-12-27 22:38:03, Live

- New code pushed via tar stream, `__pycache__` cleared, `systemctl restart`
  → PID 1518 at 22:38:03Z, `NRestarts=0`, active.
- Local `/builder/login` 200, wrong passcode POST 401, external login 200
  (1.23 s); journal 13 lines, 0 gateway/passcode hits; `/proc/1518/environ`
  had 9 matching names.
- DB migration added `search_engine`, `search_fallback`; existing demo
  project/request (8 BOQ lines, request 1 approved, evidence uploaded)
  unchanged.
- Full offline suite on the Sprite after deploy: **184 tests OK, exit 0**
  (`runs/sprite_tests_final.log`, `SPRITE_TESTS_EXIT=0`).

### 2.8 Live E2E #2 — Pinecone first — 2026-12-27 22:40:28, Live

One run through the live app on port 8080 with real Deepgram, Gemini,
Pinecone and Box. Log is sanitized (passcode, approval token and gateway URLs
never written). Script exit **0** (`runs/e2e_stage2.log`).

| step | live result |
| - | - |
| Builder login | HTTP 200 |
| Create project | id `99d9c847b8ed`, name "Stage 2 Pinecone E2E 20261227T224028Z" |
| Import `tests/boq-demo.csv` | HTTP 200, 8 BOQ lines; project-scoped Pinecone upsert issued |
| Upload real voice `case01.m4a` | HTTP 200; request id 2 |
| Search engine | **`search_engine=pinecone`**, `search_fallback` empty; review card headline "Pinecone search, top 3"; top-3 line numbers `[1]` |
| Decision | `MORE_OF_ITEM`, matched line 1, **NGN 37,000.00** (3,700,000 kobo) |
| Send | HTTP 200, approval link minted |
| Client GET approval page | HTTP 200; request stayed `sent` (GET never approves) |
| Client POST approve | HTTP 200, "Approval recorded"; request `approved` |
| Box evidence | `evidence_status=uploaded`, name `oga-said-99d9c847b8ed-request-2-approved.zip`, file id `2682982650480` |
| Replay GET | HTTP **410** |

---

## 3. Offline batches

### 3.1 Full test suite — 2026-12-27, Offline

No live API is called: Deepgram/Gemini/Pinecone/Box are replaced by fakes or
local stub HTTP servers on `127.0.0.1`; SQLite and audio files are temporary.

| environment | command | result | exit |
| - | - | - | - |
| Local Windows `.venv` (Python 3.12.1, FastAPI 0.168.5, uvicorn 0.58.0) | `.venv/Scripts/python.exe -m unittest discover -s tests` | **Ran 184 tests … OK** | **0** |
| Local plain `py -3` (Python 3.12.1, no FastAPI) | `py -3 -m unittest discover -s tests` | **Ran 159 tests … OK (skipped=25)** | **0** |
| Sprite `fierce-amber-dragon` (Python 3.14.8, same deps) | `.venv/bin/python -m unittest discover -s tests` | **Ran 184 tests in 8.096s … OK** | **0** |

The 25 skipped tests on plain `py -3` are `tests/test_core_web.py`
(web/API tests require FastAPI/uvicorn).

Per-module counts (sum = 184):

| module | tests | what it covers |
| - | - | - |
| `test_compare.py` | 32 | item/quantity normalisation and comparison |
| `test_gateway.py` | 19 | URL building, connector defaults, no API keys in bodies |
| `test_pipeline_stub.py` | 12 | CLI plumbing end-to-end against a local stub gateway (mock, not live) |
| `test_money.py` | 9 | naira/kobo/quantity integer math |
| `test_boq.py` | 8 | BOQ CSV validation and atomic errors |
| `test_keyword_search.py` | 9 | tokenizer, ranking, top-3, determinism |
| `test_rules.py` | 23 | `MORE_OF_ITEM` / `NEW_ITEM` / `IN_SCOPE` / `UNSURE`, kobo pricing |
| `test_evidence.py` | 13 | evidence zip contents/manifest, Box upload via stub, folder mismatch stops |
| `test_core_web.py` | 25 | web flow, adversarial tests, Pinecone-first + fallback |
| `test_pinecone_search.py` | 12 | Pinecone request shapes, errors, offline compare run (legacy path) |
| `test_boq_search.py` | 22 | project-scoped Pinecone, fallback matrix, DB migration |

Adversarial coverage in `test_core_web.py`: prompt/HTML injection escaped and
decision unchanged; hostile extra extraction keys dropped; transcript/BOQ text
treated as data; cross-project access 404 and isolation; approval-link replay,
expiry at exactly 72 h, tampering; GET never approves; auth/session expiry;
evidence failure still records the decision; send rules (UNSURE/IN_SCOPE/
unpriced NEW_ITEM refused 409).

Pinecone integration coverage (offline): project-scoped `_id`/`project_id`
documents, invalid project ids rejected, 10 s upsert / 5 s search timeouts,
filter + include_fields shape, tampered metadata ignored and money from
SQLite, foreign/malformed matches dropped, fallback on timeout / HTTP error /
missing `PINECONE_GW` / empty result / raising helper, upsert failure never
fails BOQ import, gateway base masked in fallback reason, idempotent migration
of an old DB, review card engine label, evidence `price.json` fields.

### 3.2 Security / private-file scan — 2026-12-27, Offline

Scope: everything that would be committed (repo minus `.gitignore` entries).
Checked for: passcode values, gateway/connector URLs and connection ids, API
key shapes, bearer tokens, approval tokens, `.env`/`service.env`, SQLite DBs,
real audio. Result: **clean**; only placeholder/example strings in tests
(`https://gw.example/...`, `conn_abc`, stub paths on `127.0.0.1`) and the
public app URL. `.gitignore` excludes `tests/audio/`, `tests/audio-real/`,
audio extensions, `runs/`, `data/`, `.venv/`, `*.env`, `*.sqlite*`, `*.db`,
key/pem files, `__pycache__/`.

---

## 4. Exit codes

`killtest.py`

| code | meaning |
| - | - |
| 0 | ran; ≥ 8/10 passed (`KILL TEST: PASS`) |
| 1 | ran; < 8/10 passed (`KILL TEST: FAIL`) |
| 2 | config/setup error (missing env, missing cases/audio, bad header, bad `--out-dir`); no API calls |
| 3 | gateway error (HTTP 401/403/404 or unreachable); run aborted, no table |

`box_check.py`

| code | meaning |
| - | - |
| 0 | folder proven and upload 2xx (or `--dry-run` proved the folder) |
| 2 | config error, or folder name/path mismatch (nothing uploaded) |
| 3 | Box lookup/upload failed (nothing uploaded on lookup failure) |

`pinecone_compare.py`

| code | meaning |
| - | - |
| 0 | index upserted, every line searchable, report saved |
| 2 | config/setup error; no calls made |
| 3 | gateway error or documents not searchable before `--ready-timeout`; no report |

`killtest.py --check-config` exits 0 when config is complete (no API calls),
2 when something is missing.

---

## 5. Reproduction

### 5.1 Offline tests (no network, no env vars needed)

```bash
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py" -v   # 184 OK
py -3 -m unittest discover -s tests -p "test_*.py"                            # 159 OK, 25 skipped
```

On Linux/Sprite the same is
`python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt && .venv/bin/python -m unittest discover -s tests -p "test_*.py"`.

### 5.2 Environment variables (names only; values stay out of the repo)

External calls only work from inside a Sprite through its connectors; the code
appends provider paths to these base URLs and never builds or stores an API
key.

| name | used by | note |
| - | - | - |
| `DEEPGRAM_GW` | killtest, app | Deepgram connector gateway base URL |
| `GEMINI_GW` | killtest, app | Gemini connector gateway base URL |
| `BOX_GW` | box_check, app | Box connector gateway base URL |
| `BOX_FOLDER_ID` | box_check, app | numeric target Box folder id |
| `PINECONE_GW` | pinecone_compare, app | Pinecone connector gateway base URL |
| `OGASAID_PASSCODE` | app | builder login passcode; if unset login returns 503 |
| `OGASAID_GEMINI_MODEL` | optional | default `gemini-3.5-flash-lite` |
| `OGASAID_BOX_FOLDER_NAME`, `OGASAID_BOX_FOLDER_PATH` | optional, recommended | stop before writing on folder mismatch |
| `OGASAID_DEEPGRAM_MODEL`, `OGASAID_DEEPGRAM_LANGUAGE` | optional | defaults `nova-3`, `en` |
| `OGASAID_PINECONE_INDEX` | optional | default `oga-said-boq` |

Paths appended by the code (see the connector **API Usage** pages):
Deepgram `POST /v1/listen?model=nova-3&smart_format=true&language=en`;
Gemini `POST /v1beta/models/<model>:generateContent`;
Box `GET /2.0/folders/<id>?fields=name,type,path_collection,item_count` and
`POST /upload/files/content`;
Pinecone `POST /indexes/<index>/namespaces/__default__/documents/upsert` and
`.../documents/search` with header `X-Pinecone-Api-Version: 2026-10`.

### 5.3 Kill test

```bash
# synthetic (made-up TTS) suite — tests/cases.csv + tests/audio/case01.wav..case10.wav
powershell -NoProfile -ExecutionPolicy Bypass -File tools/make_audio.ps1   # regenerate TTS clips if missing
python killtest.py --suite synthetic --check-config ; echo "exit=$?"
python killtest.py --suite synthetic ; echo "exit=$?"                       # target >= 8/10

# real-voice suite — requires private files tests/audio-real/cases-real.csv + case01..10.m4a (not in repo)
python killtest.py --suite real --check-config ; echo "exit=$?"
python killtest.py --suite real ; echo "exit=$?"
```

`killtest.py --check-config` prints the exact URLs it will call without making
any request. `tests/audio/` and `tests/audio-real/` are git-ignored; the
made-up TTS clips are regenerated by `tools/make_audio.ps1`, and real
recordings are supplied privately.

### 5.4 Box folder proof

```bash
python box_check.py --dry-run ; echo "exit=$?"
python box_check.py ; echo "exit=$?"
```

With `OGASAID_BOX_FOLDER_NAME`/`OGASAID_BOX_FOLDER_PATH` set, a mismatch stops
with exit 2 before any upload.

### 5.5 Pinecone comparison (legacy project-less path)

Requires the `oga-said-boq` document index (schema field `text`, full-text
search, no embedding model) and `PINECONE_GW`.

```bash
python pinecone_compare.py --out-dir runs ; echo "exit=$?"
python pinecone_compare.py --out-dir runs --skip-upsert    # read-only rerun
```

### 5.6 Run the app

Local:

```bash
OGASAID_PASSCODE='choose-a-passcode' ./.venv/Scripts/python.exe -m uvicorn app:create_app --factory --host 127.0.0.1 --port 8000
# open http://127.0.0.1:8000/builder
```

Sprite (systemd, as deployed):

```bash
# unit file: deploy/oga-said.service -> /etc/systemd/system/oga-said.service
# env file (outside repo, 0700 dir / 0600 file): /home/sprite/.config/oga-said/service.env
sudo systemctl daemon-reload
sudo systemctl enable --now oga-said.service
systemctl status oga-said.service
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:8080/builder/login
```

The unit runs uvicorn with `--no-access-log` so approval tokens in URLs are
never written to the journal.

### 5.7 One live E2E (sanitized)

The Stage 2 E2E script lived in `runs/e2e_stage2.py` (git-ignored, not
committed; it reads `OGASAID_PASSCODE` from the environment and prints no
secrets). It performs: login → create project → import `tests/boq-demo.csv`
→ upload `tests/audio-real/case01.m4a` → read the request row and review page
→ Send → GET approval page (must not approve) → POST approve → confirm
evidence uploaded → GET replay (expect 410). Its sanitized output is preserved
in `runs/e2e_stage2.log` and summarised in §2.8.

To exercise the fallback manually: unset `PINECONE_GW` (or point it at a bad
route) before a voice-note upload; the request row records
`search_engine=keyword` and a masked `search_fallback` reason, and the review
card still renders keyword matches.

---

## 6. Artifact hashes (SHA-256, `runs/` is git-ignored)

| artifact | SHA-256 |
| - | - |
| `killtest_20261226T235431Z.csv` | `9a8244d6f5a9ef3101e44c1fc81fde7c4d9278d37bd54fbe62e84d6000110a85` |
| `killtest_20261226T235431Z.json` | `9c9ba32bc4973ac7dd94a6c45f1e80acc39a71cc7671ee56e687b1050c5d5a56` |
| `killtest_20261227T001607Z.csv` | `96b9e345a1df0d0537e602a55c3671f1d058a46e1b879ac5eb843aede0d1e6a2` |
| `killtest_20261227T001607Z.json` | `a724ef0fee8c86135ca2f044b082ca2b3bd41c6a3874374f8cf7f0f1f70b2c3f` |
| `box_check_20261226T235511Z.json` | `a092c3fb83a8495cb8964d80e31b3b2e62e4f90b7a825e6c3bd8da7650dd54c8` |
| `oga-said-box-check-20261226T235511Z.txt` | `db475f8a812e93c735de736487d002b33a00c02948c6c9bd1346dd79640e2411` |
| `pinecone_compare_20261227T010020Z.csv` | `c5f39ef4d0d223ed66e078cc52d03a9ad850b7a413b5df42d3a986eec39450eb` |
| `pinecone_compare_20261227T010020Z.json` | `c62a73c720e63d56c80771725c048e792e8e4fbc3458620c0a8668ec7f823e1e` |
| `pinecone_compare_run.log` | `66951c986666442001a63f19b085b7862ba8c4f71f1e62de2886a9eec6edf97f` |
| `e2e_stage2.log` | `d7a7e240bdd4b84623aef17146b6d82df2385a81b0ab93efbff6bea47cce57eb` |
| `sprite_tests_final.log` | `bb652cdc6767b7e95f7cebb444eb05c4d58d094b9c9b0a2ff9deac7b98e7c220` |

The two `*_error.json` artifacts from the 2026-12-26 HTTP 404 attempts are also
in `runs/` but contain the connector gateway URL, so they are intentionally not
quoted here or committed.
