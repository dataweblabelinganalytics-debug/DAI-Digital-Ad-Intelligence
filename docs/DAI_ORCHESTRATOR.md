# DAI offline processing | 31 December 2026

## Operator guide

Existing terminal mein server rokne ke liye Ctrl+C dabayen. Quit hone ke baad PowerShell mein ye commands chalayein.

```powershell
Set-Location -LiteralPath 'P:\Media Project'
.\.venv\Scripts\python.exe -B .\phase1.py --offline-analysis --port 8011
```

[Dashboard](http://127.0.0.1:8011/) par Ctrl+F5 karein. **Recordings → Open / Log → Saved marks → Processing mode** mein mode choose karein. Purana server restart ke bina naye endpoints serve nahi karega. Local profile selector `work/dai/phase1/desk-8011.profile` ko preserve karein.

- **Auto** default hai. Transcription aur visual evidence dono selected ranges par milte hain. Visual proposals pehle QC mein khul sakte hain.
- **Low memory** is laptop ke liye recommended hai. Ek baar mein ek 12-second checkpoint tak ka kaam hota hai. OCR/visual pass se pehle idle Whisper release hota hai. Low memory ke liye bhi Large V3 ki minimum RAM chahiye.
- **Performance** CPU aur RAM allow karein toh ek turn mein 4 checkpoints tak. Is laptop par sabhi modes mein sirf ek heavy processing slot hai. Playback aur manual review chalte reh sakte hain.
- **Visual analysis only** mein naye marks ki segmentation, fingerprints aur enabled OCR hote hain. **Transcribe missing audio** se baad mein eligible speech queue karein.
- **Transcription only** mein naye selection ka transcript processing card aur cache mein aata hai. Isse nayi QC proposals nahi banti. Published visual job se transcript jodne ke liye usi card ka **Transcribe missing audio** use karein.

**Purana kaam recover karna**. Pehle Low memory choose karein. **Processing → Resume** se ek chhota paused interval lein. Example, Aaj Tak 12–13 mein 00:36:55–00:37:02. Purana job original selection rakhega. Save ya Submit dobara karne ki zarurat nahi hai. Pehle se saved compatible seals aur exact verified matches reuse honge. Multiple jobs ke liye **Resume unfinished work** sirf current recording ke paused jobs par confirmation ke baad lagta hai. Sabko ek saath start karne se pehle ek real checkpoint verify karein.

**Open QC** se partial results review karein. Transcript unavailable ho toh usse silence ya negative ad evidence na samjhein. **Pause** aage ka kaam rokta hai. **Cancel** saved evidence retain karta hai. **Resume** se cancelled job bhi continue ho sakta hai. **Retry failed stage**, **Retry OCR** aur **Retry audio fingerprint** tab dikhte hain jab relevant retry eligible ho. Agar ASR abhi active hai, sensor retry ke liye pehle ASR complete hone dein. Visual processing ko stop karne par in-flight decode ka safe boundary tak pahunchna pad sakta hai.

## Resource policy

| Phase | Auto / Performance | Low memory |
|---|---|---|
| Cold load ke liye available physical RAM | > 2,150 MiB | > 2,350 MiB |
| Load / inference ke dauran available RAM | > 450 MiB | > 650 MiB |
| Cold load ke liye free commit | > 3,250 MiB | > 3,250 MiB |
| Runtime free commit aur process virtual address space | dono > 850 MiB | dono > 850 MiB |

Ye admission limits hain. Inse successful inference ki guarantee nahi milti. **Resource details** mein memory.available aur memory.commit_free dono dekhein. Agar dono thresholds cross nahi ho rahi hain toh unnecessary apps close karke dobara check karein. Current platform CPU INT8 use karta hai. GPU telemetry sirf monitoring ke liye hai. Virtual free process address space hai, physical RAM nahi.

- Loaded worker ka idle unload default 00:02:00 hai. Optional PowerShell setting `$env:DAI_ASR_IDLE_SECONDS='120'` launch se pehle set kar sakte hain. Low memory guard idle timer se pehle bhi unload kar sakta hai.
- Auto aam taur par 2 chunks lega. Available RAM 1,500 MiB se kam ya CPU 80% se upar ho toh 1. Performance ke 4 chunks ke liye 3,000 MiB se zyada available RAM aur CPU 80% ya kam chahiye. Ye scheduling ka budget hai. Audio windows aur quality parameters unchanged hain.
- RAM / commit pressure par BACKOFF ke 2 automatic retries maximum. Pehli wait 00:00:30 aur doosri 00:01:00 hai. Relevant headroom mein kam se kam 128 MiB recovery aur cold thresholds dono required hain. Bina recovery job BACKOFF mein wait karega. Manual retry naya retry budget deta hai. Har worker request ka original 00:15:00 ceiling retained hai.
- RAM_BEFORE_LOAD, RAM_LOADING, RAM_INFERENCE aur COMMIT_* mein phase alag hai. WORKER_BUSY, WORKER_CRASH, MODEL_INIT_FAILED, INFERENCE_TIMEOUT, INVALID_AUDIO, DECODER_FAILURE, GPU_MEMORY, RESOURCE_GUARD aur STALE_INPUT alag errors hain. Purane ASR_RESOURCE_LIMIT rows ka historical reason reconstruct nahi kiya gaya.
- Elapsed active attempts ka samay hai. Reused aur ASR alag hain. Real inference coverage 00:01:00 se pehle ETA nahi dikhata. ASR checkpoint highest saved recording time hai. Gaps ke liye Interval log dekhein. Internally milliseconds aur UI mein rounded HH:MM:SS hain.

## Data safety aur internals

SQLite object_store ke job JSON mein stages, processing, measurements aur private execution plan add hue. QC state aur processing state alag hain. Original proposal, evidence, review aur verified occurrence intact rehte hain. Later evidence review ID se linked supplement aur audit mein jaata hai. RAW mein original Transcript/OCR columns alag rehte hain. Additional_transcript, Additional_OCR aur status fields late evidence dikhate hain. After QC report operator decisions ko hi final rakhti hai. Koi auto-approval nahi hota.

Visual pass existing G6.1 detector aur OCR packets use karta hai. Initial OCR aur segmentation ab bhi same visual pass ke parts hain. Retry par missing OCR spans ya aligned audio se evidence add hota hai. Boundaries dobara generate nahi hoti. Speech alag schedulable stage hai. Signed media identity, epoch, configuration, language, selection aur revision guards stale work ko rokne ke liye hain. Har audio chunk pehle sealed file mein save hota hai. Interrupted write ka partial file trusted cache mein count nahi hota. Startup par unfinished work pause hota hai. Resume explicit hai.

Profile worker lock, profiles ke shared scheduler lock aur Windows named mutex duplicate DAI workers ko limit karte hain. Old server aur independent non-DAI Whisper programs is protocol mein nahi hain. Ek time par ek updated backend use karein. Logs mein GPU unavailable ho toh CPU inference hi selected rahega.

## Backup aur restore

`work/dai/orch31/backup.json` 95 pre-change files ka SHA-256 manifest hai. Ismein consistent SQLite snapshot, speech files, saved reports aur API source hain. Earlier snapshot `work/dai/orchestrator-20261231-before` mein bhi DB aur speech hain. Original videos, model weights aur media mappings working folders mein rehte hain. Ye snapshots standalone video packages nahi hain.

Restore ke liye pehle server stop karein, current profile ki alag copy preserve karein, aur snapshot hashes verify karein. Naye isolated profile mein same media-version directories aur linked inputs ke saath snapshot DB, speech aur reports rakhein. SQLite integrity, media availability, counts aur active recording IDs compare karke hi recovery profile ko use karein. Purane SQLite WAL/SHM ko snapshot ke saath mix na karein. Backup directory ko directly launch na karein. Working DB ko overwrite karne ki zarurat nahi hai.

## Reproducible checks

```powershell
.\.venv\Scripts\python.exe -B phase1.py --test tests/test_orchestrator.py
.\.venv\Scripts\python.exe -B phase1.py --test
```

Test harness external socket calls block karta hai. Test suite ko active analysis ke saath na chalayein, kyunki heavy work lock shared hai. Benchmarks sirf isolated profiles par the.
