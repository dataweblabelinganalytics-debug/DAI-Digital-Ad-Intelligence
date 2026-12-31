# Fingerprint and selected routing audit

## Baseline and gaps · 30 December 2026

The Python launcher serves logging_api.app on loopback. SQLite stores scoped JSON objects, typed classification revisions, source assignments, media, audit and idempotency data. The worker serializes by profile. RAW uses original audit snapshots and After QC uses verified occurrences. Reviews and permanent human decisions stay separate. Baseline was 212 passed in 69.71 seconds. No new analysis of operator footage.

| Prior evidence | Gap | Planned fix and verification |
|---|---|---|
| workflow.submit validates submitted revisions. analysis_worker.process built a single request digest for all proposed evidence. | Known airings, gaps and concurrent tracks were not excluded from the draft. No wire transport existed. | Replace the range draft with per-event decisions before queueing. Inspect final adapter bodies on decoded fixtures. |
| matching.compare requires exact sampled visuals. OCR or overlay duration could compensate for changed audio. | Voice changes, partial masks, language and conflicting entries need conservative decisions. | Compare additional versioned evidence, require verified provenance and keep weak matches for review. |
| Local approvals persist fingerprints, but the original source match and later provider result need separate identities. | No app queue record for mock request, reply, authorization, cost or timeout. | Add constrained SQLite and PostgreSQL migration and a mock-only worker path. Check retries, concurrent claims, stale callbacks and backup/restore. |
| provider_v2 already builds provider-specific structures and validates fields. | No selective media packaging or reply binding to an exact request and recording. | Decode selected evidence locally. Suppress spillover, recheck before send and on return, and show validated suggestions separately. |
| Both model caches exist. | Cache presence cannot establish loaded weights. | Inspect job settings and prior sealed metadata. Do not run or download ASR. |

## Changes and evidence

The normal local launch remains phase1.py --offline-analysis --port 8011. The desk sends explicit submitted marks, then logging_api.app.worker_once invokes analysis_worker.process. G6.1 and its thresholds are unchanged. The changes are in the common worker and apply independently of source name and media duration.

* matching.py and analysis_worker.py now compare local-2 visual, region, acoustic, timing, language, speech and OCR evidence against approved creatives with a valid verified source occurrence. A repeat suggests stable metadata for a new airing. It stays open for human review. Competing identities or possible variants are held. Recognition relies on sampled evidence. Old versions and approvals without usable fingerprints cannot guarantee repeat recognition. A bounded overlay may occlude at most 30% of samples for exact visible-main matching and each such sample must retain at least half the image.
* routing.py and selected_media.py replace the range-level draft. A draft has no routing authority. Validate submission, revisions, role, recording, scope, region and current review. Hold incomplete, unsafe or ambiguous events. Recheck before sending and before accepting a reply. A job-specific in-process test grant with a zero budget is needed for any mock attempt. Normal operation has no provider transport. No external fallback. An uncertain result cannot be retried automatically. Only an explicit isolated retry can retry a malformed reply. The worker releases the DB transaction for transport.
* provider_v2.py builds inline mock OpenAI and Gemini envelopes and validates response scope. The private serialized reply lives in provider_attempt, accessible to the local DB owner. The review API exposes validated suggestions separately. desk/desk.js renders these apart from Python and operator values. app.py, contract_v2.py and contracts/v2/openapi.json reflect the API change. The existing RAW and After QC queries and templates were retained.
* core.py, maintenance.py, 004.sql and 004.postgresql.sql add a zero-cost per-event attempt table, uniqueness and relations. Attempt records include scope, identity, model, payload digest, usage, retry history and validation outcome. SQLite remains the runtime. The separate PostgreSQL test proves migration and constraint behavior only. There is no PostgreSQL worker deployment or Neon certification.
* Local ASR settings and seven prior sealed chunks indicate large-v3 with CPU int8_float32 in those chunks. Small is present in cache. No evidence of Small serving this workflow. No model was downloaded or run for this audit. Current loaded weights were not measured.

## Native application acceptance

The complete standalone DAI_Routing_Checks.py was unavailable. The supplied excerpt and Markdown scenarios were ported to tests/test_routing.py and tests/test_routing_text.py. No reference store or reference test count was used. Tests use generated clips, isolated normal app services, real decoding, local DB, queue, worker and review API. The mixed run uses real G6.1 segmentation plus an explicitly marked L-band. Approval of the fixture and subsequent fixture reviews are isolated actions. No detection accuracy was measured.

| Scope | Result per adapter |
|---|---|
| 00:10:00–00:10:20 and 00:10:40–00:11:00 | Two A occurrences, same product and creative, both KNOWN_CREATIVE, zero provider jobs |
| 00:10:05–00:10:10 | C, three PNGs with outside pixels black, no audio or text |
| 00:10:20–00:10:40 | B, three PNGs plus 320,000 mono samples at 16 kHz, no A frames |
| Review and replay | Four proposals, summed 00:01:05 over 00:01:00. RAW unchanged, two approved plus one corrected, one rejection. Three final airings total 00:01:00. Corrected B reused on OTT with zero additional jobs. Original mock product P-01 and Hindi retained. |
| Other guards | Known overlay masked on a new main, same band over different programme, changed OCR offer with same audio held, silent portrait, incomplete and missing region held. Mixed Hindi and English word and OCR fixtures checked at final envelopes. |
| Failures exercised | Cancellation, revocation, revision, approval before dispatch, provider switch, nonzero cost, timeout, wrong ID, stale and duplicate callbacks, overlapping worker claim, invalid responses and explicit retry. |

The source footage is synthetic. OCR and word boundary tests inject recognition outputs. Price comparison used an OCR fixture. Voice and language variations include direct signature comparisons. No real provider schema acceptance, paid inference, remote webhook delivery, arbitrary programme separation, real footage quality, or native browser visual inspection is inferred from these checks. Region masks depend on accurate operator boxes and do not unmix transparency. Review rendering was checked by running the served JavaScript function in Node on restored API data.


## Regression history and recovery

Evidence directory is work/dai/routing-20261230. The first generated FFV1 fixture failed media preparation. Re-encoded the test source with lossless H.264. An AAC fast seek shifted fingerprint evidence at a boundary. Added local decoder preroll and output trimming for fingerprint and attachment audio, leaving the detector unchanged. A catalogue test initially lost the original match while constructing its altered signature. It now compares independent copies and separately verifies revocation. The first extended regression had 209 passes and 21 failures from a shadowed legacy mock. A first repair left one legacy monkeypatch failure out of 59 targeted tests. Restoring the original hook name with an independent transport argument resolved it. The PostgreSQL harness needed a temporary password file and redirected process handles on Windows. The final disposable cluster was stopped. The manifest generator was updated for older private test rows missing duration_ms.

The verified operator SQLite backup is work/dai/phase1/routing-20261230-pre/demo.sqlite3. The separate restored rehearsal is work/dai/phase1/routing-20261230-restore/demo.sqlite3. No restore onto live data was performed. Rollback of migration 004 and two migration passes were checked on the copy. A populated test profile also passed backup, restore, integrity and review reopening. Normal profile before and after from preflight.json and postflight.json follows.

| Object | Before | After |
|---|---:|---:|
| Workspaces / memberships | 2 / 6 | 2 / 6 |
| Recordings / assignments | 1 / 1 | 1 / 1 |
| Source objects | 2 | 2 |
| Marks / proposals / decisions / verified airings | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Audit / login / replay | 3 / 3 / 0 | 3 / 3 / 0 |
| Taxonomy / classification revision / positions | 40 / 0 / 0 | 40 / 0 / 0 |
| Processing profile | 1 | 1 |
| Provider attempts | absent | 0 |

Protected hashes matched. The original Excel template and g61.py hashes were rechecked. No analysis on the operator recording and no active test profile. The server returned 200 for /desk/, /desk/desk.js and /api/v1/ with simulation and external AI false.

### Reproduction from P:\Media Project

```powershell
.\.venv\Scripts\python.exe -B phase1.py --test
.\.venv\Scripts\python.exe -B phase1.py --test tests/test_routing.py tests/test_routing_text.py
.\.venv\Scripts\python.exe -B work/dai/routing-20261230/pg_check.py
.\.venv\Scripts\python.exe -B work/dai/routing-20261230/manifest.py
```

The local PostgreSQL script requires the installed version 17 binaries. The manifest uses retained private test profiles and the Node renderer. The point-in-time operator verification applies before new manual work. The server is already running. If stopped, restart with `.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --port 8011`.


### Final results

* baseline.xml records 212 passed in 69.71 s. release.xml records 230 passed in 209.43 s. text.xml adds two passes in 6.22 s and conflict.xml adds one in 15.58 s. known.xml reruns both strengthened mixed tests in 156.32 s with the all-known two-spot commercial break. Both passed without additional provider jobs. The conflict test used two distinct approved products for the same visual and audio signature and held the third proposal without a product assignment.
* Final collection and deduplicated passing cases both total 233, across separate invocations. No final failures, errors or skips. See results.json. The two mixed reruns are counted once. dispatch.json contains provider-specific hashes, intervals, skip reasons and attachments metadata. Four simulated calls across the two final mixed scenarios. Real AI calls and uploads were zero. Actual expenditure USD 0.00. No full-hour processing.
* pg_51fb108e/result.json records PostgreSQL 17.11 isolated schema passes, transaction rollback and duplicate, cost and foreign key checks. The harness used a temporary cluster on loopback and stopped it. Local SQLite integrity and postflight checks passed separately.


## Follow-up checks · separate submissions

The first isolated cross-submission test failed in separate1.xml. While a known overlay review was still open, a later main-only submission could omit that review from its mask. Only the fake transport received these synthetic pixels. The common authorizer now looks at overlapping reviews from other current jobs. It ignores superseded or cancelled open reviews. No detector changes. The single-job, separate-job and late approval retests passed in separate2.xml. The strengthened separate3.xml test verified both orders. For an earlier known overlay, every decoded frame had a blacked-out band and no audio was attached. When the main was queued first, a subsequent overlay changed the authorization and the request was held as SCOPE_CHANGED without a second send. Both cases left the reviews for a human.

The independent artifact check in work/dai/routing-20261230/check_exports.py opens only the isolated test stores in read-only mode. It compares the saved hashes and the Recording, Tag, Occurrence, Product and Creative IDs in Excel, CSV and SQLite. It checks the corrected B against its own unmodified provider reply and confirms C's rejection reason. The results are in export_checks.json. Run with `.\.venv\Scripts\python.exe -B work/dai/routing-20261230/check_exports.py`.


### Consolidated verification after resuming

The consolidated command `.\.venv\Scripts\python.exe -B phase1.py --test --junitxml=work/dai/routing-20261230/final-233.xml` passed 233 tests in 675.60 seconds. It started before the separate-submission guard was added. After the guard changed, the affected routing cases passed in separate2.xml and the expanded two-order test passed in separate3.xml. The current suite collects 234 distinct tests. The combined result is 234 distinct passes, zero remaining failures, errors or skips. This total spans runs. The affected cases can be repeated with `.\.venv\Scripts\python.exe -B phase1.py --test tests/test_routing.py::test_known_overlay_in_separate_submission tests/test_routing.py::test_band_on_changed_program_and_masked_main tests/test_routing.py::test_approval_arrives_before_dispatch`.

See verified.json for totals, dispatch.json for the two latest mixed test manifests and export_checks.json for all ten retained Excel and CSV files. Rechecked normal desk and API HTTP 200 after reloading the updated router. The selected operator profile and original protected hashes still match the backup. No real AI calls, Neon connections, model downloads or full recording analysis.

