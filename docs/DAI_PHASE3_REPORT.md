# DAI Phase 3 v2 | Local testing and handoff

28 December 2026 · Local acceptance complete for the temporary desk and offline reporting. Shared deployment remains pending. AJ approved this temporary local screen while the separate frontend is in development.

## Start tagging

From PowerShell on this PC, use the existing Python 3.12 environment. If the server is already running, open [the desk](http://127.0.0.1:8011/desk/) directly. Use the same host throughout. Do not start a second worker on the same profile.

```powershell
Set-Location -LiteralPath 'P:\Media Project'
.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --port 8011
```

The internal launcher name is retained for compatibility. It starts the v2 API, desk and worker. Keep this terminal open. Ctrl+C stops a foreground run. The Flask development warning is expected. Never expose this server to a LAN or the internet. The temporary desk uses the documented local demo admin account automatically. It is not production authentication. Use a separate browser profile for role tests or other demo servers on the same hostname. Browser cookies are shared across ports. If the eight-hour session expires, reload. Save marks before changing recordings, tabs or reloading. Unsaved form fields are temporary.

1. **Logging desk** mein Aaj Tak pilot recording already ready hai. Nayi MP4/MKV ke liye **New recording** select karo. Limit 2 GiB. Source select karo ya add karo. Same bytes ka repeat upload tabhi distinct choose karo jab alag airing ho.
2. **Single item** select karo. Video par start ke liye S aur end ke liye E use karo, ya buttons aur HH:MM:SS fields use karo. End boundary exclusive hai. Frame buttons se exact frame select karke mark karo. Agar proxy ka frame index available nahi hai, stepping whole second se start hogi. Playback position pause par save hoti hai.
3. **Ad position** select karo. Overlay ke liye paused video par **Draw region** use karo. Ek L-band ke dono rectangles ek group mein rakho. Do independent ads ke liye alag marks save karo. Category aur sentiment optional hain. Sentiment ke saath target aur supporting words zaroori hain. Roman Hindi notes allowed hain.
4. **Save mark** se database mein revision save hota hai. Mark select karke **Manual review** par click karo. Complete single item aur ek position chahiye. Manual submission detector, OCR ya ASR nahi chalata. **Offline analysis** separate action hai jo local worker ko queue karta hai. Breaks, ranges aur incomplete items ke liye ise use karo. Processing jobs expand karke state dekho.
5. **Review** mein placement, type, brand aur variant check karo. Unknown identity blank rakho. Confirmed catalog mapping ke liye checkbox tick karo. Decision reason likho aur **Verify & publish** select karo. **Reject** ke liye bhi reason required hai. Previously resolved item ko repeat process karte waqt **Keep prior decision** uske original IDs preserve karta hai. Published decisions protected hain. Submit se pehle timing dobara check karo.
6. **Reports** mein filters se verified results dekho. **Audit CSV** mein original, proposed aur final labels hain. **Express Excel** template-compatible copy banata hai. **QA CSV + pending** mein open proposals ka alag status hai. Unreviewed footage ko ad-free mat samjho.

The desk is an admin test client. Split, merge, batch or multi-position edits and some advanced filters remain API operations. A saved mark with multiple positions or legacy taxonomy is never silently flattened. A new mark can be used for each simultaneous placement. No client connects directly to a database or external AI.

## Interface and data semantics

[OpenAPI 2.2.0](../contracts/v2/openapi.json) includes 40 distinct operations. [Examples](../contracts/v2/examples) contains 26 fixtures. API base is /api/v1. Use same-origin cookies, X-CSRF-Token on writes, Idempotency-Key on POST and a quoted If-Match revision for edits and review decisions. Follow [Phase 1](DAI_PHASE1_INTEGRATION.md) for roles and [Phase 2](DAI_PHASE2_OFFLINE.md) for the local detector and model prerequisites. Frozen v1 contract files remain unchanged.

- POST /submissions supports MANUAL or DEFAULT. Only complete v2 single-position ITEM marks can take the manual path. An EDIT decision with confirm_product true atomically maps the confirmed brand and product for an offline admin. PRESERVE_PRIOR acknowledges a resolved lineage, including prior split or merge IDs. It never creates a replacement occurrence.
- GET /recordings/{rid}/jobs returns processing jobs. GET /ops/status reports the local worker thread, last poll, last database error, free bytes, workspace queue states and disabled external AI. A long local job can delay new reports. The browser stops polling after one minute and keeps a status link. Check the worker and queue before requesting another export.
- GET /analytics uses repeated recording_ids query parameters. POST /reports accepts an array of recording IDs and EXPRESS_XLSX or AUDIT_CSV. Poll GET /reports/{id} after 202. Download requires current authorization and an unchanged SHA-256 digest. Only admin creates reports. Viewer downloads require assigned recordings and an explicitly approved non-QA Excel report.
- Occurrences are grouped by source, exact start, track and stable occurrence ID. Airings that cross a requested window are clipped consistently for metrics and exports. Audit CSV also preserves full airing clocks. From and to require a single recording. Use literal null for an unassessed classification. Filters on outcomes do not remove marks from the coverage denominator.
- Marked time sums overlapping selections. Unique selected time unions them per recording. Summed ad time counts COMMERCIAL and SPONSOR across tracks. Visible time unions those placements excluding AUDIO. Main coverage unions verified MAIN intervals including editorial programming. Promos are a distinct role. A full recording claim requires completed RANGE coverage without unresolved or unfinished work. Partial is the fallback. The dashboard is not a guarantee that the algorithm found every ad.
- The original expressreport sheet retains its 32 headers. Both W and X store numeric day fractions displayed as [hh]:mm:ss. The column named Duration (seconds) no longer holds a count of seconds. Downstream readers must convert day fractions if raw seconds are required. Additional classifications and Product ID stay in audit CSV and the dashboard. Unknown details stay blank.

## Backup, restore and operations

Active storage is work/dai/phase1/offline-analysis. The original media, preview, timeline maps, SQLite database and reports stay private. Keep backups on this machine. Automatic deletion and cloud sync are disabled. Use a new destination name for every operation. Stop the writer before backup. A profile lock prevents the new launcher and cold copy from operating on the same active profile. Archives are verified before restore. Restored login sessions expire. Regenerable analysis caches, environment secrets and external transcription directories are outside the bundle.

```powershell
.\.venv\Scripts\python.exe -B phase1.py bundle backup offline-analysis backup-aj-01
.\.venv\Scripts\python.exe -B phase1.py bundle restore backup-aj-01 restored-aj-01
.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --profile restored-aj-01 --port 8013
```

The restored copy is independent. Use only one authoritative working profile. A cold backup was verified at work/dai/phase1/phase3-original01 before the pilot. The restored phase3-pilot01 contains QA-only labels and exports and is unsuitable for actual reporting. The normal profile started with one prepared recording, zero marks and zero occurrences.

### Source adapters

Uploaded recordings support TV, IPTV, online platforms, apps, sports, podcasts, events and digital displays via source metadata. For a separately licensed VLC/IPTV source relayed locally as raw MPEG-TS over UDP, start the bounded receiver and direct the approved relay to 127.0.0.1 on the selected port. Example for a two-minute local capture only when authorized by the operator.

```powershell
.\.venv\Scripts\python.exe -B phase1.py capture --authorized --port 55271 --seconds 120
```

The receiver accepts only local packets, records stream gaps and resumes, retains raw packets and writes a seekable recording.mp4 under work/dai/phase1/captures. Open that file via New recording after capture ends. Capture is limited to one hour or 1 GiB of received bytes. No external playlist requests, credentials, web scraping, live rolling playback or third-party account connectors. A relay gap log is not a guarantee of broadcast continuity. No licensed live feed was available to validate.

## Acceptance evidence

Run the regression suite offline from the project root. FFmpeg and ffprobe must be on PATH. The launcher can use the machine's existing fallback Python packages. A clean-machine install was not tested.

```powershell
.\.venv\Scripts\python.exe -B phase1.py --test
.\.venv\Scripts\python.exe -B phase1.py --test tests/test_phase3.py
```

| Check | Observed result |
|---|---|
| Baseline and release | 172 baseline. [Final XML](../work/dai/phase3/run01/release.xml) records 182 passed, 0 failures, 0 errors, 0 skipped in 38.86 s. Network access blocked in the automated suite. |
| Real media, test labels | Prepared a local copy of input_videos/AAJ_TAK.mp4, 00:02:07. Chrome loaded the recording selector and desk on the isolated pilot. Preview byte ranges returned 206. JavaScript parsed 3,174 proxy boundaries matching the timeline map. Browser click-through of every control was not performed. |
| HTTP workflow | On a separate restored profile, manually assigned test labels for 00:00:03–00:00:09 and 00:00:12–00:00:18. After server restart the first result remained. The second decision confirmed a test product. A stale replay returned 412. Two rows gave 00:00:12 and PARTIAL coverage. Both exports were downloaded, hash checked and reopened. Final CSV took 0.555 s and Excel 0.952 s including polling and readback on this PC. |
| Synthetic and simulated | Overlapping 6 s and 4 s commercial layers gave 10 s summed and 6 s visible. Simulated fixture A gave 60 s main, 30 s summed ads and 20 s visible. Round trip for 27:05:09, formula escaping, filters, null sentiment, access control, replay, concurrent edits, recovery and backup checks passed. |
| Storage and resources | Both working and restored SQLite integrity and foreign-key checks passed. Working profile measured 472,647,321 bytes at verification. Server working set was about 39 MiB and peak about 49 MiB at the idle smoke check. These figures exclude video transcoding and analysis subprocesses. |
| PostgreSQL rehearsal | Isolated PostgreSQL 17.11 on loopback, migrations applied twice, 40 taxonomy options. Duplicate and invalid workspace writes rejected. Transaction rollback verified. Temporary server stopped. This was a migration check. Runtime persistence remains SQLite. |
| Synthetic relay | 53,580 bytes received on loopback. Forced gap and resume logged. FFprobe verified 00:00:03 MP4. No real feed used. |
| Cost | Zero paid requests, zero AI credit spend and zero Neon connections. Only local data routes used for acceptance. Local electricity cost was not measured. |

Evidence is in work/dai/phase3/run01 under baseline.xml, check.xml, intermediate.xml, recheck.xml, final.xml, release.xml, http_*.json and pg_8e749660/result.json. Before-edit hashes and recoverable project copies are stored alongside them. Both input video hashes and the Excel template hash matched the original inventory. No cleanup or deletion was performed.

### Issues found and resolved

- The isolated 27-hour Excel test first failed on missing programme_name. Optional programme details now remain blank. A later run gave 174 passed and one TRACK_CONFLICT failure. Editorial in-scene brand mentions in the v2 fixture retain the main programme track while independent overlays remain separate.
- Independent read-only QA identified mismatched clipped durations, overclaimed coverage, product writes surviving a failed decision, invalid tracks, duplicate replay conflicts, retry handling and frame-stamping issues. Applied fixes and added tests. The next review identified a partial replay deadlock after split or merge. Added PRESERVE_PRIOR and tests for both cases. The reviewer checked the implementation and final XML and reported no new high-priority issue. The independent reviewer did not run a separate full suite.
- Manual labels on real media validate persistence and exports only. They are not ground truth or an accuracy measurement. No new detector accuracy claim or broader retest of the earlier 2, 5 and 10 minute detection benchmarks. See the Phase 2 report for those results.

## Files and remaining release gates

New backend files under src/digital_content_detection/logging_api are bundle.py, capture.py, manual.py, reporting.py and desk/{index.html,desk.js,desk.css}. Updated app.py, __main__.py, workflow.py, analysis_worker.py, contract.py and contract_v2.py. Other changes include phase1.py, pyproject.toml, tests/test_phase3.py, contracts/v2/openapi.json, examples/session.json, examples/manual.json, examples/report.json, PROJECT_PROGRESS_LOG.md and this report.

The permanent frontend, authenticated team deployment, Neon staging and approved live platform sources remain pending. No production cutover, production WSGI deployment, shared PostgreSQL runtime or paid model validation was attempted. Before shared use, replace local demo authentication, configure authorized staging only, test concurrent clients and storage isolation, confirm retention and monitoring policies and rehearse rollback. No staging or production credentials are needed for the local desk.
