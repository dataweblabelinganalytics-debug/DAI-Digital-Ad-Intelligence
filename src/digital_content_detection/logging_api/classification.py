"""Classification rules shared by annotation, worker, review and filter paths."""
import json
from pathlib import Path
from .core import TAGS, check, string

TAXONOMY = json.loads(Path(__file__).with_name('taxonomy_v2.json').read_text(encoding='utf8'))
CODES = {name: tuple(x['code'] for x in options if x['active'])
         for name, options in TAXONOMY.items() if name != 'version'}
LABELS = ('surface_code', 'ad_category', 'sentiment', 'sentiment_target', 'sentiment_evidence')
FILTERS = {'placement':'positions','surface_code':'surfaces','ad_category':'ad_categories',
           'sentiment':'sentiments','sentiment_target':None}


def validate_labels(data, positions):
    for name in LABELS:
        data.setdefault(name, None)
    for name, group in list(FILTERS.items())[1:4]:
        check(data[name] is None or data[name] in CODES[group], 'INVALID_CODE', name)
    check(data['surface_code'] is None or 'IN_SCENE' in positions, 'SURFACE_REQUIRES_IN_SCENE', 'surface_code')
    for name in ('sentiment_target', 'sentiment_evidence'):
        valid = data[name] is None if data['sentiment'] is None else string(data[name], 1000)
        check(valid, 'INVALID_ASSESSMENT', name)


def validate_mark(data):
    for field, group, exclusive in [('position_codes','positions','UNKNOWN'), ('type_codes','types','UNK')]:
        codes = data.get(field)
        check(isinstance(codes, list) and all(x in CODES[group] for x in codes)
              and len(set(codes)) == len(codes) and (exclusive not in codes or len(codes)==1),
              'INVALID_CODES', field)
    if data['scope']=='ITEM':
        check(len(data['position_codes']) <= 1 and (data['position_codes'] or data['type_codes']),
              'INVALID_ITEM', 'position_codes')
    validate_labels(data, data['position_codes'])


def patch_mark(body, changes, old):
    version = changes.get('taxonomy_version', body.get('taxonomy_version'))
    if version == 'v1':
        check(not any(k in changes for k in ('position_codes', *LABELS)) and
              (not old or old['taxonomy_version']=='v1'), 'LOSSY_DOWNGRADE', 'taxonomy_version')
    if version == 'v2' and old and old['taxonomy_version']=='v1':
        legacy = old['type_codes']
        check(all(x in TAGS for x in legacy), 'UNKNOWN_LEGACY_CODE', 'type_codes', 409)
        body['position_codes'] = [c for c in legacy if c in CODES['positions']]
        body['type_codes'] = [c for c in legacy if c in CODES['types']]
    body.update(changes)
    if version != 'v2':
        return
    if isinstance(changes.get('position_codes'),list) and 'IN_SCENE' not in changes['position_codes']:
        body.setdefault('surface_code', None)
        if 'surface_code' not in changes:
            body['surface_code'] = None
    if 'sentiment' in changes and changes['sentiment'] is None:
        for k in ('sentiment_target','sentiment_evidence'):
            if k not in changes:
                body[k] = None


def hints(mark):
    return mark.get('position_codes', []) + mark['type_codes']


def lane(place):
    if place in ('FS','INT'):
        return 'MAIN'
    if place=='IN_SCENE':
        return 'INTEGRATION'
    if place=='SPOKEN':
        return 'AUDIO'
    return 'OVERLAY'


def compare(manual, proposal):
    results = {}
    positions = manual.get('position_codes', [])
    if positions:
        results['placement'] = ('UNCERTAIN' if 'UNKNOWN' in positions or proposal['placement']=='UNKNOWN'
                                else 'AGREES' if proposal['placement'] in positions else 'MISMATCH')
    for k in ('surface_code','ad_category','sentiment'):
        if manual.get(k) is None:
            continue
        same = manual[k] == proposal[k]
        if k=='sentiment':
            same = same and manual['sentiment_target']==proposal['sentiment_target']
        results[k] = 'UNCERTAIN' if proposal[k] is None else 'AGREES' if same else 'MISMATCH'
    return results


def attach(review, mark, labels):
    proposal = review['proposal']
    proposal.update(labels)
    validate_labels(proposal, [proposal['placement']])
    manual = review['manual']
    manual.update({k:mark.get(k) for k in ('position_codes', *LABELS)})
    fields = compare(manual, proposal)
    review.update(taxonomy_version='v2',field_comparisons=fields)
    if review['comparison'] != 'NO_AD':
        review['comparison'] = ('MISMATCH' if 'MISMATCH' in fields.values()
                                else 'UNCERTAIN' if not fields or 'UNCERTAIN' in fields.values() else 'AGREES')


def filtered(rows, args):
    for name, group in FILTERS.items():
        if name not in args:
            continue
        expected = args[name]
        check(string(expected,1000) and (not group or expected=='null' or expected in CODES[group]),
              'INVALID_FILTER',name)
        def matches(row):
            obj = row.get('proposal',row)
            if name=='placement' and 'scope' in obj:
                values = [c for c in hints(obj) if c in CODES['positions']]
                return expected in values if expected!='null' else not values
            return obj.get(name) == (None if expected=='null' else expected)
        rows = [r for r in rows if matches(r)]
    return rows


def persist(conn, ws, kind, obj):
    if kind not in ('annotation','review','occurrence') or obj.get('taxonomy_version')!='v2':
        return
    event = obj.get('proposal', obj)
    identity = (ws, kind, obj['id'], obj['revision'])
    origin = {'annotation':'MANUAL','review':obj.get('origin','MOCK'),'occurrence':'REVIEWED'}[kind]
    conn.execute('''INSERT INTO classification_revision
        (ws,kind,entity,revision,rid,lo,hi,origin,placement,surface_code,ad_category,sentiment,sentiment_target,sentiment_evidence)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(ws,kind,entity,revision) DO NOTHING''',
        (*identity,obj['recording_id'],event['_lo'],event['_hi'],origin,event.get('placement'),
         *(event.get(k) for k in LABELS)))
    for code in event.get('position_codes',[]):
        conn.execute('''INSERT INTO annotation_position (ws,kind,entity,revision,code)
                        VALUES(?,?,?,?,?) ON CONFLICT DO NOTHING''',(*identity,code))
