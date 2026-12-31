"""Explicit operator joins and isolated bounded playback. No analysis imports."""
from bisect import bisect_left
import subprocess
from flask import Response
from .core import *
from . import library,media,review_data as view,classification as cls

def playback(home,rec,p):
    # Never play the next ad, even if a tab is suspended or timers fire late.
    path=library.resolve(home,rec['media_version'])
    off=rec.get('_audio_offset',0) if rec.get('direct') else 0
    a,b=p['_lo']+off,p['_hi']+off
    check(b>a>=0)
    seek=max(0,a-1500)
    start,end=(a-seek)/1000,(b-seek)/1000
    cmd=['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file','-threads','2',
        '-ss',str(seek/1000),'-i',str(path),'-t',str((b-a)/1000),
        '-map','0:v:0','-map','0:a:0?','-vf',f'trim=start={start}:end={end},setpts=PTS-STARTPTS',
        '-af',f'atrim=start={start}:end={end},asetpts=PTS-STARTPTS','-fps_mode','passthrough',
        '-c:v','libx264','-threads','2','-preset','ultrafast','-crf','18','-g','24','-c:a','aac',
        '-movflags','frag_keyframe+empty_moov+default_base_moof','-f','mp4','pipe:1']
    def stream():
        with subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
            try:
                while chunk:=proc.stdout.read(65536):yield chunk
            finally:
                if proc.poll() is None:proc.terminate()
    return Response(stream(),mimetype='video/mp4')

def no_overlap(db,rid,item):
    for oid, in db.db.execute('select occurrence from airing_part where ws=? and rid=? and lo<? and hi>?',
                               (db.ws,rid,item['_hi'],item['_lo'])):
        e=db.find('occurrence',oid)
        if e['state']=='VERIFIED' and e['track']==item['track']:
            check(e['track']!='MAIN' and e['placement']!=item['placement'],'AMBIGUOUS_OVERLAP',status=409)

def join_marks(db,home,record,b):
    check(b.get('confirm_same_ad') is True and string(b.get('reason'),1000),'VERIFY_BOTH_SIDES')
    items=b.get('items')
    check(isinstance(items,list) and 2<=len(items)<=50)
    marks=[db.find('annotation',i['id']) for i in items]
    refs=[record(m['recording_id']) for m in marks]
    check(len(set(r['id'] for r in refs))==len(refs))
    oid='air_'+key(db.ws,[m['id'] for m in marks])[:32]
    first=marks[0]
    check(len(first.get('position_codes',[]))==1,'POSITION_REQUIRED')
    place=first['position_codes'][0]
    check(place!='UNKNOWN')
    track=cls.lane(place)
    parts=[]
    previous=None
    for i,(r,m,item) in enumerate(zip(refs,marks,items)):
        check(r['source_id']==refs[0]['source_id']!='src_unassigned' and view.aired(r,0),'VERIFY_SOURCE_TIME')
        check(m['media_version']==r['media_version'] and m['revision']==item['revision'],'STALE_MARK')
        check(m['scope']=='ITEM' and m['position_codes']==[place] and m['state'] in ('SAVED','SUBMITTED'),'ITEM_REQUIRED')
        if m['state']=='SUBMITTED':
            check(any(j['state']=='WAITING_CONTEXT' and len(j['_inputs'])==1 and j['_inputs'][0]['id']==m['id']
                and j['_inputs'][0]['revision']==m['revision'] for j in db.rows('job',r['id'])),'ALREADY_SUBMITTED')
        a,c=m['_lo'],m['_hi']
        check((not i or a==0) and (i==len(items)-1 or c==r['_end']),'MISSING_SELECTION')
        t=view.aired(r,a)
        if previous:
            check(t==previous,'GAP' if t>previous else 'OVERLAP')
        previous=view.aired(r,c)
        check(not any(parse(g['start_time'])<c and parse(g['end_time'])>a for g in r.get('possible_gaps',[])),'MISSING_FRAMES')
        pts=media.mapping(home,r['media_version'])[0]
        edges=[]
        for idx in {bisect_left(pts,a),bisect_left(pts,c)-1}:
            check(a<=pts[idx]<c,'NO_FRAME')
            token=media.ref(r['media_version'],idx)
            edges.append(dict(frame=token,digest=hashlib.sha256(media.image(home,r,token)).hexdigest()))
        parts.append(dict(recording_id=r['id'],media_version=r['media_version'],mark=m['id'],revision=m['revision'],
                          start=m['start_time'],end=m['end_time'],broadcast=t.isoformat(timespec='seconds'),
                          until=previous.isoformat(timespec='seconds'),evidence=edges,has_audio=r['has_audio']))
        no_overlap(db,r['id'],dict(m,track=track,placement=place))
        for e in db.rows('occurrence',r['id']):
            if e['state']=='VERIFIED' and e['track']==track and (track=='MAIN' or e['placement']==place):
                check(e['_hi']<=a or c<=e['_lo'],'AMBIGUOUS_OVERLAP',status=409)
        check(not db.db.execute('select 1 from airing_part where ws=? and mark=?',(db.ws,m['id'])).fetchone(),'ALREADY_LINKED')
    from . import manual,workflow
    rec=refs[0]
    role=b.get('role')
    check(role in ('SPONSOR','COMMERCIAL'))
    job=dict(id=uid('job'),recording_id=rec['id'],_inputs=[dict(first,incomplete=False)],simulation=False,
             inputs=[dict(annotation_id=first['id'],revision=first['revision'])],review_ids=[],attempts=0,
             elapsed=clock(0),warnings=[],time_basis='RECORDING',parts=parts)
    manual.stage(db,job)
    db.put('job',job)
    review=db.find('review',job['review_ids'][0])
    p=review['proposal']
    item={k:p.get(k) for k in ('start_time','end_time','start_ref','end_ref','placement','track','features','evidence_ids',*cls.LABELS)}
    item.update(role=role,brand_name=b.get('brand_name'),product_name=b.get('product_name'),product_id=b.get('product_id'))
    result=workflow.decide(db,review,dict(action='EDIT',items=[item],proposal_ids=[p['id']],reason=b['reason']),rec,home)
    event=db.find('occurrence',result['occurrence_ids'][0])
    event.update(parts=parts,mark_ids=[m['id'] for m in marks],duration=clock(sum(m['_hi']-m['_lo'] for m in marks)),
                 revision=event['revision']+1)
    db.put('occurrence',event)
    review=db.find('review',review['id'])
    review.update(final_items=[public(event)],revision=review['revision']+1,parts=parts)
    db.put('review',review)
    for m in marks:
        db.db.execute('INSERT INTO airing_part(ws,occurrence,rid,mark,lo,hi) VALUES(?,?,?,?,?,?)',
                      (db.ws,event['id'],m['recording_id'],m['id'],m['_lo'],m['_hi']))
        m.update(state='SUBMITTED',linked_airing=event['id'])
        db.put('annotation',m)
        for old in db.rows('job',m['recording_id']):
            if old['state']=='WAITING_CONTEXT' and len(old['_inputs'])==1 and old['_inputs'][0]['id']==m['id']:
                old.update(state='SUPERSEDED',stage='JOINED',airing=event['id'])
                db.put('job',old)
                pending=db.find('pending',old['id'],False)
                if pending:
                    pending.update(state='JOINED',airing=event['id'])
                    db.put('pending',pending)
    return event
