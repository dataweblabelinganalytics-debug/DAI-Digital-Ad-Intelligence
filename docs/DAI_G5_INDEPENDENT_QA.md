# G5 independent QA

20 December 2026 · INDEPENDENT · D01–D10 and G5.14 · offline

The independent reviewer inspected application code, test fixtures, local recording evidence and saved results. Another agent prepared the blind sample. The reviewer did not edit detection code, labels or databases. All artifact paths below are relative to `work/dai/g5_1hr/`. Only the final databases are authoritative for this run.

| Area | Verdict | Evidence and limits |
|---|---|---|
| Functional correctness | PASS WITH LIMITATIONS | Local evidence and review queues work. Only sampled ASR, English OCR and unverified proposals exist for this run. |
| Advertisement detection accuracy | FAIL | One category-correct holdout match out of 26 eligible reference events. |
| Brand identification | FAIL | One exact match among two temporal matches. Missed events never reached mapping. |
| Product identification | FAIL | No exact match on the single temporal match with an evaluable reference product. |
| Clip continuity | PASS WITH LIMITATIONS | Ordered evidence reconstruction preserved final proposals and short tails. Real cross-cut ad recognition remains unproven. |
| Database reliability | PASS WITH LIMITATIONS | Local SQLite checks and replays passed. Real verified occurrence persistence is untested here. |
| Processing performance | PASS WITH LIMITATIONS | Recorded stage totals fit within recording duration on this host. No complete transcription or live inference benchmark. |
| Production readiness | FAIL | Low recall, partial speech and unresolved classifications make commercial measurement unsafe. |

## Direct checks

- Independent baseline had 88 passing tests. Following fixes, `python -B` with `pytest.main(['-p','no:cacheprovider','-q'])`, empty dotenv values and an audit hook denying Python socket connect, DNS and sendto produced **101 passed in 6.30 s**. No blocked attempt surfaced. The hook is process-local. It does not audit every subprocess or the whole machine.
- FFprobe packet checks found 90,001 H.264 frames at 1024 × 576. All 90,000 video timestamp differences equal 40 ms. The video starts at 120 ms and spans 3,600,040 ms. Stereo 48 kHz AAC starts at zero. A short packet precedes the video. Decoded audio ends about 14 ms before the video ends. The recorded pre-roll timing anomaly prevents a clean audio coverage claim. Zero corrupt flags do not rule out visible blocking around 3,544 s.
- `signals.json` has 1,024 visual cuts and 3,601 one-second observations, including 812 empty OCR results. Only eight 12 s ASR probes were taken. Eleven speech lines cannot validate hour-long Roman Hindi, WER or semantic story boundaries. The 224 main proposals cannot be counted as news stories.
- Spot checks included a car commercial at 1,255 s, toothpaste at 3,542 s, Vrinda Life sponsorship at 3,544 s, Ayur at 3,546 s and a Patanjali L-band at 3,582 s. The last contains several products. A visible Aloevera Kanti mention alone cannot resolve the advertised product. The sponsor main-track proposal has the wrong category under full-screen proxy scoring. The overlay proposal does not establish correct geometry.
- Independently rehashed 31 frame and 31 OCR manifests against the source digest. All 3,601 JPEGs and 3,601 OCR sidecars matched. This verifies present files against their manifests. Original extraction predates retrospective sealing. The scan harness assumes this recording's 40 ms frame spacing. Do not generalize its sampling to VFR.
- Source SHA-256 `f5db978e6e1fab5576c6cca6ab164779d56e114cc198845931acee39e2f4955a` and template SHA-256 `f7ce3e1a922b6b651f14fc95056cf04e0c01f1f9542f07b4a0945b1cb6a5b8d1` matched the preserved inputs. Read-only reopening of `AI_review_sample.xlsx` confirmed all 32 original headers, 77 populated data rows, matching clip endpoints and both duration columns. Commercial brand and product fields match the sample. Seven promos and two unknown rows leave those fields blank. The workbook describes reference samples, not automated detections.

## Reconciliation

The blind agent's `reference.json` (SHA-256 `83e1b3e5c706d97e907f2f7a50d88ffdc1faeeb82a00767d37797ff18c04ee1a`) lacks human adjudication. Its 77 rows include 29 full-screen ads (535 s), 14 sponsors (86 s), 14 overlays (98 s), seven promos (42 s), 11 editorial samples (154 s) and two unknowns (165 s). The three commercial types cover 719 unique seconds of the sampled timeline. No hour-wide total follows from the sample.

One boundary-straddling sponsor was excluded. With one-to-one temporal IoU at least 0.5 and matching category, pooled results including promos are 1 TP, 1 FP, 62 FN. Holdout including three promos has 1 TP, 1 FP, 25 FN, giving precision 1/2, recall 1/26 and F1 2/28. Ignoring category gives 2 TP, 0 FP, 24 FN on holdout. Commercial-only holdout recall is 1/23. The strict overlay match has IoU 0.8 and starts one second late with one second less duration. The 237 s of unmatched holdout references include promos and exclude that partial miss. These scores concern two unverified proposals at 3,543–3,546 s and 3,580–3,584 s. Verified detections are zero. True hour-wide repeat frequency, airtime and unique product counts remain unknown.

All six `final-*.sqlite3` files and `ordered.sqlite3` passed read-only integrity and foreign-key checks. JSON relationships also needed direct checks since foreign-key checks alone do not validate them. The full result retained 226 proposals with corresponding reviews, 225 held requests from 226 potential requests, two signatures and zero paid attempts or verified occurrences. Prefix tails need continuation and final EOF requires review. Exclude legacy `3600040.sqlite3` with its stale EOF decision. Replays did not inflate counts.

Ordered replay persisted 105 clips over three cursors (61, 31 and 13 for 60, 120 and 300 s respectively). All include the last 40 ms. Final proposals reconcile with the single-file result. The experiment reconstructs cumulative evidence. It cannot establish live incremental latency or successful recognition of ads spanning actual cuts. Partial joins, verified repeats, wrong-product isolation, provider responses and crash recovery also use synthetic or mock cases.

Progressive 2, 5, 10, 15, 30 minute and full stage totals were 17.648, 46.840, 124.679, 217.655, 423.799 and 690.823 s. Full fresh combines about 367.39 s decode, 315.24 s OCR and downstream processing, plus shared load separately. This is a sum of stages, excluding ASR, rather than measured end-to-end wall time. `checked-replay.json` shows 1.681 s analysis plus 11.109 s shared validation and load, about 12.790 s. The earlier 2.748 s comparison lacked these checks. The reviewer reconciled recorded measurements without repeating the entire timed extraction.

## Defect loop and authorization

I cross-checked [the technical report](DAI_G5_1HR_TEST_REPORT.md) against the stored runs, reference, workbook and interrupted OCR artifacts. No material inconsistency found. The 14 observations crossing 60 s edges account for 16 edge crossings because two longer unknowns each straddle two edges. The 1,080 sampled seconds, 33 brand labels and 39 known product pairs reconcile. In the real isolated Windows OCR interruption, `recovery/result.json` records exit 1 after one frame and 20 recovered. The folder contains 20 JPEGs and 20 OCR sidecars. The recovery log records 1.560 s. I inspected the evidence without repeating the process kill. This validates OCR shard restart only. Full decoder state recovery remains unavailable.

Reviewer findings returned to development included ignored corrections creating orphan products, missing creative or advertiser identity, malformed cache handling, EOF disposition, lost cached fingerprint evidence, empty demux handling, missing input import and insufficiently independent clip parity checks. Follow-up review checked fixes and reran the suite. The old marker-only frame reuse check now validates file digests and OCR structure with bounded waits. Detection failures remain open and are reflected in the verdicts.

No provider requests, uploads, production Neon access or expenditure by the reviewer. Recorded provider attempts were zero. Scenario estimates use 142,253 text tokens, 845 images at an assumed 500 tokens each and 67,500 output tokens. Prices and provider tokenization were not verified live. No real AI trial is authorized by QA. The next useful test requires independently adjudicated dense labels, stronger multilingual evidence and a separate evaluation split.

## Final regression check

After the two test additions covering duration variants, corrected review persistence and multiple brand candidates, the independent offline rerun with the same Python socket restrictions and empty dotenv values produced **103 passed in 5.23 s**. These controlled tests leave the real-footage verdicts unchanged.
