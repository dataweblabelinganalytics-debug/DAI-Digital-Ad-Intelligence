"""Read models shared by the queue, reports and the recording overview."""
from collections import Counter
from .core import *
from . import orchestrator, qc_reports,workflow,selective,library,matching
from datetime import timedelta

EXTRA=('variant','offer','transcript','notes')
AUDITED=('start_time','end_time','duration','role','track','placement','brand_name','product_name','product_id',
         'surface_code','ad_category','sentiment','sentiment_target','sentiment_evidence','features','regions',*EXTRA)

def presentation(row):
    result=dict(row)
    if '_hi' in row and not row.get('parts'):
        result.update(timing(row['_lo'],row['_hi']))
        if result['duration']!=row.get('duration',result['duration']):
            result.update(legacy_duration=row['duration'],clock_version=2)
    return result

def compare_fields(db,r,events):
    p=r['proposal']
    original=dict(p,regions=r.get('_regions',[]))
    if p.get('evidence_ids'):
        e=db.find('evidence',p['evidence_ids'][0],False)
        if e:original['transcript']=e.get('transcript')
    result=[]
    for event in events:
        for field in AUDITED:
            a=original.get(field)
            b=event.get(field,a if field=='transcript' else None)
            if a!=b or (field in ('start_time','end_time') and original.get(field.split('_')[0]+'_ref')!=event.get(field.split('_')[0]+'_ref')):
                result.append(dict(Recording_ID=r['recording_id'],Tag_ID=p['id'],Occurrence_ID=event['id'],
                    Field=field,Original=a,Corrected=b,Reviewer=r.get('decided_by'),Revision=r['revision'],
                    Decision_UTC=r.get('decided_at'),Reason=r.get('reason_for_decision')))
    return result

def outcome(r,events):
    if r['state']=='OPEN':return 'Pending'
    if r.get('action')=='REJECT':return 'Rejected'
    if r.get('action')=='PART_OF':return 'Corrected'
    return 'Corrected' if any(qc_reports.corrected(e,r,r['proposal']) for e in events) else 'Approved'

def geometry(row):
    if row.get('_regions'):return row['_regions']
    placement=row['proposal']['placement']
    return [dict(group='fingerprint mask',x=x,y=y,w=w,h=h) for x,y,w,h in matching.BOXES.get(placement,[])]

def relationships(db,rid):
    reviews=db.rows('review',rid)
    for child in reviews:
        p=child['proposal']
        if p['track']!='OVERLAY':continue
        for parent in reviews:
            q=parent['proposal']
            if q['track']!='MAIN' or q['_lo']>=p['_hi'] or q['_hi']<=p['_lo']:continue
            boxes=geometry(child)
            explicit=bool(child.get('_regions') and child['manual'].get('position_codes'))
            sig=child.get('_signature') or {}
            text=bool(sig.get('ocr'))
            distinct=bool(sig.get('frame_hashes')) and sig.get('texture',0)>6
            independent=bool(child.get('match',{}).get('creative_id') or explicit or
                             (distinct and text and child.get('confidence') in ('HIGH_CONFIDENCE','PROBABLE_AD')))
            relation='Separate' if independent else 'Related'
            if child.get('action')=='PART_OF':relation='Part of main'
            reasons=['Overlapping main interval',child.get('reason','')]
            if not independent:reasons.append('No independent creative or confirmed region. Check the original frame.')
            data=dict(reason=reasons,geometry=boxes,geometry_source='operator' if explicit else 'comparison mask',frame=p.get('start_ref'),disappearance=p.get('end_ref'),visible_text=text,visual_detail=distinct,
                      independent_evidence=independent)
            db.db.execute('INSERT INTO qc_link(ws,child,parent,relation,payload) VALUES(?,?,?,?,?) ON CONFLICT(ws,child,parent) DO NOTHING',
                          (db.ws,child['id'],parent['id'],relation,json.dumps(data)))

def links(db,vid):
    return [dict(child=c,parent=p,relation=s,**json.loads(blob)) for c,p,s,blob in db.db.execute(
           'SELECT child,parent,relation,payload FROM qc_link WHERE ws=? AND (child=? OR parent=?)',(db.ws,vid,vid))]

def aired(r,ms):
    if not r.get('recording_start_utc') or r.get('metadata_status')=='Inferred':return None
    return datetime.fromisoformat(r['recording_start_utc'])+timedelta(milliseconds=ms)

def schedule(rec,records):
    end=aired(rec,rec['_end'])
    if not end:return None
    candidates=[(aired(x,0),x['id']) for x in records if rec['source_id']==x['source_id'] and
                aired(x,0) and aired(x,0)>aired(rec,0)]
    if not candidates:return None
    at,rid=min(candidates)
    delta=round((at-end).total_seconds()*1000)
    return dict(next_id=rid,state='Gap' if delta>0 else 'Overlap' if delta<0 else 'Adjacent',duration=clock(abs(delta)))

def stats(db,r):
    rid=r['id']
    jobs=[j for j in db.rows('job',rid) if workflow.current(db,j) and j['state']!='SUPERSEDED']
    active={j['id'] for j in jobs}
    reviews=[x for x in db.rows('review',rid) if x['job_id'] in active or x['state']=='RESOLVED']
    events={x['id']:x for x in db.rows('occurrence',rid) if x['state']=='VERIFIED'}
    ad=[e for e in events.values() if e['role'] in ('COMMERCIAL','SPONSOR')]
    counts=Counter(outcome(x,[events[i] for i in x['occurrence_ids'] if i in events]) for x in reviews)
    done=len(reviews)-counts['Pending']
    local=[j for j in jobs if selective.analyzed(db,j)]
    def ranges(js):return [(a['_lo'],a['_hi']) for j in js for a in j['_inputs']]
    def merged(parts):return sum(b-a for a,b in selective.merge(parts))
    analyzed=merged(ranges([j for j in local if orchestrator.complete(j)]))
    spans=[(x['_lo'],x['_hi']) for x in ad if not x.get('parts')]
    spans+=[(a,b) for a,b in db.db.execute('SELECT lo,hi FROM airing_part WHERE ws=? AND rid=?',(db.ws,rid))]
    ids=[e['creative_id'] for e in ad if e.get('creative_id')]
    seconds=dict(duration=r.get('_end',0),selected=merged(ranges(local)),analyzed=analyzed,
        remaining=max(0,r.get('_end',0)-analyzed),verified=sum(b-a for a,b in spans),unique=merged(spans))
    failed=sum(orchestrator.state(j)=='FAILED' for j in jobs)
    busy=next((j for j in jobs if orchestrator.state(j) in ('QUEUED','RUNNING','PAUSED','CANCELLING','WAITING_CONTEXT','BACKOFF')),None)
    state=orchestrator.state(busy) if busy else 'Failed' if failed else 'Partial' if any(x.get('stages',{}).get('qc')=='PARTIAL' for x in jobs) else 'Analyzed' if analyzed else 'Not analyzed'
    return dict(**{k:clock(v) for k,v in seconds.items()},total=len(reviews),completed=done,
        pending=counts['Pending'],approved=counts['Approved'],corrected=counts['Corrected'],rejected=counts['Rejected'],
        proposals=sum(r['origin']=='LOCAL' for r in reviews),occurrences=len(ad),creatives=len(set(ids)),repeats=len(ids)-len(set(ids)),
        errors=failed,progress=busy.get('progress_pct',0) if busy else 100 if analyzed else 0,
        activity=max([x.get('decided_at') or x['created_at'] for x in reviews]+[r['created_at']]+[j['created_at'] for j in jobs]),
        reviewers=sorted({x['decided_by'] for x in reviews if x.get('decided_by')}),processing=state,
        qc='Not started' if not reviews else 'Complete' if not counts['Pending'] and not busy and not failed else 'Partial' if done else 'Pending',
        _metrics=seconds,_creatives=ids)

def shelf(db,home,admin):
    rows=[r for r in db.rows('recording') if admin or db.assigned(r['id'])]
    for r in rows:
        r.update(source=db.find('source',r['source_id'])['name'],date=qc_reports.recording_date(r),available=r['state']=='READY')
        if r['available']:
            try:library.resolve(home,r['media_version'])
            except (OSError,ValueError,Fault):r['available']=False
        if admin and not r['available'] and r.get('linked_media'):
            r['alternatives']=[x['id'] for x in rows if x['id']!=r['id'] and x['_sha']==r['_sha'] and x.get('linked_media')]
        r.update(stats(db,r),continuity=schedule(r,rows) if r.get('_end') else None)
    sums=Counter()
    for r in rows:sums.update(r['_metrics'])
    ids=[x for r in rows for x in r['_creatives']]
    totals={k:clock(v) for k,v in sums.items()}
    totals.update({k:sum(r[k] for r in rows) for k in ('occurrences','pending','approved','corrected','rejected','errors','proposals','total','completed')})
    totals.update(creatives=len(set(ids)),repeats=len(ids)-len(set(ids)),stored_creatives=len(db.rows('creative')) if admin else None,verified_items=sum(len([e for e in db.rows('occurrence',r['id']) if e['state']=='VERIFIED']) for r in rows))
    return dict(rows=rows,totals=totals,scan=library.status(db) if admin else {})

def queue(db,args,admin):
    ids=args.getlist('rid')
    allowed={r['id']:r for r in db.rows('recording') if (not ids or r['id'] in ids) and (admin or db.assigned(r['id']))}
    rows=[]
    verified=set()
    for rid,rec in allowed.items():
        jobs={j['id']:j for j in db.rows('job',rid)}
        events={v['id']:v for v in db.rows('occurrence',rid)}
        for review in db.rows('review',rid):
            j=jobs[review['job_id']]
            if review['state']=='OPEN' and (j['state']=='SUPERSEDED' or not workflow.current(db,j)):continue
            final=[events[i] for i in review['occurrence_ids'] if i in events]
            p=review['proposal']
            record=presentation(final[0] if len(final)==1 else p)
            associations=links(db,review['id'])
            related=record.get('track')=='OVERLAY' and any(a['child']==review['id'] and a['relation']!='Separate' for a in associations)
            record.update(readiness=j.get('stages',{}).get('qc'),id=review['id'],tag=p['id'],rid=rid,version=rec['media_version'],recording=rec['title'],
                origin=review['origin'],revision=review['revision'],status=outcome(review,final),related=related,
                reason=review.get('reason_for_decision') or review.get('reason'),reviewer=review.get('decided_by'),
                confidence=review.get('confidence'),source=db.find('source',rec['source_id'])['name'])
            if any(args.get(k) and args[k].casefold() not in str(record.get(k) or '').casefold()
                   for k in ('brand_name','product_name','reviewer')):continue
            if any(args.get(k) and args[k]!=record.get(k) for k in ('track','placement','origin')):continue
            if args.get('related') and not related:continue
            if args.get('unknown') and record.get('role')!='UNKNOWN':continue
            if args.get('from') and record['_hi']<=parse(args['from']) or args.get('to') and record['_lo']>=parse(args['to']):continue
            if args.get('q') and args['q'].casefold() not in json.dumps(public(record),ensure_ascii=False).casefold():continue
            rows.append(record)
            verified.update(e['id'] for e in final if e['state']=='VERIFIED' and e['role'] in ('COMMERCIAL','SPONSOR'))
    counts=Counter(x['status'] for x in rows)
    counts.update(All=len(rows),python=sum(x['origin']=='LOCAL' for x in rows),verified=len(verified),Related=sum(r['related'] for r in rows))
    if args.get('status'):rows=[r for r in rows if r['status']==args['status']]
    name=args.get('sort','start_time')
    check(name in ('tag','source','start_time','end_time','duration','role','placement','brand_name','product_name','status','origin'),'INVALID_SORT')
    field={'start_time':'_lo','end_time':'_hi'}.get(name,name)
    rows.sort(key=lambda r:(r.get(field) or (0 if field in ('_lo','_hi') else ''),r['rid'],r['id']),reverse=args.get('dir')=='desc')
    page=max(0,int(args.get('page','0')))
    size=min(100,max(1,int(args.get('size','25'))))
    return dict(counts=counts,total=len(rows),rows=rows[page*size:(page+1)*size],order=[dict(id=r['id'],rid=r['rid'],status=r['status']) for r in rows])
