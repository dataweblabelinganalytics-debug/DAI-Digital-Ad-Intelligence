"""Create a human-only review from a precise saved ITEM, without inference."""
from . import classification as cls
from .core import event_key, BASE, check, key, timing, uid


def stage(db,job):
    rid=job['recording_id']
    for m in job['_inputs']:
        positions=m.get('position_codes',[])
        check(m['scope']=='ITEM' and not m.get('incomplete') and len(positions)==1,
              'COMPLETE_ITEM_REQUIRED','items')
        place=positions[0]
        codes=m['type_codes']
        role='PROMO' if 'PR' in codes else 'SPONSOR' if 'SP' in codes else 'UNKNOWN'
        bounds=timing(m['_lo'],m['_hi'])
        bounds.update(start_ref=m.get('start_ref'),end_ref=m.get('end_ref'))
        eid=uid('ev')
        db.put('evidence',dict(id=eid,recording_id=rid,origin='MANUAL',simulation=job['simulation'],
               time_basis='RECORDING',view=place,preview_url=f'{BASE}/recordings/{rid}/preview',
               transcript=None,roman_hindi=None,english=None,mixed=None,**bounds))
        proposal=dict(id=uid('prop'),decision='REVIEW',track=cls.lane(place),role=role,
            placement=place,features=[c for c in codes if c in ('QR','PP','ST','BM')],
            brand_name=None,product_name=None,product_id=None,evidence_ids=[eid],**bounds)
        manual=dict(annotation_id=m['id'],type_codes=codes,note=m.get('note'))
        review=dict(id=uid('rev'),recording_id=rid,job_id=job['id'],annotation_ids=[m['id']],
            origin='MANUAL',confidence='MANUAL',simulation=job['simulation'],state='OPEN',
            comparison='UNCERTAIN',reason='Operator mark. Confirm classification before publishing.',
            manual=manual,proposal=proposal,occurrence_ids=[],
            _regions=m.get('regions',[]),_lineage=event_key(rid,proposal['track'],place,m['_lo'],m['_hi'],m.get('regions',[])))
        for old in db.rows('review',rid):
            if old.get('_lineage')==review['_lineage'] and old['state']=='RESOLVED':
                review['previous_decision']=dict(action=old['action'],review_id=old['id'],
                                                 occurrence_ids=old['occurrence_ids'])
                break
        cls.attach(review,m,{k:m.get(k) for k in cls.LABELS})
        review.update(comparison='UNCERTAIN',field_comparisons={})
        db.put('review',review)
        job['review_ids'].append(review['id'])
    job.update(state='REVIEW_REQUIRED',stage='MANUAL',progress_pct=100,external_status='DISABLED')
