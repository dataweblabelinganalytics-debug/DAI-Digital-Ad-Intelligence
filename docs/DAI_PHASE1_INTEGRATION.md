# DAI Phase 1 | Local backend handoff

This page describes the simulated logging profile. For the separately authorized **offline analysis** profile use [Phase 2 instructions](DAI_PHASE2_OFFLINE.md). Both use /api/v1. Version 2.1.0 of the shared schema lists 33 common operations and an additional admin product confirmation operation for offline analysis only.

## Updated handoff v2

Use [contracts/v2/openapi.json](../contracts/v2/openapi.json) and [contracts/v2/examples](../contracts/v2/examples/). Regenerate with `.\.venv\Scripts\python.exe -B phase1.py contract_v2`. API prefix stays `/api/v1`. GET /taxonomy returns the v2 picker arrays in order. GET /taxonomy?version=v1 retains the old response. Legacy clients should add that query parameter. Saved v1 marks retain original codes. The original contract and examples remain in contracts/v1.

Send `taxonomy_version="v2"` with both arrays, including empty arrays. Use `position_codes` for 19 positions and `type_codes` for 8 additional tags. See [taxonomy](../contracts/v2/examples/taxonomy.json) for exact labels. ITEM accepts at most one position and needs a position or a tag. CB and RANGE can have multiple hints. UNKNOWN is exclusive in positions and UNK is exclusive in tags. OT requires a note. Legacy SB, TB and ST retain their meanings. To upgrade a v1 mark PATCH with its current If-Match and explicit v2 version. Unknown legacy codes block conversion.

Ad Position, Ad Category and Sentiment are independent. Use `surface_code` only with IN_SCENE. Removing that position clears the surface. Send null sentiment to clear both associated text fields. POSITIVE, NEGATIVE and NEUTRAL each require sentiment_target and sentiment_evidence. An omitted field in PATCH retains the previous value unless its parent clears it. Failed validation leaves the prior revision intact.

Use [break](../contracts/v2/examples/break.json), [band](../contracts/v2/examples/band.json) and [jersey](../contracts/v2/examples/jersey.json) with actual media_version and times in bounds. [Fixture C](../contracts/v2/examples/fixture_c.json) has nine independent cases. Review field_comparisons shows applicable disagreements. ACCEPT_PROPOSAL adopts the suggestion. KEEP_MANUAL adopts one operator selection. For a mixed decision submit EDIT with one complete corrected item and reason, including the five nullable fields. Exclude generated id, decision and subsecond. The resolved review retains manual, proposal and final_items. GET annotations, reviews and occurrences accept placement, surface_code, ad_category, sentiment and sentiment_target. Reviews filter the proposal. Use `?sentiment=null` for unassessed and `?sentiment=NEUTRAL` for verified factual tone.

SQLite migration 002 is additive. The first launch on a legacy sandbox saves a pre_v2 snapshot beside the database before applying the migration. Stop the server and take a separate backup first. Use the maintenance commands below to restore a pre-v2 snapshot into a fresh directory with matching media. To inspect the old schema use the previous code against that copy. The updated launcher would migrate again. PostgreSQL scripts 001 then 002 have not been executed on PostgreSQL. No hosted deployment, dashboard or report API is included.

AJ aur frontend developer ke liye. Is demo mein uploaded video real ho sakta hai. Saari ad suggestions, evidence labels aur verified demo occurrences simulated hain. UI mein simulation badge hamesha dikhayein. Koi inference, paid request, external upload ya Neon connection nahi hota.

## Start and test

PowerShell mein project root se chalayein. Python 3.12, FFmpeg aur FFprobe PATH par available hone chahiye. Is PC par neeche ke commands verify kiye gaye hain.

```powershell
Set-Location -LiteralPath 'P:\Media Project'
.\.venv\Scripts\python.exe -B phase1.py --local-demo
```

Browser mein [backend status](http://127.0.0.1:8010/) kholein. Yahan short message milega. Video player aur logging screens alag frontend mein hain.

| Local request | Expected result |
|---|---|
| GET / | 200, readable backend status |
| GET /api/v1 ya GET /api/v1/ | 200, JSON mein `status` running aur `simulation` true |
| GET /favicon.ico | 204, browser ko icon content nahi bheja jata |
| GET /api/v1/recordings bina login | 401, session required |
| GET /api/v1/missing | 404, unknown route |

Status sirf HTTP service response confirm karta hai. Database aur worker health isse verify nahi hoti. PowerShell se bhi check kar sakte hain.

```powershell
Invoke-RestMethod 'http://127.0.0.1:8010/api/v1'
```

Local API base URL `http://127.0.0.1:8010/api/v1` hai. Port badalne ke liye `--port 8011` use karein. Server rokne ke liye Ctrl+C. Code changes ke baad wahi start command dobara chalayein kyunki auto-reload disabled hai. Ek hi server aur worker chalayein. Restart par same `work/dai/phase1/sandbox` khulta hai. Demo users aur files local rakhein. Flask development server ki warning local testing mein expected hai. Public deployment ya port forwarding unsafe hai.

```powershell
.\.venv\Scripts\python.exe -B phase1.py --test
.\.venv\Scripts\python.exe -B phase1.py --test tests/test_logging_api.py
.\.venv\Scripts\python.exe -B phase1.py contract
```

Last command published schema aur examples regenerate karta hai. API chalane ke liye iski zarurat nahi hai. Source launcher venv ko priority deta hai, phir installed Python 3.12 user aur base site-packages read karta hai. Is host ke venv mein Flask aur google.auth missing the. Koi dependency install nahi hui. Fresh machine ke liye `pyproject.toml` mein `logging-api` extra hai. Full historical suite ke liye dev, dai aur optional transcription dependencies bhi chahiye. Tests ka temporary output project ke `work/dai/phase1` mein hai. Audit hook Python socket connect, address resolution aur sendto ko offline suite mein block karta hai. Ye OS-level firewall nahi hai.

Backend process mein optional `DAI_PROVIDER=openai` (default) ya `DAI_PROVIDER=gemini` aur `DAI_OPENAI_MODEL` ya `DAI_GEMINI_MODEL` strings select kar sakte hain. In settings se execution mode change nahi hota. Model fallback `mock` hai. Koi .env loading, secrets, live client ya database URL required nahi hai. Real trials ke liye separate authorization chahiye.

## Frontend contract

- Current handoff v2 above has 33 common operations under the same base. Older [v1 OpenAPI](../contracts/v1/openapi.json) and [v1 JSON examples](../contracts/v1/examples/) remain available for existing clients. File static hai. API par Swagger page nahi hai.
- Ek configurable base URL rakhein. Browser ke liye same-origin `/api/v1` proxy use karein. Local proxy ko upstream Host aur Origin dono `http://127.0.0.1:8010` se match karne chahiye. Cross-origin requests allow nahi hain. `preview_url` aur `image_url` root-relative hain, base prefix twice mat lagayein. Cookie, Range aur response headers forward karein.
- POST /session par `login.json` bhejein. Server HTTP-only SameSite Strict cookie deta hai. GET /session se CSRF token, capabilities aur permissions refresh karein. Har authenticated write par `X-CSRF-Token`, har POST except login par unique `Idempotency-Key`. Same intent aur exact same body, media aur revision retry karte waqt wahi key rakhein. DELETE /session se logout karein.
- Sandbox runtime value neeche diye gaye local request se milegi. `demo@demo.local` admin hai. `tagger`, `second`, `reviewer`, `viewer` ko bhi `@demo.local` suffix dein. `other@demo.local` alag workspace ka admin hai. New upload par uploader assigned hota hai. Admin PATCH /recordings/{rid} se full list replace kar sakta hai, e.g. `{"assignees":["tagger","reviewer","viewer"]}`. Tagger apne saved marks submit kar sakta hai. Reviewer assigned reviews resolve karta hai. Viewer sirf allowed metadata aur verified results dekh sakta hai.
- Recording PATCH, annotation PATCH, DELETE, restore aur review decision ke liye quoted revision `If-Match: "1"` bhejein. Stale 412 par local changes retain karke latest revision reload karein. 409 par reason check karein. Same media ke liye existing recording kholein ya intentional new airing par `distinct_airing:true` aur new key dein.
- Lists mein `items` aur `next_cursor` milte hain. Default 50, max 200. Next page ke liye `?cursor=...`. Upload limit 2147483648 bytes, MP4/MKV, non-resumable. Processing failure par state FAILED aur warning milegi. Missing audio par NO_AUDIO ke saath logging usable hai. UI untrusted strings as plain text render kare.

## Local walkthrough

Server start karke project root mein doosri PowerShell window kholein. Ye calls local hain. File upload ke liye PowerShell 7 ya browser FormData use karein. Windows PowerShell 5.1 mein login aur JSON requests chalti hain.

```powershell
$base = 'http://127.0.0.1:8010/api/v1'
$bootstrap = (Invoke-WebRequest "$base/" -UseBasicParsing -Headers @{'X-DAI-Local'='bootstrap'}).Headers['X-DAI-Local']
$login = (Get-Content -Raw contracts/v1/examples/login.json).Replace('<runtime>',[string]$bootstrap)
$me = Invoke-RestMethod "$base/session" -Method Post -ContentType 'application/json' -Body $login -SessionVariable dai
Invoke-RestMethod "$base/taxonomy" -WebSession $dai
Invoke-RestMethod "$base/sources" -WebSession $dai
$headers = @{'X-CSRF-Token'=$me.csrf_token; 'Idempotency-Key'=[guid]::NewGuid().ToString()}
```

1. Multipart POST /recordings mein `file` binary aur `metadata` JSON string bhejein. `upload.json` seed source src_aaj use karta hai. src_times bhi seeded hai. Admin POST /sources se doosra platform aur account add kar sakta hai. Date unknown ho to null rakhein.

```powershell
# PowerShell 7
$form = @{file=Get-Item -LiteralPath 'input_videos/AAJ_TAK.mp4'; metadata=Get-Content -Raw contracts/v1/examples/upload.json}
$rec = Invoke-RestMethod "$base/recordings" -Method Post -WebSession $dai -Headers $headers -Form $form
$path = "$base/recordings/$($rec.id)"
Invoke-RestMethod $path -WebSession $dai
```

2. PREPARING se READY hone tak detail poll karein. GET /recordings/{rid}/preview authenticated byte ranges support karta hai. GET /recordings/{rid}/frame?at=00:00:10 se current, preceding aur next refs milte hain. Exact step ke liye `?ref=...` ya zero-based `?frame_index=...` use karein. Last boundary par eof_ref aur null image valid hai. PUT /recordings/{rid}/resume mein `resume.json` bhejein. GET se saved speed aur position milengi.
3. GET /taxonomy se version aur codes lein. POST /recordings/{rid}/annotations par `break.json` aur `band.json` separately bhejein. Har baar actual media_version replace karein. Long examples ke liye duration at least 00:11:15 chahiye. Short Aaj Tak file par break 00:00:00 to 00:01:00 aur BB 00:00:05 to 00:00:15 use karein. Sirf saved marks server par hain. Open draft frontend ki responsibility hai.
4. Refresh karke GET /recordings/{rid}/annotations karein. POST /submissions mein `submit.json` ki recording_id aur dono annotation IDs, revisions replace karein. Long example mein summed 00:03:10 aur unique 00:03:00 hain. Save khud job start nahi karta. GET /submissions/{sid} aur GET /jobs/{jid} poll karein. Mixed states par PARTIAL milta hai. Retryable FAILED job ko POST /jobs/{jid}/retry with {} aur fresh key dein. Maximum three attempts. Pending queue restart par resume hoti hai.
5. GET /reviews?recording_id={rid}&state=OPEN se mismatch chunein. Manual BB aur proposed LB alag hain. GET /evidence/{eid} playback link aur simulated panel description deta hai. POST /reviews/{id}/decision mein `accept.json` ka proposal ID replace karein. Reason aur If-Match required hain. KEEP_MANUAL, EDIT, SPLIT, MERGE aur REJECT bhi supported hain. Corrections ko original combined span exactly cover karna hai. Evidence selected proposals ka hi ho. MERGE same job, placement, track aur adjacent intervals par allowed hai. GET /recordings/{rid}/occurrences mein sirf published simulated rows dikhti hain. Remaining open reviews resolve karne par job COMPLETED hota hai.
6. Error examples `error.json`, `stale.json`, `forbidden.json`, `retry.json` dekhein. 401 par login, 403/404 par access check, 422 par invalid field correct karein. Retryable 503 par backoff karein. Unknown result ko ad-free coverage mat samjhein.

## Time, identities and fixtures

Public media clocks HH:MM:SS hain, including 00:00:05, 00:15:00, 27:05:09. Unknown null hai. UTC calendar values alag hain. Half-open intervals mein exact end excluded hai. Frame reference aur display clock ko saath bhejein. Shared edge par same ref use karein. Manual clock edit affected ref clear karta hai. Source ticks aur integer boundaries private hain. Ties up rounding ke baad projected end minus start row duration hai. Subsecond badge ke saath 00:00:00 valid hai. Totals exact union ya sum ke baad round hote hain. Region values upright image ke normalized coordinates hain. Shared group ke do rectangles ek L-band describe kar sakte hain.

- `fixture_a.json` ke teen marks ek recording par save aur submit karein. Simulated proposals accept karne par 3 rows, main 00:01:00, ad plus sponsor sum 00:00:30, union 00:00:20 aur all-row sum 00:01:30 milte hain. BM editorial fixture hai. Tata Motors sponsor ka product null hai.
- `fixture_b.json` ke liye fresh recording at least 00:03:15 ki lein. Pehla incomplete mark submit karein. WAITING_CONTEXT / NEEDS_NEXT par restart karein. Same recording mein adjacent second mark save karke first aur second revisions ek saath submit karein. Third mark ko separately submit karein. Proposals accept karein. Third mark ki fresh copy dobara submit aur accept karne par bhi exactly 2 occurrences rahengi. Dono P001 aur 00:00:15 ke hain. Missing next piece publish nahi hota.
- Worker deterministic examples use karta hai. Unknown identity null, P001 Goldiee Garam Masala aur P002 separate demo variant hai. `worker.json` illustrative payload hai, public worker endpoint nahi hai. Source speech, Roman Hindi, English aur mixed fields unavailable hone par null hain. No ASR or translation is run. 
- Real analysis, similarity, multi-file joins, live ingest, reports, Excel export endpoints, production identity, multi-worker scheduling, browser UI aur hosted deployment deferred hain. Time format compatibility check original template ki in-memory copy par hai. Legacy Duration (seconds) heading retained hai aur dono columns numeric [hh]:mm:ss display karenge. Purana raw seconds convention downstream tools mein change hoga.

## Storage, migration and recovery

Startup fresh SQLite store initialize karta hai. Existing DAI pilot schemas untouched hain. Commands ke paths `work/dai/phase1` ke relative hain. Server stop karke fresh target names use karein.

```powershell
.\.venv\Scripts\python.exe -B phase1.py maintenance init scratch01/demo.sqlite3
.\.venv\Scripts\python.exe -B phase1.py maintenance backup sandbox/demo.sqlite3 private01/snapshot.sqlite3
.\.venv\Scripts\python.exe -B phase1.py maintenance restore private01/snapshot.sqlite3 restored01/demo.sqlite3
```

Snapshot aur restore integrity, foreign keys aur table counts compare karte hain. Existing destination overwrite nahi hota. SQLite file alone media backup nahi hai. Server band rahte hue matching private media_version folders bhi original, preview, map aur source index ke saath safe rakhein. Restore rehearsal ke liye unki copies restored database ke saath same directory mein rakhein. `create_app(home, demo=True)` ko project-local restored directory par point karke verify karein. Default CLI sandbox ko replace nahi karta. Backup aur session records private rakhein.

`logging_api/001.sql` SQLite schema hai. `001.postgresql.sql` separate dai_logging_v1 namespace banane ka plan hai. `PostgresPlan.apply_disposable` caller-provided test connection ke liye migration adapter hai. PostgreSQL execution aur runtime queries verify nahi hue. Local machine par disposable server/driver nahi mila. Production Neon se connect na karein.

Cleanup recovery preview ke liye [manifest](../work/dai/phase1/20261228-logging/cleanup_manifest.json) dekhein. Sirf zarurat par verified missing caches restore karne ke liye ye optional command hai. Current operation mein restore nahi kiya gaya.

```powershell
.\.venv\Scripts\python.exe -B work/dai/phase1/20261228-logging/integrity.py --restore-caches
```

Helper root identity, allowlist, parent chain aur recovery SHA-256 recheck karta hai. Existing path skip karta hai. File exclusive mode mein create hoti hai. Private recovery copies preserved rehti hain.
