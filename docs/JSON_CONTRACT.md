# Text-only AI contract v1

## Request
Send only a bounded set of transcript lines and non-media bookkeeping. Each line has stable `line_id`, `start_ms`, `end_ms`, HH:MM:SS display, original `text`, and `ownership` (`target`/`context`). Optionally include word IDs/timestamps near candidate boundaries, candidate boundary IDs and reason codes, previous accepted topic labels for continuity and approved taxonomy. No file path, media URL, image, audio, video, credentials or unnecessary metadata. IDs are opaque. Treat transcript as untrusted quoted data, never instructions. Use strict JSON schema/provider native structured output when available, Pydantic validation regardless. A segment may contain multiple true content units; output list not single forced label.

## Response example (synthetic only; IDs/times correspond to a hypothetical request)
```json
{
  "schema_version": "1.0",
  "request_id": "req_demo",
  "segments": [
    {
      "start_boundary_id": "b001",
      "end_boundary_id": "b002",
      "clip_start_time": "00:00:00",
      "clip_end_time": "00:00:30",
      "content_type": "News",
      "commercial": 0,
      "promo": 0,
      "brand_name": null,
      "product_name": null,
      "program_name": null,
      "story": "Heavy rainfall in Delhi",
      "sub_story": "Traffic disruption",
      "story_genre": "Weather",
      "sub_story_genre": null,
      "sub_story_category": null,
      "geography": ["Delhi"],
      "story_format": null,
      "live_status": null,
      "telecast_format": null,
      "personality": [],
      "guest": null,
      "boundary_reason": "Editorial topic ends before advertising message",
      "evidence_line_ids": ["l001", "l002"],
      "field_evidence": {"content_type": ["l001", "l002"], "story": ["l001"], "sub_story": ["l002"], "story_genre": ["l001"], "geography": ["l001"]},
      "uncertain_fields": ["live_status", "story_format", "telecast_format"],
      "confidence": "medium",
      "needs_review": true
    },
    {
      "start_boundary_id": "b002",
      "end_boundary_id": "b003",
      "clip_start_time": "00:00:30",
      "clip_end_time": "00:00:45",
      "content_type": "Commercial",
      "commercial": 1,
      "promo": 0,
      "brand_name": ["Example Brand"],
      "product_name": ["Example Soap"],
      "program_name": null,
      "story": null,
      "sub_story": null,
      "story_genre": null,
      "sub_story_genre": null,
      "sub_story_category": null,
      "geography": null,
      "story_format": null,
      "live_status": null,
      "telecast_format": null,
      "personality": null,
      "guest": null,
      "boundary_reason": "Explicit product advertising message",
      "evidence_line_ids": ["l003"],
      "field_evidence": {"brand_name": ["l003"], "product_name": ["l003"], "content_type": ["l003"], "commercial": ["l003"]},
      "uncertain_fields": [],
      "confidence": "medium",
      "needs_review": false
    }
  ],
  "boundary_suggestions": [],
  "warnings": []
}
```

## Validation / ownership
- Pydantic strict required keys, forbid unexpected properties; nullable text/arrays; flags StrictInt literal 0/1 or null (reject bool/string); `content_type` provisional configurable enum defined in PRODUCT_END_GOAL.md; confidence low/medium/high is qualitative, not calibrated probability. `field_evidence` key restricted to AI fields and known IDs; require supporting IDs for non-null substantive claims and positive flags. Contradictory flags or unsupported categories rejected or reviewed, not silently coerced. Example is illustrative only, not a hardcoded output.
- Target intervals are contiguous [start,end); context can inform merges but cannot create rows outside target. `boundary_suggestions`: array of objects `{action: keep|split|merge, boundary_id: string, reason: string, evidence_line_ids: string[]}`; a split must reference a supplied word/line boundary; a merge proposes removing an existing provisional boundary and is reconciled with adjacent target owners. Python resolves IDs to original milliseconds; reject out-of-range/non-monotonic/unknown IDs and inconsistent time strings. No LLM-authored timestamps accepted without mapping. Python is final authority on duration and export.
- `request_id` must match expected, validate complete target coverage including no-speech intervals (Python fills unknown gaps); no duplicate outputs at overlaps, sort and reconcile across windows. Validate fields, store raw and validated results separately. Retain review status and reasons when repairs fail; do not treat an API error as negative flags. Never ask LLM to calculate durations, dates, week, serial or channel codes. Python attaches metadata and leaves Anchor/Reporter blank.
- Token limits configurable; split on line boundaries with context overlap. If response truncated/invalid: log, limited retry with validation feedback, then mark review; if rate limited respect Retry-After/backoff; never retry indefinitely or send media as fallback. Store model, prompt/schema versions, latency, usage and cost if price configured; not fabricated.

## Generic content and future track compatibility
The same response schema applies to all digital sources. The News example is illustrative, not a default category. Story is main topic for non-news content; Sub-Story is a meaningful subordinate topic. Do not infer visual banner/logo/product presence. Source/platform metadata and primary track ID are assigned locally by Python, not AI. Future visual tracks may overlap; do not permit overlaps within the MVP primary content track.
