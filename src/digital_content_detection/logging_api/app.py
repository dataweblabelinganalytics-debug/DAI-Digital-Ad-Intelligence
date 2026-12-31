"""Loopback-only Phase 1 sandbox service."""
import os,time,shutil
from flask import Flask,request,g,jsonify,send_file,Response,current_app
from werkzeug.exceptions import HTTPException
from .core import *
from . import media
from . import reporting
from . import classification as cls
from .workflow import tags,submit,decide,mock,current

MARK='media_version taxonomy_version scope start_time end_time type_codes'
OPTIONAL=' regions note start_ref end_ref incomplete position_codes '+' '.join(cls.LABELS)
META='title programme_name timezone language source_reference recording_start_utc'
COOKIE='dai_session'


def metadata(body):
    for k,v in body.items():
        if k in ('programme_name','source_reference','recording_start_utc') and v is None:
            continue
        check(string(v,500),'INVALID_METADATA',k)
        if k=='timezone':
            zone(v)
        if k=='recording_start_utc':
            try:
                check(datetime.fromisoformat(v).utcoffset().total_seconds()==0)
            except (ValueError,AttributeError):
                raise Fault(422,'INVALID_DATE',k)


def worker_once(home,*,mock=None):
    # A process lock covers work performed outside the SQLite write transaction.
    # The OS releases it after a crash, so an interrupted RUNNING job is recoverable.
    from .bundle import exclusive
    lock=home/'worker-claim'
    if lock.resolve()!=lock:
        raise ValueError('linked worker lock')
    lock.mkdir(exist_ok=True)
    with exclusive(lock):
        from .bounded_asr import engine
        engine.maintain()
        # Across profiles only one expensive application job may execute at once.
        machine=home.parent/'scheduler-lock'
        machine.mkdir(exist_ok=True)
        from .bundle import checked
        try:
            with exclusive(checked(machine)):
                return _worker_once(home,transport=mock)
        except RuntimeError as exc:
            if str(exc).startswith('Profile already running.'):return False
            raise


def _worker_once(home,*,transport=None):
    db=Storage(home/'demo.sqlite3')
    job=None
    try:
        if transport is not None:
            from .routing import dispatch
            if dispatch(db,home,transport):
                return True
        db.start()
        if reporting.generate_next(db,home):
            db.db.commit()
            return True
        row=db.db.execute("select ws,payload from recording where state='PREPARING' order by id limit 1").fetchone()
        if row:
            from .bounded_asr import engine
            engine.maintain(heavy=True)
            db.ws,blob=row
            rec=json.loads(blob)
            db.db.commit()
            try:
                if rec.get('linked_media'):
                    from .library import resolve
                    media.prepare(home,rec,source=resolve(home,rec['media_version'],original=True))
                else:media.prepare(home,rec)
            except Exception:
                rec.update(state='FAILED',warnings=['MEDIA_VALIDATION_FAILED'],frame_lookup=False)
            db.start()
            if db.find('recording',rec['id'])['state']=='PREPARING':
                db.put('recording',rec)
        else:
            row=db.db.execute("select ws,payload from object_store where kind='job' and state in ('QUEUED','RUNNING') order by state desc,id limit 1").fetchone()
            from . import orchestrator as orch
            task=orch.choose(db,bool(row))
            if task:
                orch.run(db,home,task)
                return True
            if not row:
                return False
            db.ws,blob=row
            job=json.loads(blob)
            local=not job['simulation']
            try:
                if local:
                    from .analysis_worker import process
                    process(db,home,job,mock=transport)
                else:
                    mock(db,job)
            except Exception as exc:
                db.db.rollback()
                db.start()
                job=db.find('job',job['id'])
                import subprocess
                code='WORKER_ERROR'
                if local and isinstance(exc,(OSError,subprocess.SubprocessError)):code='DECODER_FAILURE'
                if isinstance(exc,MemoryError):code='RAM_VISUAL'
                if job['state'] not in ('PAUSED','CANCELLED'):
                    job.update(state='FAILED',attempts=job['attempts']+1,stage=code,
                        error=dict(code=code,message='Local worker failed ('+type(exc).__name__+').',retryable=True))
                    if job.get('stages'):
                        for name,val in job['stages'].items():
                            if val=='RUNNING':job['stages'][name]='FAILED'
                from .selective import Cancelled
                from .bounded_asr import SpeechPressure
                if isinstance(exc,SpeechPressure):
                    job=db.find('job',job['id'])
                    job.update(state='PAUSED',stage=exc.code,error=dict(code=exc.code,message=str(exc),retryable=True))
                if isinstance(exc,Cancelled):
                    job=db.find('job',job['id'])
                    if job['state']!='CANCELLED':job.update(state='PAUSED',stage='RESUME_REQUIRED',error=None)
                db.put('job',job)
        db.db.commit()
        if job and job.get('processing',{}).get('state')=='QUEUED' and not db.db.execute(
                "select 1 from object_store where kind='job' and state='QUEUED' limit 1").fetchone():
            db.start()
            fresh=db.find('job',job['id'])
            if orch.state(fresh)=='QUEUED':orch.run(db,home,fresh)
        return True
    finally:
        db.db.close()


def worker(home,stop,health=None):
    if health is None:
        health={}
    while not stop.is_set():
        try:
            health['last_poll_utc']=now()
            worked=worker_once(home)
            health['last_error']=None
            if worked:
                continue
        except sqlite3.Error as exc:
            health['last_error']=type(exc).__name__
        stop.wait(.5)


def require(permission):
    check(permission in ROLES[g.role],'FORBIDDEN',status=403)


def record(rid,ready=True):
    rec=g.db.find('recording',rid)
    check(g.role=='admin' or g.db.assigned(rid),'NOT_ASSIGNED',status=403)
    if ready:
        check(rec['state']=='READY','NOT_READY',status=409)
    g.rid=rid
    return rec


def scoped(kind,id):
    obj=g.db.find(kind,id)
    record(obj['recording_id'])
    return obj


def guard(obj):
    check(request.headers.get('If-Match')==f'"{obj["revision"]}"','STALE_REVISION',status=412)


def page(rows):
    cursor=request.args.get('cursor')
    limit=request.args.get('limit','50')
    check(re.fullmatch('[0-9]{1,3}',limit) and 1<=int(limit)<=200,'INVALID_LIMIT')
    if cursor:
        offset=next((i+1 for i,r in enumerate(rows) if r['id']==cursor),None)
        check(offset is not None,'INVALID_CURSOR')
        rows=rows[offset:]
    results=rows[:int(limit)]
    return jsonify(items=public(results),next_cursor=results[-1]['id'] if len(rows)>len(results) else None)


def answer(data,status=200):
    return jsonify(public(data)),status


def session_data(csrf):
    return dict(user=dict(id=g.db.actor,name=g.db.actor,role=g.role),workspace_id=g.db.ws,
        permissions=['can_'+a for a in ROLES[g.role]]+(['can_export'] if g.role=='admin' else []),
        csrf_token=csrf,simulation=not current_app.config['ANALYSIS'],
        capabilities=dict(live_enabled=False,frame_lookup=True,processing_mode='LOCAL' if current_app.config['ANALYSIS'] else 'OFFLINE',upload_extensions=['.mp4','.mkv'],
                          max_upload_bytes=media.LIMIT,resumable=False,external_ai=False,reports=g.role=='admin'))


def create_app(home=None,*,demo=False,analysis=False):
    if demo==analysis:
        raise RuntimeError('Select exactly one local profile')
    root=Path(__file__).resolve().parents[3]
    base=root/'work/dai/phase1'
    home=Path(home or base/('offline-analysis' if analysis else 'sandbox')).absolute()
    if not home.is_relative_to(base) or home==base or home.resolve()!=home or '..' in home.parts:
        raise ValueError('Use a private project sandbox')
    for p in [*reversed(home.parents),home]:
        if p.exists() and getattr(p.lstat(),'st_file_attributes',0)&1024:
            raise ValueError('linked storage')
    home.mkdir(parents=True,exist_ok=True)
    path=home/'demo.sqlite3'
    if path.exists() and (path.resolve()!=path or path.stat().st_nlink!=1):
        raise ValueError('linked database')
    provider=os.getenv('DAI_PROVIDER','openai')
    if provider not in ('openai','gemini'):
        raise ValueError('invalid mock selector')
    app=Flask(__name__,static_folder=None)
    # Per-process bootstrap for this loopback-only sandbox. Never persist it.
    app.config['LOCAL_BOOTSTRAP']=secrets.token_urlsafe(32)
    app.config.update(MAX_CONTENT_LENGTH=media.LIMIT+65536,MAX_FORM_PARTS=4,TRUSTED_HOSTS=['localhost','127.0.0.1'],
        DAI_HOME=home,ANALYSIS=analysis,PROVIDER=provider,MODEL=os.getenv('DAI_'+provider.upper()+'_MODEL','mock'))
    if path.exists():
        from .maintenance import snapshot
        probe=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
        try:
            legacy=not probe.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='taxonomy_option'").fetchone()
        finally:
            probe.close()
        if legacy:
            snapshot(path,home/(uid('pre_v2')+'.sqlite3'))
    migrate(path,analysis=analysis)

    @app.before_request
    def before():
        g.req=uid('req')
        check(request.remote_addr in ('127.0.0.1','::1'),'LOCAL_ONLY',status=403)
        if request.headers.get('Origin'):
            check(request.origin==request.host_url.rstrip('/'),'ORIGIN_DENIED',status=403)
        # Discovery is local-only and never reads a session or opens the database.
        if not request.url_rule or request.endpoint in {'home_status', 'api_status', 'favicon','desk','studio_asset'}:
            return
        db=g.db=Storage(path)
        write=request.method not in ('GET','HEAD','OPTIONS')
        login=request.path==BASE+'/session' and request.method=='POST'
        if request.method=='OPTIONS':
            return
        if not login:
            token=request.cookies.get(COOKIE,'')
            row=db.db.execute('''select l.ws,l.uid,m.role,l.csrf from login l join membership m
              on l.ws=m.ws and l.uid=m.uid where token=? and expires>?''',(key(token),int(time.time()))).fetchone()
            check(row,'SIGN_IN',status=401)
            db.ws,db.actor,g.role,g.csrf=row
            if write:
                check(request.headers.get('X-CSRF-Token')==g.csrf,'CSRF',status=403)
        if not write:
            db.db.execute('BEGIN')
            return
        if request.endpoint=='reports':
            require('admin')
        upload=request.endpoint=='recordings' and request.method=='POST'
        if upload:
            require('upload')
            check('file' in request.files and len(request.files.getlist('file'))==1,'FILE_REQUIRED')
            try:
                g.body=json.loads(request.form.get('metadata',''))
            except ValueError:
                raise Fault(422,'INVALID_METADATA')
            g.file=request.files['file']
            g.digest=hashlib.file_digest(g.file.stream,'sha256').hexdigest()
            g.size=g.file.stream.seek(0,2)
            g.file.stream.seek(0)
            check(0<g.size<=media.LIMIT,'SIZE_LIMIT',status=413)
        else:
            check(request.content_length is None or request.content_length<=65536,'SIZE_LIMIT',status=413)
            g.body=request.get_json(silent=True) if request.data else {}
        check(isinstance(g.body,dict))
        try:
            json.dumps(g.body,ensure_ascii=False,allow_nan=False).encode('utf8')
        except (ValueError,RecursionError):
            raise Fault(422,'INVALID_JSON')
        db.start()
        if request.method=='POST' and not login:
            intent=request.headers.get('Idempotency-Key')
            check(string(intent,128),'IDEMPOTENCY_KEY_REQUIRED')
            g.intent=(db.ws,db.actor,request.path,intent)
            g.fingerprint=key(g.body,getattr(g,'digest',None),request.headers.get('If-Match'))
            old=db.db.execute('select fingerprint,status,result,rid from replay where ws=? and actor=? and op=? and token=?',g.intent).fetchone()
            if old:
                if old[3]:
                    record(old[3],False)
                check(old[0]==g.fingerprint,'KEY_REUSED',status=409)
                g.intent=None
                return answer(json.loads(old[2]),old[1])

    @app.after_request
    def finish(response):
        response.headers['Cache-Control']='private, no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        if getattr(g,'db',None):
            db=g.db
            if response.status_code<300:
                if getattr(g,'intent',None):
                    db.db.execute('insert into replay values(?,?,?,?,?,?,?,?)',(*g.intent,g.fingerprint,
                       response.status_code,response.get_data(as_text=True),getattr(g,'rid',None)))
                db.db.commit()
            else:
                db.db.rollback()
        return response

    @app.teardown_request
    def close(error):
        if getattr(g,'db',None):
            g.db.db.close()

    @app.errorhandler(Exception)
    def fail(e):
        status=e.status if isinstance(e,Fault) else e.code if isinstance(e,HTTPException) else 503 if isinstance(e,sqlite3.OperationalError) else 500
        code=e.code if isinstance(e,Fault) else 'REQUEST_ERROR'
        field=getattr(e,'field',None)
        message={'INVALID_INTERVAL':'Choose an end after the start and within the recording.',
                 'STALE_REVISION':'Reload the current revision before reapplying changes.',
                 'KEY_REUSED':'Use a new key for a different request.'}.get(code,code.replace('_',' ').capitalize())
        return jsonify(error=dict(code=code,message=message,fields={field:code} if field else {},
            request_id=getattr(g,'req','unknown'),retryable=status in (429,503))),status

    @app.get('/')
    def home_status():
        if analysis:return send_file(Path(__file__).with_name("studio")/"index.html")
        return Response(
            "Digital Ad Intelligence backend is running.\n"
            f"Local {'offline analysis' if analysis else 'demo with simulated analysis'}. External AI is disabled.\n\n"
            f"API status: {BASE}/\n"
            f"Sign in via POST {BASE}/session to access recordings.\n"
            "The permanent frontend runs separately. Open /desk/ for local tagging.\n",
            mimetype='text/plain',
        )

    @app.get(BASE)
    @app.get(BASE+'/')
    def api_status():
        response=jsonify(service='DAI', status='running', api_base=BASE,
                       simulation=not analysis, external_ai=False, session_url=BASE+'/session')
        if request.headers.get('X-DAI-Local')=='bootstrap':
            response.headers['X-DAI-Local']=app.config['LOCAL_BOOTSTRAP']
        return response

    @app.get('/favicon.ico')
    def favicon():
        return Response(status=204)

    @app.route(BASE+'/session',methods=['POST','GET','DELETE'])
    def session():
        if request.method=='POST':
            fields(g.body,'email password','email password')
            user=next((u for u in USERS if g.body['email']==u+'@demo.local'),None)
            check(user and g.body['password']==app.config['LOCAL_BOOTSTRAP'],'SIGN_IN',status=401)
            g.db.ws,g.role=USERS[user]
            g.db.actor=user
            token=uid('session')
            csrf=uid('csrf')
            g.db.db.execute('insert into login values(?,?,?,?,?)',(key(token),g.db.ws,user,csrf,int(time.time())+28800))
            response=jsonify(session_data(csrf))
            response.set_cookie(COOKIE,token,httponly=True,samesite='Strict',path='/api')
            return response
        if request.method=='DELETE':
            g.db.db.execute('delete from login where token=?',(key(request.cookies.get(COOKIE,'')),))
            response=Response(status=204)
            response.delete_cookie(COOKIE,path='/api')
            return response
        return answer(session_data(g.csrf))

    @app.post('/api/v3/estimate/<rid>')
    def estimate_selection(rid):
        from .selective import estimate
        require('submit')
        return answer(estimate(g.db,record(rid),g.body.get('items'),g.db.actor,g.role=='admin'))

    @app.get(BASE+'/taxonomy')
    def taxonomy():
        version=request.args.get('version','v2')
        check(version in ('v1','v2'),'INVALID_VERSION','version')
        if version=='v2':
            return answer(cls.TAXONOMY)
        return answer(dict(version='v1',scopes=SCOPES,types=[dict(code=k,label=v,active=True,note_required=k=='OT') for k,v in TAGS.items()]))

    @app.route(BASE+'/sources',methods=['POST','GET'])
    def sources():
        if request.method!='POST':
            return page(g.db.rows('source'))
        require('admin')
        spec='platform code name timezone language'
        fields(g.body,spec,spec)
        metadata(g.body)
        check(not any((s['platform'],s['code'])==(g.body['platform'],g.body['code']) for s in g.db.rows('source')),'DUPLICATE_SOURCE',status=409)
        return answer(g.db.put('source',dict(id=uid('src'),**g.body)),201)

    @app.route(BASE+'/recordings',methods=['POST','GET'])
    def recordings():
        if request.method!='POST':
            require('read')
            rows=[r for r in g.db.rows('recording') if g.role=='admin' or g.db.assigned(r['id'])]
            for k in ('source_id','state','language','platform'):
                if k in request.args:
                    rows=[r for r in rows if r[k]==request.args[k]]
            query=request.args.get('q','').casefold()
            return page([r for r in rows if query in r['title'].casefold()])
        body=g.body
        fields(body,META+' source_id input_kind distinct_airing session_id clock_epoch','source_id input_kind title language timezone')
        distinct=body.pop('distinct_airing',False)
        check(type(distinct)==bool and body['input_kind']=='UPLOAD')
        metadata(body)
        session_id=body.pop('session_id',None)
        epoch=body.pop('clock_epoch',None)
        check((session_id is None)==(epoch is None),'SESSION_EPOCH_REQUIRED')
        if session_id is None and not distinct:
            # A relay manifest binds an upload by bytes, independent of filename.
            candidates=set()
            for manifest in (base/'captures').glob('relay_*/epochs.json'):
                if manifest.resolve()!=manifest:
                    continue
                try:
                    for e in json.loads(manifest.read_text()):
                        if e['media_sha256']==g.digest:
                            candidates.add((e['session_id'],e['epoch']))
                except (ValueError,KeyError,TypeError,OSError):
                    continue
            if len(candidates)==1:
                session_id,epoch=candidates.pop()
        source=g.db.find('source',body['source_id'])
        check(Path(g.file.filename or '').suffix.lower() in ('.mp4','.mkv'),'UNSUPPORTED_MEDIA',status=415)
        header=g.file.stream.read(64)
        check(header[4:8]==b'ftyp' or header.startswith(bytes.fromhex('1a45dfa3')),'UNSUPPORTED_MEDIA',status=415)
        g.file.stream.seek(0)
        if not distinct:
            for prior in g.db.rows('recording'):
                if prior['source_id']==source['id'] and prior.get('session_id',prior['id'])==(session_id or prior['id']) and prior.get('clock_epoch','0')==(epoch or '0') and prior['_sha']==g.digest and prior['state']!='FAILED' and (g.role=='admin' or g.db.assigned(prior['id'])):
                    return jsonify(error=dict(code='CHOOSE_AIRING',message='Reopen or supply distinct_airing with a new key.',
                        fields=dict(recording_id=prior['id']),request_id=g.req,retryable=False)),409
        version=uid('mv')
        folder=home/version
        folder.mkdir()
        with (folder/'original').open('xb') as target:
            shutil.copyfileobj(g.file.stream,target)
        rid=g.rid=uid('rec')
        rec=dict(id=rid,run_id=uid('run'),clock_epoch=epoch or '0',session_id=session_id or rid,**body,platform=source['platform'],state='PREPARING',media_version=version,
                 duration=None,preview_url=None,eof_ref=None,frame_lookup=False,warnings=[],_sha=g.digest,_size=g.size)
        g.db.put('recording',rec)
        g.db.db.execute('insert into assignment values(?,?,?)',(g.db.ws,rid,g.db.actor))
        return answer(rec,202)

    @app.route(BASE+'/recordings/<rid>',methods=['GET','PATCH'])
    def recording(rid):
        rec=record(rid,False)
        if request.method=='PATCH':
            require('admin')
            guard(rec)
            check(rec['state']=='READY','NOT_READY',status=409)
            fields(g.body,META+' assignees')
            if set(g.body)&{'recording_start_utc','timezone','language'}:
                check(not g.db.db.execute('SELECT 1 FROM airing_part WHERE ws=? AND rid=?',(g.db.ws,rid)).fetchone(),'LINKED_AIRING')
                from .orchestrator import state,ACTIVE
                check(not any(state(j) in (*ACTIVE,'CANCELLING') for j in g.db.rows('job',rid)),'BUSY')
            people=g.body.pop('assignees',None)
            metadata(g.body)
            if people is not None:
                check(isinstance(people,list) and all(string(x) and x in USERS and USERS[x][0]==g.db.ws for x in people))
                g.db.db.execute('delete from assignment where ws=? and rid=?',(g.db.ws,rid))
                for user in sorted(set(people)):
                    g.db.db.execute('insert into assignment values(?,?,?)',(g.db.ws,rid,user))
                rec['assignees']=sorted(set(people))
            rec.update(g.body,revision=rec['revision']+1)
            g.db.put('recording',rec)
        return answer(rec)

    @app.get(BASE+'/recordings/<rid>/preview')
    def preview(rid):
        rec=record(rid)
        check(g.role!='viewer','FORBIDDEN',status=403)
        from .library import resolve
        return send_file(resolve(home,rec['media_version']),mimetype='video/mp4',conditional=True)

    @app.get(BASE+'/recordings/<rid>/frame')
    def frame(rid):
        check(g.role!='viewer','FORBIDDEN',status=403)
        item=media.locate(home,record(rid),request.args)
        if analysis:
            item['frame_index']=item['_index']
        return answer(item)

    @app.get(BASE+'/recordings/<rid>/images/<token>')
    def image(rid,token):
        check(g.role!='viewer','FORBIDDEN',status=403)
        return Response(media.image(home,record(rid),token),mimetype='image/jpeg')

    @app.route(BASE+'/recordings/<rid>/resume',methods=['GET','PUT'])
    def resume(rid):
        rec=record(rid)
        check(g.role!='viewer','FORBIDDEN',status=403)
        identity=key(rid,g.db.actor,rec['media_version'])
        if request.method=='PUT':
            fields(g.body,'position frame_ref speed','position')
            media.boundary(home,rec,g.body['position'],g.body.get('frame_ref'))
            speed=g.body.get('speed',1)
            check(type(speed) in (int,float) and speed in (.5,1,1.5,2,4,8))
            old=g.db.find('resume',identity,False)
            return answer(g.db.put('resume',dict(id=identity,revision=(old['revision']+1 if old else 1),
                        recording_id=rid,media_version=rec['media_version'],**g.body)))
        return answer(g.db.find('resume',identity,False) or dict(position=None,frame_ref=None,speed=1))

    def save_mark(rec,old=None):
        require('tag')
        fields(g.body,MARK+OPTIONAL,'' if old else MARK)
        body={k:old[k] for k in (MARK+OPTIONAL).split() if old and k in old}
        for side in ('start','end'):
            if side+'_time' in g.body:
                body.pop(side+'_ref',None)
        cls.patch_mark(body,g.body,old)
        bounds=tags(body,rec,home)
        warnings=[]
        # BEGIN IMMEDIATE covers comparison and insertion, even with distinct transport keys.
        def identity(m):
            return key(m['scope'],m['_lo'],m['_hi'],sorted(m.get('position_codes',[])),
                       sorted(m['type_codes']),region_key(m.get('regions',[])),
                       bool(m.get('incomplete')),m.get('note'),*[m.get(k) for k in cls.LABELS])
        candidate=identity(dict(body,**bounds))
        for other in g.db.rows('annotation',rec['id']):
            if other['state']=='DELETED' or old and old['id']==other['id']:
                continue
            if other['created_by']==g.db.actor and identity(other)==candidate:
                check(not old,'DUPLICATE_MARK',status=409)
                return answer(other,200)
            if other['_lo']==bounds['_lo'] and other['_hi']==bounds['_hi'] and other.get('position_codes')==body.get('position_codes'):
                warnings.append('CHECK_OVERLAPPING_MARK')
            if other['state']!='DELETED' and other['scope']=='CB' and (not old or old['id']!=other['id']) and other['_hi']>bounds['_lo'] and other['_lo']<bounds['_hi']:
                warnings.append('OVERLAPS_BREAK')
        mark=dict(body,**bounds,id=old['id'] if old else uid('ann'),recording_id=rec['id'],warnings=warnings,
                  state='SAVED',revision=old['revision']+1 if old else 1,created_by=old['created_by'] if old else g.db.actor)
        return answer(g.db.put('annotation',mark),200 if old else 201)

    @app.route(BASE+'/recordings/<rid>/annotations',methods=['GET','POST'])
    def annotations(rid):
        rec=record(rid)
        check(g.role!='viewer','FORBIDDEN',status=403)
        if request.method=='POST':
            return save_mark(rec)
        lo=parse(request.args.get('from','00:00:00'))
        hi=parse(request.args['to']) if 'to' in request.args else rec['_end']
        check(lo<hi,'INVALID_INTERVAL')
        return page(sorted([a for a in cls.filtered(g.db.rows('annotation',rid),request.args) if a['_lo']<hi and a['_hi']>lo
                    and (a['state']!='DELETED' or request.args.get('deleted')=='true')],key=lambda a:(a['_lo'],a['id'])))

    @app.route(BASE+'/annotations/<aid>',methods=['GET','PATCH','DELETE'])
    @app.post(BASE+'/annotations/<aid>/restore')
    def annotation(aid):
        check(g.role!='viewer','FORBIDDEN',status=403)
        a=scoped('annotation',aid)
        if request.method in ('GET','HEAD'):
            return answer(a)
        require('tag')
        check(g.role=='admin' or a['created_by']==g.db.actor,'FORBIDDEN',status=403)
        guard(a)
        check(not a.get('linked_airing'),'LINKED_AIRING',status=409)
        if a['state']=='SUBMITTED':
            jobs=g.db.rows('job',a['recording_id'])
            protected={v for j in jobs if current(g.db,j) for v in j.get('_linked_reviews',[])}
            for j in jobs:
                if current(g.db,j) and any(i['annotation_id']==aid for i in j['inputs']):
                    check(not any(g.db.find('review',v)['state']=='OPEN' for v in protected.intersection(j['review_ids'])),
                          'SHARED_PENDING_REVIEW',status=409)
        check((a['state']=='DELETED')==(request.method=='POST'),'MARK_STATE',status=409)
        if request.method=='PATCH':
            return save_mark(record(a['recording_id']),a)
        fields(g.body,'')
        a.update(revision=a['revision']+1,state='DELETED' if request.method=='DELETE' else 'SAVED')
        return answer(g.db.put('annotation',a))

    @app.post(BASE+'/submissions')
    def submission():
        require('submit')
        fields(g.body,'recording_id items mode processing_mode','recording_id items')
        check(g.body.get('mode','DEFAULT') in ('DEFAULT','MANUAL'),'INVALID_MODE','mode')
        provider_config=(app.config['PROVIDER'],app.config['MODEL']) if analysis else None
        if analysis and g.body.get('mode')!='MANUAL' and request.headers.get('X-Confirm-Full')!='YES':
            from .selective import estimate
            items=g.body['items']
            if isinstance(items,list) and items and all(isinstance(i,dict) and 'annotation_id' in i and 'revision' in i for i in items):
                rec=record(g.body['recording_id'])
                preview=estimate(g.db,rec,items,g.db.actor,g.role=='admin')
                check(not preview['full'],'FULL_CONFIRMATION_REQUIRED',status=409)
        return answer(submit(g.db,record(g.body['recording_id']),g.body['items'],g.role,provider_config,
                             g.body.get('mode')=='MANUAL',g.body.get('processing_mode','AUTO')),202)

    def job_info(jid):
        check(g.role!='viewer','FORBIDDEN',status=403)
        job=scoped('job',jid)
        if job['state']!='COMPLETED' and not current(g.db,job):
            job.update(state='SUPERSEDED',stage='STALE')
        job['selection']=' / '.join(m['start_time']+' – '+m['end_time'] for m in job['_inputs'])
        return job

    @app.get(BASE+'/submissions/<sid>')
    def detail(sid):
        sub=scoped('submission',sid)
        jobs=[job_info(j) for j in sub['job_ids']]
        sub.update(jobs=jobs,state=jobs[0]['state'] if len({j['state'] for j in jobs})==1 else 'PARTIAL')
        return answer(sub)

    @app.get(BASE+'/jobs/<jid>')
    def job(jid):
        return answer(job_info(jid))

    @app.post(BASE+'/jobs/<jid>/retry')
    def retry(jid):
        require('submit')
        fields(g.body,'')
        obj=job_info(jid)
        check(obj['created_by']==g.db.actor or g.role=='admin','FORBIDDEN',status=403)
        check(obj['state']=='FAILED' and obj['error']['retryable'] and obj['attempts']<3,'RETRY_DENIED',status=409)
        obj.update(state='QUEUED',error=None)
        g.db.put('outbox',dict(id=jid,recording_id=obj['recording_id'],state='QUEUED'))
        return answer(g.db.put('job',obj),202)

    @app.get(BASE+'/reviews')
    def reviews():
        require('review')
        from .routing import describe
        rid=request.args.get('recording_id')
        if rid:
            record(rid)
        results=[]
        for row in g.db.rows('review',rid):
            if g.role!='admin' and not g.db.assigned(row['recording_id']):
                continue
            if row['state']=='OPEN' and job_info(row['job_id'])['state']=='SUPERSEDED':
                row['state']='SUPERSEDED'
            if all(k not in request.args or row[k]==request.args[k] for k in ('state','comparison')):
                describe(g.db,row)
                results.append(row)
        return page(cls.filtered(results,request.args))

    @app.get(BASE+'/reviews/<vid>')
    def review(vid):
        require('review')
        from .routing import describe
        row=scoped('review',vid)
        if row['state']=='OPEN' and job_info(row['job_id'])['state']=='SUPERSEDED':
            row['state']='SUPERSEDED'
        describe(g.db,row)
        return answer(row)

    @app.get(BASE+'/evidence/<eid>')
    def evidence(eid):
        require('review')
        return answer(scoped('evidence',eid))

    @app.get(BASE+'/brands')
    @app.get(BASE+'/products')
    def catalog():
        require('review')
        name='brand' if request.path.endswith('/brands') else 'product'
        q=request.args.get('q','').casefold()
        return page([r for r in g.db.rows(name) if q in r['name'].casefold()
                     and ('brand_id' not in request.args or request.args['brand_id']==r.get('brand_id'))])

    def catalog_entry(body):
        require('admin')
        check(all(string(body.get(k)) for k in ('brand_name','product_name','reason')),'INVALID_IDENTITY')
        brand,product=(body[k].strip() for k in ('brand_name','product_name'))
        bid='brand_'+key(brand.casefold())[:24]
        pid='P_'+key(bid,product.casefold())[:24]
        if not g.db.find('brand',bid,False):
            g.db.put('brand',dict(id=bid,name=brand,simulation=False))
        existing=g.db.find('product',pid,False)
        if existing:
            return existing,200
        return g.db.put('product',dict(id=pid,name=product,brand_id=bid,simulation=False,
                                       reason=body['reason'])),201

    if analysis:
        @app.post(BASE+'/products')
        def confirm_product():
            fields(g.body,'brand_name product_name reason','brand_name product_name reason')
            return answer(*catalog_entry(g.body))

    @app.post(BASE+'/reviews/<vid>/decision')
    def decision(vid):
        require('review')
        row=scoped('review',vid)
        guard(row)
        if g.body.get('action')=='REOPEN':
            fields(g.body,'action reason proposal_ids','action reason proposal_ids')
            check(string(g.body['reason'],1000) and g.body['proposal_ids']==[row['proposal']['id']])
            job=g.db.find('job',row['job_id'])
            check(row['state']=='RESOLVED' and row.get('action')=='REJECT' and not row['occurrence_ids']
                  and current(g.db,job) and job['state'] in ('COMPLETED','REVIEW_REQUIRED'),'REOPEN_DENIED',status=409)
            row.update(state='OPEN',action='REOPEN',reason_for_decision=g.body['reason'],
                       revision=row['revision']+1,decided_by=g.db.actor,decided_at=now())
            job.update(state='REVIEW_REQUIRED',stage='REOPENED')
            for linked in g.db.rows('job',row['recording_id']):
                if vid in linked.get('_linked_reviews',[]) and current(g.db,linked):
                    linked.update(state='REVIEW_REQUIRED',stage='LINKED_REVIEW')
                    g.db.put('job',linked)
            g.db.put('review',row)
            g.db.put('job',job)
            return answer(dict(id=vid,state='OPEN',revision=row['revision'],occurrence_ids=[],simulation=row['simulation']))
        # Same transaction as publication. Failed or conflicting decisions roll back catalog changes.
        if 'confirm_product' in g.body:
            confirm=g.body.pop('confirm_product')
            check(type(confirm) is bool,'INVALID_FLAG','confirm_product')
            if confirm:
                items=g.body.get('items')
                check(analysis and g.body.get('action')=='EDIT' and isinstance(items,list)
                      and len(items)==1 and isinstance(items[0],dict) and items[0].get('product_id') is None,
                      'INVALID_MAPPING','confirm_product')
                product,_=catalog_entry(dict(items[0],reason=g.body.get('reason')))
                items[0]['product_id']=product['id']
        return answer(decide(g.db,row,g.body,record(row['recording_id']),home))

    @app.get(BASE+'/recordings/<rid>/occurrences')
    def occurrences(rid):
        record(rid)
        return page(sorted(cls.filtered(g.db.rows('occurrence',rid),request.args),key=lambda r:(r['_lo'],r['track'],r['id'])))

    @app.get('/desk/',defaults={'asset':'index.html'})
    @app.get('/desk/<asset>')
    def desk(asset):
        check(asset in ('index.html','desk.css','desk.js'),'NOT_FOUND',status=404)
        response=send_file(Path(__file__).with_name('desk')/asset)
        response.headers['Content-Security-Policy']="default-src 'self'; media-src 'self' blob:; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        response.headers['Referrer-Policy']='no-referrer'
        return response

    @app.get(BASE+'/recordings/<rid>/jobs')
    def recording_jobs(rid):
        record(rid)
        check(g.role!='viewer','FORBIDDEN',status=403)
        return page([job_info(j['id']) for j in sorted(g.db.rows('job',rid),key=lambda x:x['created_at'],reverse=True)])

    @app.get(BASE+'/ops/status')
    def operations():
        require('admin')
        from collections import Counter
        return answer(dict(database='sqlite',simulation=not analysis,external_ai=False,
            health=app.config.get('DAI_HEALTH',{}).copy(),
            worker=('RUNNING' if app.config['DAI_WORKER'].is_alive() else 'STOPPED')
                   if 'DAI_WORKER' in app.config else 'NOT_STARTED',free_bytes=shutil.disk_usage(home).free,
            queues={k:dict(Counter(r.get('state') for r in g.db.rows(k))) for k in ('recording','job','report','review')}))

    if analysis:
        from . import studio
        studio.register(app,home,record,answer,require,guard)
    reporting.register(app,record,answer,require)
    return app
