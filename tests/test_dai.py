import json
import socket
import pytest
from digital_content_detection.dai.store import Store
from digital_content_detection.dai.language import render
from digital_content_detection.dai.detect import placements,detect
from digital_content_detection.dai.provider import simulate,validate

AD=dict(role='commercial',brand='Goldiee',product='Garam Masala',verified=True)
NEWS=dict(role='editorial')
SIG=dict(frames='full sequence',audio='wave',claims='a',language='hi',offer='b',pack='c')


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args,**kwargs):
        pytest.fail('unexpected network')
    monkeypatch.setattr(socket.socket,'connect',deny)
    monkeypatch.setattr(socket,'getaddrinfo',deny)


@pytest.fixture
def db(tmp_path):
    return Store(tmp_path/'local.db')


def test_three_layers(db):
    for track,start,end,labels in [('main',0,60000,NEWS),('L-band',10000,25000,AD),
        ('top',15000,30000,dict(role='sponsor',brand='Tata Motors'))]:
        db.piece('v',track,start,end,'COMPLETE',['ref'],labels=labels,human=True)
    r=db.rows('v')
    assert [x['product_id'] for x in r.pop('rows')]==[None,'P001',None]
    assert r==dict(main_ms=60000,ad_ms=30000,unique_ad_ms=20000,total_ms=90000)


def test_restart(tmp_path):
    path=tmp_path/'join.db'
    db=Store(path)
    db.piece('v','main',115000,120000,'NEEDS_NEXT',['a'])
    assert not db.rows('v')['rows']
    db.db.close()
    db=Store(path)
    for _ in range(2):
        db.piece('v','main',120000,130000,'COMPLETE',['b'],labels=AD,human=True,signature=SIG)
    assert db.rows('v')['total_ms']==15000
    repeat=db.piece('v2','main',0,15000,'COMPLETE',['c'],signature=SIG)
    assert repeat['product_id']=='P001' and repeat['start']==0
    with pytest.raises(ValueError):
        db.piece('v2','main',15000,30000,'COMPLETE',['d'],signature=dict(SIG,offer='different'))
    assert db.piece('v2','main',15000,30000,'COMPLETE',['d'],labels=dict(AD,product='Other'))['product_id']=='P002'


def test_gap_and_eof(db):
    db.piece('a','main',0,20,'NEEDS_NEXT',['a'])
    db.piece('b','main',20,30,'COMPLETE',['b'],labels=AD)
    assert db.rows('b')['total_ms']==10
    assert db.piece('a','main',21,30,'COMPLETE',['c'],labels=AD)['decision']=='REVIEW'
    db.piece('a','main',30,40,'COMPLETE',['d'],labels=AD)
    db.piece('a','main',40,50,'NEEDS_NEXT',['e'])
    db.close_source('a')
    assert db.rows('a')['total_ms']==10


def test_partition(db):
    parts=[dict(source='v',track='main',start=i,end=i+1000,evidence=[i]) for i in range(0,5000,1000)]
    db.reconcile('v','main',parts,[dict(start=0,end=5000,labels=AD)],'MERGE')
    assert len(db.rows('v')['rows'])==1
    split=[dict(start=5000,end=7000,labels=AD),dict(start=7000,end=9000,labels=dict(AD,product='Next'))]
    db.reconcile('v','main',[dict(parts[0],start=5000,end=9000,anchors=[7000])],split,'SPLIT')
    assert len(db.rows('v')['rows'])==3


def test_roman():
    assert render('आज दिल्ली में बारिश हुई')['rendering']=='Aaj Dilli mein baarish hui'
    assert render('Aaj ₹55 market')['rendering']=='Aaj ₹55 market'


def test_l_and_top():
    s=dict(ms=0,ocr=[dict(text='Acme',x=x,y=y) for x,y in [(10,200),(200,400),(300,12)]])
    assert sorted(x['track'] for x in placements([s],1000,[dict(pattern='Acme')],1000))==['L-band','top']


P=dict(file='hash',track='main',start=0,end=100,times={'f0':[0]},frames={'f0':'abc'},lines={},context={})
ITEM=dict(track='main',placement='full',language='hi',role='editorial',original=None,rendering=None,
          title=None,sub_story=None,brand=None,product=None,reason='test',commercial=0,promo=0,
          uncertainty=.5,start=0,end=100,evidence=['f0'])
GOOD=dict(decision='COMPLETE',reason='fixture',items=[ITEM])


@pytest.mark.parametrize('patch',[dict(end=99),dict(evidence=['invented']),dict(commercial=True),
    dict(rendering='है'),dict(original='fake'),dict(product='x'),dict(evidence=[]),dict(uncertainty=2)])
def test_invalid(patch):
    with pytest.raises(ValueError):
        validate(json.dumps(dict(GOOD,items=[dict(ITEM,**patch)])),P)


@pytest.mark.parametrize('name',['openai','gemini'])
def test_mock(name,db):
    env={'AI_PROVIDER':name,'PROCESSING_MODE':'offline','AI_ENABLED':'true','ALLOW_EXTERNAL_UPLOAD':'true',
         'ALLOW_PAID_USAGE':'true','AI_BUDGET_USD':'1',name.upper()+'_MODEL':'fixture',name.upper()+'_API_KEY':'secret-123'}
    grant=dict(provider=name,types=['frames','times'],file='hash',nonce='single',cap=.5)
    calls=[]
    def fixture(body):
        calls.append(body)
        if name=='openai':
            return dict(output=[dict(content=[dict(text=json.dumps(GOOD))])])
        return dict(candidates=[dict(content=dict(parts=[dict(text=json.dumps(GOOD))]))])
    with pytest.raises(PermissionError):
        simulate(db,P,env,grant,.2,fixture)
    assert not calls
    env['PROCESSING_MODE']='mock'
    with pytest.raises(PermissionError):
        simulate(db,P,env,grant,.6,fixture)
    for _ in range(2):
        assert simulate(db,P,env,grant,.2,fixture)==GOOD
    assert len(calls)==1
    assert 'secret-123' not in str(db.db.execute('SELECT * FROM records').fetchall())

def test_neon(db):
    from digital_content_detection.dai.provider import mock_neon
    db.piece('v','main',0,100,'COMPLETE',['local'],labels=NEWS)
    calls=[]
    env=dict(PROCESSING_MODE='offline',ALLOW_NEON_SYNC='true')
    grant=dict(target='mock-neon',nonce='a')
    with pytest.raises(PermissionError):
        mock_neon(db,env,grant,lambda *args: calls.append(args))
    assert not calls
    env['PROCESSING_MODE']='mock'
    for nonce in ('a','b'):
        mock_neon(db,env,dict(grant,nonce=nonce),lambda *args:calls.append(args) or True)
    assert len(calls)==1


def test_retry(db):
    env=dict(AI_PROVIDER='openai',OPENAI_MODEL='test',OPENAI_API_KEY='fake-key',AI_ENABLED='true',
        PROCESSING_MODE='mock',ALLOW_EXTERNAL_UPLOAD='true',ALLOW_PAID_USAGE='true',AI_BUDGET_USD='.3')
    grant=dict(provider='openai',types=['frames','times'],file='hash',nonce='abc',cap=.4)
    def fixture(body):
        with pytest.raises(PermissionError):
            simulate(db,P,env,dict(grant,nonce='second'),.05,fixture)
        return dict(output=[dict(content=[dict(text='{broken')])])
    with pytest.raises(ValueError):
        simulate(db,P,env,grant,.2,fixture)
    with pytest.raises(PermissionError):
        simulate(db,P,env,dict(grant,nonce='third'),.2,fixture)


@pytest.mark.parametrize('patch',[dict(rendering='invented'),dict(placement='L-band'),dict(title='北京')])
def test_evidence(patch):
    with pytest.raises(ValueError):
        validate(json.dumps(dict(GOOD,items=[dict(ITEM,**patch)])),P)


def test_cuts_only():
    d=dict(samples=[],shots=[[t,45] for t in range(1000,6000,1000)],levels=[],gaps=[])
    assert len(detect(d,dict(candidates=[]),6000,[],1000)['main'])==1
    text=dict(candidates=[dict(timestamp_ms=3000,accepted=True,is_endpoint=False)])
    assert len(detect(dict(d,shots=[]),text,6000,[],1000)['main'])==2

def test_half_second_vfr_and_silent(tmp_path,monkeypatch):
    import av
    from fractions import Fraction
    from digital_content_detection.dai.signals import scan
    import numpy as np
    monkeypatch.setattr('digital_content_detection.dai.signals.shutil.which',lambda name:None)
    path=tmp_path/'sample.mp4'
    with av.open(str(path),'w') as container:
        stream=container.add_stream('mpeg4',rate=25)
        stream.width=96
        stream.height=54
        for i in range(51):
            if i==6:
                continue
            frame=av.VideoFrame.from_ndarray(np.zeros((54,96,3),dtype='uint8'),format='rgb24')
            frame.pts=i
            frame.time_base=Fraction(1,25)
            container.mux(stream.encode(frame))
        container.mux(stream.encode())
    d=scan(path,tmp_path/'local',500)
    assert [r['ms'] for r in d['samples']]==[0,520,1000,1520,2000]
    assert not d['levels'] and d['ocr']=='unavailable'
    bad=tmp_path/'broken.mp4'
    bad.write_bytes(b'bad data')
    with pytest.raises(av.error.InvalidDataError):
        scan(bad,tmp_path/'bad')


def test_ocr_continuity_independent_of_sample_rate():
    rows=[dict(ms=t,ocr=[dict(text='Acme',x=220,y=200)]) for t in (9000,12000)]
    assert len(placements(rows,15000,[dict(pattern='Acme')],500))==1
