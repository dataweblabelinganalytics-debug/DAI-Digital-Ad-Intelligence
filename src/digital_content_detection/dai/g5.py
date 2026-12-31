"""G5 measured replay of the existing detector. Reference annotations are never read here."""
import math
from collections import Counter
from .g5scan import ROOT,VIDEO,read,save,psutil,sha256_file,time,sys,Path
from .detect import detect
from .g5scan import shards,valid
from .store import Store,key,union,dump
from .provider import queue,package,PROMPT,SCHEMA
from .local import fingerprints


def ingest_clip(db,source,lo,hi,events):
    if not 0<=lo<hi or any(not lo<=e['ms']<hi for e in events):
        raise ValueError('range')
    with db.db:
        db.db.execute('BEGIN IMMEDIATE')
        item=key(source,lo)
        value=dict(lo=lo,hi=hi,events=events)
        known=db.get('clip',item)
        if known and known!=value:
            raise ValueError('changed clip')
        if known:
            return False
        cursor=db.get('cursor',source) or dict(end=0)
        if cursor['end']!=lo:
            raise ValueError('gap or out of order')
        db.put('clip',item,value)
        db.put('cursor',source,dict(end=hi))
    return True


def continuous(d,cfg,span,db,full):
    end=d['end']
    cursor=key('ordered-v2',d['sha'],span,cfg)
    stream=dict(samples=[],shots=[],levels=[],gaps=[])
    audit=[]
    prev=None
    for lo in range(0,end,span):
        hi=min(lo+span,end)
        samples=[s for s in d['samples'] if lo<=s['ms']<hi]
        packet=dict(samples=samples,shots=[r for r in d['shots'] if lo<=r[0]<hi],
                    levels=[r for r in d['levels'] if lo<=r[0]<hi],gaps=[g for g in d['gaps'] if lo<=g[1]<hi])
        ingest_clip(db,cursor,lo,hi,[dict(ms=lo,packet=packet)])
        stored=db.get('clip',key(cursor,lo))['events'][0]['packet']
        for name in stream:
            stream[name].extend(stored[name])
        if lo:
            prev=db.get('tail',key(cursor,lo-span))['pending'][0]['start']
        # Reconcile only evidence visible so far. No clip edge is a semantic cut.
        result=detect(stream,{'candidates':[]},hi,cfg['catalog'],cfg['step_ms'])
        tail=result['main'][-1]
        pending=[tail]+[r for r in result['placements'] if hi-r['last']<=4000]
        if hi==end:
            tail['decision']='REVIEW'
        audit.append(dict(lo=lo,hi=hi,pending=pending,prior_tail=prev,
                          main=len(result['main']),placements=len(result['placements'])))
        with db.db:
            db.put('tail',key(cursor,lo),dict(pending=pending,disposition='REVIEW' if hi==end else 'NEEDS_NEXT'))
        prev=tail['start']
    restored=stream['samples']
    if restored!=d['samples'] or stream['shots']!=d['shots'] or stream['levels']!=[v for v in d['levels'] if 0<=v[0]<end]:
        raise ValueError('sample loss')
    expected=[dict(r) for r in full['main']]
    expected[-1]['decision']='REVIEW'
    return dict(restored_shots=len(stream['shots']),clips=audit,span=span,coverage=sum(r['hi']-r['lo'] for r in audit),
                main_equal=result['main']==expected,placements_equal=result['placements']==full['placements'],
                recovered_samples=len(restored))


def evaluate(d,cfg,stop,tag,ocr,asr):
    proc=psutil.Process()
    t=time.perf_counter()
    cpu=time.process_time()
    dbpath=ROOT/f'final-{stop}.sqlite3'
    db=Store(dbpath)
    source=d['sha']
    result=detect(d,{'candidates':[]},stop,cfg['catalog'],cfg['step_ms'])
    if stop==d['end']:
        result['main'][-1]['decision']='REVIEW'
    rows=result['placements']
    lines=[dict(r,id=str(r['start'])) for probe in asr for r in probe['lines'] if r['end']<=stop]
    audit=dict(sha256=source,metadata={'channel':'Aaj Tak','language':'hi'},speech=dict(lines=lines))
    io=time.perf_counter()
    fpkey=key(source,rows)
    cached=db.get('fingerprint',fpkey)
    if cached is None:
        fingerprints(VIDEO,rows,d['origin'])
        with db.db:
            db.put('fingerprint',fpkey,rows)
    else:
        rows=cached
    result['placements']=rows
    fp_time=time.perf_counter()-io
    requests={}
    startdb=time.perf_counter()
    with db.db:
        db.put('source',source,dict(path=str(VIDEO),end=stop,origin=d['origin']))
        for row in result['main']+rows:
            identity=key(source,{k:v for k,v in row.items() if k!='decision'})
            db.put('proposal',identity,row)
            db.put('review',identity,dict(source=source,decision='REVIEW' if stop==d['end'] else row['decision']))
            payload=package(audit,d,ROOT,row)
            jid=queue(db,payload,{})
            text=dump({k:v for k,v in payload.items() if k!='frames'})
            requests[jid]=dict(images=len(payload['frames']),tokens=math.ceil((len(text)+len(PROMPT)+len(dump(SCHEMA)))/3.5))
        db.put('evidence',source,dict(signals='signals.json',end=stop,analysis=result))
    elapsed=time.perf_counter()-t
    counts=dict(db.db.execute('select kind,count(*) from records group by kind'))
    integrity=db.db.execute('pragma integrity_check').fetchone()[0]
    refs=all(db.get('queue',j)['file']==source for j in requests)
    db.db.close()
    mark=next(m for m in d['marks'] if m['end']==stop)
    # Shard OCR costs are apportioned for a prefix ending inside a 120 s shard.
    costs=[min(1,max(0,(stop-i*120000)/min(120000,d['end']-i*120000))) for i in range(len(ocr))]
    cold=tag=='fresh'
    ocr_s=sum(w*m['seconds'] for w,m in zip(costs,ocr)) if cold else 0
    secs=elapsed+ocr_s+(mark['seconds'] if cold else 0)
    cpu_s=time.process_time()-cpu+((mark['cpu']+sum(w*m['cpu'] for w,m in zip(costs,ocr))) if cold else 0)
    n=result['sample_count']
    sigs=Counter(r['fingerprint'] for r in rows)
    images=sum(v['images'] for v in requests.values())
    tokens=sum(v['tokens'] for v in requests.values())
    news=[r for r in rows if r['track']!='main']
    out=dict(end=stop,tag=tag,seconds=secs,rtf=secs*1000/stop,analysis_s=elapsed,pack_and_store_s=time.perf_counter()-startdb,
             fingerprint_s=fp_time,ocr_s=ocr_s,cpu_seconds=cpu_s,cpu_percent_machine=100*cpu_s/(secs*psutil.cpu_count()),
             peak_python=proc.memory_info().peak_wset,ocr_peak=max(m['peak'] for w,m in zip(costs,ocr) if w) if cold else 0,
             db_bytes=dbpath.stat().st_size,frames=mark['frames'],ocr_samples=n,empty_ocr=sum(not s['ocr'] for s in d['samples'][:n]),
             audio_frames=sum(0<=a[0]<stop for a in d['levels']),speech_lines=len(lines),shots=len(result['shots']),
             logical=len(result['main']),candidates=len(rows),unique_signatures=len(sigs),repeat_signatures=len(rows)-len(sigs),
             brands=sorted(set(r['brand'] for r in rows if r['brand'])),products=sorted(set(r['product'] for r in rows if r['product'])),
             overlays=len(news),sponsors=None,overlay_ms=union(news),candidate_ms=union(rows),pending=int(stop<d['end']),
             duplicates=len(rows)-len(set(key(r) for r in rows)),integrity=integrity,records=counts,refs_ok=refs,
             cache_hit=cached is not None,requests=len(requests),potential=len(rows)+len(result['main']),images=images,
             text_tokens=tokens,output_tokens=300*len(requests),warnings=['unverified','sampled speech only','English OCR','EOF review'])
    save(ROOT/f'{stop}-{tag}.json',out)
    save(ROOT/f'{stop}-timeline.json',dict(result,placements=rows))
    return result,out


def run():
    t=time.perf_counter()
    d=read(ROOT/'signals.json')
    if sha256_file(VIDEO)!=d['sha']:
        raise ValueError('wrong file')
    for args in shards(d['sha'],d['end']):
        if not valid(*args,True):
            raise ValueError('invalid OCR or image shard. Run scan and ocr recovery')
    ocr=read(ROOT/'ocr-progress.json')
    asr=read(ROOT/'asr.json')
    cfg=read(Path('config/dai.json'))
    size=0
    for s in d['samples']:
        f=ROOT/s['image']
        raw=Path(str(f)+'.json')
        s['ocr']=read(raw)
        size+=f.stat().st_size+raw.stat().st_size
        s['bytes']=size
    load=time.perf_counter()-t
    cached='cached' in sys.argv
    runs=[]
    for m in d['marks'][-1:] if cached else d['marks']:
        a,b=evaluate(d,cfg,m['end'],'cached' if cached else 'fresh',ocr,asr)
        b.update(frame_cache_bytes=d['samples'][b['ocr_samples']-1]['bytes'],shared_load_s=load)
        runs.append(b)
        print(m['end'],b['seconds'],b['logical'],b['candidates'],flush=True)
    save(ROOT/('checked-replay.json' if cached else 'rerun.json'),runs)
    if cached and 'clips' not in sys.argv:
        return
    # Fingerprints are additional metadata, excluded from the streaming decision comparison.
    for r in a['placements']:
        r.pop('fingerprint',None)
    db=Store(ROOT/'ordered.sqlite3')
    for span in (120000,60000,300000):
        save(ROOT/f'clips-{span}.json',continuous(d,cfg,span,db,a))
    db.db.close()


if __name__=='__main__':
    run()
