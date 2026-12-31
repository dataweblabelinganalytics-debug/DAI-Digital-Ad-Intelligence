# DAI multi-channel desk

## Roz ka workflow

1. Original MP4 ya MKV ko input_videos mein rakho. Subfolders allowed hain. Copy puri hone do.
2. Project root mein **Start DAI.cmd** double-click karo. Ye selected local profile use karta hai. Browser [Recordings](http://127.0.0.1:8011/) par khulega. **Stop DAI.cmd** current worker ko safely stop karne ke liye hai. Agar model running hai toh current job ka checkpoint banne do. Launch ya restart par interrupted processing ko khud Resume karna hoga.
3. **Import health** mein per-file result, copying, missing aur corrupt file ka reason dekho. **Rescan Folder** naye files ke liye hai. Unsupported direct playback mein **Prepare preview** se local proxy banega. Original nahi badlega. Missing file restore karke rescan karo. Ambiguous same-byte recordings ke liye **Relink matching media** use karo. Dono recordings ke log alag rahenge.
4. **Recordings** par channel/date groups expand karo. Flat view bhi hai. Ek ya multiple rows select karke **Assign metadata** se platform/channel, language, time zone, date aur broadcast start confirm karo. New account ke liye **Add channel** hai. Folder rule same folder ki future imports ke liye hai. Date blank ho to saved date bachi rahegi. Date ke saath time blank ho to verified clock clear hoga. Filename se nikli date ya time inferred hai. Filesystem modification time broadcast time nahi maana jaata.
5. **Open / Log** mein video ko seek karo. S first included frame hai aur E first excluded frame. Last frame include karne ke liye **Use recording end** hai. Manual HH:MM:SS entry bhi hai. Single item ke liye ek placement, break ya range mein multiple placements allowed hain. Region draw karte waqt coordinates original picture ke relative hain. Multiple rectangles ek placement describe kar sakte hain. Alag concurrent ads ke liye alag marks banao.
6. **Save mark** se analysis start nahi hota. Saved marks explicitly tick karo. **Submit selected · offline** se selected union ka analysis hoga. **Manual review** complete single-item marks ko bina speech/OCR ke QC mein bhejta hai. Full video ke liye separate confirmation hai. Processing panel mein stage, elapsed, failed/pending jobs, speech aur reuse dikhte hain. Cancel / pause current operation ke safe point par hota hai. Resource limit par memory available hone ke baad Resume use karo. Existing sealed intervals dobara run nahi hote.
7. **QC queue** mein filters lagao. Inspect par usi recording ka bounded clip chalta hai. End par source ka last included frame hold hota hai. Full Video unrestricted hai. 1× par detailed review aur frame controls use karo. 2×, 4×, 8× par browser intermediate frames skip kar sakta hai. Audio output browser aur hardware par depend karta hai. Clip timings source frame table se aati hain. Compressed audio mein encoder padding ho sakti hai.
8. QC mein **Save draft**, **Approve**, **Correct & Save**, **Reject**, **Split**, **Merge**, **Save & Next** hain. Reason zaroori hai. Save & Next final fields verify karta hai. Reject karne ke liye checkbox ya Reject action choose karo. Merge compatible adjacent same-job items par hai. Boundary correction selected footage ke andar hi possible hai. Confirm product mapping same workspace catalog use karta hai. Unknown ya low-evidence proposal ko manually classify karo. **Reopen** reversal audit mein record karta hai. Shared decisions aur linked cross-file airings protected hain.
9. Related candidates overlap ki wajah se khud approve/reject nahi honge. Comparison masks detection ke approximate areas hain. Operator rectangles alag stored hain. **Part of main ad** ke liye verified overlapping main choose karo. Main ko reopen karne se pehle grouped child reopen karo.
10. Do recordings join karne ke liye same source ki verified date/time aur exact adjacency zaroori hai. First file ke end aur next ke start par matching ITEM marks banao. Pehla incomplete ho sakta hai. Dono ki video aur available audio dekhkar same advertisement confirm karo. First mark tick karke **Join across recordings** use karo. Ek occurrence pehli recording ke under count hoti hai. Har recording ka apna interval aur actual coverage hai. Next file ka unselected portion analyze nahi hoga. Gaps ya overlap automatic join ko block karte hain.
11. **Reports** par same scope aur dates ke saath **Download RAW Report** aur **Download After QC Report** dono available hain. XLSX aur CSV choose kar sakte ho. Current run ID har recording ke saath aata hai. Purane saved files immutable hain. Naye exports mein original proposal, frame refs, legacy duration where different, field changes, rejection reasons aur split/merge parents audit mein hain. Non-commercial verified rows Other_verified mein alag hain. QC counts accuracy estimates nahi hain.

## Local operations

PowerShell commands from the project directory

```powershell
Set-Location -LiteralPath 'P:\Media Project'
.\.venv\Scripts\python.exe -B launch_dai.py --no-browser
.\.venv\Scripts\python.exe -B launch_dai.py --stop
.\.venv\Scripts\python.exe -B phase1.py --test
```

The launcher uses the existing work/dai/phase1/desk-8011.profile selector. Classic desk remains at [the compatibility URL](http://127.0.0.1:8011/desk/). This is a local-only application with the existing demo identity. Keep the port private. Do not expose the local session or media to the public internet.

## Backup and rollback

The original cold backup is work/dai/phase1/multi_before_1230. Its verified restore is multi_restore_1230. The restore is also used for disposable browser checks. Never substitute it for the pristine backup. Work/dai/multi-20261230/before contains the prior source, contracts, tests and logs. The cache_backup folder contains the earlier analysis and speech cache. The protected.json and before.json manifests cover media, template, engine and original database rows.

For a rollback stop the dashboard, back up the current working database with a **new** profile name, then restore the original to another **new** name. Keep all later work in its own profile. These example names must be unused.

```powershell
.\.venv\Scripts\python.exe -B launch_dai.py --stop
$profileName = (Get-Content -Raw work/dai/phase1/desk-8011.profile).Trim()
.\.venv\Scripts\python.exe -B phase1.py bundle backup $profileName multi_later_backup
.\.venv\Scripts\python.exe -B phase1.py bundle restore multi_before_1230 multi_recovery
.\.venv\Scripts\python.exe -B phase1.py --offline-analysis --profile multi_recovery --port 8023
```

The last command upgrades the fresh copy to the current schema. For a pre-upgrade rollback use the original backed-up application source on a separate checkout and a fresh v4 restore. Never apply destructive SQL to the working database. Only change the regular selector after verifying the desired profile. Linked originals must remain accessible separately. Bundles include locators, maps, managed media, saved reports and speech seals. Reconstructible visual cache is separate.

## Engineering boundary

The original Flask service, local SQLite repository, G6.1 main detector, classification, provider gates and template remain in use. Migration 005 adds workspace-scoped assets, media revisions, file locations, scan summaries, folder rules, QC links, drafts and airing parts. A matching PostgreSQL script is included for a future disposable staging verification. Production Neon was not contacted. Storage.Folder in library.py implements local enumeration, revision, probe and byte ranges. A future uploader must explicitly sync originals and send stable object keys, revisions and content digests. A server cannot read a workstation drive on its own. Remote adapters must pin every range read to the registered revision. No cloud adapter or live provider is enabled.

The studio uses existing /api/v1 authentication, CSRF, revision, idempotency, recording, annotation, job, review and report endpoints. /api/v3 adds library, scan, assign, prepare, relink, timeline, frame index, estimate, pause/resume, queue, detail, bounded clip, draft, relation and join. The time index is private binary frame precision. UI clocks use HH:MM:SS, nearest second with ties up. Display duration subtracts displayed end and start. Timeline coverage merges precise half-open intervals before rounding.

Whisper Large V3 stays local with int8 CPU compute. Model file SHA-256 and configuration are verified. Shorter inference checkpoints run in a separate process with a Windows memory guard. Existing compatible sealed spans are retained. The original model, tokenizer, language, timestamp options and speech detection are retained. Changed content, language or policy prevents verified transcript reuse. No complete recording audio extraction is needed to process a short selection. OCR remains distinct. The optional ocr_port.py contract accepts authorized source intervals, frame references, language hints and region geometry, returning source boxes, text, engine version, confidence and evidence references. VideOCR, PaddleOCR, cloud storage, real OpenAI/Gemini calls and Neon remain inactive.
