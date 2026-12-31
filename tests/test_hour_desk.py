"""Isolated desk regressions. Never read or submit to an operator profile."""
from test_offline_analysis import local
from test_logging_api import request,worker_once
from digital_content_detection.logging_api.segment_evidence import describe


def test_remove_submitted_mark_and_restore_without_reviving_stale_review(local):
    u,home,rec,path=local
    marks=[u.call(path+'/annotations',dict(taxonomy_version='v2',scope='CB',
        media_version=rec['media_version'],position_codes=['FS'],type_codes=[],
        start_time=start,end_time=end)) for start,end in
        [('00:00:00','00:00:03'),('00:00:04','00:00:07')]]
    ids=u.call('/submissions',request(rec,*marks))['job_ids']
    assert len(ids)==2 and worker_once(home) and worker_once(home)
    mark=marks[0]
    jobs=u.call(path+'/jobs')['items']
    job=next(j for j in jobs if j['inputs'][0]['annotation_id']==mark['id'])
    assert job['state']=='REVIEW_REQUIRED' and job['review_ids']
    pending=lambda: {r['id'] for r in u.call('/reviews?state=OPEN')['items']}
    before=pending()
    assert set(job['review_ids']) < before
    url='/annotations/'+mark['id']
    deleted=u.call(url,{},'DELETE',rev=mark['revision'])
    assert deleted['state']=='DELETED' and u.call('/jobs/'+job['id'])['state']=='SUPERSEDED'
    assert [m['id'] for m in u.call(path+'/annotations')['items']]==[marks[1]['id']]
    assert pending()==before-set(job['review_ids'])
    restored=u.call(url+'/restore',{},rev=deleted['revision'])
    assert restored['state']=='SAVED' and restored['start_time']==mark['start_time']
    assert pending()==before-set(job['review_ids'])
    assert u.call('/submissions',request(rec,restored))['job_ids'][0] not in ids


def test_break_evidence_and_no_manual_false_positive(local):
    u,home,rec,path=local
    m=u.call(path+'/annotations',dict(taxonomy_version='v2',scope='CB',media_version=rec['media_version'],
             position_codes=['FS','BB'],type_codes=[],start_time='00:00:01',end_time='00:00:07'))
    submission=u.call('/submissions',request(rec,m))
    assert worker_once(home)
    job=u.call('/jobs/'+submission['job_ids'][0])
    assert job['state']=='REVIEW_REQUIRED' and job['external_status']=='DISABLED'
    for rid in job['review_ids']:
        review=u.call('/reviews/'+rid)
        prop=review['proposal']
        ev=u.call('/evidence/'+prop['evidence_ids'][0])
        details=ev['diagnostics']
        assert details['external_ai']=='DISABLED'
        assert details['processed_start']==m['start_time']
        assert details['processed_end']==m['end_time']
        assert details['manual_selections'][0]['annotation_id']==m['id']
        if details['detected']:
            assert details['detected_start']==prop['start_time'] and details['detected_end']==prop['end_time']
        else:
            assert details['detected_start'] is details['detected_end'] is None
    assert u.call('/analytics?recording_ids='+rec['id'])['verified_count']==0


def test_segment_projection_keeps_recording_clocks_and_channels_separate():
    from copy import deepcopy
    packet=dict(cache_hit=False,info=dict(end=20000,warnings=[]),hits=[
        dict(placement='main',start=4000,end=12000,confidence='HIGH_CONFIDENCE',
             temporal=dict(cuts=2,boundaries=[4000,9000]),audio=dict(db=-14,flux=.4,start=4000,end=12000)),
        dict(placement='bottom',start=4000,end=12000,confidence='HIGH_CONFIDENCE')])
    base=1800000
    marks=[dict(id='mark',revision=1,scope='CB',_lo=base,_hi=base+20000,start_time='00:30:00',end_time='00:30:20')]
    old=deepcopy(packet)
    def get(place,confidence):
        return describe(packet,marks,base,base+4000,base+12000,place,confidence,{'main':'FS','bottom':'BB'})
    info=get('FS','HIGH_CONFIDENCE')
    assert info['scene_change_count']==2 and info['boundary_cues']==['00:30:04','00:30:09']
    assert info['audio']==dict(db=-14,flux=.4) and info['detected_end']=='00:30:12'
    assert get('BB','HIGH_CONFIDENCE')['audio'] is None
    assert get('BB','VISUAL_REVIEW')['method']=='STATIONARY_OVERLAY'
    for state in ('UNCONFIRMED','INSUFFICIENT_EVIDENCE'):
        d=get('FS',state)
        assert not d['detected'] and d['detected_start'] is None and d['audio'] is None
    assert packet==old


def test_frame_lookup_after_seek(local):
    import av,io
    u,home,rec,path=local
    clip=home/rec['media_version']/'preview.mp4'
    # Compare keyframe-seek results with the original sequential presentation order.
    with av.open(str(clip)) as reader:
        pictures=list(reader.decode(video=0))
    for i in (0,len(pictures)//2,len(pictures)-2,len(pictures)-1):
        q=u.call(path+'/frame?frame_index='+str(i))
        expected=io.BytesIO()
        pictures[i].to_image().save(expected,format='JPEG')
        assert u.call(path+'/images/'+q['frame_ref'])==expected.getvalue()
        if i<len(pictures)-1:
            after=u.call(path+'/frame?ref='+q['next_ref'])
            assert after['previous_ref']==q['frame_ref']
