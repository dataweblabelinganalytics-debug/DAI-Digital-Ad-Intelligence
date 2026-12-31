"""Durable per-job stages. QC state belongs to reviewers, execution state to the scheduler."""
import time
from .core import Storage
from .core import check,clock,now,key,Fault
from . import bounded_asr as asr, resources, speech_cache, matching, workflow

MODES=('AUTO','LOW_MEMORY','PERFORMANCE','TRANSCRIPTION_ONLY','VISUAL_ONLY')
ACTIVE=('QUEUED','RUNNING','BACKOFF')
SKIP='NOT_REQUESTED'
class YieldBatch(Exception):pass
class Interrupted(Exception):pass

def available():
    status=asr.engine.status()
    return dict(memory=resources.sample(status['pid']),engine=status,gpu=resources.gpu(),
                device='CPU INT8',model='Whisper Large V3',heavy_slots=1)

def state(j):
    return j.get('processing',{}).get('state',j['state'])

def complete(j):
    return (j['state'] in ('REVIEW_REQUIRED','COMPLETED') and
            state(j) in ('REVIEW_REQUIRED','COMPLETED') and j.get('mode')!='TRANSCRIPTION_ONLY'
            and 'FAILED' not in j.get('stages',{}).values())

def setup(job,mode):
    check(mode in MODES,'INVALID_MODE')
    job['mode']=mode
    job['stages']=dict(segmentation='WAITING',audio_fingerprint='WAITING',
        visual_fingerprint='WAITING',ocr='WAITING',transcription='WAITING',reconciliation='WAITING',qc='WAITING')
    if mode=='VISUAL_ONLY':job['_settings']['speech']=False
    if not job['_settings']['speech']:job['stages']['transcription']=SKIP
    if mode=='TRANSCRIPTION_ONLY':
        check(job['_settings']['speech'],'SPEECH_DISABLED')
        for k in ('segmentation','visual_fingerprint','audio_fingerprint','ocr','qc'):job['stages'][k]=SKIP

def span(j):
    from .selective import merge
    ranges=merge([(x['_lo'],x['_hi']) for x in j['_inputs']])
    check(len(ranges)==1,'DISJOINT_JOB')
    return ranges[0]

def prepare(job,rec,needed,words,verified):
    lo,hi=span(job)
    check(all(lo<=a<b<=hi for a,b in needed),'OUTSIDE_SELECTION')
    job['_plan']=dict(ranges=needed,verified=verified,words=words,media=rec['media_version'],
                      language=rec['language'],epoch=rec.get('clock_epoch','0'),done=[],seconds=0)
    job['processing']=dict(state='QUEUED',retries=0,batches=0)
    job['stages']['transcription']='QUEUED'
    job['measurement']=dict(model='Whisper Large V3',segments=[],matched=len(verified))
    update(job)

def plan_existing(db,j,rec,ranges):
    """Speech-only passes may use a previously computed, current signature for this source."""
    from .selective import merge
    lo,hi=span(j)
    verified=[]
    words=[]
    policy=None
    catalog=db.rows('creative')
    for review in db.rows('review',rec['id']) if catalog else ():
        sig=(db.find('supplement',review['id'],False) or review).get('_signature',{})
        if not sig.get('pcm_hash') or not sig.get('audio') or sig.get('track')!='MAIN':continue
        old=db.find('job',review['job_id'])
        if not workflow.current(db,old) or any(m['media_version']!=rec['media_version'] for m in old['_inputs']):continue
        p=review['proposal']
        a,b=p['_lo'],p['_hi']
        if not any(x<=a<b<=y for x,y in ranges) or any(a<y and b>x for x,y in verified):continue
        for item in catalog:
            prior=item.get('_signature',{})
            if not prior.get('speech_policy') or 'relative_words' not in prior:continue
            if any(prior.get(k)!=sig.get(k) for k in ('frame_hashes','length','ocr','language','track','placement','region','version','pcm_hash')):continue
            try:policy=policy or key(speech_cache.config(rec['language']))
            except (OSError,ImportError,ValueError):continue
            if prior['speech_policy']!=policy or sig['language']!=rec['language']:continue
            candidate=dict(sig,**{k:prior[k] for k in ('speech','roman','languages')})
            _,match=matching.lookup(db,candidate)
            if match and match['id']==item['id']:
                verified.append([a,b])
                words.extend(dict(w,lo=w['lo']+a-lo,hi=w['hi']+a-lo) for w in prior['relative_words'])
                break
    needed=[x for a,b in merge(ranges) for x in speech_cache.uncovered(a,b,verified)]
    prepare(j,rec,needed,words,verified)
    if policy:j['_plan']['policy']=policy

def add_speech(db,j,rec):
    from .selective import merge
    lo,hi=span(j)
    ranges=[]
    for vid in j['review_ids']+j.get('_linked_reviews',[]):
        review=db.find('review',vid)
        p=review['proposal']
        if p['track'] in ('MAIN','AUDIO'):ranges.append([p['_lo'],p['_hi']])
    check(ranges,'NO_ELIGIBLE_AUDIO')
    plan_existing(db,j,rec,merge(ranges))
    j['stages'].update(qc='PARTIAL',reconciliation='PARTIAL')
    j.update(stage='TRANSCRIPTION_QUEUED',mode='AUTO')

def update(j):
    from .selective import merge
    p=j['_plan']
    def length(rows):return sum(b-a for a,b in merge(rows))
    total=length(p['ranges']+p['verified'])
    new=length([(a,b) for a,b,mode in p['done'] if mode=='TRANSCRIBED'])
    reused=length(p['verified']+[(a,b) for a,b,mode in p['done'] if mode=='CACHE'])
    done=length(p['verified']+[(a,b) for a,b,_ in p['done']])
    m=j['measurement']
    m.update(processed=clock(new),reused=clock(reused),eligible=clock(total),
             completed=clock(done),remaining=clock(total-done),elapsed=clock(round(p['seconds']*1000)))
    m['segments']=[dict(start=clock(a),end=clock(b),mode=mode) for a,b,mode in p['done']]
    m['segments']+=[dict(start=clock(a),end=clock(b),mode='VERIFIED_CREATIVE') for a,b in p['verified']]
    m['segments'].sort(key=lambda s:(s['start'],s['end']))
    j['progress_pct']=min(99,round(100*done/total)) if done<total else 100
    m['throughput']=round(new/1000/p['seconds'],3) if p['seconds'] and new else None
    if new>=60000 and p['seconds'] and total>done:
        m['eta']=clock(round((total-done)*p['seconds']*1000/new))
    else:m.pop('eta',None)

def visual_checkpoint(home,j,warnings):
    # The sealed detector packet already contains the OCR and G6.1 boundaries.
    from .selective import Cancelled
    db=Storage(home/'demo.sqlite3',j['_ws'])
    try:
        db.start()
        saved=db.find('job',j['id'])
        if saved['state']!='RUNNING' or not workflow.current(db,saved):raise Cancelled()
        j['stages'].update(segmentation='COMPLETE',visual_fingerprint='RUNNING',
            audio_fingerprint='RUNNING',ocr=SKIP if not j['_settings']['ocr'] else
            'FAILED' if any('OCR_UNAVAILABLE' in w for w in warnings) else 'COMPLETE')
        saved.update(stages=j['stages'],stage='FINGERPRINTS',visual_checkpoint=now())
        j['visual_checkpoint']=saved['visual_checkpoint']
        persist(db,saved)
    finally:db.db.close()

def published(j,rec,warnings):
    stages=j['stages']
    if j['mode']!='TRANSCRIPTION_ONLY':
        stages.update(segmentation='COMPLETE',visual_fingerprint='COMPLETE',
            audio_fingerprint='FAILED' if 'FINGERPRINT_AUDIO_UNAVAILABLE' in warnings else 'COMPLETE' if rec['has_audio'] else 'NO_AUDIO',
            ocr=SKIP if not j['_settings']['ocr'] else 'FAILED' if any('OCR_UNAVAILABLE' in w for w in warnings) else 'COMPLETE',
            qc='AVAILABLE')
    if '_plan' in j:
        stages.update(reconciliation='PARTIAL')
        if stages['qc']=='AVAILABLE':stages['qc']='PARTIAL'
        j['stage']='TRANSCRIPTION_QUEUED'
        update(j)
    else:
        stages.update(reconciliation='COMPLETE')
        if stages['transcription']=='WAITING':
            stages['transcription']=j.get('measurement',{}).get('speech_status','NOT_REQUIRED')
        if stages['ocr']=='FAILED' or stages['audio_fingerprint']=='FAILED':
            stages.update(reconciliation='PARTIAL',qc='PARTIAL')

def persist(db,j):
    db.put('job',j)
    db.db.commit()

def reconcile(db,j,words,policy):
    """Append machine evidence without changing the original proposal or the decision."""
    lo,_=span(j)
    for vid in dict.fromkeys(j['review_ids']+j.get('_linked_reviews',[])):
        review=db.find('review',vid)
        prop=review['proposal']
        if prop['track'] not in ('MAIN','AUDIO'):continue
        a,b=prop['_lo'],prop['_hi']
        selected=[dict(w,lo=w['lo']-a,hi=w['hi']-a) for w in words if a<=w['lo']<w['hi']<=b]
        text=' '.join(x['text'].strip() for x in selected).strip()
        roman=matching.render(text)['rendering'] if any('\u0900'<=x<='\u097f' for x in text) else None
        existing=db.find('supplement',vid,False) or {}
        signature=dict(existing.get('_signature',review['_signature']),speech=matching.normalized(text),
            languages=sorted(set(x['language'] for x in selected)),roman=matching.normalized(roman or ''),
            relative_words=selected,speech_policy=policy)
        match,creative=matching.lookup(db,signature)
        db.put('supplement',dict(existing,id=vid,recording_id=j['recording_id'],job_id=j['id'],
            transcript=text,roman_hindi=roman,match=match,suggestion=creative['identity'] if creative else None,
            _signature=signature,state='COMPLETE'))
    if j['mode']=='TRANSCRIPTION_ONLY':
        j['transcript']=' '.join(w['text'] for w in words)
    j['processing'].update(state='COMPLETED',finished=now(),checkpoint=clock(max((b for a,b in j['_plan']['ranges']+j['_plan']['verified']),default=lo)))
    j['stages'].update(transcription='COMPLETE',reconciliation='COMPLETE')
    if j['mode']!='TRANSCRIPTION_ONLY':
        j['stages']['qc']='AVAILABLE'
        if 'FAILED' in j['stages'].values():
            j['stages'].update(reconciliation='PARTIAL',qc='PARTIAL')
    j.update(progress_pct=100,stage='EVIDENCE_READY',error=None)

def interrupt(j,action):
    p=j.get('processing')
    if p:
        p['state']='CANCELLED' if action=='cancel' else 'PAUSED'
        j['stages'][p.get('repair','transcription')]=p['state']
        j.update(stage=p['state'],error=None)
    else:
        j.update(state='CANCELLED' if action=='cancel' else 'PAUSED',stage='OPERATOR_STOP',error=None)
        for k,v in j.get('stages',{}).items():
            if v=='RUNNING':j['stages'][k]=j['state']

def control(j,action):
    s=state(j)
    if action in ('ocr','audio_fingerprint') and s in ('COMPLETED','REVIEW_REQUIRED') and j.get('stages',{}).get(action)=='FAILED':
        j.setdefault('processing',dict(batches=0,retries=0)).update(repair=action,state='QUEUED')
        j['stages'][action]='QUEUED'
        j.update(stage=action.upper()+'_QUEUED',error=None)
    elif action in ('pause','cancel') and (s in ACTIVE or action=='cancel' and s in ('FAILED','PAUSED')):
        interrupt(j,action)
    elif action in ('resume','retry') and s in ('PAUSED','CANCELLED','FAILED','BACKOFF'):
        if 'processing' in j:
            j['processing'].update(state='QUEUED',retries=0)
            j['stages'][j['processing'].get('repair','transcription')]='QUEUED'
        else:j['state']='QUEUED'
        j.update(stage='QUEUED',error=None)
    else:raise Fault(409,'INVALID_TRANSITION')

def restart(db):
    for j in db.rows('job'):
        if 'processing' in j and state(j) in ACTIVE:
            interrupt(j,'pause')
            j['stage']='RESUME_REQUIRED'
            db.put('job',j)

def recovered(j,m):
    p=j['processing']
    old=p.get('reading',{})
    field='commit_free' if j['stage'].startswith('COMMIT_') else 'available'
    return (time.time()>=p['retry_at'] and m.get(field,0)>=old.get(field,0)+128
        and not resources.guard(m,'BEFORE_LOAD',j.get('mode')=='LOW_MEMORY'))

def fault(j,exc):
    code=exc.code
    p=j['processing']
    reading=exc.reading or resources.sample()
    transient=code.startswith(('RAM_','COMMIT_'))
    status='PAUSED' if transient or code in ('RESOURCE_GUARD','WORKER_BUSY','ADDRESS_SPACE_LIMIT') else 'FAILED'
    if transient and p['retries']<2:
        status='BACKOFF'
        p.update(retry_at=time.time()+30*2**p['retries'],retries=p['retries']+1)
    p.update(state=status,reading=reading)
    j['stages']['transcription']=status
    reason=code.replace('_',' ').capitalize()
    if transient:
        field='commit_free' if code.startswith('COMMIT_') else 'available'
        floor=850 if field=='commit_free' else 650 if j.get('mode')=='LOW_MEMORY' else 450
        if code.endswith('BEFORE_LOAD'):floor+=2400 if field=='commit_free' else 1700
        reason+=f" · {reading.get(field,'?')} MiB available · need more than {floor} MiB"
    j.update(stage=code,error=dict(code=code,message=reason,retryable=True))

def choose(db,visual_waiting):
    rows=db.db.execute("""select ws,payload from object_store where kind='job'
      and json_extract(payload,'$.processing.state') in ('QUEUED','BACKOFF','RUNNING')
      order by coalesce(json_extract(payload,'$.processing.last'),''),id""").fetchall()
    if not rows:return None
    import json
    m=resources.sample()
    for ws,payload in rows:
        j=json.loads(payload)
        if state(j)=='BACKOFF' and not recovered(j,m):continue
        if visual_waiting and (not asr.engine.loaded or j['processing']['batches']%3==0):continue
        db.ws=ws
        return j
    return None

def repair(db,home,j):
    """Rebuild only missing sensor evidence. Never rerun detection or republish QC rows."""
    from . import local_media, selected_media, selective
    from .library import resolve
    import numpy as np
    from scipy.signal import resample_poly
    rec=db.find('recording',j['recording_id'])
    which=j['processing']['repair']
    lo,hi=span(j)
    j['processing']['state']='RUNNING'
    j['stages'][which]='RUNNING'
    j.update(stage=which.upper(),started_at=now(),slice_base=j.get('elapsed'),error=None)
    persist(db,j)
    start=time.monotonic()
    try:
        if not workflow.current(db,j) or any(m['media_version']!=rec['media_version'] for m in j['_inputs']):
            raise asr.SpeechPressure('STALE_INPUT')
        asr.engine.maintain(heavy=True)
        path=resolve(home,rec['media_version'])
        lines={}
        pcm=np.empty(0)
        if which=='ocr':
            spans,_=local_media.visual_spans(path,home/'analysis',key(rec['_sha'],rec['media_version']),
                lo,hi,rec['has_audio'],dict(recording=rec['id'],epoch=rec.get('clock_epoch','0'),ocr=True),
                origin=rec['_origin'] if rec.get('direct') else 0)
            for a,b,folder,info in spans:
                if any('OCR_UNAVAILABLE' in w for w in info['warnings']):raise asr.SpeechPressure('OCR_UNAVAILABLE')
                lines.update({a+int(t)-lo:v for t,v in info['ocr'].items() if lo<=a+int(t)<hi})
        else:
            offset=rec.get('_audio_offset',0)
            samples=np.frombuffer(selected_media.aligned_pcm(path,lo+offset,hi+offset),dtype='<i2').astype('float32')/32768
            pcm=resample_poly(samples,1,2)
        packet=dict(info=dict(times=[],ocr=lines,words=[]),pcm=pcm)
        db.start()
        row=db.find('job',j['id'])
        if state(row)!='RUNNING' or row.get('started_at')!=j['started_at']:
            db.db.rollback()
            return
        if not workflow.current(db,row) or db.find('recording',rec['id'])['media_version']!=rec['media_version']:
            raise asr.SpeechPressure('STALE_INPUT')
        for vid in dict.fromkeys(row['review_ids']+row.get('_linked_reviews',[])):
            review=db.find('review',vid)
            prop=review['proposal']
            if which=='audio_fingerprint' and prop['track'] not in ('MAIN','AUDIO'):continue
            a,b=prop['_lo']-lo,prop['_hi']-lo
            values,evidence=matching.fingerprint(packet,a,b,prop['track'],prop['placement'],review.get('_regions',[]),lo)
            extra=db.find('supplement',vid,False) or dict(id=vid,job_id=j['id'],recording_id=rec['id'],state='COMPLETE')
            sig=extra.get('_signature',review['_signature']).copy()
            if which=='ocr':
                sig.update(ocr=values['ocr'])
                extra.update(ocr_text=evidence['ocr_text'])
            else:sig.update(audio=values['audio'],pcm_hash=selective.raw_hash(pcm,a,b))
            match,item=matching.lookup(db,sig)
            extra.update(_signature=sig,match=match,suggestion=item['identity'] if item else None)
            db.put('supplement',extra)
        row['stages'][which]='COMPLETE'
        row['processing'].pop('repair')
        row['processing'].update(state='COMPLETED',finished=now())
        row['repair_elapsed']=clock(round(1000*(time.monotonic()-start)))
        row.update(stage='EVIDENCE_READY')
        if 'FAILED' not in row['stages'].values():row['stages'].update(qc='AVAILABLE',reconciliation='COMPLETE')
        persist(db,row)
    except Exception as exc:
        db.db.rollback()
        db.start()
        row=db.find('job',j['id'])
        if state(row)!='RUNNING' or row.get('started_at')!=j['started_at']:
            db.db.rollback()
            return
        code=exc.code if isinstance(exc,asr.SpeechPressure) else 'DECODER_FAILURE'
        row.update(stage=code,error=dict(code=code,message=code.replace('_',' ').capitalize(),retryable=True))
        row['processing']['state']='FAILED'
        row['stages'][which]='FAILED'
        persist(db,row)

def run(db,home,j):
    """One interruptible slice, with durable cache commits before yielding."""
    from .library import resolve
    if j['processing'].get('repair'):return repair(db,home,j)
    rec=db.find('recording',j['recording_id'])
    p=j['_plan']
    def valid(row):
        return (workflow.current(db,row) and row['state']!='SUPERSEDED'
            and all(x['media_version']==rec['media_version'] for x in row['_inputs'])
            and (rec['media_version'],rec['language'],rec.get('clock_epoch','0'))==
                (p['media'],p['language'],p['epoch']))
    if not valid(j):
        interrupt(j,'pause')
        j.update(stage='STALE_INPUT')
        persist(db,j)
        return
    mode=j.get('mode','AUTO')
    asr.engine.low=mode=='LOW_MEMORY'
    m=resources.sample()
    budget=1 if asr.engine.low or m['available']<1500 or m['cpu']>80 else 4 if mode=='PERFORMANCE' and m['available']>3000 else 2
    j['processing'].update(state='RUNNING',last=now(),budget=budget,batches=j['processing']['batches']+1)
    j['stages']['transcription']='RUNNING'
    j.update(stage='TRANSCRIBING',error=None,started_at=now(),slice_base=j.get('elapsed'))
    persist(db,j)
    start=time.monotonic()
    base=p['seconds']
    def read():
        row=db.find('job',j['id'])
        if state(row)!='RUNNING' or not valid(row) or row['started_at']!=j['started_at']:raise Interrupted()
        live=db.find('recording',j['recording_id'])
        if any(live.get(k)!=rec.get(k) for k in ('media_version','language','clock_epoch','_sha')):raise Interrupted()
        return row
    def check_cancel():
        read()
    def sync():
        db.start()
        row=read()
        p['seconds']=base+time.monotonic()-start
        update(j)
        # Review actions can commit while a chunk is in flight.
        for field in ('state','review_ids','_linked_reviews','revision'):
            if field in row:j[field]=row[field]
        j['elapsed']=clock(round((p['seconds']+j.get('_visual_seconds',0))*1000))
    count=0
    def checkpoint(packet):
        nonlocal count
        a,b=packet['lo'],packet['hi']
        if any(x<=a and b<=y for x,y,_ in p['done']):return
        kind='TRANSCRIBED' if packet.get('loaded') else packet['state']
        if kind=='MISSING_AUDIO':raise asr.SpeechPressure('INVALID_AUDIO')
        p['done'].append([a,b,kind])
        j['processing']['checkpoint']=clock(max(y for x,y,_ in p['done']))
        sync()
        persist(db,j)
        if kind!='CACHE':
            count+=1
            if count>=budget and j['measurement']['remaining']!='00:00:00':raise YieldBatch()
    token=speech_cache.cancel.set(check_cancel)
    try:
        try:
            path=resolve(home,rec['media_version']) if rec.get('linked_media') else home/rec['media_version']/'preview.mp4'
            try:cfg=speech_cache.config(rec['language'])
            except (OSError,ValueError,ImportError) as exc:raise asr.SpeechPressure('MODEL_INIT_FAILED') from exc
            if p.get('policy',key(cfg))!=key(cfg):raise asr.SpeechPressure('MODEL_POLICY_CHANGED')
            p['policy']=key(cfg)
            lo,_=span(j)
            words=[dict(w,lo=w['lo']+lo,hi=w['hi']+lo) for w in p['words']]
            for a,b in p['ranges']:
                result=speech_cache.transcribe(path,home,rec,a,b,cfg=cfg,progress=checkpoint)
                words.extend(dict(w,lo=w['lo']+a,hi=w['hi']+a) for w in result['words'])
            sync()
            reconcile(db,j,sorted(words,key=lambda x:x['lo']),key(cfg))
        except YieldBatch:
            sync()
            j['processing']['state']='QUEUED'
            j['stages']['transcription']='QUEUED'
            j['stage']='TRANSCRIPTION_QUEUED'
        except Interrupted:raise
        except Exception as exc:
            db.db.rollback()
            sync()
            fault(j,exc if isinstance(exc,asr.SpeechPressure) else asr.SpeechPressure('STAGE_'+type(exc).__name__.upper()))
        persist(db,j)
    except Interrupted:
        db.db.rollback()
        db.start()
        row=db.find('job',j['id'])
        if state(row)=='RUNNING' and row.get('started_at')==j['started_at']:
            interrupt(row,'pause')
            row.update(stage='STALE_INPUT')
            persist(db,row)
        else:db.db.rollback()
    finally:speech_cache.cancel.reset(token)
