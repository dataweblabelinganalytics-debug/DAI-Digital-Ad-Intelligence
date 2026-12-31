# DAI local platform QC

## Current scope · full transcription cancelled

AJ stopped the full-recording speech pass. The verified 00:00:00–00:14:00
partial result is saved in `work/dai/platform01/partial_transcript.json` and
`partial_transcript.txt`. The original sealed cache is preserved. These are raw,
unverified ASR outputs. `cancelled.json` records the completed spans.

New offline jobs transcribe only the union of explicitly marked intervals.
Overlapping marks share speech coverage, and gaps between marks are excluded.
Saving a mark alone does not start transcription. Submit the selected marks to
run offline analysis. The full-recording release scripts are cancelled and
must not be resumed. Existing profiles and original media remain intact.

The isolated desk is selected at `http://127.0.0.1:8011/desk/`. Set S/E,
save each mark, select the marks and submit for offline analysis. The previous
selector is preserved in `work/dai/platform01/selected-desk-previous.profile`.
The local restart command from the project root is
`.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --port 8011`.
Large-v3 can still take time on CPU for the selected intervals.

29 December 2026 · isolated release retest

## Desk

Use [the local desk](http://127.0.0.1:8011/desk/). The recording header shows the run. Review offers Pending and Rejected. Select a row to inspect the proposal and evidence. Rejections need a reason. To reverse a rejection, choose it under Rejected, enter a reason and choose Reopen rejection. The earlier rejection stays in QC_History. Pending items have no verified duration. If the engine has insufficient evidence, the desk displays “Unclassified — review required”. Choose a supported type and placement after watching the footage. A pending interval can be ordinary programme content. Verify & publish is an explicit human decision.

### Comparing RAW and reviewed results · 30 December 2026

In Reports → Quality review, select the current recording or all ready recordings in the active profile (up to 100). The optional dates are inclusive and refer to the recording start in its configured time zone. A date filter excludes recordings with no known start. Clear dates to include those recordings. New uploads can include an optional UTC start. No broadcast date is inferred from a filename or import time.

Choose Excel or CSV and click **Download RAW Report** or **Download After QC Report**. Both use the same scope. The separate Verified results controls below still apply to the current recording. CSV uses a Section column. Excel has separate worksheets. Compare Tag_ID within Recording_ID. Pair the same scope and QC_revision for a simultaneous snapshot. A pre-review file has an earlier revision by design.

- RAW contains Proposals and Marks. The original proposal, confidence, evidence, matched identity and mark revisions come from the first stored snapshots. Origin LOCAL identifies Python proposals. Manual entries are labelled separately. Missing evidence and unassigned IDs remain unknown. Long Excel values are split into numbered parts in Long_values when needed.
- After QC keeps the 32-column expressreport sheet and its numeric elapsed durations in W and X. Approved and Corrected contain mutually exclusive commercial and sponsor occurrences. Other_verified, when present, holds other content such as editorial items. The five counters use all tag types. Approving unchanged fields through the desk counts as Approved even when the API action is EDIT. Splits and merges count as corrections. Rejected includes the reason and reviewer. Pending excludes obsolete jobs. QC_History keeps prior decisions, including reopened rejections.
- Count each final Occurrence_ID once. A split shares its parent Tag_ID across children. A merge has one occurrence with pipe-separated parent IDs and a JSON Tag_IDs list. QC_History maps each individual parent to its occurrence IDs. Verified_IDs is a cross-reference. Do not add it or expressreport to the detail counts. Pending, rejected and history rows contribute no verified duration. Empty verified output before manual review is expected.
- The admin API accepts BEFORE_QC, AFTER_QC, BEFORE_QC_CSV and AFTER_QC_CSV at POST /api/v1/reports. Supply recording_ids and optional date_from and date_to in YYYY-MM-DD. GET /api/v1/reports/qc-summary accepts repeated recording_ids and the same dates. Repeated equivalent requests reuse the queued or intact completed export for that revision. Playback links require the matching local desk and session.

## Isolation and rollback

The authoritative old profile remains work/dai/phase1/aaj-tak-1hr including its analysis cache. The SQLite-engine backup qc-archive01 includes managed media, decisions and pending queue work. Login sessions expire in copies. An independent restore qc-restore01 passed database, file and media hash checks. The cold bundle excludes regenerable analysis cache. Do not launch the archived queue for inspection. An old running job and two queued exports would resume. The read-only evidence and disposable replay are under work/dai/platform01.

The retest generated profile qc-run_fca75fc7edfd1a7b5ed0aa3738a0e7c4 and recording rec_dc7ec8fb549d58916c131d6b89185a5e. It started with zero operational records. Only reference sources, original media and verified immutable preview/frame maps were used. No previous transcript, creative, labels, evidence, G5 predictions or detection cache populated this run. Source SHA-256 f5db978e6e1fab5576c6cca6ab164779d56e114cc198845931acee39e2f4955a. H.264 1024×576 at 25 fps, AAC stereo 48 kHz. Video starts 120 ms after the container clock origin. Presentation time spans 90,001 frames, 3,600,040 ms. Display duration is 01:00:00. No fabricated audio at EOF.

After successful verification, the local profile file selects the retest on subsequent launches. From the project root use the following commands individually.

```powershell
Set-Location -LiteralPath 'P:\Media Project'
.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --port 8011
```

For rollback, stop the selected server before starting a different one. Use an explicit profile for a reversible one-off rollback, or restore the saved selector from work/dai/platform01/previous.profile after verifying it reads aaj-tak-1hr. To rehearse restoration again, use a new unused destination without overwriting any store.

```powershell
.\.venv\Scripts\python.exe -B phase1.py bundle restore qc-archive01 qc-restore02
.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --profile aaj-tak-1hr --port 8011
```

The earlier full-recording resume procedure is cancelled. Use the desk for
selected intervals only. Normal launches never reinitialize a store.

## Prior investigation

Old source src_aaj, recording rec_88e8c06b8f17115ed54578d8a697989e. The database had nine marks including five deleted, 53 reviews, 24 verified, 24 rejected and five open rows already superseded by deleted marks. No duplicated current exact same-placement event or exporter join inflation reproduced. Two distinct queued reports held the same 24 event IDs. At 00:52:32–00:52:42, FS and TB are distinct main and overlay events. The 3,152,280–3,162,280 ms references are 8e788c4ca9126579086f65eefe216cb0 and 7d71ef9c95844061b4736d55a04c193a. The old ad total was 00:04:08 summed and 00:03:31 visible. The original express export omitted rejected decisions by selecting verified occurrences only.

Six displayed two-second proposals were rejected. Five were stationary top graphics starting 00:52:24, 00:52:48, 00:52:54, 00:54:06 and 00:55:16. The sixth at 00:59:17 was a G6.1 main promo candidate. At 00:52:24–00:52:26 the graphic lasted 1,240 ms between 8dfaf0d1b0c245bcfda84ecccdbbe1cb and b4a4bc246d302bd2a30be2675fba0039. Subtracting rounded endpoints inflated it. There was no overlay speech or OCR evidence. The verified main ad continued beneath it. A role of UNKNOWN had no corresponding HTML option. Rejection rev_94740ee4efea5023b354e136ee7db7c9 covers 00:48:03–00:48:58, refs a9fc2331b3c6484c84ed3746c5dd9a26 to e90866d117033afbcc2fc81ac93e6650. It remains in Before QC. The old audit timestamp was recovered from the SQLite audit row. The final old selection had seven gaps across proposals including a 4,040 ms tail. Absence of an ad proposal is not proof of missing media.

## Scope and limitations

The shared source registration, media adapter and logging service feed the same offline analysis, review, persistence and reporting path. The relay records local raw MPEG-TS only. Replayed matching transport sequences at signalled reconnects are checked against source PTS and packet data. Clock resets can produce separate media epochs, each imported independently. Ambiguous reconnects, unmarked resets or changed encodings require inspection. Unresolved incomplete items wait for contiguous context. There is no new live connector. Model weights are reusable, but speech and evidence are isolated by recording. Verified creative matching retains independent event clocks. Original G6.1 cut thresholds are unchanged. The worker assembles contiguous media before detection. Explicit continuation fragments require matching evidence on the same track. Unsupported short graphics stay in review. All exact arithmetic in the legacy service is at source-mapped millisecond resolution, with source presentation ticks retained in source_pts.json. Sub-millisecond event arithmetic is unverified.

The prior ASR path pinned faster-whisper small. The new desk uses the multilingual Systran large-v3 conversion, revision edaa852ec7e145841d8ffdb056a99866b5f0a478, SHA-256 69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1. Runtime faster-whisper 1.2.1 and CTranslate2 4.8.2 reported CPU int8_float32 and 128 mel bins. All evaluation is local. OCR and Roman Hindi rendering stay separate from raw audio words and segments. No hosted provider calls, paid processing or production Neon.

## Actual listening checks

Four-second windows from the active proxy were checked against timestamped output. These listening notes are qualitative. No independently labelled reference set was available.

| Start | Observation |
|---|---|
| 00:00:01 | Music, no words returned |
| 00:00:17 | Greeting audible, opening words missing and name unreliable |
| 00:00:21 | Morning headlines broadly present |
| 00:00:25 | Introductory narration present, wording imperfect |
| 00:00:35 | Coal mine discussion audible, no word starts in this window |
| 00:00:57 | Travel and return mentioned, word timing or content disagrees |
| 00:01:07 | Relief work audible, returned words disagree |
| 00:01:19 | West Bengal and coal minister audible, spelling errors |
| 00:01:30 | Return after eight days, approximate match |
| 00:01:36 | NDRF identified, surrounding Hindi imperfect |
| 00:01:41 | Chief minister mentioned, words missing |
| 00:01:55 | Music and brief return to narration, no words returned |

The first 00:02:00 had 134 timed words. Its processing took 00:19:55. This laptop has 8 GB RAM and no CUDA device exposed to CTranslate2. Processing speed varies with memory pressure. The archived run had no aligned words for the initial excerpts. The earlier 00:47:57–01:00:00 artifact is retained for comparison.
