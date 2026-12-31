# DAI offline pilot

Use Python 3.12 from the project root with FFmpeg and FFprobe on PATH. The tested machine already has the dependencies. From PowerShell run

```powershell
Set-Location 'P:\Media Project'
python -m digital_content_detection.dai
python -m pytest -q
```

The same first Python command resumes or replays. For a fresh environment install the dai, transcription-local and dev extras from a trusted local wheelhouse. No model downloader runs in this command. Keep the pinned MiniLM tokenizer and ONNX file in the project or user Hugging Face snapshots and the small Faster-Whisper snapshot in work/models. Windows PowerShell WinRT OCR uses the installed profile languages. Missing inputs reduce evidence. The older transcribe and segment commands have their own cloud/download settings and are outside the offline runner.

## Evidence

The manifest in config/input_manifest.json takes priority when nonempty. Otherwise discovery recurses under input_videos. Supply metadata.channel, language, recording_start (ISO with offset), and programme where known. config/dai.json maps SHA256 to defaults. Schedule entries take channel, timezone (IANA), start and end (local ISO dates and times), and programme. A programme override and scheduled context stay separate from observed times. Uncertain observed times stay null. No schedule cut is forced.

Video PTS relative to first video frame drives integer [start,end) milliseconds. Full-frame luma change at every frame proposes shots. Median audio energy changes use 250 ms bins. Persistent region changes compare the next two samples to baseline. The default 1000 ms step limits Windows OCR workload while retaining several observations for the pilot's roughly four-second cards. Short graphics and text between samples can be missed. Strong shots plus persistent layout, audio transitions, catalog matches and Phase 3 topic candidates propose main changes. Thresholds are exploratory. Candidate tracks may overlap. OCR groupings use approximate regions and tolerate up to four seconds between hits. A bottom and left match for one identity is an L-band candidate. This may conflate nearby or unrelated placements. Generic QR, PIP, studio, logo and sponsorship recognition remains unvalidated. No inference of payment.

The scan collects ordered evidence first. Prefix and end reconciliations run over that evidence. The prefix excludes ASR lines ending later. Extraction and ASR are file based. A crash during extraction can require rescanning. Full source hashes and versioned sampling folders protect reuse. work/dai/<hash>/v3-1000/signals-v3-1000.json lists frame references, regions, OCR and audio. The authoritative audits for this pilot start with 7747 and end in -120000.json and -126920.json. Older a36 and g1 files and pilot.sqlite3 are preserved experiments. Use pilot-v1.sqlite3. The records table stores typed JSON by kind and stable ID, including source, programme, evidence, proposal, fragment, review, queue, attempt, creative, revision and outbox. The two snapshots contain separate proposals. Count occurrences only from occurrences. Evidence files and local transcripts contain private material.

Use Store.piece with reviewed labels, source, track, bounds and evidence for a local decision. NEEDS_NEXT persists until continuation or review. Store.reconcile validates explicit SPLIT/MERGE partitions at referenced anchors. Store.rows returns report order and union durations. Use a separate slot for simultaneous identities within a placement. Human updates retain revisions. Exact packet fingerprints flag potential repeats only. A reviewed signature for reuse must include frames, audio, claims, language, offer and pack with the same duration. Re-encoding may defeat matching. Automatic verification of those attributes is unavailable. Natural Roman rendering outside the tested dictionary needs manual review. Preserve original ASR and evidence.

## Integration boundary

config/dai.env.example is inert. AI_PROVIDER and the matching model environment variable select held requests. The runner blocks Python socket calls and restricts media protocols. It never invokes a network transport. provider.py defines the v1 prompt, schema, selected JPEG and transcript manifest, [OpenAI Responses](https://developers.openai.com/api/docs/guides/images-vision) and [Gemini](https://ai.google.dev/gemini-api/docs/image-understanding) request builders and response validators. simulate requires mock mode, positive bounded cost, explicit flags, fake credentials and one-use scope. A job can reserve twice, with a 300 s lease. Mock cache and verified labels are separate. DPAPI protects raw mock responses on Windows. The parsed records remain local. mock_neon tests idempotent outbox acknowledgment against an injected function. postgres.sql is unexecuted PostgreSQL DDL. Real transport, production pricing and authorization, live model checks and Neon connectivity require a later approved trial.

## Pilot observations

Only Aaj Tak supplied. Full decode reached 126920 ms through 3173 frames. No large PTS discontinuity flagged. Last ASR line ends at 115760 ms. Later frames exist, their meaning and item ending remain unresolved. Four catalog matches are review evidence only. The catalog was seeded from this same recording. No held-out labels support precision or recall. For independent evaluation annotate main transitions, placement lifetimes, creative, product and identity separately by source, use segment-eval on main boundaries and compare overlaps per placement. Include Times Now, 5 and 10 minute recordings, Hindi ticker negatives and code switching when available.


### Reproduced offline measurements

The v3 scan on AAJ_TAK.mp4 with 1 s OCR returned 127 samples, 28 shot changes, 10 contiguous main proposals and 4 matching placement candidates. Three main candidates coincide with main proposals. The fourth is an independent bottom graphic. Vrinda Life [4080,8160), possible Bank of Maharashtra [8160,12160), Devsutra [12160,16280), possible Aloevera Kanti [71000,80000). The bank text is partial and the bottom graphic lacks confirmed brand. No paid status or Product ID assigned. Main proposals include a long [26760,80880) stretch that may merge unrelated material. Shot 19520 remains unresolved. The last main proposal [95560,126920) is held for review. Windows English OCR and corrupted ASR limit interpretation.

The independent 500 ms sampling comparison in work/dai/comparison-v3-500.json used 254 images and reproduced those three main candidate bounds. The bottom end was 80020 ms. It reused the full speech evidence. The second scan ran concurrently with other processing and took 69.204 s. Fresh default processing with existing ASR and concurrent work took 59.385 s (Python peak 1212919808 bytes). An isolated cached replay took 8.166 s (1204969472 bytes). Measurements exclude child process RSS. The 120 s snapshot shares the full decode. No extrapolation to longer recordings.

## G5 · long recording validation

See [technical report](DAI_G5_1HR_TEST_REPORT.md), [independent QA](DAI_G5_INDEPENDENT_QA.md) and [registers](../work/dai/g5_1hr/REGISTERS.md). Run `python -m digital_content_detection.dai.g5 cached` for checksum-validated replay of the supplied one-hour fixture. G5 keeps pilot data isolated. Full-recording ad measurement failed independent accuracy checks. No provider traffic or verified commercial totals.

## G6.1 · offline catalog-independent candidate review

From the project root, use `python -m digital_content_detection.dai.g61run input_videos/AAJ_TAK_1HR.mp4 hourReplay` for a separate run. Repeat for cached replay. Output under work/dai/g6_1/hourReplay includes the queue, three keyframes per candidate, main timeline, category exports and SQLite database. This detector leaves identities UNKNOWN pending review. See the [architecture](DAI_G6_1_ARCHITECTURE.md), [evaluation](DAI_G6_1_DETECTION_REPORT.md), [independent QA](DAI_G6_1_INDEPENDENT_QA.md) and [artifact index](../work/dai/g6_1/INDEX.md).
