# DAI G5 · One-hour offline validation · 20 December 2026 IST

**Production readiness — FAIL.** Visual processing and persistent replay worked on the supplied recording. The six-pattern English OCR catalog produced two unverified placement proposals. The blind sample contained 57 advertising observations and seven promotions. Do not use these proposals for billing or audience measurement.

[Timeline, registers, evidence and artifact index](../work/dai/g5_1hr/REGISTERS.md) · [QA JSON](../work/dai/g5_1hr/qa.json) · [Independent review](DAI_G5_INDEPENDENT_QA.md) · [Excel sample](../work/dai/g5_1hr/AI_review_sample.xlsx)

## G5.1 · Recording

AAJ_TAK_1HR.mp4 in input_videos. 266,750,818 bytes. SHA256 f5db978e6e1fab5576c6cca6ab164779d56e114cc198845931acee39e2f4955a. H.264 1024×576, 90,001 frames constant 25 fps, 40 ms spacing. Container 3,600.160 s. First video PTS 0.120 s. All reported event times are relative to this origin, ending at 3,600.040 s exclusive. AAC stereo 48 kHz starts at container zero, duration 3,600.138 s. Stream metadata implies a 22 ms tail difference. Decoded audio ended at relative 3,600.026 s (14 ms short), 168,756 decoded audio frames including pre-roll. No video gaps or flagged corrupt frames. Audio gap −78 to −59 ms precedes frame zero. The detector conservatively reports null coverage because of this gap. The main timeline tiles the full video. Visible blocking around 3544 s remains despite clean decoder flags.

## G5.2 and G5.9 · Benchmarks

Intel i5-8250U, eight logical processors. No GPU measurement. Shared sequential decode with real prefix checkpoints, Windows OCR in parallel 120 s batches, independent detector, packaging and SQLite pass per prefix. The seconds below sum stages as if serial, apportion OCR time by shard fraction and exclude 1.57 s shared loading, model inference and annotation. These are neither six independent cold decodes nor measured wall time for a complete transcription pipeline. The first 120 JPEGs were reused after interruption. CPU approximates process CPU seconds divided by serialized seconds and eight processors. OCR worker peak sampled separately. Memory in decimal MB, database in KiB.

| Video min | s | RTF | CPU % | Python / OCR peak MB | JPEG + OCR MB | DB | Frames | OCR | Audio frames | Shots | Main | Candidates |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|2|17.65|.147|11.74|91/126|6.96|44|3000|120|5625|7|3|0|
|5|46.84|.156|11.87|92/129|16.79|48|7500|300|14063|28|5|0|
|10|124.68|.208|11.73|92/129|32.33|60|15000|600|28125|78|13|0|
|15|217.65|.242|11.65|92/129|49.14|64|22500|900|42188|90|13|0|
|30|423.80|.235|11.70|94/129|88.76|232|45000|1800|84375|431|119|0|
|60 + 40 ms|690.82|.192|11.88|114/133|172.82|416|90001|3601|168751|1024|224|2|

All shorter prefixes matched the full run's common main starts, shots and placements. Each prefix deferred its tail. EOF sent the last tail to review. No duplicate candidate records or fatal errors. No earlier brands, products, repeats or overlays. Sponsor classification unavailable throughout. Audio frames measure energy observations, not speech segments. Detailed process counters and warnings are in progressive.json, decode-progress.json and ocr-progress.json.

Decode 367.39 s, OCR 315.24 s, analysis 8.19 s including 2.85 s fingerprints and 4.99 s packaging plus storage. Decode process read/write counters 538.26/165.63 MB include hashing. RSS checkpoints 66.9, 74.3, 77.8, 71.0, 81.2, 101.5 MB. Accumulating samples explain some growth. No leak diagnosis from one run. Initial two-minute decode 40.23 s versus 7.34 s after scaler reuse and single-thread resize with images already present. Image reuse confounds the improvement. Empty candidate fingerprint step dropped from about 2.68 s to 0.011 s by skipping demux.

All six fresh fingerprint entries missed. Warm full replay hit 1/1, reused 3601/3601 samples and decoded zero new frames. cached.json shows 1.17 s analysis plus 1.58 s load before checksum enforcement. checked-replay.json shows 1.681 s analysis plus 11.109 s validation/load, 12.790 s combined, RTF .00355, 94.8 MB peak, 12.55% analysis CPU. Cold benchmark predates manifest checks. Replay CPU excludes load. The reproduced counts describe the source.

Linear extrapolation only, 11.51 s/min, 690.82 s/hour. Input, signals, audit evidence, speech and replication excluded from disk projections.

| Hours | Serial compute hours | JPEG + OCR GB | SQLite MB |
|---:|---:|---:|---:|
|1|.192|.173|.426|
|6|1.15|1.04|2.56|
|12|2.30|2.07|5.11|
|24|4.61|4.15|10.22|

1/5/10 simultaneous feeds imply 0.192/0.959/1.919 serial worker equivalents and 4.15/20.74/41.48 GB image cache daily. Five leaves little serial headroom. Ten exceeds it. No concurrency or day-long soak test. Prefix recomputation grows superlinearly over many clips. ASR would add substantial load.

## G5.3, G5.4 and G5.8 · Blind review and accuracy

[Protocol](../work/dai/g5_1hr/blind/REVIEW.md) and [frozen rows](../work/dai/g5_1hr/reference.json). Independent AI-assisted visual review and selective audio, no human labels. Sample biased toward ads. 77 observations partition 1,080 s across eight windows. Approximate one-second resolution. Reference frozen before scoring. No catalog tuning. Holdout starts at 2880 s. Recurrent brands cross the split. Two ambiguous institutional features (165 s), editorial excerpts and one five-second sponsor crossing the split are excluded from positive counts. Only predictions fully within known reviewed windows qualify. All predictions qualified.

| Reference type | Observations | Seconds | Holdout TP / FP / FN | Pooled TP / FP / FN | Pooled precision / recall / F1 |
|---|---:|---:|---|---|---|
| Full screen |29|535|0/1/9|0/1/29|0 / 0 / 0|
| Overlay |14|98|1/0/6|1/0/13|100% / 7.14% / 13.33%|
| Sponsor |14|86|0/0/7|0/0/13|undefined / 0 / 0|
| Promo |7|42|0/0/3|0/0/7|undefined / 0 / 0|
| Editorial excerpts |11|154|excluded|excluded|unscored|
| Unknown |2|165|excluded|excluded|unscored|

One-to-one highest temporal intersection over union ≥ .50 with same broad category. A main candidate counts as full screen and other tracks as overlay for evaluation. This proxy cannot classify sponsors or promos. Separate endpoint check requires both within ±2 seconds. Development 0/0/37. Holdout 1/1/25, precision 50%, recall 3.85%, F1 7.14%. Pooled 1/1/62, 50%, 1.59%, 3.08%. Excluding promos gives 1/1/55, recall 1.79%. Tiny prediction denominator. Time-only matching gives 2/0/61 pooled. Neither proxy measures confirmed sales.

* 3543–3546 s Vrinda Life is a sponsor. Correct brand and sampled endpoints. Main proxy gives one wrong-class prediction (3 s).
* 3580–3584 s bottom text Aloevera Kanti overlaps 3579–3584 s Patanjali Herbal bath soap L-band. Start +1 s, end exact, duration −1 s. Partial text, no exact product or geometry. Both temporal matches within tolerance. Mean absolute start/end/duration errors 0.5/0/0.5 s across two matches. Exact brand 1/2 including abstentions, product 0/1 known, broad type 1/2 and exact placement 0/2. No robust generalization.
* Unmatched strict events total 751 s (237 s holdout), including promos. Adding the one uncovered second gives 752 s (238 s holdout) without correct-class coverage. Commercial only 709 s unmatched, 710 s uncovered. Duplicate proposal rate 0/2. No confirmed occurrences to estimate a verified duplicate rate.

Advertising union 719 s in sample, 57 observations, 33 brand labels and 39 distinct known brand/product labels. Overlapping underlying news was not separately annotated. Full-hour editorial and commercial totals, unique creatives and repeat frequency are unknown. Two distinct candidate signatures cover seven seconds, one brand and one product string, no repeated signature. Zero verified ad writes. Reference brand/product recurrence includes Vectus water tanks ×5, Rajnigandha pan masala ×3 and eight pairs ×2. Product recurrence does not prove identical creative. Six contiguous full-screen runs contain 11, 5, 4, 4, 3 and 2 spots. See qa.json for boundaries.

| Requested category | Evidence and disposition |
|---|---|
| Full screen |29 missed. One sponsor misclassified by proxy|
| Consecutive spots |Missed, e.g. Bridgestone followed by Indigo|
| Multiple in one break |Missed, 1253–1438 s|
| Repeated ads |Recurring apparent creatives missed, exact identity unverified|
| Short |Three-second cards seen, Vrinda timed but mistyped|
| Long |40 s Tata Power missed|
| Channel self promotion |Idents missed|
| Program promotion |3081 s tune-in missed|
| Sponsored news |Monte Carlo headlines missed|
| L-band |One partial bottom hit, no complete geometry|
| Bottom banner |Lower component detected once, standalone unverified|
| Top banner |Unable to verify|
| Side banner |Left component missed, standalone unverified|
| Picture in picture |Unable to verify|
| QR code advertising |Unable to verify|
| Studio branding |Commercial status unverified|
| Sponsorship logos |Vrinda name detected, sponsorship missed|
| Product placement |Unable to verify|
| Static ads |Sponsor cards observed, static duration unverified|
| Animated ads |Ultravolt animation missed|

No category declared absent across the whole hour. Lux at 690 s overlays political discussion. At 3580 s the main track coexists with the lower proposal but lacks verified editorial semantics. No detected ordinary-news brand or channel-logo false alarm among these two predictions. Multiple brands appear in DS Group footage, extraction missed. Controlled tests cover same-brand products, revised packaging, claims, language and exact repeats. Creative key includes duration. Different lengths require separate evidence. No demonstrated real multilingual or multi-brand attribution.

## G5.5–G5.6 · Continuity and recovery

Ordered virtual 60/120/300 s clips yielded 61/31/13 packets including a final 40 ms. SQLite stored ordered samples, cuts, levels and pending tails. Each prefix rebuilt decisions using only evidence so far. All restored 3601 samples and 1024 cuts. Final main boundaries and placement rows equal full processing for all three, excluding derived fingerprints. No extra split, merge, missing proposal, timestamp drift or lost coverage relative to full output. Final disposition REVIEW. Pre-video gap excluded in virtual feeds. These simulations reuse the continuous decode, so cannot test independent-file decoder resets.

Reference observations crossing those edges numbered 14/8/3 respectively. Examples include news at 120 s, KING at 1320 s, Vectus at 2880 s and honey at 1800 s. Detectors missed these adverts in both modes. Neither detected placement straddles an edge. Successful real ad carryover and accurate multi-clip news identity remain unverified. Tests cover synthetic pending joins, overlapping layers and shots without logical cuts.

* Interrupted decode restarted at frame zero with completed images reused. Full decoder state recovery unavailable.
* Killed an isolated Windows OCR process after one of twenty copied frames. Recovery regenerated all twenty in 1.56 s. Reopening accepted the completed shard. See recovery/result.json. SHA manifests added after validating existing JPEG dimensions and structure. They protect subsequent reuse, without retrospective proof of the original OCR. Failed shards retry on explicit restart. Worker timeout 600 s.
* Synthetic database interruption between writes, SQL abort trigger, interrupted pending clip restart, missing/out-of-order rejection, duplicate replay, altered image, malformed sidecar, empty OCR and silent VFR tested locally. Mock malformed AI and timeouts covered with bounded attempts. No real provider retries. Filesystem power loss untested.

## G5.7 · OCR and speech

Windows English OCR, no Hindi engine installed. 812/3601 empty. Devanagari and mixed scripts unreliable. English text sometimes partial, e.g. decorated Vrinda Life and separate Aloevera / Kanti lines. Four 20 s excerpts at 60, 1320, 2280, 3360 seconds. No catalog hits at any rate.

| Interval ms | Samples | Nonempty | OCR s |
|---:|---:|---:|---:|
|2000|40|24|3.36|
|1000|80|51|6.31|
|500|160|105|10.45|
|250|320|212|20.62|

Retrospective sampling every 2 s plus the second after shot changes on the 250 ms grid retained 139 samples, 79 nonempty. No additional evidence to trigger catalog bursts. No adaptive runtime measurement. Keep 1 s provisionally. Higher sampling alone did not resolve catalog coverage.

Eight 12 s probes using local Faster Whisper small CPU int8. First word/VAD probe 135.02 s, peak 1.047 GB. Seven bounded greedy probes 7.18–15.50 s each, peak 726 MB. Eleven sampled lines supplied to mock packaging. Transcription garbled and repetitive, Roman rendering preserves errors. Music and fast delivery in ad footage complicate review. No isolated multi-speaker or overlap accuracy, WER or speech timing benchmark. The hour run supplied no semantic speech cuts. Manual editorial titles describe reviewed visuals only.

## G5.10–G5.12 · Persistence, reporting and cost

Six final-* SQLite databases and ordered.sqlite3 passed integrity checks. Logical links checked in application code. No SQL foreign key enforcement in this schema. Final full DB stable across warm runs at one source, one evidence document, one fingerprint record containing two signatures, 226 proposals and review rows each, 225 held jobs. Zero verified products and occurrences. Synthetic IDs, approval history, pending recovery and mock outbox tested independently. No Neon or PostgreSQL connection. Historical unprefixed trial databases retained, including an obsolete EOF status in 3600040.sqlite3. Use final-3600040.sqlite3.

AI_review_sample.xlsx copies template parts and populates 77 sampled rows, preserving header order and styles. Eleven editorial descriptions with 7–8 word titles and 20–25 word English sub-stories. Elapsed clip times only. Brand and product fields reserved for advertising. Promo details and ambiguous features remain in reference.json. No guessed clock, payment information or programme schedule. Genre labels provisional. This is an AI-assisted review worksheet, not automatic hour-wide classification.

226 potential packages, 225 unique, one duplicate avoided, 225 cache hits possible on replay. Proxy 142,253 text tokens at 3.5 characters per token, 67,500 output tokens at 300 per job, 845 images assumed 500 tokens each for illustration. No live token count. Hypothetical standard rates per million input/output tokens from [OpenAI GPT-5 mini](https://developers.openai.com/api/docs/models/gpt-5-mini) USD 0.25/2 and [Gemini 2.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/pricing) USD 0.10/0.40. Approximate text-only per hour $0.171/$0.041. With visual assumption $0.276/$0.0835 per hour or $6.63/$2.00 per channel-day respectively. Reuse could avoid this simulated cost on exact repeats. Actual image pricing, tokenization, hidden reasoning and longer speech may change costs. No external AI calls, no project upload, no production DB, actual USD 0.00.

## G5.13–G5.14 · Defect register and sign-off

| ID | Severity | Component and cause | Correction and evidence | Status |
|---|---|---|---|---|
|01|High|Store registered product before rejecting conflicting automation|Check conflict first, test_catalog_guard|PASS|
|02|High|Store omitted creative and advertiser identity|Persist IDs and advertiser, test_identity|PASS|
|03|High|Signals trusted empty or changed index|Check source, index and image hashes, retry degraded OCR, test_bad_index|PASS WITH LIMITATIONS|
|04|Medium|Local fingerprint demux on empty list|Short circuit, test_no_empty_demux, prefix replay|PASS|
|05|High|Virtual comparison reused full decisions and left EOF awaiting more|Replay persisted packets, test_virtual_resume and three spans|PASS WITH LIMITATIONS|
|06|High|Warm evidence lost fingerprints due to stale result list|Restore list before persistence, test_cache_evidence, replay|PASS|
|07|Medium|G5 trial decision in identity made obsolete tail duplicate|Exclude disposition, clean final namespace, 226 stable rows|PASS|
|08|High|G5 ready marker ignored source, image and OCR corruption|SHA manifests and bounded wait, test_shard_recovery, real OCR interruption|PASS WITH LIMITATIONS|
|09|Medium|Cached metrics counted old OCR worker peak|Zero on warm replay, test_cache_evidence|PASS|
|10|Critical|English catalog and sparse language evidence miss most ads|Frozen score retained for comparison. Requires new detection work|FAIL|

Baseline 88 passed. Final network-denied suite 103 passed in 6.53 s. Independent 103 in 5.23 s. This includes two additional tests for duration variants, corrected reviews and multi-brand candidates. New modules under src/digital_content_detection/dai are g5scan.py, g5speech.py, g5ocr.py, g5.py, g5report.py and g5excel.py. Updated store.py, signals.py and local.py. Added tests/test_g5.py. No catalog or source edits for target brands. See independent review for remaining limitations.

| Area | Verdict |
|---|---|
|Functional correctness|PASS WITH LIMITATIONS|
|Ad accuracy|FAIL|
|Brand identification|FAIL|
|Product identification|FAIL|
|Clip continuity|PASS WITH LIMITATIONS|
|Database reliability|PASS WITH LIMITATIONS|
|Processing performance|PASS WITH LIMITATIONS|
|Production readiness|FAIL|

Next recommendation only — collect human labels on new footage, validate Hindi and mixed OCR, improve catalog-independent creative retrieval and placement classification, then retest unseen clips with complete ASR. No next milestone started.

## Reproduce locally in PowerShell

```powershell
Set-Location 'P:\Media Project'
python -m pytest -q
python -m digital_content_detection.dai.g5 cached
python -m digital_content_detection.dai.g5 cached clips
python -m digital_content_detection.dai.g5report
python -m digital_content_detection.dai.g5excel
```

For recovery of this same CFR recording only, run the following in order. The benchmark harness expects the supplied recording, local model, Windows OCR, FFmpeg and archived measurements. It is not the universal ingest command. Re-running uses existing databases and rewrites derived analysis. Preserve progressive.json and ocr-progress.json as original timing records. Reused runs are not cold benchmarks.

```powershell
python -m digital_content_detection.dai.g5scan scan
python -m digital_content_detection.dai.g5scan ocr
python -m digital_content_detection.dai.g5speech
python -m digital_content_detection.dai.g5ocr
python -m digital_content_detection.dai.g5
python -m digital_content_detection.dai.g5 cached
python -m digital_content_detection.dai.g5report
python -m digital_content_detection.dai.g5excel
```
