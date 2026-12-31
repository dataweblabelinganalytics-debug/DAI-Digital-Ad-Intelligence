# G6.1 independent QA · 22 December 2026

## Reference and protocol

I reviewed the product constraints D01–D10, G5 evaluator and artifacts, new feature, candidate, persistence, clip and evaluation code. I used local fixture inspection and a separate metric calculation. I made no changes to the detector, labels, recordings or template.

The starting suite passed 103 tests in 14.07 s with Python socket connect, DNS and sendto denied. The hook is process-local. I made no external inference, paid requests, production DB connections or uploads. Both MP4 hashes, the G5 annotations and original template matched the preserved digests. No new independent recording was available.

I sampled source video using PyAV at real PTS relative to the 120 ms video origin. Vectus appears both at 2879 and 2881 s, consistent with [2878,2883) spanning the 2880 s split. This event explains 64 observations versus 63 eligible events. No baseline correction required. The known regions after exclusions total 666 s development and 244 s historical, including just two seconds of standalone editorial footage in the historical region. Eleven historical positives share a brand/product label with development events. Such repeats need not have identical creatives. These are AI-assisted annotations with roughly one-second granularity.

## Findings and fixes

* High impact for streaming tests. The first virtual feed searched a partly uninitialized time array. A 60 s prefix of 240 sorted samples followed by 240 zeros can return 480 samples. The corrected implementation slices at the durable cursor. It stores packet digests and uses a feature-versioned namespace.
* Missing audio bins could gain positive stability points because their sentinel vector was zero. I requested availability masking in scoring and boundary evidence. I also requested graceful handling of corrupted feature checksum JSON.
* No brand, recording position or reference labels found in the candidate logic. The runner selects the two test files and the evaluator reads annotations separately. The frozen decision settings were chosen using development. The earlier holdout was already disclosed. Neither cross-channel quality nor generalization to new recordings is verified. Thresholds remain sensitive to recording quality and broadcast conventions.

## Evidence and scoring

I independently rebuilt the reviewed mask, majority-exposure eligibility, descending-IoU greedy one-to-one matches and TP/FP/FN counts for A–G across three splits, six groupings and three thresholds. All 378 count triples agreed. At IoU 0.50 the catalog-free pooled count was 53/4/10 against G5 category-independent 2/0/61 or category-aware 1/1/62. Requiring only positive reviewed exposure gives 53/8/10, so precision depends on censoring. FP per reviewed hour is a sample statistic only. Event-duration metrics count whole unmatched intervals and are distinct from frame-level commercial coverage.

Development 36/2/1 falls to 17/2/9 on historical footage. Only 3 of 9 historical full-screen events matched. Their mean absolute end error was 4.92 s. All four pooled false positives carried HIGH_CONFIDENCE. Scores cannot be interpreted as calibrated probabilities.

* 687 versus 696 s shows a political panel continuing under the Lux L-band. 1245 and 1250 s show the ident then sponsor. At 1266 and 1269 s a news ribbon persists across different ad shots, so the ribbon does not establish editorial content.
* At 1237 s an anchor in a red studio explains a promo false positive. At 1775 and 3094 s genuine idents occur inside unmatched predictions. The inferred boundaries miss the IoU threshold.
* 2887, 2906, 2914 and 2934 s show JK, Indigo, Dollar and SEBI respectively. One [2882.52,2937.52) candidate merged all four. At 3018 s a separate creative lies inside another long uncertain span. At 3526 s an office scene follows a different creative but their combined proposal can still match the first. The 3544 s Vrinda and 3548 s Ayur sponsor cards merged with earlier material. The 3582 s L-band covers part of the channel graphic.

## Boundaries of verification

The detector works without catalog membership. OCR observations and catalog hints did not demonstrate an additional event gain over the temporal configuration. Unknown occurrences remain review candidates, without verified brand, product or creative assignment. The virtual clips use shared extraction and recompute accumulated decisions. Equality of final outputs cannot demonstrate real incoming-file timestamp repair or stable intermediate publication. The full pipeline measured cached OCR load, not a cold OCR extraction or ASR. I inspected recorded measurements and did not repeat a fresh timed decode.

## Independent recheck after checkpoint recovery

A separate offline rerun used Python -B, pytest -q -p no:cacheprovider, local model mode and a Python audit hook denying socket.connect, socket.getaddrinfo and socket.sendto. **126 tests passed in 41.19 s.** There were no surfaced network errors. This check covers the test process only.

I independently compared the final artifacts with the frozen run. All 378 count triples still agree across methods, splits, categories and IoU thresholds. Frozen and current split metrics match. Configuration F's raw predictions match the corresponding fields of finalVerified/queue.json, including model digest c3c46114aabe1240. The 14 overlay matches carry L-band labels. The sample provides little evidence for other geometries. Spot checks of the extracted thumbnails show a studio presenter at the first erroneous promo and multiple scenes inside the long merged commercial proposal. The other two unmatched short promos contain channel idents.

* Read-only SQLite checks returned ok for finalVerified, pilotVerified and ordered.sqlite3. The two candidate databases contain 104 and 12 candidate/review pairs respectively, with matching JSON, unknown brand and product, and no Product ID. All 348 keyframes opened and fell inside their respective intervals. Full and warm hour digests agree.
* Cold and warm hour wall times recorded by the harness were 138.526 and 7.933 seconds. The cold run includes 3.799 seconds reading existing OCR. The pilot took 14.631 seconds with zero OCR observations. The pilot produced six sponsor, five overlay and one promo proposals covering 111.52 of 126.92 seconds. Its accuracy is unverified.
* The corrected sequential logs showed contiguous coverage of 3,600,040 ms in 61, 31 and 13 packets, all restoring 14,401 samples with the same final 104 proposals. I verified 22, 12 and 5 predicted events crossing clip boundaries and checked packet digests in SQLite. There were 105 packet references, three final review records and no active pending rows. Settled prefix differences were empty at 5, 10 and 30 minutes. Use checked-clips-* and checked-prefixes.json. The earlier clips.sqlite3 is superseded.
* A further review flagged malformed optional OCR manifests as a possible cause of failure before inference. Missing OCR alone worked on the pilot. Full raw footage is decoded in batches, but aggregate feature memory still scales with duration. A long-running service would need an incremental state and retention policy.

## Final sign-off

The optional OCR guard now skips unreadable or malformed manifests, checks source identity and validates each sidecar from the same bytes it parses. A fresh independent run with the same Python socket restrictions passed **127 tests in 16.85 s**. The latest recorded warm replay took 15.002 seconds with no new frames decoded, including 2.742 seconds loading OCR. The output digest matches the earlier warm run, the timed cold run and a fresh hash of the queue. Replay timing varies by host load and disk state.

I reopened Detection_review.xlsx and checked all 104 candidate times, durations, classes, placements, scores, prediction states, occurrence IDs and review states against finalVerified/queue.json. All referenced keyframe files exist. The sheet contains 53 matched, 4 false-positive and 47 unscored rows. All 10 misses matched the error register. The 126 benchmark rows reconcile to experiments.json for counts, precision, recall and F1. I checked the detection report, architecture and artifact index against these results. Their local Markdown file links resolved.

Catalog independence **PASS**. Historical full-screen detection **FAIL**. Generalization **NOT VERIFIED**. Production readiness **FAIL**. No material mismatch remains in the reviewed deliverables. The historical recall target remains unmet.
