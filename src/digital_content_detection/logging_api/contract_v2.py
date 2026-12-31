"""Add the v2 wire types to the existing v1 route map."""
import json
import re
from pathlib import Path
from . import classification as cls
from .app import create_app
from .contract import build, ref, obj, string, arr, nullable

ROOT = Path(__file__).resolve().parents[3]


def schema(app):
    spec = build(app)
    spec['info']['version'] = '2.2.0'
    spec['info']['description'] = 'Local v2 logging profiles. POST /products is only available on the offline analysis server.'
    types = spec['components']['schemas']
    option = obj(code=string(),label=string(),active=dict(type='boolean'),requires_note=dict(type='boolean'))
    option['required'] = list(option['properties'])
    types['LegacyTaxonomy'] = types['Taxonomy']
    types['Taxonomy'] = obj(version=string('v2'), **{g:arr(dict(option,properties=dict(option['properties'],
                                  code=string(*codes)))) for g,codes in cls.CODES.items()})
    types['Taxonomy']['required'] = list(types['Taxonomy']['properties'])
    get = spec['paths']['/taxonomy']['get']
    get['parameters'].append({'name':'version','in':'query','schema':dict(string('v1','v2'),default='v2')})
    get['responses']['200']['content']['application/json']['schema'] = dict(oneOf=[ref('Taxonomy'),ref('LegacyTaxonomy')])
    labels = {key:nullable(string(*cls.CODES[group])) if group else nullable(string())
              for key,group in list(cls.FILTERS.items())[1:]}
    labels['sentiment_evidence'] = nullable(string())
    positions = dict(arr(string(*cls.CODES['positions'])),uniqueItems=True)
    tags = dict(arr(string(*cls.CODES['types'])),uniqueItems=True)
    for name in ('Mark','MarkPatch','Annotation'):
        model=types[name]
        types['Legacy'+name]=json.loads(json.dumps(model))
        model['properties'].update(taxonomy_version=string('v2'),position_codes=positions,type_codes=tags,**labels)
        if name!='MarkPatch':
            model['required'].append('position_codes')
    for name in ('Occurrence','Proposal','Correction'):
        model=types[name]
        model['properties'].update(placement=string(*cls.CODES['positions']),features=tags,**labels)
        if name=='Correction':
            model['required'].extend(cls.LABELS)
    worker_fields={k:v for k,v in types['Correction']['properties'].items()
                   if k not in ('start_ref','end_ref','product_id')}
    types['WorkerItem']=dict(obj(**worker_fields),required=list(worker_fields),additionalProperties=False)
    types['WorkerResult']=dict(obj(time_basis=string('RECORDING','CLIP'),
        decision=string('COMPLETE','NEEDS_NEXT','NEEDS_PREVIOUS','SPLIT','MERGE','REVIEW'),
        items=arr(ref('WorkerItem'))),required=['time_basis','decision','items'],additionalProperties=False)
    review=types['Review']['properties']
    review['manual']['properties'].update(position_codes=positions,**labels)
    review.update(taxonomy_version=string('v2'),field_comparisons=dict(type='object',
        additionalProperties=string('AGREES','MISMATCH','UNCERTAIN','NO_AD')),final_items=arr(ref('Occurrence')))
    types['Occurrence']['properties']['taxonomy_version']=string('v2')
    types['Evidence']['properties'].update(ocr_text=arr(string()),speech_source=nullable(string('LOCAL_CACHE','LOCAL_ASR','large-v3')),
        roman_needs_review=dict(type='boolean'),
        words=arr(obj(text=string(),language=string(),start_time=worker_fields['start_time'],end_time=worker_fields['end_time'])))
    tm=worker_fields['start_time']
    number=dict(type='number')
    types['Evidence']['properties']['diagnostics']=obj(
        method=string('G6.1','STATIONARY_OVERLAY','MANUAL_ONLY','NO_CONFIDENT_DETECTION'),detected=dict(type='boolean'),
        transcription=nullable(string()),speech_model=nullable(string()),transcript_id=nullable(string()),
        manual_selections=arr(obj(annotation_id=string(),revision=dict(type='integer'),scope=string(),start_time=tm,end_time=tm)),
        processed_start=tm,processed_end=tm,detected_start=nullable(tm),detected_end=nullable(tm),
        scene_change_count=nullable(dict(type='integer')),boundary_cues=arr(tm),
        audio=nullable(obj(db=number,flux=number)),score=nullable(number),model=nullable(string()),
        external_ai=string('DISABLED'),warnings=arr(string()),cache_hit=dict(type='boolean'))
    types['Occurrence']['properties']['creative_id']=string()
    types['Job']['properties']['cache_hit']=dict(type='boolean')
    types['Job']['properties']['external_status']=string('DISABLED')
    review.update(match=obj(state=string(),scores=obj(),creative_id=string(),reason=string(),
                            masked_samples=dict(type='integer'),methods=arr(obj()),candidates=dict(type='integer')),
                  routing=obj(reason=string(),external=string('DISABLED'),state=string(),provider=string(),
                              model=string(),simulation=dict(type='boolean'),error=nullable(string()),suggestion=obj()),
                  confidence=string(),
                  previous_decision=obj(action=string(),review_id=string(),occurrence_ids=arr(string())))
    types['ConfirmProduct']=dict(obj(brand_name=string(),product_name=string(),reason=string()),
        required=['brand_name','product_name','reason'],additionalProperties=False)
    op=json.loads(json.dumps(spec['paths']['/sources']['post']))
    op.update(operationId='post_products',description='Offline analysis profile only. Admin confirms a known product or variant.')
    op['requestBody']['content']['application/json']['schema']=ref('ConfirmProduct')
    op['responses']['201']['content']['application/json']['schema']=ref('Product')
    op['responses']['200']=dict(op['responses']['201'],description='Already confirmed')
    spec['paths']['/products']['post']=op
    for path in ('/recordings/{rid}/annotations','/reviews','/recordings/{rid}/occurrences'):
        params=spec['paths'][path]['get']['parameters']
        for name,group in cls.FILTERS.items():
            params.append({'name':name,'in':'query','description':'Literal null selects unassessed values.',
                           'schema':string(*cls.CODES[group],'null') if group else string()})
    for method,path in [('post','/recordings/{rid}/annotations'),('patch','/annotations/{aid}')]:
        request=spec['paths'][path][method]['requestBody']['content']['application/json']
        name='Mark' if method=='post' else 'MarkPatch'
        request['schema']=dict(anyOf=[ref(name),ref('Legacy'+name)])
    for path in ('/recordings/{rid}/annotations','/annotations/{aid}','/annotations/{aid}/restore'):
        for op in spec['paths'][path].values():
            for code,response in op['responses'].items():
                if code in ('200','201'):
                    target=response['content']['application/json']
                    if 'items' in target['schema'].get('properties',{}):
                        target=target['schema']['properties']
                        target['items']=arr(dict(oneOf=[ref('Annotation'),ref('LegacyAnnotation')]))
                    else:
                        target['schema']=dict(oneOf=[ref('Annotation'),ref('LegacyAnnotation')])
    save_op=spec['paths']['/recordings/{rid}/annotations']['post']['responses']
    save_op['200']=dict(save_op['201'],description='Matching existing mark')
    types['Frame']['properties']['frame_index']=dict(type='integer')
    types['Recording']['properties'].update(run_id=string(),clock_epoch=string(),session_id=string())
    types['UploadMetadata']['properties'].update(session_id=string(),clock_epoch=string())
    review.update(decided_at=string())
    from .reporting import FILTERS, FORMATS
    types['Submit']['properties']['mode']=string('MANUAL','DEFAULT')
    types['Decision']['properties']['confirm_product']=dict(type='boolean',description='Admin only. Atomically confirm the edited product on the local profile.')
    types['Decision']['properties']['action']['enum'].extend(['PRESERVE_PRIOR','REOPEN'])
    types['Occurrence']['properties'].update(airing_start=string(),airing_end=string(),airing_duration=string())
    review['manual']['properties']['note']=nullable(string())
    flag=dict(type='boolean')
    count=dict(type='integer')
    filters={k:string() for k in FILTERS}
    filters.update(recording_ids=dict(arr(string()),minItems=1,maxItems=100,uniqueItems=True),
                   coverage_scope=string('SELECTED_ONLY','FULL_RECORDING','PARTIAL'))
    dates={k:dict(type='string',format='date',description='QC only. Inclusive recording start date in its local time zone.')
           for k in ('date_from','date_to')}
    qc_counts={k:count for k in ('python_count','approved_count','corrected_count','rejected_count','pending_count')}
    types['QCSummary']=obj(recording_ids=arr(string()),qc_revision=string(),**qc_counts)
    types['ReportInput']=dict(obj(**filters,**dates,format=string(*FORMATS),qa=flag,include_unresolved=flag,
                          approved_for_viewers=flag),required=['recording_ids','format'],additionalProperties=False)
    totals=obj(**{k:string() for k in ('marked_time','unique_selected_time','summed_ad_time',
                                       'any_ad_visible','main_track_coverage')})
    output=dict(recording_ids=arr(string()),simulation=flag,version=string(),totals=totals,
                coverage_scope=filters['coverage_scope'],verified_count=count,unresolved_export_count=count,
                groups=obj(),coverage=arr(obj(recording_id=string(),fully_reviewed=flag,unresolved=count,
                failed_jobs=count,waiting_context=count,processing=count,reviewed_selection=string(),window=obj(),totals=totals)))
    types['Analytics']=obj(**output,items=arr(ref('Occurrence')))
    types['Report']=obj(**output,scope_id=string(),run_id=string(),filename=string(),qc_revision=string(),**qc_counts,id=string(),state=string('QUEUED','READY','FAILED'),format=string(*FORMATS),
                        qa=flag,download_url=nullable(string()),sha256=string(),size_bytes=count,
                        error=nullable(obj()),filters=ref('ReportInput'))
    def param(k,location,model,required=True):
        return {'name':k,'in':location,'required':required,'schema':model}
    def endpoint(path,name,model,params,posting=False):
        content={'application/json':{'schema':model}} if model else {
            mime:{'schema':dict(type='string',format='binary')} for mime in
            ['text/csv','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet']}
        responses={'202' if posting else '200':dict(description=name,content=content),
                   'default':dict(description='Request error',content={'application/json':{'schema':ref('Error')}})}
        method='post' if posting else 'get'
        op=dict(operationId=method+'_'+name,security=[{'cookieAuth':[]}],parameters=params,responses=responses)
        if posting:
            op['requestBody']=dict(required=True,content={'application/json':{'schema':ref('ReportInput')}})
        spec['paths'][path]={method:op}
    endpoint('/analytics','analytics',ref('Analytics'),[param(k,'query',v,k=='recording_ids') for k,v in filters.items()])
    endpoint('/reports/qc-summary','qc_summary',ref('QCSummary'),
             [param('recording_ids','query',filters['recording_ids']),*[param(k,'query',v,False) for k,v in dates.items()]])
    endpoint('/reports','reports',ref('Report'),[param(k,'header',string()) for k in ('X-CSRF-Token','Idempotency-Key')],True)
    endpoint('/reports/{identity}','report',ref('Report'),[param('identity','path',string())])
    endpoint('/reports/{identity}/download','download',None,[param('identity','path',string())])
    endpoint('/ops/status','operations',obj(database=string(),worker=string(),simulation=flag,external_ai=flag,
                                            health=obj(last_poll_utc=string(),last_error=nullable(string())),free_bytes=count,queues=obj()),[])
    endpoint('/recordings/{rid}/jobs','recording_jobs',obj(items=arr(ref('Job')),next_cursor=nullable(string())),
             [param('rid','path',string()),param('limit','query',count,False),param('cursor','query',string(),False)])
    return spec


def generate():
    folder=ROOT/'contracts/v2'
    examples=folder/'examples'
    examples.mkdir(parents=True,exist_ok=True)
    def save(path,data):
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    api=create_app(ROOT/'work/dai/phase1/v2-logging/contract',demo=True)
    spec=schema(api)
    save(folder/'openapi.json',spec)
    def provider_type(obj):
        if isinstance(obj,list):
            return [provider_type(v) for v in obj]
        if not isinstance(obj,dict):
            return obj
        if '$ref' in obj:
            return provider_type(spec['components']['schemas'][obj['$ref'].split('/')[-1]])
        result={k:provider_type(v) for k,v in obj.items() if k not in ('nullable','example')}
        if obj.get('nullable'):
            return dict(anyOf=[result,dict(type='null')])
        return result
    save(Path(__file__).with_name('worker_v2.json'),provider_type(spec['components']['schemas']['WorkerResult']))
    brief=(ROOT/'DAI_Backend_3_Phase_Plan_and_Prompt_v2.md').read_text(encoding='utf8')
    names='taxonomy session upload ready break band jersey saved submit queued job error worker mismatch accept resolved'.split()
    for name,raw in zip(names,re.findall(r'```json\s*(.*?)\s*```',brief,re.S),strict=True):
        value=json.loads(raw)
        if name=='session':
            value=json.loads((folder.parent/'v1/examples/session.json').read_text())
            value['capabilities']['reports']=True
            value['permissions'].append('can_export')
        if name in ('queued','job','mismatch','resolved'):
            value.update(simulation=True)
            value.setdefault('revision',1)
        if name=='mismatch':
            value['taxonomy_version']='v2'
        save(examples/(name+'.json'),value)
    for name in ('login','forbidden','resume','retry','stale','fixture_a','fixture_b'):
        data=json.loads((folder.parent/'v1/examples'/(name+'.json')).read_text(encoding='utf8'))
        for mark in data.get('marks',[]):
            codes=mark['type_codes']
            mark.update(taxonomy_version='v2',position_codes=[c for c in codes if c in cls.CODES['positions']],
                        type_codes=[c for c in codes if c in cls.CODES['types']])
        save(examples/(name+'.json'),data)
    cases=[
        ('FS',None,'PRODUCT_BRAND','POSITIVE','Product A','Presenter praises its durability'),
        ('LB',None,'GOVERNMENT','NEUTRAL','Public service','Visible registration date only'),
        ('INT',None,'TEASER',None,None,None),
        ('VT',None,'PRODUCT_BRAND','NEUTRAL','Brand B','Logo and website only'),
        ('BB',None,'GOVERNMENT','NEGATIVE','Unsafe driving','Explicit warning about dangerous behaviour'),
        *(('IN_SCENE',s,None,None,None,None) for s in ('LAPTOP','STUDIO_WALL','JERSEY')),
        ('RIB',None,'TEASER','POSITIVE','Upcoming model','Text praises its design')]
    from .core import clock
    marks=[dict(taxonomy_version='v2',media_version='mv_01',scope='ITEM',type_codes=[],
                position_codes=[p],start_time=clock(i*10000),end_time=clock(i*10000+8000),
                **dict(zip(cls.LABELS,values))) for i,(p,*values) in enumerate(cases)]
    save(examples/'fixture_c.json',dict(simulation=True,marks=marks))
    save(examples/'manual.json',dict(json.loads((examples/'submit.json').read_text()),mode='MANUAL'))
    save(examples/'report.json',dict(recording_ids=['rec_01'],format='AUDIT_CSV',coverage_scope='SELECTED_ONLY',
                                     qa=True,include_unresolved=True))


if __name__=='__main__':
    generate()
