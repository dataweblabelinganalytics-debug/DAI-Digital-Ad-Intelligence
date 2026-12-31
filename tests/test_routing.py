"""Native acceptance tests using actual upload, segmentation, storage and QC services."""
import base64
from pathlib import Path
import io
import json
import sqlite3
import subprocess
import wave

import numpy as np
from PIL import Image
import pytest
from test_logging_api import User,request,worker_once,create_app,AREA,META,uid,Storage
from test_platform_qc import decision
from test_phase3 import confirm
from test_qc_downloads import download,rows
from digital_content_detection.logging_api import routing, matching
from digital_content_detection.logging_api.core import clock, migrate
from digital_content_detection.logging_api.bundle import copy_profile

BAND=[dict(group='same',x=0,y=0,w=.125,h=.75),dict(group='same',x=0,y=.75,w=1,h=.25)]


@pytest.fixture(scope='module')
def movie():
    """Synthetic grayscale stripes, a silent overlay and independent non-musical test tones."""
    folder=AREA/uid('routing_video')
    folder.mkdir()
    clip=folder/'source.mkv'
    x=np.arange(128)[None,:]
    y=np.arange(128)[:,None]
    def striped(base):
        return (base+32*((x//16+y//16)%2)).astype('uint8')
    a,b,c=striped(32),striped(192),striped(112)
    band=(x<16)|(y>=96)
    audio='aevalsrc=if(lt(mod(t\\,20)\\,19.4)\\,0.25*sin(2*PI*if(between(t\\,620\\,639.99)\\,912\\,440)*t)\\,0):s=16000:d=700'
    proc=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pixel_format','gray',
        '-video_size','128x128','-framerate','4','-i','pipe:0','-f','lavfi','-i',audio,
        '-c:v','libx264','-qp','0','-threads','1','-c:a','pcm_s16le',str(clip)],stdin=subprocess.PIPE)
    with proc.stdin:
        for i in range(700):
            arr=b if 620<=i<640 or 660<=i<680 else a
            if 605<=i<610 or 665<=i<670:
                arr=np.where(band,c,arr)
            proc.stdin.write(arr.tobytes()*4)
    assert proc.wait()==0
    return clip.read_bytes()


def upload(u,home,data,**metadata):
    rec=u.call('/recordings',dict(META,**metadata),file=data)
    assert worker_once(home)
    r=u.call('/recordings/'+rec['id'])
    assert r['state']=='READY',r
    return r


def mark(u,r,lo,hi,place='FS',**extra):
    body=dict(scope='ITEM' if place else 'CB',media_version=r['media_version'],taxonomy_version='v2',
              position_codes=[place] if place else [],type_codes=[],start_time=clock(lo*1000),end_time=clock(hi*1000))
    if place=='LB':
        body['regions']=BAND
    return u.call('/recordings/'+r['id']+'/annotations',dict(body,**extra))


def attempts(home):
    with sqlite3.connect(home/'demo.sqlite3') as conn:
        return [(state,json.loads(payload)) for state,payload in conn.execute(
            'SELECT state,payload FROM provider_attempt ORDER BY rowid')]


class Transport:
    budget_usd=cost_usd=0
    model='mock'
    def __init__(self,home,provider):
        self.home=home
        self.provider=provider
        self.calls=[]
        self.hook=None

    def send(self,wire,**binding):
        # The DB write lock must be released for transport.
        with sqlite3.connect(self.home/'demo.sqlite3',timeout=.1) as c:
            c.execute('BEGIN IMMEDIATE')
        assert str(self.home) not in json.dumps(wire)
        if self.provider=='openai':
            parts=wire['messages'][1]['content']
            frames=[p['image_url']['url'].split(',')[1] for p in parts if p['type']=='image_url']
            audio=[p['input_audio']['data'] for p in parts if p['type']=='input_audio']
        else:
            parts=wire['contents'][0]['parts']
            frames=[p['inlineData']['data'] for p in parts[1:] if p['inlineData']['mimeType']=='image/png']
            audio=[p['inlineData']['data'] for p in parts[1:] if p['inlineData']['mimeType']=='audio/wav']
        data=json.loads(parts[0]['text'])
        decoded=[np.array(Image.open(io.BytesIO(base64.b64decode(f)))) for f in frames]
        self.calls.append((data,decoded,[base64.b64decode(a) for a in audio]))
        item={k:data[k] for k in ('start_time','end_time','duration','placement','track')}
        item.update(role='COMMERCIAL',features=[],brand_name='नमस्ते India',product_name='P-01',
                    evidence_ids=[data['evidence'][0]['id']],surface_code=None,ad_category='PRODUCT_BRAND',
                    sentiment=None,sentiment_target=None,sentiment_evidence=None)
        value=dict(decision='COMPLETE',items=[item],time_basis='RECORDING')
        response=self.wrap(value)
        result=dict(binding,provider=self.provider,response=response,usage=dict(input_tokens=11,output_tokens=7))
        return self.hook(result,value) if self.hook else result

    def wrap(self,value):
        text=json.dumps(value,ensure_ascii=False)
        if self.provider=='openai':
            return dict(choices=[dict(message=dict(content=text))])
        return dict(candidates=[dict(content=dict(parts=[dict(text=text)]))])


def begin(u,home,r,marks,transport=None):
    sub=u.call('/submissions',request(r,*marks))
    jid,=sub['job_ids']
    if transport:
        transport.job_id=jid
    assert worker_once(home,mock=transport)
    job=u.call('/jobs/'+jid)
    assert job['state']=='REVIEW_REQUIRED',job
    return sorted([u.call('/reviews/'+i) for i in job['review_ids']],key=lambda x:x['proposal']['start_time'])


def setup(monkeypatch,provider,data):
    monkeypatch.setenv('DAI_PROVIDER',provider)
    monkeypatch.setenv('DAI_'+provider.upper()+'_MODEL','mock')
    monkeypatch.setenv('DAI_LOCAL_OCR','0')
    monkeypatch.setenv('DAI_LOCAL_ASR','0')
    home=AREA/uid('routing_test')
    assert not home.exists()
    u=User(create_app(home,analysis=True))
    return u,home,upload(u,home,data),Transport(home,provider)


def approve(u,r,product):
    pid=u.call('/products',dict(brand_name='Example',product_name=product,reason='Isolated test only'))['id']
    confirm(u,r,product_id=pid,product_name=product,ad_category='PRODUCT_BRAND')
    return pid


@pytest.mark.parametrize('provider',['openai','gemini'])
def test_mixed(movie,monkeypatch,provider):
    u,home,r,mock=setup(monkeypatch,provider,movie)
    draft=mark(u,r,20,40)
    assert not worker_once(home) and not attempts(home)
    old,=begin(u,home,r,[mark(u,r,580,600)])
    pid=approve(u,old,'Original A')
    # The acceptance recording is independent of the pre-approved source.
    r=upload(u,home,movie,distinct_airing=True)
    marks=[mark(u,r,600,660,None),mark(u,r,605,610,'LB')]
    reviews=begin(u,home,r,marks,mock)
    trace=[(x['proposal']['start_time'],x['proposal']['end_time'],x['proposal']['placement'],
            x['match']['state'],x['routing']['reason']) for x in reviews]
    print('mixed',home.name,trace)
    assert len(reviews)==4,trace
    a,c,b,repeat=reviews
    assert all(x['proposal']['product_id']==pid for x in (a,repeat)),trace
    assert sum(x['proposal']['duration']=='00:00:20' for x in reviews)==3
    assert c['proposal']['duration']=='00:00:05'
    assert len(attempts(home))==2,trace
    assert worker_once(home,mock=mock) and worker_once(home,mock=mock)
    assert not worker_once(home,mock=mock)
    assert [s for s,_ in attempts(home)]==['SUGGESTED']*2
    assert len(mock.calls)==2
    for data,frames,audio in mock.calls:
        assert len(frames)==3 and data['recording_id']==r['id']
        assert all(not e['transcript'] and not e['ocr_text'] for e in data['evidence'])
        if data['placement']=='LB':
            assert (data['start_time'],data['end_time'])==('00:10:05','00:10:10')
            assert not audio
            assert all(not f[:96,16:].any() and f[96:].min()>90 and f[:,:16].min()>90 for f in frames)
        else:
            assert (data['start_time'],data['end_time'])==('00:10:20','00:10:40')
            assert all(f.min()>160 for f in frames)
            with wave.open(io.BytesIO(audio[0])) as wav:
                assert wav.getnframes()==320000
                pcm=np.frombuffer(wav.readframes(320000),dtype='<i2')
                assert np.argmax(abs(np.fft.rfft(pcm)))==912*20
    initial=download(u,home,[r['id']],'BEFORE_QC')
    assert len(rows(initial,'Proposals'))==4
    assert len([v for v in download(u,home,[r['id']],'BEFORE_QC_CSV') if v['Section']=='Proposals'])==4
    assert not u.call('/recordings/'+r['id']+'/occurrences')['items']
    for x in (a,repeat):
        decision(u,x,'ACCEPT_PROPOSAL','Isolated acceptance')
    assert u.call('/reviews/'+b['id'])['routing']['suggestion']['items'][0]['product_name']=='P-01'
    corrected=approve(u,b,'P-CORRECTED')
    assert corrected!=pid
    decision(u,c,'REJECT','Isolated band decision')
    u=User(create_app(home,analysis=True))
    assert rows(initial,'Proposals')==rows(download(u,home,[r['id']],'BEFORE_QC'),'Proposals')
    final=download(u,home,[r['id']],'AFTER_QC')
    assert final['expressreport'].max_row==4 and len(rows(final,'Rejected'))==1
    assert len(rows(final,'Approved'))==2 and len(rows(final,'Corrected'))==1
    assert sum(final['expressreport'].cell(i,23).value.total_seconds() for i in range(2,5))==60
    csv=download(u,home,[r['id']],'AFTER_QC_CSV')
    assert sum(x['Section'] in ('Approved','Corrected') for x in csv)==3
    assert sum(x['Section']=='Rejected' for x in csv)==1
    metrics=u.call('/analytics?recording_ids='+r['id'])
    assert metrics['totals']['unique_selected_time']==metrics['totals']['summed_ad_time']=='00:01:00'
    assert len({x['id'] for x in metrics['items']})==3
    assert len({x['creative_id'] for x in metrics['items'] if x['product_id']==pid})==1
    assert 'नमस्ते India' in str(attempts(home)) and 'P-01' in str(attempts(home))
    other='gemini' if provider=='openai' else 'openai'
    monkeypatch.setenv('DAI_PROVIDER',other)
    u=User(create_app(home,analysis=True))
    assert u.call('/submissions',request(r,*marks))['job_ids']==[mock.job_id]
    src=u.call('/sources',dict(name='Alternate',code='XX',platform='OTT',language='hi',timezone='Asia/Kolkata'))
    alt=upload(u,home,movie,source_id=src['id'])
    fresh=Transport(home,other)
    known=begin(u,home,alt,[mark(u,alt,620,640)],fresh)
    assert len(known)==1 and known[0]['proposal']['product_id']==corrected
    assert not worker_once(home,mock=fresh) and not fresh.calls and len(attempts(home))==2
    # A whole new break with two approved creatives must not even queue an attempt.
    replay=upload(u,home,movie,source_id=src['id'],distinct_airing=True)
    all_known=begin(u,home,replay,[mark(u,replay,620,660,None)],fresh)
    assert [(x['proposal']['product_id'],x['routing']['reason']) for x in all_known]==[
        (corrected,'KNOWN_CREATIVE'),(pid,'KNOWN_CREATIVE')]
    assert not worker_once(home,mock=fresh) and not fresh.calls and len(attempts(home))==2
    assert u.call('/annotations/'+draft['id'])['state']=='SAVED'
    print('verified',provider,[(s,d['frames'],d['audio'],d['payload_digest'][:16]) for s,d in attempts(home)])

from test_offline_analysis import local
from digital_content_detection.logging_api.core import Fault


def queue_one(local):
    u,home,r,path=local
    mark1=mark(u,r,1,5)
    mock=Transport(home,u.client.application.config['PROVIDER'])
    mock.model=u.client.application.config['MODEL']
    item,=begin(u,home,r,[mark1],mock)
    assert [x[0] for x in attempts(home)]==['QUEUED'], item['routing']
    return item,mock,mark1


def test_invalid_retry_duplicate_and_restore(local):
    u,home,rec,path=local
    item,mock,_=queue_one(local)
    db=Storage(home/'demo.sqlite3')
    aid=attempts(home)[0][1]['id']
    def bad_clock(result,value):
        value['items'][0]['end_time']='01:00:00'
        return dict(result,response=mock.wrap(value))
    for bad in [lambda *_:None,lambda *_:{},bad_clock]:
        mock.hook=bad
        assert worker_once(home,mock=mock)
        assert attempts(home)[0][0]=='INVALID'
        assert not u.call(path+'/occurrences')['items']
        assert 'suggestion' not in u.call('/reviews/'+item['id'])['routing']
        routing.retry_invalid(db,aid,mock)
    mock.hook=None
    assert worker_once(home,mock=mock)
    status,data=attempts(home)[0]
    assert status=='SUGGESTED' and len(data['_previous'])==3
    assert not routing.complete(db,aid,mock,{})
    assert not worker_once(home,mock=mock)
    with pytest.raises(Fault):
        routing.retry_invalid(db,aid,mock)
    with pytest.raises(sqlite3.IntegrityError):
        db.db.execute('UPDATE provider_attempt SET cost_usd=1')
    with pytest.raises(sqlite3.IntegrityError):
        db.db.execute("UPDATE provider_attempt SET review_id='missing'")
    with pytest.raises(sqlite3.IntegrityError):
        db.db.execute('INSERT INTO provider_attempt SELECT * FROM provider_attempt')
    assert not db.db.execute('pragma foreign_key_check').fetchall()
    db.db.close()
    backup,restored=uid('routing_backup'),uid('routing_restored')
    copy_profile('backup',home.name,backup)
    copy_profile('restore',backup,restored)
    restored=AREA/restored
    assert attempts(restored)==attempts(home)
    again=User(create_app(restored,analysis=True))
    assert again.call('/reviews/'+item['id'])['routing']['state']=='SUGGESTED'
    assert not again.call(path+'/occurrences')['items']
    # Rehearse rollback on a private in-memory copy with the old data still present.
    with sqlite3.connect(restored/'demo.sqlite3') as conn, sqlite3.connect(':memory:') as copy:
        conn.backup(copy)
        copy.execute('BEGIN')
        copy.execute('DROP TABLE provider_attempt')
        copy.rollback()
        assert copy.execute('SELECT count(*) FROM provider_attempt').fetchone()==(1,)
        assert copy.execute('pragma integrity_check').fetchone()==('ok',)


@pytest.mark.parametrize('case',['cancel','revision','revoke','approval','budget','switch','timeout','wrong_id','stale','duplicate'])
def test_fences(local,case):
    u,home,r,path=local
    item,mock,selected=queue_one(local)
    db=Storage(home/'demo.sqlite3')
    if case=='cancel':
        u.call('/annotations/'+selected['id'],{},'DELETE',rev=1)
    if case=='revision':
        u.call('/annotations/'+selected['id'],dict(note='Changed selection'),'PATCH',rev=1)
    if case=='revoke':
        db.db.execute("UPDATE membership SET role='viewer' WHERE ws='ws_demo' AND uid='demo'")
    if case=='approval':
        confirm(u,item)
    if case=='budget':
        mock.cost_usd=1
    if case=='switch':
        mock.provider='gemini' if mock.provider=='openai' else 'openai'
    if case=='timeout':
        def timeout(*_):
            raise TimeoutError()
        mock.hook=timeout
    if case=='wrong_id':
        mock.hook=lambda result,_:dict(result,recording_id='wrong')
    if case=='stale':
        def stale(result,_):
            decision(u,item,'REJECT','Changed during mock')
            return result
        mock.hook=stale
    if case=='duplicate':
        def simultaneous(result,_):
            with pytest.raises(RuntimeError,match='already running'):
                worker_once(home,mock=mock)
            assert routing.complete(db,result['attempt_id'],mock,result)
            return result
        mock.hook=simultaneous
    assert worker_once(home,mock=mock)
    expected=dict(timeout='UNCERTAIN',wrong_id='INVALID',stale='STALE',duplicate='SUGGESTED').get(case,'HELD')
    assert attempts(home)[0][0]==expected
    assert not worker_once(home,mock=mock)
    assert len(mock.calls)==int(expected!='HELD')
    assert len(db.rows('occurrence'))==int(case=='approval')
    db.db.close()


@pytest.fixture(scope='module')
def layered():
    def make(base,frequency):
        folder=AREA/uid('routing_layers')
        folder.mkdir()
        clip=folder/'layers.mkv'
        y,x=np.indices((128,128))
        stripes=((x//16+y//16)%2)*32
        pixels=np.where((x<16)|(y>=96),112+stripes,base+stripes).astype('uint8')
        subprocess.run(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-s','128x128','-pix_fmt','gray',
            '-r','4','-i','pipe:0','-f','lavfi','-i',f'sine=frequency={frequency}:sample_rate=16000:duration=8',
            '-c:v','libx264','-qp','0','-threads','1','-c:a','pcm_s16le',str(clip)],
            input=pixels.tobytes()*32,check=True)
        return clip.read_bytes()
    return make(32,440),make(192,912)


def test_band_on_changed_program_and_masked_main(monkeypatch,layered):
    u,home,first,mock=setup(monkeypatch,'gemini',layered[0])
    c,=begin(u,home,first,[mark(u,first,1,6,'LB')],mock)
    assert worker_once(home,mock=mock)
    assert len(mock.calls)==1 and not mock.calls[0][2]
    pid=approve(u,c,'Band')
    other=upload(u,home,layered[1])
    reviews=begin(u,home,other,[mark(u,other,1,6,'LB'),mark(u,other,1,6,'FS')],mock)
    band=next(i for i in reviews if i['proposal']['placement']=='LB')
    assert band['proposal']['product_id']==pid,band['match']
    assert band['routing']['reason']=='KNOWN_CREATIVE'
    assert worker_once(home,mock=mock) and not worker_once(home,mock=mock)
    assert len(mock.calls)==2
    data,frames,audio=mock.calls[1]
    assert data['placement']=='FS' and not audio
    assert all(not x[96:].any() and not x[:,:16].any() and x[:96,16:].min()>160 for x in frames)


def test_changed_price_language_voice_and_revocation(monkeypatch,layered):
    from digital_content_detection.logging_api import local_media
    u,home,rec,mock=setup(monkeypatch,'openai',layered[0])
    monkeypatch.setenv('DAI_LOCAL_OCR','1')
    claim=['offer 99']
    monkeypatch.setattr(local_media,'read_ocr',lambda folder:{0:[dict(text=claim[0],x=.5,y=.5)]})
    item,=begin(u,home,rec,[mark(u,rec,1,5)],mock)
    approve(u,item,'Product')
    assert worker_once(home,mock=mock) and not mock.calls
    db=Storage(home/'demo.sqlite3')
    creative,=db.rows('creative')
    sig=creative['_signature']
    assert sig['ocr']=='offer 99'
    other=upload(u,home,layered[0],distinct_airing=True)
    claim[0]='offer 199'
    variant,=begin(u,home,other,[mark(u,other,1,5)],mock)
    assert variant['match']['state']=='VARIANT_REVIEW' and variant['proposal']['product_id'] is None
    assert variant['routing']['reason']=='AMBIGUOUS_MATCH'
    assert not worker_once(home,mock=mock) and not mock.calls
    orig=dict(sig,ocr='offer 99',audio=[1.,0.])
    for edit in [dict(ocr='offer 199'),dict(audio=[0.,1.]),dict(language='en'),
                 dict(speech='नया pack'),dict(ocr='variant two')]:
        assert matching.compare(orig,dict(orig,**edit))['state']=='VARIANT_REVIEW'
    assert matching.lookup(db,sig)[1]['id']==creative['id']
    creative['state']='REVOKED'
    db.put('creative',creative)
    assert matching.lookup(db,sig)[1] is None
    db.db.close()


def test_approval_arrives_before_dispatch(monkeypatch,layered):
    u,home,first,mock=setup(monkeypatch,'openai',layered[0])
    queued,=begin(u,home,first,[mark(u,first,1,6,'LB')],mock)
    other=upload(u,home,layered[1])
    newer,=begin(u,home,other,[mark(u,other,1,6,'LB')])
    approve(u,newer,'Late approval')
    assert worker_once(home,mock=mock) and not mock.calls
    assert u.call('/reviews/'+queued['id'])['routing']['error']=='KNOWN_CREATIVE'


def test_unsafe_selection_and_blocked_incomplete(local):
    u,home,r,path=local
    mock=Transport(home,u.client.application.config['PROVIDER'])
    mock.model=u.client.application.config['MODEL']
    no_region,=begin(u,home,r,[mark(u,r,1,5,'BB')],mock)
    assert no_region['routing']['reason']=='MISSING_REGION'
    m=mark(u,r,5,7,'FS',incomplete=True)
    sub=u.call('/submissions',request(r,m))
    mock.job_id=sub['job_ids'][0]
    assert worker_once(home,mock=mock)
    assert u.call('/jobs/'+mock.job_id)['state']=='WAITING_CONTEXT'
    assert not attempts(home) and not mock.calls


def test_portrait_silent_selection(monkeypatch):
    folder=AREA/uid('routing_portrait')
    folder.mkdir()
    src=folder/'portrait.mp4'
    subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i',
        'testsrc2=size=90x160:rate=8:duration=8','-c:v','libx264','-threads','1',str(src)],check=True)
    u,home,rec,mock=setup(monkeypatch,'openai',src.read_bytes())
    item,=begin(u,home,rec,[mark(u,rec,1,5)],mock)
    assert worker_once(home,mock=mock)
    data,frames,audio=mock.calls[0]
    assert data['start_time']=='00:00:01' and data['end_time']=='00:00:05'
    assert not audio and all(f.shape==(160,90,3) for f in frames)
    assert u.call('/reviews/'+item['id'])['state']=='OPEN'


def test_conflicting_approved_products_require_review(monkeypatch,layered):
    u,home,rec,mock=setup(monkeypatch,'openai',layered[0])
    first,=begin(u,home,rec,[mark(u,rec,1,5)])
    assert first['routing']['reason']=='ELIGIBLE_OFFLINE' and not attempts(home)
    one=approve(u,first,'Pack 1')
    rec=upload(u,home,layered[0],distinct_airing=True)
    second,=begin(u,home,rec,[mark(u,rec,1,5)],mock)
    assert second['proposal']['product_id']==one
    two=approve(u,second,'Pack 2')
    assert two!=one
    rec=upload(u,home,layered[0],distinct_airing=True)
    third,=begin(u,home,rec,[mark(u,rec,1,5)],mock)
    assert third['match']['state']=='COMPETING_MATCHES'
    assert third['proposal']['product_id'] is None and third['state']=='OPEN'
    assert third['routing']['reason']=='AMBIGUOUS_MATCH'
    assert not attempts(home) and not worker_once(home,mock=mock) and not mock.calls



def test_known_overlay_in_separate_submission(monkeypatch,layered):
    # A pending review for a recognized overlay remains sensitive across submissions.
    u,home,rec,mock=setup(monkeypatch,'openai',layered[0])
    source,=begin(u,home,rec,[mark(u,rec,1,6,'LB')])
    pid=approve(u,source,'Approved band')
    other=upload(u,home,layered[1])
    known,=begin(u,home,other,[mark(u,other,1,6,'LB')],mock)
    assert known['routing']['reason']=='KNOWN_CREATIVE' and known['proposal']['product_id']==pid
    assert not attempts(home) and known['state']=='OPEN'
    main,=begin(u,home,other,[mark(u,other,1,6)],mock)
    assert worker_once(home,mock=mock) and len(mock.calls)==1
    data,frames,audio=mock.calls[0]
    assert data['placement']=='FS' and main['state']=='OPEN'
    assert all(not f[96:].any() and not f[:,:16].any() and f[:96,16:].min()>160 for f in frames)
    assert not audio and not worker_once(home,mock=mock)
    # Reverse order. A newly identified overlay invalidates the earlier
    # unmasked authorization, so that original payload must never go out.
    later=upload(u,home,layered[1],distinct_airing=True)
    pending,=begin(u,home,later,[mark(u,later,1,6)],mock)
    assert pending['routing']['state']=='QUEUED'
    band,=begin(u,home,later,[mark(u,later,1,6,'LB')])
    assert band['routing']['reason']=='KNOWN_CREATIVE'
    assert worker_once(home,mock=mock) and len(mock.calls)==1
    result=u.call('/reviews/'+pending['id'])['routing']
    assert result['state']=='HELD' and result['error']=='SCOPE_CHANGED'
    assert not worker_once(home,mock=mock)

