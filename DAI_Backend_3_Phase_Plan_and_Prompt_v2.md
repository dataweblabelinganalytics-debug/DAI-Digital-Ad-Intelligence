# DAI | AJ’s backend plan and Phase 1 prompt · v2

**Owner** AJ · **Project** Digital Ad Intelligence · **Target** `P:\Media Project`  
**Execution scope for this prompt** Phase 1 only. The other two phases explain what the cleanup must preserve.

## How to use this file

**For AJ.** Keep this as your implementation brief. Share the separate frontend handoff with the UI developer. Both documents carry the same v2 contract. The instructions below are for your next Windows Codex session. This revision does not itself authorize an immediate run.

**Suggested start message for that session**

> Read the entire attachment. Start with the audit in Phase 1 and compare against any work already present. Apply the v2 taxonomy without rebuilding completed features. Verify each cleanup candidate twice inside the confirmed project root. Keep uncertain files. Run the local tests, provide the integration package and stop at the end of Phase 1.

## The three phases

The frontend developer owns every screen, the video player, keyboard controls, timeline, region drawing, review interface and dashboard UI. AJ’s team owns everything behind those screens, including API documentation, media storage, database migrations, processing, analysis, reporting, deployment and integration tests. Exchange data through one versioned API. The frontend never connects to the database or AI providers directly.

| Phase | Backend work | Completion evidence |
|---|---|---|
| **1. Audit, cleanup and logging backend** | Inspect the actual repository, recover a baseline, remove verified obsolete files, implement the recorded-media API, persistence, permissions, jobs and mock review flow. Use SQLite locally. Prepare PostgreSQL migrations for Neon and separate AI provider configuration. | A frontend developer can upload, seek, mark, refresh, submit and resolve one mock mismatch using the documented API. A restart retains data. Deliver an OpenAPI file, mock payloads, tests, cleanup manifest and recovery instructions. |
| **2. Ad analysis and identity matching** | Extract marked footage, detect all individual spots and simultaneous placements, match Hindi, English and mixed transcripts plus visual and audio fingerprints, verify ad types, integrate selectable OpenAI and Gemini adapters, and preserve corrections. | A known repeat reuses verified information and gets a new occurrence. A disputed type, changed offer, partial ad and silent band are handled separately. Compare measured performance, accuracy and cost on permitted footage. Separate mock results from real trials. |
| **3. Integration, reporting and operations** | Connect the friend’s frontend, validate Neon in staging before any approved production cutover, add reporting and analytics endpoints, Excel/CSV generation, authorized VLC/IPTV and other source adapters, backup/restore, monitoring and deployment. | End-to-end acceptance on real recordings and any available authorized feed. Verify replays, access boundaries, concurrent edits, interruption recovery, report totals, actual operating costs and remaining gaps. |

Recorded uploads from multiple platforms come first. Leave room for future page or image locators without forcing timestamps onto written media. Do not treat the older automatic-detection roadmap as a reason to discard reusable DAI work.

---

## Phase 1 | Copy-ready instructions for the Windows coding agent

Act as lead backend engineer for AJ’s existing DCDS/DAI repository. **When AJ requests the run, execute Phase 1 only.** Read this file including its reference appendix. Use the existing implementation and preserve the frontend developer’s work. Do not build a second frontend. The reference appendix defines the interface across all three phases. Its future analysis, export and live features are not extra Phase 1 tasks.

### A. Verify the real project before any write

1. Start read-only. Resolve `P:\Media Project` on the Windows machine. Record the drive mapping, canonical root, filesystem identity where available, working directory and Git root if present. Compare the intended root with the resolved destination using path components. Check for unexpected mappings, parent repositories, worktrees and links. Never substitute an empty folder, a Linux scratch copy, a similarly named directory or an unrelated Git root. Do not create a missing project root.
2. Confirm identity from the actual package, entry points, project metadata and DAI documents. Look for `src/digital_content_detection`, the DAI package, `pyproject.toml`, config, tests and project logs, allowing a documented alternate layout. If the intended root is missing or ambiguous, stop before any writes and report the exact mismatch.
3. Restrict every project change, backup, cache, generated test output and cleanup target to the verified folder. Never follow symlinks, junctions or other reparse points during cleanup. Read relevant repository instructions, current product documents, reviewer rules, progress log and the latest G5/G6 reports if present. Review existing worktree changes and any concurrently running jobs. Do not print secrets. If a newer verified local contract conflicts with the appendix, preserve compatibility and flag material differences.
4. Document what currently works. Inventory modules, routes, migrations, schemas, provider adapters, templates, local databases, evidence, fixtures, generated outputs and frontend-owned paths. Trace the actual flow from input to report. Compare each component against the three phases as **KEEP**, **ADAPT**, **REMOVE** or **UNCERTAIN**, with evidence and reason.
5. Establish the current baseline using the project’s documented environment. Run the existing tests in isolated offline mode with temporary data under the project. Inspect scripts first for destructive, network or production actions. Record actual pass, fail and skip counts. Treat the historical 103-test result as a previous observation only. Never modify test expectations to hide a baseline failure.

### B. Clean the project with two independent checks

AJ authorizes removal of genuinely unnecessary project files **only inside this verified project**. Do the cleanup when evidence is sufficient. Do not request file-by-file approval for proven disposable items. Avoid speculative cleanup and continue independent development if some items remain uncertain.

**Check 1 — prove the item is disposable.** Build a per-file candidate list before removal. Inspect contents or file type, ownership, version-control status, history where available, references in imports, dynamic loading, scripts, CI, tests, migrations, default paths, documentation, reports and queued jobs. For duplicates, verify matching contents, identify the retained canonical file and prove the candidate has no separate purpose. A missing text reference, old date, large size or a name like `old`, `temp` or `backup` is insufficient. Reproducible caches, confirmed scratch output and superseded exact copies may qualify. Preserve unknown or actively used files.

**Always protect** original media and uploads, transcripts, human labels, reference annotations, templates, databases and their sidecars, migrations, evidence and audit trails, prior reports, backups, environment files, keys, dependency lockfiles, Git metadata, user edits, active virtual environments and any frontend-owned code. Keep reusable detection, OCR, clip continuity, fingerprinting, ASR, tests and provider modules even if the first manual workflow does not call them. Do not drop tables, truncate data or run database cleanup.

**Check 2 — verify destination and recovery just before removal.** For each approved candidate, independently re-resolve the root, parent chain and exact literal file path. Reject path traversal, prefix lookalikes, linked ancestors, reparse points, hard-linked files, ambiguous ownership and files changed after inspection. Compare size, last-write identity and content hash with the candidate manifest. Require both checks to pass. Skip on any uncertainty.

- Use `work/dai/phase1/<run_id>/` under the verified root for an excluded recovery area. Never include that area in a cleanup scan. Preserve relative paths and verify a restorable copy and matching digest before removing an original. If recovery cannot be verified, leave the file in place.
- Remove only individually listed eligible files using literal paths. Never use wildcard deletion, recursive folder deletion, `git clean`, hard reset or a bulk purge. No permanent purge of the recovery copies. Record each action and both checks in the manifest. Do not delete anything to meet a quota.
- Rerun affected and full baseline tests immediately after cleanup, before feature edits. Inspect the change list. If cleanup causes a regression, restore the affected items without overwriting intervening edits and rerun. If tests cannot establish safety for a candidate, retain it. Report removed, restored, skipped and unchanged items separately. A zero-removal result is valid when justified.

### C. Build the first usable backend

Work in the existing Python project. Follow established tooling and naming. If there is no HTTP framework, FastAPI with typed validation is a proposed default. Reuse the current database layer where sound. Document mappings between existing and proposed fields. Never replace working schema or overwrite a pilot database.

| Area | Implement in this phase |
|---|---|
| Contract | Publish `/api/v1` and a matching OpenAPI schema for implemented endpoints. Provide versioned JSON examples and errors from the appendix. Clearly mark deferred features. Use one configurable base URL. |
| Identity | Session, workspace and role checks, recording assignments, source and taxonomy lookup. Expose capabilities. Check permissions on every object and download. Keep mock users confined to local test mode. |
| Recordings | Accept authorized file uploads with platform and channel/account metadata. Validate original media, handle no audio, prepare seekable preview, support byte ranges, frame lookup, timeline mapping and per-user resume. Preserve original bytes. |
| Logging | Create, read, update, soft-delete and restore annotations with revision checks. Support complete commercial breaks, individual items, broad ranges, optional region groups, multiple types and overlapping independent placements. Save and Submit are separate operations. |
| Jobs | Submit selected revisions atomically. Return job status, progress and recoverable errors. Use idempotency keys, conflict detection, persistent recovery and deduplication of overlapping work. Preserve links to every original annotation. |
| Review | Use a deterministic local mock worker and fixture data to return a mismatch, an unknown item and a repeat. Implement review decisions and retrieval of verified demo occurrences. Keep simulated records isolated and visibly labeled. Real inference is Phase 2. |
| Database | Use SQLite for the offline demo. Add or adapt migrations for PostgreSQL with Neon as the selected cloud target. Verify on local disposable databases where available. Document untested compatibility. Keep other database backends possible through a storage interface without maintaining multiple writable masters. |
| Provider settings | Provide a backend-only selector for `openai` (ChatGPT/OpenAI API) and `gemini` (Google Gemini API). Preserve existing adapters. Use mock mode as the active execution mode. Leave model names configurable. Do not put keys, API calls or connection strings in frontend code. |

**Time is a release requirement.** Every public media start, end, duration and elapsed value in UI examples, API payloads, AI inputs/outputs and reports must be `HH:MM:SS`, including `00:00:05`, `00:15:00` and `27:05:09`. Use exact media boundaries privately and opaque frame references. Preserve unknown times as null. Follow section 4 of the appendix. For the original Excel template, keep all 32 headers. Both duration cells must display HH:MM:SS, including the legacy column named Duration (seconds). Never wrap elapsed hours at midnight.

**Identity and coverage.** One selected break can produce many spots. One L-band drawn with two rectangles can be one event. Overlapping news and sponsor placements remain independent. A repeat airing gets a distinct occurrence. Reprocessing that airing must not duplicate it. The same confirmed product retains its Product ID across platforms. Never guess an unknown product. Preserve Hindi source text, separate Roman Hindi, English and mixed speech. Keep operator labels, model suggestions, reviewer corrections and supporting evidence independently.

**Operating boundary.** This phase is local with a zero paid budget. Do not initialize live AI, upload project media to third parties, connect to production Neon, publish the repository or alter secrets. Neon is the selected cloud database. Prepare the adapter and migrations now. Use a dedicated test database only. A future paid AI trial or production connection needs a separately authorized scope.

### Required v2 changes for the next Phase 1 run

1. Check what the previous run already built. Preserve working routes, tables, UI handoff and existing operator data. This update is additive. Keep `/api/v1`, issue taxonomy `v2` and retain v1 readers. Keep v2 contract examples in a separately versioned folder.
2. Seed the three controls from the shared appendix. The seven explicit Ad Position choices are Full Screen, L-Band, Interstitial, Vertical Bar / Tower, Bottom Bar / Aston, In-Content and Ribbon / Top Expand-Close. Keep Laptop, Studio Wall and Jersey as In-Content surfaces. Preserve all earlier additional options.
3. Support Product Ad / Brand, Government Ad and Teaser (Brand Pre-Launch) as independent ad categories. Support Positive, Negative and Neutral with a target and evidence. Null means unassessed. Never backfill missing labels with Neutral.
4. Ship typed request and response schemas, taxonomy lookup, nullable persistence, field-level review decisions, filters and the matching simulated AI response. Keep scope, position, category, commercial role and sentiment independent. Include the original manual values in the audit. In Phase 2 both OpenAI and Gemini must follow the same output schema.
5. Add a migration and rollback rehearsal against copies. Ensure v1 records can still be read. Reject a v2 write that would lose unknown legacy data. Use the shared fixtures to validate all codes and HH:MM:SS round trips. Phase 3 must expose the final fields in the dashboard and audit CSV while keeping the original expressreport sheet unchanged.

### D. Prove the integration works

- Run all three acceptance fixtures in the appendix and the available Phase 1 release tests. Use a real short recording for upload, seek and timestamp validation when available. Keep mocked tagging separate from measured detection results.
- Verify overlapping marks total `00:03:10` summed and `00:03:00` unique. Verify one event across a restart, two different airings, a stale edit, duplicate submit, missing audio, invalid clocks, subsecond boundaries, 24-hour rollover, cross-workspace denial and no outbound provider traffic.
- Check that the actual API accepts the valid example requests, rejects malformed inputs and returns documented response shapes. Run a clean restart and reopen saved annotations. Report unsupported features accurately. Do not claim the friend’s actual UI has been integrated unless it was available and tested.
- Compare the final project diff and protected assets with the baseline. Confirm no outside-folder changes by your operations. Distinguish what was checked from what could not be checked.

### E. Deliver and stop

Use existing project conventions when possible. Provide these deliverables inside the verified project.

- `docs/DAI_PHASE1_AUDIT.md` with inventory, gaps and baseline.
- `work/dai/phase1/<run_id>/cleanup_manifest.json` with relative paths, reason, both checks, digest, backup location, result and restoration method. Keep recovery files private.
- `contracts/v2/openapi.json` and `contracts/v2/examples/` for the frontend developer.
- `docs/DAI_PHASE1_INTEGRATION.md` with setup, safe local configuration, API base URL, mock login procedure, sample requests, database migration and restore commands, tests and remaining issues. Update the canonical progress log without erasing history.

Return a concise Hinglish summary with the verified project path, what was retained and removed, test counts before and after, the exact frontend handoff paths, local run commands, limitations and actual spend. Stop after Phase 1. Do not start Phase 2 automatically.

---

## Reference appendix | DAI frontend and backend integration v2

The following handoff is included so both teams can work from one attachment. It describes the complete product interface. Implementation in this run is limited to Phase 1 above.

# DAI | Frontend handoff and shared API contract

**For the frontend developer and AJ’s Python team** · Revision 2.0 · 28 December 2026  
**First pilot** · Aaj Tak in Hindi and Times Now in English · Recorded video first

A tagger should be able to open a recording, mark a commercial break in two keystrokes, choose one or more ad types, save it, and move on. Python finds the individual spots, checks existing creative records and asks for review where the evidence disagrees. The tagger should never have to enter every brand or transcribe the video to save a mark.

**Status.** The product rules below reflect the DAI brief and AJ’s manual-first workflow. The routes, field names, shortcuts and database layout are proposed implementation choices. They are ready for mock development. They have not been checked against a running Windows API or a production database. AJ’s team should map the existing DCDS/DAI modules to this interface and preserve compatible tables and tests.

**Frontend starting point** · Build the player, mark editor and review screen against the examples in sections 3, 6 and 7. AJ owns the API, database and analysis. Section 9 explains what persists so the UI can restore saved work. You do not need database credentials.

**Changes in v2** · Show three separate controls named **Ad Position**, **Ad Category** and **Sentiment**. The seven requested positions and all six category and sentiment choices are specified below. Keep the other existing placement options. For a whole break the controls are hints. For an individual event the review screen shows its own final values. Document and taxonomy revision 2 keep the existing `/api/v1` route prefix.

**Quick links** · [Logging desk](#logging) · [Tag codes](#tags) · [Time format](#clock) · [API](#api) · [Save and submit](#marks) · [Review](#review) · [Reports](#reports) · [Database](#db) · [Acceptance tests](#tests)

## 1. How to divide the work

| Deliverable | Frontend developer | AJ / Python backend |
|---|---|---|
| Session and access | Login, role-aware actions, show current workspace | Authenticate, authorize every resource and resolve user/workspace |
| Video intake | Upload form, recording list, source metadata, progress and retry | Validate, persist original, probe streams, generate seekable preview and timeline map |
| Logging desk | Player, hotkeys, timeline lanes, marks, regions and draft recovery | Authoritative clock, frame lookup, validation, versioned saves, audit |
| Submit and track | Select saved marks, confirm total footage, poll jobs, show errors | Deduplicate work, extract media, match locally, queue permitted analysis |
| Review | Show manual choice, evidence, recommendation and corrected result side by side | Validate corrections, preserve revisions, resolve identities and publish verified rows |
| Reports | Filters, totals, download link | Compute coverage, issue scoped files and preserve the Excel template |
| Storage and credentials | Call the API through one client module | Own database, migrations, media store, provider keys and budgets |

**Start together.** Agree to the examples in sections 5–8 as the initial wire contract. Frontend can use a mock server and local test clips immediately. Backend should publish the matching OpenAPI document and examples before integration. Keep one configurable API base URL. A framework change should not change this contract.

**Time format required by AJ.** Every media start, end and duration shown or exchanged with the app, AI or reports uses `HH:MM:SS`. See section 4 before building the player or writing a serializer.

**First working demo.** A user uploads one authorized recording, saves a break and an overlapping band, refreshes the page, submits both, resolves one simulated mismatch and sees the correct rows. This demo runs on local storage with mock analysis, without paid services or Neon.

<a id="logging"></a>

## 2. Screens and operator workflow

| Screen | What the operator sees and does |
|---|---|
| Recordings | Search by platform, channel/account, date, language, assignee and status. Show duration, progress, resume position and unresolved reviews. Open the same recording by a stable URL. |
| Add recording | Choose a saved source or ask an admin to add one. Select file, language, optional programme, known original start and timezone. Show upload bytes, preparation status and any missing audio or damaged ranges. |
| Logging desk | Player and frame controls on the left, active selection, scope, three classification controls and tag picker on the right. Put the timeline and saved interval list below. Keep player and timing controls visible while scrolling tags. |
| Submission | List chosen IDs, ranges, types, overlap warnings, total marked time and unique selected time. Show processing mode. Submit selected or all saved marks once. |
| Jobs | Per-item state, progress if measured, failure reason, next action, retry if permitted and link back to source time. A queued item stays visible after the browser closes. |
| Review | Play the detected interval with optional surrounding context. Compare the manual position, category and sentiment against each proposed value and the final editable values. Accept, keep, edit, split, merge or reject with a reason. |
| Results | Filter by source, programme, time, type, position, category, sentiment, sentiment target, brand, product, status and repeat creative. Link rows to playback. Show the scope of the report and approved export options. |

### Sources and platform coverage

Use a source picker driven by the API. Keep **where the content appeared** separate from **how the file arrived**.

| Source class | First supported input | Extension point |
|---|---|---|
| TV / IPTV, including VLC | Recorded channel file with channel name and code | Backend capture session, rolling playback and reconnect events |
| YouTube, Instagram, Facebook, OTT, web and apps | Authorized uploaded recording, vertical or horizontal, optional source reference | Approved provider connector or managed stream |
| Sports, podcast video, events and digital displays | Recording with publisher, programme and optional episode | Additional metadata or audio-only workspace |
| Written news, PDF and still images | Outside this video release | Separate page, text or image coordinates with shared brand and product IDs |

One frontend player handles uploaded video from all platforms. A source link is provenance only. Do not assume an arbitrary web page is playable, extract protected streams, or put provider credentials into the browser. Enable live controls only when the backend advertises them. Use feeds approved for the intended recording, analysis and any external processing.

### Fast logging controls

| Action | Proposed shortcut | Behaviour |
|---|---|---|
| Play or pause | Space | Maintain current speed. Show mute, volume and full screen controls. |
| Mark in / out | S / E | Mark the first included frame and the first excluded frame on the active lane. Allow manual time entry and draggable handles. |
| Save | Enter | Save the current selection with the visible chosen tags. Return focus to player. Do not submit for analysis. |
| Seek | Left / Right | Move by configurable seconds. Provide direct jump to time and click-to-seek. |
| Step | Shift + Left / Right | Pause and select preceding or next source frame where supported. Label estimates explicitly. |
| Playback rate | Speed menu | Offer 0.5×, 1×, 1.5×, 2×, 4× and 8× where supported. Preserve source time. |
| Undo / cancel | Ctrl+Z / Esc | Undo the last unsaved edit or cancel the active tool. Confirm discard when necessary. |

- Keep visible buttons for every action. Disable global hotkeys in text fields, dropdowns and dialogs. Preserve keyboard focus, accessible labels and status text alongside color.
- Allow an open mark on each independent lane. A tagger can mark a sponsor while a break is still open. Display elapsed time, active lane, current time, total duration and unsaved status.
- Saved ranges support preview, edit, duplicate as a **new draft**, delete with confirmation and restore. Never destroy approved history with keyboard undo.
- Store temporary unfinished work per workspace, user and recording, with source version and timestamp. Offer recovery after refresh. Clear local drafts after confirmed save or discard. On logout clear private local state. Never label a draft as saved until the server acknowledges it.
- Preserve orientation and aspect ratio. Provide timeline zoom, a visible playhead, draggable in/out handles, independent overlapping bars, a type legend and an interval list sorted by start. Include an accessible numeric alternative to drawing or dragging.

<a id="tags"></a>

## 3. What a tag means

A **recording** is one observed airing or upload. An **annotation** is a manual request to inspect a source interval. A **proposal** is an analysis result awaiting a decision. An **occurrence** is one contiguous, reportable event. One annotation may yield zero, one or many occurrences. Two overlapping annotations may point to the same occurrence.

### Picker and taxonomy

Use one scope per mark and separate arrays for positions and additional tags. Display a quick **Commercial break** button for `CB`. For another tag, the operator can use **Single item** or **Inspect range**. The client obtains labels, code order and availability from `GET /taxonomy`. Store stable codes and taxonomy version, never translated labels as keys.

| Scope | Meaning |
|---|---|
| `CB` | Entire break. Empty position and tag lists mean inspect all placements and split consecutive ads. A selection adds hints without limiting discovery. |
| `ITEM` | One timed event, including a band over news. Select one position or at least one descriptive tag. Use `UNK` if unsure. Propose a split when multiple independent items appear. |
| `RANGE` | Inspect a broader scene when precise boundaries are unclear. Multiple position hints are allowed. |

### The three classification controls

**1 · Ad Position** — use `position_codes` on the mark, then `placement` on each event. Preserve these seven labels in the picker, results filters and detailed export. Keep the original code for any matching existing position.

| Label | Stable code | How to tag it |
|---|---|---|
| Full Screen | `FS` | The creative takes the main picture. Check for additional independent bands. |
| L-Band | `LB` | Joined side and bottom panels form one creative. Use one group for both rectangles. |
| Interstitial | `INT` | An ad inserted between content or screens. If it occupies the whole screen, record `INT` once and use full-frame geometry. Use `FS` when insertion context is unknown. |
| Vertical Bar / Tower | `VT` | Tall vertical advertising strip or tower. Keep `SB` for a generic side placement with no confirmed tower shape. |
| Bottom Bar / Aston | `BB` | Lower horizontal advertising strip. Exclude ordinary editorial lower thirds. |
| In-Content | `IN_SCENE` | Brand integrated into the filmed scene. Show the surface picker for Laptop, Studio Wall, Jersey or Other. A visible object alone does not prove an ad. |
| Ribbon / Top Expand-Close | `RIB` | Top ribbon that expands and closes. Preserve one continuous event across the animation. Use `TB` for an ordinary top band. |

For In-Content use `surface_code` with values `LAPTOP`, `STUDIO_WALL`, `JERSEY` or `OTHER`. Allow null if uncertain. Clear the surface when the relevant position is removed. Keep the surface on the individual item only when a mixed break has more than one in-content surface.

**2 · Ad Category** — single-select `ad_category` for each known event. This identifies the purpose or class of the ad. Keep it separate from product industry, content genre and ad position.

| Label | Stable code | Decision rule |
|---|---|---|
| Product Ad / Brand | `PRODUCT_BRAND` | Product promotion or corporate brand advertising, including a brand-only ad with no named product. |
| Government Ad | `GOVERNMENT` | Supported government advertiser or official campaign. Reporting about a ministry alone does not qualify. |
| Teaser (Brand Pre-Launch) | `TEASER` | Evidence of a forthcoming launch or reveal. Specific product details may remain unknown. |

For an ambiguous combination retain the observed evidence and request review. Do not force a category on an entire mixed break. A government campaign is not automatically a channel promotion. A teaser can be commercial. Preserve Commercial and Promo flags independently.

**3 · Sentiment** — single-select `sentiment`. Ask “Tone toward which brand, product, campaign or subject?” Show an adjacent target and supporting evidence field. Use one primary target per assessed event. Keep distinct opinions about additional targets in separate linked assessments without duplicating the ad occurrence.

| Label | Stable code | Decision rule |
|---|---|---|
| Positive | `POSITIVE` | Evidence supports praise, endorsement or a favorable evaluation of the named target. |
| Negative | `NEGATIVE` | Evidence supports criticism or an unfavorable evaluation of the named target. |
| Neutral | `NEUTRAL` | Evidence shows a factual mention without a positive or negative judgement. |

Use null for an unassessed, mixed or unclear tone. **Neutral requires evidence.** Never preselect it, infer it from silence or assume every commercial is positive. A warning about unsafe driving can be negative toward unsafe driving without being negative toward the campaign sponsor.

### Form behaviour and API validation

- Order the form as scope, in/out, positions, surface when relevant, additional tags, category, sentiment, target and evidence, optional region and note. Display **Save mark** separately from **Submit for analysis**. Save must still work without a known brand, category or sentiment.
- `CB` and `RANGE` allow multiple position hints or none. `ITEM` allows at most one position. If the operator wants to time two independent ads precisely, add another mark on a separate lane. A common creative across two rectangles remains one item. Do not apply a break-level classification to every child automatically.
- For new `taxonomy_version="v2"` marks, use an array `position_codes` for placement codes and `type_codes` for the additional tags below. On a resolved proposal or occurrence `placement` is the single canonical Ad Position. Never maintain a second editable position field beside it.
- The nullable fields `surface_code`, `ad_category`, `sentiment`, `sentiment_target` and `sentiment_evidence` travel with the mark, proposed item, manual comparison and reviewed result. A non-null sentiment needs a target and evidence text describing a quote, visible claim or supporting observation. For an incomplete draft allow clearing the assessment to null. Keep unresolved evidence in notes. A null sentiment must clear both sentiment-specific text fields. Do not invent speech from images.
- When an operator changes a parent control, clear incompatible child fields visibly before save. Unknown active codes or combinations return `422` with field errors. Preserve the last valid values when a request fails. Show a label alongside each color or icon.
- Preserve earlier records with their original taxonomy. The backend can project legacy `FS`, `LB`, `BB` and other position tags into the new position list on read. Never infer `VT` from `SB`, `RIB` from `TB` or a specific surface from `ST`. Never silently backfill sentiment or category. Submit explicit v2 revisions on edits.
- On the review screen compare each field in **Operator / Python or AI / Final** columns. Show a reason and supporting frame or transcript for each disagreement. **Accept suggestion**, **Keep manual** and **Edit** should be available for each field. For a mixed decision send one full `EDIT` result with the reason. Resolve required conflicts before publishing. A blank operator value is unassessed, not a mismatch.

### Additional options retained from the first release

| Field | Codes | Labels in order |
|---|---|---|
| `position_codes` | `JB`, `TB`, `SB`, `FR`, `SQ` | J-band, top band, side band, frame, squeeze-back |
| `position_codes` | `BUG`, `POP`, `SC`, `PIP` | Corner logo, pop-up, branded scroller, picture-in-picture |
| `position_codes` | `SPOKEN`, `OTHER`, `UNKNOWN` | Spoken placement, other position, unknown position |
| `type_codes` | `SP`, `PP`, `BM`, `QR`, `PR`, `ST` | Sponsorship, product placement, brand mention, QR graphic, promo, studio branding |
| `type_codes` | `OT`, `UNK` | Other with required note, uncertain with optional note |

**Rules for the analysis result**

- A break is a container. Never count the container as an extra ad. A full-screen ad and an independent L-band can coexist. A plain `CB` selection still checks bands, sponsorships and other placements.
- A selected `SP` plus `TB` can describe one top sponsor. Separate ads with distinct timing or identity need separate events. Model role, placement and features separately. A QR on the same creative is normally a feature.
- Canonical roles are `COMMERCIAL`, `SPONSOR`, `PROMO`, `EDITORIAL` and `UNKNOWN`. Placements use the position codes defined above. Use `track=MAIN|OVERLAY|INTEGRATION|AUDIO`. Preserve extra features such as `QR` or `BM`.
- A mention in news, ordinary ticker, clock or channel watermark alone does not establish advertising. Offer **Editorial mention** and **No ad** review outcomes. Do not claim payment, audience reach or impressions.
- A tagger may mark an L-band during news without marking the news. Analyze the selected interval. Keep a separate editorial row only if editorial coverage was actually logged or analyzed. Never infer full-hour news coverage from marked breaks.

<a id="clock"></a>

## 4. Time format contract | applies to every team

> **Use `HH:MM:SS` everywhere a duration is entered, sent, returned or displayed.** This includes player counters, in/out marks, selected time, AI inputs and outputs, API JSON, job elapsed time, review, dashboards, totals, CSV and both Excel duration columns. No fractions, decimal minutes, raw second counts or milliseconds in those fields.

| Example | Required string |
|---|---|
| Start of recording | `00:00:00` |
| Fifteen seconds | `00:00:15` |
| Fifteen minutes | `00:15:00` |
| One hour | `01:00:00` |
| More than a day | `27:05:09` |
| Unknown or still open | JSON `null`, blank in report, “Pending” in UI |

**Public contract**

- Use `start_time`, `end_time` and `duration` as strings. Use at least two hour digits, exactly two minute and second digits, each from 00 to 59. Elapsed hours never wrap at midnight. Validate with `^[0-9]{2,}:[0-5][0-9]:[0-5][0-9]$`. Store durations separately from calendar timestamps. Do not parse elapsed time as a JavaScript Date.
- For direct input, reject `1:2:3`, `00:61:00`, `00:00:03.500`, `90` and negative times. Validate copied values as well. Convert the player clock in one shared adapter. Do not format each screen separately.
- The client sends in/out times. Python computes the authoritative duration. Require the same string format for any times proposed by AI, validate against the selected source interval and reject or review contradictions. Never trust the model’s arithmetic.
- Real calendar instants such as `created_at` and `recording_start_utc` use ISO 8601 with timezone. They are dates, not durations. Keep an IANA source timezone, such as `Asia/Kolkata`. Do not infer telecast time from upload time, file name or file properties. Track scheduled versus observed programme times separately.

**Frame precision behind the display**

1. Keep original presentation timestamps and integer boundary milliseconds privately in the backend. Use half-open intervals, including the first frame and excluding the out frame. Require positive exact intervals within the recording. Adjacent items may share a boundary. Never round before cutting, matching or summing intervals.
2. For logging with a player, send the public clock string plus optional opaque `start_ref` and `end_ref` from frame lookup. These identify exact recording-specific boundaries without placing fractions in any time field. Reject references belonging to another media revision or disagreeing with the supplied clock. Manual whole-second entry clears the affected reference. A missing reference means an exact whole-second input, never an instruction to round a saved edit. Use the server’s `eof_ref` to select through the final frame.
3. For the proposed v2 display policy, round each exact boundary once to the nearest second, with ties up. Derive a row’s displayed duration from the two projected boundaries. For totals, merge exact ranges as appropriate and round once at the end. Do not sum formatted strings. For a positive subsecond event whose displayed endpoints coincide, keep the event, show `00:00:00` with a separate **Subsecond** badge and retain both references. Never silently inflate it to a second. Exact totals may differ from the sum of rounded rows.
4. Use time-aligned previews or server-side mappings, including variable frame rates, gaps and audio offsets. Step through actual source frames. Label approximate seeking when exact lookup is unavailable. Playback rate never changes source time.
5. Example: a break begins at `00:08:15`. A clip-local offset of `00:00:02` becomes `00:08:17` on the recording. Tag and review APIs always use the recording clock. For extracted media the worker must explicitly map local evidence back exactly once.

**Spatial coordinates.** Optional rectangles use normalized `x,y,w,h` from the top left of the upright video picture, excluding player padding. Require positive width and height, nonnegative origins and bounds inside the picture. Recalculate display pixels on resize and rotation. Two rectangles with a shared group can describe one L-band. A moving graphic can use timestamped evidence. Do not count its separate pieces as separate ads.

<a id="api"></a>

## 5. API agreement and media intake

Suggested API root `/api/v1`. Routes below are relative to it. Use JSON in UTF-8 except for file transfer. IDs are opaque strings. Example IDs are synthetic. Use one API client with configurable base URL and a mock implementation of the same methods.

| Common rule | Behaviour |
|---|---|
| Session | Proposed same-origin session cookie, HTTP-only with a CSRF token on writes. Serve over HTTPS outside isolated local development. Never expose a database URL or provider key. |
| Workspace | Resolve identity server-side. Check membership, assigned recording and action on each call, including preview, downloads and job reads. Never trust a client-supplied operator ID. |
| Lists | `?limit=50&cursor=…` returns `{"items":[],"next_cursor":null}`. Use stable ordering with ID as tie-breaker. Recording timelines must fetch all applicable pages. |
| Writes | Generate one `Idempotency-Key` per create, submit, review and retry intent. Reuse the same key after network interruption. Scope by workspace, actor and operation. Same key plus same payload returns the original result. Different payload returns `409`. |
| Edits | Return integer `revision`. Require `If-Match: "3"` for an edit of revision 3. On `412`, show current and local versions and offer reload or explicit reapply. Never silently overwrite. |
| Errors | `401` sign in, `403` access blocked, `404` unavailable, `409` state or duplicate conflict, `412` stale edit, `413` size, `415` unsupported format, `422` field validation, `429` wait, `5xx` recoverable service issue. Respect `Retry-After`. |

### Identity and recording routes

| Method and route | Contract |
|---|---|
| `POST /session` · `GET /session` · `DELETE /session` | Local login with email/password, restore or sign out. Successful session returns user, workspace, permissions, CSRF token and capabilities. Mock these when developing separately. |
| `GET /taxonomy` | Return `version` plus `scopes`, `positions`, `surfaces`, `types`, `ad_categories` and `sentiments`. Each option has `code`, `label`, `active` and `requires_note`. Old records retain their version. |
| `GET /sources` · `POST /sources` | List authorized sources or add one as admin. Include platform, name, code, timezone and language. |
| `POST /recordings` | Multipart fields `file` and `metadata` containing the JSON below. Return `202` with `id` and `state`. Keep upload separate from processing. |
| `GET /recordings` · `GET /recordings/{id}` | Search or fetch metadata and status. `PATCH /recordings/{id}` updates permitted metadata with a revision guard. |
| `GET /recordings/{id}/preview` | Authenticated seekable media with byte-range support. A temporary preview URL may be refreshed through the detail route. |
| `GET /recordings/{id}/frame?at=00:00:10` | Return `time`, `frame_ref`, `previous_ref`, `next_ref` and `image_url`. Use `?ref=…` for stepping. To resolve a paused frame precisely, accept a presentation-order `frame_index` when the client can supply one. |
| `GET /recordings/{id}/resume` · `PUT /recordings/{id}/resume` | Per-user `position` in HH:MM:SS, optional `frame_ref` and speed. Restore only for the same media version. |

**Complete taxonomy mock** · Use this response for `GET /taxonomy` until the service is connected. The order of each array is the picker order. It includes the earlier placement types for backwards compatibility.

```json
{
  "version": "v2",
  "scopes": [
    {"code": "CB", "label": "Commercial Break", "active": true, "requires_note": false},
    {"code": "ITEM", "label": "Single Item", "active": true, "requires_note": false},
    {"code": "RANGE", "label": "Inspect Range", "active": true, "requires_note": false}
  ],
  "positions": [
    {"code": "FS", "label": "Full Screen", "active": true, "requires_note": false},
    {"code": "LB", "label": "L-Band", "active": true, "requires_note": false},
    {"code": "INT", "label": "Interstitial", "active": true, "requires_note": false},
    {"code": "VT", "label": "Vertical Bar / Tower", "active": true, "requires_note": false},
    {"code": "BB", "label": "Bottom Bar / Aston", "active": true, "requires_note": false},
    {"code": "IN_SCENE", "label": "In-Content", "active": true, "requires_note": false},
    {"code": "RIB", "label": "Ribbon / Top Expand-Close", "active": true, "requires_note": false},
    {"code": "JB", "label": "J-Band", "active": true, "requires_note": false},
    {"code": "TB", "label": "Top Band", "active": true, "requires_note": false},
    {"code": "SB", "label": "Side Band", "active": true, "requires_note": false},
    {"code": "FR", "label": "Frame", "active": true, "requires_note": false},
    {"code": "SQ", "label": "Squeeze-Back", "active": true, "requires_note": false},
    {"code": "BUG", "label": "Corner Logo", "active": true, "requires_note": false},
    {"code": "POP", "label": "Pop-Up", "active": true, "requires_note": false},
    {"code": "SC", "label": "Branded Scroller", "active": true, "requires_note": false},
    {"code": "PIP", "label": "Picture-in-Picture", "active": true, "requires_note": false},
    {"code": "SPOKEN", "label": "Spoken", "active": true, "requires_note": false},
    {"code": "OTHER", "label": "Other Position", "active": true, "requires_note": false},
    {"code": "UNKNOWN", "label": "Unknown Position", "active": true, "requires_note": false}
  ],
  "surfaces": [
    {"code": "LAPTOP", "label": "Laptop", "active": true, "requires_note": false},
    {"code": "STUDIO_WALL", "label": "Studio Wall", "active": true, "requires_note": false},
    {"code": "JERSEY", "label": "Jersey", "active": true, "requires_note": false},
    {"code": "OTHER", "label": "Other", "active": true, "requires_note": false}
  ],
  "types": [
    {"code": "SP", "label": "Sponsorship", "active": true, "requires_note": false},
    {"code": "PP", "label": "Product Placement", "active": true, "requires_note": false},
    {"code": "BM", "label": "Brand Mention", "active": true, "requires_note": false},
    {"code": "QR", "label": "QR Graphic", "active": true, "requires_note": false},
    {"code": "PR", "label": "Promo", "active": true, "requires_note": false},
    {"code": "ST", "label": "Studio Branding", "active": true, "requires_note": false},
    {"code": "OT", "label": "Other", "active": true, "requires_note": true},
    {"code": "UNK", "label": "Uncertain", "active": true, "requires_note": false}
  ],
  "ad_categories": [
    {"code": "PRODUCT_BRAND", "label": "Product Ad / Brand", "active": true, "requires_note": false},
    {"code": "GOVERNMENT", "label": "Government Ad", "active": true, "requires_note": false},
    {"code": "TEASER", "label": "Teaser (Brand Pre-Launch)", "active": true, "requires_note": false}
  ],
  "sentiments": [
    {"code": "POSITIVE", "label": "Positive", "active": true, "requires_note": false},
    {"code": "NEGATIVE", "label": "Negative", "active": true, "requires_note": false},
    {"code": "NEUTRAL", "label": "Neutral", "active": true, "requires_note": false}
  ]
}
```

**Session mock** · Use this combined permission set only in development. In a real workspace issue only the actions assigned to that user.

```json
{
  "user": {"id": "user_07", "name": "Demo operator"},
  "workspace_id": "ws_demo",
  "permissions": ["can_upload", "can_submit", "can_review", "can_export"],
  "capabilities": {
    "live_enabled": false, "frame_lookup": true, "processing_mode": "OFFLINE",
    "upload_extensions": [".mp4", ".mkv"], "max_upload_bytes": 2147483648
  },
  "csrf_token": "mock-only"
}
```

The example extension list and size limit are mock values only. Frontend sends the session token in `X-CSRF-Token` on authenticated writes.

**Upload metadata example**

```json
{
  "source_id": "src_aaj",
  "input_kind": "UPLOAD",
  "title": "Aaj Tak pilot recording",
  "language": "hi",
  "programme_name": null,
  "recording_start_utc": null,
  "timezone": "Asia/Kolkata",
  "source_reference": null
}
```

**Ready recording response**

```json
{
  "id": "rec_01",
  "revision": 1,
  "media_version": "mv_01",
  "source_id": "src_aaj",
  "platform": "TV",
  "title": "Aaj Tak pilot recording",
  "state": "READY",
  "duration": "01:00:00",
  "width": 1024,
  "height": 576,
  "has_audio": true,
  "preview_url": "/api/v1/recordings/rec_01/preview",
  "eof_ref": "edge_eof_01",
  "frame_lookup": true,
  "warnings": []
}
```

**Upload behaviour.** Show permissible file types and maximum size from session capabilities. Check original bytes server-side with FFprobe and decode validation. Preserve the original privately. Use a browser-compatible proxy when required. Report `UPLOADING` locally, then `PREPARING`, `READY` or `FAILED`. Only `READY` is editable. Expose no-audio warnings and unavailable time ranges. Prevent an inaccessible preview from showing a successful upload as ready to log.

A new upload of identical media can share stored bytes. Ask whether to reopen the same recording or create a distinct airing. File hash alone cannot identify a broadcast. For very large files, add resumable transfer behind a capability flag. Preserve the initial form and show truthful retry behaviour if multipart upload has to restart.

<a id="marks"></a>

## 6. Annotation contract and job processing

| Method and route | Expected result |
|---|---|
| `GET /recordings/{id}/annotations` | List marks, optional `from` and `to` clock filters. Return all intersecting marks, including those that began before the visible range. |
| `POST /recordings/{id}/annotations` | Save one complete interval. Return `201` with the saved annotation. |
| `GET /annotations/{id}` · `PATCH /annotations/{id}` | Read or update one mark. Omitted fields persist. Replacing `position_codes`, `type_codes` or `regions` replaces the whole array. |
| `DELETE /annotations/{id}` · `POST /annotations/{id}/restore` | Version-guarded soft deletion and restoration. Preserve audit and evidence. |
| `POST /submissions` | Queue selected saved revisions atomically. Return `202`, a submission ID and job IDs. |
| `GET /submissions/{id}` · `GET /jobs/{id}` | Aggregate and individual states, progress if known, warnings, elapsed time and review links. |
| `POST /jobs/{id}/retry` | Retry only a recoverable failure, after rechecking scope, budget and existing results. |

**Example A · save the entire break**  
`POST /recordings/rec_01/annotations`

```json
{
  "media_version": "mv_01",
  "taxonomy_version": "v2",
  "scope": "CB",
  "start_time": "00:08:15",
  "end_time": "00:11:15",
  "type_codes": [],
  "regions": [],
  "note": "Check all individual spots and any simultaneous bands.",
  "position_codes": [
    "FS",
    "LB"
  ],
  "surface_code": null,
  "ad_category": null,
  "sentiment": null,
  "sentiment_target": null,
  "sentiment_evidence": null
}
```

**Example B · save the operator’s separate bottom-band observation**  
`POST /recordings/rec_01/annotations`

```json
{
  "media_version": "mv_01",
  "taxonomy_version": "v2",
  "scope": "ITEM",
  "start_time": "00:08:20",
  "end_time": "00:08:30",
  "type_codes": [],
  "regions": [
    {
      "group": "g1",
      "x": 0.0,
      "y": 0.82,
      "w": 1.0,
      "h": 0.18
    }
  ],
  "note": null,
  "position_codes": [
    "BB"
  ],
  "surface_code": null,
  "ad_category": "PRODUCT_BRAND",
  "sentiment": "NEUTRAL",
  "sentiment_target": "Goldiee",
  "sentiment_evidence": "Only the brand and product name are shown."
}
```

Send both code arrays on creation, even when empty. Nullable classification fields and `note` default to null, and `regions` defaults to an empty list. All other fields shown in these creation examples are required. Optional `start_ref` and `end_ref` follow section 4. Tags must be unique active codes. `UNK` stands alone within additional tags. `UNKNOWN` stands alone within positions. Allow a note up to 1,000 characters. An optional region is a hint, so inspect the full frame as well.

**Example C · in-content jersey during a programme**  
This separate mark illustrates how to preserve surface information. The submission example below still submits A and B only.

```json
{
  "media_version":"mv_01", "taxonomy_version":"v2", "scope":"ITEM",
  "start_time":"00:18:00", "end_time":"00:18:08",
  "position_codes":["IN_SCENE"], "surface_code":"JERSEY", "type_codes":["PP"],
  "ad_category":null, "sentiment":null, "sentiment_target":null, "sentiment_evidence":null,
  "regions":[], "note":"Visible jersey mark. Verify whether this is a placement."
}
```

**Response for B** · A returns the same shape as `ann_01` with duration `00:03:00`.

```json
{
  "id": "ann_02",
  "recording_id": "rec_01",
  "media_version": "mv_01",
  "taxonomy_version": "v2",
  "scope": "ITEM",
  "start_time": "00:08:20",
  "end_time": "00:08:30",
  "start_ref": null,
  "end_ref": null,
  "duration": "00:00:10",
  "type_codes": [],
  "regions": [
    {
      "group": "g1",
      "x": 0.0,
      "y": 0.82,
      "w": 1.0,
      "h": 0.18
    }
  ],
  "note": null,
  "state": "SAVED",
  "revision": 1,
  "created_by": "user_07",
  "warnings": [
    "OVERLAPS_BREAK"
  ],
  "position_codes": [
    "BB"
  ],
  "surface_code": null,
  "ad_category": "PRODUCT_BRAND",
  "sentiment": "NEUTRAL",
  "sentiment_target": "Goldiee",
  "sentiment_evidence": "Only the brand and product name are shown."
}
```

**Submit both saved marks** · `POST /submissions`

```json
{
  "recording_id": "rec_01",
  "items": [
    {"annotation_id": "ann_01", "revision": 1},
    {"annotation_id": "ann_02", "revision": 1}
  ]
}
```

**Accepted response**

```json
{
  "id": "sub_01",
  "state": "QUEUED",
  "mode": "OFFLINE",
  "job_ids": ["job_01"],
  "summed_duration": "00:03:10",
  "unique_duration": "00:03:00"
}
```

The backend may group overlapping work into one job. Retain each source annotation and its revision. Do not send overlapping footage twice when the first result covers both tasks. Distinct placements still require independent decisions. Keep disjoint breaks in their original order and time coordinates.

**Job detail example** · `GET /jobs/job_01`

```json
{
  "id": "job_01",
  "submission_id": "sub_01",
  "state": "REVIEW_REQUIRED",
  "stage": "VERIFY_PLACEMENT",
  "elapsed": "00:00:08",
  "progress_pct": null,
  "review_ids": ["rev_01"],
  "error": null
}
```

**Validation error example**

```json
{
  "error": {
    "code": "INVALID_INTERVAL",
    "message": "Choose an end after the start and within the recording.",
    "fields": {"end_time": "Check the out point."},
    "request_id": "req_45",
    "retryable": false
  }
}
```

**State rules**

- An open in-point is a local draft. Save produces `SAVED`. Submit captures immutable revisions and marks them `SUBMITTED`. Changes create a new `SAVED` revision. Old jobs cannot publish over new edits. Previously approved results retain their history and require a controlled correction.
- Job states are `QUEUED`, `RUNNING`, `WAITING_CONTEXT`, `REVIEW_REQUIRED`, `COMPLETED`, `FAILED`, `CANCELLED` and `SUPERSEDED`. For multiple jobs return per-item results and `PARTIAL` when outcomes differ. An offline job can emit local proposals or route to review. Display mock results as simulated.
- Show `stage`, optional `progress_pct`, `elapsed` in HH:MM:SS, `review_ids` and nullable `error` on job detail. Poll while active, back off on failures and restore on refresh. Never resubmit on page reload.
- If input ends mid-ad, offer **Extend selection** or **Link adjacent mark**. Do not analyze outside the approved selection automatically. Do not close a cut-off item at a programme boundary. Incomplete items cannot generate verified rows.

<a id="review"></a>

## 7. Verification, matching and correction

### Backend decision order

1. Extract each approved region of time with its original clock mapping. Retain the full scene around a marked screen region within the selected time. A camera cut is a clue. A single ad containing several shots is one event.
2. Check for a previous usable analysis of exactly the same media, interval, context and configuration. Next compare local audio fingerprints, full-frame or region fingerprints, OCR and timestamped transcript sequences against **verified** creatives. Do this per event and track. One known spot cannot suppress the rest of a break.
3. Preserve immutable source speech, including Devanagari. Store Roman Hindi separately, retain English and natural code-switching, and keep normalized search text separate. Preserve brand names, amounts, model numbers, dates and negation. For example, “आज ऑफर खत्म होगा” renders as “Aaj offer khatam hoga”. Never invent speech for silent footage.
4. A strong, validated match may reuse stable creative metadata. Always measure this airing’s actual duration, source, placement and current visible offer. A transcript alone cannot validate a silent band over news. Changed packs, price, language, duration, competing matches or partial scripts require selective revalidation. Until thresholds are tested, treat matches as proposals.
5. For uncertain or new items, run permitted local processing or an explicitly authorized provider. Ask for all events in the selected footage and an independent type judgement. Require evidence per event. Use only the manual selection as a hint. Preserve data extraction even when a type is disputed.
6. Compare the manual tags, detected placement and observed evidence. Return `AGREES`, `MISMATCH`, `UNCERTAIN` or `NO_AD` per applicable hint. Omit inapplicable field comparisons. A range can contain extra discoveries. Highlight those without forcing a single type onto the entire break. Accepted human decisions take precedence over later reruns.

**AI and worker time agreement.** A request declares `time_basis=RECORDING` and gives original source start, end and duration in HH:MM:SS, plus evidence references. For a provider operating on local clip time, the adapter explicitly sets `time_basis=CLIP`. The model returns the same basis and an `items` array. Normalize once before exposing results to the UI. Accept exact boundary evidence IDs alongside the clock strings. Require a `decision` of `COMPLETE`, `NEEDS_NEXT`, `NEEDS_PREVIOUS`, `SPLIT`, `MERGE` or `REVIEW`. Each complete item carries start, end, duration, role, placement, track, surface, ad category, sentiment with its target and supporting evidence, evidence IDs and nullable identity fields. Require the same v2 fields from both provider adapters. Return null for unsupported judgements. Reject invalid clocks, unsupported facts, missing evidence, out-of-range results and impossible durations. Route incomplete or disputed responses to review with source evidence intact.

**Worker result fixture** · An excerpt starting at `00:08:15` includes a main ad and a band. These are two proposed events. The full break can contain more. The service resolves catalog IDs and derives the review comparison after validation.

```json
{
  "time_basis": "RECORDING",
  "decision": "REVIEW",
  "items": [
    {
      "start_time": "00:08:15",
      "end_time": "00:08:35",
      "duration": "00:00:20",
      "role": "COMMERCIAL",
      "placement": "FS",
      "track": "MAIN",
      "features": [],
      "brand_name": null,
      "product_name": null,
      "evidence_ids": [
        "ev_03"
      ],
      "surface_code": null,
      "ad_category": null,
      "sentiment": null,
      "sentiment_target": null,
      "sentiment_evidence": null
    },
    {
      "start_time": "00:08:20",
      "end_time": "00:08:30",
      "duration": "00:00:10",
      "role": "COMMERCIAL",
      "placement": "LB",
      "track": "OVERLAY",
      "features": [],
      "brand_name": "Goldiee",
      "product_name": "Garam Masala",
      "evidence_ids": [
        "ev_01",
        "ev_02"
      ],
      "surface_code": null,
      "ad_category": "PRODUCT_BRAND",
      "sentiment": "NEUTRAL",
      "sentiment_target": "Goldiee",
      "sentiment_evidence": "Only the brand and product name are shown."
    }
  ]
}
```

### Review API

| Method and route | Contract |
|---|---|
| `GET /reviews?recording_id=rec_01&state=OPEN` | Filter by assignment, mismatch, unknown identity or unresolved time. |
| `GET /reviews/{id}` | Return input hints, proposed result, conflicting fields, evidence links, provenance and revision. |
| `GET /evidence/{id}` | Return authorized preview or transcript excerpt and the source clock for playback. |
| `GET /brands?q=…` · `GET /products?brand_id=…&q=…` | Search canonical identities and aliases. Show product variants separately. Allow an unknown value and a new-name suggestion. |
| `POST /reviews/{id}/decision` | Version-guarded reviewer action. Return state, new revision and resulting occurrence IDs. A retry cannot publish twice. |
| `GET /recordings/{id}/occurrences` | Return current verified events with source times, type, identity, placement, provenance and review link. |

**Mock review response for B** · The band is part of an L-shaped graphic.

```json
{
  "id": "rev_01",
  "revision": 1,
  "state": "OPEN",
  "recording_id": "rec_01",
  "annotation_ids": [
    "ann_01",
    "ann_02"
  ],
  "manual": {
    "annotation_id": "ann_02",
    "type_codes": [],
    "position_codes": [
      "BB"
    ],
    "surface_code": null,
    "ad_category": "PRODUCT_BRAND",
    "sentiment": "NEUTRAL",
    "sentiment_target": "Goldiee",
    "sentiment_evidence": "Only the brand and product name are shown."
  },
  "comparison": "MISMATCH",
  "origin": "MOCK",
  "reason": "The lower strip and left panel show the same creative.",
  "proposal": {
    "id": "prop_01",
    "decision": "REVIEW",
    "track": "OVERLAY",
    "role": "COMMERCIAL",
    "placement": "LB",
    "features": [],
    "start_time": "00:08:20",
    "end_time": "00:08:30",
    "duration": "00:00:10",
    "brand_name": "Goldiee",
    "product_name": "Garam Masala",
    "product_id": "P001",
    "evidence_ids": [
      "ev_01",
      "ev_02"
    ],
    "surface_code": null,
    "ad_category": "PRODUCT_BRAND",
    "sentiment": "NEUTRAL",
    "sentiment_target": "Goldiee",
    "sentiment_evidence": "Only the brand and product name are shown."
  },
  "field_comparisons": {
    "placement": "MISMATCH",
    "ad_category": "AGREES",
    "sentiment": "AGREES"
  }
}
```

**Decision request** · `POST /reviews/rev_01/decision` with `If-Match: "1"` and an idempotency key.

```json
{
  "action": "ACCEPT_PROPOSAL",
  "proposal_ids": ["prop_01"],
  "reason": "Both panels carry the same message and share the same timing."
}
```

**Decision response in the isolated demo**

```json
{
  "id": "rev_01",
  "state": "RESOLVED",
  "revision": 2,
  "occurrence_ids": ["occ_01"],
  "simulation": true
}
```

- `ACCEPT_PROPOSAL` adopts the proposed values. `KEEP_MANUAL` retains the human type and requires valid remaining fields. `EDIT` sends a complete corrected item in `items`. `SPLIT` sends two or more items. `MERGE` supplies multiple proposal IDs and one corrected item. `REJECT` creates no occurrence. Disputed decisions require a reason. Preserve the unmodified originals.
- For edit, split or merge each corrected item supplies the same timing, role, track, placement, features, surface, category, sentiment, target, sentiment evidence, nullable identity and evidence fields as the example proposal. Omit server-generated ID and decision. Backend recomputes duration, checks evidence ownership and flags unexplained gaps or overlaps. No merging across unrelated sources or independent placements.
- The same product keeps its business Product ID even when language or creative changes. A different model or variant gets a distinct product. Keep Product ID null for news, uncertain products and brand-only sponsorships. Every distinct airing receives a new internal occurrence ID. A rerun of that same airing must resolve to its existing record.
- Suggested output fields beyond the example include advertiser, product category, variant, tagline, offer, language, transcript, Roman rendering, story title, sub-story, programme, genre, supporting frames and uncertainty. Unknown facts remain null. Any sentiment must identify the target and supporting words. Keep inferred fields separate from observed facts.

<a id="reports"></a>

## 8. Reports and duration totals

`POST /reports` accepts `recording_ids`, optional `source_id`, `from`, `to`, `brand_id`, `product_id`, `placement`, `surface_code`, `ad_category`, `sentiment`, `sentiment_target`, `format` and `coverage_scope`. Use one recording when filtering by source-relative clocks. Initial formats are `EXPRESS_XLSX` and `AUDIT_CSV`. Return `202` and a report ID. `GET /reports/{id}` returns state, scope, totals, version and an authorized download URL when ready. The normal export includes only current verified occurrences. QA exports explicitly label unresolved proposals and simulations. Do not mix them into production metrics.

- In results and detailed CSV show **Ad Position**, **In-Content Surface**, **Ad Category**, **Sentiment**, **Sentiment Target** and **Sentiment Evidence**. Use the reviewed values for metrics. Include separate original, proposed and final columns in the review audit. Filter by each code and by unassessed values. Never mix missing sentiment with Neutral. Do not count multiple evidence links as multiple airings.
- Every time field and every duration in both exports, report previews and API totals follows section 4. Use `HH:MM:SS` text for CSV. In Excel store numeric time values as fractions of a day with the elapsed format `[hh]:mm:ss`. Confirm `27:05:09` survives export and reopen.
- **Template compatibility.** Keep sheet `expressreport`, the 32 original headers, their order and original workbook intact. Populate a copy. AJ’s updated rule applies to **both** `Duration (HH:MM:SS)` and the legacy `Duration (seconds)` column. Both display the same HH:MM:SS duration. The latter retains its historical heading only. Flag this change to downstream users who previously read a raw seconds count. Keep the new classification columns, Product ID and audit metadata in the dashboard and detailed CSV. Never insert them into this sheet or reuse unrelated legacy columns.
- Use one `Sr No` per exported occurrence in deterministic source, start, track and ID order. An internal occurrence ID stays stable across exports. The dashboard and audit export can show Product ID and provenance. Keep the template’s clip-relative clock convention. Leave unknown programme details blank. Do not convert missing durations to zero.
- Preserve known binary Commercial and Promo values. Keep unresolved classifications in review. Aim for a 7–8 word Story and 20–25 word Sub-Story when supported. Keep Hindi speech in Roman Hindi and English in English. Do not pad a report with invented claims.
- Distinguish **marked time**, **unique selected time**, **verified ad time summed across placements**, **time with any ad visible** and **main-track coverage**. For unique time merge intersecting intervals before totaling. Explicitly label `SELECTED_ONLY`, `FULL_RECORDING` or `PARTIAL`. Never describe unreviewed footage as ad-free. Show coverage and failures separately.

**Template header reference** · Verify against the actual workbook before release.

```text
Sr No | Channel Name | Content Type | Commercial | Promo | Brand Name | Product Name | Channel Code | Week | Week Day | Program Date | Channel Language | Program Name | Story | Sub-Story | Story Genre | Sub-Story Genre | Sub-Story Category | Program Start Time | Clip Start Time | Program End Time | Clip End Time | Duration (HH:MM:SS) | Duration (seconds) | Geography | Story Format | LIVE status | Telecast Format | Personality | Guest | Anchor | Reporter
```

<a id="db"></a>

## 9. Database requirements for AJ’s team

**Ownership.** The Python API owns all persistence. The frontend developer needs the contract and mock data only. Use the existing local SQLite store for isolated offline work and a migrated PostgreSQL schema on Neon for authorized shared deployments. In team mode all taggers use the same API and authoritative database. A browser cache or an independent SQLite copy on each laptop cannot arbitrate shared edits.

**Implementation convention.** Treat the following as a logical schema. Reuse equivalent existing tables. Use stable opaque keys, workspace-scoped references, UTC audit timestamps, a creator and a revision for mutable records. Private `start_ms` and `end_ms` are integer storage boundaries required for exact cuts. Derive elapsed values rather than keeping a second independently editable duration. The API serializer alone projects them to HH:MM:SS. Store source frame references when available.

| Logical tables | Essential data and relationships |
|---|---|
| `workspaces`, `users`, `memberships`, `assignments` | Membership role, active state, recording assignment and reviewer. Unique workspace plus user membership. |
| `platforms`, `sources` | Platform code, source code, display name, publisher or account, default timezone and language. Unique source code within workspace and platform. |
| `media_assets`, `recordings` | Private storage key, hash, size, media version, probe facts, original and preview references, timeline map, source, observed start, exact end, audio availability, state and gaps. Multiple recordings may reference one asset. |
| `programmes`, `programme_instances` | Channel schedule and timezone, observed start/end, programme name and evidence. Allow unknowns and multiple programmes per file. |
| `taxonomy_versions`, `tag_types` | Stable code, label, display order, type group, active flag and note rule. Seed v2 scopes, positions, surfaces, additional types, ad categories and sentiments. Enforce unique version, group and code. Retire unused codes without changing existing logs. |
| `resume_positions`, `annotations`, `annotation_revisions` | Recording, actor, scope, precise boundaries, active revision, note, status and soft deletion. Unique revision per annotation. One resume position per user and recording. |
| `annotation_positions`, `annotation_classifications` | One row per selected position per revision. Keep surface, nullable category, sentiment, named target and supporting evidence on that immutable revision. |
| `annotation_tags`, `annotation_regions` | Many tags per saved revision. Geometry, group and optional time references. Unique tag per revision. Validate normalized bounds. |
| `submissions`, `submission_items`, `jobs`, `job_inputs` | Submitted revision IDs, grouping, processing mode, stage, attempt count, lease, progress, next retry, error and cancellation. Many inputs can map to one job. |
| `evidence`, `fragments`, `pending_joins` | Source asset, track, precise boundaries, frame/crop/word refs, evidence digest, open tail, expected next position and recovery state. |
| `proposals`, `proposal_inputs`, `proposal_evidence` | Candidate times, role, placement, origin, decision, proposed fields, uncertainties, version and links to all contributing annotation revisions and evidence. |
| `advertisers`, `brands`, `products`, `entity_aliases` | Canonical names, effective ownership where known, variants, normalized aliases, language and business Product ID. Resolve ambiguous aliases through review. |
| `creatives`, `creative_products`, `creative_transcripts` | Creative family/version, verified status, associated products, raw immutable ASR, language, aligned words, Roman rendering and normalized matching text. A creative may feature multiple products. |
| `fingerprints`, `matches` | Creative, audio/visual/transcript method, algorithm version, region, lookup key, evidence, similarity, decision and reason. Maintain separate scores per method. |
| `occurrences`, `occurrence_sources`, `occurrence_products` | Stable event ID, recording, actual source timing, track, role, placement, creative, primary product if verified, related products, status and supporting proposals. Multiple products do not multiply airtime. |
| `reviews`, `review_decisions`, `occurrence_revisions` | Original labels, proposed values, final values, actor, reason, evidence, revision, decision and superseded history. Preserve human corrections. |
| `event_classifications`, `sentiment_assessments` | Link to the proposal or occurrence revision by checked foreign keys. Record taxonomy version, placement, surface, ad category, sentiment, target, supporting evidence and origin. Preserve manual, suggested and final versions. One primary assessment per target and revision. |
| `provider_attempts`, `result_cache` | Provider/model, language, input digest, schema and prompt version, authorization reference, reserved and measured cost, usage, attempt state and restricted response reference. |
| `idempotency_keys`, `outbox`, `audit_log`, `reports` | Request fingerprint, committed response, event IDs, delivery state, immutable action history, export filters, revision snapshot, totals, artifact reference and expiry. |

### Constraints and operating rules

- Add nullable fields via a forward migration and preserve old labels. Rehearse on a copy in SQLite and a disposable PostgreSQL database when available. Check enum membership, target/evidence pairing, surface dependency, round-trip edits, review history and export filters. Index approved position, ad category and sentiment by workspace with recording/time filters. Do not infer negative or neutral values for historical nulls.
- Enforce foreign keys and workspace isolation. Require valid bounds on all closed intervals and validate them against the recording. Only drafts and explicitly pending fragments can have an unknown end. Enforce the role and product constraints in the service and database where practical.
- Index by workspace plus source/date, recording plus start/end, recording plus state, review state plus assignee, queue state plus next attempt, brand plus product variant, and fingerprint method plus version and lookup key. Use indexes for exact cache keys and deduplication. No extra vector database is required for the first release.
- Use a unique business Product ID within the shared catalog. Never auto-create a product for an uncertain name. A creative ID is internal. A report Sr No is assigned at export. None of these can substitute for a recording or occurrence ID.
- Save a mark, its revision, all tags and regions, audit event and idempotency record in one transaction. For submission, check every revision before writing anything. Persist job links and outbox together. Lock or conditionally update the reviewed revision, publish once and retain the prior decision. A stale job must not undo a correction.
- For replay, persist a stable event lineage per recording and track. Link overlapping detections of one event to the existing lineage before publishing. Enforce one current verified row per lineage. Flag ambiguous overlaps for review. Do not deduplicate solely by brand, product, creative or rounded clock string.
- Keep raw video, previews, evidence images and export files in private file/object storage. Store keys and integrity information in the database. Keep originals immutable. Track derivative expiry, prevent deletion while under review and define retention by workspace policy. Do not expose Windows paths to another machine.
- Test schema changes on a copy, back up before migration, compare record counts and validate restore. For later authorized sync use replay-safe outbox IDs, revision checks and visible conflict handling. Keep production Neon disabled in offline tests.

### Access and processing boundaries

| Role | Minimum permitted actions |
|---|---|
| Tagger | Open assigned media, save/edit own eligible marks and submit them for permitted processing |
| Reviewer | Inspect assigned evidence and correct, reject, split, merge or approve proposed events |
| Admin | Manage sources, users, assignments, taxonomy and permitted exports. Cannot override disabled provider or budget gates through a normal submit action. |
| Viewer | Read permitted verified results and download approved reports only |

- Return explicit permissions and capabilities, e.g. `can_upload`, `can_submit`, `can_review`, `can_export`, `live_enabled`, `frame_lookup` and `processing_mode`. Hide unsupported actions and explain disabled ones. Validate every permission again server-side.
- Offline development defaults to no external AI, no paid usage, no media upload outside the local service and no production database connection. A tagger clicking **Submit** does not authorize a paid run. For later trials, enforce operator-approved provider, input scope, data types and cost cap on the server. No hidden fallback. Stop before an unbounded charge. Keep mock data isolated.
- Do not log tokens, signed URLs, source credentials or unrestricted media. Render filenames, transcripts, OCR, model text and notes as untrusted text. Prevent spreadsheet formulas from executing in user-supplied fields. Record who changed what and when.

<a id="tests"></a>

## 10. Shared integration checklist

### Acceptance fixture A · overlapping events

Use synthetic data on both sides. This fixture includes independently logged editorial coverage.

| Sr No | Event | Track / placement | Start | End | Duration | Product ID |
|---|---|---|---|---|---|---|
| 1 | Continuous news | Main | 00:00:00 | 00:01:00 | 00:01:00 | — |
| 2 | Goldiee Garam Masala | L-band | 00:00:10 | 00:00:25 | 00:00:15 | P001 |
| 3 | Tata Motors brand-only sponsor | Top | 00:00:15 | 00:00:30 | 00:00:15 | — |

Expected main coverage **00:01:00**, summed ad and sponsor time **00:00:30**, time with any ad or sponsor **00:00:20**, summed row time **00:01:30**. Exactly three occurrences. The L-band’s two rectangles count once.

### Acceptance fixture B · interruptions and repeats

An ad begins at `00:01:55`. The available piece ends at `00:02:00`. Persist `NEEDS_NEXT`, restart the worker and add contiguous material showing the end at `00:02:10`. Expect one `00:00:15` occurrence. A later verified repeat creates a second occurrence with the same Product ID. A rerun creates no third record. A missing next piece remains in review.

### Acceptance fixture C · classification round trip

Each example is independent. These are synthetic UI and API tests. Evidence is illustrative.

| Ad Position | Surface | Ad Category | Sentiment | Target and evidence |
|---|---|---|---|---|
| Full Screen | — | Product Ad / Brand | Positive | Product A, presenter praises its durability |
| L-Band | — | Government Ad | Neutral | Public service, visible registration date only |
| Interstitial | — | Teaser (Brand Pre-Launch) | — | Launch date without an evaluated target |
| Vertical Bar / Tower | — | Product Ad / Brand | Neutral | Brand B, logo and website only |
| Bottom Bar / Aston | — | Government Ad | Negative | Unsafe driving, an explicit warning about dangerous behaviour |
| In-Content | Laptop, Studio Wall or Jersey in separate test runs | — | — | Visible mark pending verification |
| Ribbon / Top Expand-Close | — | Teaser (Brand Pre-Launch) | Positive | Upcoming model, text praises its design |

### Release tests

| Test | Expected result |
|---|---|
| All seven requested positions | Save and reload each exact code, including Interstitial, Tower and Ribbon. Legacy Side and Top remain separate. |
| In-Content surface | Save Laptop, Studio Wall and Jersey separately. Switching to Full Screen clears the surface. |
| Government teaser ambiguity | Allow uncertainty and route to review. Preserve the manual choice and the AI recommendation separately. |
| Sentiment and target | Round-trip Positive, Negative, Neutral and null. Reject missing target or evidence for an asserted sentiment. Filter null apart from Neutral. |
| Mixed break with FS, LB and a teaser | Persist individual classifications. Do not duplicate the break or copy one sentiment onto every event. |
| Manual BB and proposed LB | Keep the accepted category, change only the position, then confirm the original operator value remains in history. |
| Detailed report and legacy report | Confirm six new classification columns in CSV and identical 32 legacy Excel headers. |
| Portrait upload, landscape upload, unsupported codec, missing audio | Correct orientation and regions, usable proxy or clear error, missing audio flagged |
| Two marks inside a break, one unmarked band | Analyze every selected break for additional placements. Link duplicate evidence without double counting. |
| Wrong BB tag and actual LB | Reviewer sees both, original remains visible, decision survives refresh |
| Same voice script, different price or pack | Variant review, no blind identity reuse |
| Silent corner sponsor above unrelated speech | Compare visual region independently of the news transcript |
| Refresh while marking, double submit, transient server error | Recover pending work, no second job for the same intent |
| Two users edit the same revision | Stale user sees a conflict and retains local changes |
| End before start, out of range, bad clock, zero exact length | Reject invalid marks with a field-specific error |
| Shared endpoint, subsecond item, midnight crossing, elapsed time over a day | No gaps from display rounding. Preserve exact references. All public durations remain HH:MM:SS. |
| AI returns decimal duration, unknown evidence or out-of-range times | Reject or flag for review. Do not silently publish. |
| Different workspace or insufficient role | Deny access, including direct evidence and download requests |
| Offline run and retry | No provider traffic, external uploads or Neon writes. Paid cost remains zero. |
| Excel export and reopen | 32 headers unchanged. Both duration columns show HH:MM:SS, including values above 24 hours. |

### Delivery sequence

1. **Both teams** agree on the API root, session method, code list, time rules and fixture IDs. Keep fixtures in a shared versioned contract folder. Coordinate breaking changes through a new API version.
2. **Frontend developer** delivers the recording picker, upload, player, marks, region editor, submission, review and results screens against the supplied examples. Include mock success, loading, offline, stale revision, permission failure and retry states. Provide setup instructions and a sample configuration with no secrets.
3. **AJ’s team** delivers a runnable local API, OpenAPI spec, storage migrations, seeded source and role fixtures, deterministic mock worker, source clock mapping, evidence playback and export checks. Connect existing DAI modules through adapters.
4. **Integration** switches the API base URL from mock to local service. Run all three fixtures and the complete demo on a clean profile, refresh mid-task, restart the worker and compare the export to the UI. Record any contract mismatch against its endpoint and payload.
5. **Later releases** add controlled AI trials, shared Neon deployment, live IPTV/VLC ingestion and approved platform connectors independently. Keep the tagging workflow usable when any optional analysis service is unavailable.

**Ready for handoff when** both teams can reproduce the same marked times, occurrence counts, review history and report totals from the same input, with no production credentials required.
