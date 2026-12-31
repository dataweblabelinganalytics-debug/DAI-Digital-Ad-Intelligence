from .core import *
from .media import boundary
from . import classification as cls
import time


def tags(data,rec,home):
    check(data['media_version']==rec['media_version'] and data['taxonomy_version'] in ('v1','v2'),'VERSION_CONFLICT',status=409)
    check(data['scope'] in SCOPES,'INVALID_SCOPE','scope')
    codes=data['type_codes']
    v2=data['taxonomy_version']=='v2'
    if v2:
        cls.validate_mark(data)
    check(isinstance(codes,list) and all(isinstance(k,str) and k in TAGS for k in codes)
        and len(codes)==len(set(codes)) and ('UNK' not in codes or len(codes)==1)
        and (v2 or data['scope']!='ITEM' or codes),'INVALID_TAGS','type_codes')
    note=data.setdefault('note',None)
    check(note is None and 'OT' not in codes or string(note,1000),'INVALID_NOTE','note')
    regions=data.setdefault('regions',[])
    check(isinstance(regions,list) and len(regions)<=50)
    for rect in regions:
        fields(rect,'group x y w h','group x y w h')
        check(string(rect['group']) and all(type(rect[k]) in (int,float) and 0<=rect[k]<=1 for k in ('x','y','w','h'))
                and rect['w']>0 and rect['h']>0 and rect['x']+rect['w']<=1 and rect['y']+rect['h']<=1,'INVALID_REGION')
    check(isinstance(data.get('incomplete',False),bool))
    return timing(*(boundary(home,rec,data[s+'_time'],data.setdefault(s+'_ref',None),s+'_time') for s in ('start','end')))


def current(db,job):
    return all(db.find('annotation',a['id'])['revision']==a['revision'] for a in job['_inputs'])


def follows(a,b):
    return (a.get('incomplete') and a['_hi']==b['_lo'] and a['scope']==b['scope']
            and set(cls.hints(a))==set(cls.hints(b)))


def submit(db,rec,items,role,provider_config=None,manual=False,processing_mode='AUTO'):
    analysis=provider_config is not None
    check(isinstance(items,list) and 0<len(items)<=500)
    # A retry with a fresh HTTP key must still resolve to the original submission.
    if all(isinstance(i,dict) for i in items):
        for previous in db.rows('submission',rec['id']):
            if (previous['created_by']==db.actor and previous['mode']==('MANUAL' if manual else 'LOCAL' if analysis else 'OFFLINE')
                    and sorted(previous['items'],key=key)==sorted(items,key=key)
                    and all(current(db,db.find('job',jid)) for jid in previous['job_ids'])):
                return previous
    marks=[]
    waiting={}
    for item in items:
        fields(item,'annotation_id revision','annotation_id revision')
        a=db.find('annotation',item['annotation_id'])
        check(a['recording_id']==rec['id'] and (role=='admin' or a['created_by']==db.actor),'DENIED',status=403)
        check(type(item['revision'])==int and a['revision']==item['revision'],'STALE_REVISION',status=412)
        if a['state']=='SUBMITTED':
            prior=next((j for j in db.rows('job',rec['id']) if j['state']=='WAITING_CONTEXT'
                and current(db,j) and item in j['inputs']),None)
            check(prior,'ALREADY_SUBMITTED',status=409)
            waiting[prior['id']]=prior
        else:
            check(a['state']=='SAVED','ALREADY_SUBMITTED',status=409)
        check(a not in marks,'DUPLICATE_INPUT',status=409)
        marks.append(a)
    for jid,prior in waiting.items():
        check(all(old in items for old in prior['inputs']) and any(
            b['state']=='SAVED' and follows(a,b)
            for a in prior['_inputs'] if a.get('incomplete') for b in marks),'CONTIGUOUS_CONTEXT_REQUIRED',status=409)
        prior.update(state='SUPERSEDED',stage='LINKED')
        db.put('job',prior)
        db.put('pending',dict(id=jid,recording_id=rec['id'],state='LINKED'))
    groups=[]
    high=-1
    for a in sorted(marks,key=lambda a:(a['_lo'],a['id'])):
        # Touching breaks are separate. Only an explicitly open tail joins the next range.
        if a['_lo']>high or (a['_lo']==high and not any(
                follows(old,b) for old in groups[-1] if old.get('incomplete') and old['_hi']==high for b in marks)):
            groups.append([])
        groups[-1].append(a)
        high=max(high,a['_hi'])
    sub=dict(id=uid('sub'),recording_id=rec['id'],job_ids=[],items=items,state='QUEUED',mode='OFFLINE',simulation=True,**total(marks))
    if analysis:
        sub.update(mode='LOCAL',simulation=False)
    if manual:
        sub.update(mode='MANUAL',state='REVIEW_REQUIRED')
    for group in groups:
        jid=uid('job')
        sub['job_ids'].append(jid)
        job=dict(id=jid,recording_id=rec['id'],submission_id=sub['id'],state='QUEUED',stage='MOCK',
                 progress_pct=0,elapsed='00:00:00',error=None,review_ids=[],simulation=True,_inputs=group,
                 time_basis='RECORDING',warnings=rec['warnings'],
                 inputs=[dict(annotation_id=a['id'],revision=a['revision']) for a in group],attempts=0)
        if analysis:
            from .local_media import settings
            job.update(simulation=False,stage='LOCAL_ANALYSIS',_settings=settings(),_provider=provider_config)
            if not manual:
                from .orchestrator import setup
                setup(job,processing_mode)
        if manual:
            from .manual import stage
            stage(db,job)
            from .review_data import relationships
            relationships(db,rec['id'])
        db.put('job',job)
        db.put('outbox',dict(id=jid,recording_id=rec['id'],state='PROCESSED' if manual else 'QUEUED'))
    for mark in marks:
        mark['state']='SUBMITTED'
        db.put('annotation',mark)
    return db.put('submission',sub)


def mock(db,job):
    start=time.monotonic()
    if not current(db,job):
        job.update(state='SUPERSEDED',stage='STALE')
    else:
        marks=job['_inputs']
        lo=min(a['_lo'] for a in marks)
        hi=max(a['_hi'] for a in marks)
        rid=job['recording_id']
        found=set()
        def propose(mark,l,h,kind,placement,track,brand=None,product=None,comparison='UNCERTAIN'):
            if (l,h,track,placement) in found:
                return
            found.add((l,h,track,placement))
            ids=[a['id'] for a in marks if a['_lo']<h and a['_hi']>l]
            events=[]
            for panel in (['bottom','left'] if placement=='LB' else ['scene']):
                ev=dict(id=uid('ev'),recording_id=rid,origin='MOCK',simulation=True,view=panel,time_basis='RECORDING',
                        **timing(l,h),preview_url=f'{BASE}/recordings/{rid}/preview',transcript=None,
                        roman_hindi=None,english=None,mixed=None)
                db.put('evidence',ev)
                events.append(ev['id'])
            proposal=dict(id=uid('prop'),decision='REVIEW',track=track,role=kind,placement=placement,
                features=[k for k in mark['type_codes'] if k in ('QR','BM')],brand_name=brand,
                product_name=product,product_id='P001' if product else None,evidence_ids=events,**timing(l,h))
            for field,value in (('start',l),('end',h)):
                token=next((m.get(field+'_ref') for m in marks if m['_lo' if field=='start' else '_hi']==value
                            and m.get(field+'_ref')),None)
                proposal[field+'_ref']=token
            review=dict(id=uid('rev'),recording_id=rid,job_id=job['id'],annotation_ids=ids,state='OPEN',origin='MOCK',
                simulation=True,comparison=comparison,manual=dict(annotation_id=mark['id'],type_codes=mark['type_codes']),
                reason='Simulated lower strip and side panel share timing.' if comparison=='MISMATCH' else 'Simulated fixture for operator review.',
                proposal=proposal,occurrence_ids=[])
            if mark['taxonomy_version']=='v2':
                labels={}
                if product:
                    labels['ad_category']='PRODUCT_BRAND'
                if placement=='LB' and brand=='Goldiee':
                    labels.update(sentiment='NEUTRAL',sentiment_target=brand,
                                  sentiment_evidence='Only the brand and product name are shown.')
                if placement=='INT':
                    labels['ad_category']='TEASER'
                cls.attach(review,mark,labels)
            db.put('review',review)
            job['review_ids'].append(review['id'])
        incomplete=[a for a in marks if a.get('incomplete')]
        waiting=any(not any(follows(a,b) for b in marks) for a in incomplete)
        if waiting:
            job.update(state='WAITING_CONTEXT',stage='NEEDS_NEXT',next_action='Extend selection or submit adjacent saved revisions')
            db.put('pending',dict(id=job['id'],recording_id=rid,state='NEEDS_NEXT',**timing(lo,hi)))
        else:
            # Single simulated inspection of the union. No inferred media content.
            broad=[]
            for mark in marks:
                if mark['scope']=='ITEM':
                    continue
                if broad and mark['_lo']<broad[-1]['_hi']:
                    broad[-1]['_hi']=max(broad[-1]['_hi'],mark['_hi'])
                else:
                    broad.append(dict(mark))
            for a in broad:
                lo,hi=a['_lo'],a['_hi']
                hints=[cls.hints(m) for m in marks if m['scope']=='ITEM' and m['_lo']<hi and m['_hi']>lo]
                # Explicitly timed main items replace the generic two-spot fixture.
                if not any('FS' in codes or 'BM' in codes for codes in hints):
                    end=min(hi,lo+20000)
                    propose(a,lo,end,'COMMERCIAL','FS','MAIN')
                    if end<hi:
                        propose(a,end,min(end+15000,hi),'COMMERCIAL','FS','MAIN','Goldiee','Garam Masala')
                if hi-lo>=15000 and not any('BB' in codes or 'LB' in codes for codes in hints):
                    propose(a,lo+5000,lo+15000,'COMMERCIAL','LB','OVERLAY','Goldiee','Garam Masala')
            for a in marks:
                if a['scope']!='ITEM' or a.get('incomplete'):
                    continue
                codes=cls.hints(a)
                place=next((c for c in codes if c in cls.CODES['positions']),'UNKNOWN')
                l=a['_lo']
                while True:
                    prior=next((b for b in incomplete if follows(b,dict(a,_lo=l))),None)
                    if not prior:
                        break
                    l=prior['_lo']
                if 'BB' in codes or 'LB' in codes:
                    propose(a,l,a['_hi'],'COMMERCIAL','LB','OVERLAY','Goldiee','Garam Masala','MISMATCH' if 'BB' in codes else 'AGREES')
                elif 'SP' in codes:
                    propose(a,l,a['_hi'],'SPONSOR',place,'OVERLAY','Tata Motors')
                elif 'BM' in codes and place=='UNKNOWN':
                    propose(a,l,a['_hi'],'EDITORIAL','IN_SCENE','MAIN',comparison='NO_AD')
                else:
                    known=place=='FS' and 'PR' not in codes
                    propose(a,l,a['_hi'],'PROMO' if 'PR' in codes else 'COMMERCIAL',place,
                        cls.lane(place),'Goldiee' if known else None,'Garam Masala' if known else None)
            job.update(state='REVIEW_REQUIRED',stage='VERIFY_PLACEMENT',progress_pct=100)
    job.update(elapsed=clock(round((time.monotonic()-start)*1000)),attempts=job['attempts']+1)
    db.put('job',job)
    db.put('outbox',dict(id=job['id'],recording_id=job['recording_id'],state='PROCESSED'))


def validate_corrected(item,rec,home,allowed,db,v2=False):
    required='start_time end_time role track placement features brand_name product_name product_id evidence_ids'
    if v2:
        required+=' '+' '.join(cls.LABELS)
    fields(item,required+' start_ref end_ref duration transcript notes offer variant',required)
    for name in ('transcript','notes','offer','variant'):
        check(item.get(name) is None or string(item[name],16000),'INVALID_TEXT',name)
    if v2:
        cls.validate_labels(item,[item['placement']])
    times=timing(*(boundary(home,rec,item[s+'_time'],item.get(s+'_ref'),s+'_time') for s in ('start','end')))
    check(item.get('duration',times['duration'])==times['duration'],'INVALID_DURATION')
    item.update(times)
    check(item['role'] in ('COMMERCIAL','SPONSOR','PROMO','EDITORIAL','UNKNOWN') and item['placement'] in (cls.CODES['positions'] if v2 else PLACEMENTS)
        and item['track'] in ('MAIN','OVERLAY','INTEGRATION','AUDIO'))
    check(isinstance(item['features'],list) and all(string(k) and k in (cls.CODES['types'] if v2 else TAGS) for k in item['features']))
    ev=item['evidence_ids']
    check(isinstance(ev,list) and ev and all(string(k) and k in allowed for k in ev),'INVALID_EVIDENCE')
    for name in ('brand_name','product_name'):
        check(item[name] is None or string(item[name]))
    if item['product_id'] is not None:
        check(item['role'] in ('COMMERCIAL','SPONSOR'))
        product=db.find('product',item['product_id'])
        brand=db.find('brand',product['brand_id'])['name']
        check(product['name'].casefold()==(item['product_name'] or '').strip().casefold()
              and brand.casefold()==(item['brand_name'] or '').strip().casefold(),'IDENTITY_CONFLICT')
        item.update(brand_name=brand,product_name=product['name'])
    return item


def decide(db,review,data,rec,home):
    fields(data,'action proposal_ids reason items adjust regions','action proposal_ids reason')
    check(string(data['reason'],1000))
    job=db.find('job',review['job_id'])
    check(current(db,job) and job['state']=='REVIEW_REQUIRED','STALE_JOB',status=409)
    ids=data['proposal_ids']
    action=data['action']
    check(isinstance(ids,list) and ids and all(string(i) for i in ids) and len(set(ids))==len(ids)
          and review['proposal']['id'] in ids)
    check(action in ('REJECT','ACCEPT_PROPOSAL','KEEP_MANUAL','SPLIT','EDIT','MERGE','PRESERVE_PRIOR'))
    if review['origin']=='MANUAL':
        check(action in ('EDIT','REJECT','MERGE','SPLIT','PRESERVE_PRIOR'),'CONFIRM_MANUAL_FIELDS','action')
    if not review['simulation'] and action=='ACCEPT_PROPOSAL':
        check(review['confidence'] not in ('UNCONFIRMED','INSUFFICIENT_EVIDENCE','VISUAL_REVIEW'),
              'REQUIRES_EXPLICIT_REVIEW','action')
    reviews=[db.find('review',i) for i in job['review_ids']]
    selected=[r for r in reviews if r['proposal']['id'] in ids]
    check(len(selected)==len(ids) and all(r['state']=='OPEN' for r in selected),'REVIEW_CONFLICT',status=409)
    check(len(ids)>1 if action=='MERGE' else len(ids)==1)
    proposals=sorted([r['proposal'] for r in selected],key=lambda p:p['_lo'])
    origin=proposals[0]
    check(all(p['track']==origin['track'] and p['placement']==origin['placement'] for p in proposals)
        and all(a['_hi']==b['_lo'] for a,b in zip(proposals,proposals[1:])),'UNRELATED_PROPOSALS')
    evidence={e for p in proposals for e in p['evidence_ids']}
    v2=any(r.get('taxonomy_version')=='v2' for r in selected)
    if action in ('SPLIT','EDIT','MERGE'):
        items=data.get('items')
        check(isinstance(items,list) and (2<=len(items)<=100 if action=='SPLIT' else len(items)==1))
        for item in items:
            validate_corrected(item,rec,home,evidence,db,v2)
            if review['origin']=='MANUAL':
                check(item['role']!='UNKNOWN','CLASSIFICATION_REQUIRED','role')
        if action=='EDIT' and data.get('adjust') is True:
            from .selective import merge
            a,b=items[0]['_lo'],items[0]['_hi']
            check(a<origin['_hi'] and b>origin['_lo'] and any(x<=a<b<=y for x,y in
                  merge([(m['_lo'],m['_hi']) for m in job['_inputs']])),'OUTSIDE_SELECTION')
        else:
            check(items[0]['_lo']==origin['_lo'] and items[-1]['_hi']==proposals[-1]['_hi']
                and all(a['_hi']==b['_lo'] for a,b in zip(items,items[1:])),'INVALID_PARTITION')
    else:
        check('items' not in data)
        items=[] if action in ('REJECT','PRESERVE_PRIOR') else [dict(origin)]
        if action=='KEEP_MANUAL':
            tags=cls.hints(review['manual'])
            check(tags,'MISSING_MANUAL_TYPE')
            place=next((c for c in tags if c in cls.CODES['positions']),'UNKNOWN')
            if v2:
                check(len(review['manual']['position_codes'])<=1,'AMBIGUOUS_POSITION','position_codes')
                items[0].update({k:review['manual'][k] for k in cls.LABELS})
                cls.validate_labels(items[0],[place])
            items[0].update(placement=place,track=cls.lane(place),
                role='SPONSOR' if 'SP' in tags else 'PROMO' if 'PR' in tags else origin['role'])
            if v2:
                items[0]['features']=[t for t in tags if t in ('QR','PP','ST','BM')]
            if items[0]['role']=='PROMO':
                items[0].update(product_id=None,brand_name=None,product_name=None)
    regions=review.get('_regions',[])
    check(all(region_key(r.get('_regions',[]))==region_key(regions) for r in selected),'REGION_CONFLICT')
    if 'regions' in data:
        check(action=='EDIT' and isinstance(data['regions'],list) and len(data['regions'])<=50)
        for box in data['regions']:
            fields(box,'x y w h group','x y w h group')
            check(string(box['group']) and all(type(box[k]) in (int,float) and 0<=box[k]<=1 for k in ('x','y','w','h'))
                  and box['w']>0 and box['h']>0 and box['x']+box['w']<=1 and box['y']+box['h']<=1,'INVALID_REGION')
        regions=data['regions']
    def occurrence_id(x):
        parts=(rec['id'],x['track'],x['_lo'],x['_hi'],x['placement'] if x['track']=='OVERLAY' else '')
        return 'occ_'+(key(*parts,region_key(regions)) if regions else key(*parts))[:32]
    published=[]
    rid=rec['id']
    if v2:
        for item in items:
            check(item['role']!='UNKNOWN' and item['placement']!='UNKNOWN','CLASSIFICATION_REQUIRED','role')
            # Fixture A's editorial brand mention is the main programme, alongside two overlays.
            editorial_main=item['role']=='EDITORIAL' and item['placement']=='IN_SCENE' and item['track']=='MAIN'
            check(editorial_main or item['track']==cls.lane(item['placement']),'TRACK_CONFLICT','track')
            if item['role']=='EDITORIAL':
                check(not any(item.get(k) for k in ('product_id','ad_category')),'EDITORIAL_CONFLICT','role')
    if action=='PRESERVE_PRIOR':
        # A replay can include only one part of a previously merged or split event.
        # Keep the entire earlier resolution. Do not publish, crop or replace its evidence.
        check(not review['simulation'] and review.get('_lineage'),'NO_PRIOR',status=409)
        previous=[r for r in db.rows('review',rid) if r.get('_lineage')==review['_lineage']
                  and r['state']=='RESOLVED']
        check(previous and all(set(r['occurrence_ids'])==set(previous[0]['occurrence_ids']) for r in previous),
              'NO_UNAMBIGUOUS_PRIOR',status=409)
        published=previous[0]['occurrence_ids']
        for oid in published:
            saved=db.find('occurrence',oid)
            check(saved['recording_id']==rid and saved['state']=='VERIFIED','STALE_PRIOR',status=409)
    elif not review['simulation']:
        lineage={r.get('_lineage') for r in selected if r.get('_lineage')}
        for previous in db.rows('review',rid):
            if previous.get('_lineage') not in lineage or previous['state']!='RESOLVED':
                continue
            check(action!='REJECT' or not previous['occurrence_ids'],'PROTECTED_DECISION',status=409)
            if previous and action!='REJECT':
                expected={occurrence_id(x) for x in items}
                check(expected==set(previous['occurrence_ids']),'PROTECTED_DECISION',status=409)
    for item in items:
        oid=occurrence_id(item)
        prior=db.find('occurrence',oid,False)
        if prior and prior['state']=='VERIFIED':
            check(all(prior.get(k)==item.get(k) for k in ('product_id','brand_name','product_name','role','placement','features','transcript','offer','variant','notes',*cls.LABELS)),
                  'PROTECTED_DECISION',status=409)
            row=prior
        else:
            from .airing import no_overlap
            no_overlap(db,rid,item)
            for saved in db.rows('occurrence',rid):
                if saved['state']!='VERIFIED':continue
                if not review['simulation']:
                    for source in saved['review_ids']:
                        old=db.find('review',source)
                        check(not any(old.get('_lineage')==r.get('_lineage') and old['id']!=r['id']
                                      for r in selected),'PROTECTED_DECISION',status=409)
                if item['track']=='OVERLAY' and regions and saved.get('_regions'):
                    def disjoint(a,b):
                        return any(a[k]+a[w]<=b[k] or b[k]+b[w]<=a[k] for k,w in [('x','w'),('y','h')])
                    if all(disjoint(a,b) for a in regions for b in saved['_regions']):
                        continue
                if saved['track']==item['track'] and (item['track']=='MAIN' or saved['placement']==item['placement']):
                    check(saved['_hi']<=item['_lo'] or saved['_lo']>=item['_hi'],'AMBIGUOUS_OVERLAP',status=409)
            row=dict(item,revision=prior['revision'] if prior else 0)
            if v2:
                row['taxonomy_version']='v2'
            row.update(id=oid,_regions=regions,regions=regions,decision='COMPLETE',recording_id=rid,state='VERIFIED',
                       simulation=review['simulation'],origin=review['origin'],review_ids=[])
            if review['origin']=='LOCAL' and action not in ('SPLIT','MERGE') and 'regions' not in data and item['_lo']==origin['_lo'] and item['_hi']==origin['_hi']:
                from .analysis_worker import remember
                remember(db,review,row)
        row['revision']=row.get('revision',0)+1
        row['review_ids']=sorted(set(row['review_ids']+[r['id'] for r in selected]))
        db.put('occurrence',row)
        published.append(oid)
    for r in selected:
        if v2:
            r['final_items']=[public(db.find('occurrence',oid)) for oid in published]
        r.update(state='RESOLVED',action=action,reason_for_decision=data['reason'],revision=r['revision']+1,
                 decided_by=db.actor,decided_at=now(),occurrence_ids=published)
        db.put('review',r)
    if all(r['state']=='RESOLVED' for r in reviews) and all(
            db.find('review',v)['state']=='RESOLVED' for v in job.get('_linked_reviews',[])):
        job.update(state='COMPLETED',stage='DONE',progress_pct=100)
        db.put('job',job)
    for other in db.rows('job',rid):
        if other.get('_linked_reviews') and other['state']=='REVIEW_REQUIRED' and all(
                db.find('review',v)['state']=='RESOLVED' for v in other['review_ids']+other['_linked_reviews']):
            other.update(state='COMPLETED',stage='DONE',progress_pct=100)
            db.put('job',other)
    return dict(id=review['id'],state='RESOLVED',revision=review['revision']+1,occurrence_ids=published,simulation=review['simulation'])
