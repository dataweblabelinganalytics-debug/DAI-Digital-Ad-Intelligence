# DAI | Private PC handoff verification

31 December 2026, snapshot 18:04:58 IST. [Private repository](https://github.com/dataweblabelinganalytics-debug/DAI-Digital-Ad-Intelligence) and [encrypted release](https://github.com/dataweblabelinganalytics-debug/DAI-Digital-Ad-Intelligence/releases/tag/dai-handoff-20261231). Source initially committed at 5e50a12. Use main including aligned-preview support a287d04 or later. GitHub release assets include only the encrypted package and its checksum. Use the main branch for current instructions.

## Delivery

- Pehle project root mein Git history ya configured remote nahi tha. Chosen account ke under new private repository verify karne ke baad main push hua. Git blobs, history, configuration, Excel content aur migration members mein credential patterns aur local secret values check kiye. Automated scan mein credential hit nahi mila. Login rows aur provider attempts transferred DB mein zero hain.
- Studio, Classic desk, Python services, processing, detector, ASR, OCR, fingerprinting, routing, mapping, QC, API contracts, tests, database migrations, dependency manifests, project logs, plans aur engineering reports included hain. Local bootstrap runtime-generated hai. Local-only dashboard ko internet par expose mat karo.
- Original Excel untouched hai. Portable copy se personal metadata hata kar worksheet content preserve kiya. Setup missing Template.xlsx ko hi banata hai. Secrets, git credentials, machine paths in locators, local venv, model weights, executables, raw videos, temporary media, local logs, historical test databases aur unencrypted evidence Git se exclude kiye. Old on-disk files retained.
- Working profile SQLite 001–005 migrations use karta hai. Live backup, in-memory session removal, integrity/foreign-key checks, encrypted extraction aur return checks [database guide](DATABASE_MIGRATION.md) mein hain. No PostgreSQL or Neon session.
- Package `DAI-20261231-180458-8145c7d9.dai` has 48,749,529 bytes. SHA-256 `c2179abf0a3afc5d0295fb7a37de696583dda21b70c81b493749270ca8e65d5d`. Both GitHub asset digests matched locally and independent download bytes matched. Key GitHub se separate hai.

## Snapshot audit

| Metric | Verified |
|---|---|
| Recording registrations | 6 including 1 historical Missing, 5 SHA-256 verified |
| Marks | 23 total, 20 submitted, 3 saved |
| All jobs by workflow | 20 total, 8 completed, 12 review required |
| Jobs with separate processing state | 12 total, 5 completed, 7 paused |
| Selected remaining | Aaj Tak 00:11:47, Times Now 00:10:37, overall 00:22:23 |
| Sealed speech | 61 packets |
| Proposals and evidence | 226 each |
| Reviews | 85 resolved, 141 open |
| Resolved actions | 44 edit, 39 reject, 1 split, 1 accept proposal |
| Verified occurrences and creatives | 47 and 33 |
| History | 2,002 audit rows, 19 QC drafts, 108 QC links |
| Existing exports | 4 ready reports |

Remaining duration overlap remove karne ke baad millisecond ranges se calculate hua. Per-channel rounding aur overall rounding se 00:00:01 ka difference hai. Processing aur QC status alag dimensions hain. Product fields aur creative identities compare hue. Is snapshot mein koi non-null occurrence Product ID nahi tha. Koi naya ID generate nahi kiya.

## Actual verification

1. GitHub se separate directory mein clone, setup, pip check aur isolated restore hua. Fresh install Python 3.12.10, FFmpeg/ffprobe 9.0.2, PyAV 18.1.1, faster-whisper 1.2.1 aur CTranslate2 4.8.2 par tested. Existing local Large V3 files copy karke model manifest verify kiya. Model download aur second physical PC test pending hain. Current MX150 CUDA driver incompatible hai. Studio CPU INT8 unchanged hai.
2. Earlier export ke waqt concurrent QC detect hua. Fresh snapshot liya aur final verification mein latest decisions match hue. Clone mein wrong key aur wrong video rejected. Do scans par five relinked phir five unchanged mile. IDs, proposal payloads, signatures, marks, jobs, checkpoint plans, prior audit, QC links aur drafts match hue. Historical missing video ka data intact hai.
3. Initial replay test mein managed video ke 15 preview packets direct-source offset ki wajah se miss hue. Restored profile ke liye read-only legacy lookup add hua. Original seals unchanged hain. Updated fresh extraction mein 61/61 packets actual speech cache se mile with decode blocked. No Whisper benchmark, automatic resume or reanalysis.
4. Clone mein RAW Excel aur CSV mein 226 proposals. After QC mein 5 approved, 37 corrected, 39 rejected, 141 pending aur 353 QC history rows verify hui. 5 other verified entries separate hain. Action totals aur final rows alag hain kyunki split aur other verified records bhi hain. Repeated downloads ke baad existing business rows match hue.
5. Isolated Chrome on loopback 8032 mein three videos loaded and seeked, seven paused jobs, QC lists, inspection aur both report controls verified. Test server stop hua. Original operator server untouched.
6. Initial full offline suite 253 passed in 00:08:14. Cache fix ke baad 23 focused tests passed including eight migration tests. Additional synthetic round-trip ke saath nine handoff tests passed. Suites overlap. Windows test ne committed WAL, login removal, active job refusal, conflict protection, explicit switch, rollback package aur retained old DB verify kiye. Real operator return activation intentionally run nahi hua.
7. Koi collaborator invite, paid API, external AI, remote processing, full-video inference, database reset ya detector tuning nahi hui. Developer ke PC par [setup](SECOND_PC_SETUP.md), [hardware](HARDWARE_SETUP.md), [originals](VIDEO_IMPORT_GUIDE.md) aur [return workflow](RETURN_TO_ORIGINAL_PC.md) follow karo. Laptop par additional changes karoge toh updated baseline export chahiye ya conflict resolve karna hoga.
