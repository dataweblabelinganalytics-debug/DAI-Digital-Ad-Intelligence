"""Check an authorized selection before speech. Persist measured progress across restarts."""
import hashlib,time
from .core import Storage,clock,now,key,check,total
from . import matching,speech_cache,classification as cls

class Cancelled(Exception):pass

def pause_interrupted(home):
    db=Storage(home/'demo.sqlite3')
    try:
        db.start()
        from .review_data import relationships
        for ws, in db.db.execute('SELECT id FROM workspace').fetchall():
            db.ws=ws
            from .orchestrator import restart
            restart(db)
            for j in db.rows('job'): 
                if not j['simulation'] and j['state'] in ('QUEUED','RUNNING','CANCELLING'):
                    j.update(state='PAUSED',stage='RESUME_REQUIRED')
                    db.put('job',j)
            for rec in db.rows('recording'):relationships(db,rec['id'])
        db.db.commit()
    finally:db.db.close()

def analyzed(db,j):
    return bool(j.get('_settings') and j.get('submission_id') and
                db.find('submission',j['submission_id'])['mode']=='LOCAL')

def estimate(db,rec,items,actor,admin):
    from .workflow import current
    check(isinstance(items,list) and items and len(items)<=500 and all(isinstance(i,dict) and
          'annotation_id' in i and 'revision' in i for i in items),'SELECT_MARKS')
    selected=[]
    for i in items:
        m=db.find('annotation',i['annotation_id'])
        check(m['recording_id']==rec['id'] and (m['created_by']==actor or admin),'DENIED',status=403)
        check(m['revision']==i['revision'] and m['media_version']==rec['media_version']
            and m['state']!='DELETED','STALE_REVISION',status=412)
        selected.append(m)
    from .orchestrator import complete
    prior=[(m['_lo'],m['_hi']) for j in db.rows('job',rec['id']) if complete(j)
           and analyzed(db,j) and current(db,j) for m in j['_inputs']]
    merged=merge([(m['_lo'],m['_hi']) for m in selected])
    remaining=sum(b-a for x,y in merged for a,b in speech_cache.uncovered(x,y,prior))
    unique=sum(b-a for a,b in merged)
    return dict(total=rec['duration'],**total(selected),count=len(selected),recordings=1,
                processed=clock(unique-remaining),remaining=clock(remaining),model='Whisper Large V3',
                full=merged==[(0,rec['_end'])])

def merge(ranges):
    out=[]
    for a,b in sorted(ranges):
        if out and a<=out[-1][1]:out[-1]=(out[-1][0],max(out[-1][1],b))
        else:out.append((a,b))
    return out

def raw_hash(pcm,start,end):
    return hashlib.sha256(pcm[start*8:end*8].tobytes()).hexdigest()

def speech(home,rec,job,packet,proposals,lo,hi):
    from . import local_media
    from .workflow import current
    db=Storage(home/'demo.sqlite3',ws=job.get('_ws','ws_demo'))
    began=time.monotonic()
    data=dict(model='Whisper Large V3',segments=[],matched=0,started=now(),processed=clock(0),reused=clock(0))
    job['measurement']=data
    new=[];cached=[];words=[];quiet=[]
    def progress(stage):
        db.start()
        saved=db.find('job',job['id'])
        if saved['state']!='RUNNING' or not current(db,saved):
            db.db.rollback()
            raise Cancelled()
        processed=sum(b-a for a,b in merge(new))
        reused=sum(b-a for a,b in merge(cached))
        done=min(hi-lo,sum(b-a for a,b in merge(new+cached+quiet)))
        data.update(processed=clock(processed),reused=clock(reused),completed=clock(done),
                    remaining=clock(hi-lo-done),elapsed=clock(int(1000*(time.monotonic()-began))))
        if stage=='TRANSCRIBING' and job.get('_defer'):stage='PLANNING_SPEECH'
        saved.update(stage=stage,measurement=data,progress_pct=round(100*done/(hi-lo)))
        db.put('job',saved)
        db.db.commit()
    def note(a,b,mode):
        data['segments'].append(dict(start=clock(a),end=clock(b),mode=mode))
        (new if mode=='TRANSCRIBED' else cached).append((a,b))
    def on_chunk(c):
        if c.get('state')=='CACHE':
            note(c['lo'],c['hi'],'CACHE')
        elif c.get('loaded'):
            note(c['lo'],c['hi'],'TRANSCRIBED')
        else:
            quiet.append((c['lo'],c['hi']))
            data['segments'].append(dict(start=clock(c['lo']),end=clock(c['hi']),mode=c['state']))
        progress('TRANSCRIBING')
    try:
        progress('FINGERPRINTS')
        spans=[]
        creatives=db.rows('creative')
        cfg=None
        if rec['has_audio'] and job['_settings']['speech']:
            for a,b,p,role,m,_,confidence in proposals:
                if cls.lane(p) not in ('MAIN','AUDIO') and p!='UNKNOWN':continue
                if p=='UNKNOWN' and all(x['scope']=='ITEM' and all(cls.lane(k)=='OVERLAY' for k in cls.hints(x)) for x in job['_inputs']):continue
                spans.append((a,b))
                if p=='UNKNOWN' or not creatives:continue
                sig,_=matching.fingerprint(packet,a-lo,b-lo,cls.lane(p),p,[],lo)
                sig['language']=rec['language']
                digest=raw_hash(packet['pcm'],a-lo,b-lo)
                # Only exact complete media with compatible ASR and verified provenance can supply words.
                for cr in creatives:
                    old=cr.get('_signature',{})
                    if not old.get('speech_policy') or old.get('pcm_hash')!=digest or not sig['audio']:continue
                    if any(sig.get(k)!=old.get(k) for k in ('frame_hashes','length','ocr','language','track','placement','region','version')):continue
                    try:cfg=cfg or key(speech_cache.config(rec['language']))
                    except (OSError,ValueError,ImportError):continue
                    if old['speech_policy']!=cfg:continue
                    candidate=dict(sig,**{k:old[k] for k in ('speech','roman','languages')})
                    match,verified=matching.lookup(db,candidate)
                    if verified and verified['id']==cr['id']:
                        words.extend(dict(w,lo=w['lo']+a-lo,hi=w['hi']+a-lo) for w in old['relative_words'])
                        note(a,b,'VERIFIED_CREATIVE')
                        data['matched']+=1
                        break
        needed=[x for a,b in merge(spans) for x in speech_cache.uncovered(a,b,cached)]
        progress('TRANSCRIBING' if needed else 'ASSEMBLING')
        if job.get('_defer') and needed:
            from .orchestrator import prepare
            prepare(job,rec,needed,words,cached)
            return dict(asr='PENDING',words=words,policy=cfg)
        def check_cancel():
            if db.find('job',job['id'])['state']!='RUNNING':raise Cancelled()
        token=speech_cache.cancel.set(check_cancel)
        try:
            opts=local_media.transcript_options(home,rec,lo,hi,job['_settings'],ranges=needed,progress=on_chunk)
        finally:speech_cache.cancel.reset(token)
        for a,b in opts.pop('hits',[]):
            if (a,b) not in cached:note(a,b,'CACHE')
        if words:
            opts.update(words=sorted(opts['words']+words,key=lambda w:w['lo']))
            if opts['asr'] in ('NO_WORDS','NO_SPEECH'):opts['asr']='TRANSCRIBED'
        opts['policy']=cfg or (key(speech_cache.config(rec['language'])) if opts.get('artifact') else None)
        progress('ASSEMBLING')
        data.update(completed=clock(hi-lo),remaining=clock(0),speech_status=opts['asr'])
        return opts
    finally:db.db.close()
