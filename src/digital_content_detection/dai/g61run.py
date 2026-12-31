"""Offline fixture driver. No labels, secrets, cloud adapters or speech required."""
from pathlib import Path
import sys,time,io,sqlite3,json,hashlib
import psutil
import numpy as np
from PIL import Image
from . import g61media as media
from .g61media import ROOT,read,save,sha256_file
from .g61features import features,thumbnails
from .g61 import detect,CONFIG
from .store import Store,key,union

G5=ROOT.parent/'g5_1hr'


def observations(info):
    result={}
    for seal in sorted((G5/'frames').glob('*/ocr.done')):
        try:
            check=read(seal)
        except (OSError,ValueError):
            continue
        if not isinstance(check,dict) or check.get('source')!=info['source'] or not isinstance(check.get('files'),dict):
            continue
        for name,sha in check['files'].items():
            stamp=name.removesuffix('.jpg.json')
            if name==stamp or not stamp.isdecimal():
                continue
            path=seal.parent/name
            try:
                raw=path.read_bytes()
                if hashlib.sha256(raw).hexdigest()!=sha:
                    continue
                words=json.loads(raw)
                if isinstance(words,list) and all(isinstance(w,dict) and isinstance(w.get('text'),str)
                        and all(isinstance(w.get(k), (int,float)) or isinstance(w.get(k),list)
                            and w[k] and isinstance(w[k][0],(int,float)) for k in ('x','y')) for w in words):
                    result[int(stamp)]=words
            except (OSError,ValueError):
                continue
    return result


def prefix(f,stop):
    i=np.searchsorted(f['ms'],stop)
    return {k:v[:i] for k,v in f.items()}


def groups(rows):
    runs=[]
    for r in rows:
        if r['placement']!='main':
            continue
        if not runs or r['start']>runs[-1]['end']+1000:
            runs.append(dict(start=r['start'],items=[]))
        runs[-1]['end']=r['end']
        runs[-1]['items'].append(r['id'])
    return runs


def timeline(rows,end):
    seq=[]
    cursor=0
    for r in rows:
        if r['placement']!='main':
            continue
        if cursor<r['start']:
            seq.append(dict(start=cursor,end=r['start'],role='unclassified'))
        seq.append(dict(start=r['start'],end=r['end'],role=r['category'],id=r['id']))
        cursor=r['end']
    if cursor<end:
        seq.append(dict(start=cursor,end=end,role='unclassified'))
    assert union(seq)==end and sum(r['end']-r['start'] for r in seq)==end
    return seq


def persist(store,info,rows):
    with store.db:
        store.db.execute('BEGIN IMMEDIATE')
        store.put('recording',info['source'],{k:info[k] for k in ('source','path','end','cache')})
        for r in rows:
            store.put('candidate',r['id'],r)
            store.put('unknown',r['id'],dict(review=r['review'],source=info['source']))
        store.put('snapshot',info['source'],dict(ids=[r['id'] for r in rows],end=info['end']))


def bench(path,name,cold=False):
    if not name.isidentifier():
        raise ValueError('use a simple run name')
    start=time.perf_counter()
    cpu=time.process_time()
    out=ROOT/name
    out.mkdir(parents=True,exist_ok=True)
    for prior in (out/'cold.json',out/'warm.json'):
        if prior.exists() and read(prior)['source']!=sha256_file(path):
            raise ValueError('choose a separate name for different media')
    media.ROOT=out/'cache'
    folder,info=media.prepare(path)
    decoded=time.perf_counter()
    f=features(folder,info)
    ready=time.perf_counter()
    ocr=observations(info)
    seen=time.perf_counter()
    rows,rej=detect(f,info,'F',ocr=ocr)
    analyzed=time.perf_counter()
    images=thumbnails(folder)
    (out/'frames').mkdir(exist_ok=True)
    for r in rows:
        r['keyframes']=[]
        for part in (.2,.5,.8):
            index=int(np.searchsorted(f['ms'],r['start']+part*r['duration_ms']))-1
            index=max(0,index)
            loc='frames/'+str(int(f['ms'][index]))+'.jpg'
            Image.fromarray(images[index]).save(out/loc,quality=94)
            r['keyframes'].append(dict(ms=int(f['ms'][index]),file=loc))
        r['audio_ref']=dict(file=str(path),pts_ms=r['start']+info['origin'],duration_ms=r['duration_ms'])
    dbpath=out/'candidates.sqlite3'
    db=Store(dbpath)
    persist(db,info,rows)
    db.db.close()
    save(out/'timeline.json',timeline(rows,info['end']))
    save(out/'queue.json',rows)
    save(out/'rejected.json',rej)
    save(out/'breaks.json',groups(rows))
    for cat in ('full','overlay','sponsor','promo'):
        save(out/(cat+'.json'),[r for r in rows if r['category']==cat])
    db=Store(dbpath)
    counts=dict(db.db.execute('select kind,count(*) from records group by kind'))
    refs=all(db.get('candidate',r['id'])==r and db.get('unknown',r['id']) for r in rows)
    integrity=db.db.execute('pragma integrity_check').fetchone()[0]
    db.db.close()
    elapsed=time.perf_counter()-start
    used=time.process_time()-cpu
    report=dict(seconds=elapsed,cpu_s=used,util=100*used/elapsed/psutil.cpu_count(),rtf=elapsed*1000/info['end'],
        peak=psutil.Process().memory_info().peak_wset,disk=sum(p.stat().st_size for p in out.rglob('*') if p.is_file()),
        integrity=integrity,refs=refs,counts=counts,db_bytes=dbpath.stat().st_size,source=info['source'],
        duration_ms=info['end'],media_hit=info['hit'],decoded=0 if info['hit'] else info['frames'],samples=len(f['ms']),
        media_s=decoded-start,features_s=ready-decoded,ocr_load_s=seen-ready,ocr_count=len(ocr),detector_s=analyzed-seen,
        rows=len(rows),unique=len(set(r['id'] for r in rows)),digest=key(rows),union_ms=union(rows))
    save(out/('warm.json' if info['hit'] else 'cold.json'),report)
    print(report,flush=True)


if __name__=='__main__':
    bench(Path(sys.argv[1]),sys.argv[2])
