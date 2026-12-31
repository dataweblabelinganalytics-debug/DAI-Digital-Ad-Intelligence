import csv
from datetime import timedelta
import io
import hashlib
from openpyxl import load_workbook
from test_logging_api import setup, video, User, create_app, worker_once, request, uid, BASE
from test_offline_analysis import local
from digital_content_detection.logging_api.reporting import express, TEMPLATE


def manual(u,rec,path,place='FS',**extra):
    body=dict(taxonomy_version='v2',position_codes=[place],type_codes=[],scope='ITEM',
              media_version=rec['media_version'],start_time='00:00:01',end_time='00:00:07')
    a=u.call(path+'/annotations',dict(body,**extra))
    if a['state']=='SUBMITTED':
        # A deliberate reanalysis needs a new revision. Duplicate saves now return the current mark.
        a=u.call('/annotations/'+a['id'],{'note':'Deliberate replay'},'PATCH',rev=a['revision'])
    sub=u.call('/submissions',dict(request(rec,a),mode='MANUAL'))
    job=u.call('/jobs/'+sub['job_ids'][0])
    assert job['state']=='REVIEW_REQUIRED' and job['stage']=='MANUAL'
    return u.call('/reviews/'+job['review_ids'][0])


def confirm(u,r,**extra):
    p=r['proposal']
    item={k:v for k,v in p.items() if k not in ('decision','subsecond','id','duration')}
    item.update(role='COMMERCIAL',brand_name='Example')
    item.update(extra)
    d=dict(action='EDIT',proposal_ids=[p['id']],reason='Confirmed manually',items=[item])
    return u.call('/reviews/'+r['id']+'/decision',d,rev=r['revision'])


def test_manual_reports(local):
    u,home,rec,path=local
    r=manual(u,rec,path,ad_category='TEASER')
    pid=u.call('/products',dict(brand_name='Example',product_name='Example A',reason='fixture'))['id']
    confirm(u,r,product_id=pid,product_name='Example A',ad_category='PRODUCT_BRAND')
    confirm(u,manual(u,rec,path,'BB',end_time='00:00:05'),brand_name='=INJECTION')
    url='/analytics?recording_ids='+rec['id']
    data=u.call(url)
    assert data['verified_count']==2 and not data['simulation']
    assert data['totals']==dict(marked_time='00:00:10',unique_selected_time='00:00:06',
        summed_ad_time='00:00:10',any_ad_visible='00:00:06',main_track_coverage='00:00:06')
    assert u.call(url+'&placement=FS&sentiment=null&product_id='+pid)['verified_count']==1
    assert u.call(url+'&sentiment=NEUTRAL')['verified_count']==0
    assert u.call(url+'&from=00:00:03&to=00:00:05')['totals']['summed_ad_time']=='00:00:04'
    key=uid('key')
    payload=dict(recording_ids=[rec['id']],format='AUDIT_CSV',coverage_scope='FULL_RECORDING')
    report=u.call('/reports',payload,token=key,code=202)
    assert u.call('/reports',payload,token=key)['id']==report['id']
    assert report['coverage_scope']=='PARTIAL'
    endpoint='/reports/'+report['id']
    u.call(endpoint+'/download',code=409)
    other=User(create_app(home,analysis=True),'other')
    other.call(endpoint,code=404)
    viewer=User(create_app(home,analysis=True),'viewer')
    viewer.call(url,code=403)
    viewer.call(endpoint,code=403)
    viewer.call('/reports',payload,code=403)
    assert worker_once(home)
    final=u.call(endpoint)
    assert final['state']=='READY',final.get('error')
    blob=u.call(endpoint+'/download')
    assert hashlib.sha256(blob).hexdigest()==final['sha256']
    rows=list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'))))
    assert len(rows)==2 and rows[1]['Brand']=="'=INJECTION"
    assert rows[0]['Operator Ad Category']==rows[0]['Proposed Ad Category']=='TEASER'
    assert rows[0]['Ad Category']=='PRODUCT_BRAND' and rows[0]['Product ID']==pid
    out=u.call('/reports',dict(payload,format='EXPRESS_XLSX'))
    assert worker_once(home)
    book=load_workbook(io.BytesIO(u.call('/reports/'+out['id']+'/download')))
    sheet=book['expressreport']
    assert sheet['X2'].value==sheet['W2'].value==timedelta(seconds=6)
    assert sheet['F3'].data_type=='s'
    assert u.call('/ops/status')['queues']['report']['READY']==2
    assert len(u.call(path+'/jobs')['items'])==2


def test_qa(setup):
    u,home,rec,path=setup
    r=manual(u,rec,path)
    body=dict(recording_ids=[rec['id']],format='AUDIT_CSV')
    u.call('/reports',body,code=422)
    u.call('/reports',dict(body,qa=True,approved_for_viewers=True),code=422)
    out=u.call('/reports',dict(body,qa=True,include_unresolved=True))
    assert out['verified_count']==0 and out['unresolved_export_count']==1
    assert worker_once(home)
    raw=u.call('/reports/'+out['id']+'/download')
    assert b'OPEN,True' in raw
    assert b'/desk/desk.js' in u.client.get('/desk/').data
    assert u.client.get('/desk/desk.css').status_code==200
    assert u.client.get('/desk/hidden').status_code==404


def test_elapsed_xlsx():
    original=TEMPLATE.read_bytes()
    data=express(dict(_rows=[dict(role='COMMERCIAL',source='Fixture',language='hi',source_code='TEST',
                  start_time='00:00:00',end_time='27:05:09',duration='27:05:09')]))
    sheet=load_workbook(io.BytesIO(data))['expressreport']
    assert [x.value for x in sheet[1]]==[x.value for x in load_workbook(io.BytesIO(original))['expressreport'][1]]
    for k in ('V2','W2','X2'):
        assert sheet[k].value==timedelta(hours=27,minutes=5,seconds=9)
        assert sheet[k].number_format=='[hh]:mm:ss'
    assert TEMPLATE.read_bytes()==original


def test_transactional_mapping_and_replay(local):
    u,home,rec,path=local
    review=manual(u,rec,path)
    p=review['proposal']
    item={k:v for k,v in p.items() if k not in ('decision','subsecond','id','duration')}
    item.update(role='COMMERCIAL',brand_name='My Brand',product_name='My product',track='AUDIO')
    body=dict(action='EDIT',proposal_ids=[p['id']],items=[item],confirm_product=True,reason='Test mapping')
    url='/reviews/'+review['id']+'/decision'
    assert u.call(url,body,rev=1,code=422)['error']['code']=='TRACK_CONFLICT'
    assert not u.call('/products')['items'] and not u.call('/brands')['items']
    item.update(track='MAIN')
    first=u.call(url,body,rev=1)
    assert len(u.call('/products')['items'])==1
    again=manual(u,rec,path)
    assert again['previous_decision']['occurrence_ids']==first['occurrence_ids']
    url='/reviews/'+again['id']+'/decision'
    u.call(url,dict(action='REJECT',proposal_ids=[again['proposal']['id']],reason='contradiction'),rev=1,code=409)
    body.update(proposal_ids=[again['proposal']['id']])
    item.update(brand_name='MY BRAND',product_name='my Product',evidence_ids=again['proposal']['evidence_ids'])
    assert u.call(url,body,rev=1)['occurrence_ids']==first['occurrence_ids']
    assert len(u.call(path+'/occurrences')['items'])==1
    rejected=manual(u,rec,path,'BB')
    u.call('/reviews/'+rejected['id']+'/decision',dict(action='REJECT',reason='No ad',
        proposal_ids=[rejected['proposal']['id']]),rev=1)
    replay=manual(u,rec,path,'BB')
    assert replay['previous_decision']['action']=='REJECT'
    fixed=dict(item,track='OVERLAY',placement='BB',evidence_ids=replay['proposal']['evidence_ids'])
    u.call('/reviews/'+replay['id']+'/decision',dict(body,items=[fixed],proposal_ids=[replay['proposal']['id']]),rev=1,code=409)


def test_clipped_window_and_restore(local):
    from digital_content_detection.logging_api.bundle import copy_profile,folder
    import pytest
    u,home,rec,path=local
    confirm(u,manual(u,rec,path,'BB',start_time='00:00:00',end_time=rec['duration'],end_ref=rec['eof_ref']))
    info=u.call('/analytics?recording_ids='+rec['id']+'&coverage_scope=FULL_RECORDING')
    assert info['coverage_scope']=='PARTIAL'
    spec={'recording_ids':[rec['id']],'format':'AUDIT_CSV','from':'00:00:03','to':'00:00:05'}
    out=u.call('/reports',spec)
    assert worker_once(home)
    link='/reports/'+out['id']+'/download'
    blob=u.call(link)
    row=next(csv.DictReader(io.StringIO(blob.decode('utf-8-sig'))))
    assert row['Duration']==out['totals']['any_ad_visible']=='00:00:02'
    assert row['Full airing duration']==rec['duration']
    alt=u.call('/reports',dict(spec,format='EXPRESS_XLSX'))
    assert worker_once(home)
    sheet=load_workbook(io.BytesIO(u.call('/reports/'+alt['id']+'/download')))['expressreport']
    assert sheet['X2'].value==sheet['W2'].value==timedelta(seconds=2)
    backup,restore=uid('archive'),uid('restored')
    a=copy_profile('backup',home.name,backup)
    b=copy_profile('restore',backup,restore)
    assert a==b
    v=User(create_app(folder(restore),analysis=True))
    assert v.call(link)==blob
    assert v.call(path+'/preview',headers={'Range':'bytes=0-31'},code=206)==u.call(path+'/preview',headers={'Range':'bytes=0-31'},code=206)
    with pytest.raises(FileExistsError):
        copy_profile('restore',backup,restore)
    with pytest.raises(ValueError):
        folder('../outside')
    with (folder(backup)/'reports'/'extra.csv').open('xb') as f:
        f.write(b'unexpected')
    with pytest.raises(ValueError,match='integrity'):
        copy_profile('restore',backup,uid('unexpected'))


def test_qa_placement_totals(setup):
    import json
    from test_logging_api import ROOT,accept
    u,home,rec,path=setup
    fixture=json.loads((ROOT/'contracts/v2/examples/fixture_a.json').read_text())
    marks=[u.call(path+'/annotations',dict(m,media_version=rec['media_version'])) for m in fixture['marks']]
    u.call('/submissions',request(rec,*marks))
    while worker_once(home):
        pass
    for r in u.call('/reviews?state=OPEN')['items']:
        accept(u,r)
    result=u.call('/analytics?recording_ids='+rec['id'])
    assert result['simulation'] and result['verified_count']==3
    assert result['totals']['main_track_coverage']=='00:01:00'
    assert result['totals']['summed_ad_time']=='00:00:30'
    assert result['totals']['any_ad_visible']=='00:00:20'


def test_relay_refuses_unapproved_or_unbounded():
    import pytest
    from digital_content_detection.logging_api.capture import capture
    for args in [(52412,5,False),(80,1,True),(50001,9999,True)]:
        with pytest.raises(ValueError):
            capture(*args)


def test_worker_and_cold_backup_exclusion(local):
    import pytest
    from digital_content_detection.logging_api.bundle import exclusive,copy_profile
    _,home,_,_=local
    with exclusive(home):
        with pytest.raises(RuntimeError,match='already running'):
            copy_profile('backup',home.name,uid('blocked'))
    with exclusive(home):
        pass


def test_replay_preserves_split(local):
    u,home,rec,path=local
    r=manual(u,rec,path)
    p=r['proposal']
    item={k:v for k,v in p.items() if k not in ('decision','subsecond','id','duration')}
    item.update(role='COMMERCIAL')
    original=u.call('/reviews/'+r['id']+'/decision',dict(action='SPLIT',reason='Two items',
        proposal_ids=[p['id']],items=[dict(item,end_time='00:00:04'),dict(item,start_time='00:00:04')]),rev=1)
    assert len(original['occurrence_ids'])==2
    repeat=manual(u,rec,path)
    kept=u.call('/reviews/'+repeat['id']+'/decision',dict(action='PRESERVE_PRIOR',reason='Already reviewed',
        proposal_ids=[repeat['proposal']['id']]),rev=1)
    assert kept['occurrence_ids']==original['occurrence_ids']
    assert u.call('/jobs/'+repeat['job_id'])['state']=='COMPLETED'
    assert u.call('/analytics?recording_ids='+rec['id'])['verified_count']==2


def test_partial_replay_stays_merged(local):
    u,home,rec,path=local
    marks=[]
    for start,end,place in [(1,4,'FS'),(4,7,'FS'),(1,7,'BB')]:
        marks.append(u.call(path+'/annotations',dict(scope='ITEM',media_version=rec['media_version'],
            taxonomy_version='v2',position_codes=[place],type_codes=[],start_time=f'00:00:0{start}',end_time=f'00:00:0{end}')))
    sub=u.call('/submissions',dict(request(rec,*marks),mode='MANUAL'))
    assert len(sub['job_ids'])==1
    reviews=u.call('/reviews?state=OPEN')['items']
    confirm(u,next(r for r in reviews if r['proposal']['placement']=='BB'))
    a,b=sorted((r for r in reviews if r['proposal']['placement']=='FS'),key=lambda r:r['proposal']['start_time'])
    item={k:v for k,v in a['proposal'].items() if k not in ('decision','subsecond','id','duration')}
    item.update(role='COMMERCIAL',end_time='00:00:07',evidence_ids=item['evidence_ids']+b['proposal']['evidence_ids'])
    merged=u.call('/reviews/'+a['id']+'/decision',dict(action='MERGE',reason='Same ad',
        proposal_ids=[a['proposal']['id'],b['proposal']['id']],items=[item]),rev=1)
    repeat=manual(u,rec,path,end_time='00:00:04')
    kept=u.call('/reviews/'+repeat['id']+'/decision',dict(action='PRESERVE_PRIOR',reason='Keep complete ad',
        proposal_ids=[repeat['proposal']['id']]),rev=1)
    assert kept['occurrence_ids']==merged['occurrence_ids']
    assert u.call('/jobs/'+repeat['job_id'])['state']=='COMPLETED'
    assert len(u.call(path+'/occurrences')['items'])==2
