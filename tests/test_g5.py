import json
import pytest
from digital_content_detection.dai.store import Store
from digital_content_detection.dai.signals import scan


def test_catalog_guard(tmp_path):
    db=Store(tmp_path/'db')
    ad=dict(brand='B',product='P',role='commercial',verified=True)
    db.piece('v','main',0,100,'COMPLETE',['a'],human=True,labels=ad)
    db.piece('v','main',0,100,'COMPLETE',['b'],labels=dict(ad,product='ghost'))
    assert db.db.execute('SELECT product FROM products').fetchall()==[('p',)]


def test_bad_index(tmp_path):
    (tmp_path/'signals-v3-1000.json').write_text('{"step":1000,"samples":[]}')
    with pytest.raises(FileNotFoundError):
        scan(tmp_path/'missing.mp4',tmp_path)


def test_identity(tmp_path):
    db=Store(tmp_path/'items')
    sig=dict(frames='a',audio='b',claims='c',language='English',offer='d',pack='e')
    ad=dict(advertiser='A',brand='B',product='X',role='commercial',verified=True)
    first=db.piece('a','main',0,100,'COMPLETE',['frame'],labels=ad,human=True,signature=sig)
    second=db.piece('b','top',100,200,'COMPLETE',['new'],signature=sig)
    assert first['creative_id']==second['creative_id'] and second['advertiser']=='A'
    for i,change in enumerate([dict(pack='another'),dict(language='hi'),dict(claims='new')]):
        row=db.piece(str(i),'main',0,100,'COMPLETE',['new'],labels=ad,human=True,signature=dict(sig,**change))
        assert row['product_id']==first['product_id'] and row['creative_id']!=first['creative_id']

from digital_content_detection.dai.g5 import ingest_clip
from digital_content_detection.dai.provider import simulate
from digital_content_detection.dai.detect import placements


def test_clip_delivery(tmp_path):
    path=tmp_path/'db'
    db=Store(path)
    assert ingest_clip(db,'v',0,120,[{'ms':0}])
    db.db.close()
    db=Store(path)
    assert not ingest_clip(db,'v',0,120,[{'ms':0}])
    for start in [240,60]:
        with pytest.raises(ValueError):
            ingest_clip(db,'v',start,start+120,[])
    assert ingest_clip(db,'v',120,240,[])
    assert db.get('cursor','v')['end']==240


def test_interrupted_write(tmp_path,monkeypatch):
    db=Store(tmp_path/'db')
    put=db.put
    def interrupt(k,*a):
        if k=='cursor':
            raise RuntimeError('interrupted')
        put(k,*a)
    monkeypatch.setattr(db,'put',interrupt)
    with pytest.raises(RuntimeError):
        ingest_clip(db,'v',0,10,[])
    assert db.db.execute('select count(*) from records').fetchone()[0]==0
    monkeypatch.setattr(db,'put',put)
    assert ingest_clip(db,'v',0,10,[])


def test_timeout(tmp_path):
    db=Store(tmp_path/'db')
    p=dict(file='x',track='main',start=0,end=10,context={},lines={},times={'a':[0]},frames={'a':'fake'})
    env=dict(AI_PROVIDER='gemini',GEMINI_MODEL='demo',GEMINI_API_KEY='fake',PROCESSING_MODE='mock',
        AI_ENABLED='true',ALLOW_EXTERNAL_UPLOAD='true',ALLOW_PAID_USAGE='true',AI_BUDGET_USD='1')
    def timeout(body):
        raise TimeoutError()
    for i in range(3):
        with pytest.raises(ValueError if i<2 else PermissionError):
            simulate(db,p,env,dict(provider='gemini',types=['frames','times'],file='x',nonce=str(i),cap=1),.1,timeout)
    assert db.db.execute("select count(*) from records where kind='attempt'").fetchone()[0]==2


def test_ocr_empty():
    assert placements([dict(ms=0,ocr=[])],1000,[dict(pattern='thing')],1000)==[]


def test_rollback_db(tmp_path):
    db=Store(tmp_path/'db')
    db.db.execute("CREATE TRIGGER fail BEFORE INSERT ON occurrences BEGIN SELECT RAISE(ABORT,'injected'); END")
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        db.piece('v','main',0,5,'COMPLETE',['ref'],labels=dict(role='commercial',brand='x',product='y',verified=True))
    assert not db.db.execute('select * from products').fetchall()
    assert db.db.execute('pragma integrity_check').fetchone()==('ok',)


def test_no_empty_demux(tmp_path):
    from digital_content_detection.dai.local import fingerprints
    fingerprints(tmp_path/'nonexistent',[],0)


def test_virtual_resume(tmp_path):
    from digital_content_detection.dai.g5 import continuous
    from digital_content_detection.dai.detect import detect
    d=dict(end=201,sha='x',samples=[],shots=[[120,35]],levels=[[40,-30]],gaps=[])
    cfg=dict(catalog=[],step_ms=1000)
    db=Store(tmp_path/'clips')
    full=detect(d,dict(candidates=[]),201,[],1000)
    for _ in range(2):
        report=continuous(d,cfg,100,db,full)
        assert report['restored_shots']==1 and report['coverage']==201 and report['main_equal']
        assert report['clips'][-1]['pending'][0]['decision']=='REVIEW'

def test_cache_evidence(tmp_path,monkeypatch):
    from digital_content_detection.dai import g5
    monkeypatch.setattr(g5,'ROOT',tmp_path)
    monkeypatch.setattr(g5,'fingerprints',lambda path,rows,origin:rows[0].update(fingerprint='fp'))
    monkeypatch.setattr(g5,'package',lambda *a:dict(file='test',track='main',start=0,end=1000,frames={}))
    d=dict(end=1000,sha='test',origin=0,samples=[dict(ms=0,ocr=[dict(x=300,y=160,text='Example')])],
           shots=[],levels=[],gaps=[],marks=[dict(end=1000,seconds=1,cpu=1,frames=25)])
    for tag in ('fresh','cached'):
        result,metrics=g5.evaluate(d,dict(step_ms=1000,catalog=[dict(pattern='Example')]),1000,tag,
                                    [dict(seconds=1,cpu=1,peak=100)],[])
        assert result['placements'][0]['fingerprint']=='fp'
    assert metrics['ocr_peak']==0

def test_shard_recovery(tmp_path,monkeypatch):
    from digital_content_detection.dai import g5scan as g
    from PIL import Image
    monkeypatch.setattr(g,'ROOT',tmp_path)
    shard=tmp_path/'frames'/'000'
    shard.mkdir(parents=True)
    image=shard/'000000000.jpg'
    Image.new('RGB',(4,4)).save(image)
    g.seal(shard,'a',0,1000)
    assert g.valid(shard,'a',0,1000)
    assert not g.valid(shard,'b',0,1000)
    side=shard/'000000000.jpg.json'
    side.write_text('[')
    with pytest.raises(ValueError):
        g.seal(shard,'a',0,1000,True)
    side.write_text('[]')
    g.seal(shard,'a',0,1000,True)
    assert g.valid(shard,'a',0,1000,True)
    side.write_text('[1]')
    assert not g.valid(shard,'a',0,1000,True)
    image.write_bytes(b'bad')
    assert not g.valid(shard,'a',0,1000)


def test_one_to_one():
    from digital_content_detection.dai.g5report import score
    r=dict(start=0,end=2000,category='overlay',brand='b',product='p')
    result=score([r],[dict(r,start=1000),r])
    assert (result['tp'],result['fp'],result['fn'])==(1,1,0)
    assert result['matches'][0]['iou']==1

def test_review_revision_and_variants(tmp_path):
    path=tmp_path/'variants.db'
    db=Store(path)
    sig=dict(frames='frames',audio='song',claims='one',language='hi',offer='offer',pack='box')
    labels=dict(role='commercial',brand='B',product='P',verified=True)
    a=db.piece('s','main',0,100,'COMPLETE',['x'],labels=labels,human=True,signature=sig)
    b=db.piece('s','main',100,150,'COMPLETE',['x'],labels=labels,human=True,signature=sig)
    assert a['product_id']==b['product_id'] and a['creative_id']!=b['creative_id']
    db.piece('s','main',100,150,'COMPLETE',['y'],labels=dict(labels,product='Q'),human=True,signature=sig)
    db.db.close()
    db=Store(path)
    assert db.db.execute("select count(*) from records where kind='revision'").fetchone()[0]==1
    assert db.piece('s','main',150,200,'COMPLETE',['y'],signature=sig)['product']=='Q'
    assert db.piece('s','main',200,300,'COMPLETE',['x'],signature=sig)['product']=='P'


def test_multiple_brand_candidates_are_unverified():
    samples=[dict(ms=0,ocr=[dict(text='B1 B2',x=200,y=200)])]
    rows=placements(samples,1000,[dict(pattern=b,brand=b) for b in ('B1','B2')],1000)
    assert len(rows)==2 and all(r['decision']=='REVIEW' and not r['product'] for r in rows)
