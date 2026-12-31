"""Isolated desk fixtures for comparison exports. No operator data or provider traffic."""
import csv
import io
import json
from openpyxl import load_workbook

from test_logging_api import META, User, create_app, worker_once, request, correction
from test_offline_analysis import local
from test_phase3 import manual, confirm
from test_platform_qc import decision
from digital_content_detection.logging_api import analysis_worker, matching
from digital_content_detection.logging_api.reporting import TEMPLATE


def download(u, home, ids, fmt, **filters):
    body = dict(recording_ids=ids, format=fmt, **filters)
    report = u.call('/reports', body)
    assert u.call('/reports', body)['id'] == report['id']
    if report['state'] == 'QUEUED':
        assert worker_once(home)
    ready = u.call('/reports/' + report['id'])
    assert ready['state'] == 'READY', ready.get('error')
    assert u.call('/reports', body)['id'] == report['id']
    response = u.client.get(ready['download_url'])
    assert response.status_code == 200 and ready['filename'] in response.headers['Content-Disposition']
    data = response.data
    assert data == u.client.get(ready['download_url']).data
    if fmt.endswith('_CSV'):
        assert ready['filename'].endswith('.csv')
        return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
    return load_workbook(io.BytesIO(data))


def rows(book, title):
    header, *records = book[title].values
    return [dict(zip(header, row)) for row in records]


def test_original_evidence_and_exclusive_final_counts(local, monkeypatch):
    u, home, rec, path = local
    ids = [rec['id']]
    template = TEMPLATE.read_bytes()
    # Mock just the detector output and evidence on this synthetic file.
    def fixture_candidates(marks, packet, base):
        return [(i*2000, (i+1)*2000, 'FS', 'COMMERCIAL', marks[0],
                 ['Test fixture'], 'HIGH_CONFIDENCE') for i in range(4)]
    original = matching.fingerprint
    def evidence(*args):
        sig, ev = original(*args)
        ev.update(transcript='Original words', ocr_text=['Original graphic'])
        return sig, ev
    monkeypatch.setattr(analysis_worker, 'candidates', fixture_candidates)
    monkeypatch.setattr(matching, 'fingerprint', evidence)
    mark = u.call(path+'/annotations', dict(scope='RANGE', media_version=rec['media_version'],
        taxonomy_version='v2', position_codes=[], type_codes=[], start_time='00:00:00', end_time='00:00:08'))
    u.call('/submissions', request(rec, mark),code=409)
    u.call('/submissions', request(rec, mark),headers={'X-Confirm-Full':'YES'})
    assert worker_once(home)
    proposals = sorted(u.call('/reviews')['items'], key=lambda r:r['proposal']['start_time'])
    a, b, c, d = proposals
    before = download(u, home, ids, 'BEFORE_QC')
    initial = rows(before, 'Proposals')
    assert len(initial) == 4
    assert all('Original words' in row['Transcript'] and 'Original graphic' in row['OCR'] for row in initial)
    summary = '/reports/qc-summary?recording_ids=' + rec['id']
    assert u.call(summary)['pending_count'] == u.call(summary)['python_count'] == 4
    confirm(u, a, brand_name=None)  # Desk EDIT with no changed fields.
    pid = u.call('/products', dict(brand_name='Example', product_name='Pack', reason='Fixture'))['id']
    confirm(u, b, product_id=pid, product_name='Pack', ad_category='PRODUCT_BRAND')
    decision(u, c, 'REJECT', 'Unrelated graphic')
    u = User(create_app(home, analysis=True))
    result = u.call(summary)
    assert [result[k+'_count'] for k in ('python','approved','corrected','rejected','pending')] == [4,1,1,1,1]
    assert initial == rows(download(u, home, ids, 'BEFORE_QC'), 'Proposals')
    after = download(u, home, ids, 'AFTER_QC')
    assert len(after['expressreport'][1]) == 32 and after['expressreport'].max_row == 3
    for r, title in zip(proposals, ['Approved','Corrected','Rejected','Pending']):
        row, = rows(after, title)
        assert row['Tag_ID'] == r['proposal']['id'] and row['Recording_ID'] == rec['id']
    fixed, = rows(after, 'Corrected')
    assert fixed['Product_ID'] == pid and fixed['Creative_ID'] and fixed['Product'] == 'Pack'
    assert rows(after, 'Rejected')[0]['Decision_reason'] == 'Unrelated graphic'
    raw_csv = download(u, home, ids, 'BEFORE_QC_CSV')
    final_csv = download(u, home, ids, 'AFTER_QC_CSV')
    assert {r['Tag_ID'] for r in raw_csv if r['Section']=='Proposals'} == {r['Tag_ID'] for r in initial}
    assert {r['Section'] for r in final_csv} == {'Approved','Corrected','Pending','Rejected','QC_History'}
    assert [r['Decision_reason'] for r in final_csv if r['Section']=='Rejected'] == ['Unrelated graphic']
    assert len(u.call(path+'/occurrences')['items']) == 2
    assert TEMPLATE.read_bytes() == template
    User(create_app(home, analysis=True), 'viewer').call(summary, code=403)


def test_filters_apply_to_both_files_and_summary(local):
    u, home, rec, path = local
    manual(u, rec, path)
    other = u.call('/recordings', dict(META, distinct_airing=True,
        recording_start_utc='2026-03-10T20:00:00Z'), file=(home/'synthetic.mp4').read_bytes())
    assert worker_once(home)
    other = u.call('/recordings/'+other['id'])
    confirm(u, manual(u, other, '/recordings/'+other['id']))
    ids = [rec['id'],other['id']]
    dates = dict(date_from='2026-03-11',date_to='2026-03-11')
    query = '/reports/qc-summary?'+'&'.join('recording_ids='+v for v in ids)
    stats = u.call(query+'&date_from=2026-03-11&date_to=2026-03-11')
    assert stats['recording_ids']==[other['id']] and stats['corrected_count']==1 and stats['python_count']==0
    assert not u.call(query+'&date_to=2026-03-10')['recording_ids']
    for fmt in ('BEFORE_QC','AFTER_QC','BEFORE_QC_CSV','AFTER_QC_CSV'):
        data = download(u,home,ids,fmt,**dates)
        entries = data if fmt.endswith('_CSV') else rows(data,'Sources')
        assert {row['Recording_ID'] for row in entries} == {other['id']}
        u.call('/reports',dict(format=fmt,recording_ids=ids,date_from='2026-04-31'),code=422)
    u.call(query+'&date_from=2026-03-11&date_to=2026-03-10',code=422)


def test_split_merge_tag_relationships(local):
    u,home,rec,path = local
    marks=[]
    for start,end,place in [(1,4,'FS'),(4,7,'FS'),(1,7,'BB')]:
        marks.append(u.call(path+'/annotations',dict(scope='ITEM',media_version=rec['media_version'],
            taxonomy_version='v2',position_codes=[place],type_codes=[],start_time=f'00:00:0{start}',end_time=f'00:00:0{end}')))
    u.call('/submissions',dict(request(rec,*marks),mode='MANUAL'))
    reviews = u.call('/reviews?state=OPEN')['items']
    band = next(r for r in reviews if r['proposal']['placement']=='BB')
    item = dict(correction(band),role='COMMERCIAL')
    split = u.call('/reviews/'+band['id']+'/decision',dict(action='SPLIT',reason='Two items',
        proposal_ids=[band['proposal']['id']],items=[dict(item,end_time='00:00:04'),dict(item,start_time='00:00:04')]),rev=1)
    a,b = sorted((r for r in reviews if r['proposal']['placement']=='FS'),key=lambda r:r['proposal']['start_time'])
    parents = [a['proposal']['id'], b['proposal']['id']]
    merged = dict(correction(a),role='COMMERCIAL',end_time='00:00:07',
                  evidence_ids=a['proposal']['evidence_ids']+b['proposal']['evidence_ids'])
    u.call('/reviews/'+a['id']+'/decision',dict(action='MERGE',reason='One item',
        proposal_ids=parents,items=[merged]),rev=1)
    book = download(u,home,[rec['id']],'AFTER_QC')
    final = rows(book,'Corrected')
    assert len(final)==3 and not rows(book,'Approved')
    assert {x['Occurrence_ID'] for x in final if x['Tag_ID']==band['proposal']['id']}==set(split['occurrence_ids'])
    assert sum(set(json.loads(x['Tag_IDs']))==set(parents) for x in final)==1
    assert book['expressreport'].max_row==4
    assert {x['Action'] for x in rows(book,'QC_History')} >= {'MERGE','SPLIT'}


def test_empty_recording_and_non_ad(local):
    u,home,rec,path = local
    ids=[rec['id']]
    initial=download(u,home,ids,'BEFORE_QC')
    assert initial['Proposals'].max_row==1 and 'Tag_ID' in list(initial['Proposals'].values)[0]
    assert not download(u,home,ids,'AFTER_QC_CSV')
    r=manual(u,rec,path,place='IN_SCENE')
    confirm(u,r,track='MAIN',role='EDITORIAL',brand_name=None)
    book=download(u,home,ids,'AFTER_QC')
    assert not rows(book,'Approved') and not rows(book,'Corrected')
    assert len(rows(book,'Other_verified'))==1
    assert len(rows(book,'Verified_IDs'))==1
    assert u.call('/reports/qc-summary?recording_ids='+rec['id'])['corrected_count']==1
