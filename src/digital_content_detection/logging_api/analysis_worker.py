"""Offline-only analysis. No provider transports or synthetic catalog fallback."""
from bisect import bisect_left
import time
import numpy as np

from . import classification as cls, local_media, matching, media
from .core import event_key, BASE, clock, key, timing, uid, region_key
from .workflow import current, follows

PLACEMENT={'main':'FS','L-band':'LB','bottom':'BB','top':'TB','left':'SB','right':'SB'}
ROLE={'sponsor':'SPONSOR','promo':'PROMO','overlay':'COMMERCIAL','full':'COMMERCIAL'}


def stationary_overlays(packet):
    """Detect bounded static graphics over a moving picture without using speech."""
    images=packet['images']
    times=packet['info']['times']
    if len(times)<6:
        return
    # Require independent onset and exit. This excludes persistent channel logos.
    def motion(region):
        result=np.zeros(len(times))
        for i in range(1,len(times),96):
            frames=region[i-1:i+96].astype('int16')
            result[i:i+96]=np.abs(np.diff(frames,axis=0)).mean((1,2,3))
        return result
    center=motion(images[:,20:50,35:92])
    left=motion(images[:,12:52,:16])
    for code,panel in [('BB',images[:,63:,24:108]),('TB',images[:,:9,24:96]),('BUG',images[:,:10,106:])]:
        delta=motion(panel)
        edges=np.flatnonzero(delta>28)
        for i,j in zip(edges,edges[1:]):
            if j-i<4 or np.median(center[i+1:j])<5 or np.quantile(delta[i+1:j],.9)>2.5:
                continue
            if panel[i].std()<14 or np.max(np.diff(times[i:j+1]))>550:
                continue
            corner=code=='BB' and min(left[i],left[j])>28 and np.quantile(left[i+1:j],.9)<2.5
            yield dict(start=times[i],end=times[j],placement='L-band' if corner else code,
                       category='unverified_graphic',confidence='VISUAL_REVIEW',
                       reason=['Bounded stationary region over moving footage. Verify branding.'])


def candidates(marks,packet,base):
    # Analyze the full frame even when the selection has manual regions.
    rows=[]
    timed=[a for a in marks if a['scope']=='ITEM' and not a.get('incomplete')]
    from .continuity import reconcile
    hits=reconcile(packet['hits'])
    for extra in stationary_overlays(packet):
        related={'L-band','bottom','BB'} if extra['placement'] in ('BB','L-band') else {'top','TB'} if extra['placement']=='TB' else {'BUG'}
        if not any(h['placement'] in related and min(extra['end'],h['end'])>max(extra['start'],h['start']) for h in hits):
            hits.append(extra)
    for hit in hits:
        place=PLACEMENT.get(hit['placement'],hit['placement'] if hit['placement'] in cls.CODES['positions'] else 'UNKNOWN')
        lo,hi=base+hit['start'],base+hit['end']
        relevant=[a for a in marks if a['_lo']<hi and a['_hi']>lo]
        if not relevant:
            continue
        def rank(a):
            pos=cls.hints(a)
            compatible=(place in pos or (place in ('LB','BB') and any(x in pos for x in ('LB','BB')))
                        or (place=='FS' and 'INT' in pos))
            return (a in timed and compatible,place in pos,a['scope']!='ITEM',min(hi,a['_hi'])-max(lo,a['_lo']))
        mark=max(relevant,key=rank)
        rows.append((lo,hi,place,ROLE.get(hit['category'],'UNKNOWN'),mark,hit['reason'],hit['confidence']))
    for a in timed:
        place=next((x for x in cls.hints(a) if x in cls.CODES['positions']),'UNKNOWN')
        lo,hi=a['_lo'],a['_hi']
        while True:
            earlier=next((m for m in marks if follows(m,dict(a,_lo=lo))),None)
            if not earlier:
                break
            lo=earlier['_lo']
        if any((p==place or {p,place}=={'BB','LB'} or (cls.lane(p)==cls.lane(place)=='MAIN'))
               and min(h,hi)-max(l,lo)>=.5*min(hi-lo,h-l) for l,h,p,*_ in rows):
            continue
        # Preserve manual placements as *unconfirmed* even if no local cue passed.
        rows.append((lo,hi,place,'UNKNOWN',a,['Operator interval only. Verify against the recording.'],'UNCONFIRMED'))
    # Unknown stretches are explicit review tasks, never inferred adverts.
    from .speech_cache import uncovered
    end=base+packet['info']['end']
    if not rows or any(m['scope'] in ('CB','RANGE') for m in marks):
        for start,stop in uncovered(base,end,[(a,b) for a,b,p,*_ in rows if cls.lane(p)=='MAIN']):
            mark=next(m for m in marks if m['_lo']<stop and m['_hi']>start)
            rows.append((start,stop,'UNKNOWN','UNKNOWN',mark,
                         ['Unclassified — review required. No confirmed main-track boundary. This may be programme content.'],
                         'INSUFFICIENT_EVIDENCE'))
    return rows


def inspect(home,rec,job):
    marks=job['_inputs']
    lo,hi=min(m['_lo'] for m in marks),max(m['_hi'] for m in marks)
    from .library import resolve
    path=resolve(home,rec['media_version'])
    if path.resolve()!=path:
        raise ValueError('linked media')
    context=[(m['_lo'],m['_hi'],m['scope'],cls.hints(m),m.get('regions',[]),m.get('incomplete')) for m in marks]
    options=dict(job['_settings'],recording=rec['id'],epoch=rec.get('clock_epoch','0'),asr='PENDING',words=[])
    packet=local_media.analyze(path,home/'analysis',key(rec['_sha'],rec['media_version']),
                  lo,hi,rec['has_audio'],options,context,origin=rec['_origin'] if rec.get('direct') else 0)
    from .continuity import reconcile
    packet['hits']=reconcile(packet['hits'])
    pts,_=media.mapping(home,rec['media_version'])
    def reference(edge,side):
        supplied=next((m.get(side+'_ref') for m in marks if m['_lo' if side=='start' else '_hi']==edge
                       and m.get(side+'_ref')),None)
        if supplied:
            return supplied
        i=bisect_left(pts,edge)
        if i<len(pts) and pts[i]==edge:
            return media.ref(rec['media_version'],i)
        if edge%1000==0:return None
        raise ValueError('unmapped boundary')
    from .orchestrator import visual_checkpoint
    visual_checkpoint(home,job,packet['info']['warnings'])
    outputs=[]
    proposals=candidates(marks,packet,lo)
    fingerprint_packet=packet
    if rec['has_audio'] and any(p in ('FS','INT','SPOKEN') for _,_,p,*_ in proposals):
        from .selected_media import aligned_pcm
        from scipy.signal import resample_poly
        try:
            samples=np.frombuffer(aligned_pcm(path,lo+rec.get('_audio_offset',0),hi+rec.get('_audio_offset',0)),dtype='<i2').astype('float32')/32768
            fingerprint_packet=dict(packet,pcm=resample_poly(samples,1,2))
        except Exception:
            packet['info']['warnings'].append('FINGERPRINT_AUDIO_UNAVAILABLE')
            fingerprint_packet=dict(packet,pcm=np.empty(0))
    from .selective import speech,raw_hash
    opts=speech(home,rec,job,fingerprint_packet,proposals,lo,hi)
    packet['info'].update(words=opts['words'],speech_source='large-v3' if opts['words'] else None,
                          transcription=opts['asr'],artifact=opts.get('artifact'))
    if 'UNAVAILABLE' in opts['asr'] or opts['asr']=='DISABLED':packet['info']['warnings'].append(opts['asr'])
    for l,h,p,role,m,reasons,confidence in proposals:
        track='MAIN' if p=='UNKNOWN' else cls.lane(p)
        regions=m['regions'] if m['scope']=='ITEM' and p in cls.hints(m) else []
        sig,ev=matching.fingerprint(fingerprint_packet,l-lo,h-lo,track,p,regions,lo)
        sig['language']=rec['language']
        if track=='MAIN':
            if opts['asr'] in ('PENDING','DISABLED'):
                sig['pcm_hash']=raw_hash(fingerprint_packet['pcm'],l-lo,h-lo)
            if opts.get('policy') and opts['asr'] in ('TRANSCRIBED','NO_WORDS','NO_SPEECH'):
                sig.update(pcm_hash=raw_hash(fingerprint_packet['pcm'],l-lo,h-lo),speech_policy=opts['policy'],
                           relative_words=[dict(w,lo=w['lo']+lo-l,hi=w['hi']+lo-l) for w in opts['words']
                                           if l<=w['lo']+lo and w['hi']+lo<=h])
            sig['masks']={}
            for i,t in enumerate(sig['sample_ms']):
                concurrent=[other for a,b,place,_,other,*_ in proposals
                            if a<=t+l<b and place!='UNKNOWN' and cls.lane(place)=='OVERLAY']
                if concurrent and all(o.get('regions') and o['scope']=='ITEM' for o in concurrent):
                    sig['masks'][str(i)]=[box for o in concurrent for box in region_key(o['regions'])]
        ev['speech_source']=packet['info'].get('speech_source') if ev['transcript'] else None
        bounds=timing(l,h)
        bounds.update(start_ref=reference(l,'start'),end_ref=reference(h,'end'))
        from .segment_evidence import describe
        ev['diagnostics']=describe(packet,marks,lo,l,h,p,confidence,PLACEMENT)
        ev['_fragments']=[x['parts'] for x in packet['hits'] if x.get('parts') and x['start']==l-lo and x['end']==h-lo]
        ev['diagnostics'].update(transcription=packet['info'].get('transcription'),
                                 speech_model=packet['info'].get('model'),transcript_id=packet['info'].get('artifact'))
        outputs.append((m,p,track,role,bounds,sig,ev,confidence,reasons))
    return outputs,packet['cache_hit'],packet['info']['warnings']


def process(db,home,job,*,mock=None):
    start=time.monotonic()
    rid=job['recording_id']
    rec=db.find('recording',rid)
    marks=job['_inputs']
    pending=any(a.get('incomplete') and not any(follows(a,b) for b in marks) for a in marks)
    if not current(db,job):
        job.update(state='SUPERSEDED',stage='STALE')
    elif pending:
        job.update(state='WAITING_CONTEXT',stage='NEEDS_NEXT',next_action='Extend selection or link adjacent marks')
        db.put('pending',dict(id=job['id'],recording_id=rid,state='NEEDS_NEXT',
               **timing(min(a['_lo'] for a in marks),max(a['_hi'] for a in marks))))
    else:
        from . import orchestrator as orch
        if 'stages' not in job:orch.setup(job,job.get('mode','AUTO'))
        if job['mode']!='TRANSCRIPTION_ONLY':
            job['stages']['segmentation']='RUNNING'
            if job['_settings']['ocr']:job['stages']['ocr']='RUNNING'
        job.update(state='RUNNING',stage='PLANNING_SPEECH' if job['mode']=='TRANSCRIPTION_ONLY' else 'SEGMENTING',error=None,_ws=db.ws,started_at=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())
        db.put('job',job)
        # Unlock SQLite during expensive local media work. One worker per sandbox.
        db.db.commit()
        orch.span(job)
        job['_defer']=mock is None
        if job['mode']=='TRANSCRIPTION_ONLY':
            if not rec['has_audio']:raise orch.asr.SpeechPressure('INVALID_AUDIO')
            orch.plan_existing(db,job,rec,[orch.span(job)])
            outputs,hit,warnings=[],False,[]
        else:
            orch.asr.engine.low=job['mode']=='LOW_MEMORY'
            orch.asr.engine.maintain(heavy=True)
            outputs,hit,warnings=inspect(home,rec,job)
        if rec.get('linked_media'):
            from .library import resolve
            resolve(home,rec['media_version'])
        db.start()
        if db.find('job',job['id'])['state'] in ('CANCELLING','CANCELLED','PAUSED'):
            from .selective import Cancelled
            raise Cancelled()
        if not current(db,job):
            job.pop('processing',None)
            job.update(state='SUPERSEDED',stage='STALE')
        else:
            job['_previous_reviews']=db.rows('review',rid)
            for output in outputs:
                proposal(db,job,*output)
            job.pop('_previous_reviews')
            job['external_status']='DISABLED'
            job.update(state='REVIEW_REQUIRED',stage='VERIFY_PLACEMENT',progress_pct=100,
                       cache_hit=hit,warnings=sorted(set(rec['warnings']+warnings)))
    if not job['review_ids'] and job.get('_linked_reviews'):
        linked_done=all(db.find('review',v)['state']=='RESOLVED' for v in job['_linked_reviews'])
        job.update(state='COMPLETED' if linked_done else 'REVIEW_REQUIRED',stage='LINKED_REVIEW',external_status='DISABLED')
    if job.get('review_ids'):
        from .review_data import relationships
        relationships(db,rid)
    job.update(elapsed=clock(round((time.monotonic()-start)*1000)),attempts=job['attempts']+1)
    if job['state'] in ('COMPLETED','REVIEW_REQUIRED'):
        job['_visual_seconds']=time.monotonic()-start
        if job.get('mode')=='TRANSCRIPTION_ONLY':job['state']='COMPLETED'
        orch.published(job,rec,job.get('warnings',[]))
    db.put('job',job)
    if job['state']=='REVIEW_REQUIRED' and job.get('_provider'):
        from .routing import stage
        stage(db,job,mock)
    db.put('outbox',dict(id=job['id'],recording_id=rid,state='PROCESSED'))


def proposal(db,job,mark,place,track,role,bounds,signature,evidence,confidence,reasons):
    rid=job['recording_id']
    regions=mark.get('regions',[]) if mark['scope']=='ITEM' and place in cls.hints(mark) else []
    lineage=event_key(rid,track,place,bounds['_lo'],bounds['_hi'],regions)
    for prior in job.get('_previous_reviews',[]):
        if prior.get('_lineage')!=lineage:continue
        if prior['state']=='RESOLVED':
            old=prior.get('_signature') or {}
            if not old.get('frame_hashes') or any(old.get(k)!=signature.get(k) for k in
                  ('version','length','frame_hashes','speech','language','ocr','audio','region')):continue
        if prior['job_id']==job['id'] or current(db,db.find('job',prior['job_id'])):
            job.setdefault('_linked_reviews',[]).append(prior['id'])
            return
    eid=uid('ev')
    db.put('evidence',dict(id=eid,recording_id=rid,origin='LOCAL',simulation=False,
        time_basis='RECORDING',view=place,preview_url=f'{BASE}/recordings/{rid}/preview',
        **bounds,**evidence))
    result,creative=matching.lookup(db,signature)
    data=dict(id=uid('prop'),decision='REVIEW',track=track,role=role,placement=place,
              features=[],brand_name=None,product_name=None,product_id=None,evidence_ids=[eid],**bounds)
    if confidence!='INSUFFICIENT_EVIDENCE' and creative and role in ('COMMERCIAL','SPONSOR','UNKNOWN'):
        data.update(creative['identity'])
        data.update({k:creative[k] for k in ('variant','offer') if creative.get(k)})
        if role=='UNKNOWN':
            data['role']=creative.get('role','UNKNOWN')
        reasons=[*reasons,'Verified creative candidate. Check current offer and timing.']
    manual=dict(annotation_id=mark['id'],type_codes=mark['type_codes'],note=mark.get('note'))
    if mark['taxonomy_version']=='v1':
        manual['type_codes']=[x for x in mark['type_codes'] if x in cls.CODES['types']]
        mark=dict(mark,position_codes=[x for x in mark['type_codes'] if x in cls.CODES['positions']])
    ids=[a['id'] for a in job['_inputs'] if a['_lo']<bounds['_hi'] and a['_hi']>bounds['_lo']]
    review=dict(id=uid('rev'),recording_id=rid,job_id=job['id'],annotation_ids=ids,
                state='OPEN',origin='LOCAL',simulation=False,comparison='UNCERTAIN',
                manual=manual,reason=' | '.join(reasons) or 'Verify the observed content.',
                proposal=data,occurrence_ids=[],match=result,confidence=confidence,_signature=signature)
    review['_regions']=regions
    review['_lineage']=lineage
    for old in job.get('_previous_reviews',[]):
        if old.get('_lineage')==review['_lineage'] and old['state']=='RESOLVED':
            review['previous_decision']=dict(action=old['action'],review_id=old['id'],
                                             occurrence_ids=old['occurrence_ids'])
            break
    cls.attach(review,mark,creative.get('labels',{}) if creative and data.get('brand_name') else {})
    if confidence=='VISUAL_REVIEW':
        review['reason']+=' A graphic alone is not evidence of paid advertising.'
    if confidence in ('UNCONFIRMED','INSUFFICIENT_EVIDENCE'):
        review['comparison']='UNCERTAIN'
        if 'placement' in review['field_comparisons']:
            review['field_comparisons']['placement']='UNCERTAIN'
    db.put('review',review)
    if '_previous_reviews' in job:
        job['_previous_reviews'].append(review)
    job['review_ids'].append(review['id'])


def remember(db,review,row):
    if row['role'] not in ('SPONSOR','COMMERCIAL','PROMO') or not row.get('brand_name'):
        return
    supplement=db.find('supplement',review['id'],False)
    sig=supplement['_signature'] if supplement else review['_signature']
    if sig['track']!=row['track'] or sig['placement']!=row['placement']:
        return
    identity={k:row[k] for k in ('brand_name','product_name','product_id')}
    labels={k:row.get(k) for k in cls.LABELS}
    version_fields={k:row.get(k) for k in ('variant','offer')}
    previous=(review.get('match') or {}).get('creative_id')
    prior=db.find('creative',previous,False) if previous else None
    if prior and prior['state']=='VERIFIED' and prior['identity']==identity and prior.get('labels',{})==labels and all(prior.get(k)==v for k,v in version_fields.items()):
        row['creative_id']=prior['id']
        return
    cid='creative_'+key(sig,identity,labels,version_fields)[:32]
    if not db.find('creative',cid,False):
        db.put('creative',dict(id=cid,state='VERIFIED',simulation=False,identity=identity,role=row['role'],
                              labels=labels,version=sig['version'],**version_fields,
                              recording_id=row['recording_id'],review_id=review['id'],_signature=sig))
    row['creative_id']=cid
