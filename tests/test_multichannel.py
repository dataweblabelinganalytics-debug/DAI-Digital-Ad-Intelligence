"""Multichannel acceptance on disposable databases. No operator writes."""
import json
import time
import subprocess
import pytest
from test_logging_api import User,AREA,uid,create_app,worker_once,Storage,request,correction
from digital_content_detection.logging_api import library,selective,speech_cache,ocr_port
from digital_content_detection.logging_api.core import clock,Fault
from test_offline_analysis import local

def call(u,path,body=None,status=200,revision=None):
    h={'X-CSRF-Token':u.csrf,'Idempotency-Key':uid('key')}
    if revision:h['If-Match']=f'"{revision}"'
    response=u.client.open('/api/v3'+path,headers=h,method='POST' if body is not None else 'GET',json=body)
    assert response.status_code==status,(response.status_code,response.get_data()[:250])
    return response.json

def video(path,t=30):
    path.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'testsrc2=size=96x54:rate=10:duration={t}',
      '-f','lavfi','-i',f'sine=f=880:d={t}','-c:v','libx264','-threads','1','-c:a','aac',str(path)],check=True)

def isolated(monkeypatch):
    monkeypatch.setenv('DAI_LOCAL_OCR','0')
    monkeypatch.setenv('DAI_LOCAL_ASR','0')
    h=AREA/uid('library_qa')
    u=User(create_app(h,analysis=True))
    root=h/'input'
    root.mkdir()
    return h,u,root

def mark(u,r,a,b,**kwargs):
    body=dict(taxonomy_version='v2',media_version=r['media_version'],scope='ITEM',type_codes=[],
              position_codes=['FS'],start_time=clock(a*1000),end_time=clock(b*1000))
    return u.call('/recordings/'+r['id']+'/annotations',dict(body,**kwargs))

def test_intake(monkeypatch):
    h,u,root=isolated(monkeypatch)
    f=root/'channel'/'same.mp4'
    video(f,3)
    (root/'bad.mp4').write_bytes(b'corrupt')
    (root/'partial.tmp.mp4').write_bytes(b'not complete')
    import threading
    def write_more():
        with (root/'bad.mp4').open('ab') as stream:stream.write(b'bytes')
    copying=threading.Timer(.25,write_more)
    copying.start()
    assert library.scan(h,root,1)['counts']['Copying']==1
    copying.join()
    scan=lambda:library.scan(h,root,0)
    for _ in range(3):
        u=User(create_app(h,analysis=True))
        assert scan()['counts']['Failed']==1
        rows=call(u,'/library')['rows']
        assert len(rows)==1
    original=rows[0]['id']
    offline=h/'moved.mp4'
    f.rename(offline)
    assert scan()['counts']['Missing']==1
    assert not call(u,'/library')['rows'][0]['available']
    f=f.with_name('renamed.mp4')
    offline.rename(f)
    assert scan()['counts']['Relinked']==1
    assert call(u,'/library')['rows'][0]['id']==original
    other=root/'different'/f.name
    other.parent.mkdir()
    other.write_bytes(f.read_bytes())
    scan()
    assert len(call(u,'/library')['rows'])==2
    f.rename(h/'old.mp4')
    video(f,4)
    assert scan()['counts']['Changed']==1
    results=call(u,'/library')
    assert len(results['rows'])==3 and not results['totals']['total'] and not (h/'speech').exists()
    assert any(x.get('previous_version') for x in results['rows'])
    assert all(not Storage(h/'demo.sqlite3').rows(k) for k in ['review','job','annotation'])

def test_join_midnight_and_protection(monkeypatch):
    h,u,root=isolated(monkeypatch)
    video(root/'a.mp4')
    video(root/'b.mp4',31)
    library.scan(h,root,0)
    rows=lambda:sorted(call(u,'/library')['rows'],key=lambda r:r['title'])
    def assign(i,day,t,source='src_aaj'):
        r=rows()[i]
        call(u,'/assign',dict(items=[dict(id=r['id'],revision=r['revision'])],date=day,time=t,timezone='UTC',source_id=source))
    assign(0,'2026-12-31','23:59:30')
    a,b=rows()
    left=mark(u,a,20,30,incomplete=True)
    sub=u.call('/submissions',request(a,left))
    assert worker_once(h)
    assert u.call('/jobs/'+sub['job_ids'][0])['state']=='WAITING_CONTEXT'
    right=mark(u,b,0,15)
    data=dict(items=[dict(id=m['id'],revision=m['revision']) for m in [left,right]],role='COMMERCIAL',
              confirm_same_ad=True,reason='Synthetic adjacent footage')
    assert call(u,'/join',data,422)['error']['code']=='VERIFY_SOURCE_TIME'
    assign(1,'2027-01-01','00:00:01')
    assert rows()[0]['continuity']['state']=='Gap'
    assert call(u,'/join',data,422)['error']['code']=='GAP'
    assign(1,'2026-12-31','23:59:59')
    assert rows()[0]['continuity']['state']=='Overlap'
    assert call(u,'/join',data,422)['error']['code']=='OVERLAP'
    assign(1,'2027-01-01','00:00:00','src_times')
    call(u,'/join',data,422)
    assign(1,'2027-01-01','00:00:00')
    out=call(u,'/join',data)
    assert out['duration']=='00:00:25' and len(out['parts'])==2
    assert out['parts'][1]['broadcast'].startswith('2027-01-01')
    assert all(x['evidence'] for x in out['parts'])
    assert call(u,'/library')['totals']['unique']=='00:00:25'
    assert call(u,'/library')['totals']['occurrences']==1
    assert call(u,'/library')['totals']['analyzed']=='00:00:00'
    assert [v['unique'] for v in rows()]==['00:00:10','00:00:15']
    assert not (h/'speech').exists()
    call(u,'/join',data,422)
    u.call('/annotations/'+right['id'],{},'DELETE',code=409,rev=1)
    assert u.call('/reports/qc-summary?recording_ids='+a['id']+'&recording_ids='+b['id'])['python_count']==0
    db=Storage(h/'demo.sqlite3')
    assert db.rows('pending')[0]['state']=='JOINED'
    assert not db.db.execute('PRAGMA foreign_key_check').fetchall()
    db.db.close()

def test_paused_restart_and_summary(local):
    u,h,r,path=local
    a=mark(u,r,0,5)
    b=mark(u,r,3,7)
    pre=call(u,'/estimate/'+r['id'],request(r,a,b))
    assert pre['unique_duration']=='00:00:07' and pre['summed_duration']=='00:00:09' and not pre['full']
    job=u.call('/submissions',request(r,a,b))['job_ids'][0]
    selective.pause_interrupted(h)
    assert not worker_once(h)
    assert u.call('/jobs/'+job)['state']=='PAUSED'
    call(u,'/jobs/'+job+'/resume',{})
    assert worker_once(h)
    assert call(u,'/library')['totals']['analyzed']=='00:00:07'
    assert call(u,'/estimate/'+r['id'],request(r,a,b))['remaining']=='00:00:00'
    assert call(u,'/queue?size=1')['total']>=1

def test_audited_boundary_and_reopen(local):
    u,h,r,path=local
    a=mark(u,r,1,6)
    u.call('/submissions',dict(request(r,a),mode='MANUAL'))
    row=u.call('/reviews')['items'][0]
    vid=row['id']
    orig=row['proposal']
    changed=dict(correction(row),role='COMMERCIAL',start_time='00:00:02',transcript='Updated words',variant='A')
    send=dict(items=[changed],proposal_ids=[orig['id']],action='EDIT',adjust=True,reason='fixture')
    u.call('/reviews/'+vid+'/decision',send,rev=1)
    detail=call(u,'/detail/'+vid)
    assert detail['proposal']['start_time']=='00:00:01'
    assert {'duration','start_time','transcript','variant'}<={x['Field'] for x in detail['history'][-1]['changes']}
    assert call(u,'/library')['totals']['analyzed']=='00:00:00'
    call(u,'/relation/'+vid,dict(action='REOPEN',reason='Undo'),412,1)
    call(u,'/relation/'+vid,dict(action='REOPEN',reason='Undo'),200,2)
    assert call(u,'/library')['totals']['occurrences']==0
    changed['brand_name']='New name'
    u.call('/reviews/'+vid+'/decision',send,rev=3)
    assert call(u,'/queue')['counts']['Corrected']==1
    assert call(u,'/library')['totals']['occurrences']==1
    assert call(u,'/detail/'+vid)['proposal']==detail['proposal']

def test_reuse_complete_creative(monkeypatch):
    h,u,root=isolated(monkeypatch)
    monkeypatch.setenv('DAI_LOCAL_ASR','1')
    video(root/'one.mp4',6)
    (root/'two.mp4').write_bytes((root/'one.mp4').read_bytes())
    library.scan(h,root,0)
    a,b=call(u,'/library')['rows']
    calls=[]
    monkeypatch.setattr(speech_cache,'config',lambda lang:dict(model='large-v3',window_ms=120000))
    def decoder(path,lo,hi,cfg):
        calls.append((lo,hi))
        return dict(loaded=True,words=[dict(text='Sample',lo=lo+20,hi=hi-20,language='hi',probability=.9)],segments=[],state='TRANSCRIBED')
    monkeypatch.setattr(speech_cache,'decode',decoder)
    def run(r):
        m=mark(u,r,0,5)
        sub=u.call('/submissions',request(r,m))
        assert worker_once(h)
        j=u.call('/jobs/'+sub['job_ids'][0])
        assert j['state']=='REVIEW_REQUIRED',j
        x=next(x for x in u.call('/reviews')['items'] if x['recording_id']==r['id'] and x['proposal']['placement']=='FS')
        obj=dict(correction(x),role='COMMERCIAL',brand_name='Fixture',product_name='Fixture product')
        result=u.call('/reviews/'+x['id']+'/decision',dict(items=[obj],proposal_ids=[x['proposal']['id']],action='EDIT',reason='Fixture'),rev=1)
        return x,j,result
    x,j,first=run(a)
    y,k,second=run(b)
    assert calls==[(0,5000)] and k['measurement']['matched']==1,k
    assert first['occurrence_ids']!=second['occurrence_ids']
    assert y['proposal']['brand_name']=='Fixture'
    assert k['measurement']['reused']=='00:00:05' and k['measurement']['processed']=='00:00:00'
    db=Storage(h/'demo.sqlite3')
    assert not db.db.execute('select * from provider_attempt').fetchall()
    db.db.close()

def test_object_and_ocr_contract():
    class Fake:
        def entries(self):return ['key']
        def revision(self,name):return 'r1'
        def read(self,name,offset,count,revision):
            assert self.revision(name)==revision
            return b'1234'[offset:offset+count]
        def probe(self,name):return {'size':4}
    def read(store:library.ObjectStore):
        name=next(iter(store.entries()))
        return store.read(name,1,2,store.revision(name))
    assert read(Fake())==b'23'
    req=ocr_port.FrameRequest('v1',(0,100),(0,100),(('frame',10),),((0,0,1,1),),('hi',),'original')
    assert req.cache_key('mock','1')!=req.cache_key('mock','2')
    with pytest.raises(Fault):ocr_port.FrameRequest('v1',(0,200),(0,100),(('ref',10),),(),(),'').cache_key('mock','1')

def test_clip_contains_no_next_audio_or_video(monkeypatch):
    import numpy as np
    h,u,root=isolated(monkeypatch)
    file=root/'boundary.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=red:s=160x90:r=25:d=2',
        '-f','lavfi','-i','color=blue:s=160x90:r=25:d=2','-f','lavfi','-i','sine=f=500:d=2:r=48000',
        '-f','lavfi','-i','sine=f=3000:d=2:r=48000','-filter_complex',
        '[0:v][2:a][1:v][3:a]concat=n=2:v=1:a=1[v][a]','-map','[v]','-map','[a]',
        '-c:v','libx264','-threads','1','-c:a','aac',str(file)],check=True)
    library.scan(h,root,0)
    rec=call(u,'/library')['rows'][0]
    m=mark(u,rec,1,2)
    u.call('/submissions',dict(request(rec,m),mode='MANUAL'))
    row=u.call('/reviews')['items'][0]
    res=u.client.get('/api/v3/clip/'+rec['id']+'/'+row['id'])
    assert res.status_code==200
    def decode(options):
        return subprocess.run(['ffmpeg','-v','error','-i','pipe:0',*options,'pipe:1'],
                              input=res.data,capture_output=True,check=True).stdout
    img=np.frombuffer(decode(['-an','-vf','scale=1:1','-pix_fmt','rgb24','-fps_mode','passthrough','-f','rawvideo']),dtype=np.uint8).reshape(-1,3)
    assert len(img)==25 and np.all(img[:,0]>200) and np.all(img[:,2]<50)
    audio=np.frombuffer(decode(['-vn','-ac','1','-ar','16000','-f','f32le']),dtype=np.float32)
    assert 15000<=len(audio)<18000
    fft=np.abs(np.fft.rfft(audio))
    hz=np.fft.rfftfreq(len(audio),1/16000)
    assert fft[(hz>2950)&(hz<3050)].max()<fft[(hz>450)&(hz<550)].max()*.01

def test_discovery_v3_group_and_drafts(monkeypatch):
    h,u,root=isolated(monkeypatch)
    video(root/'nested'/'unknown.mp4',4)
    library.scan(h,root,0)
    s=call(u,'/library')['rows'][0]
    assert s['date'] is None and s['source']=='Unassigned'
    for path in ['/','/logging/','/qc/','/reports/','/imports/','/desk/']:
        assert u.client.get(path).status_code==200
    src=u.call('/sources',dict(name='Example account',platform='Web',code='W1',language='en',timezone='UTC'))
    b=dict(items=[dict(id=s['id'],revision=s['revision'])],source_id=src['id'],folder=True,date='2026-11-04',time='19:00:00')
    call(u,'/assign',b)
    call(u,'/assign',b,412)
    video(root/'nested'/'next.mp4',3)
    library.scan(h,root,0)
    rows=call(u,'/library')['rows']
    assert all(x['source']=='Example account' and x['platform']=='Web' for x in rows)
    assert sum(bool(x.get('recording_start_utc')) for x in rows)==1
    x='/api/v3/draft/'+s['id']+'/new'
    draft=dict(version=s['media_version'],values=dict(note='test'))
    assert u.client.put(x,json=draft,headers={'X-CSRF-Token':u.csrf}).status_code==200
    fresh=User(create_app(h,analysis=True))
    assert fresh.client.get(x).json==draft
    assert not Storage(h/'demo.sqlite3').rows('job')


def test_independent_nested_parent_and_stale_guard(local):
    u,h,r,path=local
    a=mark(u,r,1,5)
    b=mark(u,r,2,4,position_codes=['TB'],regions=[dict(group='top',x=0,y=0,w=.9,h=.18)])
    u.call('/submissions',dict(request(r,a,b),mode='MANUAL'))
    rows=call(u,'/queue')['rows']
    child=next(x for x in rows if x['track']=='OVERLAY')
    parent=next(x for x in rows if x['track']=='MAIN')
    detail=call(u,'/detail/'+child['id'])
    assert detail['links'][0]['relation']=='Separate'
    body=dict(action='PART_OF',parent=parent['id'],reason='Synthetic graphic belongs to main')
    call(u,'/relation/'+child['id'],body,422,1)
    source=u.call('/reviews/'+parent['id'])
    u.call('/reviews/'+parent['id']+'/decision',dict(action='EDIT',items=[dict(correction(source),role='COMMERCIAL')],proposal_ids=[parent['tag']],reason='Synthetic'),rev=1)
    call(u,'/relation/'+child['id'],body,200,1)
    assert call(u,'/queue')['counts'].get('Pending',0)==0
    call(u,'/relation/'+parent['id'],dict(action='REOPEN',reason='Fixture reversal'),409,2)
    call(u,'/relation/'+child['id'],dict(action='REOPEN',reason='Recheck'),200,2)
    assert call(u,'/queue?related=1')['total']==1
    call(u,'/relation/'+parent['id'],dict(action='REOPEN',reason='Fixture reversal'),200,2)
    u.call('/reviews/'+parent['id']+'/decision',dict(action='REJECT',proposal_ids=[parent['tag']],reason='Synthetic'),rev=3)
    call(u,'/relation/'+child['id'],body,422,3)
    assert call(u,'/queue')['counts']['Pending']==1

def test_confirm_entire_union_and_manual_independence(local):
    u,h,r,path=local
    a=mark(u,r,0,4)
    b=mark(u,r,4,8)
    assert call(u,'/estimate/'+r['id'],request(r,a,b))['full']
    assert u.call('/submissions',request(r,a,b),code=409)['error']['code']=='FULL_CONFIRMATION_REQUIRED'
    assert not u.call(path+'/jobs')['items']
    assert not (h/'speech').exists()
    u.call('/submissions',dict(request(r,a,b),mode='MANUAL'))
    assert not worker_once(h)
    assert call(u,'/library')['totals']['analyzed']=='00:00:00'

