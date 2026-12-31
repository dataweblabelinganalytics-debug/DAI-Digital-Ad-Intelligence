"""Virtual sequential feed. Each packet is durable before it affects reconciliation."""
from .g61run import *
from .g5 import ingest_clip


def packet(db,stream,lo,hi,data):
    buf=io.BytesIO()
    np.savez(buf,**data)
    raw=buf.getvalue()
    import hashlib
    digest=hashlib.sha256(raw).hexdigest()
    with db.db:
        db.db.execute('CREATE TABLE IF NOT EXISTS packets(digest TEXT PRIMARY KEY,data BLOB)')
        db.db.execute('INSERT OR IGNORE INTO packets VALUES(?,?)',(digest,raw))
    ingest_clip(db,stream,lo,hi,[dict(ms=lo,digest=digest)])
    ref=db.get('clip',key(stream,lo))['events'][0]['digest']
    blob=db.db.execute('select data from packets where digest=?',(ref,)).fetchone()[0]
    if hashlib.sha256(blob).hexdigest()!=ref:
        raise ValueError('packet integrity')
    with np.load(io.BytesIO(blob)) as archive:
        return dict(archive)


def simulate(f,info,ocr,span,full,path):
    db=Store(path)
    source=key(info['source'],span,info['cache'],read(CONFIG),sha256_file(Path(__file__).with_name('g61features.py')),'g61clips-v2')
    stream={k:np.empty_like(v) for k,v in f.items()}
    cursor=0
    checks=[]
    for lo in range(0,info['end'],span):
        hi=min(lo+span,info['end'])
        stop=int(np.searchsorted(f['ms'],hi))
        chunk=packet(db,source,lo,hi,{k:v[cursor:stop] for k,v in f.items()})
        for k,v in chunk.items():
            stream[k][cursor:stop]=v
        cursor=stop
        rows,_=detect({k:v[:cursor] for k,v in stream.items()},dict(info,end=hi),ocr=ocr)
        if lo:
            last=db.get('tail',key(source,lo))
            assert last and last['end']==lo
        pending=[r['id'] for r in rows if r['end']>hi-read(CONFIG)['context']*1000]
        pieces=[dict(packet=key(source,lo),count=len(chunk['ms']))]
        final=hi==info['end']
        db.piece(source,'main',lo,hi,'NEEDS_NEXT',pieces or [dict(ms=lo)],limit=10000)
        if final:
            db.close_source(source)
        checkpoint=dict(start=lo,end=hi,status='REVIEW' if final else 'NEEDS_MORE_CONTEXT',
                         pending=[] if final else pending,count=len(rows),samples=stop)
        with db.db:
            db.put('tail',key(source,hi),checkpoint)
        checks.append(checkpoint)
        if not lo:
            db.db.close()
            db=Store(path)
    diff=[(x['start'],[k for k in x if x[k]!=y.get(k)]) for x,y in zip(rows,full) if x!=y]
    result=dict(differences=diff,actual=len(rows),expected=len(full),span=span,clips=checks,total=cursor,identical=rows==full,
        crossings=sum((r['end']-1)//span!=r['start']//span for r in rows),
        coverage=sum(c['end']-c['start'] for c in checks),
        integrity=db.db.execute('pragma integrity_check').fetchone()[0],
        pending=db.db.execute("select count(*) from records where kind='pending'").fetchone()[0])
    db.db.close()
    return result


def run():
    folder,info=media.prepare(Path('input_videos/AAJ_TAK_1HR.mp4'))
    f=features(folder,info)
    obs=observations(info)
    full=detect(f,info,ocr=obs)[0]
    tests=[]
    for minutes in (5,10,30):
        end=minutes*60000
        start=time.perf_counter()
        rows,_=detect(prefix(f,end),dict(info,end=end),ocr=obs)
        def settled(seq):
            return {r['id'] for r in seq if r['end']<end-1000*read(CONFIG)['context']}
        tests.append(dict(end=end,wall=time.perf_counter()-start,count=len(rows),coverage=union(timeline(rows,end)),
            differences=sorted(settled(rows)^settled(full)),rows=rows))
    save(ROOT/'checked-prefixes.json',tests)
    for span in (120000,60000,300000):
        start=time.perf_counter()
        report=simulate(f,info,obs,span,full,ROOT/'ordered.sqlite3')
        report['wall']=time.perf_counter()-start
        save(ROOT/f'checked-clips-{span}.json',report)
        print(span,report['identical'],report['crossings'],report['wall'],flush=True)


if __name__=='__main__':
    run()
