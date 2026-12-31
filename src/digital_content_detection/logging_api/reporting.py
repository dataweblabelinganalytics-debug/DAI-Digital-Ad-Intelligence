"""Snapshot-based local analytics and authenticated report delivery."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import csv
import hashlib
import io
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from flask import g, request, send_file

from . import classification as cls, qc_reports
from .core import BASE, check, clock, display_duration, fields, key, parse, public, string, timing, uid, union

TEMPLATE = Path(__file__).resolve().parents[3]/'templates/Template.xlsx'
LABELS = ('placement', *cls.LABELS)
HEADINGS = ('Ad Position','In-Content Surface','Ad Category','Sentiment','Sentiment Target','Sentiment Evidence')
FILTERS = ('recording_ids','source_id','from','to','brand_id','product_id','coverage_scope',
           'role','track','programme_name','creative_id',*cls.FILTERS)
FORMATS = {'EXPRESS_XLSX':'xlsx','AUDIT_CSV':'csv',
           **{fmt:'csv' if fmt.endswith('_CSV') else 'xlsx' for fmt in qc_reports.FORMATS}}
QC_DATES=('date_from','date_to')


def seconds_total(rows, unique=False):
    spans = [dict(start=r['_lo'],end=r['_hi']) for r in rows]
    return union(spans) if unique else sum(s['end']-s['start'] for s in spans)


def label_values(row):
    positions=row.get('position_codes')
    placement='|'.join(positions) if positions is not None else row.get('placement')
    return [placement,*[row.get(k) for k in cls.LABELS]]


def detail(db,rec,source,event,review=None):
    if review is None:
        reviews=[db.find('review',i) for i in event['review_ids']]
    else:
        reviews=[review]
    manual=[r['manual'] for r in reviews]
    proposed=[r['proposal'] for r in reviews]
    item=dict(event)
    item.update(source_id=source['id'],source=source['name'],source_code=source['code'],
                language=rec['language'],programme_name=rec.get('programme_name'),
                recording_id=rec['id'],recording_start_utc=rec.get('recording_start_utc'),timezone=rec['timezone'],
                review_ids=[r['id'] for r in reviews],state='OPEN' if review else 'VERIFIED',
                simulation=reviews[0]['simulation'],origin=reviews[0]['origin'],
                _manual=manual,_proposed=proposed,_reasons=[r.get('reason_for_decision') for r in reviews])
    return item


def snapshot(body,record,simulation):
    db=g.db
    ids=body.get('recording_ids')
    check(isinstance(ids,list) and 0<len(ids)<=100 and all(string(i) for i in ids)
          and len(set(ids))==len(ids),'INVALID_RECORDINGS','recording_ids')
    for k in FILTERS[1:]:
        if k in body:
            check(string(body[k],1000),'INVALID_FILTER',k)
    check(len(ids)==1 or not {'from','to'}.intersection(body),'ONE_RECORDING_REQUIRED','recording_ids')
    requested=body.get('coverage_scope','SELECTED_ONLY')
    check(requested in ('SELECTED_ONLY','FULL_RECORDING','PARTIAL'),'INVALID_SCOPE','coverage_scope')
    rows=[]
    pending=[]
    sums=Counter()
    breakdown=[]
    versions=[]
    for rid in ids:
        rec=record(rid)
        source=db.find('source',rec['source_id'])
        if body.get('source_id',source['id'])!=source['id'] or body.get('programme_name',rec.get('programme_name'))!=rec.get('programme_name'):
            continue
        start=parse(body.get('from','00:00:00'))
        end=parse(body['to']) if 'to' in body else rec['_end']
        if body.get('to')==rec['duration'] and end>rec['_end']:
            end=rec['_end']
        check(0<=start<end<=rec['_end'],'INVALID_INTERVAL','to')
        def overlaps(row):
            return row['_hi']>start and row['_lo']<end
        def cut(row):
            return dict(row,_lo=max(row['_lo'],start),_hi=min(row['_hi'],end))
        marks=[cut(r) for r in db.rows('annotation',rid) if r['state']!='DELETED' and overlaps(r)]
        jobs=db.rows('job',rid)
        current={r['id']:r['revision'] for r in db.rows('annotation',rid) if r['state']!='DELETED'}
        active={j['id']:j for j in jobs if all(current.get(a['annotation_id'])==a['revision'] for a in j['inputs'])
                and any(overlaps(a) for a in j['_inputs']) and j['state']!='SUPERSEDED'}
        reviews=[r for r in db.rows('review',rid) if r['state']=='OPEN' and r['job_id'] in active and overlaps(r['proposal'])]
        def selected(row):
            if not all(row.get(k)==body[k] for k in ('product_id','role','track','creative_id') if k in body):
                return False
            if 'brand_id' in body:
                brand=db.find('brand',body['brand_id'])
                if row.get('brand_name')!=brand['name']:
                    return False
            return True
        events=[r for r in cls.filtered(db.rows('occurrence',rid),body) if r['state']=='VERIFIED'
                and r['simulation']==simulation and overlaps(r) and selected(r)]
        spans=[cut(r) for r in events]
        for oid,a,b in db.db.execute('SELECT occurrence,lo,hi FROM airing_part WHERE ws=? AND rid=?',(db.ws,rid)):
            e=db.find('occurrence',oid)
            if e['recording_id']!=rid and e['state']=='VERIFIED' and e['simulation']==simulation and selected(e) and a<end and b>start:
                spans.append(cut(dict(e,_lo=a,_hi=b)))
        ads=[r for r in spans if r['role'] in ('COMMERCIAL','SPONSOR')]
        totals=dict(marked_time=seconds_total(marks),unique_selected_time=seconds_total(marks,True),
                    summed_ad_time=seconds_total(ads),any_ad_visible=seconds_total(
                        [r for r in ads if r['track']!='AUDIO'],True),
                    main_track_coverage=seconds_total([r for r in spans if r['track']=='MAIN'],True))
        sums.update(totals)
        failures=sum(j['state']=='FAILED' for j in active.values())
        waiting=sum(j['state']=='WAITING_CONTEXT' for j in active.values())
        complete=seconds_total([cut(a) for j in active.values() if j['state']=='COMPLETED'
                                for a in j['_inputs'] if overlaps(a)],True)
        inspected=seconds_total([cut(a) for j in active.values() if j['state']=='COMPLETED'
                                 for a in j['_inputs'] if a['scope']=='RANGE' and overlaps(a)],True)
        busy=sum(j['state'] in ('QUEUED','RUNNING') for j in active.values())
        full=(start==0 and end==rec['_end'] and inspected==rec['_end'] and not reviews
              and all(j['state']=='COMPLETED' for j in active.values())
              and all(a['state']=='SUBMITTED' for a in marks))
        breakdown.append(dict(recording_id=rid,fully_reviewed=full,unresolved=len(reviews),
            failed_jobs=failures,waiting_context=waiting,processing=busy,reviewed_selection=clock(complete),
            window=public(timing(start,end)),totals={k:clock(v) for k,v in totals.items()}))
        def window_row(event,review=None):
            row=detail(db,rec,source,event,review)
            if event['_lo']<start or event['_hi']>end:
                row.update(airing_start=event['start_time'],airing_end=event['end_time'],airing_duration=event['duration'])
                row.update(timing(max(start,event['_lo']),min(end,event['_hi'])))
                if event['_lo']<start:
                    row['start_ref']=None
                if event['_hi']>end:
                    row['end_ref']=None
            return row
        rows.extend(window_row(e) for e in events)
        if body.get('include_unresolved'):
            pending.extend(window_row(r['proposal'],r) for r in cls.filtered(reviews,body) if selected(r['proposal']))
        versions.append(dict(recording_id=rid,revision=rec['revision'],source_id=source['id'],media_version=rec['media_version']))
    check(breakdown,'NO_MATCHING_SOURCE','source_id')
    order=lambda r:(r['source_id'],r['_lo'],r['track'],r['id'])
    rows.sort(key=order)
    pending.sort(key=order)
    scope=requested
    if requested=='FULL_RECORDING' and not all(r['fully_reviewed'] for r in breakdown):
        scope='PARTIAL'
    groups={}
    for field in ('placement','surface_code','ad_category','sentiment','brand_name','product_id','role','creative_id'):
        groups[field]=dict(Counter(r.get(field) or 'null' for r in rows))
    return dict(recording_ids=ids,coverage_scope=scope,simulation=simulation,verified_count=len(rows),
        unresolved_export_count=len(pending),coverage=breakdown,totals={k:clock(v) for k,v in sums.items()},
        groups=groups,version=key(versions,body,rows,pending,breakdown),_rows=rows,_pending=pending)


def safe(value):
    if not isinstance(value,str):
        return value
    value=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',value)
    return "'"+value if value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\n','\r')) else value


def audit_csv(report):
    out=io.StringIO(newline='')
    writer=csv.writer(out)
    writer.writerow(['Sr No','Status','Simulation','Source','Recording ID','Occurrence ID','Review IDs',
        'Track','Role','Brand','Product','Product ID','Creative ID','Start','End','Duration',*HEADINGS,
        *[p+' '+h for p in ('Operator','Proposed') for h in HEADINGS],
        'Origin','Decision reason','Evidence IDs','Coverage','Full airing start','Full airing end','Full airing duration'])
    def history(items):
        return [' | '.join(v or '' for v in column) for column in zip(*(label_values(i) for i in items))]
    for n,r in enumerate(report['_rows']+report['_pending'],1):
        approved=r['state']=='VERIFIED'
        row=[n if approved else None,r['state'],r['simulation'],r['source'],r['recording_id'],
             r['id'] if approved else None,'|'.join(r['review_ids']),r['track'],r['role'],r.get('brand_name'),
             r.get('product_name'),r.get('product_id'),r.get('creative_id'),r['start_time'],r['end_time'],r['duration'],
             *(label_values(r) if approved else [None]*6),*history(r['_manual']),*history(r['_proposed']),
             r['origin'],' | '.join(x or '' for x in r['_reasons']),'|'.join(r['evidence_ids']),report['coverage_scope'],
             r.get('airing_start',r['start_time']),r.get('airing_end',r['end_time']),r.get('airing_duration',r['duration'])]
        writer.writerow([safe(v) for v in row])
    return out.getvalue().encode('utf-8-sig')


def express(report):
    # The backend loads the original read-only into memory. Save only the response bytes.
    from openpyxl import load_workbook
    book=load_workbook(io.BytesIO(TEMPLATE.read_bytes()))
    sheet=book['expressreport']
    headers=[cell.value for cell in sheet[1]]
    if len(headers)!=32 or headers[22:24]!=['Duration (HH:MM:SS)','Duration (seconds)']:
        raise ValueError('Unexpected template')
    # The template has thousands of preformatted blank lines. Trim only the in-memory copy.
    count=len(report['_rows'])
    if sheet.max_row>count+1:
        sheet.delete_rows(count+2,sheet.max_row-count-1)
    for n,r in enumerate(report['_rows'],1):
        role=r['role']
        known=role in ('COMMERCIAL','PROMO','EDITORIAL')
        day=None
        if r.get('recording_start_utc'):
            instant=datetime.fromisoformat(r['recording_start_utc'])+timedelta(milliseconds=r['_lo'])
            day=instant.astimezone(ZoneInfo(r['timezone'])).date()
        values={1:n,2:r['source'],3:role,4:r.get('commercial',int(role=='COMMERCIAL') if known else None),
                5:r.get('promo',int(role=='PROMO') if known else None),6:r.get('brand_name'),7:r.get('product_name'),
                8:r['source_code'],9:day.isocalendar().week if day else None,10:day.strftime('%A') if day else None,
                11:day,12:r['language'],13:r.get('programme_name'),14:r.get('story'),15:r.get('sub_story')}
        for col,val in values.items():
            cell=sheet.cell(n+1,col)
            cell.value=safe(val)
            if isinstance(val,str):
                cell.data_type='s'
        for col,field in ((20,'start_time'),(22,'end_time'),(23,'duration'),(24,'duration')):
            cell=sheet.cell(n+1,col)
            value=display_duration(r['_lo'],r['_hi']) if field=='duration' and '_hi' in r and not r.get('parts') else r.get(field)
            cell.value=parse(value)/86400000 if value is not None else None
            cell.number_format='[hh]:mm:ss'
    sheet.auto_filter.ref=f'A1:AF{max(1,len(report["_rows"])+1)}'
    result=io.BytesIO()
    book.save(result)
    return result.getvalue()


def archive_dir(home):
    folder=home/'reports'
    if folder.resolve()!=folder or folder.is_symlink() or folder.is_junction():
        raise ValueError('Invalid report directory')
    folder.mkdir(exist_ok=True)
    return folder


def generate_next(db,home):
    row=db.db.execute("SELECT ws,id FROM object_store WHERE kind='report' AND state='QUEUED' ORDER BY rowid LIMIT 1").fetchone()
    if not row:
        return False
    db.ws,identity=row
    report=db.find('report',identity)
    db.db.commit()
    try:
        if report['format'] in qc_reports.FORMATS:
            data=(qc_reports.csv_download(report,safe) if FORMATS[report['format']]=='csv'
                  else qc_reports.workbook(report,express,safe))
        else:
            data=(express if report['format']=='EXPRESS_XLSX' else audit_csv)(report)
        digest=hashlib.sha256(data).hexdigest()
        filename=uid('file')+'.'+FORMATS[report['format']]
        path=archive_dir(home)/filename
        with path.open('xb') as f:
            f.write(data)
        report.update(state='READY',_file=filename,sha256=digest,size_bytes=len(data),
                      download_url=f'{BASE}/reports/{identity}/download')
    except Exception as exc:
        report.update(state='FAILED',error=dict(code='EXPORT_FAILED',message=type(exc).__name__,retryable=True))
    db.start()
    if db.find('report',identity)['state']=='QUEUED':
        report['revision']+=1
        db.put('report',report)
    return True


def register(app,record,answer,require):
    simulated=not app.config['ANALYSIS']

    def audit_snapshot(ids):
        port=request.environ['SERVER_PORT']
        check(port.isdecimal() and 0<int(port)<65536,'INVALID_PORT')
        return qc_reports.capture(g.db,ids,'http://127.0.0.1:'+port)

    @app.get(BASE+'/reports/qc-summary')
    def qc_summary():
        require('admin')
        body=request.args.to_dict()
        body['recording_ids']=request.args.getlist('recording_ids')
        fields(body,'recording_ids date_from date_to')
        ids=qc_reports.scope(body,record)
        audit,revision=audit_snapshot(ids)
        return answer(dict(recording_ids=ids,qc_revision=revision,**qc_reports.counts(audit)))

    @app.get(BASE+'/analytics')
    def analytics():
        check(g.role in ('admin','reviewer','viewer'),'FORBIDDEN',status=403)
        body=request.args.to_dict()
        body['recording_ids']=request.args.getlist('recording_ids')
        fields(body,' '.join(FILTERS))
        data=snapshot(body,record,simulated)
        data['items']=data['_rows']
        return answer(data)

    @app.post(BASE+'/reports')
    def reports():
        require('admin')
        body=g.body
        fields(body,' '.join(FILTERS+QC_DATES)+' format qa include_unresolved approved_for_viewers','recording_ids format')
        fmt=body['format']
        check(string(fmt) and fmt in FORMATS,'INVALID_FORMAT','format')
        for k in ('qa','include_unresolved','approved_for_viewers'):
            check(type(body.get(k,False)) is bool,'INVALID_FLAG',k)
        qa=body.get('qa',False)
        check(not simulated or qa,'QA_REQUIRED','qa')
        check(not body.get('include_unresolved') or (qa and fmt=='AUDIT_CSV'),'AUDIT_ONLY')
        check(not body.get('approved_for_viewers') or (not qa and fmt=='EXPRESS_XLSX'),'PRIVATE_AUDIT')
        pair=fmt in qc_reports.FORMATS
        if pair:
            # Both files always cover the same complete recording or batch.
            check(not set(body).intersection(set(FILTERS)-{'recording_ids','coverage_scope'}),'FULL_SCOPE_REQUIRED')
            ids=qc_reports.scope(body,record)
            check(ids,'NO_MATCHING_RECORDINGS','date_from')
            body=dict(body,recording_ids=ids)
        else:
            check(not set(QC_DATES).intersection(body),'QC_DATES_ONLY')
        data=snapshot(body,record,simulated)
        if pair:
            scope=ids[0] if len(ids)==1 else 'batch_'+key(ids)[:16]
            audit,revision=audit_snapshot(ids)
            runs=sorted(set(r['Run'] for r in audit['Sources']))
            run=runs[0] if len(runs)==1 else 'run_'+key(runs)[:16]
            prefix=re.sub('[^a-zA-Z0-9_-]','_',scope+'_'+run)
            data.update(_qc=audit,qc_revision=revision,run_id=run,scope_id=scope,
                        filename=prefix+'_'+qc_reports.FORMATS[fmt]+'.'+FORMATS[fmt],
                        **qc_reports.counts(audit))
            # The request transaction serializes double clicks with different transport keys.
            identity=key('qc-v3',body,revision,data['version'],request.environ['SERVER_PORT'])
            prior=g.db.db.execute("""SELECT id FROM object_store WHERE ws=? AND kind='report'
                    AND state IN ('QUEUED','READY') AND json_extract(payload,'$._qc_key')=?
                    ORDER BY rowid DESC LIMIT 1""",(g.db.ws,identity)).fetchone()
            if prior:
                saved=g.db.find('report',prior[0])
                if saved['state']=='QUEUED' or valid_artifact(saved):
                    return answer(saved,202)
            data['_qc_key']=identity
        report=dict(id=uid('report'),format=fmt,state='QUEUED',filters=body,
                    qa=qa,download_url=None,error=None,**data)
        return answer(g.db.put('report',report),202)

    def valid_artifact(item):
        folder=archive_dir(app.config['DAI_HOME'])
        p=folder/item['_file']
        return (p.parent==folder and p.resolve()==p and p.is_file() and p.stat().st_nlink==1
                and hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256'])

    def permitted(identity):
        item=g.db.find('report',identity)
        check(g.role=='admin' or (g.role=='viewer' and item['filters'].get('approved_for_viewers')),
              'FORBIDDEN',status=403)
        for rid in item['recording_ids']:
            record(rid)
        return item

    @app.get(BASE+'/reports/<identity>')
    def report_detail(identity):
        return answer(permitted(identity))

    @app.get(BASE+'/reports/<identity>/download')
    def report_download(identity):
        item=permitted(identity)
        check(item['state']=='READY','NOT_READY',status=409)
        folder=archive_dir(app.config['DAI_HOME'])
        p=folder/item['_file']
        check(p.parent==folder and p.resolve()==p and p.is_file() and p.stat().st_nlink==1,
              'ARTIFACT_UNAVAILABLE',status=409)
        data=p.read_bytes()
        check(hashlib.sha256(data).hexdigest()==item['sha256'],'ARTIFACT_CHANGED',status=409)
        name=('QA-' if item['qa'] else '')+identity+'.'+FORMATS[item['format']]
        return send_file(io.BytesIO(data),as_attachment=True,download_name=item.get('filename',name))
