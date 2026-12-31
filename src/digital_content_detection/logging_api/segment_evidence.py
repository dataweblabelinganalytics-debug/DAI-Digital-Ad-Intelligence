"""Read-only projection of a completed detector result into recording clocks."""
from .core import clock


def describe(packet, marks, base, lo, hi, position, confidence, placements):
    # This runs after candidate selection and fingerprinting. Never infer a cut or
    # attribute evidence from another placement sharing the same interval.
    method={'VISUAL_REVIEW':'STATIONARY_OVERLAY','UNCONFIRMED':'MANUAL_ONLY',
            'INSUFFICIENT_EVIDENCE':'NO_CONFIDENT_DETECTION'}.get(confidence,'G6.1')
    detected=method in ('G6.1','STATIONARY_OVERLAY')
    matches=[hit for hit in packet['hits']
             if hit['start']==lo-base and hit['end']==hi-base
             and placements.get(hit['placement'],hit['placement'])==position
             and hit['confidence']==confidence]
    hit=matches[0] if method=='G6.1' and len(matches)==1 else {}
    temporal=hit.get('temporal') or {}
    audio=hit.get('audio')
    return dict(method=method,detected=detected,
                manual_selections=[dict(annotation_id=m['id'],revision=m['revision'],scope=m['scope'],
                                        start_time=m['start_time'],end_time=m['end_time'])
                                   for m in marks if m['_lo']<hi and m['_hi']>lo],
                processed_start=clock(base),processed_end=clock(base+packet['info']['end']),
                detected_start=clock(lo) if detected else None,detected_end=clock(hi) if detected else None,
                scene_change_count=temporal.get('cuts'),
                boundary_cues=[clock(base+t) for t in temporal.get('boundaries',[])],
                audio={k:audio.get(k) for k in ('db','flux')} if audio else None,
                score=hit.get('score'),model=hit.get('model'),warnings=packet['info'].get('warnings',[]),
                external_ai='DISABLED',cache_hit=packet['cache_hit'])
