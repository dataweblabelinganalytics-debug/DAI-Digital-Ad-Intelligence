# DAI G6.1 catalog-independent detection report

**Decision — FAIL for production readiness.** The catalog-free detector materially improved the reviewed sample. Historical validation recall was 65.38%, below the initial 70% goal, with only three of nine full-screen spots recovered. The 104 proposals are for review only. Identity, ad payment and actual hour-wide commercial totals remain unknown.

[Architecture](DAI_G6_1_ARCHITECTURE.md) · [Independent QA](DAI_G6_1_INDEPENDENT_QA.md) · [Review workbook](../work/dai/g6_1/Detection_review.xlsx) · [Artifact index](../work/dai/g6_1/INDEX.md)

## Reference and comparison

AAJ_TAK_1HR.mp4 supplied 90,001 frames, 3,600.040 seconds from first video PTS. G5's separate AI-assisted review covers 1,080 seconds. The 77 rows include 11 editorial excerpts, two ambiguous institutional features and 64 ad or promotional events. The five-second Vectus sponsor at 2878–2883 s crosses the 2880 s split. Excluding it avoids leakage between split scores. This explains 64 versus 63. No change to G5 or its frozen SHA-256 83e1b3e5c706d97e907f2f7a50d88ffdc1faeeb82a00767d37797ff18c04ee1a.

The remaining known mask is 666 development seconds and 244 historical validation seconds. Reviewed editorial is a negative for advertising. Excluded or unseen footage is never a negative. Reference times are roughly one-second estimates. This sample overrepresents ads. Only two seconds of historical standalone editorial were reviewed. Eleven historical positives share a brand/product label with development. No fitted model, creative lookup, ASR or transcript training was used. Thresholds were selected on development. The historical section had already been seen in G5. Neither supplied recording is a fresh test. Human verification and unseen-video generalization are outstanding.

Each eligible proposal has more than half its duration inside the known mask. Temporal IoU uses original start and exclusive end. Highest IoU pairs first, then chronological input order for ties, with no reuse. Strict matching requires the same class. Eight F proposals partially overlap reviewed time, four of these are excluded. Scoring every proposal with any positive reviewed overlap gives 53 TP, 8 FP, 10 FN and 85.48% F1. G5 originally required fully covered proposals. Both G5 proposals are fully covered so its result is unchanged. The broad comparison counts promotions.

| Primary IoU ≥0.50 | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|
| G5 category-independent |2|0|61|100%|3.17%|6.15%|
| G5 category-correct proxy |1|1|62|50%|1.59%|3.08%|
| G6.1 development |36|2|1|94.74%|97.30%|96.00%|
| G6.1 historical |17|2|9|89.47%|65.38%|75.56%|
| G6.1 pooled, either rule |53|4|10|92.98%|84.13%|88.33%|

G5's main track was treated as full screen, which mistyped a sponsor. G6.1's class-correct and class-independent matches coincide here. This does not establish reliable classification outside the labeled windows. Pooled recall misses the preferred 85% target. The combined sample and development both exceed preferred precision and F1. Historical precision clears 80% while F1 falls below 82%. Long-term 90/90/90 is unmet.

| G6.1 type | Hour proposals | Scored TP / FP / FN | Historical TP / FP / FN | Pooled F1 |
|---|---:|---|---|---:|
|Full screen|42|23 / 1 / 6|3 / 1 / 6|86.79%|
|Overlay|27|14 / 0 / 0|7 / 0 / 0|100%|
|Sponsor|24|11 / 0 / 2|5 / 0 / 2|91.67%|
|Promotion|11|5 / 3 / 2|2 / 1 / 1|66.67%|

| IoU | Pooled TP / FP / FN | Historical TP / FP / FN | Pooled F1 | Historical F1 |
|---|---|---|---:|---:|
|0.30|55 / 2 / 8|18 / 1 / 8|91.67%|80.00%|
|0.50|53 / 4 / 10|17 / 2 / 9|88.33%|75.56%|
|0.70|46 / 11 / 17|13 / 6 / 13|76.67%|57.78%|

Absolute errors for matched starts, ends and durations averaged 0.620, 1.013 and 0.635 s pooled. Historical errors were 0.412, 1.741 and 1.588 s respectively. Combined endpoint MAE 0.817 s pooled and 1.076 s historical. Historical full-screen end MAE was 4.92 s. These statistics exclude missed events. Short sponsor boundaries and one-second reference granularity limit interpretation.

## G5 failure analysis and G6.1 errors

The G5 proposal stage grouped regex hits by pattern and image region. Neither a shot nor a logical cut could create a placement in the absence of a matching string. All 37 development positives stopped at that gate. [The register](../work/dai/g6_1/causes.json) lists the observed OCR counts and internal cuts per event. Its raw_catalog_hits field counts overlaps with emitted G5 placements. There were no emitted placements in development.

| Development interval | Evidence | Diagnosis |
|---|---|---|
|379–391 s overlay|10 of 12 OCR samples nonempty, zero shots|A perimeter change can leave the main picture intact. OCR did not generate an identity.|
|1243–1247 s promo|Zero of four nonempty, one shot|The ident lacks usable OCR evidence.|
|1247–1253 s sponsor|Six of six nonempty, two shots|Text alone cannot bypass predefined membership.|
|1253–1268 s full|Six of fifteen nonempty, fourteen shots, nine internal main cuts|Shot splitting would fragment this creative. Paired acoustic and visual boundaries join it.|

English OCR on small, compressed and mixed-script pictures can lose text. The G5 evidence cannot attribute every miss to compression. The catalog gate is directly established. G5 had no independent acoustic proposal path. Rapid topics, ordinary graphics, a persistent ticker over commercials and false associations with news mentions remain relevant confounders. The first development prototype generated 81 false positives by splitting internal cuts and treating moving borders as panels. Requiring sustained acoustic evidence, using surrounding break context and stabilizing panel tests reduced these errors. No tuning used the historical scores.

Four primary false positives all received HIGH_CONFIDENCE. The score is not a probability. An anchor at 1237 s resembled a promo. Predictions at 1773.28–1776.52 and 3092.28–3096.76 s cover parts of real idents but missed the required overlap. The 2882.52–2937.52 s proposal combines four separate spots. The reference at 3013 s is swallowed by a proposal spanning an excluded feature. At 3495.76–3535.76 s a combined proposal matched one event but missed Muthoot. Two subsequent sponsor cards were absorbed into the earlier card. These errors leave 123 s of unmatched reference events and 70.72 s of unmatched proposal duration inside the mask. Those numbers measure event failures, not mutually exclusive misclassified seconds.

## Feature contributions

All methods use the same reviewed intervals. Time is detector-only over shared extracted features, apart from archived G5. Process peaks in experiments.json are cumulative high-water marks from one process. They are not independent per-method memory measurements. The G5 archive has its own measured costs.

| Run | Hour candidates | TP / FP / FN | P / R / F1 % | Missed / wrong s | FP per reviewed h | Fragmented / merged | Queue union s | Detector s |
|---|---:|---|---|---|---:|---|---:|---:|
|A G5 time-only|2|2 / 0 / 61|100 / 3.2 / 6.2|748 / 0|0|0 / 0|7|archive|
|B visual|114|35 / 33 / 28|51.5 / 55.6 / 53.4|354 / 223|130.5|15 / 6|1369.96|1.00|
|C audio|65|25 / 6 / 38|80.6 / 39.7 / 53.2|305 / 35.8|23.7|2 / 2|1845.92|0.14|
|D visual + audio|92|39 / 7 / 24|84.8 / 61.9 / 71.6|210 / 139.28|27.7|1 / 9|1810.40|0.60|
|E with context|104|53 / 4 / 10|93.0 / 84.1 / 88.3|123 / 70.72|15.8|1 / 4|1489.44|0.69|
|F optional OCR, catalog off|104|53 / 4 / 10|93.0 / 84.1 / 88.3|123 / 70.72|15.8|1 / 4|1489.44|1.13|
|G catalog hints|104|53 / 4 / 10|93.0 / 84.1 / 88.3|123 / 70.72|15.8|1 / 4|1489.44|1.62|

Fragmentation counts references overlapping multiple eligible predictions by at least 25% of the shorter interval. Merging counts predictions meeting that rule for multiple references. These are diagnostic counts. FP per hour divides by 910 reviewed seconds, with no claim about the rate on unseen footage. The strongest measured gain over D was temporal and layout context with 14 extra matches. E, F and G yielded identical event metrics. F retains optional text to aid human review without a catalog. G adds hints after detection. Mode C can only propose the default main category.

## Review workload and continuity

All 104 candidates are UNKNOWN and NEEDS_REVIEW. There are 77 main proposals and 27 independent overlays, of which 26 are L-band and one is left-side. All 14 matched overlays are L-band. Other regions remain unverified. Twelve main groups include eight multi-item groups and four singletons. These are inferred break groups. Queue durations sum to 1,502.16 s. Union is 1,489.44 s, about 24 min 49 s. This is potential review time, not verified commercial airtime. An overlay at 3295.28–3308 s overlaps a main proposal. News footage around the 690 s panel remains on the separate unclassified timeline.

The 5, 10 and 30 minute feature prefixes produced 0, 2 and 50 proposals in 0.107, 0.237 and 0.604 s of decision work. Complete main coverage. No settled ID differences outside the last 32 s context window. The prefixes share the decode. The original 126.920 s pilot decoded 3,173 frames without OCR, returning six sponsor, five overlay and one promo proposal in 14.63 s. Its 111.52 s of proposed coverage deserves manual scrutiny. No independent pilot metrics were inferred.

| Virtual size | Packets | Predictions crossing cuts | Coverage | Final differences | Reconciliation wall s |
|---|---:|---:|---:|---:|---:|
|60 s|61|22|3600.040 s|0|29.60|
|120 s|31|12|3600.040 s|0|22.38|
|300 s|13|5|3600.040 s|0|5.69|

All packet runs restored 14,401 observations including the 40 ms final tail. Output agreed with full-file inference on 104 event records. EOF had zero pending stream rows. This checks reconstruction under a shared media clock. It cannot prove correct boundaries for a missed ad or independently joined live recordings.

## Performance, integrity and regression

The authoritative full measurement is finalVerified/cold.json. From source hash through stream decode, feature extraction, optional existing OCR read, detection, keyframe output, JSON/SQLite persistence and integrity checks, wall time was **138.526 s**. RTF 0.03848. Media 119.255 s, features 14.716 s, OCR load 3.799 s, detector 0.302 s. CPU 404.73 process seconds, 36.52% of eight logical processors. Peak process working set 571.8 MB. Cache and results about 554.33 MB, including a 421,888-byte candidate DB. GPU usage unavailable. No fresh OCR inference or speech transcription was included. G5's 690.82 s was a serialized stage sum including OCR generation. The two times cannot be used to claim a like-for-like acceleration.

The earlier whole-film thumbnail mapping peaked at 940.7 MB. Batching mapped pages reduced the observed peak. An earlier warm run took 7.933 s. Another under changing disk conditions took 71.434 s including 56.789 s reading OCR. Combining verification and decoding of each JSON sidecar in a single read reduced file opens. The latest replay took 15.002 s including 2.742 s OCR, 10.149 s media validation, peak 219.54 MB and 12.00% CPU. Host contention and filesystem caching confound timing differences. No speedup guarantee. Warm runs decoded zero new frames and produced the same queue digest as cold. Timed cold measurement preceded the optional OCR robustness patch. All observed results remained identical. The supplied material meets the 30 minute processing target.

SQLite reopened with integrity ok. There are 104 candidate/unknown pairs in the hour database and 12 in the pilot. No verified occurrence or fabricated product was created. The ordered database contains 105 packet references. Repeated calls preserve occurrence IDs. Candidate evidence includes timestamps, normalized visual summaries, audio range, optional text, trigger, score, model version and three keyframes. Main and placement rows are kept separate. The Excel review copy contains only the detector's 104 proposed events on its Candidates sheet, plus 10 unmatched reference rows and separate benchmark metrics. Reference status comes from prior AI-assisted review. Original Template.xlsx, G5 frozen annotations, MP4s and pilot database were preserved.

Baseline 103 passed. Final local network-denied pytest 127 passed in 24.72 s. See regression.xml and independent report. Python audit hooks cover the test process. There were zero external provider calls, uploads, Neon operations or paid credits in G6.1. Actual expenditure USD 0.00.

| Failure | Diagnosis and resolution |
|---|---|
|Virtual replay warnings and stalled old run|Search over uninitialized time suffix could expose stale memory. Stopped that trial. Restricted inference to committed packets. Synthetic prefix guard and all real sizes pass.|
|Missing audio scored as stability|Zero padding affected spectrum scores. Require actual observations and adequate coverage. Synthetic gap and silent tests pass.|
|Malformed feature checksum|Invalid JSON no longer stops processing. Rebuild on invalid metadata. Regression passed.|
|Breaking graphics treated as sponsor frame|Outer stability and global motion lacked a center change check. Added real center-motion requirement. Synthetic rapid graphics test passes.|
|Optional malformed OCR|Unreadable seals, missing metadata and invalid sidecars now skip safely. Reproduced JSON error and reran both recordings.|
|Transient version mismatch|A replay compared model digests while source edits were in progress. Fixed-code rerun has zero field differences. Use checked-clips files only.|
|False positives and merged spots|Still open. Four unmatched predictions include a studio presenter and a 55 s merge. Timing thresholds and confidence need independent calibration.|

The selected configuration was fixed before historical scoring. Subsequent bug fixes reproduced all 378 count triples in the frozen run. No new tuning was selected against historical results.

## Verdicts

| Area | Verdict |
|---|---|
|Catalog independence|PASS|
|Advertisement candidate generation|PASS WITH LIMITATIONS|
|Advertisement classification|PASS WITH LIMITATIONS|
|Full-screen detection|FAIL|
|Overlay detection|PASS WITH LIMITATIONS|
|Temporal segmentation|PASS WITH LIMITATIONS|
|Clip continuity|PASS WITH LIMITATIONS|
|Processing performance|PASS WITH LIMITATIONS|
|Database reliability|PASS WITH LIMITATIONS|
|Accuracy validation|PASS WITH LIMITATIONS|
|Generalization to unseen footage|NOT VERIFIED|
|Production readiness|FAIL|

Next recommendation only — obtain fresh, human-labeled footage with substantial ordinary programming, group repeated creatives by source and validate separation of adjacent ads and short cards. No G6.2 work started.

## Local reproduction

In PowerShell with the existing project environment activated, run these from the project root. Use a new run name for an isolated cold cache. The benchmark uses existing G5 sidecars when available. No credential setup required.

```powershell
Set-Location 'P:\Media Project'
. .\.venv\Scripts\Activate.ps1
python -m pytest -q
python -m digital_content_detection.dai.g61run input_videos/AAJ_TAK_1HR.mp4 hourReplay
python -m digital_content_detection.dai.g61run input_videos/AAJ_TAK_1HR.mp4 hourReplay
python -m digital_content_detection.dai.g61run input_videos/AAJ_TAK.mp4 shortReplay
python -m digital_content_detection.dai.g61eval
python -m digital_content_detection.dai.g61clips
```

The second hourReplay invocation reuses the cache. The evaluator reads the supplied fixture and recomputes A–G scores under work/dai/g6_1. The clip command recomputes the three prefix and three packet comparisons. Use the archived workbook as a snapshot. To rebuild it on this Windows host with the bundled spreadsheet dependency, use the following commands. Its inputs are finalVerified/queue.json, experiments.json, false-negatives.json and the frozen reference.

```powershell
$runtime = "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node"
$build = Join-Path $env:TEMP 'dai61-book'
New-Item -ItemType Directory -Path $build -Force
if (!(Test-Path "$build/node_modules")) {
    New-Item -ItemType Junction -Path "$build/node_modules" -Target "$runtime/node_modules"
}
Copy-Item work/dai/g6_1/review.mjs "$build/review.mjs" -Force
& "$runtime/bin/node.exe" "$build/review.mjs"
```
