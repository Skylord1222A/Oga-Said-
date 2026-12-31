# Oga Said — proofs, test batches and reproduction

Every number on this page comes from a recorded run on 2026-12-26/27/28/29 (UTC).
Nothing is estimated or invented. Each batch is labelled **Live** (real
Deepgram / Gemini / Pinecone / Box through Fly.io Sprites connectors) or
**Offline** (local fakes, stub gateways, temp SQLite, no network).
The 2026-12-28 local runs were executed at 23:2x UTC on 2026-12-27.
The builder-feedback build local tests + volume rerun were executed on
2026-12-28 01:0x–01:36 UTC; its Sprite deploy/tests ran 2026-12-28 ~01:2x UTC;
the service restart and live E2E ran 2026-12-28 23:07–23:11 UTC.
The pre-submission fixes build was deployed and restarted on 2026-12-29
00:50:26 UTC; its Sprite offline suite ran at ~00:51 UTC; its live E2E #4 ran
01:03–01:05 UTC; its final local suites and 1000-case harness rerun ran
01:1x–01:19 UTC.
The financial-correctness + judge-demo build was deployed to the Sprite at
02:24 UTC, its live E2E #5 ran 02:25–02:34 UTC (three attempts: a transient
502, then a real finding about the built-in sample clip, then a clean run),
the sample-clip fix was deployed and the service restarted at 02:32:39 UTC,
and the final local suites and 1000-case harness rerun ran 02:45-02:48 UTC.
The **Phase 4** build (CI workflow, updated AGENTS.md, dashboard pending
approvals, builder-only Box evidence search, confusing-BOQ benchmark, global
README pitch) was deployed to the Sprite at 03:06 UTC on 2026-12-29, its
Sprite offline suite ran at 03:06:28–03:07:03 UTC (332 tests, OK), the service
was restarted at 03:07:10 UTC, the live confusing-BOQ benchmark ran at
03:07:47 (attempt 1: upsert gateway timeout, exit 3) and 03:08:06 UTC
(attempt 2: success, exit 0), the live check ran at 03:09:31–03:09:57 UTC
(16/16 after fixing one check-script assertion, §2.17), and the final local
suites and 1000-case harness rerun ran 03:17:06–03:27:45 UTC
(venv suite 03:17:06–03:24:48, plain `py -3` 03:24:48–03:25:01, volume
harness 03:25:01–03:27:45).
The **Phase 5** targeted proof (no app code change: a new offline 100-case
adversarial harness `adversarial_test.py`, a new 50-phrase confusing-BOQ
benchmark against a made-up 50-line BOQ, full suite + 1000-case rerun, secret
scan) ran on 2026-12-29: the live Pinecone benchmark #3 ran on the Sprite at
03:51:16 UTC (first attempt, exit 0; only the Pinecone connector was called),
the local adversarial harness first ran at 03:54:50 UTC (93/100 — seven
harness expectation mistakes, no app change, §3.12) and passed **100/100 at
03:58:04 UTC**, the Sprite offline suite ran 04:00:27–04:00:59 UTC (332 tests,
OK, log mtime 04:00:59 UTC), the local suites ran 03:58:27–04:07:02 UTC (plain
`py -3` 217 OK + 115 skipped, venv 332 OK, log mtime 04:07:02 UTC), and the
1000-case harness finished at 04:02:56 UTC (1000/1000 PASS). No app code
changed, so the Sprite service was not redeployed or restarted.
The **audit P0/P1 fix build** (missing unit → UNSURE; transcript removal
wording overrides positive action; duplicate upload fingerprint +
idempotency key + explicit override; streaming ASGI body limit → 413; receipt
expiry 72 h after decision + "Name supplied by link holder" wording; `/try`
and README transparency + Judge-in-30-seconds; CI adversarial step) was
written 2026-12-29, passed its offline gates first (venv suite 365/365 OK,
`py -3` 232 OK + 133 skipped, volume 1000/1000 at 22:34:15 UTC, adversarial
100/100 at 22:32:13 UTC), was deployed to the Sprite and restarted at 22:34:54
UTC (then again at 22:43:33 UTC to clear the in-memory `/try` limiter), passed
the Sprite suite 365/365 and external read-only GETs, and passed **Live E2E #6
90/90** on attempt 4 at 22:51:38 UTC (project `ed823ee85cc1`, Deepgram + Gemini
+ Pinecone + Box). Attempts 1–3 of that E2E are disclosed in §2.20.
The **submission-blocker fix build** (2026-12-30; only `rules.py`, a new test
file and docs changed: spoken removal phrases "We no go use …", "Cut … from
…", "no charge" → UNSURE / no amount / not sendable; quantities above 20× the
BOQ line or covered quantity → UNSURE with a warning; README trimmed with the
long history moved to appendix §9; claims corrected; repo metadata prepared
but not applied because `gh` is absent) passed its offline gates first (venv
suite 373/373 OK, `py -3` 238 OK + 135 skipped, volume 1000/1000 at 00:56:11
UTC, adversarial 100/100 at 00:57:42 UTC, §3.18), was uploaded to the Sprite
(SHA-256 local = Sprite), passed the Sprite suite 373/373 (§3.18), was
restarted at 00:58:04 UTC Sprite clock (§2.21), passed the external read-only
GETs (§2.21), was pushed to GitHub and passed GitHub Actions CI run
`52650835393` on commit `e3da22c` (success, §3.20). No live
voice E2E or `/try` POST was run on this build (rules-only change; the new
rules are proven offline and by the Sprite suite). Note: the Sprite VM clock
was about 7 minutes behind the local Windows clock at that time (restart at
Sprite 00:58:04 UTC = local ~01:05 UTC).
The **cold boot verification** (2026-12-31 local UTC; no code change, commit
`fe2a0dc`) cold-stopped the Sprite through the official Sprites 2 lifecycle
API (`POST /v1/sprites/fierce-amber-dragon/stop {"cold":true}` → status
`cold`) and started it again (`POST /start` → `vm from=stopped`, new boot);
systemd started the enabled `oga-said.service` by itself on the new boot (no
manual service start), the first 15-second poll returned 200 on `/try` and
`/builder/login` (downtime 8 s from stop completion, 10 s from stop request),
and the read-only GET live check passed (§2.22). The Sprite VM clock was
again about 7 minutes behind the local Windows clock.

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
| Keyword vs Pinecone comparison on 10 real-voice cases (8-line demo BOQ; §2.5) | 2026-12-27 01:00:20 | Live | keyword 9/9 hit@1 and 9/9 hit@3, Pinecone 9/9 hit@1 and 9/9 hit@3, top-1 agree 10/10, top-3 set agree 10/10 — **ceiling effect** (9 target cases + 1 empty control); not evidence that Pinecone is better | **0** |
| Persistent systemd service: start, SIGKILL recovery, manual restart | 2026-12-27 22:24–22:26 | Live | active, login 200 local + external, wrong passcode 401 | — |
| Stage 2 deploy (Pinecone-first app) + restart | 2026-12-27 22:38:03 | Live | active PID 1518, login 200 local + external, DB migrated | — |
| Live E2E #2 — Pinecone first, with fallback | 2026-12-27 22:40:28 | Live | `search_engine=pinecone`, `MORE_OF_ITEM` NGN 37,000, approved, Box zip uploaded, replay 410 | **0** |
| Volume + adversarial harness — 1000 deterministic cases (`volume_test.py`, before feedback build) | 2026-12-28 local (2026-12-27 23:26:04 UTC) | Offline/stubbed | **1000/1000 PASS**, 0 failed | **0** |
| Volume + adversarial harness rerun on the builder-feedback build (`volume_test.py`) | 2026-12-28 01:36:07 UTC | Offline/stubbed | **1000/1000 PASS**, 0 failed | **0** |
| Automated test suite, local Windows venv (before feedback build) | 2026-12-28 local | Offline | **185/185 OK** | **0** |
| Automated test suite, plain `py -3` (before feedback build) | 2026-12-28 local | Offline | 160 OK, **25 skipped** | **0** |
| Automated test suite, Sprite `~/oga-said/.venv` (before feedback build) | 2026-12-28 local | Offline | **185/185 OK** (7.476 s) | **0** |
| Automated test suite, local Windows `.venv` (builder-feedback build) | 2026-12-28 01:2x UTC | Offline | **245/245 OK** (188.404 s, 0 skipped) | **0** |
| Automated test suite, plain `py -3` (builder-feedback build) | 2026-12-28 01:2x UTC | Offline | **182 OK + 63 web tests skipped** (10.439 s) | **0** |
| Automated test suite, Sprite `~/oga-said/.venv` (builder-feedback build) | 2026-12-28 01:26:58 UTC | Offline | **245/245 OK** (16.185 s) | **0** |
| Live deploy of removal/change fix + restart | 2026-12-28 local | Live | active PID 2027, `NRestarts=0`, login 200 local + external | — |
| Deploy of builder-feedback build + restart | 2026-12-28 23:07:46 UTC | Live | active `MainPID=2325`, `NRestarts=0`; local login 200, external login 200, external `/static/recorder.js` 200 (CSP present) | — |
| Live E2E #3 (builder-feedback build), run 1 | 2026-12-28 23:09:50–23:10:16 UTC | Live | flow completed: `.xlsx` preview→confirm, real voice `MORE_OF_ITEM` NGN 37,000, custom edit + price, Send, approve, Box zip uploaded (file id `2685058134260`); harness **25/28** because of 3 harness-check bugs (header casing, recorder check on the wrong page; §2.10), `search_engine=keyword` (Pinecone not ready after 15 s) | 1 (harness) |
| Live E2E #3 (builder-feedback build), clean rerun | 2026-12-28 23:10:49–23:11:20 UTC | Live | **28/28 checks PASS**, `search_engine=pinecone` (no fallback), `MORE_OF_ITEM` NGN 37,000, edit→custom NGN 155,001 (fee NGN 5,000)→edit back→NGN 37,000, WhatsApp share link, receipts `.txt`/`.pdf`, Box zip `oga-said-36990e7c2539-request-4-approved.zip` (file id `2685060993588`), totals 4,686,000 + 37,000 = 4,723,000, replay **410** | **0** |
| Secret/private-file scan + ignore audit (builder-feedback build) | 2026-12-28 | Offline | clean (43 commit-eligible files; see §3.3) | — |
| Builder validation — pre-pilot builder replies (role-only, no names) | 2026-12-28 | Field feedback, self-reported (not usage, not live API) | **10 builders replied**: 8 completed approval/rejection, 1 stopped before client link, 1 dashboard-only; stated WTP **₦2,000–15,000/month**; **0 paying users, 0 revenue** | — |
| Deployment of pre-submission fixes build + restart | 2026-12-29 00:50:26 UTC | Live (deploy only) | active, `MainPID=2428`, `NRestarts=0`; local login 200, local `/try` 200; external login 200, external `/try` 200, external `/static/recorder.js` 200 | — |
| Automated test suite, Sprite `~/oga-said/.venv` (final pre-submission code) | 2026-12-29 ~00:51 UTC | Offline | **280/280 OK** (22.843 s) | **0** |
| Live E2E #4 (final build), run 1 | 2026-12-29 01:03:08 UTC project create | Live | project `dd7d3eb98980`; **8/9 checks**: BOQ preview/confirm etc. passed, first voice upload returned **502** (transient gateway error), script exit 1; no request row created; sanitized output overwritten by the retry (not retained) | 1 |
| Sanitized gateway diagnostic right after the 502 | 2026-12-29 01:03–01:04 UTC | Live | `TRANSCRIBE_OK len=42`, `EXTRACT_OK item=socket outlet qty=2 qtype=additional`, exit 0 | **0** |
| Live E2E #4 (final build), clean rerun | 2026-12-29 01:04:15–01:04:51 UTC | Live | **60/60 checks PASS**, exit **0** — project `8df053ed0526`; see §2.13 | **0** |
| Automated test suite, local Windows `.venv` (final pre-submission code) | 2026-12-29 01:1x UTC | Offline | **280/280 OK** (246.857 s, 0 skipped) | **0** |
| Automated test suite, plain `py -3` (final pre-submission code) | 2026-12-29 01:1x UTC | Offline | **195 OK + 85 web tests skipped** (7.437 s) | **0** |
| Volume + adversarial harness rerun on the final pre-submission code | 2026-12-29 01:19:11 UTC | Offline/stubbed | **1000/1000 PASS**, 0 failed — R 300, M 110, K 120, S 130, A 160, I 120, P 60 | **0** |
| Secret/private-file scan (pre-submission fixes build) | 2026-12-29 | Offline | clean (see §3.6) | — |
| Automated test suite, Sprite `~/oga-said/.venv` (Phase 3 build, first deploy) | 2026-12-29 02:24 UTC | Offline | **305/305 OK** (28.309 s) | **0** |
| Automated test suite, Sprite `~/oga-said/.venv` (Phase 3 build, final code incl. sample-clip fix) | 2026-12-29 02:31 UTC | Offline | **305/305 OK** (27.814 s) | **0** |
| Deploy of financial-correctness + judge-demo build + restart | 2026-12-29 02:32:39 UTC | Live (deploy only) | active, `MainPID=3427`, `NRestarts=0`; local login 200, local `/try` 200; external login 200, external `/try` 200, external `/static/recorder.js` 200 | — |
| Live E2E #5 (Phase 3 build), attempt 1 | 2026-12-29 02:25:30 UTC project create | Live | project `b8f9d907a3f2`; **48/49 checks**, then 2nd voice upload returned **502** (transient gateway error), script exit 1; request 7 approved, Box zip file id `2685287540680`; sanitized output kept (§2.15) | 1 |
| Live E2E #5 (Phase 3 build), attempt 2 | 2026-12-29 02:26:26 UTC project create | Live | project `c213079dc420`; **82/83 checks**; only `try_sample_result` failed: live transcript "We need 15 boxes of floor tiles for the living room." → quantity type unclear, demo showed no price/preview. Fixed by a new sample clip saying "extra" (§2.15) | 1 |
| Live E2E #5 (Phase 3 build), attempt 3, final code | 2026-12-29 02:32:57–02:33:34 UTC | Live | **83/83 checks PASS**, exit **0** — project `7e6ef9e955c0`; see §2.15 | **0** |
| Automated test suite, local Windows `.venv` (Phase 3 build, final code) | 2026-12-29 02:41-02:47 UTC | Offline | **305/305 OK** (344.311 s, 0 skipped) | **0** |
| Automated test suite, plain `py -3` (Phase 3 build, final code) | 2026-12-29 02:47 UTC | Offline | **206 OK + 99 web tests skipped** (10.338 s) | **0** |
| Volume + adversarial harness rerun on the Phase 3 final code | 2026-12-29 02:47:43 UTC | Offline/stubbed | **1000/1000 PASS**, 0 failed — R 300, M 110, K 120, S 130, A 160, I 120, P 60 | **0** |
| Secret/private-file scan (Phase 3 build) | 2026-12-29 | Offline | clean (see §3.8) | — |
| Confusing-BOQ benchmark #2 — Pinecone vs keyword, project-scoped `bench-confusing-20261229`, 20 near-duplicate lines, 10 real-voice transcripts (§2.16) | 2026-12-29 03:08:06 UTC | Live (Pinecone only; no new voice calls) | keyword **9/9 hit@1, 9/9 hit@3**; Pinecone **8/9 hit@1, 9/9 hit@3**; top-1 agree 4/10, top-3 set agree 9/10; primary line at top-1: keyword 8/9, Pinecone 2/9 | **0** |
| Confusing-BOQ benchmark #2, attempt 1 | 2026-12-29 03:07:47 UTC | Live | **GATEWAY ERROR: POST gateway request failed: timed out after 10.0s**; no report saved | 3 |
| Automated test suite, Sprite `~/oga-said/.venv` (Phase 4 build) | 2026-12-29 03:06:28–03:07:03 UTC | Offline | **332/332 OK** (34.065 s) | **0** |
| Deploy of Phase 4 build + restart | 2026-12-29 03:06–03:07:10 UTC | Live (deploy only) | active, `MainPID=3892`, `NRestarts=0`; external login 200, external `/try` 200, external `/static/recorder.js` 200, `/builder` 303→login, `/builder/evidence` 303→login | — |
| Live check of Phase 4 pages (read-only GETs on the running Sprite, real DB) | 2026-12-29 03:09:31–03:09:57 UTC | Live | **16/16 checks PASS**, exit **0** (§2.17; first pass 15/16 because the check script expected a pending summary line on a project that has 0 pending — the page correctly shows the empty state) | **0** |
| Automated test suite, local Windows `.venv` (Phase 4 build) | 2026-12-29 03:17:06–03:24:48 UTC | Offline | **332/332 OK** (459.803 s, 0 skipped) | **0** |
| Automated test suite, plain `py -3` (Phase 4 build) | 2026-12-29 03:24:48–03:25:01 UTC | Offline | **217 OK + 115 web tests skipped** (11.757 s) | **0** |
| Volume + adversarial harness rerun on the Phase 4 build | 2026-12-29 03:27:45 UTC | Offline/stubbed | **1000/1000 PASS**, 0 failed — R 300, M 110, K 120, S 130, A 160, I 120, P 60 | **0** |
| Secret/private-file scan (Phase 4 build) | 2026-12-29 | Offline | clean (see §3.10) | — |
| GitHub Actions run for push `cdfe30b` (`.github/workflows/tests.yml`) | 2026-12-29 03:23:29–03:24:22 UTC | GitHub-hosted runner (offline tests) | run `52440548887` **completed / success** — both jobs success: Python 3.14 pure-stdlib unit tests, and Python 3.12 offline suite + 1000-case harness | 0 (run conclusion: success) |
| Confusing-BOQ benchmark #3 — Pinecone vs keyword, project-scoped `bench-phrases-50-20261229`, 50-line made-up BOQ (cement, sand, blocks, tiles, paint, roofing, cable, pipe, sockets), 50 hand-written made-up phrases (§2.18) | 2026-12-29 03:51:16 UTC | Live (Pinecone only; no voice calls) | keyword **49/50 hit@1, 50/50 hit@3**; Pinecone **50/50 hit@1, 50/50 hit@3**; top-1 agree 48/50, top-3 set agree 30/50; primary line at top-1: keyword 49/50, Pinecone 49/50 — **mixed, not evidence that Pinecone is better** | **0** |
| Offline adversarial proof — 100 targeted cases (`adversarial_test.py`), Phase 5 | 2026-12-29 03:58:04 UTC | Offline/stubbed | **100/100 PASS**, 0 failed — D 15, P 11, S 11, U 12, L 14, C 12, G 11, A 7, T 7 (§3.12). First run 03:54:50 UTC: 93/100, exit 1 — seven harness expectation mistakes, no app bug, fixed in the harness only | **0** |
| Automated test suite, Sprite `~/oga-said/.venv` (Phase 5 proof, same app code as Phase 4) | 2026-12-29 04:00:27–04:00:59 UTC | Offline | **332/332 OK** (31.920 s) | **0** |
| Automated test suite, local Windows `.venv` (Phase 5 proof, same app code) | 2026-12-29 03:58:29–04:07:02 UTC | Offline | **332/332 OK** (513.479 s, 0 skipped) | **0** |
| Automated test suite, plain `py -3` (Phase 5 proof, same app code) | 2026-12-29 03:58:27–03:58:45 UTC | Offline | **217 OK + 115 web tests skipped** (17.582 s) | **0** |
| Volume + adversarial harness rerun (Phase 5 proof, same app code) | 2026-12-29 04:02:56 UTC | Offline/stubbed | **1000/1000 PASS**, 0 failed — R 300, M 110, K 120, S 130, A 160, I 120, P 60 | **0** |
| Secret/private-file scan (Phase 5 proof) | 2026-12-29 | Offline | clean (see §3.14) | — |
| Phase 5 deploy status (no app code changed) | 2026-12-29 04:07 UTC check | Live (read-only state check) | **no deploy, no restart**; `ActiveState=active`, `SubState=running`, `MainPID=3892`, `NRestarts=0`, `ActiveEnterTimestamp=Tue 2026-12-29 03:07:10 UTC`; app files SHA-256 identical local = Sprite (§3.13) | — |
| Automated test suite, local Windows `.venv` (audit P0/P1 fix build) | 2026-12-29 (local Windows; finished before 22:32 UTC) | Offline | **365/365 OK** (680.824 s, 0 skipped) | **0** |
| Automated test suite, plain `py -3` (audit P0/P1 fix build) | 2026-12-29 | Offline | **232 OK + 133 web tests skipped** (24.583 s) | **0** |
| Automated test suite, Sprite `~/oga-said/.venv` (audit P0/P1 fix build) | 2026-12-29 ~22:41–22:42 UTC | Offline | attempt 1 **364/365** (exit 1: stale workflow file on Sprite only) → uploaded new `.github/workflows/tests.yml`, attempt 2 **365/365 OK** (35.956 s) — §3.15 | **0** (attempt 2) |
| Offline adversarial proof — 100 targeted cases, rerun on audit P0/P1 fix build | 2026-12-29 22:32:13 UTC | Offline/stubbed | **100/100 PASS**, 0 failed — D 15, P 11, S 11, U 12, L 14, C 12, G 11, A 7, T 7 | **0** |
| Volume + adversarial harness rerun (audit P0/P1 fix build) | 2026-12-29 22:34:15 UTC | Offline/stubbed | **1000/1000 PASS**, 0 failed — R 300, M 110, K 120, S 130, A 160, I 120, P 60, seed 20261228 | **0** |
| Deploy + restart of the audit P0/P1 fix build + external live check | 2026-12-29 22:34:54 / 22:43:33 UTC restart, 22:51:59 UTC GETs | Live (deploy + read-only GETs) | active (running), `MainPID=919`, `NRestarts=0`, `ActiveEnterTimestamp=Tue 2026-12-29 22:43:33 UTC`; login 200, `/try` 200, `/static/recorder.js` 200, `/builder` + `/builder/evidence` 303 → login, `/receipt/not-a-real-token.txt` 404; local = Sprite SHA-256 (§2.19) | — |
| Live E2E #6 — audit P0/P1 fix build, scripted, sanitized | 2026-12-29 22:43–22:51 UTC (attempt 4 log mtime 22:51:38 UTC) | Live (Deepgram + Gemini + Pinecone + Box) | **90/90 checks PASS**, exit **0** — project `ed823ee85cc1`, requests #21–#23; attempts 1 (15/16, harness expectation), 2 (85/90, transient Box gateway HTTP 500 `oauth_unreachable`), 3 (89/90, `/try` per-IP 429 after repeated runs) disclosed in §2.20 | **0** (attempt 4) |
| Secret/private-file scan (audit P0/P1 fix build) | 2026-12-29 | Offline | clean (see §3.16) | — |
| Automated test suite, local Windows `.venv` (submission-blocker fix build) | 2026-12-30 (local clock; log 00:57:47Z start) | Offline | **373/373 OK** (438.705 s, 0 skipped) | **0** |
| Automated test suite, plain `py -3` (submission-blocker fix build) | 2026-12-30 | Offline | **Ran 238 tests … OK (skipped=135)** (32.558 s) | **0** |
| Automated test suite, Sprite `~/oga-said/.venv` (submission-blocker fix build, Python 3.14.8) | 2026-12-30 00:5x UTC (Sprite clock) | Offline | **373/373 OK** (37.753 s) | **0** |
| Volume + adversarial harness rerun (submission-blocker fix build) | 2026-12-30 00:56:11 / 00:57:42 UTC | Offline/stubbed | `volume_test.py` **1000/1000 PASS**, 0 failed (R 300, M 110, K 120, S 130, A 160, I 120, P 60, seed 20261228); `adversarial_test.py` **100/100 PASS**, 0 failed (D 15, P 11, S 11, U 12, L 14, C 12, G 11, A 7, T 7) | **0** |
| Deploy + restart of the submission-blocker fix build + external live check | 2026-12-30 00:58:04 UTC restart (Sprite clock; local ~01:05 UTC), 01:05:32 UTC GETs | Live (deploy + read-only GETs) | active (running), `MainPID=1351`, `NRestarts=0`, `ActiveEnterTimestamp=Wed 2026-12-30 00:58:04 UTC`; login 200, `/try` 200, `/static/recorder.js` 200, `/builder` + `/builder/evidence` 303 → login, `/receipt/not-a-real-token.txt` 404; 6/6 `/try` transparency markers; local = Sprite SHA-256 (§2.21) | — |
| Secret/private-file scan (submission-blocker fix build) | 2026-12-30 | Offline | clean (see §3.19) | — |
| GitHub Actions run for push `e3da22c` (submission-blocker fix build, `.github/workflows/tests.yml`) | 2026-12-30 01:01:04–01:02:20 UTC | GitHub-hosted runner (offline tests) | run `52650835393` **completed / success** — both jobs success: Python 3.14 pure-stdlib unit tests, and Python 3.12 offline suite (373 tests) + 1000-case volume + 100-case adversarial harness | 0 (run conclusion: success) |
| Cold boot verified 31 Dec 2026 — Sprite cold stop/start via the official Sprites API, commit `fe2a0dc` (no code change) | 2026-12-31 01:49:56–01:52:00 UTC local clock (WAT 02:49:56–02:52:00); stop 01:50:31–01:50:33 UTC, start 01:50:37–01:50:40 UTC | Live (Sprites 2 lifecycle API + public read-only GETs) | **PASS** — `stop {"cold":true}` → `stopped/cold`, `start` → `vm from=stopped` (new boot); first 200 `/try` 01:50:41 UTC, `/builder/login` 01:50:42 UTC; **downtime 8 s from stop completion** (10 s from stop request); `oga-said.service` started itself on boot — active (running), enabled, `MainPID=30` (before 1351), `NRestarts=0`, `ActiveEnterTimestamp=2026-12-31 01:43:27 UTC` Sprite clock (1 s after boot 01:43:26); no manual service start; safe GET check 6/6 URLs as expected, `/try` 6/6 transparency markers, sample flow present; nothing deleted, no client approval, no data changed (§2.22) | — |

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

Summary: 10 cases (9 with a spoken material, 1 empty control "I will call
you after lunch."); denominators for hit@1 / hit@3 are the **9 target cases**.
keyword hit@1 9/9, hit@3 9/9; Pinecone hit@1 9/9, hit@3 9/9; top-1 agree
10/10; top-3 set agree 10/10; the empty control returned no suggestion from
either engine. Artifacts: `runs/pinecone_compare_20261227T010020Z.csv/.json`,
`runs/pinecone_compare_run.log`.

Honest reading (added 2026-12-29): this benchmark is at a **ceiling**. The
8-line made-up demo BOQ has one obvious line per spoken phrase, so both
engines are perfect and the run **cannot separate them — it is not evidence
that Pinecone is better** (nor that keyword is better). The saved JSON report
of that same run (`runs/pinecone_compare_20261227T010020Z.json`, summary
`keyword_hit_at_1: 9, keyword_hit_at_3: 9, pinecone_hit_at_1: 9,
pinecone_hit_at_3: 9`) already carries both hit@1 and hit@3; the table above
was transcribed from the CSV, which shows hit@1 columns only. An earlier
README line quoted hit@1 only ("9/9 hit@1 each"); both hit@1 and hit@3 are
now quoted everywhere. Benchmark #2 (§2.16) was built with a 20-line
near-duplicate BOQ to try to break the ceiling.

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
- **Cold boot was NOT tested at this point** (the Sprite was not rebooted
  then; cold boot was verified later, on 2026-12-31, in §2.22).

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

### 2.9 Live deploy of removal/change fix + restart — 2026-12-28 local, Live

After the 1000-case offline run exposed a real rule bug (removal/change notes
were priced as `MORE_OF_ITEM`; see §3.2), `rules.py`, `tests/test_rules.py` and
`volume_test.py` were pushed to `/home/sprite/oga-said` on the Sprite (tar
stream over `sprite exec --stdin`), `__pycache__` was cleared, and the service
was restarted.

| step | result |
| - | - |
| Sprite offline suite `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | **Ran 185 tests in 7.476s … OK**, exit **0** (`SPRITE_TESTS_EXIT=0`) |
| `sudo systemctl restart oga-said.service` | active; `MainPID=2027`, `NRestarts=0` |
| Local login `http://127.0.0.1:8080/builder/login` on the Sprite | HTTP **200** |
| External login `https://fierce-amber-dragon-cam6c.sprites.app/builder/login` | HTTP **200** |

No live Deepgram/Gemini/Pinecone/Box call was made for this deploy or for the
1000-case run.

### 2.10 Live E2E #3 — builder-feedback build — 2026-12-28 23:09–23:11 UTC, Live (Deepgram + Gemini + Pinecone + Box)

Script: `runs/e2e_feedback.py` (git-ignored; reads the passcode from
`OGASAID_PASSCODE` in the Sprite's `service.env`; prints no passcode, approval
tokens or gateway URLs). Sanitized output: `runs/e2e_feedback.log`.

**Run 1 (harness checks 25/28, exit 1 — harness-only bugs).** Project
`c4ed6ed0c253`, request 3, created `2026-12-28T23:09:50.503168+00:00`; approved;
Box zip `oga-said-c4ed6ed0c253-request-3-approved.zip` (file id
`2685058134260`). The full builder flow completed, but 3 checks failed because
of bugs in the throwaway test script, not the app: (a) Starlette lowercases
response header names, so mixed-case header lookups in the script missed
`content-disposition`/`content-type`; (b) the recorder assertion looked at the
review card instead of the project page, where the hold-to-record form lives;
and the script only waited 15 s after BOQ import, so Pinecone was not indexed
yet and search fell back to keyword (`search_engine=keyword`,
`search_fallback=pinecone returned no usable matches`). The script was fixed
(lowercase header lookups, recorder check on the project page, 30 s wait); no
product change was needed. The script is not committed.

**Run 2 (clean rerun, 28/28 checks PASS, exit 0).** Project `36990e7c2539`
(created `2026-12-28T23:10:48.986162+00:00`), request 4 (created
`2026-12-28T23:11:19.907671+00:00`), decided at
`2026-12-28T23:11:20.039227+00:00`, link expiry
`2026-12-31T23:11:20.020842+00:00`.

| check | live result |
| - | - |
| Login with real passcode, create project with company name "Chinedu Builders Ltd" | 303 → project page |
| Build `.xlsx` from `tests/boq-demo.csv` (8 lines, NGN 4,686,000.00) via `tests/xlsx_helper.py`, upload for preview | 200 preview, **0** BOQ lines saved, nothing imported yet |
| Confirm the preview | 303 → 8 BOQ lines; dashboard totals 4,686,000.00 / 0.00 / 4,686,000.00 |
| Upload real Nigerian voice note `tests/audio-real/case01.m4a` (after 30 s Pinecone wait) | request 4: `MORE_OF_ITEM`, socket outlet, line 1, **3,700,000 kobo (NGN 37,000.00)**, sendable; `search_engine=pinecone`, **no fallback** |
| Review card | "In plain words" summary, "Check or edit the details"; project page has hold-to-record button + upload fallback |
| Edit draft to custom item "chandelier" | `NEW_ITEM`, not priced, custom-rate prompt shown, draft only, no link created |
| Custom price 75000.50 + rework fee 5000 | unit rate 7,500,050 kobo, fee 500,000 kobo, amount **15,500,100 kobo (NGN 155,001.00)**, draft only, no links |
| Edit back to the original extraction | re-priced `MORE_OF_ITEM` **3,700,000 kobo**, fee 0, sendable |
| Send | one single-use link; send page WhatsApp share (`wa.me`) text decodes to the exact approval URL and names the company, project, amount and "Single-use link" |
| Receipt before decision | **409** |
| GET approval page | 200 branded ("Chinedu Builders Ltd", requested/sent/expiry timestamps, fee none, amount NGN 37,000.00); GET never approves (still sent) |
| POST approve | decision recorded; Box evidence zip uploaded: `oga-said-36990e7c2539-request-4-approved.zip` (file id `2685060993588`) |
| Receipts after decision | `.txt` and `.pdf` both 200 with correct type/filename, content matches, no token inside |
| Dashboard totals | Original BOQ 4,686,000.00 + Approved Extras 37,000.00 = **New Contract Sum 4,723,000.00** |
| Replay approval GET and POST | **410**, decision unchanged |

Script summary line: `E2E_FEEDBACK_CHECKS total=28 passed=28 failed=0`, exit **0**.

### 2.11 Deploy of the builder-feedback build + restart — 2026-12-28, Live (deploy only)

The builder-feedback app and test files were sent to `/home/sprite/oga-said`
with a tar stream over `sprite exec --stdin`; `__pycache__` and
`tests/__pycache__` were cleared. No live API call was made for the deploy or
the Sprite tests.

| step | result |
| - | - |
| Sprite offline suite `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | **Ran 245 tests in 16.185s … OK**, exit **0** |
| `sudo systemctl restart oga-said.service` | active; `MainPID=2325`, `NRestarts=0` |
| Local login `http://127.0.0.1:8080/builder/login` on the Sprite | HTTP **200** |
| External login `https://fierce-amber-dragon-cam6c.sprites.app/builder/login` | HTTP **200** |
| External `https://fierce-amber-dragon-cam6c.sprites.app/static/recorder.js` | HTTP **200** (`application/javascript`), CSP header present |

### 2.12 Deploy of the pre-submission fixes build + restart — 2026-12-29 00:50:26 UTC, Live (deploy only)

Changed files were sent to `/home/sprite/oga-said` with a tar stream over
`sprite exec --stdin` (`EXTRACT_OK`; `__pycache__` and `tests/__pycache__`
cleared): `app.py`, `compare.py`, `evidence.py`, `gateway.py`, `receipt.py`,
`rules.py`, `store.py`, `tests/test_core_web.py`, `tests/test_feedback_web.py`,
`tests/test_receipt.py`, `tests/test_submission_fixes.py`, `volume_test.py`.
No live API call was made for the deploy or the Sprite tests.

SHA-256 parity local == Sprite (confirmed for these files):

| file | SHA-256 |
| - | - |
| `app.py` | `7658c5b2c95e28b3d2b0746d7fe02ccae309cd7e25b997861a18ad1d2e13deff` |
| `rules.py` | `51260962445cda53bb225ba8a6cb7f6d59b745aab3ffb4790ff4b5974c0749ac` |
| `compare.py` | `d0d29739e154be66000a879245824e78e8eb9d249d29e3b1eee4cbde7d4575cd` |
| `store.py` | `2f121ec9b2edd7ced85ee9d230330a0a7e09c1a17c18143d19a2c10ac9bd94fd` |
| `receipt.py` | `a733cacac80d4bf7257c09dbd07488ed78cea9dd1c5eaa11217a562d9c09e4d9` |
| `evidence.py` | `8edfc7cb3c4b9d5f7f1c586c779705374e36b8455acfb194a5015baa6b40b363` |
| `gateway.py` | `8abe03c0de1638b47d97f7a5bd79732e77783999ac7cf8e926852184bd3640dd` |
| `tests/test_submission_fixes.py` | `51ad1123d8ea968e9edbe90cdb6798d8a6ed9dc2a5e5dafc02a6b040d54f8342` |
| `volume_test.py` | `48857dd453606a28c1c17decaca386da5044729004357421227d85bb20a68b97` |

| step | result |
| - | - |
| Sprite offline suite `.venv/bin/python -m unittest discover -s tests` (final code) | **Ran 280 tests in 22.843s … OK**, exit **0** |
| `sudo systemctl restart oga-said.service` | active; `ActiveEnterTimestamp=Tue 2026-12-29 00:50:26 UTC`, `MainPID=2428`, `NRestarts=0` |
| Local login / local `/try` on the Sprite | HTTP **200** / **200** |
| External login / external `/try` / external `/static/recorder.js` | HTTP **200** / **200** / **200** |

### 2.13 Live E2E #4 — pre-submission fixes build — 2026-12-29 01:03–01:05 UTC, Live (Deepgram + Gemini + Pinecone + Box)

Script: `runs/e2e_submission.py` (git-ignored; reads the passcode from
`OGASAID_PASSCODE`; scrubs passcode, approval tokens, gateway URLs, folder
settings and `conn_` ids from its output). Sanitized output:
`runs/e2e_submission.log` (hash in §6). Three live voice calls in total
(`case01.m4a` → request 5, `case05.m4a` → request 6, `case05.m4a` once on
`/try`) and two Box uploads; every edit, pick, ledger, resend, receipt and
replay step runs through the app's own routes with no extra API calls. Before
the live run the same script was dry-run against a local stub server (fake
voice/evidence, keyword search) and passed 60/60 checks.

**Run 1 (8/9 checks, exit 1 — transient gateway error).** Project
`dd7d3eb98980` (created `2026-12-29T01:03:08.563304+00:00`): login, project,
CSV preview (nothing saved) and confirm passed; the first voice upload
returned **502 Gateway error** and no request row was created. A direct
sanitized call of `gateway.transcribe` + `gateway.extract` on `case01.m4a`
right after returned `TRANSCRIBE_OK len=42` and
`EXTRACT_OK item=socket outlet qty=2 qtype=additional` (exit 0). No product
change was needed. The failed attempt's console output was overwritten by the
retry log and is not kept as an artifact.

**Run 2 (clean rerun, 60/60 checks PASS, exit 0).** Project `8df053ed0526`
(created `2026-12-29T01:04:15.687032+00:00`). Request 5 created
`2026-12-29T01:04:46.928763+00:00`; request 6 created
`2026-12-29T01:04:50.151475+00:00`.

| check group | live result |
| - | - |
| Public Try page + login link (no login) | `GET /try` 200: "No passcode needed", "Demo only", "Sample BOQ (made-up demo data)", "3 tries per hour per visitor and 30 per hour in total", "up to 5.0 MB"; login page links `href='/try'` |
| Login + project with company "Chinedu Builders Ltd" | 200 → project page with company name |
| CSV BOQ preview (5 lines) | 200: "Nothing has been saved yet.", "Lines: 5", total NGN 3,168,000.00, 0 rows in `boq_lines` before confirm |
| Confirm BOQ | 5 rows; dashboard totals 3,168,000.00 / 0.00 / 3,168,000.00 |
| Request 5 (`case01.m4a`, after 30 s Pinecone wait) | `MORE_OF_ITEM`, socket outlet, 2 extra, line 1, **3,700,000 kobo (NGN 37,000.00)**, sendable, draft; `search_engine=pinecone`, no fallback |
| Builder review card | plain-words summary, transcript textarea, "Save and re-check", "Nothing is sent automatically.", "Use this line", transcript shown, reason "on top of BOQ line 1" |
| Edit transcript to "we no need sockets again, comot 5" | `UNSURE`, amount not priced, not sendable, reason "the note asks to remove, return or change work … in the transcript"; draft only, 0 links |
| 5001-character transcript edit | **400** "Transcript must be 5000 characters or fewer. Nothing was changed."; row unchanged |
| Restore transcript | `MORE_OF_ITEM`, 3,700,000 kobo, sendable, draft |
| Send → link 5, resend → link 6 | send page has `class='share'` `wa.me` link and link twice; resend page "New approval link created…", "The earlier link has been cancelled and no longer works."; old link `expires_at` = resend time; old GET **410** "expired", old POST **410** "Nothing was changed."; request still sent |
| Client page (new link) | 200, brand `<h2>Chinedu Builders Ltd</h2>`, Company row, amount NGN 37,000.00, `name='client_name'` required, "Voice note (optional)" with `src='/approve/<link>/audio'`; raw transcript, "What was said", "Builder's note", "What this means" and the reason fragment "on top of BOQ line" all absent; GET never approves |
| Voice note audio route | `GET /approve/<link>/audio` 200, `audio/mp4`, 78,173 bytes, inline `voice-note…`; page still 200 after, link still unused |
| Approve without name | **400** "Please enter your name (1-100 characters)… Nothing was changed."; link still unused |
| Tampered link token | **404** "not valid" |
| Approve as "  Ada   Client " | 200 "Approval recorded", "Decided by: Ada Client.", "uploaded to Box", receipt links, no retry button; link row: `approved`, `client_name="Ada Client"`, used/decided `2026-12-29T01:04:47.004647+00:00` |
| Box evidence | `oga-said-8df053ed0526-request-5-approved.zip` (file id `2685164858346`), `evidence_status=uploaded` |
| Receipts after decision | `.txt` 200 `text/plain`, filename `oga-said-receipt-request-5-approved.txt`, company / "Decision: APPROVED" / "Decided at" / "Decided by: Ada Client" / "Amount: NGN 37,000.00", no transcript, no token; `.pdf` 200 `application/pdf` 1,470 bytes, `%PDF-1.4`…`%%EOF`, "(Chinedu Builders Ltd) Tj", "(Decision: APPROVED) Tj", "(Decided by: Ada Client) Tj", "(Amount: NGN 37,000.00) Tj", no token |
| Replay | GET and POST **410** "already been used"; 2 link rows, decision still approved by Ada Client |
| Builder card/dashboard after request 5 | card: "Decided by: Ada Client.", "Evidence: uploaded", Box file id, transcript + reason still shown to the builder; totals 3,168,000.00 + 37,000.00 = 3,205,000.00 |
| Request 6 (`case05.m4a`) | `MORE_OF_ITEM`, floor tiles 15 extra, line 3 Floor tiles 600x600, **24,750,000 kobo (NGN 247,500.00)**; `search_engine=pinecone`; pick lines shown [3, 2] |
| Action "do not add floor tiles" | `UNSURE`, not priced, reason "… in the action" |
| Transcript "we no need floor tiles again, comot 5" / "comot 5 floor tiles again" | `UNSURE`, not priced; reasons "… in the transcript" (matched "no need") and "… ('comot' in the transcript); treat it as a deduction — clarify the revised quantity with the builder" |
| Restore transcript | `MORE_OF_ITEM`, 24,750,000 kobo, sendable |
| Ambiguous item "tiles", 45 total box | `UNSURE` "item 'tiles' matches 2 BOQ lines (line 2, 3); ambiguous, ask which one"; pick line 99 **400** "Pick one of the closest BOQ lines shown for this request. Nothing was changed." |
| Pick line 3 "Floor tiles 600x600" | `MORE_OF_ITEM`, excess 5, **8,250,000 kobo (NGN 82,500.00)**, draft only, 0 links |
| Ledger: sockets "make it 10 total" | `IN_SCOPE`, line 1, billable 0, **amount 0**, "stated total 10 no is within the covered quantity 10 (BOQ 8 + approved extras 2) on line 1; no extra cost"; "Already covered by the contract quantity."; send **409** "Send refused", still draft, 0 links |
| Ledger: sockets "make it 12 total" | `MORE_OF_ITEM`, excess 2, **3,700,000 kobo (NGN 37,000.00)**, "stated total 12 no exceeds covered quantity 10 (BOQ 8 + approved extras 2) on line 1 by 2; excess priced at NGN 18,500.00 each"; send → link 7 (`01:04:50.293449+00:00`) |
| Client page 2 + approve | brand, billable "2 no", amount NGN 37,000.00, reason words "covered quantity"/"BOQ 8" absent; approve as "Ada Client" → 200, decided `01:04:50.304811+00:00`; Box zip `oga-said-8df053ed0526-request-6-approved.zip` (file id `2685164968446`) |
| Dashboard final | **Original BOQ 3,168,000.00 + Approved Extras 74,000.00 = New Contract Sum 3,242,000.00**; card 2 "Decided by: Ada Client.", "Evidence: uploaded", no retry button |
| Public `/try` POST (`case05.m4a`) | 200 "Demo result — nothing was saved and nothing was sent"; decision `MORE_OF_ITEM`; matched line 2: Floor tiles 600x600; **NGN 270,000.00**; keyword top-3 card; no `oga_session` cookie; DB row counts unchanged (`projects` 6, `requests` 6, `boq_lines` 42, `approval_links` 7 — includes earlier phases' projects); `data/try/` empty |

Script summary lines: `E2E_SUBMISSION_CHECKS total=60 passed=60 failed=0`,
`E2E_SUBMISSION_EXIT=0`.

### 2.14 Deploy of the financial-correctness + judge-demo build + restart — 2026-12-29 02:32:39 UTC, Live (deploy only)

Changed files were sent to `/home/sprite/oga-said` with a tar stream over
`sprite exec --stdin` (`EXTRACT_OK`; `__pycache__` cleared): `app.py`,
`boq_search.py`, `box_check.py`, `evidence.py`, `gateway.py`, `rules.py`,
`store.py`, `static/sample-voice.wav`, `tests/test_boq_search.py`,
`tests/test_core_web.py`, `tests/test_feedback_web.py`,
`tests/test_phase3.py`, `tests/test_pinecone_search.py`,
`tests/test_submission_fixes.py`, `volume_test.py`, `.gitignore`. After the
live sample-clip finding in §2.15 a second tar stream replaced `app.py`
(`/try` copy sentence), `static/sample-voice.wav` (new synthetic clip) and
`tests/test_phase3.py`. No live API call was made for the deploys or the
Sprite tests. `/static/sample-voice.wav` is not a public route (only
`/static/recorder.js` is served); the sample is read server-side by the
`/try` sample button.

SHA-256 parity local == Sprite (all 21 files re-checked after the final
deploy):

| file | SHA-256 |
| - | - |
| `app.py` | `3d745e042369662e16770b00284a681e086c7395b1bd6544f47dd5fbf108f1b1` |
| `rules.py` | `a6c5a9b0915dd936cd7cf5d22a35660478d8b7a0d694d546173da171ae833712` |
| `compare.py` | `d0d29739e154be66000a879245824e78e8eb9d249d29e3b1eee4cbde7d4575cd` |
| `store.py` | `d0aacf3ae1d4b2bedeb74c84772fd6fdf9ce516860286b8a48a3cc4d06a9ad15` |
| `receipt.py` | `a733cacac80d4bf7257c09dbd07488ed78cea9dd1c5eaa11217a562d9c09e4d9` |
| `evidence.py` | `f654bcf61fe30b2e3944640cc5925b6c6b3c96e7bc5c3f07d0c9879256bbaab7` |
| `gateway.py` | `56bc8ff895b0302bf4528bb7880897390336e8776a260d28430bbb484cf3ceaf` |
| `boq_search.py` | `2e067b6d738f8c944f8d01b2513eff97bd6c5a324371c0223b6502da8df2c7c9` |
| `box_check.py` | `cd3181bb15d77b536a26dfb1634a2049560f36d07ac60abf4fbd9510cbf811c5` |
| `keyword_search.py` | `ea32a7151bbc0aa245c10ef5c87aa70e108ca3bd09baa62bce2364547fb8df09` |
| `money.py` | `7ff15b42b73a31c0af0f424cdc059a8df5c699cdf026b2e4c4e4dde9370028df` |
| `boq.py` | `8c8bad3c05b02f707f395ee75b2523dbce3b679a94500fdd81ed4b5487c61528` |
| `static/recorder.js` | `182c6405c3d28c4539738069fabc9ab97a56138e9304bea2158d1e7643cfbb07` |
| `static/sample-voice.wav` | `fa39ed790d578708746f85628e7eb1203fff82a960060be23719c122fe9d45a0` |
| `tests/test_phase3.py` | `49516141afebc383e27862ee980142183d834ef9d8f2c9aa5a488d01484a803e` |
| `tests/test_submission_fixes.py` | `c9505949587516c97a7722eda4866a86ba43cb887968deca838d6836c218ee87` |
| `tests/test_core_web.py` | `c5e760e9547e03c6e9eb4d069b49ca6b9014912b7219d759a31efb244e72c538` |
| `tests/test_feedback_web.py` | `e2453c8d42f0fbc513858c523f5b91a6619a9d772bde18ac7d7bc301a85ad6c2` |
| `tests/test_pinecone_search.py` | `3c0565546f9fa1fe8a12bc3afb1bf482acf593905eda2169459044b989a3f60b` |
| `tests/test_boq_search.py` | `29b23867b4309e65c9311ee7b756fb76fddcafb46a5ed2b7670f2b7b563ab57d` |
| `volume_test.py` | `75b2c431dc610618b47242e1ac87611b9007c4bd6ad872f4f8acf3040d752842` |

| step | result |
| - | - |
| Sprite offline suite `.venv/bin/python -m unittest discover -s tests` (first deploy, before the sample-clip fix) | **Ran 305 tests in 28.309s … OK**, exit **0** |
| Sprite offline suite (final code incl. sample-clip fix) | **Ran 305 tests in 27.814s … OK**, exit **0** |
| `sudo systemctl restart oga-said.service` | active; `ActiveEnterTimestamp=Tue 2026-12-29 02:32:39 UTC`, `MainPID=3427`, `NRestarts=0` |
| Local login / local `/try` on the Sprite | HTTP **200** / **200** |
| External login / external `/try` / external `/static/recorder.js` | HTTP **200** / **200** / **200** |

### 2.15 Live E2E #5 — financial-correctness + judge-demo build — 2026-12-29 02:25–02:34 UTC, Live (Deepgram + Gemini + Pinecone + Box)

Script: `runs/e2e_submission.py` (git-ignored; reads the passcode from
`OGASAID_PASSCODE`; scrubs passcode, approval tokens, gateway URLs, folder
settings and `conn_` ids from its output; SHA-256
`e03de97893e9ace98b2b40a51ff644d3e04692c6acf1b23c822e996b11907ca4`).
83 checks. Five live voice calls (`case01.m4a` → request 1 of the project,
`case05.m4a` → request 2, `case01.m4a` again → request 3 for the
pending-total/stale-price proof, `case05.m4a` once on `/try` upload, and the
built-in sample clip on `/try`) and two Box uploads; every CSRF, edit, pick,
ledger, resend, receipt and replay step runs through the app's own routes
with no extra API calls. Before the live runs the same script was dry-run
against the local stub server (`runs/_stub_server_e2e.py`, fake
voice/evidence, keyword search) and passed 83/83.

**Attempt 1 (48/49 checks, exit 1 — transient gateway error).** Project
`b8f9d907a3f2` (created `2026-12-29T02:25:30Z`): all checks up to request 7's
approval and Box upload passed (Box zip
`oga-said-b8f9d907a3f2-request-7-approved.zip`, file id `2685287540680`);
the second voice upload returned **502** (`BLOCKER: voice upload 2 failed`)
and no request row was created (the project has only request 7). No product
change was needed. Sanitized output kept in
`runs/e2e_submission_p3_attempt1.log`.

**Attempt 2 (82/83 checks, exit 1 — real finding in the built-in sample
clip).** Project `c213079dc420` (created `2026-12-29T02:26:26Z`; requests 8,
9, 10 created `02:26:58`–`02:27:05Z`): only `try_sample_result` failed. Live
Deepgram transcribed the old built-in clip ("We need fifteen boxes of floor
tiles for the living room.") as "We need 15 boxes of floor tiles for the
living room." and Gemini returned quantity type "Not clear", so the `/try`
result page said "The note is not clear enough to price safely …", "Amount
not priced", and showed no client-card or receipt preview. The same result
was reproduced with a direct POST of the sample button. **Fix:** replaced
`static/sample-voice.wav` with a synthetic clip saying "Client wants fifteen
extra boxes of floor tiles for the living room." (same Windows SAPI TTS voice
and rate; `tools/make_audio.ps1` now regenerates it), updated the `/try`
sample sentence and the test fixtures, and made the E2E check look for
"extra boxes of floor tiles for the living room". No decision rule was
changed. Sanitized output kept in
`runs/e2e_submission_p3_attempt2.log`.

**Attempt 3 (clean rerun, 83/83 checks PASS, exit 0).** Project
`7e6ef9e955c0` (created `2026-12-29T02:32:57Z`, company "Chinedu Builders
Ltd"); request 11 created `02:33:28Z`, request 12 `02:33:30Z`, request 13
`02:33:34Z`.

| check group | live result |
| - | - |
| Public Try page + login link (no login) | `GET /try` 200: "No passcode needed", sample BOQ, limits, `name='sample' value='1'` "Use the sample voice note" "made-up synthetic clip", "fifteen extra boxes of floor tiles"; login page links `/try` |
| CSRF | login sets the `oga_csrf` cookie; builder page carries `name='csrf_token'`; POST `/builder/projects` and multipart BOQ upload without the token → **403** "Security check failed" "Nothing was changed", project count unchanged |
| CSV BOQ preview + confirm | preview 200, 0 rows before confirm; confirm → 5 lines; totals 3,168,000.00 / 0.00 / 3,168,000.00 |
| Request 11 (`case01.m4a`, after 30 s Pinecone wait) | `MORE_OF_ITEM`, socket outlet, 2 additional, line 1, **3,700,000 kobo (NGN 37,000.00)**, `search_engine=pinecone`, no fallback; review card has hidden CSRF token, "Let the client hear the voice note (optional)", "Voice note sharing is off by default.", "The written transcript is never shown to the client." |
| Edits on request 11 | transcript "we no need sockets again, comot 5" → `UNSURE`, unpriced, not sendable, 0 links; 5001-char transcript → **400** "5000 characters or fewer … Nothing was changed."; action "We go use five bags less" → `UNSURE`, amount not priced, sendable 0, reason "remove, return or change work … in the action"; restore transcript → `MORE_OF_ITEM`, 3,700,000 kobo |
| Send 1 (default off) → resend | sent page: "The voice note is not shared with the client.", `wa.me` share link; card: "Voice note sharing: off"; resend: old link **410** on GET and POST, both link rows `audio_share=0`, request still sent |
| Client page 1 (audio off) | brand `<h2>Chinedu Builders Ltd</h2>`, amount NGN 37,000.00, name required, transcript/reason absent, **no** "Voice note" text, no `/audio` link; `GET /approve/<link>/audio` → **404**; GET page and audio never approved |
| Approve 1 without name / bad token | **400** name required; tampered token **404** |
| Approve 1 as "Ada Client" | 200; link approved by Ada Client; receipts `.txt` 200 and `.pdf` 200 (1,471 bytes); Box zip `oga-said-7e6ef9e955c0-request-11-approved.zip` (file id `2685298603124`); replay GET/POST **410**; edit after approval **409**, resend after approval **409**; decided card "Voice note sharing: off."; dashboard 3,168,000.00 + 37,000.00 = 3,205,000.00 |
| Request 12 (`case05.m4a`) | `MORE_OF_ITEM`, floor tiles 15 extra, line 3 Floor tiles 600x600, **24,750,000 kobo (NGN 247,500.00)**, `search_engine=pinecone`, top-3 lines shown [3, 2] |
| Edits on request 12 | action "do not add floor tiles" → `UNSURE`; transcript "comot 5 floor tiles again" → `UNSURE` reason "the note asks to remove, return or change work ('comot' in the transcript); treat it as a deduction — clarify the revised quantity with the builder"; restore → `MORE_OF_ITEM`; item "tiles" 45 total → `UNSURE` "item 'tiles' matches 2 BOQ lines (line 2, 3); ambiguous, ask which one"; pick line 99 → **400**; pick line 3 → excess 5, **8,250,000 kobo (NGN 82,500.00)**, draft |
| Cumulative ledger | sockets "make it 10 total" → `IN_SCOPE`, amount 0, "stated total 10 no is within the covered quantity 10 (BOQ 8 + approved extras 2) on line 1; no extra cost", not sendable; "12 total" → `MORE_OF_ITEM`, excess 2, **3,700,000 kobo (NGN 37,000.00)** |
| Send 2 with audio sharing on | sent page: "The client can play the voice note on this link."; card "Voice note sharing: on" |
| Request 13 (`case01.m4a`) pending-total refusal | edited to "12 total" → `MORE_OF_ITEM`, excess 2, 3,700,000 kobo, draft; send while request 12 waits → **409** "Send refused" "request #12 is already waiting for the client's decision on BOQ line 1; only one total-quantity request per BOQ line can be waiting at a time", request 13 stays draft |
| Client page 2 (audio on) + audio route | brand, "Voice note (optional)" with `src='/approve/<link>/audio'`, "The written transcript is not shown."; `GET …/audio` → **200** `audio/mp4` 91,998 bytes; GET never approved |
| Approve 2 as "Ada Client" | 200; Box zip `oga-said-7e6ef9e955c0-request-12-approved.zip` (file id `2685301125034`) |
| Stale send of request 13 after approval 2 | **409** "Price changed" "was NGN 37,000.00, now NGN 0.00" "The draft now says: IN_SCOPE (amount NGN 0.00)" "Nothing was sent"; row refreshed: draft `IN_SCOPE`, amount 0, sendable 0, reason "stated total 12 no is within the covered quantity 12 (BOQ 8 + approved extras 4) on line 1; no extra cost", 0 links, evidence none; card not sendable |
| Dashboard final / decided card 2 | **Original BOQ 3,168,000.00 + Approved Extras 74,000.00 = New Contract Sum 3,242,000.00**; request 12 card "Decided by: Ada Client.", "Evidence: uploaded", "Voice note sharing: on." |
| Public `/try` upload (`case05.m4a`) | 200 "Demo result — nothing was saved and nothing was sent"; plain words, NGN 270,000.00, client-card + receipt previews, no internal codes, no `oga_session`/`oga_csrf` cookie |
| Public `/try` sample button (new clip) | 200 "Demo result"; transcript contains "extra boxes of floor tiles for the living room"; `MORE_OF_ITEM` in plain words ("Extra work on an item already in the contract", "Extra (on top of the contract)"); line 2 Floor tiles 600x600; **NGN 270,000.00**; no internal codes; "What the client would see (preview only — sample data)" `<h2>Sample Builders Ltd (demo)</h2>`; "Sample receipt if the client approved (preview only — made-up data)" "Decided by: Sample Client (made-up)" "Amount: NGN 270,000.00"; no `oga_session`/`oga_csrf` cookie |
| Nothing saved by `/try` | DB row counts equal before and after both `/try` POSTs (`projects` 9, `requests` 13, `boq_lines` 57, `approval_links` 15); `data/try/` empty |

Script summary lines: `E2E_SUBMISSION_CHECKS total=83 passed=83 failed=0`,
`E2E_SUBMISSION_EXIT=0`. Sanitized output: `runs/e2e_submission_p3.log`.

DB facts for project `7e6ef9e955c0` after the run: request 11 `approved`,
`MORE_OF_ITEM`, 3,700,000 kobo, `audio_share=0`, evidence `uploaded`, file id
`2685298603124`; request 12 `approved`, `MORE_OF_ITEM`, 3,700,000 kobo,
`audio_share=1`, evidence `uploaded`, file id `2685301125034`; request 13
`draft`, `IN_SCOPE`, 0 kobo, no links, evidence `none`. Links: request 11 has
the resend-cancelled unused link (`expires_at` `2026-12-29T02:33:28Z`) and
the used link (`approved`, "Ada Client", decided `2026-12-29T02:33:28Z`,
expires `2027-01-01T02:33:28Z`); request 12 has one used link (`approved`,
"Ada Client", decided `2026-12-29T02:33:34Z`, expires `2027-01-01T02:33:30Z`).

### 2.16 Confusing-BOQ benchmark — Pinecone vs keyword, project-scoped — 2026-12-29 03:08:06 UTC, Live (Pinecone only)

Goal: try to break the ceiling of §2.5 with a BOQ full of near-duplicates.
Only the live Pinecone connector was called; Deepgram and Gemini were **not**
called — the 10 transcripts and extractions are the saved real-voice kill-test
output (`runs/killtest_20261227T001607Z.json`, same as §2.5). Both benchmark
files are **made-up** test data (hand-written, not a real builder's BOQ):

- `tests/boq-confusing.csv` — 20 lines, every description unique, in sibling
  pairs/triples: floor tiles 600x600 porcelain / 300x300 ceramic / wall
  300x600 (lines 1–3), tile adhesive / grout (4–5), six inch / nine inch
  sandcrete blocks (6–7) + mortar (8), cement 50kg / white cement 25kg (9–10),
  13A double / single socket outlet point (11–12), PVC pipe 20mm / 110mm
  (13–14), sharp / plaster sand (15–16), emulsion / gloss paint (17–18),
  longspan / stone coated roofing sheets (19–20).
- `tests/boq-confusing-targets.csv` — hand-labelled target lines per case and
  the intended **primary** line (e.g. case01 "sockets" → targets 11;12,
  primary 11; case04 "pvc pipe" → targets 13;14, primary 14; case10 empty
  control → no targets).
- Command on the Sprite (service env sourced for `PINECONE_GW` only):
  `.venv/bin/python pinecone_compare.py --boq tests/boq-confusing.csv
  --cases-json runs/killtest_20261227T001607Z.json --targets-csv
  tests/boq-confusing-targets.csv --project-id bench-confusing-20261229
  --out-dir runs`. Scope line: `scope: project bench-confusing-20261229`.
  Documents are `_id = "bench-confusing-20261229:<line_no>"` with
  `project_id` metadata; upsert `upserted_count: 20`; readiness check and
  every search carry the `project_id` filter, so rows from other projects on
  the shared index cannot appear: `searchable: 20/20 after 0.1s`.
- Attempt 1 (03:07:47 UTC): **`GATEWAY ERROR: POST gateway request failed:
  timed out after 10.0s`**, `saved no report`, exit **3** — the 20-document
  upsert exceeded the client's 10 s timeout (no code change; the retry
  succeeded on the same code). Log: `runs/bench_confusing.log`.
- Attempt 2 (03:08:06 UTC): **exit 0**. Log: `runs/bench_confusing_attempt2.log`.

| file | target lines (primary) | keyword top-3 | Pinecone top-3 | keyword | Pinecone | primary at top-1 (kw / pc) |
| - | - | - | - | - | - | - |
| case01.m4a | 11,12 (11) | 11:1 12:1 | 12:1.568 11:1.568 | HIT@1 | HIT@1 | yes / no |
| case02.m4a | 6,7 (6) | 6:2 7:2 8:1 | 7:3.410 6:3.410 8:1.877 | HIT@1 | HIT@1 | yes / no |
| case03.m4a | 15 (15) | 15:2 16:2 | 16:12.200 15:6.307 | HIT@1 | **HIT@3** | yes / no |
| case04.m4a | 13,14 (14) | 13:2 14:2 | 13:7.930 14:7.930 | HIT@1 | HIT@1 | no / no |
| case05.m4a | 1,2 (1) | 1:2 2:2 3:1 | 1:2.972 2:2.972 3:1.225 | HIT@1 | HIT@1 | yes / yes |
| case06.m4a | 17,18 (17) | 17:1 18:1 | 18:3.034 17:3.034 | HIT@1 | HIT@1 | yes / no |
| case07.m4a | 11,12 (11) | 11:1 12:1 | 12:1.568 11:1.568 | HIT@1 | HIT@1 | yes / no |
| case08.m4a | 9,10 (9) | 9:2 10:2 4:1 | 9:7.675 10:6.800 5:5.054 | HIT@1 | HIT@1 | yes / yes |
| case09.m4a | 19,20 (19) | 19:2 20:2 | 20:7.026 19:6.307 | HIT@1 | HIT@1 | yes / no |
| case10.m4a | — | — | — | empty | empty | — (empty control, both returned nothing) |

Saved summary (verbatim from `runs/pinecone_compare_20261229T030806Z.json`):
`cases_total: 10, cases_with_target: 9, cases_without_target: 1,
keyword_hit_at_1: 9, keyword_hit_at_3: 9, pinecone_hit_at_1: 8,
pinecone_hit_at_3: 9, top1_agree: 4, top3_set_agree: 9`; primary:
`cases_with_primary: 9, keyword_primary_at_1: 8, pinecone_primary_at_1: 2`.
Script summary lines: `keyword  hit@1: 9/9  hit@3: 9/9`, `pinecone hit@1: 8/9
hit@3: 9/9`, `top-1 agree: 4/10  top-3 set agree: 9/10`, `primary line at
top-1 (near-duplicate BOQ only): keyword 8/9  pinecone 2/9`.

How to read these numbers honestly:

- **Keyword did better than Pinecone on this benchmark** — 9/9 hit@1 vs 8/9,
  and 8/9 vs 2/9 on the hand-picked primary line. Keyword's hit@1 is partly a
  tie-break artefact: it scores by shared-token count and breaks ties by the
  lower line number, and every two-target case except case04 has its primary
  line as the lower line number (case04's primary, 14, did lose to 13).
  Pinecone's exact score ties (cases 01, 02, 04, 05, 06, 07) do not follow
  line order — the higher line number came first in 4 of the 6 — so its
  top-1 landed on the hand-picked primary only where the scores were not
  tied or happened to favour it (cases 05 and 08).
- **Pinecone's one hit@1 miss is real**: for case03 ("We need two tip of sharp
  sand for plaster.") the query text includes the location "plaster", and BM25
  ranked `16 Plaster sand` (12.200) far above `15 Sharp sand` (6.307); the
  target was still second, so hit@3 is 9/9. Both lines are in the top 2 and
  the builder picks on the card — the search engine only ever suggests.
- **Both engines are at hit@3 9/9**, so top-3 suggestions (what the app
  actually shows) worked for every target case with both engines. The
  benchmark is 10 cases on made-up BOQs; it is not a general claim about
  keyword vs Pinecone, and it is **not evidence that Pinecone is better**.
- Artifacts: `runs/pinecone_compare_20261229T030806Z.csv/.json`,
  `runs/bench_confusing_attempt2.log`, `runs/bench_confusing.log` (hashes in
  §6).

### 2.17 Phase 4 deploy, restart and live check — 2026-12-29 03:06–03:10 UTC, Live (deploy + read-only GETs)

- Deploy: 10 files tarred over `sprite exec --stdin` into `/home/sprite/oga-said`
  (`app.py`, `store.py`, `pinecone_compare.py`, `tests/test_phase4.py`,
  `tests/boq-confusing.csv`, `tests/boq-confusing-targets.csv`,
  `.github/workflows/tests.yml`, `AGENTS.md`, `README.md`,
  `docs/repo-metadata.md`); SHA-256 parity local = Sprite for all 10 (list in
  §3.9); `__pycache__` removed; `runs/` and the SQLite DB untouched.
- Sprite offline suite on Python 3.14.8: **332/332 OK** in 34.065 s, exit 0
  (`runs/sprite_tests_phase4.log`).
- Restart: `sudo systemctl restart oga-said.service` →
  `ActiveState=active`, `SubState=running`, `MainPID=3892`, `NRestarts=0`,
  `ActiveEnterTimestamp=Tue 2026-12-29 03:07:10 UTC`; startup log
  `Application startup complete` / `Uvicorn running` (URL masked).
- External HTTP checks from this machine: `/builder/login` **200**
  (`<title>Builder login</title>`), `/try` **200** (has "Upload" and "sample
  voice note"), `/static/recorder.js` **200**, `/builder` **303** →
  `/builder/login`, `/builder/evidence` **303** → `/builder/login`.
- Authenticated read-only live check on the Sprite (`runs/live_check_phase4.py`
  piped to the Sprite; logs in with `OGASAID_PASSCODE` from the service env,
  prints only status codes, markers and counts — no passcode, cookie, token or
  gateway URL): **16/16 checks PASS**, exit 0
  (`runs/live_check_phase4.log`, 03:09:57 UTC):
  - `/builder` 200 with "pending approvals: 0" for all 9 projects (every sent
    request on the live DB has already been approved or rejected, so 0 pending
    is correct; the pending-list rendering with waiting and expired rows is
    covered by the offline web tests in §3.9).
  - `/builder/projects/7e6ef9e955c0` 200: `<h3>Pending approvals</h3>` section
    present with the empty state "no sent request is waiting for a client
    decision"; link `/builder/evidence?project=7e6ef9e955c0` present.
  - `/builder/evidence` 200: **11 evidence record(s) found** across all
    projects; `?project=7e6ef9e955c0` → **2**; with `&client=Ada` → **2**;
    row shows `Uploaded to Box: oga-said-7e6ef9e955c0-request-…`; date filter
    `2026-12-29..2026-12-29` → **2**.
  - Bad filters: `?date_from=bad` → **400** with the "YYYY-MM-DD" message;
    `?project=nope` → **404**; anonymous `/builder/evidence` → **303** to
    `/builder/login` with no evidence text in the body.
  - First pass of the check script was **15/16**: its own assertion expected
    a "N pending approval" summary line on the project page, but that project
    has 0 pending so the page correctly shows the empty state. The assertion
    was fixed (accept either the summary line or the empty state) and the
    rerun gave 16/16; no app code changed.

---

### 2.18 Confusing-BOQ benchmark #3 — 50 phrases, 50-line BOQ, project-scoped — 2026-12-29 03:51:16 UTC, Live (Pinecone only)

Goal: repeat benchmark #2 at a larger scale with 50 **made-up** phrases and a
50-line **made-up** BOQ built from near-duplicate siblings (six cement lines,
six sand lines across trip/tonne, seven block lines, six tile lines, six
paint/primer lines, four roofing-sheet lines, three cable lines, eight pipe
lines, three socket lines). Only the live Pinecone connector was called;
Deepgram and Gemini were **not** called — the transcripts are hand-written
text phrases (not voice recordings) and the extractions are hand-written in
the fixed 7-key shape the app stores (label in the JSON itself: `"made_up":
true`). No empty control case: all 50 phrases name a material.

- `tests/boq-phrases-50.csv` — 50 lines, every description unique:
  cement 50kg/25kg/white 25kg/rapid hardening 50kg/portland 50kg/portland 25kg
  (1–6); sharp/plaster/river/filling sand per trip (7–10) and sharp/plaster
  sand per tonne (11–12); 6/9/4 inch sandcrete, 6/9 inch solid, 6/9 inch hollow
  blocks (13–19); floor tiles 600x600 porcelain/ceramic, 300x300, wall tiles
  300x600/250x400, floor tiles 800x800 (20–25); tile adhesive 20kg, tile grout
  5kg (26–27); emulsion paint white/cream, gloss paint white/black, wall
  primer, satin paint white (28–33); longspan 0.55mm/0.45mm, stone coated,
  aluminium 0.55mm roofing sheets (34–37); 2.5mm/4mm/6mm cable (38–40); PVC
  pipe 20/25/32/110mm, PPR pipe 20/25mm (41–46); 13A double/single/switched
  double socket outlet point (47–49); roofing nails (50).
- `tests/boq-phrases-50-cases.json` — 50 phrases `phrase01`..`phrase50`
  (Pidgin and plain English, e.g. "Abeg add 20 bags of white cement 25kg.",
  "Oga say make we add 8 bags of portland cement 25kg.", "We need 6 more
  lengths of 20mm PVC pipe.") with the extraction the app would use.
- `tests/boq-phrases-50-targets.csv` — hand-labelled `target_lines` (every
  line a builder would accept for that phrase, e.g. phrase01 "cement 50kg" →
  `1;4;5`, phrase13 "6 inch blocks" → `13;16;18`, phrase48 "20mm pipe" →
  `41;45`) and a **primary** line (the intended default, e.g. 1, 13, 41).
- Command on the Sprite (service env sourced for `PINECONE_GW` only):
  `.venv/bin/python pinecone_compare.py --boq tests/boq-phrases-50.csv
  --cases-json tests/boq-phrases-50-cases.json --targets-csv
  tests/boq-phrases-50-targets.csv --project-id bench-phrases-50-20261229
  --out-dir runs`. Scope line: `scope: project bench-phrases-50-20261229`.
  Documents are `_id = "bench-phrases-50-20261229:<line_no>"` with
  `project_id` metadata; upsert `upserted documents: 50`; readiness check and
  every search carry the `project_id` filter, so rows from the other
  benchmark projects on the shared index (`bench-confusing-20261229`, legacy
  demo documents) cannot appear: `searchable: 50/50 after 0.1s`. Exit **0**
  on the first attempt; log `runs/phrases50_phase5.log` (contains no gateway
  URL).

Exact per-case results (from `runs/pinecone_compare_20261229T035116Z.json`,
rendered by the same tool as the script table; keyword scores are shared-token
counts, Pinecone scores are BM25):

| file | phrase (made-up) | target lines (primary) | keyword top-3 | Pinecone top-3 | keyword | Pinecone | primary at top-1 (kw / pc) |
| - | - | - | - | - | - | - | - |
| phrase01 | We need 10 more bags of cement 50kg. | 1,4,5 (1) | 1:3 4:3 5:3 | 1:9.293 5:8.263 4:7.439 | HIT@1 | HIT@1 | yes / yes |
| phrase02 | Abeg add 20 bags of white cement 25kg. | 3 (3) | 3:4 2:3 6:3 | 3:13.093 2:11.458 6:10.189 | HIT@1 | HIT@1 | yes / yes |
| phrase03 | Make we add 15 bags of rapid hardening cement 50kg. | 4 (4) | 4:5 1:3 5:3 | 4:14.873 1:9.293 5:8.263 | HIT@1 | HIT@1 | yes / yes |
| phrase04 | Add 12 bags of portland cement 50kg. | 5 (5) | 5:4 1:3 4:3 | 5:11.911 1:9.293 6:7.649 | HIT@1 | HIT@1 | yes / yes |
| phrase05 | Oga say make we add 8 bags of portland cement 25kg. | 6 (6) | 6:4 2:3 3:3 | 6:13.836 2:11.458 3:10.189 | HIT@1 | HIT@1 | yes / yes |
| phrase06 | We need 25 bags of cement 25kg. | 2,6 (2) | 2:3 3:3 6:3 | 2:11.458 3:10.189 6:10.189 | HIT@1 | HIT@1 | yes / yes |
| phrase07 | We go use 4 more trips of sharp sand. | 7,11 (7) | 7:3 8:2 9:2 | 7:10.261 9:7.513 8:7.513 | HIT@1 | HIT@1 | yes / yes |
| phrase08 | Add 6 trips of plaster sand. | 8,12 (8) | 8:3 7:2 9:2 | 8:10.844 12:7.750 7:7.513 | HIT@1 | HIT@1 | yes / yes |
| phrase09 | Need 5 trips of river sand. | 9 (9) | 9:3 7:2 8:2 | 9:11.642 8:7.513 7:7.513 | HIT@1 | HIT@1 | yes / yes |
| phrase10 | Add 10 trips of filling sand. | 10 (10) | 10:3 7:2 8:2 | 10:11.642 8:7.513 7:7.513 | HIT@1 | HIT@1 | yes / yes |
| phrase11 | Make we add 3 tonnes of sharp sand. | 7,11 (11) | 11:3 7:2 12:2 | 11:10.815 12:8.067 7:7.167 | HIT@1 | HIT@1 | yes / yes |
| phrase12 | We need 4 tonnes of plaster sand. | 8,12 (12) | 12:3 8:2 11:2 | 12:11.398 11:8.067 8:7.750 | HIT@1 | HIT@1 | yes / yes |
| phrase13 | We need 200 more pieces of 6 inch blocks. | 13,16,18 (13) | 13:3 16:3 18:3 | 13:8.668 16:8.668 18:8.668 | HIT@1 | HIT@1 | yes / yes |
| phrase14 | Add 300 pieces of 9 inch blocks. | 14,17,19 (14) | 14:3 17:3 19:3 | 14:8.668 17:8.668 19:8.668 | HIT@1 | HIT@1 | yes / yes |
| phrase15 | We need 150 pieces of 4 inch sandcrete blocks. | 15 (15) | 15:4 13:3 14:3 | 15:11.525 14:7.396 13:7.396 | HIT@1 | HIT@1 | yes / yes |
| phrase16 | Add 100 pieces of 6 inch solid blocks. | 16 (16) | 16:4 13:3 17:3 | 16:12.316 17:8.985 18:8.668 | HIT@1 | HIT@1 | yes / yes |
| phrase17 | Need 80 pieces of 9 inch solid blocks. | 17 (17) | 17:4 14:3 16:3 | 17:12.316 16:8.985 19:8.668 | HIT@1 | HIT@1 | yes / yes |
| phrase18 | Add 120 pieces of 6 inch hollow blocks. | 18 (18) | 18:4 13:3 16:3 | 18:12.316 19:8.985 13:8.668 | HIT@1 | HIT@1 | yes / yes |
| phrase19 | Make we add 60 pieces of 9 inch hollow blocks. | 19 (19) | 19:4 14:3 17:3 | 19:12.316 18:8.985 14:8.668 | HIT@1 | HIT@1 | yes / yes |
| phrase20 | We need 15 more boxes of floor tiles 600x600 porcelain. | 20 (20) | 20:4 21:3 25:3 | 20:12.286 25:10.076 21:5.624 | HIT@1 | HIT@1 | yes / yes |
| phrase21 | Add 20 boxes of floor tiles 600x600 ceramic. | 21 (21) | 21:4 20:3 22:3 | 21:11.119 22:8.909 24:6.918 | HIT@1 | HIT@1 | yes / yes |
| phrase22 | Need 25 boxes of floor tiles 300x300. | 22 (22) | 22:3 20:2 21:2 | 22:8.640 25:3.415 21:3.415 | HIT@1 | HIT@1 | yes / yes |
| phrase23 | Add 30 boxes of wall tiles 300x600 ceramic. | 23 (23) | 23:4 24:3 21:2 | 23:12.955 24:9.308 21:6.918 | HIT@1 | HIT@1 | yes / yes |
| phrase24 | We need 10 boxes of wall tiles 250x400. | 24 (24) | 24:3 23:2 20:1 | 24:12.071 23:3.813 32:3.070 | HIT@1 | HIT@1 | yes / yes |
| phrase25 | Oga say make we add 12 boxes of floor tiles 800x800 porcelain. | 25 (25) | 25:4 20:3 21:2 | 25:14.205 20:10.076 21:3.415 | HIT@1 | HIT@1 | yes / yes |
| phrase26 | Add 10 bags of tile adhesive 20kg. | 26 (26) | 26:4 27:2 1:1 | 26:14.498 27:3.554 2:2.397 | HIT@1 | HIT@1 | yes / yes |
| phrase27 | We need 5 bags of tile grout 5kg. | 27 (27) | 27:4 26:2 1:1 | 27:14.498 26:3.554 2:2.397 | HIT@1 | HIT@1 | yes / yes |
| phrase28 | We need 4 more buckets of white emulsion paint. | 28 (28) | 28:3 29:2 30:2 | 28:11.519 33:8.430 30:8.430 | HIT@1 | HIT@1 | yes / yes |
| phrase29 | Add 3 buckets of cream emulsion paint. | 29 (29) | 29:3 28:2 30:1 | 29:12.896 28:8.253 30:5.163 | HIT@1 | HIT@1 | yes / yes |
| phrase30 | We need 2 buckets of white gloss paint. | 30 (30) | 30:3 28:2 31:2 | 30:12.175 31:8.909 33:8.430 | HIT@1 | HIT@1 | yes / yes |
| phrase31 | Add 2 buckets of black gloss paint. | 31 (31) | 31:3 30:2 28:1 | 31:13.552 30:8.909 29:5.163 | HIT@1 | HIT@1 | yes / yes |
| phrase32 | Need 3 buckets of wall primer. | 32 (32) | 32:2 23:1 24:1 | 32:13.679 23:2.390 24:2.390 | HIT@1 | HIT@1 | yes / yes |
| phrase33 | Add 2 buckets of white satin paint. | 33 (33) | 33:3 28:2 30:2 | 33:13.073 28:8.430 30:8.430 | HIT@1 | HIT@1 | yes / yes |
| phrase34 | We need 40 more square metres of longspan roofing sheets 0.55mm. | 34 (34) | 34:5 35:4 37:4 | 34:18.259 37:15.785 35:6.691 | HIT@1 | HIT@1 | yes / yes |
| phrase35 | Add 30 square metres of longspan roofing sheets 0.45mm. | 35 (35) | 35:5 34:4 37:3 | 35:19.696 34:6.691 36:4.685 | HIT@1 | HIT@1 | yes / yes |
| phrase36 | Need 10 square metres of stone coated roofing sheets. | 36 (36) | 36:4 34:2 35:2 | 36:14.371 37:6.369 34:6.369 | HIT@1 | HIT@1 | yes / yes |
| phrase37 | Add 20 square metres of aluminium roofing sheets 0.55mm. | 37 (37) | 37:5 34:4 35:3 | 37:19.503 34:15.785 36:4.685 | HIT@1 | HIT@1 | yes / yes |
| phrase38 | We need 5 more kg of roofing nails. | 50 (50) | 50:2 34:1 35:1 | 50:13.558 36:2.295 34:2.067 | HIT@1 | HIT@1 | yes / yes |
| phrase39 | We need 2 more rolls of 2.5mm cable. | 38 (38) | 38:3 39:1 40:1 | 38:21.422 39:8.558 40:8.558 | HIT@1 | HIT@1 | yes / yes |
| phrase40 | Add 1 roll of 4mm cable. | 39 (39) | 39:2 38:1 40:1 | 39:13.862 40:8.558 38:7.491 | HIT@1 | HIT@1 | yes / yes |
| phrase41 | Need 2 rolls of 6mm cable. | 40 (40) | 38:2 40:2 39:1 | 40:13.862 38:12.135 39:8.558 | HIT@3 | HIT@1 | no / yes |
| phrase42 | We need 6 more lengths of 20mm PVC pipe. | 41 (41) | 41:3 42:2 43:2 | 41:11.404 45:8.716 42:7.658 | HIT@1 | HIT@1 | yes / yes |
| phrase43 | Add 4 lengths of 25mm PVC pipe. | 42 (42) | 42:3 41:2 43:2 | 42:11.760 46:9.072 41:7.658 | HIT@1 | HIT@1 | yes / yes |
| phrase44 | Need 3 lengths of 32mm PVC pipe. | 43 (43) | 43:3 41:2 42:2 | 43:12.301 42:7.658 41:7.658 | HIT@1 | HIT@1 | yes / yes |
| phrase45 | Add 2 lengths of 110mm PVC pipe. | 44 (44) | 44:3 41:2 42:2 | 44:10.925 42:7.658 41:7.658 | HIT@1 | HIT@1 | yes / yes |
| phrase46 | Abeg add 8 lengths of 20mm PPR pipe. | 45 (45) | 45:3 41:2 46:2 | 45:12.818 46:9.072 41:8.716 | HIT@1 | HIT@1 | yes / yes |
| phrase47 | We need 5 lengths of 25mm PPR pipe. | 46 (46) | 46:3 42:2 45:2 | 46:13.175 45:9.072 42:9.072 | HIT@1 | HIT@1 | yes / yes |
| phrase48 | Make we add 10 lengths of 20mm pipe. | 41,45 (41) | 41:2 45:2 42:1 | 45:8.716 41:8.716 42:4.970 | HIT@1 | HIT@1 | yes / no |
| phrase49 | We need 2 more pieces of 13A double socket outlet. | 47,49 (47) | 47:4 49:4 48:3 | 47:9.403 49:8.550 48:7.413 | HIT@1 | HIT@1 | yes / yes |
| phrase50 | Add 2 pieces of 13A single socket outlet. | 48 (48) | 48:4 47:3 49:3 | 48:10.697 47:7.413 49:6.741 | HIT@1 | HIT@1 | yes / yes |

Saved summary (verbatim from `runs/pinecone_compare_20261229T035116Z.json`):
`cases_total: 50, cases_with_target: 50, cases_without_target: 0,
keyword_hit_at_1: 49, keyword_hit_at_3: 50, pinecone_hit_at_1: 50,
pinecone_hit_at_3: 50, top1_agree: 48, top3_set_agree: 30`; primary:
`cases_with_primary: 50, keyword_primary_at_1: 49, pinecone_primary_at_1: 49`.
Script summary lines: `keyword  hit@1: 49/50  hit@3: 50/50`, `pinecone hit@1:
50/50  hit@3: 50/50`, `top-1 agree: 48/50  top-3 set agree: 30/50`, `primary
line at top-1 (near-duplicate BOQ only): keyword 49/50  pinecone 49/50`.

How to read these numbers honestly:

- **Both engines put a target line in the top 3 for every phrase**: hit@3 is
  50/50 for keyword and 50/50 for Pinecone, so the top-3 list the builder
  picks from always contained an acceptable line.
- **At hit@1 Pinecone is one case ahead: 50/50 vs 49/50.** The single keyword
  miss is phrase41 ("Need 2 rolls of 6mm cable."): keyword scored `38 2.5mm
  cable` and `40 6mm cable` both at 2 (the spoken "2" matches the "2" in
  "2.5mm", "6" matches "6mm", "cable" matches both) and broke the tie by the
  lower line number, so line 38 came first and the target line 40 second —
  HIT@3. Pinecone scored line 40 (13.862) above line 38 (12.135) — HIT@1.
- **On the hand-picked primary line each engine is 49/50, on different
  cases.** Keyword lost phrase41 (above). Pinecone lost phrase48 ("Make we add
  10 lengths of 20mm pipe."): both `41 PVC pipe 20mm` (primary) and `45 PPR
  pipe 20mm` are targets and BM25 scored them identically (8.716); Pinecone
  listed 45 first, while keyword's 2:2 tie-break put 41 first. Every other
  primary line was first for both engines.
- **top-3 set agree is only 30/50** because keyword often fills its third slot
  with a score-1 tie (e.g. phrase24: keyword third is line 20, Pinecone third
  is line 32; phrase26: keyword third is line 1, Pinecone third is line 2) and
  the two engines order exact ties differently; top-1 agreed 48/50, the two
  disagreements being phrase41 and phrase48.
- **Verdict: mixed, and the difference is one case.** Benchmark #2 (10
  real-voice transcripts, 20 lines) favoured keyword at hit@1 (9/9 vs 8/9);
  benchmark #3 (50 made-up phrases, 50 lines) favours Pinecone by one case at
  hit@1 (50/50 vs 49/50) and ties at hit@3 and primary-at-top-1 (both 49/50).
  Across #2 and #3 both engines placed a target line in the top 3 on all
  59/59 target cases. These are small made-up benchmarks on made-up BOQs;
  they are **not evidence that Pinecone is better** (nor that keyword is).
  In the app the search only ever suggests three lines; the card shows them
  and the code rules price whichever line the builder picks.
- Artifacts: `runs/pinecone_compare_20261229T035116Z.csv/.json`,
  `runs/phrases50_phase5.log` (hashes in §6).

---

### 2.19 Deploy of the audit P0/P1 fix build + restart + external live check — 2026-12-29 22:34–22:52 UTC, Live (deploy + read-only GETs)

Code changed in this build (`app.py`, `store.py`, `rules.py`, `receipt.py`,
`tests/test_audit_fixes.py`, updated tests, `volume_test.py`,
`adversarial_test.py`, `README.md`, `.github/workflows/tests.yml`), so the
files were uploaded to Sprite `/home/sprite/oga-said` with tar-over-stdio and
SHA-256 parity was checked before restarting (the Sprite directory is not a
git checkout; the E2E script under `runs/` is git-ignored and uploaded the
same way):

| file | SHA-256 | local = Sprite |
| - | - | - |
| `app.py` | `3808b235340dedec408fdf27ff4cd7dc89f8488f19d8c909f3697308b161f55a` | yes |
| `store.py` | `194aa8596605408298eefeef41e7f0efc0e6e347a52ebb12533bcd6d0abc8512` | yes |
| `rules.py` | `2089a81e9c92eef9ab5789143aea8176eed72bdbd867463394e62732dbb0c63d` | yes |
| `receipt.py` | `b8cea9838e231e661199c7057a4942c52450e510eef38f038553453b2cb064ad` | yes |
| `gateway.py` (unchanged) | `56bc8ff895b0302bf4528bb7880897390336e8776a260d28430bbb484cf3ceaf` | yes |
| `pinecone_compare.py` (unchanged) | `f35315330d1e0a428b07686bb923c515160901a3b4a8f6881b3d9efb42a2e8e9` | yes |
| `volume_test.py` | `51d8e80a847f54796fd8c561abed6ab18a44450ef83421901169eb0d777afd37` | yes |
| `adversarial_test.py` | `86da18ad4b0918fd18357ec9061fb5c690e9c2e048daf5e758e20b68d10d28c3` | yes |
| `tests/test_audit_fixes.py` | `0e314cb12c5ecd9c4f1265380579c999907c4037a95d88a9bbdd363891f412a6` | yes |
| `.github/workflows/tests.yml` | `944ca79d2d5d7e31bf11aeafd119feb09c780012e405e581f57f7224de9aa2cd` | yes (uploaded after the first Sprite suite attempt, §3.15) |
| `runs/e2e_submission.py` (git-ignored) | `6bc0cba89c030091a2c3c018ec628d3c958d3fef5ec628f41aabbaca49ab2917` | yes |

Before deploy (read-only `systemctl show`): `ActiveState=active`,
`SubState=running`, `MainPID=30`, `NRestarts=0`, `ActiveEnterTimestamp=Tue
2026-12-29 10:45:40 UTC` — the Sprite host had restarted the unit since the
Phase 4/5 checks, so the pre-deploy PID differs from the one recorded in
§2.17/§3.13; the app files on the Sprite were still the Phase 4 copies and
were replaced by this deploy.

First restart after deploy: 2026-12-29 22:34:54 UTC → `ActiveState=active`,
`SubState=running`, `MainPID=830`, `NRestarts=0`; local `/builder/login` 200,
`/try` 200. A second restart at 22:43:33 UTC (`MainPID=919`, `NRestarts=0`,
`ActiveEnterTimestamp=Tue 2026-12-29 22:43:33 UTC`) cleared the in-memory
`/try` demo rate limiter before E2E attempt 4 (see §2.20); **that is the
final process** reported below and in the README.

External read-only check after the final restart (`runs/live_check_audit.log`,
2026-12-29T22:51:59Z, public URL only, GET only, no cookies, no secrets):
`GET /builder/login` → **200**, `GET /try` → **200**, `GET
/static/recorder.js` → **200**, `GET /builder` → **303** →
`/builder/login`, `GET /builder/evidence` → **303** → `/builder/login`,
`GET /receipt/not-a-real-token.txt` → **404**. The public `/try` page contains
"What this demo runs live:", "no Pinecone search", "no Box evidence upload",
"no real approval", "Pinecone-first BOQ search" and "single-use 72-hour client
approval links" (each 1 occurrence).

---

### 2.20 Live E2E #6 — audit P0/P1 fix build — 2026-12-29 22:43–22:51 UTC, Live (Deepgram + Gemini + Pinecone + Box)

Script `runs/e2e_submission.py` (git-ignored, sanitized output, run on the
Sprite against `http://127.0.0.1:8080` with the service env sourced; never
prints the passcode, CSRF/session tokens, approval tokens, gateway URLs or
folder settings). **Attempt 4 (final): 90/90 checks PASS, `E2E_SUBMISSION_EXIT=0`,
log `runs/e2e_audit_live.log` (mtime 2026-12-29 22:51:38 UTC).** Project
`ed823ee85cc1`, requests #21–#23, 5 live voice calls (`case01`, `case05`,
`case01` again via the duplicate override, `case05` on `/try`, the built-in
sample clip), 2 Box uploads.

- **Missing unit is never priced (live):** request #21 (`case01.m4a`) — live
  Gemini extracted `{"item": "socket outlet", "quantity": 2,
  "quantity_type": "additional", "unit": null, ...}` for the transcript
  "Okay, client say add two sockets for Paulo". The new rule returned
  `UNSURE` — reason "no unit was said but BOQ line 1 is priced per 'no'; the
  builder must confirm the unit before this can be priced (units are never
  auto-converted)", amount `None`, `sendable=0`, matched line 1; send → **409
  not sendable (UNSURE)**, no link. Editing the unit to blank stayed `UNSURE`
  and send again **409**; editing the unit to `tonnes` → `UNSURE unit
  mismatch`; confirming the unit as `pieces` → `MORE_OF_ITEM`, 2 extra
  sockets, **NGN 37,000.00**, `sendable=1`. (On the Phase 4 code the missing
  unit was assumed equal to the BOQ unit and priced silently — this build
  fixes exactly that.)
- Request #21 continued: transcript removal wording ("we no need sockets
  again, comot 5") → `UNSURE` (never priced, not sent); 5001-char edit → 400;
  action "We go use five bags less" → `UNSURE`; restore → NGN 37,000.00.
  Send with audio off, resend → old link **410** on GET and POST, both link
  rows `audio_share=0`. Client page: brand "Chinedu Builders Ltd",
  transcript/reason hidden, name required (POST without name → 400), no
  audio player (route **404**), GET never approves. Approve as "Ada Client" →
  page says **"Name supplied by link holder: Ada Client (typed on this page;
  not verified)."** and never "Decided by:"; `.txt` and `.pdf` receipts
  **200** (PDF **1,496 bytes**) containing "Name supplied by link holder: Ada
  Client" and not "Decided by:"; Box zip
  `oga-said-ed823ee85cc1-request-21-approved.zip` (file id
  `2686874910176`); replay **410**; edit/resend after approval refused.
- Request #22 (`case05.m4a`): live extraction `unit: box` → `MORE_OF_ITEM`,
  15 extra floor tiles, **NGN 247,500.00**; unit confirm edit keeps the
  price; removal wording / "comot 5 floor tiles again" → `UNSURE` ("comot" in
  the transcript); "tiles" 45 total → `UNSURE` (matches lines 2 and 3);
  pick "Floor tiles 600x600" → excess 5 = **NGN 82,500.00**; "make it 10
  total" → `IN_SCOPE` NGN 0.00, not sendable; "12 total" → excess 2 = NGN
  37,000.00. Send with audio sharing on; `/approve/<link>/audio` → **200**
  `audio/mp4` **91,998 bytes**; GET never approves; approve as "Ada Client"
  → Box zip `oga-said-ed823ee85cc1-request-22-approved.zip` (file id
  `2686876703222`).
- **Duplicate upload protection (live):** uploading `case01.m4a` again in
  the same project → **409 Duplicate voice note** page ("This voice note was
  already uploaded", "Nothing new was created: this voice note is already in
  this project as request #21", "Upload anyway as separate work"), row counts
  unchanged (no new row, no live call). The explicit override (one-use
  pending token) created request #23 from the same recording as separate
  work; edited to "12 total" → `MORE_OF_ITEM`, excess 2 = NGN 37,000.00. Its
  send while #22 was waiting → **409 Send refused** ("request #22 is already
  waiting for the client's decision on BOQ line 1; only one total-quantity
  request per BOQ line can be waiting at a time"). After #22 was approved
  (extras 2 → 4), sending #23 → **409 Price changed** ("was NGN 37,000.00,
  now NGN 0.00"), nothing sent, draft refreshed to `IN_SCOPE` ("within the
  covered quantity 12 (BOQ 8 + approved extras 4)"), kept as draft, no link,
  not sendable. Final dashboard: **Original BOQ 3,168,000.00 + Approved
  Extras 74,000.00 = New Contract Sum 3,242,000.00**.
- **Public `/try` transparency (live):** page carries "What this demo runs
  live: Deepgram transcription, Gemini extraction, keyword search over the
  sample BOQ, and the same code rules and previews as the builder app." and
  "What this demo does not do: no Pinecone search, no Box evidence upload, no
  real approval link and no real receipt — nothing is saved or sent." plus
  the builder-workflow note. `case05.m4a` upload → `MORE_OF_ITEM` **NGN
  270,000.00** with the result footer "Demo used: Deepgram + Gemini + keyword
  search + code rules + previews only. Not used here: Pinecone, Box, real
  approval links or receipts."; sample button → `MORE_OF_ITEM`, line 2 Floor
  tiles 600x600, **NGN 270,000.00**, previews "Name supplied by link holder:
  Sample Client (made-up)"; no cookies set; DB counts unchanged (projects 13,
  requests 23, boq_lines 77, approval_links 24) and `/try` temp dir empty.
- CSRF (unchanged): login sets `oga_csrf`; builder POST and multipart upload
  without the token → **403 Security check failed**, nothing changed. CSV
  BOQ preview (nothing saved) → confirm 5 lines, NGN 3,168,000.00; the
  project page voice form includes a hidden `idempotency_key`.

**Errata — attempts 1–3 of E2E #6 (no app code changed between attempts):**

| attempt | log | result | cause |
| - | - | - | - |
| 1 | `runs/e2e_audit_live_attempt1.log` | **15/16**, blocker `request1_more_of_item`; request #14 `UNSURE` | The script still expected the old silent pricing of a missing unit (`unit: null` from live Gemini). The app returned the new `UNSURE` as required. Script updated to assert `UNSURE`, blank unit + mismatch, and builder confirmation (`pieces`) before pricing. |
| 2 | `runs/e2e_audit_live_attempt2.log` | **85/90**; failed `approval_recorded`, `evidence_uploaded_to_box`, `card1_after_approval`, `approval2_recorded`, `card2_after_approval` | Box evidence uploads failed with stored error "Box folder lookup failed: GET gateway request failed: HTTP 500". A direct probe of the same folder-lookup GET returned HTTP 500 with body error `gateway error: :oauth_unreachable` (Sprites Box connector OAuth unreachable — external and transient; `evidence.py`, `gateway.py`, `box_check.py` unchanged). The probe recovered at 22:39:27 UTC and stayed OK on 6 more probes. Requests #15/#16 stayed `approved` with `evidence_status=failed`. |
| 3 | `runs/e2e_audit_live_attempt3.log` | **89/90**; failed `try_sample_result` (`try_sample_status=429`) | The `/try` demo limiter allows 3 tries per hour per visitor and keys on client IP; repeated E2E runs from `127.0.0.1` within the hour used the window up (attempt 2: 2 posts, attempt 3: case05 post = 3rd, sample = 4th → **429 Demo limit reached**). Box uploads passed in this attempt (both approvals recorded, evidence status `uploaded`, request #18 zip `oga-said-986e56c4b4e3-request-18-approved.zip`). The service was restarted at 22:43:33 UTC to clear the in-memory limiter, then attempt 4 passed 90/90. |

---

### 2.21 Deploy of the submission-blocker fix build + restart + external live check — 2026-12-30 00:58–01:06 UTC, Live (deploy + read-only GETs)

Scope: submission-blocker fix build. Only `rules.py` (spoken removal phrases
→ UNSURE; quantity more than 20× the BOQ line / covered quantity → UNSURE with
a warning), the new `tests/test_submission_blockers.py`, `README.md`,
`docs/proofs.md` and `docs/repo-metadata.md` changed; no other app code or
templates changed. Files were uploaded with tar-over-stdio to
`/home/sprite/oga-said` (the Sprite copy is not a git repo). SHA-256 was
checked local = Sprite right after upload and again for the final doc text
after the commit:

| file | SHA-256 (local = Sprite at upload) |
| - | - |
| `rules.py` | `d34af99603e9b578c1618ae6b017d71e652e2be6a2081a3a5ff778a9c314af15` |
| `tests/test_submission_blockers.py` | `49933e6c6720a644816a4f4c7d6290ea406bbae0e4ed6fbb274942a61619ac7d` |
| `README.md` | `3d47e656391af8f7b12e9b8c88fbf13c7fee15484f1049609716eb34aa431eba` (at upload; updated afterwards with the deploy/live/CI results and re-uploaded, SHA-256 parity re-checked local = Sprite) |
| `docs/proofs.md` | `47e4960764701c3b88bd885917c77a9f19cfec1841ecd07e6da82fc2059001dd` (at upload; updated afterwards and re-uploaded, parity re-checked) |
| `docs/repo-metadata.md` | `d85162270ba29b5f73316225721eba2cd2211e2a4776223cc511456e44e760d6` (at upload; re-uploaded with the doc update, parity re-checked) |

The Sprite offline suite (§3.18) was run **without** sourcing
`service.env` (no live calls, no secret output). Deploy/restart happened only
after that suite passed 373/373.

**Restart (Sprite clock; the Sprite VM clock was ~7 minutes behind the local
Windows clock at this moment: local 01:05 UTC = Sprite 00:58 UTC):**

```
RESTART_AT=20261230T005804Z
ActiveState=active
SubState=running
ActiveEnterTimestamp=Wed 2026-12-30 00:58:04 UTC
MainPID=1351
NRestarts=0
active
```

**External live check** (`runs/live_check_blockers.log`, GET only, no cookies,
no secrets, header time 2026-12-30T01:05:32Z local clock):

```
GET /builder/login -> 200
GET /try -> 200
GET /static/recorder.js -> 200
GET /builder -> 303 redirect=/builder/login
GET /builder/evidence -> 303 redirect=/builder/login
GET /receipt/not-a-real-token.txt -> 404
try_transparency_markers:
  1 What this demo runs live:
  1 no Pinecone search
  1 no Box evidence upload
  1 no real approval
  1 Pinecone-first BOQ search
  1 single-use 72-hour client approval links
login_markers: passcode=2 form=1
try_post: not posted (GET-only check; no live voice call made)
```

No live voice E2E and no `/try` POST were run on this build; the new removal
phrases and the 20× large-quantity rule are covered by the offline suite,
both harnesses and the Sprite suite only.

---

### 2.22 Cold boot verification — 2026-12-31 01:49:56–01:52:00 UTC local clock (WAT 02:49:56–02:52:00), Live (Sprites API + read-only GETs)

Scope: cold boot verification only, **no code change**. Repo proof before
anything was run: folder `C:\Users\hp\qoder work\oga-said`, HEAD
`fe2a0dc6cc77ffe6cc29d677eff92262511cf10a`, clean working tree, remote
`refs/heads/main` = `fe2a0dc6cc77ffe6cc29d677eff92262511cf10a`. The only local
files added were git-ignored `runs/` logs and the check script
(`runs/coldboot_verify.py`). No app file, deploy file or config was changed
by this verification.

All times below are the **local Windows clock in UTC**, with WAT = UTC+1.
The Sprite VM clock was again about 7 minutes behind local (local 01:50:40
UTC ≈ Sprite 01:43:26–28 UTC), so the pre/post systemd timestamps are quoted
on the Sprite clock and labelled.

| Item | Value |
| - | - |
| Method | Official Sprites 2 lifecycle API through the official `sprite api` CLI (uses its own stored auth; no credential printed). Installed `sprite` CLI is 2026-11-03 (legacy, no stop/start subcommand) and `flyctl` is not installed here. `POST /v1/sprites/fierce-amber-dragon/stop` with body `{"cold":true}` (this Sprite is `backend: sprites_2`, `url_settings.auth: public`, service `http` on port 8080 `restart: always`), then `POST /v1/sprites/fierce-amber-dragon/start`. No `destroy`, no `checkpoint`, no `restore`. |
| Pre-restart state (Sprite clock, from `sprite exec` at local 01:49:39 UTC) | `ActiveState=active`, `SubState=running`, `MainPID=1351`, `NRestarts=0`, `ActiveEnterTimestamp=Wed 2026-12-30 00:58:04 UTC`, `FragmentPath=/etc/systemd/system/oga-said.service`, `enabled`; PID 1 `/sbin/init` started `Tue Dec 29 10:45:38 2026`, `uptime -p` = up 1 day, 14 hours, 56 minutes |
| Pre-restart live check (local clock) | `GET /try` → **200** at 01:49:56 UTC (02:49:56 WAT), 2.47 s, 4,132 bytes, 6/6 `/try` transparency markers + sample form present; `GET /builder/login` → **200** at 01:49:57 UTC (02:49:57 WAT), 0.77 s, 1,886 bytes |
| Stop requested | 01:50:31 UTC (02:50:31 WAT) |
| Stop result | Stream `sprite_status: stopping` → `sprite_stopped: status=stopped, mode=cold`; `HTTP_CODE=200 time_total=1.697796`; done 01:50:33 UTC (02:50:33 WAT). Status GET at 01:50:37 UTC returned `status: cold` |
| Start requested | 01:50:37 UTC (02:50:37 WAT) |
| Start result | `vm from=stopped`, `vm.id=s2-H9sb8qjcnXXx8IJnUT_zfG`, `vm.started_at=1798681406664` (= 2026-12-31 01:43:26 UTC Sprite clock, a new VM boot; the old boot was 2026-12-29 10:45:38 UTC), `vm.status=running`, then `sprite_status: running`; done 01:50:40 UTC (02:50:40 WAT) |
| Polling | Local script polled every 15 s. **Poll 01** at 01:50:40 UTC (02:50:40 WAT): `/try` = 200 (0.98 s, 4,132 bytes), `/builder/login` = 200 (0.73 s, 1,886 bytes). Both were already 200 on this first poll, so no further polls were needed |
| First 200 recorded | `/try` at **01:50:41 UTC (02:50:41 WAT)**; `/builder/login` at **01:50:42 UTC (02:50:42 WAT)** |
| Downtime | **8 seconds from stop completion** (01:50:33 UTC) to first 200 (01:50:41 UTC); 10 seconds from stop request (01:50:31 UTC) to first 200 |
| `MainPID` before → after | **1351 → 30** |
| `NRestarts` | **0** before and **0** after (no crash-restart; the unit started once on the new boot) |
| Start time after boot | `ActiveEnterTimestamp=Thu 2026-12-31 01:43:27 UTC` and `ExecMainStartTimestamp=Thu 2026-12-31 01:43:27 UTC` (Sprite clock) — 1 second after boot 01:43:26; `ActiveEnterTimestampMonotonic=1096775`; `SubState=running`, `ActiveState=active`, `enabled`; journal: `python[30] INFO: Started server process [30]`, `Application startup complete.`, `Uvicorn running on http://0.0.0.0:8080` at 01:43:28+00:00 (Sprite clock). Re-checked at local 01:52:15 UTC (Sprite 01:45:04): `MainPID=30`, `NRestarts=0`, uptime 1 minute |
| Manual service start? | **No** — no `systemctl start/restart/stop/enable` was run at any point; only read-only `systemctl show`, `is-enabled`, `is-active`, `journalctl`. systemd started the enabled unit by itself on boot |
| Recovery needed? | No — the service did not fail to restart |
| Safe GET live check (local 01:51:55–01:52:00 UTC; WAT 02:51:55–02:52:00; GET only, no cookies, no secrets) | `GET /try` → **200** (01:51:56 UTC); `GET /builder/login` → **200** (01:51:57 UTC; passcode=2, form=1); `GET /static/recorder.js` → **200** (01:51:58 UTC, 5,394 bytes); `GET /builder` → **303** redirect `/builder/login` (01:51:59 UTC); `GET /builder/evidence` → **303** redirect `/builder/login` (01:51:59 UTC); `GET /receipt/not-a-real-token.txt` → **404** (01:52:00 UTC); RESULT: PASS |
| `/try` sample flow markers | "Use the sample voice note" button = 1, hidden `sample=1` = 1, `action='/try'` = 2, "sample BOQ" = 2, forms = 2; transparency markers 6/6 ("What this demo runs live:", "no Pinecone search", "no Box evidence upload", "no real approval", "Pinecone-first BOQ search", "single-use 72-hour client approval links") |
| Not done | Sample POST not submitted (GET-only check; no live voice call made, nothing saved); no client approval sent; no data changed |
| Nothing deleted | No Sprite delete, no checkpoint/restore, no connector or secret touched; `/home/sprite/.config/oga-said/service.env` still present (0600, 482 bytes, mtime Dec 27 22:23); `/home/sprite/oga-said/rules.py` SHA-256 `d34af99603e9b578c1618ae6b017d71e652e2be6a2081a3a5ff778a9c314af15` (same as deployed, §2.21); `README.md` present |
| Log hashes (SHA-256) | `runs/coldboot_20261231.log` `5ea2fbed68384d0b20f24c425bb6633c5c137ad27eb7619a97b72a15b546aee9`; `runs/live_check_coldboot.log` `31c83002d06c34505c76891009619f561c0737cb7908b0171e7c1ac019617c33`; `runs/coldboot_verify.py` `0039bf412bc1633c37e494a2c354c2e6d737989ec9db1947a4d8e31d0bc3faaf` |
| Secrets in this section | None — no passcode, cookie, approval token, gateway URL or connection id appears in this section or the logs above |

**Result: PASS — cold boot verified 31 Dec 2026.** Sprite cold stop/start
through the official Sprites API; downtime 8 seconds from stop completion
(10 s from stop request); systemd `oga-said` started itself on boot (MainPID
1351 → 30, `NRestarts=0`, enabled, active 1 s after boot); `/try` and
`/builder/login` returned 200 on the first poll and again in the safe GET
check; no manual service start; nothing deleted; no client approval sent; no
data changed.

---

## 3. Offline batches

### 3.1 Full test suite — 2026-12-28 local, Offline

No live API is called: Deepgram/Gemini/Pinecone/Box are replaced by fakes or
local stub HTTP servers on `127.0.0.1`; SQLite and audio files are temporary.

| environment | command | result | exit |
| - | - | - | - |
| Local Windows `.venv` (Python 3.12.1, FastAPI 0.168.5, uvicorn 0.58.0) — builder-feedback build (2026-12-28 01:2x UTC) | `.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py" -v` | **Ran 245 tests in 188.404s … OK** (0 skipped) | **0** |
| Local plain `py -3` (Python 3.12.1, no FastAPI) — builder-feedback build | `py -3 -m unittest discover -s tests -p "test_*.py"` | **Ran 245 tests in 10.439s … OK (skipped=63)** | **0** |
| Sprite `fierce-amber-dragon` (Python 3.14.8, same deps) — builder-feedback build (log 2026-12-28 01:26:58 UTC) | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | **Ran 245 tests in 16.185s … OK** | **0** |
| Local Windows `.venv` — before feedback build (2026-12-28 local) | same | **Ran 185 tests … OK** | **0** |
| Local plain `py -3` — before feedback build | same | **Ran 160 tests … OK (skipped=25)** | **0** |
| Sprite `fierce-amber-dragon` — before feedback build | same | **Ran 185 tests in 7.476s … OK** | **0** |

The 63 skipped tests on plain `py -3` are `tests/test_core_web.py` (25) and
`tests/test_feedback_web.py` (38) — the web/API tests require FastAPI/uvicorn.
The 245-test count is 185 + 60 new tests for the builder-feedback build
(`test_slang.py` 10, `test_boq_xlsx.py` 6, `test_receipt.py` 6,
`test_feedback_web.py` 38). The earlier 2026-12-27 run (before the
removal/change regression test) was 184 OK local / 184 OK Sprite / 159 OK + 25
skipped `py -3`; see §2.7.

Per-module counts (sum = 245; **new** = added for the builder-feedback build):

| module | tests | what it covers |
| - | - | - |
| `test_compare.py` | 32 | item/quantity normalisation and comparison |
| `test_gateway.py` | 19 | URL building, connector defaults, no API keys in bodies |
| `test_pipeline_stub.py` | 12 | CLI plumbing end-to-end against a local stub gateway (mock, not live) |
| `test_money.py` | 9 | naira/kobo/quantity integer math |
| `test_boq.py` | 8 | BOQ CSV validation and atomic errors |
| `test_boq_xlsx.py` (**new**) | 6 | stdlib `.xlsx` reader: shared/inline strings, numeric cells, sheet/rel resolution, zip-size/entry/DTD/traversal guards, atomic errors |
| `test_keyword_search.py` | 9 | tokenizer, ranking, top-3, determinism |
| `test_rules.py` | 24 | `MORE_OF_ITEM` / `NEW_ITEM` / `IN_SCOPE` / `UNSURE`, kobo pricing, removal/change wording → `UNSURE` |
| `test_slang.py` (**new**) | 10 | Pidgin/trade-slang aliases (sockets, POP cornice, parlour) and "Oga say make we add" → additional quantity, always with a builder-review note |
| `test_evidence.py` | 13 | evidence zip contents/manifest, Box upload via stub, folder mismatch stops |
| `test_receipt.py` (**new**) | 6 | text + minimal PDF receipts: brand, decision, timestamps, amount, fee, no token, PDF escaping/non-ASCII, transcript truncation |
| `test_core_web.py` | 25 | web flow, adversarial tests, Pinecone-first + fallback (helpers follow preview→confirm) |
| `test_feedback_web.py` (**new**) | 38 | recorder UI + CSP, mobile CSS, plain-words review card, CSV/XLSX preview→confirm and atomic errors, WhatsApp share, company branding + XSS, receipts before/after decision, contract totals, custom rate + rework fee, edit flow, sliding session + Secure flag |
| `test_pinecone_search.py` | 12 | Pinecone request shapes, errors, offline compare run (legacy path) |
| `test_boq_search.py` | 22 | project-scoped Pinecone, fallback matrix, DB migration |

`test_rules.py` gained one regression test,
`test_removal_or_change_notes_are_unsure_not_priced`, covering "remove",
"Change … to", "replace … with", "reduce … by", "take out" and "instead of"
(→ `UNSURE`, not sendable, no amount), while "add 5 bags cement" still prices
as `MORE_OF_ITEM` (NGN 42,500.00 = 4,250,000 kobo).

Builder-feedback coverage (60 new tests): hold-to-record script served as the
single static script (CSP `script-src 'self'`, no network calls in the
script), upload fallback still present, bigger mobile tap targets, plain-word
review card, `.csv` and `.xlsx` preview → confirm with nothing saved on error
and pending previews bound to session + project, single-use and 30 min expiry,
WhatsApp share link containing the approval URL, company name on the approval
page/receipt/evidence with escaping, receipts refused before decision (409)
and available as text/PDF after approve/reject with no token, Original BOQ +
Approved Extras = New Contract Sum (draft/sent/rejected/IN_SCOPE not counted),
custom-rate prompt on `NEW_ITEM` + optional rework/chasing fee with strict
money validation, builder edit re-running rules and never auto-sending, and
sliding 12 h sessions with `Secure` cookie flag behind HTTPS.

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

### 3.2 Volume + adversarial harness — 1000 deterministic cases — 2026-12-28 local (2026-12-27 23:26:04 UTC), Offline/stubbed

**Label: offline/stubbed.** No live Deepgram, Gemini, Pinecone or Box call is
made. The harness (`volume_test.py`, seed `20261228`) blanks every gateway env
var in-process and runs the real FastAPI app on a local `127.0.0.1` port with a
real temp SQLite file, a real urllib client (cookie jar, no redirects) and a
`FakeClock` starting `2026-12-28T09:00:00Z`. Speech/extraction are replaced by
`FakeVoice` (no Deepgram/Gemini HTTP) and evidence upload by `FakeEvidence` (no
Box). The real gateway/`pinecone_search`/`boq_search` code runs against
`FakePinecone`/`FakeHttp` (an in-memory Documents API: upsert, BM25 search,
`project_id` filter, plus injectable timeout, HTTP 503, empty-result, leak and
upsert-failure modes); the fake Pinecone base is the placeholder
`https://gw.example/pinecone/conn_1`. The fake passcode is a test-only string,
not the live one.

**Final clean run**

| field | value |
| - | - |
| command | `./.venv/Scripts/python.exe volume_test.py --out-dir runs` |
| run timestamp (UTC) | 2026-12-27T23:26:04Z (2026-12-28 local) |
| total | **1000** (target 1000, seed 20261228) |
| passed | **1000** |
| failed | **0** |
| unique case IDs | yes (R/M/K/S/A/I/P + 4 digits) |
| exit code | **0** (`VOLUME TEST: PASS`) |

| category | cases | passed | what it covers |
| - | - | - | - |
| R — rules decision | 300 | 300 | R1 additional → `MORE_OF_ITEM` (55); R2 total above BOQ → excess only priced (40); R3 total ≤ BOQ → `IN_SCOPE`, NGN 0 (35); R4 unknown item → `NEW_ITEM`, unpriced, not sendable (35); R5 weak/wrong BOQ match (20); R6 missing quantity (20); R7 missing item (12); R8 unknown `quantity_type` (16); R9 invalid quantity: 0, negative, words, blank, bool (24); R10 unit mismatch (12); R11 ambiguous multi-line match (6); R12 removal/change → `UNSURE` (25) |
| M — money integer kobo | 110 | 110 | naira→kobo parsing, half-up rounding, integer kobo multiplication, comma strings, decimals, invalid/zero/negative/bool rejected, formatting |
| K — compare / keyword / BOQ | 120 | 120 | item matching, normalisation, number words, split acronyms, keyword ranking/top-3/determinism, BOQ CSV validation and atomic rejection (row limits etc.) |
| S — search + fallback | 130 | 130 | project-scoped documents (`_id = <project_id>:<line_no>`, `project_id` metadata), upsert/search request shape, version header, timeouts, mapping, unknown/foreign/malformed matches dropped, fallback on timeout / HTTP error / missing env / empty result / raising helper, upsert failure, gateway masked in reason, two-project agreement and isolation |
| A — web auth + links | 160 | 160 | wrong passcode (25); unauthenticated access (25); tampered tokens (25); expiry boundary: valid at 71h59m, 410 from 72h (20); replay GET/POST → 410, state and evidence unchanged (20); GET never approves, including query variants (15); first send creates one link, duplicate send refused (15); invalid decision → 400, link stays unconsumed (15) |
| I — injection + isolation | 120 | 120 | 30 payloads (prompt injection, XSS, SQLi, path/HTML tricks) × 3 checks: project/BOQ page stores + escapes safely; review card escapes payload and decision ignores hostile extraction fields; approval page escapes payload, approve records code price and uploads evidence (90); 5 cross-project groups × 6 checks: A priced from A BOQ only, A request/link/approval never touches or unlocks B (30) |
| P — Pinecone web fallback | 60 | 60 | P1 upsert shape/timeout/version/docs (8); P2 timeout fallback on card (6); P3 HTTP 503 fallback (4); P4 empty-result fallback (4); P5 missing `PINECONE_GW` import succeeds (5); P6 foreign leak ignored (5); P6b foreign-only → keyword fallback, leak hidden (4); P7 upsert failure still saves BOQ (5); P8 unexpected exception on import (6); P9 two-project isolation through review card (8); P10 no match → Send refused 409 (5) |

**Bug found and fixed (real app bug, the only app change from this harness)**

The bring-up run (`runs/volume_test_20261227T231700Z.json`, 799 cases
generated, 722 passed) failed 25 R12 removal/change cases (`R0276`–`R0300`,
e.g. "remove 5 bags of cement", "reduction of 10 cement") because
`rules.decide` priced them as `MORE_OF_ITEM`/`IN_SCOPE`, and web case `A0144`
("send refused for non-sendable draft: UNSURE removal") because Send returned
200 instead of refusing. Fix: `rules.decide` now checks the extracted `action`
for removal/change wording before matching (`_change_intent` /
`_CHANGE_PREFIXES` / `_CHANGE_PHRASES`) and returns `UNSURE` (not sendable, no
amount) with reason "the note asks to remove or change work ...; clarify the
revised quantity with the builder". "add"/"more"/"increase" still price as
extra work. Regression test added in `tests/test_rules.py`
(`test_removal_or_change_notes_are_unsure_not_priced`, suite now 185).

**Harness corrections (not app bugs)**

- `A0153`–`A0155`, `A0159`–`A0160`: the app intentionally strips and lowercases
  the decision value before validating, so whitespace-padded `" approved "` is
  valid; the harness expectation was tightened to the app's documented
  behaviour (invalid values such as `""`, `"yes"`, `"APPROVED!"`, `"1"` still
  return 400 and leave the link unconsumed).
- `S` cases: Pinecone `_id`/`line_no` accepts an integral float (e.g. `3.0`)
  as line 3; malformed values (`"x"`, `0`) are dropped and fall back to
  keyword search.

Intermediate runs during bring-up: `23:19:58Z` (598 cases, harness gaps) and
`23:23:41Z` (1000 cases, 995 passed, only the five A expectations above). The
final clean run above is the one quoted in the README.

Artifacts (git-ignored): `runs/volume_test_20261227T232604Z.json` (SHA-256
`6df07609358e2de79b7935db314e2f664288f59354d8945d1640c5982d983c34`) and
`runs/volume_test_20261227T232604Z.csv` (SHA-256
`a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9`).

**Rerun on the builder-feedback build — 2026-12-28 01:36:07 UTC — Offline/stubbed**

After the feedback changes, the same harness (same seed `20261228`, same 1000
cases, **no live API calls**) was rerun. The harness was updated only to follow
the new preview → confirm BOQ import (`PENDING_RE` + confirm POST) and to
whitelist the one new static script (`<script src="/static/recorder.js" defer>`)
in the page-safety check, while still forbidding any other script, inline
script, image, SVG or event handler.

| field | value |
| - | - |
| command | `./.venv/Scripts/python.exe volume_test.py --out-dir runs` |
| run timestamp (UTC) | 2026-12-28T01:36:07Z |
| total | **1000** (target 1000, seed 20261228) |
| passed | **1000** |
| failed | **0** |
| categories | R 300, M 110, K 120, S 130, A 160, I 120, P 60 — all passed |
| exit code | **0** (`VOLUME TEST: PASS`) |

Artifacts (git-ignored): `runs/volume_test_20261228T013607Z.json` (SHA-256
`c681ac92cf8e9ec569504e72e321fc01d34b199291ba3d8b373b2609eee6d803`) and
`runs/volume_test_20261228T013607Z.csv` (SHA-256
`a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9`). A
pre-final run before the `store.update_draft_decision` fix
(`runs/volume_test_20261228T011534Z.json`) also passed 1000/1000; the clean
rerun above is the one quoted in the README.

### 3.3 Security / private-file scan — 2026-12-28, Offline

Scope: everything that would be committed (repo minus `.gitignore` entries),
rerun on the builder-feedback build (43 commit-eligible files). Checked for:
passcode values, gateway/connector URLs and connection ids, API key shapes,
bearer tokens, approval tokens, `.env`/`service.env`, SQLite DBs, real audio.
Result: **clean**; only placeholder/example strings in tests
(`https://gw.example/...`, `conn_abc`, `conn_b`, stub paths on `127.0.0.1`),
private access only through `secrets.token_*` calls, env-var names, and the
public app URL. `.gitignore` excludes `tests/audio/`, `tests/audio-real/`,
audio extensions, `runs/`, `data/`, `.venv/`, `*.env`, `*.sqlite*`, `*.db`,
key/pem files, `__pycache__/`. The sanitized E2E log `runs/e2e_feedback.log`
was also grepped for the passcode, approval tokens and gateway URLs: no
matches.

### 3.4 Builder validation — pre-pilot replies — 2026-12-28, Field feedback (role-only, no names)

**Label: field feedback, self-reported by builders.** These numbers are not
usage data, not test output and not revenue; they are what the builders told
us. They are recorded **role-only: no builder names, business names or contact
details** appear here or elsewhere in the repo.

| measure | reported result |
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

**Main requests (all built in the 2026-12-28 builder-feedback update):**
- In-app voice recording — hold-to-record button on the project page; file upload stays as fallback
- Excel BOQ import — `.csv` and `.xlsx`, validated and previewed before anything is saved
- WhatsApp share — share button for the single-use client approval link
- Branded PDF receipt — company name, timestamps, downloadable text + PDF receipt after approve/reject
- Approved-extras total — Original BOQ + Approved Extras = New Contract Sum on the project page
- Pidgin / trade-slang handling — sockets, POP cornice, parlour, "Oga say make we add"; builder review stays mandatory

The requests were built and are covered by the offline suite (§3.1) and the
offline/stubbed 1000-case harness (§3.2); they have **not** been re-tested with
the 10 builders yet, so no post-build willingness-to-pay or usage claim is
made. No paying users and no revenue are claimed.

### 3.5 Pre-submission fixes — suites + 1000-case rerun — 2026-12-29, Offline

All runs in this subsection use fake/stub gateways and temp SQLite on
`127.0.0.1`; no live API calls are made. The code tested here is byte-identical
to the Sprite deploy in §2.12 (SHA-256 parity listed there).

What changed (uncommitted until the commit that adds this section):

| area | change |
| - | - |
| `rules.py` | cumulative ledger: a "total" is measured against BOQ qty + approved `MORE_OF_ITEM` extras per line (`approved_extras`); removal/change wording in the action **or** transcript returns `UNSURE` ("treat it as a deduction"); unit aliases (piece/pc/pcs/no/number/…); `forced_line` for builder picks |
| `compare.py` | packaging words stripped ("box floor tile" → floor tile), number words and aliases so "6 inch blocks" matches "Six inch sandcrete blocks" |
| `store.py` | `approved_extras_by_line`, `update_draft_decision` (transcript-aware), `client_name` on links, `resend_link` (cancels older unused links), `latest_used_link` |
| `app.py` | resend route, retry-evidence route, pick-BOQ-line route, transcript editing (≤ 5000 chars), `/approve/<link>/audio`, client name required (1–100 chars, trimmed, escaped), client page hides transcript/reason, public `/try` demo (sample BOQ, 3/h per IP, 30/h global, 5 MB, 413/429), login rate limit (10 failures / 15 min per IP, right-most `X-Forwarded-For`), request body limit (25 MB → 413), cookie `Secure` behind HTTPS |
| `receipt.py`, `evidence.py` | receipts add "Decided by" and omit the transcript; `decision.json` includes `client_name` |
| `gateway.py` | Gemini prompt lists Pidgin/Nigerian removal wording ("comot 5", "no need", "return 5 bags", "do not add") as change wording, never as an addition |
| `tests/test_submission_fixes.py` (**new**, 35 tests) | 13 pure rule tests + 22 web tests covering fixes 1–9 |
| `tests/test_core_web.py`, `tests/test_feedback_web.py`, `tests/test_receipt.py` | updated for the client-name field, hidden client-page transcript and "Decided by" receipts |
| `volume_test.py` | approval POSTs now send `client_name`; login-failure loop uses distinct `X-Forwarded-For` addresses so the new per-IP lockout does not stop the loop |

Final results on the final code:

| environment | command | result | exit | log |
| - | - | - | - | - |
| Local Windows `.venv` (Python 3.12.1, FastAPI 0.168.5, uvicorn 0.58.0) | `.venv/Scripts/python.exe -m unittest discover -s tests` | **Ran 280 tests in 246.857s … OK** (0 skipped) | **0** | `runs/full_suite_venv_submission_final.log` |
| Local plain `py -3` (Python 3.12.1, no FastAPI) | `py -3 -m unittest discover -s tests` | **Ran 195 tests in 7.437s … OK (skipped=85)** | **0** | `runs/full_suite_py3_submission_final.log` |
| Sprite `fierce-amber-dragon` (Python 3.14.8) | `.venv/bin/python -m unittest discover -s tests` | **Ran 280 tests in 22.843s … OK** | **0** | §2.12 |
| Volume + adversarial harness | `./.venv/Scripts/python.exe volume_test.py` | **1000/1000 PASS, 0 failed** — 2026-12-29T01:19:11Z, seed 20261228 — R 300, M 110, K 120, S 130, A 160, I 120, P 60 | **0** | `runs/volume_test_submission_final.log`, `runs/volume_test_20261229T011911Z.{json,csv}` |

The 85 skipped tests on plain `py -3` are the FastAPI-dependent web classes:
`test_core_web.py` 25 + `test_feedback_web.py` 38 + `test_submission_fixes.py`
web class 22 = 85. The 280-test count is 245 + 35 new tests.

What the 35 new tests cover (test names in `tests/test_submission_fixes.py`):

| fix | tests |
| - | - |
| 1. Double billing / cumulative ledger | unit ledger tests (10 total with 2 approved extras → `IN_SCOPE` 0; 10 total without extras → excess 2; 12 total → excess 2; cumulative extras 4 → covered 12; string/junk/negative extras tolerated) + `test_double_billing_cumulative_ledger_end_to_end` (2 approved then "10 total" → 0, send refused 409; "12 total" → 2 = NGN 10,000.00; totals Original 2,815,250.00 + Extras 20,000.00 = 2,835,250.00), `test_rejected_or_pending_extras_do_not_cover_totals`, `test_cumulative_ledger_is_per_project` |
| 2. Matching | box-floor-tile and 6-inch-blocks unit tests, 10 weak/wrong-match negatives, `test_matching_and_unit_aliases_in_web_flow` |
| 3. Removal / Pidgin | 14 action-wording cases, 9 transcript phrasings, transcript wording overriding a neutral add action, SQL-like transcripts not treated as removal, removal beats `forced_line`, `test_removal_and_pidgin_notes_are_unsure_and_never_priced` (7 cases + positive control), `test_public_try_applies_removal_rule` |
| 4. Units | 19 countable aliases accepted, true mismatches stay `UNSURE` (blocks vs bag/trip/box/kg/length; cement vs trip/box/kg/length/piece) |
| 5. Builder correction | `test_builder_edit_transcript_redecides_and_never_auto_sends`, `test_builder_picks_boq_line_from_top3_and_redecides` |
| 6. Public Try demo | `test_public_try_page_has_sample_boq_and_no_login_required`, `test_public_try_result_is_escaped_and_nothing_is_saved`, `test_public_try_input_validation_and_active_limit`, `test_public_try_rate_limit_per_ip_and_window_reset`, `test_public_try_global_hourly_limit`, `test_public_try_gateway_errors_are_mapped_and_temp_files_removed` |
| 7. Client page | `test_client_page_shows_brand_hides_transcript_and_reason_and_requires_name`, `test_approval_page_hides_xss_payload_in_transcript`, `test_approval_audio_route` |
| 8. Resend + retry Box | `test_resend_link_replaces_old_link_and_keeps_request_sent`, `test_retry_evidence_after_failed_or_unconfigured_box_upload` |
| 9. Limits | `test_login_rate_limit_blocks_after_ten_failures_and_resets` (incl. spoofed multi-value `X-Forwarded-For`), `test_login_success_clears_failure_counter`, `test_builder_upload_size_limit_returns_413_and_saves_nothing` |

Errata: the first 2026-12-29 harness run at 00:51:34Z (before the right-most
`X-Forwarded-For` tweak in `client_ip`, an `app.py`-only change) was also
1000/1000 PASS, exit 0; it is superseded by the 01:19:11Z rerun above. An
earlier 00:48:43Z harness run failed 9 cases (A0087–A0095) because of a typo
in the throwaway harness edit itself (`client` instead of `Client(base)`),
fixed in `volume_test.py`; it is not a product result and is not cited.

### 3.6 Security / private-file scan (pre-submission fixes build) — 2026-12-29, Offline

Scope: the 14 changed/new files that are commit-eligible (`app.py`,
`compare.py`, `evidence.py`, `gateway.py`, `receipt.py`, `rules.py`, `store.py`,
`tests/test_core_web.py`, `tests/test_feedback_web.py`, `tests/test_receipt.py`,
`tests/test_submission_fixes.py`, `volume_test.py`, `README.md`,
`docs/proofs.md`), plus `git status` and `git check-ignore`. Checked for:
passcode values, gateway/connector URLs and connection ids, API key shapes
(`sk-`, `AIza`, `gsk_`, `pcsk_`, `Bearer`), PEM blocks, real approval tokens,
`.env`/SQLite/real-audio files. Result: **clean** — only placeholder URLs
(`https://gw.example/...`, `http://evil.example`, `127.0.0.1`), test-only
passcode strings, and the public app URL. `runs/` (E2E scripts, logs, stub
state) and `tests/audio-real/` are matched by `.gitignore` and are not
committed.

### 3.7 Financial-correctness + judge-demo build — suites + 1000-case rerun — 2026-12-29, Offline

All runs in this subsection use fake/stub gateways and temp SQLite on
`127.0.0.1`; no live API calls are made. The code tested here is
byte-identical to the Sprite deploy in §2.14 (SHA-256 parity listed there).

What changed (uncommitted until the commit that adds this section):

| area | change |
| - | - |
| `store.py` | `send_request`, `claim_link`, `resend_link` take a `recompute` callback and run it inside the same `BEGIN IMMEDIATE` transaction: a total-quantity draft whose amount changed is refreshed and refused (`QuoteChangedError` / `LinkStale`), a stale approval cancels open links and returns the request to draft; one pending total-quantity request per BOQ line (`ConflictError`); `audio_share` flag on requests/links (default 0) |
| `rules.py` | removal phrases "We go use five bags less", "Forget the five bags of cement", "Make we no buy that five bags cement", "Oga say we no add two sockets again" in the extracted action or the raw transcript → `UNSURE`, never priced |
| `gateway.py`, `evidence.py`, `boq_search.py`, `box_check.py` | `sanitize_text` masks URLs, IPs/internal hosts, `conn_` ids, bearer/api-key shapes and provider bodies (`[gateway]`, `[address]`, `[connection]`, `[redacted]`, ≤ 300 chars); `GatewayError` always sanitizes; Box and Pinecone errors stored masked |
| `app.py` | CSRF token on every builder POST (double-submit cookie bound to the session hash, **403** on missing/wrong/other-session token); send form checkbox "Let the client hear the voice note (optional)" off by default; `/approve/<link>/audio` 404 when off; `/try` sample button (server-side `static/sample-voice.wav`) + plain-words result + client-card and receipt previews; recompute wired into send, resend and approval |
| `static/sample-voice.wav`, `tools/make_audio.ps1` | built-in `/try` sample clip: synthetic Windows SAPI TTS, "Client wants fifteen extra boxes of floor tiles for the living room." (says "extra" on purpose — the earlier wording was read live as an unclear quantity type, §2.15) |
| `.gitignore` | `!static/sample-voice.wav` exception so the synthetic sample clip is committed while other `*.wav` stay ignored |
| `tests/test_phase3.py` (**new**, 25 tests) | 5 gateway-sanitize unit tests, 3 removal-phrase unit tests, 3 store-ledger concurrency unit tests, 14 web tests (see below) |
| `tests/test_pinecone_search.py`, `tests/test_boq_search.py`, `volume_test.py` | expectations updated from the leaked gateway URL to the masked `[gateway]` text |
| `README.md`, `docs/proofs.md` | Phase 3 section, Pinecone = BOQ suggestions wording, live E2E #5 and these numbers |

Final results on the final code:

| environment | command | result | exit | log |
| - | - | - | - | - |
| Local Windows `.venv` (Python 3.12.1, FastAPI 0.168.5, uvicorn 0.58.0) | `.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"` | **Ran 305 tests in 344.311s … OK** (0 skipped) | **0** | `runs/full_suite_venv_phase3_final.log` |
| Local plain `py -3` (Python 3.12.1, no FastAPI) | `py -3 -m unittest discover -s tests -p "test_*.py"` | **Ran 206 tests in 10.338s … OK (skipped=99)** | **0** | `runs/full_suite_py3_phase3_final.log` |
| Sprite `fierce-amber-dragon` (Python 3.14.8) | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | **Ran 305 tests in 27.814s … OK** | **0** | §2.14 |
| Volume + adversarial harness | `./.venv/Scripts/python.exe volume_test.py --out-dir runs` | **1000/1000 PASS, 0 failed** — 2026-12-29T02:47:43Z, seed 20261228 — R 300, M 110, K 120, S 130, A 160, I 120, P 60 | **0** | `runs/volume_test_phase3_final.log`, `runs/volume_test_20261229T024743Z.{json,csv}` |

The 99 skipped tests on plain `py -3` are the FastAPI-dependent web classes:
`test_core_web.py` 25 + `test_feedback_web.py` 38 + `test_submission_fixes.py`
web class 22 + `test_phase3.py` web class 14 = 99. The 305-test count is
280 + 25 new tests (206 = 195 + 11 pure unit tests on plain `py -3`).

What the 25 new tests cover (test names in `tests/test_phase3.py`):

| fix | tests |
| - | - |
| 1. Concurrent total-quantity drafts | `test_concurrent_send_request_on_two_connections_allows_one_pending_total` (two connections, `threading.Barrier(2)` on `store.send_request` for the same BOQ line → one succeeds, the other `ConflictError` "already waiting for the client's decision on BOQ line 1"; 1 link, 1 sent), `test_send_refreshes_stale_quote_and_keeps_draft` (send after the line was already approved for 2 extras → `QuoteChangedError` old 1,000,000 kobo → new 0, draft `IN_SCOPE`, 0 links, extras unchanged), `test_claim_link_recomputes_and_refuses_stale_approval` (forced duplicate sent link → `claim_link` raises `LinkStale`, fresh `IN_SCOPE`, draft, second link unused, extras charged once); `test_two_total_ten_drafts_never_bill_twice` (two total-10 drafts with BOQ 8: first sent; second send → **409 Send refused**; approve → extras NGN 10,000.00; stale send → **409 Price changed** "was NGN 10,000.00, now NGN 0.00", draft refreshed to `IN_SCOPE` NGN 0.00, never sent; later total-12 → excess 2 = NGN 20,000.00; dashboard 2,825,250.00 → 2,835,250.00; approved ids [1st, 3rd]; fresh total-12 afterwards → `IN_SCOPE` covered 12), `test_near_simultaneous_sends_of_two_total_drafts_create_only_one_link` (two logged-in clients, `threading.Barrier(2)` → [200, 409], 1 link, 1 sent), `test_near_simultaneous_approvals_of_legacy_total_links_charge_once` (two legacy links for the same line approved concurrently → [200, 409]; loser page "The amount changed while this link was waiting" "Nothing was approved and nothing was charged" "not priced", row back to draft `IN_SCOPE` 0, evidence 1; loser link GET/POST **410** "Link cancelled"), `test_approval_refused_when_price_changed_while_link_waited`, `test_rejection_is_never_re_priced`, `test_resend_rechecks_quote_and_returns_stale_request_to_draft` (clock +30 min → **409 Price changed**, earlier link cancelled, no new link, old token GET/POST **410**, second resend **409 Resend refused**), `test_reject_and_expiry_free_the_pending_total_slot` (after reject/expiry at +73 h a new total request can be sent and approved; extras NGN 10,000.00, evidence 2), `test_edit_pick_resend_send_after_approval_are_refused_and_totals_unchanged` |
| 2. Gateway error sanitizing | `test_sanitize_text_masks_url_conn_id_and_provider_body`, `test_sanitize_text_masks_ip_and_internal_hosts`, `test_sanitize_text_masks_secrets_and_trailing_json_body`, `test_sanitize_text_is_idempotent_bounded_and_safe_for_empty`, `test_gateway_error_always_sanitizes_its_message`, `test_gateway_errors_and_search_fallback_are_sanitized_in_pages_and_db` (502 on `/try` and builder upload masked, no row saved; Pinecone failure → keyword fallback stored masked `[gateway]`/`[address]`; Box failure stored masked "evidence upload error … HTTP 502 … [gateway]"; planted raw URL in DB masked on the card) |
| 3. Removal phrases | `test_removal_phrases_in_action_are_unsure_never_priced` (4 phrases × 2 items in the action → `UNSURE`, amount/unit rate none, not sendable, reason "remove, return or change" + "in the action"), `test_removal_phrases_in_transcript_are_unsure_never_priced` (same 4 phrases in the transcript → `UNSURE`, reason "in the transcript"), `test_normal_addition_is_still_priced` (positive control: "add cement" still `MORE_OF_ITEM` 5 × 8,500.00), `test_removal_phrases_are_unsure_and_never_charged_in_web_flow` (4 phrases × 3 variants through the web app: card "The note is not clear enough to price safely", "Not sendable", send **409**, 0 links/evidence, dashboard extras 0.00) |
| 4. `/try` sample + previews | `test_try_sample_button_runs_sample_audio_with_client_and_receipt_preview` (sample form button, RIFF/WAVE sample bytes transcribed, `MORE_OF_ITEM`, NGN 270,000.00, no internal codes or raw timestamps, client-card preview "Sample Builders Ltd (demo)", disabled Approve/Reject, receipt preview "Decided by: Sample Client (made-up)", "just now (demo preview only …)", top-3 keyword suggestions, no DB rows, no cookies, temp dir empty), `test_try_requires_file_or_sample_and_reports_missing_sample` (**400** no file/sample; missing sample file → **503**) |
| 5. Client audio sharing | `test_client_audio_sharing_is_off_by_default_and_on_only_when_chosen` (checkbox on send form off by default; off: sent card off, client page has no "Voice note" text, `/audio` **404**, row `audio_share=0`; on via `share_audio=1`: player shown, `/audio` 200 returns the audio, row 1, resend keeps flag, new link audio 200, old off-link audio 404) |
| 6. CSRF | `test_builder_posts_require_matching_csrf_token` (cookie ≥ 20 chars, hidden input on builder page and card; raw POST and raw multipart without / with wrong / with another session's token → **403**, nothing changed or written; all 8 builder POST routes refused: `/company`, `/boq/confirm`, `/edit`, `/pick`, `/price`, `/send`, `/resend`, `/retry-evidence`; raw logout 403 keeps the session; cleared `oga_csrf` cookie → 403 "missing or expired"; helper posts with the token still work; anonymous raw POSTs 401) |

Errata: an earlier local full-suite run on the Phase 3 code before the
sample-clip fix gave **305/305 OK** (291.794 s, exit 0; log
`runs/full_suite_venv_phase3_prefix.log`), plain `py -3` **206 OK, 99
skipped** (11.196 s, exit 0; log `runs/full_suite_py3_phase3_prefix.log`) and
`volume_test.py` **1000/1000 PASS** at 2026-12-29T02:25:49Z (exit 0; log
`runs/volume_test_phase3_prefix.log`; artifacts
`volume_test_20261229T022549Z.{json,csv}`, hashes in §6). After that, only the
`/try` sample copy sentence in `app.py` and `static/sample-voice.wav` changed
(plus `tests/test_phase3.py` fixtures and the E2E check); the final-code
reruns above supersede those numbers and are the ones cited in the README.

### 3.8 Security / private-file scan (financial-correctness + judge-demo build) — 2026-12-29, Offline

Scope: the 19 changed/new commit-eligible files (`.gitignore`, `README.md`,
`app.py`, `boq_search.py`, `box_check.py`, `evidence.py`, `gateway.py`,
`rules.py`, `store.py`, `static/sample-voice.wav`, `tools/make_audio.ps1`,
`tests/test_boq_search.py`, `tests/test_core_web.py`,
`tests/test_feedback_web.py`, `tests/test_phase3.py`,
`tests/test_pinecone_search.py`, `tests/test_submission_fixes.py`,
`volume_test.py`, `docs/proofs.md`), plus `git status` and
`git check-ignore`. Checked for: passcode values, gateway/connector URLs and
connection ids, API key shapes (`sk-`, `AIza`, `gsk_`, `pcsk_`, `Bearer`),
PEM blocks, real approval tokens, `.env`/SQLite/real-audio files. Result:
**clean** — the only matches are made-up fixtures inside `tests/test_phase3.py`
(`Bearer sk-live-abcdef123456 api_key=supersecret`, `conn_secret9`,
`gw.example`, `https://gw.example/connectors/conn_secret9/listen`), test-only
passcode strings, and the public app URL. `git check-ignore` confirms
`static/sample-voice.wav` is un-ignored by `!static/sample-voice.wav` (189,622
bytes → 224,016 bytes after the fix; RIFF/WAVE) while `runs/`,
`tests/audio-real/` and the other `*.wav` stay ignored. No live output
(attempt logs, Sprite logs) contains a gateway URL, `conn_` id, approval
token or passcode (re-checked with a regex scan: 0 matches in
`runs/e2e_submission_p3.log`).

### 3.9 Phase 4 build — suites + 1000-case rerun — 2026-12-29, Offline

All runs in this subsection use fake/stub gateways and temp SQLite on
`127.0.0.1`; no live API calls are made. The code tested here is
byte-identical to the Sprite deploy in §2.17 (SHA-256 parity below).

What changed (uncommitted until the commit that adds this section):

| area | change |
| - | - |
| `.github/workflows/tests.yml` (**new**) | GitHub Actions workflow `tests`: triggers `push` (main), `pull_request`, `workflow_dispatch`; `permissions: contents: read`; job `offline-tests` (ubuntu-latest, Python 3.12, `pip install -r requirements.txt`, `python -m unittest discover -s tests -p "test_*.py" -v`, `python volume_test.py --out-dir runs`) and job `unit-only-no-web` (Python 3.14, no pip installs — the web test classes skip). Contains no secret or gateway env names. YAML parsed locally with PyYAML (`yaml.safe_load`: top-level keys `name`, `on`, `permissions`, `jobs`; jobs `offline-tests` with 5 steps, `unit-only-no-web` with 3 steps). |
| `store.py` | `list_pending_approvals(conn, project_id, now)` — `status='sent'` requests with their latest link's `expires_at`/`created_at`, `link_expired`, `is_total`; `list_evidence(conn, project_id=, client=, date_from=, date_to=)` — approved/rejected requests joined to their project and latest used link; project and UTC-date filters in SQL, client filter as case-insensitive literal substring in Python (no SQL `LIKE` wildcards) |
| `app.py` | project page: **Pending approvals** section (waiting/expired counts, total in kobo, one row per sent request with what/amount/state, expired rows point to Resend; token never stored or shown); home: pending count per project and link to `/builder/evidence`; new builder-only `GET /builder/evidence` with project select, client contains, UTC `date_from`/`date_to`; **400** on bad date / over-long filter / reversed range, **404** on unknown project; rows show request, project, client, decision, what, decided time (UTC), amount, Box evidence cell (uploaded name + Box file id, sanitized failure text, or "No Box evidence recorded yet"); `_what_text` falls back to the extraction item for `NEW_ITEM`; `_utc_text`, `_valid_utc_date`, `evidence_cell`, `pending_approvals_section` helpers |
| `pinecone_compare.py` | `--project-id` (validated; project-scoped upsert with `_id = "<project_id>:<line_no>"` + `project_id` metadata, filtered search and filtered readiness check), `--targets-csv` (explicit target lines + optional primary line per case; rejects missing/duplicate/unknown rows, unknown case files, non-integer or unknown line numbers, missing columns), `compare_case(..., explicit_targets=, primary_line=, project_id=)`, `primary` summary block (`cases_with_primary`, `keyword_primary_at_1`, `pinecone_primary_at_1`), new JSON fields `project_id`, `targets_source`, `primary`, per-row `primary_line`, `keyword_top1_is_primary`, `pinecone_top1_is_primary`, CSV columns `primary_line`, `keyword_top1_is_primary`, `pinecone_top1_is_primary`; fixed the summary print typo `pinecone_hit_at_300` → `pinecone_hit_at_3` |
| `tests/boq-confusing.csv`, `tests/boq-confusing-targets.csv` (**new**, made-up test data) | 20-line near-duplicate BOQ and hand-labelled targets/primary lines for the 10 kill-test cases |
| `tests/test_phase4.py` (**new**, 27 tests) | `WorkflowAndDocsTests` 3 (workflow text + no secret/env names; AGENTS.md keeps the 10 rules verbatim and drops the kill-test-only brief; README keeps the validation sentence and states the Pinecone benchmark honestly), `ConfusingBoqTests` 8, `PendingApprovalsTests` 8 (web), `EvidenceSearchTests` 8 (web) |
| `AGENTS.md`, `README.md`, `docs/repo-metadata.md`, `docs/proofs.md` | AGENTS.md: original PRODUCT + RULES verbatim, built flow, repo map, pre-commit checks; README: global pitch + honest benchmark + Phase 4 section; repo description/topics for the owner to apply; this section |

Final results on the final code:

| environment | command | result | exit | log |
| - | - | - | - | - |
| Local Windows `.venv` (Python 3.12.1, FastAPI 0.168.5, uvicorn 0.58.0) | `.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"` | **Ran 332 tests in 459.803s … OK** (0 skipped) | **0** | `runs/local_tests_phase4.log` |
| Local plain `py -3` (Python 3.12.1, no FastAPI) | `py -3 -m unittest discover -s tests -p "test_*.py"` | **Ran 217 tests in 11.757s … OK (skipped=115)** | **0** | `runs/py3_tests_phase4.log` |
| Sprite `fierce-amber-dragon` (Python 3.14.8) | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | **Ran 332 tests in 34.065s … OK** | **0** | `runs/sprite_tests_phase4.log` |
| Volume + adversarial harness | `./.venv/Scripts/python.exe volume_test.py --out-dir runs` | **1000/1000 PASS, 0 failed** — 2026-12-29T03:27:45Z, seed 20261228 — R 300, M 110, K 120, S 130, A 160, I 120, P 60 | **0** | `runs/volume_phase4.log`, `runs/volume_test_20261229T032745Z.{json,csv}` |

The 115 skipped tests on plain `py -3` are the FastAPI-dependent web classes:
99 from Phases 2–3 + `PendingApprovalsTests` 8 + `EvidenceSearchTests` 8. The
332-test count is 305 + 27 new tests (217 pure unit tests on plain `py -3`).

What the 27 new tests cover (test names in `tests/test_phase4.py`):

| area | tests |
| - | - |
| 1. CI + docs | `test_github_actions_workflow_runs_offline_tests_and_volume` (file exists; has `pull_request:`, `push:`, `workflow_dispatch:`, `permissions:`, Python `"3.12"` and `"3.14"`, `pip install -r requirements.txt`, the unittest discover line and `python volume_test.py --out-dir runs`; none of `OGASAID_PASSCODE`, the five gateway env names, `secrets.`, `conn_`, `ghp_`, `sk-`, `Bearer`), `test_agents_md_keeps_rules_and_drops_the_kill_test_only_brief` (all 10 rule lines verbatim incl. "Report exact pass/fail counts and exit codes. Masked exit is unknown."; no "TASK NOW: KILL TEST ONLY" / "FULL FLOW (do not build yet)"; mentions `docs/proofs.md` and the workflow), `test_readme_keeps_validation_wording_and_states_pinecone_honestly` (exact validation sentence; `hit@1`, `hit@3`, `not evidence that Pinecone is better`, `small builders`, `Nigerian`) |
| 4. Confusing-BOQ benchmark helpers | `test_confusing_boq_has_near_duplicate_lines`, `test_targets_csv_parses_and_covers_every_case_file`, `test_targets_csv_rejects_bad_input` (missing row, line 99, `abc`, unknown case file, missing `target_lines` column, missing file → `ConfigError`), `test_hit_at_1_and_hit_at_3_differ_when_target_is_second` (mocked keyword puts the target second, mocked Pinecone first → keyword hit@1 False / hit@3 True, Pinecone hit@1 True, primary flags), `test_miss_outside_top3_and_empty_control`, `test_offline_project_scoped_run_uses_prefixed_documents_and_filter` (`main()` with fake HTTP: upsert `_id` `bench-test-1:1` + `project_id`, search body filter `{"project_id": {"$eq": "bench-test-1"}}`, report `project_id` / `targets_source` / `primary`, 20 documents upserted), `test_bad_project_id_is_a_config_error` (`"bad id!"` → exit 2), `test_primary_summary_is_none_without_explicit_primary_lines` |
| 3. Pending approvals summary | `test_empty_state_when_no_request_is_waiting`, `test_dashboard_lists_pending_request_with_amount_expiry_and_no_token` (what, qty, NGN 340,000.00, "Waiting — link expires 2026-12-30 09:00 UTC", link token never in the page, no `/approve/` link; home "pending approvals: 1"), `test_approval_and_rejection_leave_the_pending_list`, `test_expired_link_is_flagged_and_resend_opens_a_new_one` (clock +73 h → "Link expired 2026-12-30 09:00 UTC — open the request and press Resend link"; resend → new expiry 2027-01-02T10:00:00+00:00, old link **410**), `test_two_pending_requests_are_summed_and_counted_separately` (total NGN 425,000.00; after one is approved "1 pending approval — total NGN 85,000.00"), `test_pending_new_item_shows_custom_rate_wording` ("New item (custom rate): chandeliers (qty 2)", NGN 150,000.00), `test_pending_row_escapes_boq_text` (XSS in BOQ description escaped), `test_pending_approvals_page_is_builder_only` (anonymous **303** → `/builder/login`, empty body, no "Cement"/"pending") |
| 4. Box evidence search, builder-only | `test_builder_only_anonymous_is_redirected_without_data`, `test_lists_all_decided_evidence_and_hides_undecided_requests` (3 records: 2 approved + 1 rejected across 2 projects, 3 UTC days; "Uploaded to Box: stub-evidence.zip (Box file id 555)"; "Extra of a contract item: Cement (50kg bag) (qty 40)"; client HTML escaped; sent-only and draft requests absent; no "draft" text), `test_filter_by_project` (2 and 1 records; the results table contains only that project, the other project name appears only in the select; selected option), `test_filter_by_client_is_case_insensitive_literal_substring` ("ADA" → 2; "bola <b>" → 1 escaped; `%` → none; `_` → none; combined filter → none), `test_filter_by_date_range_in_utc` (single day, up-to, 2-day range, future → none), `test_bad_filters_are_refused_with_400_or_404` (`YYYY-MM-DD` message; reversed range message; 101-char client → 400; unknown project → 404), `test_failed_evidence_shows_sanitized_error_escaped` (error with `conn_secret9`, URL and `<script>` → `<span class='error'>Box upload failed</span>` followed by the sanitized message with `[connection]`/`[gateway]` placeholders, script escaped, raw values absent), `test_evidence_page_is_linked_from_home_and_project_dashboard` |

### 3.10 Security / private-file scan (Phase 4 build) — 2026-12-29, Offline

Scope: the 11 changed/new commit-eligible files (`AGENTS.md`, `README.md`,
`app.py`, `store.py`, `pinecone_compare.py`, `.github/workflows/tests.yml`,
`tests/test_phase4.py`, `tests/boq-confusing.csv`,
`tests/boq-confusing-targets.csv`, `docs/repo-metadata.md`,
`docs/proofs.md`), plus `git status`, `git check-ignore` and a scan of the new
`runs/` logs. Checked for: passcode literals, gateway/connector URLs and
connection ids, API key shapes (`sk-`, `AIza`, `gsk_`, `pcsk_`, `Bearer`),
PEM blocks, real approval tokens, `.env`/SQLite/real-audio files. Result:
**clean** — 0 matches for the forbidden shapes outside made-up test fixtures
(`https://gw.example/pinecone/conn_1` and `https://gw.example/x` in
`tests/test_phase4.py`; `gw.example` / `conn_secret9` / `evil.example`
fixtures quoted in `docs/proofs.md`; `tests/test_phase4.py` also uses the
existing test-only passcode constant from `test_core_web.py`). URLs in the
changed files are only the public app URL, the public repo URL, the public
GitHub API verify URL, `http://127.0.0.1`, `https://wa.me/?text=` and the
made-up `*.example` fixtures. `git check-ignore` confirms `runs/` (new
benchmark artifacts, logs and `live_check_phase4.py`) and `tests/audio-real/`
stay ignored. The workflow file contains no secret or gateway env names
(asserted by test). The new live logs (`runs/bench_confusing*.log`,
`runs/live_check_phase4.log`, `runs/sprite_tests_phase4.log`) contain no
gateway URL, `conn_` id, passcode, approval token or cookie when scanned with
the same patterns as the source files (the live check prints only statuses,
markers and counts by design).

### 3.11 GitHub Actions CI — 2026-12-29, GitHub-hosted runner (offline tests)

Workflow `.github/workflows/tests.yml`, triggered by the Phase 4 push
(`cdfe30b`), observed anonymously through the public API
`GET https://api.github.com/repos/Skylord1222A/Oga-Said-/actions/runs` (no
credentials used). Run id `52440548887`, event `push`, head `cdfe30b`,
created 2026-12-29 03:23:29 UTC, completed 03:24:22 UTC, **conclusion:
success**. Jobs (both `completed` / `success`):

| job | ran | steps that matter |
| - | - | - |
| Unit tests without the web stack (Python 3.14, no pip installs) | 03:23:37–03:23:46 UTC | checkout, setup-python, pure-stdlib unit tests (web test classes skip when FastAPI is absent) |
| Offline suite + 1000-case harness (Python 3.12, fake gateways) | 03:23:35–03:24:22 UTC | checkout, setup-python, pip install `requirements.txt`, offline test suite (FastAPI + SQLite on 127.0.0.1, fake gateways), 1000-case stubbed volume harness |

The workflow uses no secrets and no gateway env vars; the job logs were not
downloaded (anonymous API only), so the exact assertion counts are the ones
from the local runs in §3.9.

---

### 3.12 Offline adversarial proof — 100 targeted cases (`adversarial_test.py`) — 2026-12-29, Offline/stubbed

Goal: prove the Phase 3 safety fixes against targeted adversarial cases, not
volume. `adversarial_test.py` is a new, standalone, deterministic offline
harness: it imports the `volume_test.py` harness (real FastAPI app + SQLite on
`127.0.0.1`, fake voice/evidence/Pinecone, `FakeClock`), makes **no live API
calls**, needs no env vars, and writes `runs/adversarial_test_<UTC>.json/.csv`
(one row per case: id, category, description, PASS/FAIL, detail). Exactly 100
unique cases are generated across nine categories (ids `D0001`..`T0007`):

| cat | count | what the cases check |
| - | - | - |
| D — double billing / concurrent drafts | 15 | rules: total 150 within BOQ 200 is `IN_SCOPE`, total 250 prices only the 50 excess, total 250 after 50 approved extra is `IN_SCOPE`, total 300 vs covered 250 prices 50; fresh totals original 905,025,500 kobo / 0 extras / new contract sum; web: approve total 250 → NGN 425,000.00 and ledger; duplicate total after approval → **409 Price changed**, draft refreshed to `IN_SCOPE` 0, no link; legacy stale second link → **409 Not approved — the price changed**, link cancelled unused, only first charged; total 260 after 50 approved → 10 excess; rejected or still-pending 50-bag extra does not cover a later total; edit approved → 409; custom rate on `MORE_OF_ITEM` → 409; send approved → 409; send `IN_SCOPE` → 409 |
| P — Pidgin removal / change | 11 | removal actions "comot 5 bags of cement", "no need the 5 bags", "we no need am again", "change am to 10 bags", "make we no buy five bags", "we go use five bags less" → `UNSURE`, no amount, not sendable, "in the action"; removal transcripts "Forget the five bags of cement", "Oga say we no add two sockets again", "return the 5 bags of cement" → `UNSURE`, "in the transcript"; Pidgin add wording ("Oga say make we add 20 bags") with unknown quantity type → `MORE_OF_ITEM` with a builder-review note; web card: transcript "Comot 5 bags of cement please" → `UNSURE`, send 409, no link |
| S — synonyms / trade slang | 11 | "sockets" → Socket outlet at BOQ rate; "POP cornice" → POP ceiling cornice (12.5 × 6,500.00 = 8,125,000 kobo); "wall sockets"; "power point" / "socket outlets"; POP cornice ↔ POP ceiling cornice both directions; "POP cornice" does NOT match plain POP ceiling; "parlour" / "parlour sockets" / "sitting room" / "lounge" / "parlour tiles" map to Living room lines; negative list: sharp sand≠sand, wall tiles≠floor tiles, 40kg cement≠Cement (50kg bag), aluminium sheets≠roofing sheets, sockets≠cement |
| U — units | 12 | aliases accepted: `pcs`, `nos`, `each`, `nr`, `No` (piece), `sqm` (m2), `tons` (tonne), `cum` (m3); plural note units (lengths, boxes, trips, bags) against BOQ line units; mismatches → `UNSURE` "unit mismatch": cement in kg vs bag, blocks in bag vs piece, and a stated total in kg is refused rather than priced as excess |
| L — expired / replayed links | 14 | valid GET shows Approve/Reject and records nothing; GET at exactly 72 h → **410** expired; expired POST → 410, nothing changed, no evidence; 71 h 59 m still valid → POST 200 + one evidence call; replayed POST → **410 Already decided**, no new evidence, `used_at` unchanged; replayed GET → 410; opposite decision on used link → 410, status stays approved; reject then replay → 410, stays rejected; resend cancels old link (GET/POST 410) and new link works once; unknown token GET/POST → 404, real link unaffected; invalid decision → 400; blank / 101-char name → 400; shared audio: 200 before decision, 410 after approval; receipts 409 before decision, 200 text + PDF after |
| C — CSRF | 12 | login sets `oga_session` + `oga_csrf` and the page embeds the token; POST with no token / wrong token / another session's token → **403**, no project created; raw multipart BOQ upload without token → 403, nothing staged; raw multipart voice upload without token → 403, no gateway call, no row; **all 12 builder POST routes** without a token → 403 and nothing changed (session survives); anonymous POSTs (projects, logout, send) → 401; valid session without the csrf cookie → 403 "missing or expired"; tampered csrf cookie → 403; re-login rotates both cookies (old token 403, new token 303); logout 303 then replay of old session+cookie → 401 |
| G — gateway sanitization | 11 | `sanitize_text`: connector URL → `[gateway]`, `conn_` id → `[connection]`, body after `HTTP 502:` dropped; IPv4 / `*.internal` / `localhost` → `[address]`; `Bearer` and `api_key=` redacted, raw JSON cut; idempotent, empty-safe, 300-char cap and `limit=`; `GatewayError` sanitizes its own message; `/try` gateway error → **502** masked page, no leak, no leftover temp audio, nothing stored; builder upload gateway error → 502 masked page, no row; Pinecone search failure → keyword fallback, masked reason in DB and on the card; Box evidence exception → decision still 200, error masked in DB/page/card, "Evidence: failed"; Box helper error string masked on the decision page; a raw URL planted in the DB `search_fallback` is re-masked on the review card |
| A — audio-share off / on | 7 | review card: optional `share_audio` checkbox, "off by default", "written transcript is never shown to the client"; send without share → page says the voice note is not shared, row `audio_share=0`; off link: no `/audio` element, no transcript, audio GET **404** "No voice note is shared on this link."; send with `share_audio=1` → page/row/card say the client can play; on link: client page embeds `/approve/<token>/audio`, audio GET 200 with the exact stored bytes, transcript absent; resend keeps sharing on (old link/audio 410, new audio 200 same bytes); resend of an off link stays off (no `/audio`, audio GET 404, old link 410) |
| T — pending-total refusal | 7 | second total 250 on the same BOQ line → **409 Send refused** ("already waiting for the client&#x27;s decision on BOQ line 1; only one total-quantity request per BOQ line can be waiting at a time"), stays draft, 0 links, first link intact; resend of a total link while another total on the same line waits → **409 Resend refused**, legacy link untouched; slot freed after client rejection → second total sends; slot freed after 72 h expiry → second total sends (old link 410); **concurrent** `store.send_request` on two total drafts from two connections (threading barrier) → exactly one ok + one conflict, 1 sent, 1 link; a total on a different BOQ line (600 blocks, excess 100 = 3,505,000 kobo) is allowed while line 1 waits; an additional (non-total) request on the same line is allowed while a total waits |

Final result (log `runs/adversarial_phase5.log`):

```
Oga Said adversarial proof (offline/stubbed; no live API calls)
Date (UTC): 2026-12-29T03:58:04Z
  D: 15/15 passed (0 failed)
  P: 11/11 passed (0 failed)
  S: 11/11 passed (0 failed)
  U: 12/12 passed (0 failed)
  L: 14/14 passed (0 failed)
  C: 12/12 passed (0 failed)
  G: 11/11 passed (0 failed)
  A: 7/7 passed (0 failed)
  T: 7/7 passed (0 failed)
TOTAL PASSED: 100/100 | FAILED: 0 | unique_ids: True
ADVERSARIAL TEST: PASS
EXIT CODE: 0
```

Artifacts: `runs/adversarial_test_20261229T035804Z.json` (run_at_utc
2026-12-29T03:58:04.790652+00:00, target_cases 100, total 100, passed 100,
failed 0, exit_code 0) and `.csv` (100 rows). Hashes in §6.

First harness run (03:54:50 UTC): **93/100, exit 1** — artifacts
`runs/adversarial_test_20261229T035450Z.json/.csv` (kept; the 93/100 console
log was overwritten by the passing rerun). All seven failures were **mistakes
in the new harness's expectations, not app bugs**; no app code changed:

- `G0005` expected `[gateway]` in a `GatewayError` message whose raw text put
  the URL *after* `HTTP 502:` — the sanitizer drops everything after the HTTP
  code first, so the URL was removed entirely and no `[gateway]` placeholder
  appeared (no leak). The case now puts the URL before the code and asserts
  `[gateway]`, `HTTP 502` and no leak.
- `G0008` and `G0011` expected trailing free-text (`provider-body-search-leak`,
  `provider-planted-leak`) after a URL/IP to be removed, but `sanitize_text`
  removes URL/address/connection/secret shapes and bodies that follow an HTTP
  code or JSON brace, not arbitrary trailing words. The fixture texts now put
  the provider body behind `HTTP 502:` like the real gateway errors, and the
  cases assert no leak.
- `T0001` and `T0002` searched the 409 page for `client's`, but the page
  HTML-escapes the apostrophe (`client&#x27;s`); the assertion now matches the
  escaped form (the refusal itself was correct).
- `T0006` and `T0007` reused a builder session created before `T0004`
  advanced the `FakeClock` by 72 h, so the upload was refused 401 (expired
  session, as designed). Both now log in a fresh builder after the clock
  jump.

No bug was found in the app by this harness; the app code
(`app.py`, `store.py`, `rules.py`, `gateway.py`, `pinecone_compare.py`) is
byte-identical to the Phase 4 deploy (SHA-256 parity in §3.13).

---

### 3.13 Phase 5 proof build — suites + 1000-case rerun + secret scan + deploy status — 2026-12-29, Offline

All runs use fake/stub gateways and temp SQLite on `127.0.0.1`; no live API
calls are made. **No app code changed in Phase 5.** What the Phase 5 commit
adds is proof material only: `adversarial_test.py` (new, standalone offline
harness, §3.12), the made-up benchmark fixtures `tests/boq-phrases-50.csv`,
`tests/boq-phrases-50-cases.json`, `tests/boq-phrases-50-targets.csv` (§2.18),
`README.md` and this file. The app code tested is the Phase 4 commit
`dab2237f7be90a3ee3c2c90a46dd9416ed1840cd` (what the Sprite runs).

| environment | command | result | exit | log |
| - | - | - | - | - |
| Local Windows `.venv` (Python 3.12.1, FastAPI 0.168.5, uvicorn 0.58.0) | `.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"` | **Ran 332 tests in 513.479s … OK** (0 skipped) | **0** | `runs/local_tests_phase5.log` |
| Local plain `py -3` (Python 3.12.1, no FastAPI) | `py -3 -m unittest discover -s tests -p "test_*.py"` | **Ran 217 tests in 17.582s … OK (skipped=115)** | **0** | `runs/py3_tests_phase5.log` |
| Sprite `fierce-amber-dragon` (Python 3.14.8) | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | **Ran 332 tests in 31.920s … OK** | **0** | `runs/sprite_tests_phase5.log` |
| Volume + adversarial harness | `./.venv/Scripts/python.exe volume_test.py --out-dir runs` | **1000/1000 PASS, 0 failed** — 2026-12-29T04:02:56Z, seed 20261228 — R 300, M 110, K 120, S 130, A 160, I 120, P 60 | **0** | `runs/volume_phase5.log`, `runs/volume_test_20261229T040256Z.{json,csv}` |
| Adversarial harness | `./.venv/Scripts/python.exe adversarial_test.py --out-dir runs` | **100/100 PASS, 0 failed** — 2026-12-29T03:58:04Z (§3.12) | **0** | `runs/adversarial_phase5.log`, `runs/adversarial_test_20261229T035804Z.{json,csv}` |

The 332-test count is unchanged from Phase 4 (the 100-case adversarial harness
is a standalone script, not part of `tests/`); the 115 skipped tests on plain
`py -3` are the FastAPI-dependent web classes.

**SHA-256 parity, local working tree = Sprite `/home/sprite/oga-said`** (checked
2026-12-29 04:07 UTC; `adversarial_test.py` exists only in the local repo and
was not uploaded to the Sprite — it is not app code):

| file | SHA-256 | local = Sprite |
| - | - | - |
| `app.py` | `ac4ee0c112132fa1b4cca033d41b848d5c884d9a216e6939d1d05f3da86e7587` | yes |
| `store.py` | `070bf8dd1736b7809657764b79278b5050c351e9e5646df558e04a528546d42c` | yes |
| `rules.py` | `a6c5a9b0915dd936cd7cf5d22a35660478d8b7a0d694d546173da171ae833712` | yes |
| `gateway.py` | `56bc8ff895b0302bf4528bb7880897390336e8776a260d28430bbb484cf3ceaf` | yes |
| `pinecone_compare.py` | `f35315330d1e0a428b07686bb923c515160901a3b4a8f6881b3d9efb42a2e8e9` | yes |
| `adversarial_test.py` | `86da18ad4b0918fd18357ec9061fb5c690e9c2e048daf5e758e20b68d10d28c3` | local only (not app code) |

**Deploy status.** Because no app code changed, the Sprite was **not**
redeployed and the service was **not** restarted. Read-only state check after
the runs (`systemctl show oga-said.service`):
`ActiveState=active`, `SubState=running`, `MainPID=3892`,
`NRestarts=0`, `ActiveEnterTimestamp=Tue 2026-12-29 03:07:10 UTC` — the same
process started by the Phase 4 deploy (§2.17). The live Pinecone benchmark #3
(§2.18) ran against that unchanged service.

### 3.14 Security / private-file scan (Phase 5 proof) — 2026-12-29, Offline

Scope: the changed/new commit-eligible files (`adversarial_test.py`,
`tests/boq-phrases-50.csv`, `tests/boq-phrases-50-cases.json`,
`tests/boq-phrases-50-targets.csv`, `README.md`, `docs/proofs.md`), plus
`git status`, `git check-ignore`, and the new `runs/` logs and artifacts
(`adversarial_phase5.log`, `adversarial_test_*.json/.csv`,
`phrases50_phase5.log`, `pinecone_compare_20261229T035116Z.json/.csv`,
`sprite_tests_phase5.log`, `local_tests_phase5.log`, `py3_tests_phase5.log`,
`volume_phase5.log`, `volume_test_20261229T040256Z.json/.csv`). Checked for:
passcode literals, gateway/connector URLs and connection ids, API key shapes
(`sk-`, `AIza`, `gsk_`, `pcsk_`, `Bearer`), PEM blocks, real approval tokens,
`.env`/SQLite/real-audio files. Result: **clean** — only made-up test fixtures
(`*.example` hosts, fake `conn_*` ids, fake key shapes inside the harness's
sanitizer test inputs) and no live values; the live benchmark log
(`runs/phrases50_phase5.log`) contains no `http` substring, and no log
contains a gateway URL, `conn_` id, passcode, approval token or cookie. The
new fixtures are labelled made-up in the files themselves. `git check-ignore`
confirms `runs/` and `tests/audio-real/` stay ignored; the four new
commit-eligible files are `adversarial_test.py` and the three
`tests/boq-phrases-50*` files above. Doc hashes and the §2.18 table were
cross-checked by script against `runs/phrases50_table.md` (50/50 rows
identical).

### 3.15 Audit P0/P1 fix build — suites + 1000-case + 100-case reruns — 2026-12-29, Offline

Scope: audit P0/P1 fix build (missing unit → UNSURE; transcript removal
wording overrides positive action; duplicate upload fingerprint + idempotency
key + explicit override; streaming ASGI body limit → 413; receipt expiry 72 h
after decision + "Name supplied by link holder" wording; `/try` and README
transparency; CI adversarial step). Changed: `app.py`, `store.py`, `rules.py`,
`receipt.py`, new `tests/test_audit_fixes.py` (33 tests in 10 classes, 18 of
them web tests that need FastAPI), updated
`tests/test_rules.py`, `tests/test_receipt.py`, `tests/test_submission_fixes.py`,
`tests/test_feedback_web.py`, `tests/test_phase3.py`, `volume_test.py`,
`.github/workflows/tests.yml`, `README.md`, this file.

| environment | command | result | exit | log |
| - | - | - | - | - |
| Local Windows `.venv` (Python 3.12.1, FastAPI 0.168.5, uvicorn 0.58.0) | `.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"` | **Ran 365 tests in 680.824s … OK** (0 skipped) | **0** | `runs/audit_suite_venv.log` |
| Local plain `py -3` (Python 3.12.1, no FastAPI) | `py -3 -m unittest discover -s tests -p "test_*.py"` | **Ran 232 tests in 24.583s … OK (skipped=133)** | **0** | `runs/audit_suite_py3.log` |
| Sprite `fierce-amber-dragon` (Python 3.14.8) — attempt 1 | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | **Ran 365 tests in 36.470s … FAILED (failures=1)** — `test_workflow_runs_adversarial_harness_and_no_secrets` only, because the Sprite copy of `.github/workflows/tests.yml` was still the Phase 4 workflow | **1** | `runs/sprite_audit_tests_attempt1.log` |
| Sprite `fierce-amber-dragon` — attempt 2 (after uploading the new `.github/workflows/tests.yml`, SHA-256 parity checked) | same | **Ran 365 tests in 35.956s … OK** | **0** | `runs/sprite_audit_tests.log` |
| Volume + adversarial harness | `./.venv/Scripts/python.exe volume_test.py --out-dir runs` | **1000/1000 PASS, 0 failed** — 2026-12-29T22:34:15Z, seed 20261228 — R 300, M 110, K 120, S 130, A 160, I 120, P 60, `unique_ids: True` | **0** | `runs/audit_volume.log`, `runs/volume_test_20261229T223415Z.{json,csv}` |
| Adversarial harness | `./.venv/Scripts/python.exe adversarial_test.py --out-dir runs` | **100/100 PASS, 0 failed** — 2026-12-29T22:32:13Z — D 15, P 11, S 11, U 12, L 14, C 12, G 11, A 7, T 7, `unique_ids: True` | **0** | `runs/audit_adversarial.log`, `runs/adversarial_test_20261229T223213Z.{json,csv}` |

Test count arithmetic: 332 (Phase 4/5 suite) + 33 new in
`tests/test_audit_fixes.py` = **365**. New web (FastAPI-dependent) tests: 18
(`DuplicateUploadWebTests` 6, `StreamingBodyLimitWebTests` 5,
`TranscriptOverrideWebTests` 2, `ReceiptExpiryAndWordingWebTests` 2,
`DemoTransparencyWebTests` 2, `MissingUnitWebTests` 1), so plain `py -3`
skips 115 + 18 = **133**. New non-web classes: `MissingUnitRuleTests` 5,
`StoreDuplicateUploadUnitTests` 5, `TranscriptOverrideRuleTests` 3,
`DocsAndCiStaticTests` 2. The volume and adversarial harnesses were re-run on
the fixed rules/code with the same seeds: the 1000-case volume run passed
1000/1000 and the 100-case adversarial run passed 100/100 (same case
categories as §3.12), confirming the new UNSURE / duplicate / 413 behaviour
did not regress any earlier case.

**Deviation disclosure:** the first Sprite suite run (attempt 1) exited 1 with
one failure — the workflow-file assertion in
`DocsAndCiStaticTests.test_workflow_runs_adversarial_harness_and_no_secrets`
saw the stale Phase 4 `.github/workflows/tests.yml` on the Sprite (the file
had not been uploaded in the first upload batch). The local suite and `py -3`
run were unaffected. The new workflow file was uploaded (hash in §2.19),
attempt 2 passed 365/365; the attempt-1 log is kept in `runs/` and the
deploy/restart happened only after the Sprite 365/365 pass.

### 3.16 Security / private-file scan (audit P0/P1 fix build) — 2026-12-29, Offline

Scope: all changed/new commit-eligible files (`app.py`, `store.py`,
`rules.py`, `receipt.py`, `volume_test.py`, `adversarial_test.py`,
`tests/test_audit_fixes.py`, `tests/test_feedback_web.py`,
`tests/test_phase3.py`, `tests/test_receipt.py`, `tests/test_rules.py`,
`tests/test_submission_fixes.py`, `.github/workflows/tests.yml`, `README.md`,
`docs/proofs.md`) and the audit logs/artifacts
(`runs/audit_suite_venv.log`, `runs/audit_suite_py3.log`,
`runs/sprite_audit_tests.log`, `runs/sprite_audit_tests_attempt1.log`,
`runs/audit_volume.log`, `runs/audit_adversarial.log`,
`runs/e2e_audit_live.log`, `runs/e2e_audit_live_attempt1.log`,
`runs/e2e_audit_live_attempt2.log`, `runs/e2e_audit_live_attempt3.log`,
`runs/live_check_audit.log`, `runs/volume_test_20261229T223415Z.{json,csv}`,
`runs/adversarial_test_20261229T223213Z.{json,csv}`,
`runs/e2e_submission.py`), plus `git status` and `git check-ignore`. Patterns:
passcode literals, gateway/connector URLs and connection ids (`conn_*`), API
key shapes (`sk-`, `AIza`, `gsk_`, `pcsk_`, `Bearer`), PEM blocks, real
approval tokens, `.env`/SQLite/real-audio files. Result: **clean**. The only
pattern hits are made-up fixtures and public URLs:

- `app.py` and `tests/test_feedback_web.py`: the WhatsApp share link
  `https://wa.me/?text=` (public, no secret).
- `tests/test_phase3.py` (gateway sanitizer test inputs): fake `gw.example` /
  `pc-gw.example` / `box-gw.example` hosts and fake ids (`sk-live-abcdef123456`,
  `conn_secret9`, `conn_pc77`, `conn_box7`) inside the sanitizer test strings
  only.
- `volume_test.py`: `https://gw.example/pinecone/conn_1`,
  `http://127.0.0.1:%d`, `http://evil.example` (stub/fixture).
- `tests/test_audit_fixes.py`: `http://127.0.0.1:%d` only.
- `adversarial_test_20261229T223213Z.json`: one case description mentioning a
  fake `sk-` shape as input text.
- `README.md` / `docs/proofs.md`: the public app URL
  `https://fierce-amber-dragon-cam6c.sprites.app/...`, the public GitHub API
  URL, `http://127.0.0.1`, `wa.me`, and the fake fixtures quoted above.
- Audit logs: no `conn_`, no `Bearer`, no key shapes, no passcode, no approval
  token or cookie. `runs/live_check_audit.log` contains only the public app
  URL. The E2E logs are sanitized. No `http(s)://` gateway URL appears in any
  audit log.
- `git check-ignore` confirms `runs/` and `tests/audio-real/` stay ignored.

### 3.17 CI — GitHub Actions run 52630766072 on commit 716efb3 — 2026-12-29 22:48:38–22:49:46 UTC, Offline (CI, fake gateways)

Checked anonymously via `curl https://api.github.com/repos/Skylord1222A/Oga-Said-/actions/runs`
(no credentials, no `gh` CLI). Run **52630766072** on commit
`716efb3515f9c31f633d86c5541a21b15359da58` (`refs/heads/main` = local HEAD at
push time): `status=completed`, `conclusion=success`, created
2026-12-29T22:48:38Z, updated 22:49:46Z,
`https://github.com/Skylord1222A/Oga-Said-/actions/runs/52630766072`.

| job | id | started–completed (UTC) | conclusion | steps |
| - | - | - | - | - |
| Offline suite + 1000-case harness (Python 3.12, fake gateways) | 162868271719 | 22:48:45–22:49:46 | **success** | checkout, setup-python 3.12, install dependencies, **Offline test suite** (365 tests, FastAPI + SQLite on 127.0.0.1, fake Deepgram/Gemini/Box/Pinecone), **1000-case stubbed volume harness**, **100-case targeted adversarial harness** (new step in `.github/workflows/tests.yml`) — all success |
| Unit tests without the web stack (Python 3.14, no pip installs) | 162868271282 | 22:48:59–22:49:12 | **success** | checkout, setup-python 3.14, pure-stdlib unit tests (web classes skip) |

No secrets or gateway env vars are configured in CI; the workflow uses fakes
only. The CI run itself produces no local artifact (the polling log
`runs/ci_audit.log` holds only timestamps and the anonymous API status).

### 3.18 Submission-blocker fix build — suites + 1000-case + 100-case reruns — 2026-12-30, Offline

Scope: submission-blocker fix build. Changed: `rules.py` (added spoken removal
wording "no go use", "no charge", "cut … from" for the transcript and the
action → UNSURE / no amount / not sendable, alongside the existing
remove/change phrases; added the large-quantity guard: a quantity more than
20× the BOQ line quantity — or, for a stated total, more than 20× the covered
quantity — → UNSURE with no amount, no rate, `sendable=false` and the note
"Unusually large quantity: confirmation required from the builder before
sending."); new `tests/test_submission_blockers.py` (8 tests in 3 classes:
`RemovalPhraseRuleTests` 3, `LargeQuantityRuleTests` 3, `SubmissionBlockerWebTests`
2 web tests); `README.md`, `docs/proofs.md`, `docs/repo-metadata.md`. No other
app code changed.

| environment | command | result | exit | log |
| - | - | - | - | - |
| Local Windows `.venv` (Python 3.12.1, FastAPI 0.168.5, uvicorn 0.58.0) | `.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py"` | **Ran 373 tests in 438.705s … OK** (0 skipped) | **0** | `runs/suite_venv_20261230T005747Z.log` |
| Local plain `py -3` (Python 3.12.1, no FastAPI) | `py -3 -m unittest discover -s tests -p "test_*.py"` | **Ran 238 tests in 32.558s … OK (skipped=135)** | **0** | `runs/suite_py3_20261230T005747Z.log` |
| Sprite `fierce-amber-dragon` (Python 3.14.8) | `.venv/bin/python -m unittest discover -s tests -p "test_*.py"` | **Ran 373 tests in 37.753s … OK** | **0** | `runs/sprite_blockers_tests.log` |
| Volume harness | `./.venv/Scripts/python.exe volume_test.py --out-dir runs` | **1000/1000 PASS, 0 failed** — 2026-12-30T00:56:11Z, seed 20261228 — R 300, M 110, K 120, S 130, A 160, I 120, P 60, `unique_ids: True` | **0** | `runs/volume_20261230T005401Z.log`, `runs/volume_test_20261230T005611Z.{json,csv}` |
| Adversarial harness | `./.venv/Scripts/python.exe adversarial_test.py --out-dir runs` | **100/100 PASS, 0 failed** — 2026-12-30T00:57:42Z — D 15, P 11, S 11, U 12, L 14, C 12, G 11, A 7, T 7, `unique_ids: True` | **0** | `runs/adversarial_20261230T005401Z.log`, `runs/adversarial_test_20261230T005742Z.{json,csv}` |

Test count arithmetic: 365 (audit P0/P1 build suite) + 8 new in
`tests/test_submission_blockers.py` = **373**. New web (FastAPI-dependent)
tests: 2 (`SubmissionBlockerWebTests`), so plain `py -3` skips 133 + 2 = **135**
and runs 238. New non-web tests: `RemovalPhraseRuleTests` 3 and
`LargeQuantityRuleTests` 3 (6 rule tests: the three removal transcripts, the
three removal action wordings, positive controls "add five bags" NGN 42,500.00
and "fifteen extra boxes" floor tiles NGN 270,000.00, the 10-million additional
and total cases, and the 4,000/4,001 boundary plus normal totals). The web
tests confirm a removal-phrase card is `UNSURE`, not sendable, shows no
NGN 340,000.00, send answers **409 not sendable (UNSURE)** and no link row is
created; and a 10-million card is `UNSURE` with "unusually large", no
NGN 85,000,000,000.00, send 409 and no link row. The volume and adversarial
harnesses were re-run on the new rules with the same seed: 1000/1000 and
100/100, so the new UNSURE rules did not regress any earlier case (every
existing fixture is at most 6× its BOQ line quantity, below the 20× guard).
The new rules were run in the Sprite suite before the service was restarted
(§2.21).

### 3.19 Security / private-file scan (submission-blocker fix build) — 2026-12-30, Offline

Scope: all changed/new commit-eligible files (`rules.py`,
`tests/test_submission_blockers.py`, `README.md`, `docs/proofs.md`,
`docs/repo-metadata.md`) and the new logs/artifacts
(`runs/suite_venv_20261230T005747Z.log`, `runs/suite_py3_20261230T005747Z.log`,
`runs/sprite_blockers_tests.log`, `runs/volume_20261230T005401Z.log`,
`runs/adversarial_20261230T005401Z.log`, `runs/live_check_blockers.log`,
`runs/volume_test_20261230T005611Z.{json,csv}`,
`runs/adversarial_test_20261230T005742Z.{json,csv}`), plus `git status` and
`git check-ignore` (`runs/` and `tests/audio-real/` confirmed ignored).
Patterns: passcode literals/assignments, gateway or connector URLs and
connection ids (`conn_*`), API key shapes (`sk-`, `AIza`, `gsk_`, `pcsk_`,
`ghp_`), `Bearer`, PEM blocks, `.env`/SQLite/real-audio files, and every
`http(s)://` URL. Result: **clean**. The only pattern hits are pre-existing
benign fixtures and public URLs:

- `README.md`: the public app URLs
  `https://fierce-amber-dragon-cam6c.sprites.app/builder/login` and `/try`.
- `docs/repo-metadata.md`: the public GitHub API repo URL.
- `docs/proofs.md` (unchanged lines from earlier builds): public app/GitHub
  URLs, `127.0.0.1` test hosts, `wa.me`, the sanitizer test inputs
  (`gw.example`, `conn_secret9`, `Bearer sk-live-abcdef123456`), and the
  placeholder `OGASAID_PASSCODE='choose-a-passcode'` in §5.2.
- `rules.py`, `tests/test_submission_blockers.py` and every new log/artifact:
  **zero** hits (the new logs and artifacts contain no URL at all — the live
  check log prints paths only, and no gateway host, key shape, `Bearer`,
  passcode or approval token appears in any of them).
- `gh` is still not installed in the build environment (`NO_GH`), so the repo
  description/topics in `docs/repo-metadata.md` remain prepared, not applied.

---

### 3.20 CI — GitHub Actions run 52650835393 on commit e3da22c — 2026-12-30 01:01:04–01:02:20 UTC, Offline (CI, fake gateways)

Checked anonymously via `curl https://api.github.com/repos/Skylord1222A/Oga-Said-/actions/runs`
(no credentials, no `gh` CLI). Run **52650835393** on commit
`e3da22c950e25a87e3ef37b14fa3ce53b1a37f70` (`refs/heads/main` = local HEAD at
push time, event `push`): `status=completed`, `conclusion=success`, created
2026-12-30T01:01:04Z, updated 01:02:20Z,
`https://github.com/Skylord1222A/Oga-Said-/actions/runs/52650835393`.

| job | id | started–completed (UTC) | conclusion | steps |
| - | - | - | - | - |
| Offline suite + 1000-case harness (Python 3.12, fake gateways) | 162935411795 | 01:01:11–01:02:19 | **success** | checkout, setup-python 3.12, install dependencies, **Offline test suite** (373 tests, FastAPI + SQLite on 127.0.0.1, fake Deepgram/Gemini/Box/Pinecone), **1000-case stubbed volume harness**, **100-case targeted adversarial harness** — all success |
| Unit tests without the web stack (Python 3.14, no pip installs) | 162935412282 | 01:01:18–01:01:28 | **success** | checkout, setup-python 3.14, pure-stdlib unit tests (web classes skip) |

No secrets or gateway env vars are configured in CI; the workflow uses fakes
only. The CI run itself produces no local artifact (the polling log
`runs/ci_blockers.log` holds only timestamps and the anonymous API status; its
hash is in §6). A docs-only follow-up commit added this record to the README
and this file; its own CI run was checked the same way after pushing.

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
| 2 | config/setup error (missing `PINECONE_GW`, invalid `--project-id`, bad/missing `--targets-csv`); no calls made |
| 3 | gateway error or documents not searchable before `--ready-timeout`; no report |

`volume_test.py`

| code | meaning |
| - | - |
| 0 | ran; all 1000 cases passed (`VOLUME TEST: PASS`) |
| 1 | ran; one or more cases failed (`VOLUME TEST: FAIL`); failures listed with case IDs, JSON/CSV artifacts written |
| 2 | config/setup error (FastAPI/uvicorn missing in the interpreter, setup exception), or generated case count ≠ 1000 / duplicate IDs |

`adversarial_test.py`

| code | meaning |
| - | - |
| 0 | ran; all 100 targeted cases passed (`ADVERSARIAL TEST: PASS`) |
| 1 | ran; one or more cases failed (`ADVERSARIAL TEST: FAIL`); failures listed with case IDs, JSON/CSV artifacts written |
| 2 | config/setup error (FastAPI/uvicorn missing in the interpreter, setup exception), or generated case count ≠ 100 / duplicate IDs |

`killtest.py --check-config` exits 0 when config is complete (no API calls),
2 when something is missing.

---

## 5. Reproduction

### 5.1 Offline tests (no network, no env vars needed)

```bash
py -3 -m venv .venv
./.venv/Scripts/python.exe -m pip install -r requirements.txt
./.venv/Scripts/python.exe -m unittest discover -s tests -p "test_*.py" -v   # 373 OK, exit 0
py -3 -m unittest discover -s tests -p "test_*.py"                            # 238 OK, 135 skipped, exit 0
./.venv/Scripts/python.exe volume_test.py --out-dir runs                      # 1000/1000 PASS, 0 failed, exit 0
./.venv/Scripts/python.exe adversarial_test.py --out-dir runs                 # 100/100 PASS, 0 failed, exit 0
```

(The counts in the comments are for the submission-blocker fix build,
2026-12-30: 365 + 8 new tests = 373, and 133 + 2 new web tests = 135 skipped on
plain `py -3`. Earlier builds: the audit P0/P1 fix build gave 365 / 232 + 133
skipped, Phase 4/5 gave 332 / 217 + 115 skipped, the final pre-submission
fixes build gave 280 / 195 + 85 skipped, the builder-feedback build of
2026-12-28 gave 245 / 182 + 63 skipped, and Phase 3 gave 305 / 206 + 99
skipped, as listed in §1 and §3.1–§3.9, §3.13, §3.15, §3.18.)

On Linux/Sprite the same is `python3 -m venv .venv && .venv/bin/python -m pip
install -r requirements.txt && .venv/bin/python -m unittest discover -s tests -p
"test_*.py"` for the unit suite, and `.venv/bin/python volume_test.py --out-dir
runs` for the 1000-case offline/stubbed volume + adversarial harness (writes
`runs/volume_test_<UTC>.json` and `.csv`; no network, no env vars needed,
deterministic seed `20261228`).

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

### 5.5 Pinecone comparison (project-scoped benchmark; legacy path)

Requires the `oga-said-boq` document index (schema field `text`, full-text
search, no embedding model) and `PINECONE_GW`.

Project-scoped benchmark #2 (20 near-duplicate made-up lines, explicit
targets, documents upserted with `_id = "<project_id>:<line_no>"` and
`project_id` metadata, every search filtered to that project):

```bash
.venv/bin/python pinecone_compare.py \
  --boq tests/boq-confusing.csv \
  --cases-json runs/killtest_20261227T001607Z.json \
  --targets-csv tests/boq-confusing-targets.csv \
  --project-id bench-confusing-20261229 --out-dir runs ; echo "exit=$?"
```

Project-scoped benchmark #3 (50 made-up phrases, 50-line made-up BOQ, explicit
targets + primary; the cases JSON is committed as `tests/boq-phrases-50-cases.json`
and is labelled made-up — no voice recordings; use a fresh `--project-id`
per run or `--skip-upsert` for a read-only rerun):

```bash
.venv/bin/python pinecone_compare.py \
  --boq tests/boq-phrases-50.csv \
  --cases-json tests/boq-phrases-50-cases.json \
  --targets-csv tests/boq-phrases-50-targets.csv \
  --project-id bench-phrases-50-20261229 --out-dir runs ; echo "exit=$?"
```

`--cases-json` is the saved kill-test JSON (private run artifact, git-ignored
`runs/`; no new Deepgram/Gemini calls are made). Use a fresh `--project-id`
per run or `--skip-upsert` for a read-only rerun; a bad project id or a bad
targets CSV exits **2** before any call.

Legacy project-less path (benchmark #1, 8-line `tests/boq-demo.csv`, document
ids `"1".."8"`, unfiltered search — reproduces the 2026-12-27 run on an index
that holds only those documents; on the live index, which now also holds
project-scoped `<project_id>:<line_no>` documents, the unfiltered search
would mix them in, so use the project-scoped command above):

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

The builder-feedback E2E script lived in `runs/e2e_feedback.py` (git-ignored,
not committed; reads `OGASAID_PASSCODE` from the environment and prints no
passcode, approval token or gateway URL). It performs: login → create project
with company name → build an `.xlsx` from `tests/boq-demo.csv` → upload for
preview (assert 0 saved) → confirm 8 lines → wait 30 s → upload
`tests/audio-real/case01.m4a` → check the `MORE_OF_ITEM` row and review card →
edit draft to a custom item → price with rate + fee → edit back → Send → check
the WhatsApp share link → receipt before decision (409) → GET approval page
(branded, must not approve) → POST approve → check receipts (`.txt`/`.pdf`) →
check contract totals → replay GET/POST (410). Its sanitized output is in
`runs/e2e_feedback.log` and summarised in §2.10.

The pre-submission fixes E2E script lived in `runs/e2e_submission.py`
(git-ignored, not committed; same sanitized pattern: reads secrets only from
env, masks passcode, Box folder name/path, Box folder id, gateway URLs,
`/approve/<id>` links and `conn_` ids before printing). It was first dry-run
against a local stub server (`runs/_stub_server_e2e.py`, fake voice/evidence,
`PINECONE_GW=""`) to check all 60 assertions without live quota, then run on
the Sprite. It makes three live voice calls (case01, case05 on the builder
side, case05 on `/try`), uses the same 5-line BOQ as the live project (NGN
3,168,000.00), and runs 60 checks: `/try` anon page + login link → CSV preview
(0 saved) + confirm → case01 `MORE_OF_ITEM` NGN 37,000.00 Pinecone → transcript
edit to removal wording (`UNSURE`, "in the transcript") → 5001-char transcript
rejected 400 → restore → Send → resend (old link 410 GET/POST) → client page
(brand, hidden transcript/reason, audio block, name required, audio 200
`audio/mp4`, tampered token 404) → approve as "Ada Client" → receipts, Box zip,
replay 410, dashboard → case05 `MORE_OF_ITEM` NGN 247,500.00 → action removal
wording `UNSURE` ("in the action") → transcript "we no need…" (`UNSURE`) →
transcript "comot…" (`UNSURE`, "comot" in reason) → restore → item "tiles"
45 total (`UNSURE`, "matches 2 BOQ lines") → pick 99 → 400 → pick 3 → excess 5
= NGN 82,500.00 draft → sockets "10 total" → `IN_SCOPE` NGN 0.00, send 409 →
"12 total" → excess 2 = NGN 37,000.00 → Send → approve → Box zip → dashboard
3,168,000.00 + 74,000.00 = 3,242,000.00 → `/try` POST case05 NGN 270,000.00,
no cookie, no DB rows, temp files removed. Its sanitized output is in
`runs/e2e_submission.log` and summarised in §2.13. Attempt 1 of the live run
returned a transient 502 on the first voice upload and its output was not
retained (see §2.13).

For the financial-correctness + judge-demo build the same
`runs/e2e_submission.py` was extended to **83 checks** (sanitized pattern
unchanged) and dry-run against the local stub server
(`runs/_e2e_submission_stub.py`, regenerated from the script with local
Windows paths, fake voice/evidence, keyword search) — 83/83 before the live
runs. It was then run three times on the Sprite (§2.15): live voice calls
were `case01.m4a` (request 1), `case05.m4a` (request 2), `case01.m4a` again
(request 3), `case05.m4a` once on `/try` upload, and the built-in sample clip
on `/try`; two Box uploads. Sanitized outputs:
`runs/e2e_submission_p3.log` (clean attempt 3),
`runs/e2e_submission_p3_attempt1.log`, `runs/e2e_submission_p3_attempt2.log`.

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
| `volume_test_20261227T232604Z.json` | `6df07609358e2de79b7935db314e2f664288f59354d8945d1640c5982d983c34` |
| `volume_test_20261227T232604Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` |
| `volume_test_20261228T011534Z.json` | `bbeb1a30a58659ea57d845a5fcebe63320d4a733f0f1306669ef549f91b73194` |
| `volume_test_20261228T013607Z.json` | `c681ac92cf8e9ec569504e72e321fc01d34b199291ba3d8b373b2609eee6d803` |
| `volume_test_20261228T013607Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` |
| `volume_test_feedback_final.log` | `cde04383c798d822fd2e4910ff223ae3010a4798407660320ede73ec11cbd610` |
| `full_suite_venv.log` | `1148147555ff36ed62551b87cf919565fc1a41e78a50237f3f589ac76edffebf` |
| `full_suite_py3.log` | `9195f83c389611aa1ef3aeabb7313ea572ef694cae0633e57afc45fcff87aa68` |
| `e2e_feedback.log` | `0f7841bdffce0f1fd5c801a10f2129249554ab0ef000766c68def346a7b8177e` |
| `volume_test_20261229T011911Z.json` | `2af9f519cceaff5e7bf1d93133124a80c415ff50f0a8aea39bdc2a4e4e10da4b` |
| `volume_test_20261229T011911Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` |
| `volume_test_submission_final.log` | `7506d6e9b5e87f893dc6fb2dcd0ec827d953690b6a69b04bb2777f85828f86ef` |
| `full_suite_venv_submission_final.log` | `4beb454265f1bd3916165b8cdbad561a486fbc27a5aeb68295c3e2115b6f2d15` |
| `full_suite_py3_submission_final.log` | `0fe2d6c48c08eecfe06f54259717fddaa5c4851deb6b939602803368286cb035` |
| `e2e_submission.log` | `4d59bd9d4fdabfaa1ef588f0c435971f919f835a510a68069c75cb191a0ea109` |
| `e2e_submission_p3.log` | `59d07ac81deb3bbfbd2ad54500e103000f7a96cc99e694a4575bc57070d90d5c` |
| `e2e_submission_p3_attempt1.log` | `6dd9a69101dd129bec17d3d911636020fb052966e1621a1462e148b24c6798fb` |
| `e2e_submission_p3_attempt2.log` | `fe027651100a6cd447a1faee6455971cba546effc81aaf09baa804c2a4c60dd7` |
| `volume_test_20261229T022549Z.json` | `43320ad80be243f890941422dcb8b42a45173d6dc4f223260c52115f4a8ce2b8` |
| `volume_test_20261229T022549Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` |
| `volume_test_20261229T024743Z.json` | `2c6baf3ab6579060e856fd571bbd03012696dc2a34457a7ce00510ac6973136d` |
| `volume_test_20261229T024743Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` |
| `volume_test_phase3_prefix.log` | `5c73937e44ed75f818686aeb0e23c95edf9b7dee3021508e853e546f50a932e0` |
| `volume_test_phase3_final.log` | `08536572922055b77207b5afdf9e9615bfae56528eb863eef2fb9bc49fa97dd4` |
| `full_suite_venv_phase3_prefix.log` | `a75a2b38f1b4c7f432087dc80a4760a35eb1013a8fc2c9587e06d3aec012c037` |
| `full_suite_venv_phase3_final.log` | `20223699a4123b7dc58015eaa0f569f0d50452064cee17dee23063fd6c16df40` |
| `full_suite_py3_phase3_prefix.log` | `7afbbc25fe6dfd26c00f8c9e898b77c5980495e8ed4585f8cb628ce524bc499a` |
| `full_suite_py3_phase3_final.log` | `bc6297f0c1095734295b9917e58997d1558eb7a3fa3fa59bf14c41ee26506054` |
| `phase3_module_recheck.log` | `57396474566e7720842b1550a8b86c462bb318a30376be723f6a8969240aa206` |
| `pinecone_compare_20261229T030806Z.csv` | `1963827cc33b6102c36c72f8701ad1ebd0fa2c7bd17b8f1ed81135dc83bf98e6` |
| `pinecone_compare_20261229T030806Z.json` | `07c0901ca973d26a5838875994fd5746c37a71678d227bca51beed64aae147d0` |
| `bench_confusing.log` | `07e4c588c736d3bb52810fa9dd90cb6fe9816fda789db499400d5ce5c4b9bcb8` |
| `bench_confusing_attempt2.log` | `2ad008dc65505dbfe65330e9d7f60db5fd532f057d95bc156657ea3bbbe79719` |
| `live_check_phase4.py` | `ad5a7c25b80134ec03b4512b0b50f8df98356558f15e6c4b30ba5807d4d656ac` |
| `live_check_phase4.log` | `a1bcc0def7e665ccab5429fab8e8b742245304022b3addf6bddf81aa993184ef` |
| `sprite_tests_phase4.log` | `c74cc7e0718efb7e52c6f89bfcd8145a545d75aec824b0e25ae2c5e8afb4f135` |
| `local_tests_phase4.log` | `f97d5990f7b321c4ccfc9b912dfb6205655f17d22a24755c03be4a7cd2a38ce5` |
| `py3_tests_phase4.log` | `9756556bc253efec0923f0b2e1bf65db2eb4d8ec5771643b68a306ce3091c697` |
| `volume_phase4.log` | `7693c91c4d9f832c5383d21f35bbbfcfbdee906e8a48520463049f1f394f6c7f` |
| `volume_test_20261229T032745Z.json` | `6770add122d1e1af00ce10eb3b363ce26d5874ddf2a05eabb500b74b42377936` |
| `volume_test_20261229T032745Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` |
| `pinecone_compare_20261229T035116Z.csv` | `1bd306aabde376328de54d23013c926530ff4ddbc087aea91442bad9c482ac02` |
| `pinecone_compare_20261229T035116Z.json` | `6514e4c96e581ac525e1dc09d38f1d0c28e64a7053452f34f96081eaabae4150` |
| `phrases50_phase5.log` | `f93266c72477b9a821113224ea17c20114e2a85eeaee1ea05c4240862a8e9f10` |
| `adversarial_phase5.log` | `15f4a5f90389016d64deca88aa8bf7df1b3ecb2340f38a646c6dab9a2addd2c6` |
| `adversarial_test_20261229T035804Z.json` | `5fb2404d1eeae060d98bd7e0f6b72457c97da53f39715fbcc3f543db7703ea4f` |
| `adversarial_test_20261229T035804Z.csv` | `07f98e0859bdfa79fc470f21effec123b0e1d72e5e0c51e5d455d3fdc5d864f0` |
| `adversarial_test_20261229T035450Z.json` (first run, 93/100) | `aa2b7f88ca75385475101d7bdc256fcd2cc928ebb17f1de5eb35670c62a82ef3` |
| `adversarial_test_20261229T035450Z.csv` (first run, 93/100) | `6c1547be5636760d976201f53055bc3534b16f3ac12006e60fb4f9124455acc0` |
| `sprite_tests_phase5.log` | `fd296853f9b8eeea3160d8e512051c81ebaadab0b2c9420447288febd60537c2` |
| `local_tests_phase5.log` | `75d6b652645546180e63a28fd2812177e1d1bddd87083304d3d3f7cc809d68a1` |
| `py3_tests_phase5.log` | `5707c6e78482d127f9067c0ff95c79970329680693c8eb09f805472559c52fc9` |
| `volume_phase5.log` | `a693511542c0440cf64b1aab1e8845e8bd06d40eceda9b3e44e6736b71c4c9d6` |
| `volume_test_20261229T040256Z.json` | `a9636b0f81428a5f986328d78dfb6b6398eae8c63c82884f7bbe8ad9f59094c6` |
| `volume_test_20261229T040256Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` |
| `audit_suite_venv.log` | `182da99c2b14653d5def8001c7f06e3dbf909b6e951c56f9721808426e72518d` |
| `audit_suite_py3.log` | `345ae5d7b2ac52552e428ed848cb34361be3497370068821877bbdaaa9a39b47` |
| `sprite_audit_tests.log` | `ee319d1c478502aa8fc4bec7b510575f22eaff03d5cafae1583d5dc0568ab3e6` |
| `sprite_audit_tests_attempt1.log` | `2efeb22db2fd3f6f6de5772a1cb7a72ce8bb4fb7706d30e1a6feb1728a64f07b` |
| `audit_volume.log` | `7dd2dd7b296f24a3bd802c69fb5df7e6dd43469708a85caf690bfb1ee3b11b7b` |
| `audit_adversarial.log` | `01c292fab9ba8b01ee997406d65100e5d86c1c1eda187fdf93b86a4eba848b96` |
| `e2e_submission.py` (audit build, git-ignored) | `6bc0cba89c030091a2c3c018ec628d3c958d3fef5ec628f41aabbaca49ab2917` |
| `e2e_audit_live.log` (attempt 4, 90/90) | `030937239ec422c2b51c33b4e72ea154f4ae03359269e9029736ddb9752e6cc3` |
| `e2e_audit_live_attempt1.log` (15/16) | `aba744b532228f1a7f6e843b873cf7bcc5250e3840b6645f06b5be6c24e40ea4` |
| `e2e_audit_live_attempt2.log` (85/90) | `027a7ca3ceff6732d54dd83cd5b8d7643243c4437251e2a3946c5d25d2b5088f` |
| `e2e_audit_live_attempt3.log` (89/90) | `b1e9a4536d548a87a99d4198b3e5f2423e306dd97ecb75c489832f1601844747` |
| `live_check_audit.log` | `d6a1935991aada35b81fd0f7f11eeeac056261541e013edbaa388c9440950966` |
| `volume_test_20261229T223415Z.json` | `5d3795c3fcc295e50104bcc775de52c61a82ec5ee29c1d4bc854ffeec2eeb2af` |
| `volume_test_20261229T223415Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` (same rows as every prior seed-20261228 run) |
| `adversarial_test_20261229T223213Z.json` | `cb3dd535e91202feeac6f4d3479fd8d59ffb822c7c0cff4ec0621ecd9ad4c3f9` |
| `adversarial_test_20261229T223213Z.csv` | `07f98e0859bdfa79fc470f21effec123b0e1d72e5e0c51e5d455d3fdc5d864f0` |
| `suite_venv_20261230T005747Z.log` | `211be7ca094c61c9ef003e5a9cdd7395743bfb7fe44e9c417fd327e44ecb1ea5` |
| `suite_py3_20261230T005747Z.log` | `2b290d8ecdbd48c04435a525a4f4b27bc838a980ece9d434079b12e78e4a4002` |
| `sprite_blockers_tests.log` | `33a7a885095b0eb66ccdfdc67afadac8b692352eb1333f1b55f296d3ef8aea88` |
| `volume_20261230T005401Z.log` | `30c1865804b5bb2faa5d6e5465a263887ad3edb87c6c420c0feda1959c63b72d` |
| `adversarial_20261230T005401Z.log` | `f56b0fc575aa3477a86429cadc85da9b315c5855124e307562e67e739d9e5913` |
| `volume_test_20261230T005611Z.json` | `5cd01368de4e45042e590590e807629e656c35fecad15c305da0c68f24f9e1ca` |
| `volume_test_20261230T005611Z.csv` | `a9b6b7c2d45288f347561728e0d5318e63304b9bed4995b099b8d95d3f9cb1d9` (same rows as every prior seed-20261228 run) |
| `adversarial_test_20261230T005742Z.json` | `ae15b96a297b1cb458cfe5145f70c3b05f05992db6ad5273ec7a0da9c7c83e80` |
| `adversarial_test_20261230T005742Z.csv` | `07f98e0859bdfa79fc470f21effec123b0e1d72e5e0c51e5d455d3fdc5d864f0` (same rows as the audit-build run) |
| `live_check_blockers.log` | `c7e5f8db46cb661a669a4fcd9e62845d95df258f691c9b980c97a9ff855f70cc` |
| `secret_scan_blockers.log` | `e9d56226ad9778d57d88a62b98f084595808a8b85a80cabd2b462e5a93325f34` |
| `ci_blockers.log` | `81f435b31bb5ddb6adc268f6f55695076df3968581a452029d33ea00c46a57f3` |
| `coldboot_20261231.log` (cold boot verification, §2.22) | `5ea2fbed68384d0b20f24c425bb6633c5c137ad27eb7619a97b72a15b546aee9` |
| `live_check_coldboot.log` (safe GET check after cold boot, §2.22) | `31c83002d06c34505c76891009619f561c0737cb7908b0171e7c1ac019617c33` |
| `coldboot_verify.py` (verification script, not app code, §2.22) | `0039bf412bc1633c37e494a2c354c2e6d737989ec9db1947a4d8e31d0bc3faaf` |

The GitHub Actions run `52440548887` has no local artifact; its state is
verifiable anonymously at
`https://api.github.com/repos/Skylord1222A/Oga-Said-/actions/runs/52440548887`.
The audit-build CI run `52630766072` (commit `716efb3`, success — §3.17) also
has no local artifact; its state is verifiable anonymously at
`https://api.github.com/repos/Skylord1222A/Oga-Said-/actions/runs/52630766072`.
The only local file from polling it is `runs/ci_audit.log` (timestamps and
`status conclusion updated_at` lines only; not a build artifact).
The submission-blocker build CI run `52650835393` (commit `e3da22c`, success —
§3.20) also has no local artifact; its state is verifiable anonymously at
`https://api.github.com/repos/Skylord1222A/Oga-Said-/actions/runs/52650835393`.
The only local file from polling it is `runs/ci_blockers.log` (timestamps and
`status conclusion updated_at` lines only; not a build artifact).

The two `*_error.json` artifacts from the 2026-12-26 HTTP 404 attempts are also
in `runs/` but contain the connector gateway URL, so they are intentionally not
quoted here or committed.

---

## 9. Appendix — README long history moved here on 2026-12-30

The README was trimmed on 2026-12-30 so it opens with the pitch, judge links, a
short proof table, validation and honest limits. The long tables and build
history that used to live there were moved here verbatim; nothing in this
appendix is new. Current results for the submission-blocker build are in §2.21,
§3.18–§3.20 and §6; the table rows for earlier builds are also kept in §1.

### 9.1 Old README proof table ("Proof first", 2026-12-29 rows) — moved verbatim

| Proof | Date (UTC) | Live / Offline | Exact result |
| - | - | - | - |
| Full suite + harnesses, audit P0/P1 fix build (365 tests) | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **365/365 OK**, exit 0 — local venv 680.824 s (0 skipped), plain `py -3` 232 OK + 133 skipped (24.583 s), Sprite `.venv` **365/365 OK** (35.956 s); `volume_test.py` **1000/1000 PASS**, 0 failed, exit 0 (2026-12-29T22:34:15Z); `adversarial_test.py` **100/100 PASS**, 0 failed, exit 0 (22:32:13Z) — `docs/proofs.md` §3.15 |
| Audit P0/P1 deploy + restart + external live check | 2026-12-29 22:34:54 / 22:43:33 | **Live** Sprite systemd + public GETs | active (running), `MainPID=919`, `NRestarts=0`, `ActiveEnterTimestamp=2026-12-29 22:43:33 UTC`; login 200, `/try` 200, `/static/recorder.js` 200, `/builder` + `/builder/evidence` 303 → login, `/receipt/not-a-real-token.txt` 404; local = Sprite SHA-256 for changed files — `docs/proofs.md` §2.19 |
| GitHub Actions CI on commit `716efb3` (run `52630766072`) | 2026-12-29 22:48:38–22:49:46 | **Offline** (CI, fake gateways, no secrets/env) | **success** — job "Offline suite + 1000-case harness" (Python 3.12): offline test suite, 1000-case volume harness and new 100-case adversarial harness steps all success; job "Unit tests without the web stack" (Python 3.14) success — `docs/proofs.md` §3.17 |
| Live E2E #6 — audit P0/P1 fix build, scripted, sanitized | 2026-12-29 22:43–22:51 | **Live** Deepgram + Gemini + Pinecone + Box | **90/90 checks PASS**, exit 0 on attempt 4 (project `ed823ee85cc1`, requests #21–#23; Box zips for #21/#22; receipt PDF 1,496 bytes; client audio 91,998 bytes) — details in §9.3; attempts 1–3: harness expected old missing-unit pricing (UNSURE is now correct), transient Box gateway HTTP 500 `oauth_unreachable` (recovered 22:39:27 UTC), `/try` per-IP 429 after repeated runs (in-memory limiter cleared by restart) — §2.20 |
| Targeted adversarial proof — 100 cases, Phase 5 (no app code change) | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **100/100 PASS**, 0 failed, exit 0 (2026-12-29T03:58:04Z) — double billing 15, Pidgin removal 11, synonyms 11, units 12, expired/replayed links 14, CSRF 12, gateway sanitization 11, audio-share off/on 7, pending-total refusal 7; first harness run 03:54:50Z was 93/100, exit 1 (7 harness expectation mistakes, no app bug; §3.12) |
| Confusing-BOQ benchmark #3 — Pinecone vs keyword, project-scoped, live Pinecone, 50 made-up phrases vs 50-line made-up BOQ | 2026-12-29 | **Live** Pinecone only (no voice calls; phrases and BOQ are made-up) | **keyword 49/50 hit@1, 50/50 hit@3; Pinecone 50/50 hit@1, 50/50 hit@3**; top-1 agree 48/50, top-3 set agree 30/50; primary line at top-1: keyword 49/50, Pinecone 49/50 — exit 0 on the first attempt (§2.18) |
| Phase 5 deploy status (no app code changed) | 2026-12-29 | **Live** Sprite systemd (checked, not redeployed) | no code change → **no deploy, no restart**; still `active (running)`, `MainPID=3892`, `NRestarts=0`, `ActiveEnterTimestamp=2026-12-29 03:07:10 UTC`; `app.py`, `store.py`, `rules.py`, `gateway.py`, `pinecone_compare.py` SHA-256 identical local = Sprite |
| Full automated test suite + 1000-case rerun, Phase 5 (same app code as Phase 4) | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **332/332 OK**, exit 0 — local venv (513.479 s), Sprite `.venv` **332/332 OK** (31.920 s); plain `py -3`: 217 OK + 115 web tests skipped (17.582 s), exit 0; `volume_test.py` **1000/1000 PASS**, 0 failed, exit 0 (2026-12-29T04:02:56Z); `adversarial_test.py` **100/100 PASS**, exit 0 (03:58:04Z) |
| Full automated test suite + 1000-case rerun, Phase 4 code | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **332/332 OK**, exit 0 — local venv (459.803 s), Sprite `.venv` **332/332 OK** (34.065 s); plain `py -3`: 217 OK + 115 web tests skipped (11.757 s), exit 0; `volume_test.py` **1000/1000 PASS**, 0 failed, exit 0 (2026-12-29T03:27:45Z) |
| Confusing-BOQ benchmark — Pinecone vs keyword, project-scoped, live Pinecone | 2026-12-29 | **Live** Pinecone (existing real-voice transcripts, no new voice calls) | **keyword 9/9 hit@1, 9/9 hit@3; Pinecone 8/9 hit@1, 9/9 hit@3**; top-1 agree 4/10, top-3 set agree 9/10; primary line at top-1: keyword 8/9, Pinecone 2/9 — exit 0 on attempt 2 (attempt 1: 10 s upsert gateway timeout, exit 3) |
| Phase 4 deploy + restart + live check | 2026-12-29 | **Live** Sprite systemd | active, `MainPID=3892`, `NRestarts=0`; external login 200, `/try` 200, `/static/recorder.js` 200, `/builder` + `/builder/evidence` 303 → login; authenticated read-only live check **16/16** (11 evidence records in the live DB, 2 for project `7e6ef9e955c0`) |
| Full automated test suite + 1000-case rerun, Phase 3 code | 2026-12-29 | **Offline** (fake/stub gateways, no live calls) | **305/305 OK**, exit 0 — local venv (344.311 s), Sprite `.venv` **305/305 OK** (27.814 s); plain `py -3`: 206 OK + 99 web tests skipped (10.338 s), exit 0; `volume_test.py` **1000/1000 PASS**, 0 failed, exit 0 (2026-12-29T02:47:43Z) |
| Live E2E #5 — financial-correctness + judge-demo build, scripted, sanitized | 2026-12-29 02:32:57–02:33:34 | **Live** Deepgram + Gemini + Pinecone + Box | **83/83 checks PASS**, exit 0 on attempt 3 (project `7e6ef9e955c0`) — details in §9.2; attempt 1 hit a transient 502 on the 2nd voice upload, attempt 2 (82/83) exposed the old sample-clip wording, fixed by a new sample clip |
| Deploy + restart of the Phase 3 build | 2026-12-29 02:32:39 | **Live** Sprite systemd | active, `MainPID=3427`, `NRestarts=0`; local login 200, external login 200, external `/try` 200, `/static/recorder.js` 200 |
| Earlier live runs | 2026-12-26/27/28 + 2026-12-29 01:04 | **Live** | TTS kill test **10/10**; real Nigerian voice **8/10**; Pinecone vs keyword (8-line demo BOQ) **9/9 hit@1 and 9/9 hit@3** each, top-1 agree **10/10**; Box folder proof + upload **HTTP 201**; Live E2E #1–#4 (core, Pinecone-first, builder-feedback build **28/28**, pre-submission build **60/60**); SIGKILL recovery → new PID in ~2 s |
| Users / revenue | 2026-12-28 | Field feedback (role-only, no names) | **10 builders replied, 8 completed approval/rejection, 1 stopped, 1 dashboard-only; stated WTP ₦2,000–15,000/month; zero paying users, zero revenue** |

### 9.2 Live E2E #5 (moved verbatim from README)

**Live E2E #5 (project `7e6ef9e955c0`, sanitized script `runs/e2e_submission.py`, 5 voice calls, 2 Box uploads):**
- **CSRF:** login sets the `oga_csrf` cookie; the builder page carries the hidden token; a builder POST and a multipart BOQ upload without the token → **403 Security check failed**, nothing changed.
- CSV BOQ preview (nothing saved) → confirm 5 lines, NGN 3,168,000.00.
- Request #11 (`case01.m4a`): `MORE_OF_ITEM`, socket outlet 2 extra, NGN 37,000.00, `search_engine=pinecone` no fallback; "Let the client hear the voice note" is **off by default**. Transcript `"we no need sockets again, comot 5"` → `UNSURE`, never sent; action `"We go use five bags less"` → `UNSURE`, unpriced; 5001-char edit → **400**; restored → NGN 37,000.00. Send → resend: old link **410** on GET and POST, both link rows `audio_share=0`.
- Client page: brand "Chinedu Builders Ltd", transcript and reason hidden, `Your name` required (POST without name → **400**), **no** audio player (route **404**), GET never approves. Approve as "Ada Client" → receipts `.txt`/`.pdf` (1,471 bytes), Box zip `oga-said-7e6ef9e955c0-request-11-approved.zip` (file id `2685298603124`), replay **410**; edit and resend after approval → refused.
- Request #12 (`case05.m4a`): `MORE_OF_ITEM`, floor tiles 15 extra, NGN 247,500.00. Removal action / `"comot 5 floor tiles again"` → `UNSURE`; `"tiles"` 45 total → `UNSURE` (matches lines 2 and 3); non-shown pick → **400**; pick "Floor tiles 600x600" → excess 5 = NGN 82,500.00. "make it 10 total" → `IN_SCOPE`, NGN 0.00, not sendable; "12 total" → `MORE_OF_ITEM`, excess 2 = NGN 37,000.00. **Send with audio sharing on** → sent page and card say the client can play the voice note; client page shows "Voice note (optional)", `/approve/<link>/audio` → **200** `audio/mp4` 91,998 bytes; GET never approves. Approve as "Ada Client" → Box zip `oga-said-7e6ef9e955c0-request-12-approved.zip` (file id `2685301125034`).
- **Pending-total + stale price (the double-billing fix, live):** Request #13 (`case01.m4a`) edited to "12 total" → `MORE_OF_ITEM` excess 2 = NGN 37,000.00, draft. Its send while #12 was waiting → **409 Send refused** ("request #12 is already waiting for the client's decision on BOQ line 1; only one total-quantity request per BOQ line can be waiting at a time"). After #12 was approved (extras 2 → 4), sending #13 → **409 Price changed** ("was NGN 37,000.00, now NGN 0.00"), nothing sent, draft refreshed to `IN_SCOPE` NGN 0.00 ("within the covered quantity 12 (BOQ 8 + approved extras 4)"), kept as draft, no link, not sendable. Final dashboard: **Original BOQ 3,168,000.00 + Approved Extras 74,000.00 = New Contract Sum 3,242,000.00**.
- Public `/try`: upload `case05.m4a` → `MORE_OF_ITEM`, NGN 270,000.00, plain words, client-card and receipt previews, no internal codes, no cookies, DB row counts unchanged, temp dir empty. **Sample button** (new clip) → `MORE_OF_ITEM`, line 2 Floor tiles 600x600, **NGN 270,000.00**, client-card preview ("Sample Builders Ltd (demo)") and receipt preview ("Name supplied by link holder: Sample Client (made-up)", "Amount: NGN 270,000.00"), no cookie, nothing saved.

Attempt 1 of E2E #5 (project `b8f9d907a3f2`) passed 48/49 checks up to request 7's approval and Box upload (file id `2685287540680`), then the 2nd voice upload returned **502** (transient gateway error; no product change). Attempt 2 (project `c213079dc420`) passed **82/83**: the only failure was `try_sample_result` — live Deepgram transcribed the old sample clip as "We need 15 boxes of floor tiles for the living room." and Gemini read the quantity type as unclear, so the demo showed "not clear enough to price safely", no price and no previews. Fixed by replacing `static/sample-voice.wav` with a clip that says "Client wants fifteen extra boxes of floor tiles for the living room." (same Windows SAPI TTS, regenerated by `tools/make_audio.ps1`), updating the `/try` copy and the tests; attempt 3 passed 83/83.

### 9.3 Live E2E #6 (moved verbatim from README)

**Live E2E #6 (audit P0/P1 fix build, project `ed823ee85cc1`, sanitized script `runs/e2e_submission.py`, 5 voice calls, 2 Box uploads; 90/90 checks PASS, exit 0, 2026-12-29 22:43–22:51 UTC):**
- **Missing unit is never priced (live):** request #21 (`case01.m4a`) — live Gemini extracted `unit: null` for "add two sockets", so the new rule returned `UNSURE` ("no unit was said but BOQ line 1 is priced per 'no' … units are never auto-converted"), no amount, not sendable; send refused **409**. Editing the unit to blank stayed `UNSURE` + send **409**; editing the unit to `tonnes` → `UNSURE unit mismatch`; confirming the unit as `pieces` → `MORE_OF_ITEM`, 2 extra sockets, **NGN 37,000.00**, sendable. (Before this build the missing unit was assumed equal to the BOQ unit and priced silently — that is the audit P0/P1 this fixes.)
- Request #21 continued: removal transcript / action wording → `UNSURE` (never priced), restore → NGN 37,000.00; send / resend (old link **410** on GET and POST); approve as "Ada Client" → page and receipt say **"Name supplied by link holder: Ada Client (typed on this page; not verified)"** and never "Decided by:"; `.txt` and `.pdf` receipts **200** (PDF **1,496 bytes**), Box zip `oga-said-ed823ee85cc1-request-21-approved.zip` (file id `2686874910176`); replay **410**; edit/resend after approval refused.
- Request #22 (`case05.m4a`): live extraction `unit: box` → `MORE_OF_ITEM`, 15 extra floor tiles, **NGN 247,500.00**; unit confirm edit keeps the price; removal wording / `"comot 5 floor tiles again"` → `UNSURE`; `"tiles"` 45 total → `UNSURE` (2 lines), pick "Floor tiles 600x600" → excess 5 = **NGN 82,500.00**; "make it 10 total" → `IN_SCOPE` NGN 0.00, not sendable; "12 total" → excess 2 = NGN 37,000.00. Send with audio sharing on; `/approve/<link>/audio` **200** `audio/mp4` **91,998 bytes**; GET never approves; approve as "Ada Client" → Box zip `oga-said-ed823ee85cc1-request-22-approved.zip` (file id `2686876703222`).
- **Duplicate upload protection (live):** uploading `case01.m4a` again in the same project → **409 Duplicate voice note** page ("This voice note was already uploaded", "Nothing new was created: this voice note is already in this project as request #21", "Upload anyway as separate work"), no new row, no live call. The explicit override created request #23 (same recording, separate work); edited to "12 total" → `MORE_OF_ITEM`, excess 2 = NGN 37,000.00. Its send while #22 was waiting → **409 Send refused** (one waiting total-quantity request per BOQ line); after #22 was approved (extras 2 → 4), sending #23 → **409 Price changed** ("was NGN 37,000.00, now NGN 0.00"), draft refreshed to `IN_SCOPE` ("within the covered quantity 12 (BOQ 8 + approved extras 4)"), nothing sent, no link. Final dashboard: **Original BOQ 3,168,000.00 + Approved Extras 74,000.00 = New Contract Sum 3,242,000.00**.
- **Public `/try` transparency (live):** page carries "What this demo runs live: …", "no Pinecone search, no Box evidence upload, no real approval link and no real receipt", and the builder-workflow note; `case05.m4a` upload → `MORE_OF_ITEM` **NGN 270,000.00** with the result footer "Demo used: Deepgram + Gemini + keyword search + code rules + previews only. Not used here: Pinecone, Box, real approval links or receipts."; sample button → `MORE_OF_ITEM`, line 2 Floor tiles 600x600, **NGN 270,000.00**, previews "Name supplied by link holder: Sample Client (made-up)"; no cookies; DB counts unchanged (13 / 23 / 77 / 24) and `/try` temp dir empty.
- Errata for E2E #6 (no app change between attempts): attempt 1 **15/16**, blocker `request1_more_of_item` — the script still expected the old silent pricing of a missing unit (app returned the new `UNSURE`, which is correct); script updated to assert UNSURE + builder unit confirmation. Attempt 2 **85/90** — 5 checks cascaded from Box evidence uploads failing with gateway **HTTP 500 `oauth_unreachable`** (transient Sprites Box connector outage; probe recovered at 22:39:27 UTC; `evidence.py`/`gateway.py` unchanged). Attempt 3 **89/90** — `try_sample_result` got **429** because repeated E2E runs from `127.0.0.1` used up the in-memory `/try` demo limit (3 per hour per visitor); the service was restarted at 22:43:33 UTC (final state) and attempt 4 passed **90/90**.

### 9.4 Lower-priority proof: 1000 stubbed cases (moved verbatim from README)

- **1000 stubbed cases — 1000/1000 PASS, 0 failed, exit 0** (`volume_test.py`, 2026-12-29T02:47:43Z, seed 20261228, rerun on the final code): rules `R 300`, matching `M 110`, kobo `K 120`, security/links `S 130`, auth/isolation `A 160`, injection/XSS `I 120`, pipeline/UI `P 60`. Deterministic stubbed cases (fake voice/evidence/Pinecone, real FastAPI + SQLite on 127.0.0.1): **no live API calls**, so this is not live-voice accuracy.
- Phase 5 rerun on the same code: **1000/1000 PASS, 0 failed, exit 0** (2026-12-29T04:02:56Z, seed 20261228; R 300, M 110, K 120, S 130, A 160, I 120, P 60).
- Audit P0/P1 fix build rerun: **1000/1000 PASS, 0 failed, exit 0** (2026-12-29T22:34:15Z, seed 20261228; same category counts) and `adversarial_test.py` **100/100 PASS, 0 failed, exit 0** (2026-12-29T22:32:13Z; D 15, P 11, S 11, U 12, L 14, C 12, G 11, A 7, T 7).
- Earlier runs (2026-12-27 23:26Z, 2026-12-28 01:36Z, 2026-12-29 01:19Z, 02:25Z, 02:47Z and 03:27Z) were also 1000/1000 PASS, exit 0. Phase 5's targeted 100-case adversarial proof is separate: `adversarial_test.py`, **100/100 PASS, exit 0** (see §3.12).

### 9.5 What changed in the earlier builds (moved verbatim from README)

#### What changed in the Phase 5 proof build (2026-12-29)

1. **100-case adversarial proof** — new standalone offline harness `adversarial_test.py` (imports the `volume_test.py` harness; real FastAPI + SQLite on 127.0.0.1, fake voice/evidence/Pinecone, no live calls, no env vars). Exactly 100 unique cases: double billing / concurrent drafts (15), Pidgin removal (11), synonyms / trade slang (11), units (12), expired / replayed links (14), CSRF (12), gateway sanitization (11), audio-share off / on (7), pending-total refusal incl. a two-connection threading race (7). Result: **100/100 PASS, exit 0** (§3.12).
2. **50-phrase confusing-BOQ benchmark (#3)** — new made-up fixtures `tests/boq-phrases-50.csv` (50 near-duplicate lines), `tests/boq-phrases-50-cases.json` (50 made-up text phrases, hand-written extractions, labelled `"made_up": true`; no voice recordings) and `tests/boq-phrases-50-targets.csv` (target lines + primary per phrase), run live project-scoped on the Pinecone index (`bench-phrases-50-20261229`). Result: keyword 49/50 hit@1, 50/50 hit@3; Pinecone 50/50 hit@1, 50/50 hit@3; primary at top-1 49/50 each; exact per-case table and honest verdict in §2.18.
3. **No app code changed** — the harness found no app bug (the seven failures in its first run were harness expectation mistakes). `app.py`, `store.py`, `rules.py`, `gateway.py`, `pinecone_compare.py` are byte-identical to the Phase 4 deploy, so the Sprite was **not redeployed or restarted** (still `MainPID=3892`, `NRestarts=0`). Only the new proof files and the docs were committed.
4. **README + proofs updated** with exact live/offline labels, pass/fail counts, exit codes, reproduction commands and artifact hashes; secret scan of the changed files and new logs is clean (§3.14).

#### What changed in the audit P0/P1 fix build (2026-12-29, later)

1. **Missing unit is never priced** — when the note gives no unit but the matched BOQ line has one, the decision is `UNSURE` with no amount and `sendable=false`; the builder must confirm the unit. Units are never auto-converted (tonnes/bags/pieces/kg vs the BOQ unit still goes to `UNSURE unit mismatch`).
2. **Transcript removal wording overrides a positive extracted action** — remove/removal, drop, replace, swap, take out/take off, change, deduct, leave out (also `comot`) in the raw transcript → `UNSURE`, unpriced, not sendable. Negations ("do not remove/change/drop/take out") stay priced, and SQL-looking text (`DROP TABLE ...`, `DELETE FROM ...`) is data, never a deduction word.
3. **Duplicate voice-note upload protection** — every upload gets a per-project audio fingerprint (SHA-256 of the audio bytes) plus a hidden per-form idempotency key. Re-submitting the same form/key returns the same request; the same audio in the same project shows a **409 warning page** naming the existing request and making no live call and no new row; the builder can explicitly "Upload anyway as separate work" (one-use pending token, row marked `duplicate_override=1`). The check and insert run inside one `BEGIN IMMEDIATE` transaction (plus a partial unique index on project + idempotency key), so concurrent duplicates create exactly one request. Different audio in the same project, and the same audio in a different project, are still allowed.
4. **Streaming body limit before multipart parsing** — a pure ASGI middleware counts request-body chunks before FastAPI parses anything: a `Content-Length` over the limit is refused immediately and a `Transfer-Encoding: chunked` upload with no `Content-Length` is refused with **413** as soon as it passes the limit (25 MB builder, 6 MB `/try`), with the same security headers and "Nothing was saved." page. No route, hook or DB write runs.
5. **Receipts expire after the decision + honest wording** — `/receipt/<token>.txt|.pdf` downloads answer **410 Receipt expired** 72 hours after `decided_at` (available up to and including the 72-hour mark; still **409** before a decision, **404** for an invalid token). Receipts, the approval-recorded page and the builder card now say **"Name supplied by link holder"** (typed on the approval page, not verified) instead of "Decided by".
6. **Transparency on `/try` and README** — the demo page and result state exactly what runs live there (Deepgram + Gemini + keyword search + code rules + previews only; no Pinecone, no Box, no real approval link/receipt) and how the builder workflow differs (Pinecone-first suggestions, Box evidence, real single-use links). Added the "Judge in 30 seconds" section. The working demo is unchanged: the sample clip still prices at NGN 270,000.00.
7. **CI runs the adversarial harness** — `.github/workflows/tests.yml` now runs `python adversarial_test.py --out-dir runs` after the 1000-case volume harness in the offline-tests job.
8. **Regression tests** — new `tests/test_audit_fixes.py` covers every item above (rules, store migration, web flows, concurrent duplicate uploads, raw chunked 413, receipt TTL, wording, `/try` copy, CI workflow, README).
9. **Exact results (2026-12-29, that build)** — offline: full suite **365/365 OK** (local venv 680.824 s; plain `py -3` 232 OK + 133 skipped; Sprite 365/365 OK 35.956 s), `volume_test.py` **1000/1000 PASS** (exit 0, 22:34:15Z), `adversarial_test.py` **100/100 PASS** (exit 0, 22:32:13Z); live: deployed and restarted on Sprite (`MainPID=919`, `NRestarts=0`, `2026-12-29 22:43:33 UTC`), external GETs 200/200/200/303/303/404, **Live E2E #6 90/90 checks PASS** (exit 0, project `ed823ee85cc1`, Deepgram + Gemini + Pinecone + Box); CI run `52630766072` on the pushed commit **success** (both jobs, including the new adversarial step). Full tables, errata and hashes: §2.19, §2.20, §3.15–§3.17.

#### What changed in the Phase 4 build (2026-12-29)

1. **GitHub Actions tests workflow** — `.github/workflows/tests.yml` runs the full offline suite (real FastAPI + SQLite, fake gateways) **and** the 1000-case harness on Python 3.12 with `requirements.txt`, plus a no-install unit pass (web classes skip) on Python 3.14. No secrets, no gateway env vars: CI uses fakes only.
2. **Repo metadata + updated AGENTS.md** — `AGENTS.md` keeps the original PRODUCT and RULES word for word and now describes the built flow, where things live, and the pre-commit checks. The repo description and 18 topics are prepared in `docs/repo-metadata.md`; the build environment has no `gh` CLI or GitHub credentials, so the owner applies them (the doc has the exact command and the verify step).
3. **Pending approvals on the dashboard** — the project page lists every sent request still waiting for a client decision: what it is, quantity, amount, whether the link is still open or expired (72 h), and the total waiting. The approval link/token is never stored in plain form or shown; an expired row points to the request page's Resend button. The home page shows the pending count per project. Opening a link (GET) still never approves. At live-check time every sent request on the live DB had already been decided, so the live check saw the empty state (0 pending); the list, totals, expiry flag and resend flow are covered by the offline web tests (8 tests in `tests/test_phase4.py`).
4. **Box evidence search, builder-only** — `/builder/evidence` lists the evidence records saved when Box uploads ran (project, client name, decision, what, decided time in UTC, amount, Box file name + file id or the sanitized failure reason) and filters by project (exact), client name (contains, any case) and decision date range (inclusive, UTC). It searches a copy of the app's own SQLite records and says so on the page — it does not call Box live. Anonymous visitors are redirected to login; bad filters get 400/404; all text is escaped.
5. **Confusing-BOQ Pinecone vs keyword benchmark** — `pinecone_compare.py` learned explicit target lines (`--targets-csv`), project-scoped documents (`--project-id`) and primary-line hit@1; benchmark #2 uses a 20-line near-duplicate made-up BOQ and the same 10 real-voice transcripts. Exact results and caveats in §2.16.
6. **Global pitch** — this README now opens with the general problem (small builders everywhere) and the Nigerian site proof, and keeps the role-only validation wording exactly unchanged. (Reworded on 2026-12-30: "tested with real Nigerian site voice notes (8/10)", no pilot.)

#### What changed in the financial-correctness + judge-demo build (Phase 3, 2026-12-29)

1. **Total-quantity drafts can never bill twice** — the price is recomputed against the approved extras (BOQ qty + approved extra qty per line) **in the same DB transaction** when the builder sends and again when the client approves. If the amount changed, the send is refused (**409 Price changed**, nothing sent) and the draft is updated for the builder to re-check and resend; the approval is refused (**409 Not approved — the price changed**, nothing approved, nothing charged), the link is cancelled and the request goes back to draft. Only **one pending total-quantity request per BOQ line** can wait for a client decision at a time (a second send → **409 Send refused**); a rejected or expired request frees the slot. Edit, pick, price, resend and send after a decision are refused.
2. **Gateway errors are sanitized everywhere** — no connector URL, internal address, connection id, bearer/API key or provider response body reaches a page, a DB row or a log line (`[gateway]`, `[address]`, `[connection]`, `[redacted]` placeholders, ≤ 300 chars). Pinecone fallback reasons and Box evidence errors are stored masked too.
3. **More removal phrases → `UNSURE`, never charged** — "We go use five bags less", "Forget the five bags of cement", "Make we no buy that five bags cement", "Oga say we no add two sockets again" count as deduction wording in **both** the extracted action and the raw transcript: `UNSURE`, no amount, not sendable.
4. **Public `/try` sample button + previews** — "Use the sample voice note" runs a built-in synthetic clip (`static/sample-voice.wav`: a client asks for fifteen extra boxes of floor tiles for the living room; the clip says "extra" so the live extractor prices it as an addition rather than an unclear quantity), shows the decision in plain words (no internal codes or raw timestamps), a preview of the client approval card and a preview of the receipt the client would get. Nothing is saved or sent.
5. **Client audio sharing is the builder's choice** — checkbox on the send form ("Let the client hear the voice note (optional)"), **off by default**, stated clearly on the sent and decided cards; the client page shows the player only when the builder chose on, `/approve/<link>/audio` answers **404** otherwise, and the written transcript is never shown.
6. **CSRF tokens on builder POSTs** — every builder POST (multipart uploads, send, resend, logout, edits, picks, pricing) needs the per-session token that matches the `oga_csrf` cookie; missing, wrong or another session's token → **403 Security check failed**, nothing changed. Client approval links, receipts and `/try` need no token.
7. **Pinecone wording** — search returns BOQ **suggestions** (top 3); code rules decide the match and the price. Validation wording kept exactly: 10 builders replied, 8 completed approval/rejection, 1 stopped, 1 dashboard-only, WTP stated, zero paying users/revenue.

#### What changed in the final pre-submission build (Phase 2, 2026-12-29)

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
