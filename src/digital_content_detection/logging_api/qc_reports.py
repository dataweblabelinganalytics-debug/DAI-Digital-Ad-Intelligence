"""Recording-scoped QC snapshots. Audit events, never cross joins, supply history."""
import csv
import io
import json
from collections import defaultdict
from datetime import date, datetime
from zoneinfo import ZoneInfo
from .core import key, clock, check, string, display_duration
from .classification import LABELS

FORMATS={'BEFORE_QC':'01_Before_QC','AFTER_QC':'02_After_QC'}
FORMATS.update({k+'_CSV':v for k,v in list(FORMATS.items())})
UNKNOWN='Unclassified — review required'


def recording_date(rec):
    if rec.get('recording_start_utc'):
        return datetime.fromisoformat(rec['recording_start_utc']).astimezone(ZoneInfo(rec['timezone'])).date().isoformat()
    return rec.get("programme_date")


def scope(body,record):
    ids=body.get('recording_ids')
    check(isinstance(ids,list) and 0<len(ids)<=100 and all(string(i) for i in ids)
          and len(set(ids))==len(ids),'INVALID_RECORDINGS','recording_ids')
    for k in ('date_from','date_to'):
        if k in body:
            try:
                valid=date.fromisoformat(body[k]).isoformat()==body[k]
            except (ValueError,TypeError):
                valid=False
            check(valid,'INVALID_DATE',k)
    lo,hi=body.get('date_from'),body.get('date_to')
    check(not (lo and hi and lo>hi),'INVALID_DATE_RANGE','date_to')
    selected=[]
    for rid in sorted(ids):
        day=recording_date(record(rid))
        if (not lo or day and day>=lo) and (not hi or day and day<=hi):
            selected.append(rid)
    return selected


def counts(rows):
    return dict(python_count=sum(r['Origin']=='LOCAL' for r in rows.get('Proposals',[])),
                approved_count=sum(r['Status']=='Approved' for r in rows.get('Verified_IDs',[])),
                corrected_count=sum(r['Status']=='Corrected' for r in rows.get('Verified_IDs',[])),
                pending_count=len(rows.get('Pending',[])),rejected_count=len(rows.get('Rejected',[])))


def field_changes(db,item):
    from .review_data import compare_fields
    return compare_fields(db,item,item.get('final_items') or [])

def corrected(event,review,proposal):
    # The desk submits EDIT even when the reviewer confirms unchanged values.
    if review.get('action') in ('SPLIT','MERGE') or any(event.get(x)!=proposal.get(x) for x in ('transcript','notes','variant','offer')) or bool(event.get('regions')!=review.get('_regions') and (event.get('regions') or review.get('_regions'))):
        return True
    fields=('_lo','_hi','role','track','placement','brand_name','product_name','product_id',*LABELS)
    return (any(event.get(k)!=proposal.get(k) for k in fields)
            or set(event.get('features') or [])!=set(proposal.get('features') or []))


def capture(db,recordings,origin):
    rows=defaultdict(list)
    revision=[]
    for rid in sorted(recordings):
        rec=db.find('recording',rid)
        src=db.find('source',rec['source_id'])
        identity=dict(Platform=rec['platform'],Source=src['name'],Source_ID=src['id'],Recording=rid,Session=rec.get('session_id',rid),
                      Run=rec.get('run_id',rid),Epoch=rec.get('clock_epoch','0'),Language=rec['language'],
                      Recording_ID=rid,Recording_date=recording_date(rec),Timezone=rec['timezone'])
        marks={m['id']:m for m in db.rows('annotation',rid)}
        jobs={j['id']:j for j in db.rows('job',rid)}
        reviews={r['id']:r for r in db.rows('review',rid)}
        events={r['id']:r for r in db.rows('occurrence',rid)}
        originals={}
        changes=[]
        for instant,actor,kind,entity,rev,snapshot in db.db.execute(
                """SELECT instant,actor,kind,entity,revision,snapshot FROM audit
                   WHERE ws=? AND kind IN ('annotation','review','occurrence','recording','job','evidence')
                   AND (entity=? OR json_extract(snapshot,'$.recording_id')=?) ORDER BY rowid""",(db.ws,rid,rid)):
            revision.append([entity,rev,instant])
            item=json.loads(snapshot)
            if kind in ('annotation','review','evidence','job'):
                originals.setdefault(entity,item)
            if kind in ('annotation','review'):
                changes.append((instant,actor,kind,entity,rev,item))
        raw={i:originals.get(i,r) for i,r in reviews.items()}
        tags={i:r['proposal']['id'] for i,r in raw.items()}
        def labels(p):
            return dict(Start=p.get('start_time'),End=p.get('end_time'),
                Duration=p['duration'] if p.get('parts') else display_duration(p['_lo'],p['_hi']) if '_hi' in p else p.get('duration'),
                Legacy_duration=p.get('duration') if '_hi' in p and not p.get('parts') and p.get('duration')!=display_duration(p['_lo'],p['_hi']) else None,
                Parts=p.get('parts'),Variant=p.get('variant'),Offer=p.get('offer'),Notes=p.get('notes'),Final_transcript=p.get('transcript'),
                Start_ref=p.get('start_ref'),End_ref=p.get('end_ref'),Track=p.get('track'),
                Position=p.get('placement',p.get('position_codes')),Content_type=p.get('role'),
                Brand=p.get('brand_name'),Product=p.get('product_name'),Product_ID=p.get('product_id'),
                Creative_ID=p.get('creative_id'),Category=p.get('ad_category'),Surface=p.get('surface_code'),Sentiment=p.get('sentiment'),
                Target=p.get('sentiment_target'),Sentiment_evidence=p.get('sentiment_evidence'),
                Tags=p.get('features',p.get('type_codes')),Regions=p.get('_regions',p.get('regions')),Note=p.get('note'),
                Playback=origin+'/desk/?recording='+rid+'&at='+p.get('start_time','00:00:00')+
                    ('&frame='+p['start_ref'] if p.get('start_ref') else ''))
        for m in marks.values():
            original=originals.get(m['id'],m)
            rows['Marks'].append(dict(identity,Mark_ID=m['id'],Revision=original['revision'],
                Scope=original['scope'],Origin=original.get('origin','MANUAL'),**labels(original)))
        for j in jobs.values():
            for linked in j.get('_linked_reviews',[]):
                rows['QC_History'].append(dict(identity,ID=linked,Tag_ID=tags.get(linked),Job_ID=j['id'],Action='LINKED',
                    Mark_IDs=[a['annotation_id'] for a in j['inputs']],Decision_UTC=j['created_at']))
        for r in sorted(reviews.values(),key=lambda row:(row['proposal']['_lo'],row['id'])):
            j=jobs[r['job_id']]
            initial=raw[r['id']]
            p=initial['proposal']
            job=originals.get(j['id'],j)
            current=all(marks[a['annotation_id']]['state']!='DELETED' and
                        marks[a['annotation_id']]['revision']==a['revision'] for a in j['inputs'])
            source=dict(identity,Tag_ID=p['id'],Proposal_ID=p['id'],Review_ID=r['id'],Job_ID=j['id'],Origin=initial['origin'],
                        Mark_IDs=initial['annotation_ids'],Mark_revisions=job['inputs'],**labels(p))
            source['Creative_ID']=p.get('creative_id') or (initial.get('match') or {}).get('creative_id')
            source['Regions']=p.get('regions') or [m.get('regions',[]) for m in job['_inputs'] if m['id'] in initial['annotation_ids']]
            source.update(Evidence_IDs=p['evidence_ids'],Confidence=initial.get('confidence'),Reason=initial.get('reason'),
                          Classification=UNKNOWN if p.get('role') in ('UNKNOWN',None,'') else p.get('role'))
            evidence=[originals.get(i) or db.find('evidence',i) for i in p['evidence_ids']]
            source.update(Transcript=[e.get('transcript') for e in evidence],OCR=[e.get('ocr_text') for e in evidence],
                          Diagnostics=[e.get('diagnostics') for e in evidence])
            if j.get('stages'):
                later=db.find('supplement',r['id'],False) or {}
                source.update(Analysis_status=j['stages']['qc'],ASR_status=j['stages']['transcription'],
                    Additional_transcript=later.get('transcript'),Additional_OCR=later.get('ocr_text'))
            rows['Proposals'].append(source)
            if r['state']=='RESOLVED' and r.get('action')=='REJECT':
                instant=next((t for t,_,_,eid,v,_ in reversed(changes) if eid==r['id'] and v==r['revision']),None)
                rows['Rejected'].append(dict(source,Reviewer=r.get('decided_by'),Decision_UTC=r.get('decided_at',instant),
                    Decision_reason=r.get('reason_for_decision'),Revision=r['revision']))
            elif r['state']=='OPEN':
                if current and j['state']!='SUPERSEDED':
                    rows['Pending'].append(dict(source,Status='PENDING',Revision=r['revision']))
                else:
                    rows['QC_History'].append(dict(identity,ID=r['id'],Tag_ID=p['id'],Proposal_ID=p['id'],Action='SUPERSEDED',
                                                   Revision=r['revision'],Mark_IDs=r['annotation_ids']))
        for instant,actor,kind,eid,rev,item in changes:
            if kind=='review':
                rows['QC_History'].append(dict(identity,ID=eid,Tag_ID=tags[eid],Proposal_ID=item['proposal']['id'],
                    Action=item.get('action') or item['state'],Revision=rev,Reviewer=actor,Decision_UTC=instant,
                    Reason=item.get('reason_for_decision'),Mark_IDs=item['annotation_ids'],
                    Occurrence_IDs=item['occurrence_ids'],Final=item.get('final_items'),
                    Field_changes=field_changes(db,item),
                    **labels(raw[eid]['proposal'])))
            else:
                rows['QC_History'].append(dict(identity,ID=eid,Action=item['state'],Revision=rev,
                                                Reviewer=actor,Decision_UTC=instant,**labels(item)))
        linked=defaultdict(set)
        for review in reviews.values():
            for oid in review.get('occurrence_ids',[]):
                linked[oid].add(review['id'])
        for e in sorted(events.values(),key=lambda row:(row['_lo'],row['track'],row['id'])):
            if e['state']=='VERIFIED':
                ids=sorted(set(e['review_ids'])|linked[e['id']])
                parents=sorted({tags[i] for i in ids}) or e.get('mark_ids',[])
                changed=any(corrected(e,reviews[i],raw[i]['proposal']) for i in e['review_ids'])
                sheet='Corrected' if changed else 'Approved'
                event=dict(identity,Tag_ID='|'.join(parents),Tag_IDs=parents,Occurrence_ID=e['id'],
                           Review_IDs=ids,Status=sheet,Origin=e.get('origin'),**labels(e))
                event['Analysis_status']=[jobs[reviews[v]['job_id']].get('stages',{}).get('qc','Legacy')
                                           for v in ids if v in reviews]
                event['ASR_status']=[jobs[reviews[v]['job_id']].get('stages',{}).get('transcription','Legacy')
                                     for v in ids if v in reviews]
                rows['Verified_IDs'].append(event)
                # The legacy sheet includes all content. Keep non-ads out of the ad sheets.
                if e['role'] in ('COMMERCIAL','SPONSOR'):
                    rows[sheet].append(event)
                else:
                    rows['Other_verified'].append(event)
        rows['Sources'].append(identity)
    return dict(rows),key(revision)[:20]


def sections(report):
    if report['format'].startswith('BEFORE_QC'):
        return ['Proposals','Marks']
    titles=['Approved','Corrected','Rejected','Pending','QC_History']
    if report['_qc'].get('Other_verified'):
        titles.append('Other_verified')
    return titles


def cell_value(value,safe):
    if isinstance(value,(list,dict)):
        value=json.dumps(value,ensure_ascii=False)
    return safe(value)


def csv_download(report,safe):
    # Each section has its own grain. Only Approved/Corrected are final airings.
    out=io.StringIO(newline='')
    rows=report['_qc']
    titles=sections(report)
    columns=list(dict.fromkeys(['Recording_ID','Tag_ID','Occurrence_ID','Product_ID','Creative_ID',
                                'Start','End','Duration']+
                [k for title in titles for row in rows.get(title,[]) for k in row]))
    writer=csv.writer(out)
    writer.writerow(['Section','QC_revision',*columns])
    for title in titles:
        for row in rows.get(title,[]):
            writer.writerow([title,report['qc_revision'],*[cell_value(row.get(k),safe) for k in columns]])
    return out.getvalue().encode('utf-8-sig')


def workbook(report,express,safe):
    from openpyxl import Workbook,load_workbook
    after=report['format']=='AFTER_QC'
    if after:
        book=load_workbook(io.BytesIO(express(report)))
        sheets=sections(report)+['Verified_IDs']
    else:
        book=Workbook()
        book.remove(book.active)
        sheets=sections(report)
    rows=report['_qc']
    meta=dict(Scope=report['scope_id'],Run=report['run_id'],QC_revision=report['qc_revision'],
              Report_ID=report['id'],Snapshot_UTC=report['created_at'],Verified=report['verified_count'],
              Status='No verified occurrences' if not report['verified_count'] else 'Verified occurrences available',
              Pending=len(rows.get('Pending',[])),Rejected=len(rows.get('Rejected',[])),
              Python_tags=report.get('python_count'),Approved=report.get('approved_count'),
              Corrected=report.get('corrected_count'),Date_from=report['filters'].get('date_from'),
              Date_to=report['filters'].get('date_to'),**report['totals'])
    overflow=[]
    for title in [*sheets,'Sources','Metadata']:
        sheet=book.create_sheet(title)
        entries=rows.get(title,[]) if title!='Metadata' else [meta]
        keys=list(dict.fromkeys(k for row in entries for k in row))
        if not keys:
            keys=['Recording_ID','Run','Tag_ID','Occurrence_ID','Product_ID','Creative_ID','Start','End','Duration','Status']
            keys+=dict(Rejected=['Reviewer','Decision_reason','Decision_UTC'],
                       Proposals=['Brand','Product','Position','Category','Sentiment','Transcript','OCR'],
                       QC_History=['Action','Reviewer','Reason','Decision_UTC','Occurrence_IDs'],
                       Marks=['Mark_ID','Scope']).get(title,[])
        sheet.append(keys)
        for row_number,row in enumerate(entries,2):
            values=[]
            for k in keys:
                value=cell_value(row.get(k),safe)
                if isinstance(value,str) and len(value)>32000:
                    # Avoid silent Excel truncation of long OCR or transcript evidence.
                    for offset in range(0,len(value),16000):
                        overflow.append([title,row_number,row.get('Tag_ID'),k,offset//16000+1,value[offset:offset+16000]])
                    value='See Long_values · '+k
                values.append(value)
            sheet.append(values)
            if 'Playback' in keys:
                c=sheet.cell(row_number,keys.index('Playback')+1)
                if c.value:
                    c.hyperlink=c.value
        sheet.freeze_panes='A2'
        sheet.auto_filter.ref=sheet.dimensions
        for cell in sheet[1]:
            sheet.column_dimensions[cell.column_letter].width=max(17,min(42,len(cell.value)+8))
    if overflow:
        sheet=book.create_sheet('Long_values')
        sheet.append(['Sheet','Row','Tag_ID','Column','Part','Text'])
        for row in overflow:
            sheet.append(row)
            sheet.cell(sheet.max_row,6).data_type='s'
    out=io.BytesIO()
    book.save(out)
    return out.getvalue()
