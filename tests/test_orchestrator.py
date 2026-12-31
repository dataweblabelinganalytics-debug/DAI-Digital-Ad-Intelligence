"""Stage tests run only on local fixtures with an explicit speech double."""
import json
import sys
import pytest
from test_multichannel import isolated,video,call,mark,library,request,worker_once,Storage,correction
from digital_content_detection.logging_api import orchestrator as orch, bounded_asr as asr, resources, selective, speech_cache

@pytest.fixture
def fixture(monkeypatch):
    h,u,folder=isolated(monkeypatch)
    monkeypatch.setenv('DAI_LOCAL_ASR','1')
    video(folder/'sample.mp4',9)
    library.scan(h,folder,0)
    r,=call(u,'/library')['rows']
    calls=[]
    def mock(path,a,b,cfg):
        calls.append((a,b))
        return dict(loaded=True,words=[dict(lo=a+2,hi=b-2,text='नमस्ते India',language='hi')],segments=[],state='TRANSCRIBED')
    monkeypatch.setattr(speech_cache,'decode',mock)
    monkeypatch.setattr(speech_cache,'config',lambda language:dict(model='large-v3',window_ms=2000))
    def submit(mode='AUTO',a=0,b=6):
        body=dict(request(r,mark(u,r,a,b)),processing_mode=mode)
        result=u.call('/submissions',body)
        assert u.call('/submissions',body)['id']==result['id']
        return result['job_ids'][0]
    yield h,u,r,submit,calls

def drain(h):
    for i in range(10):
        if not worker_once(h):return
    pytest.fail('queue did not drain')

def test_partial_qc_while_paused(fixture,monkeypatch):
    h,u,r,submit,calls=fixture
    job=submit('LOW_MEMORY')
    worker_once(h)
    row=u.call('/jobs/'+job)
    assert row['stages']['qc']=='PARTIAL' and row['processing']['state']=='QUEUED'
    assert calls==[(0,2000)]
    call(u,'/jobs/'+job+'/pause',{})
    selective.pause_interrupted(h)
    assert not worker_once(h)
    vid=row['review_ids'][0]
    old=call(u,'/detail/'+vid)
    fixed=dict(correction(old['review']),role='COMMERCIAL',brand_name='Manual',transcript='QC words')
    u.call('/reviews/'+vid+'/decision',dict(items=[fixed],proposal_ids=[old['proposal']['id']],action='EDIT',reason='Fixture'),rev=1)
    call(u,'/jobs/'+job+'/resume',{})
    drain(h)
    assert calls==[(0,2000),(2000,4000),(4000,6000)]
    saved=call(u,'/detail/'+vid)
    assert saved['proposal']==old['proposal'] and saved['evidence']==old['evidence']
    assert saved['additional']['transcript'] and saved['stages']['qc']=='AVAILABLE'
    assert saved['final'][0]['transcript']=='QC words'
    assert u.call('/jobs/'+job)['review_ids']==row['review_ids']
    from digital_content_detection.logging_api import qc_reports
    db=Storage(h/'demo.sqlite3')
    try:
        rows,_=qc_reports.capture(db,[r['id']],'http://127.0.0.1')
        assert rows['Proposals'][0]['Additional_transcript']==saved['additional']['transcript']
        assert rows['Proposals'][0]['Transcript']==[old['evidence'][0]['transcript']]
        assert rows['Corrected'][0]['ASR_status']==['COMPLETE']
        assert rows['Corrected'][0]['Final_transcript']=='QC words'
    finally:db.db.close()

def test_restart_overlap_and_no_visual_repeat(fixture,monkeypatch):
    h,u,r,submit,calls=fixture
    first=submit('LOW_MEMORY')
    worker_once(h)
    selective.pause_interrupted(h)
    assert not worker_once(h)
    assert u.call('/jobs/'+first)['processing']['state']=='PAUSED'
    call(u,'/jobs/'+first+'/resume',{})
    drain(h)
    second=submit('TRANSCRIPTION_ONLY',4,8)
    monkeypatch.setattr('digital_content_detection.logging_api.local_media.analyze',lambda *a,**k:pytest.fail('repeated visuals'))
    drain(h)
    j=u.call('/jobs/'+second)
    assert j['processing']['state']=='COMPLETED' and j['measurement']['reused']=='00:00:02'
    assert j['transcript'] and not j['review_ids']
    assert calls==[(0,2000),(2000,4000),(4000,6000),(6000,8000)]

def test_visual_then_retry_and_cancel(fixture,monkeypatch):
    h,u,r,submit,calls=fixture
    job=submit('VISUAL_ONLY')
    drain(h)
    assert not calls
    call(u,'/jobs/'+job+'/speech',{})
    call(u,'/jobs/'+job+'/cancel',{})
    assert not worker_once(h)
    call(u,'/jobs/'+job+'/resume',{})
    with monkeypatch.context() as mp:
        def crash(*a):raise asr.SpeechPressure('WORKER_CRASH')
        mp.setattr(speech_cache,'decode',crash)
        worker_once(h)
    j=u.call('/jobs/'+job)
    assert j['processing']['state']=='FAILED' and j['error']['code']=='WORKER_CRASH'
    call(u,'/jobs/'+job+'/retry',{})
    drain(h)
    assert len(calls)==3 and u.call('/jobs/'+job)['review_ids']==j['review_ids']

def test_recovery_cap(fixture,monkeypatch):
    h,u,r,submit,calls=fixture
    job=submit()
    def low(*a):raise asr.SpeechPressure('RAM_LOADING',{'available':320})
    monkeypatch.setattr(speech_cache,'decode',low)
    monkeypatch.setattr(resources,'sample',lambda *args:dict(available=4096,cpu=10))
    assert worker_once(h)
    assert not worker_once(h)
    db=Storage(h/'demo.sqlite3')
    for i in range(2):
        row=db.find('job',job)
        assert row['processing']['state']=='BACKOFF'
        row['processing']['retry_at']=0
        assert not orch.recovered(row,dict(available=325))
        db.put('job',row)
        assert worker_once(h)
    assert not worker_once(h)
    assert db.find('job',job)['processing']['state']=='PAUSED'
    db.db.close()

def test_model_process_reuse_and_unload(monkeypatch):
    # Real pipe, mutex, idle and worker lifecycle. No weights loaded by this double.
    monkeypatch.setattr(resources,'sample',lambda *args:dict(available=4096,cpu=5))
    real=asr.subprocess.Popen
    def fake(cmd,**opts):
        cmd[3]=cmd[3].replace(';child()',"""
from digital_content_detection.logging_api import speech_cache
def fake(path,lo,hi,cfg,announce):
    announce('INFERENCE')
    return dict(state='TRANSCRIBED',loaded=True)
speech_cache.decode=fake
child()""")
        return real(cmd,**opts)
    monkeypatch.setattr(asr.subprocess,'Popen',fake)
    a,b=asr.Decoder(),asr.Decoder()
    try:
        for i in range(2):assert a.run('a',0,10,{},None)['loaded']
        assert a.loads==a.started==1
        with pytest.raises(asr.SpeechPressure,match='WORKER_BUSY'):b.run('a',0,10,{},None)
        a.last-=a.idle+1
        a.maintain()
        assert not a.proc
        assert b.run('b',0,10,{},None)['loaded']
        monkeypatch.setattr(resources,'sample',lambda *args:dict(available=400))
        b.maintain()
        assert not b.loaded
    finally:
        a.close()
        b.close()

@pytest.mark.parametrize('sensor',['ocr','audio_fingerprint'])
def test_retry_sensor_without_republication(fixture,monkeypatch,sensor):
    h,u,r,submit,calls=fixture
    from digital_content_detection.logging_api import selected_media,local_media
    if sensor=='ocr':monkeypatch.setenv('DAI_LOCAL_OCR','1')
    def broken(*a):raise OSError('fixture only')
    with monkeypatch.context() as m:
        if sensor=='ocr':m.setattr(local_media,'read_ocr',broken)
        else:m.setattr(selected_media,'aligned_pcm',broken)
        job=submit('VISUAL_ONLY')
        drain(h)
    row=u.call('/jobs/'+job)
    assert row['stages'][sensor]=='FAILED'
    vid=row['review_ids'][0]
    original=call(u,'/detail/'+vid)
    monkeypatch.setattr(local_media,'read_ocr',lambda f:{0:[dict(x=.4,y=.4,text='Visible')]})
    monkeypatch.setattr(local_media,'analyze',lambda *a,**k:pytest.fail('repeated segmentation'))
    call(u,'/jobs/'+job+'/'+sensor,{})
    drain(h)
    after=u.call('/jobs/'+job)
    assert after['stages'][sensor]=='COMPLETE' and after['review_ids']==row['review_ids']
    final=call(u,'/detail/'+vid)
    assert original['proposal']==final['proposal'] and original['evidence']==final['evidence']
    if sensor=='ocr':assert final['additional']['ocr_text']==['Visible']
    assert not calls

def test_prior_checkpoint_and_stale_input(fixture,monkeypatch):
    h,u,r,submit,calls=fixture
    job=submit('LOW_MEMORY')
    worker_once(h)
    db=Storage(h/'demo.sqlite3')
    asset=db.find('recording',r['id'])
    asset['clock_epoch']='changed'
    db.put('recording',asset)
    db.db.close()
    drain(h)
    row=u.call('/jobs/'+job)
    assert row['stage']=='STALE_INPUT' and row['processing']['state']=='PAUSED'
    assert row['processing']['checkpoint']=='00:00:02'
    assert calls==[(0,2000)]

def test_guard_floors():
    assert resources.guard(dict(available=451,commit_free=850))=='COMMIT_INFERENCE'
    assert resources.guard(dict(available=450,commit_free=885))=='RAM_INFERENCE'
    assert resources.guard(dict(available=950),'BEFORE_LOAD')=='RAM_BEFORE_LOAD'
    assert resources.guard(dict(available=2000,unavailable=True))=='RESOURCE_GUARD'
