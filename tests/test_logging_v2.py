import csv
import io
import json
import pytest
from test_logging_api import (ROOT, setup, video, User, create_app, worker_once,
                              accept, request, correction, mark, Storage)
from digital_content_detection.logging_api import classification as cls
from digital_content_detection.logging_api.contract_v2 import schema
from digital_content_detection.logging_api.core import clock, Fault, parse

FOLDER=ROOT/'contracts/v2'


def example(name):
    return json.loads((FOLDER/'examples'/(name+'.json')).read_text(encoding='utf8'))


def save(u,path,rec,value):
    return u.call(path+'/annotations',dict(value,media_version=rec['media_version']),code=201)


def test_v2_contract_and_edit(setup):
    u,home,rec,path=setup
    assert u.call('/taxonomy')==example('taxonomy')
    assert schema(create_app(home,demo=True))==json.loads((FOLDER/'openapi.json').read_text())
    a,b=[save(u,path,rec,example(n)) for n in ('break','band')]
    assert example('saved').keys()<=b.keys()
    sub=u.call('/submissions',request(rec,a,b))
    assert (sub['summed_duration'],sub['unique_duration'])==('00:03:10','00:03:00')
    worker_once(home)
    r=u.call('/reviews?placement=LB&comparison=MISMATCH')['items'][0]
    assert r['field_comparisons']==example('mismatch')['field_comparisons']
    assert r['manual']['position_codes']==['BB']
    item=correction(r)
    assert item['placement']=='LB'
    for k in cls.LABELS:
        assert item[k]==b[k]
    url='/reviews/'+r['id']+'/decision'
    data=dict(action='EDIT',items=[item],reason='Only the placement changes',proposal_ids=[r['proposal']['id']])
    u.call(url,dict(data,items=[dict(item,sentiment_target=None)]),rev=1,code=422)
    u.call(url,data,rev=1)
    v=User(create_app(home,demo=True))
    reopened=v.call('/reviews/'+r['id'])
    assert reopened['manual']['position_codes']==['BB'] and reopened['final_items'][0]['placement']=='LB'
    assert v.call(path+'/occurrences?ad_category=PRODUCT_BRAND&sentiment=NEUTRAL&sentiment_target=Goldiee')['items'][0]['placement']=='LB'
    assert not v.call(path+'/occurrences?sentiment=null')['items']


@pytest.mark.parametrize('name',['fixture_a','fixture_b','fixture_c'])
def test_v2_fixtures(setup,name):
    u,home,rec,path=setup
    marks=[save(u,path,rec,m) for m in example(name)['marks']]
    if name=='fixture_b':
        sub=u.call('/submissions',request(rec,marks[0]))
        worker_once(home)
        u=User(create_app(home,demo=True))
        assert u.call('/jobs/'+sub['job_ids'][0])['stage']=='NEEDS_NEXT'
        assert not u.call(path+'/occurrences')['items']
        repeated=dict(example(name)['marks'][-1],media_version=rec['media_version'])
        marks.append(u.call(path+'/annotations',repeated,code=200))
        assert marks[-1]['id']==marks[-2]['id']
        for group in [marks[:2],marks[2:3],marks[3:]]:
            u.call('/submissions',request(rec,*group))
    else:
        u.call('/submissions',request(rec,*marks))
    while worker_once(home):
        pass
    for r in u.call('/reviews?state=OPEN')['items']:
        if name=='fixture_c':
            data=dict(action='KEEP_MANUAL',reason='Verify operator classification',proposal_ids=[r['proposal']['id']])
            u.call('/reviews/'+r['id']+'/decision',data,rev=1)
        else:
            accept(u,r)
    rows=User(create_app(home,demo=True)).call(path+'/occurrences')['items']
    if name=='fixture_a':
        assert [r['product_id'] for r in rows]==[None,'P001',None]
        assert sum(parse(r['duration']) for r in rows)==90000
        assert parse(rows[2]['end_time'])-parse(rows[1]['start_time'])==20000
    if name=='fixture_b':
        assert len(rows)==2 and all(r['product_id']=='P001' and r['duration']=='00:00:15' for r in rows)
    if name=='fixture_c':
        assert len(rows)==len(marks)==9
        for m,r in zip(marks,rows):
            assert [r['placement']]==m['position_codes']
            assert all(r[k]==m[k] for k in cls.LABELS)
        assert len(u.call(path+'/occurrences?sentiment=null')['items'])==4
        assert len(u.call(path+'/occurrences?sentiment=NEUTRAL')['items'])==2
        assert len(u.call(path+'/occurrences?surface_code=JERSEY')['items'])==1
        db=Storage(home/'demo.sqlite3')
        assert db.db.execute('SELECT count(*) FROM annotation_position').fetchone()[0]==9
        assert db.db.execute('SELECT count(*) FROM classification_revision WHERE kind="occurrence"').fetchone()[0]==9
        assert not db.db.execute('PRAGMA foreign_key_check').fetchall()
        db.db.close()
        headers=['Ad Position','In-Content Surface','Ad Category','Sentiment','Sentiment Target','Sentiment Evidence']
        out=io.StringIO()
        writer=csv.writer(out)
        writer.writerow(headers)
        writer.writerows([[r[k] for k in ('placement',*cls.LABELS)] for r in rows])
        assert list(csv.reader(io.StringIO(out.getvalue())))[1][3]=='POSITIVE'


def test_v2_validation_and_parent_changes(setup):
    u,home,rec,path=setup
    a=save(u,path,rec,example('band'))
    route='/annotations/'+a['id']
    for patch in [dict(position_codes=['INT','VT']),dict(position_codes=['BAD']),dict(type_codes=['FS']),
                  dict(position_codes=[]),dict(surface_code='LAPTOP'),dict(sentiment_target=''),
                  dict(sentiment='POSITIVE',sentiment_evidence=None),dict(ad_category='other'),
                  dict(type_codes=['UNK','PR']),dict(type_codes=['OT']),dict(taxonomy_version='v1')]:
        assert u.call(route,patch,'PATCH',rev=1,code=422)['error']['fields']
    assert u.call(route)==a
    b=u.call(route,dict(position_codes=['IN_SCENE'],surface_code='JERSEY',sentiment=None),'PATCH',rev=1)
    assert b['sentiment_target'] is None and b['sentiment_evidence'] is None
    c=u.call(route,dict(position_codes=['FS']),'PATCH',rev=2)
    assert c['surface_code'] is None
    for i,p in enumerate(cls.CODES['positions']):
        m=save(u,path,rec,dict(example('band'),position_codes=[p]))
        assert u.call('/annotations/'+m['id'])['position_codes']==[p]
    for tag in cls.CODES['types']:
        assert save(u,path,rec,dict(example('band'),position_codes=[],type_codes=[tag],note='Test'))['type_codes']==[tag]
    u.call(path+'/annotations?placement=invalid',code=422)


def test_v1_upgrade_preserves_history(setup):
    u,home,rec,path=setup
    old=u.call(path+'/annotations',mark(rec,codes=['SB','ST']))
    url='/annotations/'+old['id']
    assert u.call(url)==old
    new=u.call(url,dict(taxonomy_version='v2'),'PATCH',rev=1)
    assert new['position_codes']==['SB'] and new['type_codes']==['ST']
    assert all(new[k] is None for k in cls.LABELS)
    with pytest.raises(Fault):
        cls.patch_mark({},dict(taxonomy_version='v2'),dict(old,type_codes=['future_tag']))
    db=Storage(home/'demo.sqlite3')
    snapshot=db.db.execute('select snapshot from audit where entity=? and revision=1',(old['id'],)).fetchone()
    assert json.loads(snapshot[0])['type_codes']==['SB','ST']
    db.db.close()


def test_mixed_hints_and_dispute(setup):
    u,home,rec,path=setup
    broad=save(u,path,rec,dict(example('break'),sentiment='NEGATIVE',sentiment_target='Other',sentiment_evidence='Warning'))
    main=save(u,path,rec,dict(example('break'),scope='ITEM',position_codes=['FS'],end_time='00:08:35'))
    teaser=save(u,path,rec,dict(example('break'),scope='ITEM',position_codes=['INT'],ad_category='GOVERNMENT',
                               start_time='00:08:35',end_time='00:08:45'))
    u.call('/submissions',request(rec,broad,main,teaser))
    worker_once(home)
    rows=u.call('/reviews')['items']
    assert sorted(r['proposal']['placement'] for r in rows)==['FS','INT','LB']
    assert all(r['proposal']['sentiment']!='NEGATIVE' for r in rows)
    disputed=next(r for r in rows if r['proposal']['placement']=='INT')
    assert disputed['field_comparisons']['ad_category']=='MISMATCH'
    assert disputed['manual']['ad_category']=='GOVERNMENT' and disputed['proposal']['ad_category']=='TEASER'
    assert not u.call(path+'/occurrences')['items']
