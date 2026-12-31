"""Selected-only, offline routing. There is no environment switch or HTTP sender."""
import json
from . import matching, provider_v2
from .core import Fault, check, key, region_key, uid, now, ROLES
from .speech_cache import uncovered

SCHEMA='selected-1'


def overlap(a,b):
    return a['_lo']<b['_hi'] and b['_lo']<a['_hi']


def authorize(db,job,r):
    rid=job['recording_id']
    rec=db.find('recording',rid)
    sub=db.find('submission',job['submission_id'])
    actor=sub['created_by']
    membership=db.db.execute('SELECT role FROM membership WHERE ws=? AND uid=?',(db.ws,actor)).fetchone()
    check(membership and 'submit' in ROLES.get(membership[0],()),'PERMISSION_REVOKED')
    admin=membership[0]=='admin'
    check(admin or db.db.execute('SELECT 1 FROM assignment WHERE ws=? AND rid=? AND uid=?',
                                 (db.ws,rid,actor)).fetchone(),'ASSIGNMENT_REVOKED')
    check(sub['recording_id']==rid and sub['mode']=='LOCAL' and job['id'] in sub['job_ids']
          and sub['state']!='CANCELLED' and job['state']=='REVIEW_REQUIRED'
          and job['created_by']==actor and not job['simulation'],'INACTIVE_JOB')
    check(rec['state']=='READY' and r['recording_id']==rid and r['id'] in job['review_ids']
          and r['job_id']==job['id'] and r['origin']=='LOCAL' and r['state']=='OPEN'
          and not r['simulation'],'INACTIVE_REVIEW')
    p=r['proposal']
    check(0<=p['_lo']<p['_hi']<=rec['_end'] and p['_hi']-p['_lo']<rec['_end'],'FULL_OR_INVALID_RANGE')
    check(p['placement']!='UNKNOWN' and p['role'] not in ('EDITORIAL','PROMO')
          and r['confidence']!='INSUFFICIENT_EVIDENCE','NOT_AD_SCOPE')
    check(p['track'] in ('MAIN','OVERLAY'),'UNSUPPORTED_ISOLATION')
    check(r['_signature'].get('frame_hashes'),'NO_VISUAL_EVIDENCE')
    check(not rec.get('possible_gaps') or not any(
        gap['start_time']<p['end_time'] and p['start_time']<gap['end_time'] for gap in rec['possible_gaps']),
        'MEDIA_GAP')
    rects=region_key(r.get('_regions',[]))
    check(p['track']=='MAIN' or rects,'MISSING_REGION')
    check(p['track']!='MAIN' or not rects,'RESTRICTED_MAIN')
    spans=[]
    for ref in job['inputs']:
        m=db.find('annotation',ref['annotation_id'])
        check(ref in sub['items'] and m['revision']==ref['revision'] and m['state']=='SUBMITTED'
              and m['recording_id']==rid and m['media_version']==rec['media_version']
              and (admin or actor==m['created_by']),'STALE_MARK')
        if m['id'] not in r['annotation_ids'] or not overlap(m,p):
            continue
        check(not m.get('incomplete'),'INCOMPLETE')
        if m['scope']=='ITEM':
            if p['placement'] not in m.get('position_codes',m.get('type_codes',[])):
                continue
            if region_key(m.get('regions',[]))!=rects:
                continue
        elif m.get('regions') or rects or r['confidence'] in ('UNCONFIRMED','VISUAL_REVIEW'):
            continue
        spans.append((m['_lo'],m['_hi']))
    check(not list(uncovered(p['_lo'],p['_hi'],spans)),'UNSELECTED')
    match,creative=matching.lookup(db,r['_signature'])
    check(not creative,'KNOWN_CREATIVE')
    check(match['state']=='UNKNOWN' and r.get('match',{}).get('state')=='UNKNOWN','AMBIGUOUS_MATCH')
    check(not r.get('previous_decision'),'PRIOR_DECISION')
    excluded=set()
    for other in db.rows('review',rid):
        if other['id']==r['id'] or not overlap(p,other['proposal']):
            continue
        q=other['proposal']
        if other.get('_lineage')==r.get('_lineage') and other['state']=='RESOLVED':
            raise Fault(409,'PRIOR_DECISION')
        # A different submission can identify a sensitive layer before or
        # after this job was queued. Only ignore superseded open evidence.
        if other['job_id']!=job['id'] and other['state']=='OPEN':
            from .workflow import current
            prior=db.find('job',other['job_id'])
            if prior['state'] in ('SUPERSEDED','CANCELLED') or not current(db,prior):
                continue
        if q['track']==p['track']:
            check(other.get('action')=='REJECT' and other.get('_lineage')!=r.get('_lineage'),'OVERLAPPING_EVENT')
        elif p['track']=='MAIN':
            boxes=region_key(other.get('_regions',[]))
            check(q['track']=='OVERLAY' and boxes,'UNISOLATED_PLACEMENT')
            excluded.update(boxes)
    for event in db.rows('occurrence',rid):
        if event['state']!='VERIFIED' or not overlap(event,p):
            continue
        check(event['track']!=p['track'],'APPROVED_OVERLAP')
        if p['track']=='MAIN':
            boxes=region_key(event.get('_regions',[]))
            check(event['track']=='OVERLAY' and boxes,'UNISOLATED_PLACEMENT')
            excluded.update(boxes)
    return dict(recording_id=rid,source_id=rec['source_id'],epoch=rec.get('clock_epoch','0'),
                media_version=rec['media_version'],recording_revision=rec['revision'],tag_id=p['id'],
                duration_ms=p['_hi']-p['_lo'],event_id=r['_lineage'],signature=key(r['_signature']),
                lo=p['_lo'],hi=p['_hi'],track=p['track'],placement=p['placement'],regions=rects,
                exclude=sorted(excluded),audio=p['track']=='MAIN' and not excluded,
                actor=actor,inputs=job['inputs'],review_revision=r['revision'],evidence=p['evidence_ids'])


def allowed(mock,job):
    return (mock is not None and mock.job_id==job['id'] and mock.provider==job['_provider'][0]
            and mock.model==job['_provider'][1] and mock.budget_usd==0 and mock.cost_usd==0)


def stage(db,job,mock):
    for vid in job['review_ids']:
        r=db.find('review',vid)
        try:
            scope=authorize(db,job,r)
            outcome='ELIGIBLE_OFFLINE'
            if allowed(mock,job):
                token=key(job['recording_id'],r['_lineage'],scope['media_version'],scope['epoch'])
                aid=uid('attempt')
                data=dict(id=aid,request_id=uid('request'),idempotency_id=token,schema=SCHEMA,
                          job_id=job['id'],review_id=vid,scope=scope,created_at=now(),simulation=True,
                          usage=None,cost_usd=0,error=None,history=[])
                cursor=db.db.execute("""INSERT INTO provider_attempt(ws,id,rid,review_id,event_key,provider,
                    model,state,lo,hi,payload) VALUES(?,?,?,?,?,?,?,'QUEUED',?,?,?)
                    ON CONFLICT(ws,event_key) DO NOTHING""",
                    (db.ws,aid,scope['recording_id'],vid,token,*job['_provider'],scope['lo'],scope['hi'],json.dumps(data)))
                outcome='MOCK_QUEUED' if cursor.rowcount else 'DUPLICATE_EVENT'
        except Fault as exc:
            outcome=exc.code
        db.put('routing',dict(id=vid,recording_id=r['recording_id'],tag_id=r['proposal']['id'],
               job_id=job['id'],reason=outcome,match=r['match'],state='OFFLINE'))


def persist(db,data,state,reason=None):
    data['error']=reason
    data['history'].append(dict(at=now(),state=state,reason=reason))
    db.db.execute('UPDATE provider_attempt SET state=?, payload=? WHERE ws=? AND id=?',
                  (state,json.dumps(data,ensure_ascii=False,allow_nan=False),db.ws,data['id']))
    db.db.commit()


def retry_invalid(db,attempt_id,mock):
    """Explicit local fixture retry only. Never retry an uncertain or successful send."""
    db.start()
    try:
        row=db.db.execute("""SELECT payload FROM provider_attempt WHERE ws=? AND id=?
                             AND state='INVALID'""",(db.ws,attempt_id)).fetchone()
        check(row,'RETRY_DENIED')
        data=json.loads(row[0])
        recheck(db,data,mock)
        previous=data.setdefault('_previous',[])
        check(len(previous)<3,'RETRY_LIMIT')
        previous.append({k:data.pop(k) for k in ('request_id','_raw','payload_digest','error','usage') if k in data})
        data.update(request_id=uid('request'),usage=None)
        persist(db,data,'QUEUED')
    except Exception:
        db.db.rollback()
        raise


def recheck(db,data,mock):
    job=db.find('job',data['job_id'])
    r=db.find('review',data['review_id'])
    check(allowed(mock,job),'NO_MOCK_GRANT')
    scope=authorize(db,job,r)
    check(key(scope)==key(data['scope']),'SCOPE_CHANGED')
    return scope


def scoped_evidence(db,scope):
    rows=[]
    for eid in scope['evidence']:
        e=db.find('evidence',eid)
        check(e['recording_id']==scope['recording_id'] and e['_lo']==scope['lo']
              and e['_hi']==scope['hi'] and e['view']==scope['placement'],'EVIDENCE_SCOPE')
        # With overlapping layers even OCR strings can include the underlying programme.
        if scope['regions'] or scope['exclude']:
            e={k:e[k] for k in ('id','_lo','_hi')}
        else:
            import re
            text=json.dumps([e.get(k) for k in ('transcript','roman_hindi','english','mixed','ocr_text')])
            check(not re.search(r'(?i)(?:https?://|file:|[a-z]:[\\/]|www\.)',text),'UNSAFE_TEXT_REFERENCE')
        rows.append(e)
    check(rows,'NO_EVIDENCE')
    return rows


def complete(db,attempt_id,mock,reply):
    """Idempotent offline callback. Private raw replies never enter review JSON or reports."""
    db.start()
    row=db.db.execute('SELECT state,payload FROM provider_attempt WHERE ws=? AND id=?',(db.ws,attempt_id)).fetchone()
    if not row or row[0]!='IN_FLIGHT':
        db.db.rollback()
        return False
    data=json.loads(row[1])
    if isinstance(reply,dict) and any(old['request_id']==reply.get('request_id') for old in data.get('_previous',[])):
        db.db.rollback()
        return False
    try:
        scope=recheck(db,data,mock)
    except Fault as exc:
        persist(db,data,'STALE',exc.code)
        return False
    try:
        raw=json.dumps(reply,ensure_ascii=False,allow_nan=False)
        check(len(raw)<=1000000,'REPLY_TOO_LARGE')
        data['_raw']=raw
        check(reply['recording_id']==scope['recording_id'] and reply['request_id']==data['request_id']
              and reply['attempt_id']==attempt_id and reply['provider']==mock.provider,'WRONG_CALLBACK')
        usage=reply.get('usage')
        check(usage is None or isinstance(usage,dict) and all(k in ('input_tokens','output_tokens')
              and type(v) is int and v>=0 for k,v in usage.items()),'INVALID_USAGE')
        data['usage']=usage
        data['suggestion']=provider_v2.selected_reply(mock.provider,reply['response'],scope,scoped_evidence(db,scope))
    except (ValueError,TypeError,KeyError,IndexError,AttributeError,Fault,OverflowError,RecursionError) as exc:
        persist(db,data,'INVALID',getattr(exc,'code','INVALID_RESPONSE'))
        return False
    persist(db,data,'SUGGESTED')
    return True


def dispatch(db,home,mock):
    """One injected offline fixture per claim. No retry after an uncertain outcome."""
    from .selected_media import attachments
    db.start()
    row=db.db.execute("""SELECT id,payload,provider,model FROM provider_attempt WHERE ws=? AND state='QUEUED'
                         AND json_extract(payload,'$.job_id')=? ORDER BY rowid LIMIT 1""",(db.ws,mock.job_id)).fetchone()
    if not row:
        db.db.rollback()
        return False
    aid,blob,provider,model=row
    data=json.loads(blob)
    try:
        check((provider,model)==(mock.provider,mock.model),'PROVIDER_MISMATCH')
        scope=recheck(db,data,mock)
        rec=db.find('recording',scope['recording_id'])
        ev=scoped_evidence(db,scope)
        db.db.commit()
        images,audio=attachments(home,rec,scope)
        body=provider_v2.payload(scope['lo'],scope['hi'],ev)
        body.update(recording_id=rec['id'],tag_id=scope['tag_id'],track=scope['track'],placement=scope['placement'])
        wire=provider_v2.selected_request(provider,model,body,images,audio)
        data.update(payload_digest=key(wire),frames=len(images),audio=audio is not None)
        db.start()
        recheck(db,data,mock)
        check(key(scoped_evidence(db,scope))==key(ev),'EVIDENCE_CHANGED')
        check(db.db.execute('SELECT state FROM provider_attempt WHERE ws=? AND id=?',
                            (db.ws,aid)).fetchone()==('QUEUED',),'ALREADY_CLAIMED')
    except Exception as exc:
        if not db.db.in_transaction:
            db.start()
        state=db.db.execute('SELECT state FROM provider_attempt WHERE ws=? AND id=?',(db.ws,aid)).fetchone()
        if state==('QUEUED',):
            persist(db,data,'HELD',getattr(exc,'code','ISOLATION_FAILED'))
        else:
            db.db.rollback()
        return True
    persist(db,data,'IN_FLIGHT')
    try:
        reply=mock.send(wire,request_id=data['request_id'],attempt_id=aid,recording_id=rec['id'])
    except Exception:
        db.start()
        current=db.db.execute('SELECT state FROM provider_attempt WHERE ws=? AND id=?',(db.ws,aid)).fetchone()
        if current==('IN_FLIGHT',):
            persist(db,data,'UNCERTAIN','NO_CONFIRMED_RESULT')
        else:
            db.db.rollback()
        return True
    complete(db,aid,mock,reply)
    return True


def describe(db,r):
    route=db.find('routing',r['id'],False)
    if not route:
        return
    result=dict(reason=route['reason'],external='DISABLED')
    attempt=db.db.execute('SELECT state,provider,model,payload FROM provider_attempt WHERE ws=? AND review_id=?',
                          (db.ws,r['id'])).fetchone()
    if attempt:
        state,provider,model,blob=attempt
        data=json.loads(blob)
        result.update(state=state,provider=provider,model=model,simulation=True,error=data['error'])
        if state=='SUGGESTED' and r['state']=='OPEN':
            result['suggestion']=data['suggestion']
    r['routing']=result
