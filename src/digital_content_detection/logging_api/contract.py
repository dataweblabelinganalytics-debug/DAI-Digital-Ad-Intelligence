"""Build the portable v1 frontend contract from the local route map."""
import re
from .app import create_app, BASE, CLOCK, PLACEMENTS,TAGS,SCOPES
from pathlib import Path
import json

def obj(**props):
    return dict(type='object',properties=props)


def ref(name):
    return {'$ref':'#/components/schemas/'+name}


def arr(schema):
    return dict(type='array',items=schema)


def nullable(schema):
    return dict(schema,nullable=True)


def string(*choices):
    return dict(type='string',**({'enum':list(choices)} if choices else {}))


def build(app):
    S=string()
    I={'type':'integer'}
    B={'type':'boolean'}
    N={'type':'number'}
    T=dict(S,pattern=CLOCK,example='00:15:00')
    strs=arr(S)
    ids=dict(id=S,revision=I)
    edge=dict(start_time=T,end_time=T,start_ref=nullable(S),end_ref=nullable(S))
    interval=dict(**edge,duration=T,subsecond=B)
    meta=dict(title=S,timezone=S,language=S,programme_name=nullable(S),source_reference=nullable(S),
              recording_start_utc=nullable(dict(S,format='date-time')))
    source=dict(name=S,platform=S,code=S,timezone=S,language=S)
    region=obj(group=S,x=N,y=N,w=N,h=N)
    region.update(required=list(region['properties']),additionalProperties=False)
    mark=dict(**edge,scope=string(*SCOPES),taxonomy_version=string('v1'),media_version=S,
              type_codes=dict(arr(string(*TAGS)),uniqueItems=True),regions=arr(region),note=nullable(dict(S,maxLength=1000)),incomplete=B)
    item=obj(annotation_id=S,revision=I)
    item.update(required=['annotation_id','revision'],additionalProperties=False)
    resume=dict(position=T,frame_ref=nullable(S),speed=dict(N,enum=[.5,1,1.5,2,4,8]))
    event=dict(**interval,role=string('COMMERCIAL','SPONSOR','PROMO','EDITORIAL','UNKNOWN'),placement=string(*PLACEMENTS),
               track=string('MAIN','OVERLAY','INTEGRATION','AUDIO'),features=strs,brand_name=nullable(S),
               product_name=nullable(S),product_id=nullable(S),evidence_ids=strs)
    schemas=dict(
        ApiStatus=obj(service=S,status=S,api_base=S,simulation=B,external_ai=B,session_url=S),
        Login=obj(email=S,password=dict(S,format='password')),Session=obj(user=obj(id=S,name=S,role=S),workspace_id=S,
            permissions=strs,csrf_token=S,simulation=B,capabilities=obj(live_enabled=B,processing_mode=S,frame_lookup=B,
            max_upload_bytes=I,upload_extensions=strs,external_ai=B,reports=B,resumable=B)),
        Taxonomy=obj(version=S,types=arr(obj(code=S,label=S,active=B,note_required=B)),scopes=strs),
        SourceInput=obj(**source),Source=obj(**source,**ids),UploadMetadata=obj(**meta,source_id=S,input_kind=string('UPLOAD'),distinct_airing=B),
        Upload=obj(file=dict(S,format='binary'),metadata=dict(S,description='JSON-encoded UploadMetadata object')),
        RecordingPatch=obj(**meta,assignees=strs),
        Recording=obj(**ids,**meta,source_id=S,media_version=S,platform=S,state=string('PREPARING','READY','FAILED'),
            duration=nullable(T),width=I,height=I,has_audio=B,frame_lookup=B,preview_url=nullable(S),eof_ref=nullable(S),
            warnings=strs,assignees=strs,possible_gaps=arr(obj(start_time=T,end_time=T))),
        Frame=obj(time=T,frame_ref=S,previous_ref=nullable(S),next_ref=nullable(S),image_url=nullable(S)),
        ResumeInput=obj(**resume),Resume=obj(position=nullable(T),frame_ref=nullable(S),speed=N),
        Mark=obj(**mark),MarkPatch=obj(**mark),Annotation=obj(**ids,**mark,recording_id=S,state=S,duration=T,subsecond=B,created_by=S,warnings=strs),
        Submit=obj(recording_id=S,items=arr(item)),Submission=obj(**ids,recording_id=S,job_ids=strs,mode=S,state=S,
            simulation=B,summed_duration=T,unique_duration=T,items=arr(item),jobs=arr(ref('Job'))),
        Job=obj(**ids,submission_id=S,recording_id=S,state=S,stage=S,attempts=I,progress_pct=nullable(I),elapsed=T,
            time_basis=string('RECORDING'),warnings=strs,next_action=S,
            review_ids=strs,simulation=B,inputs=arr(item),error=nullable(obj(code=S,message=S,retryable=B))),
        Review=obj(**ids,recording_id=S,job_id=S,annotation_ids=strs,manual=obj(annotation_id=S,type_codes=strs),
            simulation=B,state=S,comparison=S,reason=S,origin=S,proposal=ref('Proposal'),occurrence_ids=strs,action=S,reason_for_decision=S),
        Proposal=obj(**event,id=S,decision=S),Evidence=obj(**interval,**ids,recording_id=S,view=S,simulation=B,preview_url=S,
            time_basis=string('RECORDING'),origin=S,transcript=nullable(S),roman_hindi=nullable(S),english=nullable(S),mixed=nullable(S)),
        Brand=obj(**ids,name=S,simulation=B),Product=obj(**ids,brand_id=S,name=S,simulation=B),
        Correction=obj(**{k:v for k,v in event.items() if k!='subsecond'}),
        Decision=obj(action=string('ACCEPT_PROPOSAL','KEEP_MANUAL','EDIT','SPLIT','MERGE','REJECT'),proposal_ids=strs,reason=S,items=arr(ref('Correction'))),
        Resolution=obj(**ids,state=S,simulation=B,occurrence_ids=strs),Occurrence=obj(**ids,**event,review_ids=strs,recording_id=S,
            simulation=B,state=S,origin=S),Error=obj(error=obj(code=S,message=S,fields=obj(),request_id=S,retryable=B)))
    required={'Login':'email password','Mark':'media_version taxonomy_version start_time end_time scope type_codes',
      'Upload':'file metadata','UploadMetadata':'source_id input_kind title timezone language','SourceInput':'name platform code timezone language',
      'ResumeInput':'position','Submit':'recording_id items','Decision':'action proposal_ids reason',
      'Correction':'start_time end_time role track placement features brand_name product_name product_id evidence_ids',
      'MarkPatch':'','RecordingPatch':''}
    for name,names in required.items():
        schemas[name]['additionalProperties']=False
        if names:
            schemas[name]['required']=names.split()
    for name in ['Session','Recording','Annotation','Review','Resolution','Job','Submission','Occurrence','Evidence','Error']:
        schemas[name]['required']=[k for k in schemas[name]['properties'] if k in ('id','revision','state','simulation','workspace_id','user','error','permissions','csrf_token')]
    schemas['ApiStatus']['required']=list(schemas['ApiStatus']['properties'])
    inputs={'session':'Login','sources':'SourceInput','recordings':'Upload','recording':'RecordingPatch','annotations':'Mark',
        'annotation':'MarkPatch','resume':'ResumeInput','submission':'Submit','decision':'Decision'}
    outputs=dict(api_status='ApiStatus',session='Session',taxonomy='Taxonomy',sources='Source',recordings='Recording',recording='Recording',
       preview='video/mp4',frame='Frame',image='image/jpeg',resume='Resume',annotations='Annotation',annotation='Annotation',
       submission='Submission',detail='Submission',job='Job',retry='Job',reviews='Review',review='Review',evidence='Evidence',
       decision='Resolution',occurrences='Occurrence')
    query=dict(recordings='source_id state language platform q',annotations='from to deleted',reviews='recording_id state comparison',
               catalog='q brand_id',frame='at ref frame_index')
    paths={}
    for rule in app.url_map.iter_rules():
        if rule.endpoint in ('confirm_product','reports','report_detail','report_download','qc_summary','analytics','recording_jobs','operations'):
            continue  # Analysis-only operation is documented by contract_v2.
        if not rule.rule.startswith(BASE+'/'):
            continue
        path=re.sub(r'<(\w+)>',r'{\1}',rule.rule[len(BASE):])
        route=rule.endpoint
        for method in sorted(rule.methods-{'OPTIONS','HEAD'}):
            params=[]
            def param(k,place='query',schema=S,required=False):
                params.append({'name':k,'in':place,'required':required,'schema':schema})
            for name in sorted(rule.arguments):
                param(name,'path',required=True)
            login=route=='session' and method=='POST'
            if method!='GET' and not login:
                param('X-CSRF-Token','header',required=True)
                if method=='POST':
                    param('Idempotency-Key','header',dict(S,maxLength=128),True)
                if route in ('annotation','recording','decision'):
                    param('If-Match','header',dict(S,example='"1"'),True)
            output=outputs.get(route,'Brand' if path=='/brands' else 'Product')
            schema=ref(output)
            if method=='GET':
                if route in ('recordings','sources','annotations','reviews','catalog','occurrences'):
                    param('limit',schema=dict(I,minimum=1,maximum=200,default=50))
                    param('cursor')
                    schema=obj(items=arr(schema),next_cursor=nullable(S))
                for k in query.get(route,'').split():
                    param(k,schema=T if k in ('at','from','to') else I if k=='frame_index' else S)
                if route=='preview':
                    param('Range','header')
            status='204' if route=='session' and method=='DELETE' else '202' if method=='POST' and route in ('recordings','submission','retry') else '201' if method=='POST' and route in ('annotations','sources') else '200'
            ok={'description':'Success'}
            if status!='204':
                ok['content']={output:{'schema':dict(S,format='binary')}} if '/' in output else {'application/json':{'schema':schema}}
            responses={status:ok,'default':{'description':'Request error, including HTTP 401, 403, 404, 409, 412, 413, 415, 416, 422 and 503',
                        'content':{'application/json':{'schema':ref('Error')}}}}
            if route=='preview':
                responses['206']=dict(ok,description='Partial content',headers={'Content-Range':{'schema':S}})
            op=dict(operationId=method.lower()+'_'+path.strip('/').replace('/','_').replace('{','').replace('}',''),
                    responses=responses,parameters=params,security=[] if login or route=='api_status' else [{'cookieAuth':[]}])
            if route=='api_status':
                op.update(operationId='get_api_status',description='Local HTTP status only. The API base also accepts GET without a trailing slash.')
            if route=='frame':
                op['description']='Use exactly one of at, ref or frame_index. Frame numbering starts at zero.'
            if method in ('POST','PATCH','PUT') and route in inputs and not path.endswith('/restore'):
                typ='multipart/form-data' if route=='recordings' else 'application/json'
                op['requestBody']=dict(required=True,content={typ:{'schema':ref(inputs[route])}})
            paths.setdefault(path,{})[method.lower()]=op
    return dict(openapi='3.0.3',info=dict(title='DAI local logging demo',version='1.0.1'),
                servers=[{'url':BASE}],paths=paths,components=dict(schemas=schemas,
                securitySchemes={'cookieAuth':{'type':'apiKey','in':'cookie','name':'dai_session'}}))


if __name__=='__main__':
    root=Path(__file__).resolve().parents[3]
    contract=root/'contracts/v1'
    examples=contract/'examples'
    examples.mkdir(exist_ok=True,parents=True)
    def save(path,value):
        path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    api=create_app(root/'work/dai/phase1/contract-build',demo=True)
    save(contract/'openapi.json',build(api))
    doc=(root/'DAI_3_Phase_Plan_and_Phase_1_Prompt.md').read_text(encoding='utf8')
    values=re.findall(r'```json\s*(.*?)\s*```',doc,re.S)
    names='session upload ready break band saved submit queued job error worker mismatch accept resolved'.split()
    for name,value in zip(names,values,strict=True):
        obj=json.loads(value)
        if name=='session':
            obj['user']=dict(id='demo',name='demo',role='admin')
            obj.update(permissions=['can_upload','can_tag','can_submit','can_review','can_admin','can_read'],simulation=True)
            obj['capabilities'].update(external_ai=False,reports=False,resumable=False)
        if name in ('job','queued','mismatch','worker'):
            obj['simulation']=True
        if name in ('job','queued'):
            obj.update(revision=1,recording_id='rec_01')
        if name=='job':
            obj.update(time_basis='RECORDING',warnings=[],progress_pct=100,attempts=1)
        if name=='saved':
            obj.update(created_by='demo',subsecond=False)
        if name=='mismatch':
            obj['job_id']='job_01'
            obj['occurrence_ids']=[]
        save(examples/(name+'.json'),obj)
    save(examples/'login.json',dict(email='demo@demo.local',password='<runtime>'))
    save(examples/'resume.json',dict(position='00:00:10',speed=1))
    for name,code,message in [
        ('stale','STALE_REVISION','Reload the current revision before reapplying changes.'),
        ('forbidden','FORBIDDEN','Forbidden'),('retry','REQUEST_ERROR','Request error')]:
        save(examples/(name+'.json'),dict(error=dict(code=code,message=message,fields={},
            request_id='req_demo',retryable=name=='retry')))

    def fixture_mark(start,end,codes,**extra):
        return dict(media_version='mv_01',taxonomy_version='v1',scope='ITEM',start_time=start,
                    end_time=end,type_codes=codes,**extra)

    band=[dict(group='g1',x=0,y=.82,w=1,h=.18),dict(group='g1',x=0,y=0,w=.12,h=.82)]
    save(examples/'fixture_a.json',dict(simulation=True,marks=[
        fixture_mark('00:00:00','00:01:00',['BM']),
        fixture_mark('00:00:10','00:00:25',['LB'],regions=band),
        fixture_mark('00:00:15','00:00:30',['SP','TB'])],
        expected=dict(occurrences=3,product_ids=[None,'P001',None],main='00:01:00',
                      summed_ads='00:00:30',unique_ads='00:00:20',summed_rows='00:01:30')))
    save(examples/'fixture_b.json',dict(simulation=True,marks=[
        fixture_mark('00:01:55','00:02:00',['FS'],incomplete=True),
        fixture_mark('00:02:00','00:02:10',['FS']),
        fixture_mark('00:03:00','00:03:15',['FS'])],
        expected=dict(stage='NEEDS_NEXT',occurrences=2,product_id='P001',duration='00:00:15')))
