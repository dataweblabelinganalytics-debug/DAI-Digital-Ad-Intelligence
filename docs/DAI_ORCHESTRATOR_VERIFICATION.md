# DAI verification | 31 December 2026

## Kya confirm hua

Is 8 GB laptop ki main rukawat cold model load ke samay available memory thi. Pehle har missing 12-second block ke liye alag Python process start hota tha. Purana guard 450 MiB physical, 850 MiB commit aur 900 seconds timeout ko ek message mein mila deta tha. Purane replay mein load start hua, 19.94 seconds mein job ruk gaya aur sampled available RAM 364 MiB tak gayi. Timeout tak pahunchna possible nahi tha. New preliminary run mein RAM_LOADING guard reading 390 MiB thi. Har historical pause ka exact RAM/commit reading available nahi hai.

Laptop Intel Core i5-8250U, 4 cores / 8 logical CPUs, 8,069 MiB usable physical memory, NVIDIA MX150 2 GB. Available GPU driver 442.23 ke saath installed CUDA runtime ka purana diagnostic fail hua tha. Inference local CPU INT8 hai. Model.bin size 3,087,284,237 bytes hai. Source comparison mein model checks, configuration, load function aur transcribe call identical hain. Large V3, 3 CPU threads, beam 1, VAD, multilingual transcription aur word timestamps unchanged hain.

## Real selected sample

Aaj Tak 12–13, 00:10:00–00:11:00 only. Same input aur decoding policy, fresh local test profiles. Load ke samay system ka doosra workload controlled nahi tha.

| Measurement | Old | Persistent pilot | Final guard |
|---|---:|---:|---:|
| Wall time to pause / wait | 19.94 s | 36.84 s | 38.25 s |
| Time to first QC | nahi mila | 9.05 s | 13.84 s |
| Sampled peak process-tree RSS | 1,044 MiB | 1,410 MiB | 259 MiB |
| Largest sampled child RSS | 878 MiB | 1,243 MiB | 115 MiB |
| Lowest sampled available RAM | 364 MiB | 341 MiB | 495 MiB |
| Direct subprocess starts | 3 | 3 | 2 |
| Whisper starts / successful loads | 1 / 0 | 1 / 0 | 0 / 0 |
| OCR | 4.31 s | 5.83 s | 8.45 s |
| Full visual extraction including OCR | 6.22 s | 7.91 s | 11.91 s |
| PyAV frame decode only | unavailable | unavailable | 0.92 s |
| Parent FFmpeg audio extraction | unavailable | unavailable | 0.31 s |
| Fingerprinting | publish se pehle stop | timer resolution se kam | 0.03 s |
| Actual inference / cached audio | 0 / 0 | 0 / 0 | 0 / 0 |
| Outcome | ASR_RESOURCE_LIMIT | RAM_LOADING | RAM_BEFORE_LOAD |

Old child mein audio extraction start se model load start tak 0.252 s tha. Successful model initialization kisi bhi run mein complete nahi hui. Pilot ka time aur baseline ka time initialization ka exact measurement nahi hain. Final guard ke samay 781 MiB available RAM aur 1,804 MiB commit headroom tha. Pehle visual evidence, OCR, audio aur visual fingerprint stages complete hue. Database mein 600000–660000 ms ki 1 open review thi. ASR BACKOFF aur QC PARTIAL tha. Ye ek review item hai, ad detection accuracy ka result nahi.

RSS tree ko lagbhag 250 ms par sample kiya gaya. Ye system commit, exact instantaneous peak ya active inference memory nahi hai. Subprocess count parent se direct launches ka hai. Metrics overlapping hain. Inko jodkar total nahi nikalna chahiye. Initial old instrumentation error wala old60.log invalid tha. Corrected old_run.log, new60.log aur final60.log hi comparison mein hain. Work files `work/dai/orch31/` mein hain.

**Measured benefit**. ASR fail hone par bhi ab manual QC possible hai. Final low-memory attempt mein child launch avoid hua. Actual new model load time, inference RTF, stable throughput aur speed improvement unmeasured hain. 00:01:00 stability gate fail hua, isliye 00:05:00 benchmark nahi chalaya. Fresh Hindi, English, Hinglish, quiet speech, music aur ad-level quality comparison pending hai. Cache replay quality benchmark nahi hai.

19 pehle ke successful 12-second packets ka median elapsed 74.49 s tha, range 57.24–113.11 s. Isi purane rate par bina pauses ke 00:18:00 ke liye lagbhag 01:51:44 aur 01:00:00 ke liye 06:12:27. Ye historical extrapolations hain. Current low memory mein completion ETA available nahi hai.

## Paused work

| Recording | Paused | Selected | Saved | Remaining |
|---|---:|---:|---:|---:|
| Aaj Tak 12–13 | 10 | 00:17:32 | 00:02:48 | 00:14:44 |
| Times Now 12–13 | 2 | 00:12:25 | 00:00:36 | 00:11:49 |
| Total | 12 | 00:29:57 | 00:03:24 | 00:26:33 |

Exact union 1,796,640 ms aur saved 204,000 ms across 17 complete sealed packets. Aaj Tak ki baaki 4 jobs QC ka wait kar rahi thi. Isi liye pehle 14 pending dikhti thi. Purane 4 completed jobs ek alag recording ke hain. Live data mein 23 marks, 73 reviews (69 resolved + 4 open), 40 verified occurrences, 31 creatives, 4 ready reports aur 38 saved ASR packets hain. Provider attempts zero.

## Files

Under `src/digital_content_detection/logging_api/`, new resources.py and orchestrator.py. Updated bounded_asr.py, speech_cache.py, analysis_worker.py, app.py, selective.py, workflow.py, review_data.py, qc_reports.py, studio.py, studio/studio.js and __main__.py. New tests in `tests/test_orchestrator.py`. Usage aur restore guide [DAI_ORCHESTRATOR.md](DAI_ORCHESTRATOR.md) mein hai. Detection, original template aur model weights preserve kiye gaye.


## Test evidence

- Full suite `work/dai/orch31/release.xml` mein 253 passed, 346.27 s. Pehle run mein 250 passed the. After QC rows par explicit ASR_status aur additional report assertions ke baad focused orchestrator, QC download aur platform suites mein 33 passed, 48.94 s, `reports.xml`. Ye overlapping tests hain.
- Worker lifecycle test mein actual subprocess aur machine mutex use hua. Mock decoder ne 2 consecutive requests par ek process/load event diya. Second worker block hua. Idle aur low RAM dono pe unload hua. Restart, stale epoch, retry cap, overlapping intervals, late evidence, original RAW fields, manual correction aur OCR / audio recovery par isolated regression hua.
- Chrome `browser.log` mein initial copied recording ke 14 jobs, 10 Resume controls, 4 open QC items, five modes, inspection aur video verified. Pehle harness mein Inspect link ko button samajhne ki galti fix hui. Restarted QA profile par `recovery.log` aur `sandbox.log` mein copied 00:36:55–00:37:02 job ka real visual pass plus simulated RAM guard, Resume, Pause, Cancel, partial inspection aur no browser errors verified. Disposable server 8031 stop hua. Operator 8011 untouched.
- Real cache `reuse.log` aur `checkcache.log` mein Aaj Tak 00:53:00–00:54:00, overlapping 00:53:01–00:53:59 aur Times Now 00:50:33–00:51:07 fully reused. Zero model starts, 38 seals preserved. Same process mein Hindi aur English end checkpoint correct. No speech quality claim.
- Final read-only comparison mein object_store, recording, provider_attempt, qc_link aur qc_draft dono directions mein zero differences. Live quick_check aur snapshot integrity_check OK. All 95 snapshot file hashes verified. Original speech aur saved reports unchanged. No production Neon, cloud AI, video upload ya paid request. Spend USD 0.00.

