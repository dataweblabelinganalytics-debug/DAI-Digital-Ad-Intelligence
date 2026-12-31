from pathlib import Path
import json
import pytest
import numpy as np
from test_logging_api import (User, AREA, META, ROOT, BASE, create_app, worker_once,
                              request, uid, Storage, subprocess, correction, accept)
from digital_content_detection.logging_api.core import Fault
from digital_content_detection.logging_api import matching, provider_v2, local_media, analysis_worker
from digital_content_detection.logging_api.contract_v2 import schema


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setenv('DAI_LOCAL_ASR','0')
    monkeypatch.setenv('DAI_LOCAL_OCR','0')
    home=AREA/uid('offline_test')
    app=create_app(home,analysis=True)
    u=User(app)
    file=home/'synthetic.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=160x90:rate=12:duration=8',
                    '-c:v','libx264','-threads','1',str(file)],check=True)
    rec=u.call('/recordings',META,file=file.read_bytes())
    assert worker_once(home)
    path='/recordings/'+rec['id']
    return u,home,u.call(path),path


def sample(u,home,rec,path,**overrides):
    data=dict(taxonomy_version='v2',position_codes=['BB'],type_codes=[],scope='ITEM',
              media_version=rec['media_version'],start_time='00:00:00',end_time='00:00:06',
              regions=[dict(group='band',x=0,y=.8,w=1,h=.2)])
    a=u.call(path+'/annotations',dict(data,**overrides))
    if a['state']=='SUBMITTED':
        # A deliberate reanalysis needs a new revision. Duplicate saves now return the current mark.
        a=u.call('/annotations/'+a['id'],{'note':'Deliberate replay'},'PATCH',rev=a['revision'])
    sub=u.call('/submissions',request(rec,a))
    assert not sub['simulation'] and sub['mode']=='LOCAL'
    assert worker_once(home)
    job=u.call('/jobs/'+sub['job_ids'][0])
    assert job['state']=='REVIEW_REQUIRED',job
    return job,[u.call('/reviews/'+x) for x in job['review_ids']]


def test_offline_review_repeat_and_cache(local):
    u,home,rec,path=local
    assert not u.call('/session')['simulation'] and not u.call('/products')['items']
    assert not u.call('/brands')['items']
    with pytest.raises(ValueError):
        create_app(home,demo=True)
    product=dict(brand_name='Example',product_name='Pack A',reason='Verified synthetic label')
    item=u.call('/products',product,code=201)
    assert u.call('/products',product,code=200)['id']==item['id']
    assert u.call('/products',dict(product,product_name='Pack B'))['id']!=item['id']
    User(create_app(home,analysis=True),'tagger').call('/products',product,code=403)
    job,rows=sample(*local)
    assert not job['cache_hit'] and not job['simulation']
    assert job['external_status']=='DISABLED' and '_provider' not in job and '_request_digest' not in job
    review=next(r for r in rows if r['proposal']['placement']=='BB')
    assert review['origin']=='LOCAL' and review['match']['state']=='UNKNOWN'
    ev=u.call('/evidence/'+review['proposal']['evidence_ids'][0])
    assert not ev['simulation'] and ev['transcript'] is None
    accept(u,review,code=422)
    fixed=dict(correction(review),role='COMMERCIAL',product_name=item['name'],brand_name='Example',product_id=item['id'])
    def edit(r):
        # Frame tokens belong to the airing, even for identical source bytes.
        send=dict(fixed,evidence_ids=r['proposal']['evidence_ids'],
                  start_ref=r['proposal']['start_ref'],end_ref=r['proposal']['end_ref'])
        return u.call('/reviews/'+r['id']+'/decision',dict(action='EDIT',reason='Checked pack A',
            proposal_ids=[r['proposal']['id']],items=[send]),rev=1)
    first=edit(review)
    assert not first['simulation']
    u=User(create_app(home,analysis=True))
    again,reviews=sample(u,home,rec,path)
    assert again['cache_hit']
    repeat=next(r for r in reviews if r['proposal']['placement']=='BB')
    assert repeat['match']['state']=='VERIFIED_REPEAT_CANDIDATE'
    assert repeat['previous_decision']['occurrence_ids']==first['occurrence_ids']
    wrong=dict(fixed,placement='LB',evidence_ids=repeat['proposal']['evidence_ids'])
    u.call('/reviews/'+repeat['id']+'/decision',dict(action='EDIT',reason='Conflicting rerun',
            proposal_ids=[repeat['proposal']['id']],items=[wrong]),rev=1,code=409)
    assert edit(repeat)['occurrence_ids']==first['occurrence_ids']
    assert len(u.call(path+'/occurrences')['items'])==1
    second=u.call('/recordings',dict(META,distinct_airing=True),file=(home/'synthetic.mp4').read_bytes())
    assert worker_once(home)
    other='/recordings/'+second['id']
    _,reviews=sample(u,home,second,other)
    r=next(r for r in reviews if r['proposal']['placement']=='BB')
    assert r['match']['state']=='VERIFIED_REPEAT_CANDIDATE'
    assert r['proposal']['product_id']==item['id']
    assert r['proposal']['start_ref']!=review['proposal']['start_ref']
    assert edit(r)['occurrence_ids']!=first['occurrence_ids']
    assert u.call(other+'/occurrences')['items'][0]['product_id']==item['id']
    assert not u.call(path+'/occurrences')['items'][0]['simulation']


def test_incomplete_local_job_and_stale_while_processing(local,monkeypatch):
    u,home,rec,path=local
    def save(start,end,partial):
        return u.call(path+'/annotations',dict(taxonomy_version='v2',media_version=rec['media_version'],
          scope='ITEM',type_codes=[],position_codes=['FS'],start_time=start,end_time=end,incomplete=partial))
    a=save('00:00:00','00:00:03',True)
    s=u.call('/submissions',request(rec,a))
    assert worker_once(home)
    assert u.call('/jobs/'+s['job_ids'][0])['stage']=='NEEDS_NEXT'
    assert not u.call('/reviews')['items']
    u=User(create_app(home,analysis=True))
    b=save('00:00:03','00:00:07',False)
    sub=u.call('/submissions',request(rec,a,b))
    jid=sub['job_ids'][0]
    db=Storage(home/'demo.sqlite3')
    old=db.find('job',jid)
    old['state']='RUNNING'
    db.put('job',old)
    db.db.close()
    def concurrent(*args):
        u.call('/annotations/'+b['id'],dict(note='corrected'),'PATCH',rev=1)
        return [],False,[]
    monkeypatch.setattr(analysis_worker,'inspect',concurrent)
    assert worker_once(home)
    assert u.call('/jobs/'+jid)['state']=='SUPERSEDED'
    assert not u.call(path+'/occurrences')['items']


def test_multilingual_and_silent_region():
    rng=np.random.default_rng(12)
    movie=rng.integers(0,255,(8,72,128,3),dtype=np.uint8)
    words=[dict(lo=100,hi=800,text='आज offer 99 नहीं',language='hi')]
    packet=dict(info=dict(words=words,times=list(range(0,2000,250)),
         ocr={0:[dict(text='Pack A 99',x=.82,y=.1)]}),images=movie,pcm=np.ones(16000,dtype=np.float32))
    sig,e=matching.fingerprint(packet,0,2000,'MAIN','FS',[],4000)
    assert e['transcript']==words[0]['text']==e['mixed'] and e['roman_hindi'].startswith('Aaj offer 99')
    assert e['words'][0]['start_time']=='00:00:04'
    assert matching.compare(sig,dict(sig,ocr='pack b 109'))['state']=='VARIANT_REVIEW'
    assert matching.compare(sig,dict(sig,length=1200))['state']=='DURATION_REVIEW'
    band,ev=matching.fingerprint(packet,0,2000,'OVERLAY','BUG',[],0)
    assert ev['transcript'] is None and band['audio']==[] and band['ocr']=='pack a 99'
    movie[:,30:,20:60]=0
    band2,_=matching.fingerprint(packet,0,2000,'OVERLAY','BUG',[],0)
    assert matching.compare(band,band2)['state']=='VERIFIED_REPEAT_CANDIDATE'


@pytest.mark.parametrize('provider',['openai','gemini'])
def test_provider_contract_offline(provider):
    result=json.loads((ROOT/'contracts/v2/examples/worker.json').read_text())
    evidence=[dict(id='ev_0'+str(i),_lo=495000,_hi=515000) for i in range(1,4)]
    def check(reply,basis='RECORDING'):
        raw=json.dumps(reply)
        fixture=dict(output=[dict(content=[dict(text=raw)])]) if provider=='openai' else dict(candidates=[dict(content=dict(parts=[dict(text=raw)]))])
        return provider_v2.replay(495000,515000,evidence,fixture,basis,dict(DAI_PROVIDER=provider))
    r=check(result)
    assert r['spent_usd']==0 and r['simulation'] and r['result']['requires_review']
    assert r['result']['items'][1]['sentiment']=='NEUTRAL'
    for invalid in [dict(duration=20.0),dict(evidence_ids=['unrelated']),dict(end_time='00:12:00'),
                    dict(sentiment='NEUTRAL'),dict(surface_code='JERSEY'),dict(ad_category='fake')]:
        with pytest.raises(Fault):
            check(dict(result,items=[dict(result['items'][0],**invalid)]))
    local=dict(result,time_basis='CLIP',items=[dict(result['items'][0],start_time='00:00:00',end_time='00:00:20')])
    assert check(local,'CLIP')['result']['items'][0]['start_time']=='00:08:15'
    with pytest.raises(Fault):
        check(local)


def test_analysis_contract_and_no_mock_mixing():
    home=AREA/uid('offline_contract')
    demo=create_app(home,demo=True)
    with pytest.raises(ValueError):
        create_app(home,analysis=True)
    real=create_app(AREA/uid('offline_contract'),analysis=True)
    assert schema(real)==schema(demo)
    assert 'post' in schema(real)['paths']['/products']
    assert not real.test_client().get(BASE).json['simulation']


def test_simultaneous_silent_graphics_and_consecutive_spots():
    # Independent scene motion, two non-overlapping spots, an L-band and corner graphic.
    frames=np.random.default_rng(7).integers(0,255,(32,72,128,3),dtype=np.uint8)
    frames[4:20,:,0:20]=frames[4,:,0:20]
    frames[4:20,60:,:]=frames[4,60:,:]
    frames[8:24,:12,102:]=frames[8,:12,102:]
    packet=dict(images=frames,info=dict(times=list(range(0,8000,250)),end=8000),
        hits=[dict(start=a,end=b,category='full',placement='main',reason=[],confidence='PROBABLE_AD')
              for a,b in [(0,4000),(4000,8000)]])
    broad=dict(scope='CB',type_codes=[],position_codes=[],_lo=0,_hi=8000)
    band=dict(scope='ITEM',type_codes=[],position_codes=['BB'],_lo=1000,_hi=5000)
    found=analysis_worker.candidates([broad,band],packet,0)
    assert [(l,h,p) for l,h,p,*_ in found]==[(0,4000,'FS'),(4000,8000,'FS'),(1000,5000,'LB'),(2000,6000,'BUG')]
    assert found[2][4]==band and found[3][4]==broad
    assert not list(analysis_worker.stationary_overlays(dict(packet,images=np.zeros_like(frames))))
