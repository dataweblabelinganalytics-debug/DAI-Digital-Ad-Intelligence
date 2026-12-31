from pathlib import Path
import numpy as np
import pytest
from digital_content_detection.dai import g61 as engine, g61features as feat, g61clips as clips
from digital_content_detection.dai.g61run import persist,Store,timeline,groups
from digital_content_detection.dai.g61eval import evaluate


def example(n=120):
    ms=np.arange(n)*250
    audio=np.zeros((n,16))
    audio[:,0]=1
    audio[:,1:3]=-30
    f=dict(ms=ms,grid=np.ones((n,12,12,3))*90,motion=np.ones(n)*10,audio=audio)
    for name,v in dict(density=.08,saturation=45,contrast=60,black=0,color=.1).items():
        f[name]=np.ones(n)*v
    for i in range(16,n,36):
        audio[i-2:i,1:3]=-66
        audio[i-2:i,4]=1
        f['motion'][i]=80
    return f,dict(source='demo',path='local',end=n*250,cache='demo')


def test_gap_has_no_spectrum():
    f,info=example()
    f['audio'][16:52]=0
    rows,reject=engine.detect(f,info)
    assert all('stable spectrum' not in r['reason'] for r in rows+reject if r['start']==4000)


def test_no_uninitialized_prefix(tmp_path,monkeypatch):
    f,info=example()
    monkeypatch.setattr(np,'empty_like',lambda a,*args,**kwargs:np.zeros(a.shape,dtype=a.dtype))
    def check(data,recording,**kw):
        assert np.array_equal(data['ms'],f['ms'][f['ms']<recording['end']])
        return [],[]
    monkeypatch.setattr(clips,'detect',check)
    assert clips.simulate(f,info,{},10000,[],tmp_path/'db')['identical']


def test_invalid_feature_checksum(tmp_path):
    (tmp_path/'rgb.bin').write_bytes(bytes(72*128*3))
    info=dict(times=[0],audio=[],cache='sample',end=200)
    feat.features(tmp_path,info)
    next(tmp_path.glob('*.check')).write_text('{')
    assert feat.features(tmp_path,info)['ms'][0]==0

@pytest.mark.parametrize('catalog',[None,[],[dict(pattern='irrelevant',brand='Unrelated')]])
@pytest.mark.parametrize('obs',[None,{}, {5000:[dict(x=100,y=200,text='Noisy OCR')]}])
def test_unknown_catalog_and_ocr(catalog,obs):
    f,info=example()
    rows,_=engine.detect(f,info,mode='G',catalog=catalog,ocr=obs)
    ad=next(r for r in rows if r['start']==4000)
    assert ad['brand']==ad['product']=='UNKNOWN'
    assert ad['product_id'] is None and ad['review']=='NEEDS_REVIEW'
    assert ad['id']==next(r for r in engine.detect(f,info)[0] if r['start']==4000)['id']


def test_consecutive_multishot():
    f,info=example()
    f['motion'][26:42:5]=80
    rows,_=engine.detect(f,info)
    assert [(r['start'],r['end']) for r in rows if r['start'] in (4000,13000)]==[(4000,13000),(13000,22000)]
    assert len(groups(rows))==1


def test_breaking_news():
    f,info=example()
    f['motion'][:]=80
    f['density'][:]=.2
    f['saturation'][:]=100
    assert engine.detect(f,info)[0]==[]


def test_silent_visual():
    f,info=example()
    f['audio'][:]=0
    f['black'][25]=.85
    assert engine.detect(f,info,'C')[0]==[]
    rows,_=engine.detect(f,info)
    assert rows and all(r['audio'] is None for r in rows)


def test_card_and_promo():
    assert engine.classify(3.25,70,1,.07,True)=='sponsor'
    assert engine.classify(6,95,19,.1,False)=='promo'


def test_panel_coexists():
    f,info=example()
    f['density'][:]=.16
    g=f['grid']
    g[16:52,:,:2]=180
    g[16:52,-2:]=180
    g[::2,2:9,3:9]=130
    rows,_=engine.detect(f,info)
    assert any(r['placement']=='L-band' for r in rows)
    assert timeline(rows,info['end'])[0]['start']==0


def test_audio_media_offset(tmp_path):
    x=np.ones(2000,dtype='float32')*.1
    x.tofile(tmp_path/'pcm.bin')
    result=feat.audio_features(tmp_path,dict(origin=120,audio=[(370,2000)]),3)
    assert list(result[:,0])==[0,1,0]
    assert result[1,1]==pytest.approx(-20)


def test_actual_clock():
    from digital_content_detection.dai.g61media import clock
    from fractions import Fraction
    class Frame:
        pts=90000*3600+10800
        time_base=Fraction(1,90000)
    assert clock(Frame(),120)==3600000


def test_matching():
    ref=[dict(start=0,end=100,category='full',split='development'),
         dict(start=100,end=200,category='sponsor',split='holdout'),
         dict(start=200,end=300,category='unknown',split='development')]
    p=[dict(r,id=str(i)) for i,r in enumerate(ref)]
    p.append(dict(p[0],id='extra',end=50))
    p.append(dict(p[0],id='outside',start=220,end=260))
    s=evaluate(ref,p,'development')
    assert (s['tp'],s['fp'],s['fn'])==(1,1,0)
    assert s['matches'][0]['id']=='0'
    assert evaluate(ref,p,'holdout')['reviewed_ms']==100
    assert evaluate(ref,[p[3]],threshold=.5)['tp']==1
    assert evaluate(ref,[p[3]],threshold=.7)['tp']==0
    assert evaluate(ref,[dict(p[0],category='promo')],kind='strict')['tp']==0


def test_persistence_and_rollback(tmp_path):
    f,info=example()
    rows,_=engine.detect(f,info)
    db=Store(tmp_path/'db')
    db.db.execute("CREATE TRIGGER fail BEFORE INSERT ON records WHEN NEW.kind='unknown' BEGIN SELECT RAISE(ABORT,'interrupt'); END")
    import sqlite3
    with pytest.raises(sqlite3.IntegrityError):
        persist(db,info,rows)
    assert db.db.execute('select count(*) from records').fetchone()==(0,)
    db.db.execute('DROP TRIGGER fail')
    persist(db,info,rows)
    db.db.close()
    db=Store(tmp_path/'db')
    persist(db,info,rows)
    assert db.db.execute("select count(*) from records where kind='candidate'").fetchone()[0]==len(rows)
    assert db.db.execute('select count(*) from products').fetchone()==(0,)


def test_clip_restart(tmp_path):
    f,info=example()
    rows,_=engine.detect(f,info)
    for _ in range(2):
        result=clips.simulate(f,info,{},7100,rows,tmp_path/'db')
        assert result['identical'] and result['pending']==0 and result['crossings']>0
        assert result['clips'][0]['status']=='NEEDS_MORE_CONTEXT'


def test_source_invalidation(tmp_path,monkeypatch):
    from digital_content_detection.dai import g61media as m
    monkeypatch.setattr(m,'ROOT',tmp_path)
    def fake(path,folder):
        for n in ('rgb.bin','pcm.bin'):
            (folder/n).write_bytes(b'cache')
        return dict(end=10,frames=1)
    monkeypatch.setattr(m,'extract',fake)
    path=tmp_path/'video'
    path.write_bytes(b'v1')
    folder,first=m.prepare(path)
    assert m.prepare(path)[1]['hit']
    (folder/'rgb.bin').write_bytes(b'bad')
    assert not m.prepare(path)[1]['hit']
    path.write_bytes(b'v2')
    assert m.prepare(path)[0]!=folder

def test_broken_optional_ocr(tmp_path,monkeypatch):
    from digital_content_detection.dai import g61run as runner
    from digital_content_detection.dai.g61media import sha256_file,save
    monkeypatch.setattr(runner,'G5',tmp_path)
    for name in ['000','001','002']:
        (tmp_path/'frames'/name).mkdir(parents=True)
    (tmp_path/'frames/000/ocr.done').write_text('{')
    save(tmp_path/'frames/001/ocr.done',dict(source='x'))
    good=tmp_path/'frames/002/000001000.jpg.json'
    broken=tmp_path/'frames/002/000002000.jpg.json'
    good.write_text('[]')
    broken.write_text('{')
    save(tmp_path/'frames/002/ocr.done',dict(source='x',files={p.name:sha256_file(p) for p in (good,broken)}))
    assert runner.observations(dict(source='x'))=={1000:[]}
    assert runner.observations(dict(source='other'))=={}
