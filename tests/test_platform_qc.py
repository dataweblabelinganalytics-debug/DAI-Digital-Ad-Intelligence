"""Disposable release tests. No operator database, external inference or live relay."""
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from openpyxl import load_workbook
from test_logging_api import User, create_app, request, worker_once, META, BASE, setup, video
from test_offline_analysis import local
from test_phase3 import manual, confirm
from digital_content_detection.logging_api import speech_cache, local_media, continuity
from digital_content_detection.logging_api.core import timing, total, clock
from digital_content_detection.logging_api.reporting import TEMPLATE


def get_book(u,home,ids,fmt):
    report=u.call('/reports',dict(recording_ids=ids,format=fmt))
    assert worker_once(home)
    status=u.call('/reports/'+report['id'])
    assert status['state']=='READY',status.get('error')
    res=u.client.get(status['download_url'])
    assert res.status_code==200 and status['filename'] in res.headers['Content-Disposition']
    assert status['filename'].endswith('_01_Before_QC.xlsx' if fmt=='BEFORE_QC' else '_02_After_QC.xlsx')
    return load_workbook(io.BytesIO(res.data)),status


def decision(u,r,action,reason):
    return u.call('/reviews/'+r['id']+'/decision',dict(action=action,reason=reason,
                proposal_ids=[r['proposal']['id']]),rev=r['revision'])


def test_qc_downloads_reversal_and_history(local):
    u,home,rec,path=local
    ids=[rec['id']]
    original=TEMPLATE.read_bytes()
    r=manual(u,rec,path,end_time='00:00:03')
    before,status=get_book(u,home,ids,'BEFORE_QC')
    after,info=get_book(u,home,ids,'AFTER_QC')
    assert status['qc_revision']==info['qc_revision']
    assert info['verified_count']==0 and after['Pending'].max_row==2
    assert 'Unclassified — review required' in list(after['Pending'].values)[1]
    url='/reviews/'+r['id']
    u.call(url+'/decision',dict(action='REJECT',reason=' ',proposal_ids=[r['proposal']['id']]),rev=1,code=422)
    decision(u,r,'REJECT','False cut')
    rejected,info2=get_book(u,home,ids,'AFTER_QC')
    assert info2['rejected_count']==1 and info2['qc_revision']!=info['qc_revision']
    assert 'False cut' in list(rejected['Rejected'].values)[1]
    assert not u.call(path+'/occurrences')['items']
    u=User(create_app(home,analysis=True))
    decision(u,u.call(url),'REOPEN','Check again')
    confirm(u,u.call(url))
    final,status=get_book(u,home,ids,'AFTER_QC')
    assert status['rejected_count']==status['pending_count']==0
    assert final['expressreport']['W2'].value==final['expressreport']['X2'].value==timedelta(seconds=2)
    assert len(final['expressreport'][1])==32
    history=list(final['QC_History'].values)
    assert {'REJECT','REOPEN','EDIT'}<={row[history[0].index('Action')] for row in history[1:]}
    repeat,_=get_book(u,home,ids,'BEFORE_QC')
    for sheet in ('Marks','Proposals'):
        assert list(repeat[sheet].values)==list(before[sheet].values)
    assert TEMPLATE.read_bytes()==original


def test_concurrent_saves_submissions_and_disjoint_regions(local):
    u,home,rec,path=local
    app=create_app(home,analysis=True)
    clients=[User(app),User(app)]
    payload=dict(media_version=rec['media_version'],scope='ITEM',taxonomy_version='v2',position_codes=['BB'],
                 type_codes=[],start_time='00:00:01',end_time='00:00:05',
                 regions=[dict(group='one',x=0,y=.85,w=.4,h=.1)])
    with ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.map(lambda x:x.call(path+'/annotations',payload),clients)
        assert a['id']==b['id']
        req=dict(request(rec,a),mode='MANUAL')
        one,two=pool.map(lambda x:x.call('/submissions',req),clients)
        assert one['id']==two['id']
    assert len(u.call(path+'/jobs')['items'])==1
    r,=u.call('/reviews')['items']
    confirm(u,r)
    confirm(u,manual(u,rec,path,'BB',end_time='00:00:05',regions=[dict(group='other',x=.6,y=.85,w=.4,h=.1)]))
    assert len(u.call(path+'/occurrences')['items'])==2
    data=u.call('/analytics?recording_ids='+rec['id'])
    assert data['totals']['summed_ad_time']=='00:00:08' and data['totals']['any_ad_visible']=='00:00:04'


@pytest.mark.parametrize('platform,language',[('TV','hi'),('IPTV','en'),('OTT','hi'),('Web','en'),
                                             ('Instagram','mixed'),('YouTube','en'),('Other','hi')])
def test_independent_airings_and_mixed_reports(local,platform,language):
    u,home,rec,path=local
    source=u.call('/sources',dict(platform=platform,name='Independent 99',code='Other99',
                                    timezone='Asia/Kolkata',language=language))
    other=u.call('/recordings',dict(META,source_id=source['id'],language=language,title='Renamed arbitrary file'),
                 file=(home/'synthetic.mp4').read_bytes())
    assert worker_once(home)
    other=u.call('/recordings/'+other['id'])
    ids=[rec['id'],other['id']]
    assert len(set(ids))==2 and rec['run_id']!=other['run_id']
    first=manual(u,rec,path)
    second=manual(u,other,'/recordings/'+other['id'])
    confirm(u,first)
    decision(u,second,'REJECT','Rejected on this channel')
    before,x=get_book(u,home,ids,'BEFORE_QC')
    after,y=get_book(u,home,ids,'AFTER_QC')
    assert x['qc_revision']==y['qc_revision'] and y['verified_count']==y['rejected_count']==1
    assert before['Marks'].max_row==3 and before['Proposals'].max_row==3
    assert 'Independent 99' in list(after['Rejected'].values)[1]
    assert y['totals']['unique_selected_time']=='00:00:12'
    assert y['totals']['summed_ad_time']=='00:00:06'
    assert len(u.call(path+'/occurrences')['items'])==1
    assert platform in [r[0] for r in before['Sources'].values]


def test_cache_delta_language_and_source(tmp_path,monkeypatch):
    calls=[]
    def mock(path,a,b,cfg):
        calls.append((a,b))
        return dict(state='TRANSCRIBED',segments=[dict(lo=a,hi=b,text='test')],words=[
            dict(lo=a,hi=b,text='Hindi English',language='hi')])
    monkeypatch.setattr(speech_cache,'decode',mock)
    rec=dict(id='1',source_id='s',_sha='fixture',media_version='m',_end=900000,has_audio=True)
    cfg=dict(model='large-v3',language='hi',window_ms=120000)
    def run(a,b):return speech_cache.transcribe(None,tmp_path,rec,a,b,cfg=cfg)
    assert run(240000,250000)['misses']==[(240000,250000)]
    assert run(245000,255000)['misses']==[(250000,255000)]
    assert not run(240000,255000)['misses'] and len(calls)==2
    for name,value in [('model','new'),('language','en'),('audio_track',1),('beam_size',3)]:
        cfg[name]=value
        assert run(240000,255000)['misses']
    rec['id']='2'
    assert run(240000,255000)['misses']
    rec['clock_epoch']='1'
    assert run(240000,255000)['misses']
    rec['has_audio']=False
    assert run(0,1000)['state']=='MISSING_AUDIO'


def test_gap_and_fragment_boundaries():
    assert timing(3144280,3145520)['duration']=='00:00:02'
    a,b=timing(240000,250000),timing(245000,255000)
    assert total([a,b])['unique_duration']=='00:00:15'
    assert total([a,timing(243000,247000)])==dict(summed_duration='00:00:14',unique_duration='00:00:10')
    assert list(speech_cache.uncovered(0,1040,[(0,1000)]))==[(1000,1040)]
    first=dict(start=0,end=10000,open_end=True,placement='main',evidence_hash='matching',category='full')
    tail=dict(first,start=10000,end=12000,open_start=True,open_end=False)
    merged,=continuity.reconcile([first,first,tail])
    assert merged['end']==12000 and len(merged['parts'])==2
    for change in [dict(epoch=1),dict(placement='top'),dict(hard_start=True),dict(manual=True),
                   dict(evidence_hash='different'),dict(open_start=False)]:
        assert len(continuity.reconcile([first,dict(tail,**change)]))==2


def test_visual_delta_and_no_duplicate_analysis(local):
    u,home,rec,path=local
    cfg=dict(recording=rec['id'],epoch='0',ocr=False)
    def spans(a,b):
        return local_media.visual_spans(home/rec['media_version']/'preview.mp4',home/'analysis',
                                        'fixture',a,b,False,cfg)[1]
    assert [spans(0,4000),spans(2000,6000),spans(0,6000)]==[4000,2000,0]
    body=dict(media_version=rec['media_version'],taxonomy_version='v2',scope='RANGE',
              start_time='00:00:00',end_time='00:00:06',position_codes=[],type_codes=[])
    a=u.call(path+'/annotations',body)
    sub=u.call('/submissions',request(rec,a))
    assert worker_once(home)
    b=u.call(path+'/annotations',body)
    assert a['id']==b['id']
    assert u.call('/submissions',request(rec,b))['job_ids']==sub['job_ids']
    assert not worker_once(home)
    assert len(u.call(path+'/jobs')['items'])==1
def test_assembled_pcm_after_seek(tmp_path,monkeypatch):
    import numpy as np
    spans=[]
    for i in range(2):
        folder=tmp_path/str(i)
        folder.mkdir()
        n=i*10000
        np.arange(n*8,(n+10000)*8,dtype='<f4').tofile(folder/'pcm.bin')
        (folder/'rgb.bin').write_bytes(bytes(40*128*72*3))
        spans.append((n,n+10000,folder,dict(times=list(range(0,10000,250)),warnings=[],ocr={})))
    monkeypatch.setattr(local_media,'visual_spans',lambda *args:(spans,0))
    output=tmp_path/'assembled'
    output.mkdir()
    data=local_media.assemble(None,output,None,None,5000,15000,True,{},0)
    assert data['audio']==[[0,40000],[5000,40000]]
    np.testing.assert_array_equal(np.fromfile(output/'pcm.bin',dtype='<f4'),np.arange(40000,120000))


def test_session_reset_and_same_filename(local):
    u,home,rec,path=local
    data=(home/'synthetic.mp4').read_bytes()
    meta=dict(META,session_id='test-receiver',clock_epoch='A')
    first=u.call('/recordings',meta,file=data)
    u.call('/recordings',meta,file=data,code=409)
    second=u.call('/recordings',dict(meta,clock_epoch='B'),file=data)
    assert first['id']!=second['id']
    assert first['clock_epoch']=='A' and second['clock_epoch']=='B'
    assert worker_once(home) and worker_once(home)
    for entry in [first,second]:
        r=u.call('/recordings/'+entry['id'])
        confirm(u,manual(u,r,'/recordings/'+r['id']))
    book,summary=get_book(u,home,[first['id'],second['id']],'AFTER_QC')
    assert summary['totals']['unique_selected_time']=='00:00:12'
    assert book['Verified_IDs'].max_row==3


def test_receiver_replay_epoch(tmp_path):
    def pes(t,n,reset=False):
        data=bytearray(188)
        data[0:4]=bytes([71,65,0,48 if reset else 16])
        pos=4
        if reset:
            data[4:6]=bytes([1,128])
            pos=6
        data[pos:pos+9]=bytes([0,0,1,224,0,0,128,128,5])
        data[pos+9:pos+14]=bytes([33|((t>>29)&14),(t>>22)&255,1|((t>>14)&254),(t>>7)&255,1|((t<<1)&254)])
        data[-1]=n
        return bytes(data)
    raw=tmp_path/'capture.ts'
    abc=pes(90000,1)+pes(180000,2)+pes(270000,3)
    fresh=pes(360000,4)
    reset=pes(0,5,True)
    raw.write_bytes(abc+abc[188:]+fresh+reset)
    a,b=continuity.relay_epochs(raw,[dict(event='RESUME',offset=len(abc))])
    assert (tmp_path/a['path']).read_bytes()==abc+fresh and a['replayed_packets']==2
    assert (tmp_path/b['path']).read_bytes()==reset


@pytest.mark.parametrize('platform,portrait,lang',[('TV',False,'hi'),('Instagram',True,'mixed')])
def test_real_decode_vfr_silent_upload_and_qc(local,platform,portrait,lang):
    import subprocess
    u,home,_,_=local
    video=home/'arbitrary-name.mp4'
    size='90x160' if portrait else '160x90'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'testsrc2=size={size}:r=12:duration=5',
        '-f','lavfi','-i','anullsrc=channel_layout=mono:sample_rate=16000','-t','5','-vf',
        "select='if(lt(t,2),1,not(mod(n,2)))'",'-fps_mode','vfr','-c:v','libx264','-threads','1','-c:a','aac',str(video)],check=True)
    source=u.call('/sources',dict(platform=platform,name='Independent source',code='RenamedX',
                                    timezone='Asia/Kolkata',language=lang))
    r=u.call('/recordings',dict(META,source_id=source['id'],language=lang),file=video.read_bytes())
    assert worker_once(home)
    path='/recordings/'+r['id']
    r=u.call(path)
    assert r['has_audio'] and (r['height']>r['width'])==portrait
    cfg=dict(model='large-v3',window_ms=120000,audio_track='0:a:0')
    clip=home/r['media_version']/'preview.mp4'
    assert speech_cache.transcribe(clip,home,dict(r,_end=5000,_sha='fixture'),0,4000,cfg=cfg)['state']=='NO_SPEECH'
    m=u.call(path+'/annotations',dict(media_version=r['media_version'],taxonomy_version='v2',scope='RANGE',
              start_time='00:00:00',end_time='00:00:04',position_codes=[],type_codes=[]))
    sub=u.call('/submissions',request(r,m))
    assert worker_once(home)
    assert u.call('/jobs/'+sub['job_ids'][0])['state']=='REVIEW_REQUIRED'
    for fmt in ('BEFORE_QC','AFTER_QC'):
        book,status=get_book(u,home,[r['id']],fmt)
        assert status['pending_count'] and book['Sources']['A2'].value==platform

def test_tail_without_audio_preserves_words(tmp_path,monkeypatch):
    def mock(path,lo,hi,cfg):
        if lo==120000:
            return dict(state='MISSING_AUDIO',segments=[],words=[])
        return dict(state='TRANSCRIBED',segments=[dict(lo=lo,hi=hi,text='spoken')],words=[
            dict(lo=100,hi=500,text='spoken',language='hi')])
    monkeypatch.setattr(speech_cache,'decode',mock)
    r=dict(id='r',source_id='source',_sha='fixture',media_version='m',_end=120040,has_audio=True)
    result=speech_cache.transcribe(None,tmp_path,r,0,120040,cfg=dict(model='large-v3',window_ms=120000))
    assert result['state']=='PARTIAL_AUDIO' and result['missing_audio']==[(120000,120040)]
    assert result['words'][0]['text']=='spoken'


def test_duplicate_pending_source_and_reopen(local):
    u,home,rec,path=local
    marks=[]
    for scope in ('CB','RANGE'):
        mark=u.call(path+'/annotations',dict(scope=scope,taxonomy_version='v2',position_codes=[],type_codes=[],
            start_time='00:00:00',end_time='00:00:06',media_version=rec['media_version']))
        marks.append(mark)
        job=u.call('/submissions',request(rec,mark))['job_ids'][0]
        assert worker_once(home)
    assert u.call('/jobs/'+job)['stage']=='LINKED_REVIEW'
    u.call('/annotations/'+marks[0]['id'],{},'DELETE',rev=1,code=409)
    rows=u.call('/reviews?state=OPEN')['items']
    for r in rows:
        decision(u,r,'REJECT','Fixture review')
    assert u.call('/jobs/'+job)['state']=='COMPLETED'
    decision(u,u.call('/reviews/'+rows[0]['id']),'REOPEN','Check')
    assert u.call('/jobs/'+job)['state']=='REVIEW_REQUIRED'

def test_numeric_ocr_cache_and_partial_audio(tmp_path,monkeypatch):
    calls=[]
    def extract(path,folder,lo,hi,audio,options,origin):
        calls.append((lo,hi))
        (folder/'rgb.bin').write_bytes(bytes(3*128*72*3))
        (folder/'pcm.bin').write_bytes(b'')
        return dict(times=[0,2000,10000],ocr={0:[],2000:[],10000:[dict(text='sponsor')]},
                    warnings=[],audio=[],origin=0,end=hi-lo)
    monkeypatch.setattr(local_media,'extract',extract)
    cfg=dict(recording='one',epoch='0',ocr=True)
    for expected in [12000,0]:
        spans,added=local_media.visual_spans(None,tmp_path,'fixture',0,12000,False,cfg)
        assert added==expected and len(spans)==1
        assert spans[0][3]['ocr'][10000][0]['text']=='sponsor'
    assert calls==[(0,12000)]
