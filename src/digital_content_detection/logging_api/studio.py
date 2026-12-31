"""Local authenticated workspace. Domain writes share the original transaction and audit."""
from array import array
from bisect import bisect_left
from flask import g,request,Response,send_file
from .core import *
from . import library,review_data as view,selective,media,workflow,routing
from . import classification as cls

V='/api/v3'

def check_revision(item,row):
    check(item.get('revision')==row['revision'],'STALE_REVISION',status=412)

def history(db,vid):
    result=[]
    for blob, in db.db.execute("SELECT snapshot FROM audit WHERE ws=? AND kind='review' AND entity=? ORDER BY rowid",(db.ws,vid)):
        r=json.loads(blob)
        result.append(dict(revision=r['revision'],action=r.get('action',r['state']),reason=r.get('reason_for_decision'),
            actor=r.get('decided_by'),when=r.get('decided_at'),changes=view.compare_fields(db,r,r.get('final_items') or [])))
    return result

def span(rec,home,x):
    y=view.presentation(x)
    pts=media.mapping(home,rec['media_version'])[0]
    return dict(y,first=bisect_left(pts,x['_lo']),limit=bisect_left(pts,x['_hi']))

def valid_parent(db,parent,child):
    if not workflow.current(db,db.find('job',parent['job_id'])):return False
    if parent['state']!='RESOLVED' or parent['recording_id']!=child['recording_id']:return False
    region=child['proposal']
    return any(x['state']=='VERIFIED' and x['track']=='MAIN' and x['role'] in ('COMMERCIAL','SPONSOR','PROMO')
               and x['_lo']<region['_hi'] and x['_hi']>region['_lo']
               for x in (db.find('occurrence',oid) for oid in parent['occurrence_ids']))

def register(app,home,record,answer,require,guard):
    app.url_map.redirect_defaults=False
    @app.get('/studio/<asset>')
    @app.get('/recordings/',defaults=dict(asset='index.html'))
    @app.get('/logging/',defaults=dict(asset='index.html'))
    @app.get('/qc/',defaults=dict(asset='index.html'))
    @app.get('/reports/',defaults=dict(asset='index.html'))
    @app.get('/imports/',defaults=dict(asset='index.html'))
    def studio_asset(asset):
        if asset=='status':
            return answer(dict(instance=hashlib.sha256(str(home.resolve()).encode()).hexdigest()[:24]))
        check(asset in ('index.html','studio.css','studio.js'),'NOT_FOUND',status=404)
        return send_file(Path(__file__).with_name('studio')/asset)

    @app.get(V+'/library')
    def shelf():
        require('read')
        return answer(dict(view.shelf(g.db,home,g.role=='admin'),sources=g.db.rows('source')))

    @app.post(V+'/scan')
    def scan():
        require('admin')
        library.launch(home)
        return answer(dict(state='Requested'),202)

    @app.post(V+'/prepare/<rid>')
    def prepare(rid):
        require('admin')
        rec=record(rid,False)
        guard(rec)
        check(rec.get('linked_media') and rec['state'] in ('FAILED','PREVIEW_REQUIRED'))
        library.resolve(home,rec['media_version'],original=True)
        rec.update(state='PREPARING',revision=rec['revision']+1)
        return answer(g.db.put('recording',rec))

    @app.post(V+'/relink/<rid>')
    def relink(rid):
        require('admin')
        target=record(rid,False)
        guard(target)
        donor=record(g.body.get('from_id'),False)
        check(target.get('linked_media') and donor.get('linked_media') and donor['id']!=rid and
              target['_sha']==donor['_sha'] and target['direct']==donor['direct'],'CONTENT_MISMATCH')
        check(g.body.get('verified_same_asset') is True,'RELINK_CONFIRMATION')
        v=target['media_version']
        path=library.resolve(home,donor['media_version'],original=True)
        info=json.loads((home/donor['media_version']/'locator.json').read_text(encoding='utf8'))
        store=library.Folder(info['root'])
        check(store.path(info['key'])==path and store.revision(info['key'])==info['stamp'],'STALE_ASSET')
        library.locate(home,v,store,info['key'],info['stamp'],target['direct'])
        target.update(revision=target['revision']+1,relinked_from=donor['media_version'])
        g.db.put('recording',target)
        return answer(dict(id=rid,state=target['state']))

    @app.post(V+'/assign')
    def assign():
        require('admin')
        db,b=g.db,g.body
        src=db.find('source',b.get('source_id'))
        check(src['id']!='src_unassigned')
        tz=b.get('timezone') or src['timezone']
        zone(tz)
        language=b.get('language') or src['language']
        check(string(language,64))
        values=dict(source_id=src['id'],language=language,timezone=tz)
        check(isinstance(b.get('items'),list) and b['items'])
        for i in b['items']:
            r=record(i['id'],False)
            check_revision(i,r)
            check(r['state']!='PREPARING','BUSY')
            check(not db.db.execute('select 1 from airing_part where ws=? and rid=?',(db.ws,r['id'])).fetchone(),'LINKED_AIRING')
            from .orchestrator import state,ACTIVE
            check(not any(state(j) in (*ACTIVE,'CANCELLING') for j in db.rows('job',r['id'])),'BUSY')
            r.update(values,platform=src['platform'],metadata_status='Confirmed source',revision=r['revision']+1)
            if b.get('date'):
                try:
                    day=datetime.strptime(b['date'],'%Y-%m-%d')
                    r.update(programme_date=day.date().isoformat(),broadcast_time=None,recording_start_utc=None)
                    if b.get('time'):
                        t=datetime.strptime(b['date']+' '+b['time'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=ZoneInfo(tz))
                        utc=t.astimezone(timezone.utc)
                        check(utc.astimezone(t.tzinfo)==t and t.utcoffset()==t.replace(fold=1).utcoffset(),'AMBIGUOUS_TIME')
                        r.update(recording_start_utc=utc.isoformat(),broadcast_time=b['time'],metadata_status='Verified')
                except ValueError:raise Fault(422,'INVALID_DATE')
            else:check(not b.get('time'),'DATE_REQUIRED')
            db.put('recording',r)
            if b.get('folder'):
                loc=db.db.execute('select relative_key from library_file where ws=? and version=? and state<>?',(db.ws,r['media_version'],'Missing')).fetchall()
                check(len(loc)==1,'FOLDER_UNKNOWN')
                db.db.execute('INSERT INTO folder_rule VALUES(?,?,?,?) ON CONFLICT(ws,storage,folder) DO UPDATE SET payload=excluded.payload',
                              (db.ws,library.STORE,Path(loc[0][0]).parent.as_posix(),json.dumps(values)))
        return answer(dict(updated=len(b['items'])))

    @app.get(V+'/resources')
    def scheduler_status():
        require('read')
        from .orchestrator import available
        return answer(available())

    @app.post(V+'/jobs/<jid>/<action>')
    def control(jid,action):
        require('submit')
        j=g.db.find('job',jid)
        check(g.role=='admin' or j['created_by']==g.db.actor,'FORBIDDEN',status=403)
        record(j['recording_id'])
        check(not j['simulation'] and workflow.current(g.db,j),'STALE_JOB')
        from . import orchestrator as orch
        fields(g.body,'processing_mode')
        check(j.get('_settings'),'INVALID_TRANSITION',status=409)
        mode=g.body.get('processing_mode')
        if mode is not None:
            check(mode in ('AUTO','LOW_MEMORY','PERFORMANCE'))
            if not j.get('mode') in ('VISUAL_ONLY','TRANSCRIPTION_ONLY'):j['mode']=mode
        if action=='speech':
            check(j.get('mode')=='VISUAL_ONLY' and j['state'] in ('COMPLETED','REVIEW_REQUIRED')
                and orch.state(j) in ('COMPLETED','REVIEW_REQUIRED'),'INVALID_TRANSITION',status=409)
            rec=record(j['recording_id'])
            check(rec['has_audio'],'INVALID_AUDIO')
            from .local_media import settings
            check(settings()['speech'],'SPEECH_DISABLED')
            orch.add_speech(g.db,j,rec)
        else:orch.control(j,action)
        return answer(g.db.put('job',j))

    @app.get(V+'/queue')
    def queue():
        require('review')
        try:return answer(view.queue(g.db,request.args,g.role=='admin'))
        except (ValueError,TypeError):raise Fault(422,'INVALID_FILTER')

    @app.get(V+'/detail/<vid>')
    def studio_detail(vid):
        require('review')
        db=g.db
        r=db.find('review',vid)
        rec=record(r['recording_id'])
        routing.describe(db,r)
        job=db.find('job',r['job_id'])
        p=r['proposal']
        peers=[x['proposal'] for x in db.rows('review',rec['id']) if x['job_id']==job['id'] and x['state']=='OPEN'
               and x['proposal']['_lo']==p['_hi'] and x['proposal']['placement']==p['placement']]
        links=view.links(db,vid)
        for link in links:
            parent=db.find('review',link['parent'])
            prop=parent['proposal']
            link.update(eligible=valid_parent(db,parent,r),label=prop['start_time']+' - '+prop['end_time']+' '+(prop.get('brand_name') or prop['id'][-8:]))
        return answer(dict(stages=job.get('stages'),additional=db.find('supplement',vid,False),review=r,proposal=span(rec,home,p),marks=[span(rec,home,m) for m in job['_inputs'] if m['id'] in r['annotation_ids']],
          evidence=[db.find('evidence',i) for i in p['evidence_ids']],regions=r.get('_regions',[]),masks=view.geometry(r),
          final=[span(rec,home,db.find('occurrence',i)) for i in r['occurrence_ids']],history=history(db,vid),
          links=links,peers=peers))

    @app.get(V+'/frames/<rid>')
    def frames(rid):
        check(g.role!='viewer','FORBIDDEN',status=403)
        r=record(rid)
        return Response(array('Q',media.mapping(home,r['media_version'])[0]).tobytes(),mimetype='application/octet-stream')

    @app.get(V+'/timeline/<rid>')
    def timeline(rid):
        check(g.role!='viewer','FORBIDDEN',status=403)
        rec=record(rid)
        db=g.db
        marks=[span(rec,home,m) for m in db.rows('annotation',rid)]
        lanes=[]
        jobs={j['id']:j for j in db.rows('job',rid)}
        seen=set()
        for r in db.rows('review',rid):
            if r['state']=='OPEN' and not workflow.current(db,jobs[r['job_id']]):continue
            events=[db.find('occurrence',i) for i in r['occurrence_ids']]
            for p in events or [r['proposal']]:
                if p['id'] in seen:continue
                seen.add(p['id'])
                lanes.append(dict(span(rec,home,p),vid=r['id'],status=view.outcome(r,events)))
        return answer(dict(marks=marks,lanes=lanes,offset=rec.get('_audio_offset',0) if rec.get('direct') else 0))

    @app.route(V+'/draft/<rid>/<item>',methods=['GET','PUT'])
    def draft(rid,item):
        rec=record(rid)
        require('tag' if item=='new' else 'review')
        k=(g.db.ws,g.db.actor,rid,item)
        if request.method=='PUT':
            check(g.body.get('version')==rec['media_version'],'STALE_DRAFT')
            g.db.db.execute('insert into qc_draft values(?,?,?,?,?) on conflict(ws,actor,rid,item) do update set payload=excluded.payload',(*k,json.dumps(g.body)))
            return answer(dict(saved=True))
        row=g.db.db.execute('select payload from qc_draft where ws=? and actor=? and rid=? and item=?',k).fetchone()
        return answer(json.loads(row[0]) if row else {})

    @app.post(V+'/relation/<vid>')
    def relation(vid):
        require('review')
        db=g.db
        r=db.find('review',vid)
        guard(r)
        record(r['recording_id'])
        b=g.body
        why=b.get('reason')
        check(string(why,1000),'REASON_REQUIRED')
        job=db.find('job',r['job_id'])
        check(workflow.current(db,job),'STALE_JOB')
        if b.get('action')=='REOPEN':
            check(r['state']=='RESOLVED','NOT_RESOLVED')
            ids=r['occurrence_ids']
            affected=[r]
            for oid in ids:
                e=db.find('occurrence',oid)
                check(e['state']=='VERIFIED' and not e.get('parts'),'PROTECTED_DECISION')
                for v in e['review_ids']:
                    other=db.find('review',v)
                    check(other['job_id']==job['id'] and other['occurrence_ids']==ids,'PROTECTED_DECISION')
                    if other not in affected:affected.append(other)
                e.update(state='SUPERSEDED',revision=e['revision']+1,reversal_reason=why)
                db.put('occurrence',e)
            for rev in affected:
                check(not db.db.execute("SELECT 1 FROM qc_link WHERE ws=? AND parent=? AND relation='Part of main'",(db.ws,rev['id'])).fetchone(),
                      'REOPEN_GROUPED_CHILD_FIRST',status=409)
                rev.update(action='REOPEN',state='OPEN',occurrence_ids=[],final_items=[],reason_for_decision=why,
                           decided_at=now(),decided_by=db.actor,revision=rev['revision']+1)
                db.put('review',rev)
            db.db.execute("UPDATE qc_link SET relation='Related' WHERE ws=? AND child=? AND relation='Part of main'",(db.ws,vid))
            job.update(state='REVIEW_REQUIRED',stage='REOPENED')
            for other in db.rows('job',r['recording_id']):
                if vid in other.get('_linked_reviews',[]) and workflow.current(db,other):
                    other.update(state='REVIEW_REQUIRED',stage='LINKED_REVIEW')
                    db.put('job',other)
        else:
            check(r['state']=='OPEN' and b.get('action') in ('PART_OF','SEPARATE'))
            if b['action']=='PART_OF':check(valid_parent(db,db.find('review',b.get('parent')),r),'INVALID_PARENT')
            label='Part of main' if b['action']=='PART_OF' else 'Separate'
            q=db.db.execute('UPDATE qc_link SET relation=? WHERE ws=? AND child=? AND parent=?',
                            (label,db.ws,vid,b.get('parent')))
            check(q.rowcount==1,'MISSING_PARENT')
            r.update(action=b['action'],reason_for_decision=why,revision=r['revision']+1,decided_at=now(),decided_by=db.actor)
            if b['action']=='PART_OF':
                r.update(state='RESOLVED',parent=b['parent'])
            db.put('review',r)
            if all(db.find('review',i)['state']=='RESOLVED' for i in job['review_ids']+job.get('_linked_reviews',[])):
                job.update(state='COMPLETED',stage='DONE')
        db.put('job',job)
        return answer(r)

    @app.post(V+'/join')
    def join():
        require('review')
        from .airing import join_marks
        return answer(join_marks(g.db,home,record,g.body))

    @app.get(V+'/clip/<rid>/<vid>')
    def clip(rid,vid):
        require('review')
        rec=record(rid)
        r=g.db.find('review',vid)
        check(r['recording_id']==rid)
        p=r['proposal']
        if request.args.get('event'):
            check(request.args['event'] in r['occurrence_ids'])
            p=g.db.find('occurrence',request.args['event'])
        if request.args.get('part'):
            check(p.get('parts') and any(x['recording_id']==request.args['part'] for x in p['parts']))
            rec=record(request.args['part'])
            part=next(x for x in p['parts'] if x['recording_id']==rec['id'])
            p=g.db.find('annotation',part['mark'])
            check(p.get('linked_airing')==request.args['event'] and p['media_version']==rec['media_version'],'STALE_MARK')
        from .airing import playback
        return playback(home,rec,p)
