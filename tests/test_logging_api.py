import io,json,subprocess,sqlite3
from pathlib import Path
import pytest
from digital_content_detection.logging_api import app,workflow
from digital_content_detection.logging_api.core import BASE,clock,parse,total,uid,Fault,Storage
from digital_content_detection.logging_api.app import create_app,worker_once

ROOT=Path(__file__).resolve().parents[1]
AREA=ROOT/'work/dai/phase1'
META=dict(source_id='src_aaj',input_kind='UPLOAD',title='Recorded test',language='hi',timezone='Asia/Kolkata')
RECT=dict(group='g1',x=0,y=.82,w=1,h=.18)


class User:
    def __init__(self,api,user='demo'):
        self.client=api.test_client()
        res=self.client.post(BASE+'/session',json=dict(email=user+'@demo.local',password=api.config['LOCAL_BOOTSTRAP']))
        assert res.status_code==200
        self.csrf=res.json['csrf_token']

    def call(self,path,data=None,method=None,code=None,rev=None,token=None,file=None,headers=None):
        h={'X-CSRF-Token':self.csrf,'Idempotency-Key':token or uid('key')}
        if rev:
            h['If-Match']=f'"{rev}"'
        kwargs=dict(headers=dict(h,**(headers or {})),method=method or ('POST' if data is not None else 'GET'))
        if file is not None:
            kwargs['data']=dict(file=(io.BytesIO(file),'video.mp4'),metadata=json.dumps(data))
        elif data is not None:
            kwargs['json']=data
        res=self.client.open(BASE+path,**kwargs)
        assert res.status_code==code if code else res.status_code<300,(path,res.status_code,res.get_data()[:200])
        if method=='HEAD':
            assert res.data==b''
            return res.data
        return res.json if res.is_json else res.data


@pytest.fixture(scope='module')
def video():
    out=AREA/uid('test_media')
    out.mkdir(parents=True)
    path=out/'silent.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=64x96:r=2:d=690','-c:v','libx264','-threads','2',str(path)],check=True)
    return path.read_bytes()


@pytest.fixture
def setup(video):
    home=AREA/uid('test')
    api=create_app(home,demo=True)
    u=User(api)
    rec=u.call('/recordings',META,file=video,code=202)
    path='/recordings/'+rec['id']
    u.call(path+'/preview',code=409)
    assert worker_once(home)
    rec=u.call(path)
    assert rec['state']=='READY' and not rec['has_audio'] and rec['height']>rec['width'],rec
    return u,home,rec,path


def mark(rec,start='00:08:15',end='00:11:15',codes=None,**kw):
    return dict(media_version=rec['media_version'],taxonomy_version='v1',scope='CB' if codes is None else 'ITEM',
        type_codes=codes or [],start_time=start,end_time=end,**kw)


def request(rec,*marks):
    return dict(recording_id=rec['id'],items=[dict(annotation_id=m['id'],revision=m['revision']) for m in marks])


def accept(u,r,**kw):
    data=dict(action='ACCEPT_PROPOSAL',proposal_ids=[r['proposal']['id']],reason='Simulated approval')
    return u.call('/reviews/'+r['id']+'/decision',data,rev=r['revision'],**kw)


def test_integration(setup,video):
    u,home,rec,path=setup
    with (home/rec['media_version']/'preview.mp4').open('rb') as preview:
        assert u.call(path+'/preview',headers={'Range':'bytes=0-9'},code=206)==preview.read(10)
    a=u.call(path+'/annotations',dict(mark(rec),type_codes=['FS','LB']),code=201)
    b=u.call(path+'/annotations',mark(rec,'00:08:20','00:08:30',['BB'],regions=[RECT]),code=201)
    assert b['warnings']==['OVERLAPS_BREAK']
    assert len(u.call(path+'/annotations?from=00:08:28&to=00:08:29')['items'])==2
    assert u.call(path+'/annotations?limit=1')['next_cursor']==a['id']
    assert not worker_once(home)
    payload=request(rec,a,b)
    u.call('/submissions',request(rec,a,dict(b,revision=7)),code=412)
    assert u.call('/annotations/'+a['id'])['state']=='SAVED'
    sub=u.call('/submissions',payload,code=202,token='key')
    assert sub['summed_duration']=='00:03:10' and sub['unique_duration']=='00:03:00'
    assert len(sub['job_ids'])==1 and u.call('/submissions',payload,token='key')==sub
    u.call('/submissions',request(rec,a),token='key',code=409)
    assert u.call('/submissions',payload,code=202)['job_ids']==sub['job_ids']
    v=User(create_app(home,demo=True))
    assert worker_once(home)
    results=v.call('/reviews?state=OPEN')['items']
    assert len(results)==3
    band=next(r for r in results if r['comparison']=='MISMATCH')
    assert band['manual']['type_codes']==['BB'] and band['proposal']['placement']=='LB'
    assert len(band['annotation_ids'])==2
    assert v.call('/evidence/'+band['proposal']['evidence_ids'][0])['origin']=='MOCK'
    decision=accept(v,band,token='approve')
    assert accept(v,band,token='approve')==decision
    accept(v,band,code=412)
    for review in results:
        if review!=band:
            accept(v,review)
    assert v.call('/submissions/'+sub['id'])['state']=='COMPLETED'
    assert len(User(create_app(home,demo=True)).call(path+'/occurrences')['items'])==3


def test_fixture_a(setup):
    u,home,rec,path=setup
    fixture=json.loads((ROOT/'contracts/v1/examples/fixture_a.json').read_text())
    marks=[u.call(path+'/annotations',dict(m,media_version=rec['media_version'])) for m in fixture['marks']]
    assert len(marks[1]['regions'])==2 and len({r['group'] for r in marks[1]['regions']})==1
    u.call('/submissions',request(rec,*marks))
    worker_once(home)
    for r in u.call('/reviews')['items']:
        accept(u,r)
    rows=u.call(path+'/occurrences')['items']
    assert len(rows)==3 and [r['product_id'] for r in rows]==[None,'P001',None]
    db=Storage(home/'demo.sqlite3')
    exact=sorted(db.rows('occurrence',rec['id']),key=lambda r:r['_lo'])
    assert total(exact[1:])==dict(summed_duration='00:00:30',unique_duration='00:00:20')
    assert total(exact)['summed_duration']=='00:01:30' and exact[0]['duration']=='00:01:00'
    db.db.close()


def test_fixture_b(setup):
    u,home,rec,path=setup
    fixture=json.loads((ROOT/'contracts/v1/examples/fixture_b.json').read_text())
    opening,continuation,repeat=[dict(m,media_version=rec['media_version']) for m in fixture['marks']]
    first=u.call(path+'/annotations',opening)
    sub=u.call('/submissions',request(rec,first))
    worker_once(home)
    assert u.call('/jobs/'+sub['job_ids'][0])['state']=='WAITING_CONTEXT'
    u=User(create_app(home,demo=True))
    assert not u.call(path+'/occurrences')['items']
    next_part=u.call(path+'/annotations',continuation)
    u.call('/submissions',request(rec,first,next_part))
    worker_once(home)
    for _ in range(2):
        a=u.call(path+'/annotations',repeat)
        u.call('/submissions',request(rec,a))
        worker_once(home)
    for r in u.call('/reviews?state=OPEN')['items']:
        accept(u,r)
    rows=u.call(path+'/occurrences')['items']
    assert len(rows)==2 and all(r['duration']=='00:00:15' and r['product_id']=='P001' for r in rows)


def test_access(setup,video):
    u,home,rec,path=setup
    users= create_app(home,demo=True)
    other=User(users,'other')
    other.call(path,code=404)
    u.call(path,dict(assignees=['tagger','second','viewer']),'PATCH',rev=1)
    viewer=User(users,'viewer')
    viewer.call(path+'/preview',code=403)
    viewer.call(path+'/annotations',mark(rec),code=403)
    tagger=User(users,'tagger')
    a=tagger.call(path+'/annotations',mark(rec))
    p='/annotations/'+a['id']
    User(users,'second').call(p,{'note':'denied'},'PATCH',rev=1,code=403)
    tagger.call(p,dict(note='saved'),'PATCH',rev=1)
    u.call(p,dict(note='stale'),'PATCH',rev=1,code=412)
    tagger.call(p,{},'DELETE',rev=2)
    assert not tagger.call(path+'/annotations')['items']
    mark4=tagger.call(p+'/restore',{},rev=3)
    assert mark4['revision']==4
    sub=tagger.call('/submissions',request(rec,mark4))
    tagger.call(p,{'note':'new'},'PATCH',rev=4)
    worker_once(home)
    assert tagger.call('/jobs/'+sub['job_ids'][0])['state']=='SUPERSEDED'
    tagger.call('/session',{},'DELETE')
    tagger.call(path,code=401)
    u.call('/recordings',META,file=video,code=409)
    second=u.call('/recordings',dict(META,distinct_airing=True),file=video)
    assert second['id']!=rec['id']


def test_clocks_and_validation(setup):
    u,home,rec,path=setup
    f=u.call(path+'/frame?frame_index=1')
    assert f['time']=='00:00:01'
    assert u.call(f['image_url'][len(BASE):]).startswith(b'\xff\xd8')
    u.call(path+'/resume',dict(position=f['time'],frame_ref=f['frame_ref'],speed=2),'PUT')
    assert User(create_app(home,demo=True)).call(path+'/resume')['speed']==2
    a=u.call(path+'/annotations',mark(rec,'00:00:01','00:00:01',['FS'],start_ref=f['frame_ref']))
    # This exact half-second rounds up once, even though both endpoint clocks show 1.
    assert a['subsecond'] and a['duration']=='00:00:00'
    for bad in [dict(start_time='00:12:00'),dict(start_time='00:11:15'),dict(end_time='01:00:00'),
                dict(start_ref=f['frame_ref']),dict(end_ref='fake'),dict(type_codes=['UNK','LB']),
                dict(type_codes=['OT']),dict(regions=[dict(RECT,w=1.1)]),dict(scope='ITEM'),dict(duration=3)]:
        u.call(path+'/annotations',dict(mark(rec),**bad),code=422)
    u.call(path+'/annotations',mark(rec),headers={'X-CSRF-Token':'bad'},code=403)


@pytest.mark.parametrize('bad',['1:2:3','00:61:00','00:00:03.500','90','-01:00:00',90,None,'00:00:30\n'])
def test_invalid_clock(bad):
    with pytest.raises(Fault):
        parse(bad)
    assert clock(parse('27:05:09'))=='27:05:09' and clock(86399500)=='24:00:00'


def test_worker_retry(setup,monkeypatch):
    u,home,rec,path=setup
    a=u.call(path+'/annotations',mark(rec))
    sub=u.call('/submissions',request(rec,a))
    route='/jobs/'+sub['job_ids'][0]
    with monkeypatch.context() as mp:
        mp.setattr(app,'mock',lambda *a:1/0)
        worker_once(home)
    assert u.call(route)['error']['retryable']
    u.call(route+'/retry',{},token='retry')
    worker_once(home)
    assert u.call(route)['state']=='REVIEW_REQUIRED'
    u.call(route+'/retry',{},code=409)

def test_browser_entry_points():
    client=create_app(AREA/uid('test_status'),demo=True).test_client()
    home=client.get('/')
    assert home.status_code==200 and home.mimetype=='text/plain'
    assert BASE in home.text and 'frontend runs separately' in home.text
    icon=client.get('/favicon.ico')
    assert icon.status_code==204 and icon.data==b''
    for url in (BASE,BASE+'/'):
        res=client.get(url)
        assert res.status_code==200 and 'Set-Cookie' not in res.headers
        assert res.json==dict(service='DAI',status='running',api_base=BASE,simulation=True,
                              external_ai=False,session_url=BASE+'/session')
        assert client.head(url).status_code==200
        assert client.post(url).status_code==405
    for url in ('/',BASE,'/favicon.ico'):
        assert client.get(url,headers={'Origin':'https://example.invalid'}).status_code==403
        assert client.get(url,environ_overrides={'REMOTE_ADDR':'192.0.2.1'}).status_code==403
    assert client.get(BASE+'/missing').status_code==404
    assert client.get(BASE+'/session').status_code==401
    assert client.get(BASE+'/recordings').status_code==401


def test_wire_examples_and_access(setup,video):
    u,home,rec,path=setup
    folder=ROOT/'contracts/v1/examples'
    example=lambda k:json.loads((folder/(k+'.json')).read_text(encoding='utf8'))
    from digital_content_detection.logging_api.contract import build
    api=create_app(home,demo=True)
    spec=json.loads((folder.parent/'openapi.json').read_text())
    assert build(api)==spec and sum(len(x) for x in spec['paths'].values())==33
    assert spec['paths']['/']['get']['security']==[]
    assert spec['paths']['/recordings']['get']['security']==[{'cookieAuth':[]}]
    assert '/favicon.ico' not in spec['paths']
    viewer=User(api,'viewer')
    other=User(api,'other')
    assert api.test_client().get(BASE+'/recordings').status_code==401
    assert api.test_client().post(BASE+'/session',json=dict(example('login'),password=api.config['LOCAL_BOOTSTRAP'])).status_code==200
    assert u.call('/session')['workspace_id']=='ws_demo'
    assert len(u.call('/taxonomy?version=v1')['types'])==20
    assert u.call('/taxonomy')['version']=='v2'
    u.call('/sources',dict(code='pub',name='Publisher',platform='WEB',language='en',timezone='UTC'))
    u.call('/recordings',example('upload'),file=b'no',code=415)
    a,b=[u.call(path+'/annotations',dict(example(k),media_version=rec['media_version'])) for k in ('break','band')]
    assert example('saved').keys()<=b.keys()
    sub=u.call('/submissions',request(rec,a,b))
    assert example('queued').keys()<=sub.keys()
    worker_once(home)
    job=u.call('/jobs/'+sub['job_ids'][0])
    assert example('job').keys()<=job.keys()
    review=u.call('/reviews?comparison=MISMATCH')['items'][0]
    assert example('mismatch').keys()<=review.keys()
    ev='/evidence/'+review['proposal']['evidence_ids'][0]
    for resource in [path+'/preview',path+'/frame?at=00:00:00','/annotations/'+a['id'],ev,'/reviews/'+review['id'],
                      '/jobs/'+job['id'],'/submissions/'+sub['id'],path+'/occurrences']:
        other.call(resource,code=404)
    viewer.call(ev,code=403)
    res=u.call('/reviews/'+review['id']+'/decision',dict(example('accept'),proposal_ids=[review['proposal']['id']]),rev=1)
    assert example('resolved').keys()<=res.keys()
    assert u.call('/reviews/'+review['id'])['manual']['type_codes']==['BB']
    assert u.call('/products?brand_id=gold')['items'][0]['id']=='P001'
    assert u.call('/brands?q=Gold')['items'][0]['name']=='Goldiee'


def correction(r):
    return {k:v for k,v in r['proposal'].items() if k not in ('decision','id','subsecond','duration')}


@pytest.mark.parametrize('action',['MERGE','SPLIT','REJECT','KEEP_MANUAL','EDIT'])
def test_decisions(setup,action):
    u,home,rec,path=setup
    a=u.call(path+'/annotations',mark(rec))
    u.call('/submissions',request(rec,a))
    worker_once(home)
    reviews=u.call('/reviews')['items']
    first,second=sorted([r for r in reviews if r['proposal']['track']=='MAIN'],key=lambda r:r['proposal']['start_time'])
    band=next(r for r in reviews if r['proposal']['track']=='OVERLAY')
    if action=='KEEP_MANUAL':
        b=u.call(path+'/annotations',mark(rec,'00:00:30','00:00:35',['BB']))
        u.call('/submissions',request(rec,b))
        worker_once(home)
        first=u.call('/reviews?comparison=MISMATCH')['items'][0]
    url='/reviews/'+first['id']+'/decision'
    proposal=correction(first)
    data=dict(action=action,reason='checked',proposal_ids=[first['proposal']['id']])
    if action=='SPLIT':
        data.update(items=[dict(proposal,end_time='00:08:22'),dict(proposal,start_time='00:08:22')])
    if action=='MERGE':
        u.call(url,dict(data,proposal_ids=data['proposal_ids']+[band['proposal']['id']],items=[proposal]),rev=1,code=422)
        data['proposal_ids'].append(second['proposal']['id'])
        data.update(items=[dict(proposal,end_time=second['proposal']['end_time'])])
    if action=='EDIT':
        for wrong in [dict(duration='20'),dict(evidence_ids=['fake']),dict(end_time='00:09:30'),dict(product_id='P002')]:
            u.call(url,dict(data,items=[dict(proposal,**wrong)]),rev=1,code=422)
        data.update(items=[dict(proposal,role='EDITORIAL')])
    result=u.call(url,data,rev=1)
    assert len(result['occurrence_ids'])=={'SPLIT':2,'REJECT':0}.get(action,1)
    if action=='KEEP_MANUAL':
        assert u.call(path+'/occurrences')['items'][0]['placement']=='BB'


def test_snapshot_and_restore(setup):
    from digital_content_detection.logging_api.maintenance import snapshot,PostgresPlan
    u,home,rec,path=setup
    old=home.relative_to(AREA)/'demo.sqlite3'
    backup=home.relative_to(AREA)/'copy.sqlite3'
    restored=home.relative_to(AREA)/'reopened.sqlite3'
    assert snapshot(old,backup)==snapshot(backup,restored)
    with pytest.raises(FileExistsError):
        snapshot(backup,old)
    with pytest.raises(ValueError):
        snapshot(backup,'../pilot.sqlite3')
    assert PostgresPlan.sql()==(ROOT/'src/digital_content_detection/logging_api/001.postgresql.sql').read_text()


def test_excel_display_contract():
    from openpyxl import load_workbook
    source=ROOT/'templates/Template.xlsx'
    book=load_workbook(source)
    sheet=book['expressreport']
    labels=[cell.value for cell in sheet[1]]
    assert len(labels)==32 and labels[22:24]==['Duration (HH:MM:SS)','Duration (seconds)']
    for col in [23,24]:
        c=sheet.cell(2,col)
        c.value=parse('27:05:09')/86400000
        c.number_format='[hh]:mm:ss'
    output=io.BytesIO()
    book.save(output)
    reopened=load_workbook(output)['expressreport']
    assert [cell.value for cell in reopened[1]]==labels
    for col in [23,24]:
        c=reopened.cell(2,col)
        assert c.number_format=='[hh]:mm:ss' and clock(int(c.value.total_seconds()*1000))=='27:05:09'


def test_invalid_media(setup):
    u,home,rec,path=setup
    bad=u.call('/recordings',META,file=b'1234ftyp' + b'0'*100)
    worker_once(home)
    assert u.call('/recordings/'+bad['id'])['state']=='FAILED'
    u.call('/recordings/'+bad['id']+'/annotations',mark(bad),code=409)
    with pytest.raises(RuntimeError):
        create_app(home)
    with pytest.raises(ValueError):
        create_app(ROOT.parent,demo=True)

def test_same_mark_two_editors_and_bad_json(setup):
    u,home,rec,path=setup
    a=u.call(path+'/annotations',mark(rec))
    route='/annotations/'+a['id']
    user2=User(create_app(home,demo=True))
    u.call(route,dict(note='new'),'PATCH',rev=1)
    user2.call(route,dict(note='other'),'PATCH',rev=1,code=412)
    assert user2.call(route)['note']=='new'
    u.call(path+'/annotations',dict(mark(rec),regions=[dict(RECT,w=float('nan'))]),code=422)


def test_missing_context_and_variant_conflict(setup):
    u,home,rec,path=setup
    m=u.call(path+'/annotations',mark(rec,'00:01:55','00:02:00',['FS'],incomplete=True))
    u.call('/submissions',request(rec,m))
    worker_once(home)
    b=u.call(path+'/annotations',mark(rec,'00:02:01','00:02:10',['FS']))
    u.call('/submissions',request(rec,m,b),code=409)
    assert not u.call(path+'/occurrences')['items']
    u.call('/submissions',request(rec,b))
    worker_once(home)
    rev=u.call('/reviews')['items'][0]
    item=correction(rev)
    u.call('/reviews/'+rev['id']+'/decision',dict(action='EDIT',proposal_ids=[rev['proposal']['id']],
       reason='Variant requires matching identity',items=[dict(item,product_id='P002')]),rev=1,code=422)


def test_clipped_frames_and_duplicate_approval(setup,video):
    u,home,rec,path=setup
    second=u.call('/recordings',dict(META,distinct_airing=True),file=video)
    worker_once(home)
    frame=u.call(path+'/frame?frame_index=2')
    u.call('/recordings/'+second['id']+'/annotations',mark(second,'00:00:01','00:00:02',['FS'],start_ref=frame['frame_ref']),code=422)
    approved=[]
    for obj in [rec,second]:
        p='/recordings/'+obj['id']
        mark1=u.call(p+'/annotations',mark(obj,'00:00:01','00:00:05',['FS']))
        u.call('/submissions',request(obj,mark1))
        worker_once(home)
        rev=u.call('/reviews?state=OPEN')['items'][0]
        accept(u,rev)
        approved.append(u.call(p+'/occurrences')['items'][0])
    assert approved[0]['id']!=approved[1]['id']
    assert all(x['product_id']=='P001' for x in approved)


def test_touching_breaks_and_validation_fields(setup):
    u,home,rec,path=setup
    a=u.call(path+'/annotations',mark(rec,'00:00:00','00:00:15'))
    b=u.call(path+'/annotations',mark(rec,'00:00:15','00:00:30'))
    sub=u.call('/submissions',request(rec,b,a))
    assert len(sub['job_ids'])==2
    assert u.call('/jobs/'+sub['job_ids'][0])['inputs'][0]['annotation_id']==a['id']
    error=u.call(path+'/annotations',mark(rec,'00:12:00','00:12:01'),code=422)
    assert 'start_time' in error['error']['fields']
    assert worker_once(home) and worker_once(home)
    assert len(u.call('/reviews')['items'])==4


def test_ranges_and_permissions_after_reassignment(setup):
    u,home,rec,path=setup
    api=create_app(home,demo=True)
    u.call(path,dict(assignees=['reviewer','tagger']),'PATCH',rev=1)
    tagger=User(api,'tagger')
    reviewer=User(api,'reviewer')
    payload=dict(mark(rec,'00:00:10','00:01:10'),scope='RANGE',note='आज ऑफर खत्म होगा | Aaj offer khatam hoga | English')
    a=tagger.call(path+'/annotations',payload,token='save')
    assert tagger.call('/annotations/'+a['id'])['note']==payload['note']
    reviewer.call(path+'/annotations',payload,code=403)
    tagger.call('/submissions',request(rec,a))
    worker_once(home)
    r=reviewer.call('/reviews')['items'][0]
    ev='/evidence/'+r['proposal']['evidence_ids'][0]
    assert reviewer.call(ev)['transcript'] is None
    assert reviewer.call(ev)['time_basis']=='RECORDING'
    accept(reviewer,r)
    u.call(path,dict(assignees=[]),'PATCH',rev=2)
    reviewer.call(ev,code=403)
    tagger.call(path+'/annotations',payload,token='save',code=403)
    reviewer.call(path+'/preview',method='HEAD',code=403)


def test_real_unsupported_codec(setup):
    u,home,rec,path=setup
    target=home/'mjpeg.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=80x64:r=2:d=2',
                    '-c:v','mjpeg','-threads','1',str(target)],check=True)
    second=u.call('/recordings',META,file=target.read_bytes(),code=202)
    assert worker_once(home)
    failed=u.call('/recordings/'+second['id'])
    assert failed['state']=='FAILED' and failed['preview_url'] is None


def test_two_items_inside_break_and_unmarked_band(setup):
    u,home,rec,path=setup
    source=json.loads((home/rec['media_version']/'source_pts.json').read_text())
    assert source['time_base'] and len(source['presentation_ticks'])==1380
    marks=[u.call(path+'/annotations',m) for m in (
        mark(rec,'00:00:00','00:00:40'),
        mark(rec,'00:00:00','00:00:15',['FS']),
        mark(rec,'00:00:15','00:00:40',['FS']))]
    sub=u.call('/submissions',request(rec,*marks))
    assert len(sub['job_ids'])==1 and worker_once(home)
    reviews=u.call('/reviews')['items']
    assert sorted(r['proposal']['placement'] for r in reviews)==['FS','FS','LB']
    assert all(marks[0]['id'] in r['annotation_ids'] for r in reviews)
    for r in reviews:
        accept(u,r)
    assert len(u.call(path+'/occurrences')['items'])==3
