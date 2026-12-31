import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

from ..config import AppConfig
from ..segmentation.configuration import build_segmentation_config
from ..segmentation.engine import SegmentationEngine
from ..segmentation.features import load_transition_phrases
from .language import LocalVectors,render
from .signals import REGIONS


def speech(root,settings,source,end,folder):
    warnings=[]
    paths=list((root/'work').glob('*/transcription/*/transcript.json'))
    if (folder/'local-transcript.json').exists():
        paths.append(folder/'local-transcript.json')
    for path in sorted(paths,key=lambda p:p.stat().st_mtime,reverse=True):
        try:
            data=json.loads(path.read_text(encoding='utf8'))
            if data.get('source_sha256')!=source or data['status'] not in ('completed','partial','no_speech'):
                continue
            data['segments']=[s for s in data['segments'] if s['end_ms']<=end]
            data['video_duration_ms']=end
            cfg=build_segmentation_config(AppConfig(root,settings),{'SEGMENTATION_STRATEGY':'hybrid'})
            cues=load_transition_phrases(cfg['transition_phrases_file'])
            try:
                result=SegmentationEngine(cfg,encoder=LocalVectors(cfg)).run(data,*cues)
            except Exception as error:
                warnings.append('local embeddings unavailable '+type(error).__name__)
                result=SegmentationEngine(dict(cfg,strategy='lexical')).run(data,*cues)
            lines=[dict(id=s['segment_id'],start=s['start_ms'],end=s['end_ms'],
                        words=[w.get('word_id') for w in s.get('words',[])],**render(s['text'])) for s in data['segments']]
            return dict(path=str(path),mode=result['segmentation_strategy'],lines=lines,
                        candidates=result['_boundary_candidates'],gaps=result['unobserved_intervals'],
                        warnings=warnings+result['warnings']+['ASR alignment uncertain'])
        except (KeyError,ValueError,RuntimeError,OSError) as error:
            warnings.append(type(error).__name__)
    return dict(mode='unavailable',lines=[],candidates=[],warnings=warnings+['no matching local ASR'])


def delta(a,b):
    return sum(abs(x-y) for x,y in zip(a,b))/len(a)


def placements(samples,end,catalog,step):
    hits=defaultdict(list)
    for s in samples:
        regions=defaultdict(list)
        for line in s.get('ocr',[]):
            x,y=[v[0] if isinstance(v,list) else v for v in (line['x'],line['y'])]
            key=('bottom' if y>=350 else 'top' if y<65 else 'left' if x<120 else 'right' if x>632 else 'center')
            regions[key].append(line['text'])
        for rule in catalog:
            matched=[k for k,v in regions.items() if re.search(rule['pattern'],' '.join(v),re.I)]
            if not matched:
                continue
            for region in matched:
                track={'center':'main','bottom':'lower','left':'lower'}.get(region,region)
                hits[rule['pattern'],track].append((s['ms'],[region],rule))
    rows=[]
    for (_,track),points in hits.items():
        current=None
        for t,regions,rule in points:
            if current is None or t-current['last']>4000:
                current=dict(track=track,start=t,evidence=[],regions=[],brand=rule.get('brand'),
                             product=rule.get('product'),role='unverified',decision='REVIEW')
                rows.append(current)
            current.update(last=t,end=min(end,t+step))
            current['regions']=sorted(set(current['regions']+regions))
            current['evidence'].append(t)
    for row in rows:
        if row['track']=='lower':
            row['track']='L-band' if len(row['regions'])>1 else row['regions'][0]
    return rows


def detect(d,speech,end,catalog,step):
    samples=[s for s in d['samples'] if s['ms']<end]
    shots=[x for x in d['shots'] if x[0]<end]
    levels=defaultdict(list)
    for t,v in d['levels']:
        if 0<=t<end:
            levels[t//250].append(v)
    energy={k:statistics.median(v) for k,v in levels.items()}
    audio=[k*250 for k,v in energy.items() if k-1 in energy and abs(v-energy[k-1])>=9]
    regions=[]
    for a,b,c in zip(samples,samples[1:],samples[2:]):
        changed=[k for k in REGIONS if k not in ('main','center') and
                 min(delta(a['regions'][k],s['regions'][k]) for s in (b,c))>32]
        if changed:
            regions.append(dict(ms=b['ms'],regions=changed,center_delta=delta(a['regions']['center'],b['regions']['center'])))
    rows=placements(samples,end,catalog,step)
    reasons=defaultdict(list)
    for row in rows:
        if row['track']=='main':
            left=max([t for t,v in shots if t<=row['start'] and v>=25],default=0)
            right=min([t for t,v in shots if t>row['last'] and v>=25],default=end)
            if row['start']-left<=3000 and right-row['last']<=4000:
                row.update(start=left,end=right)
            for t in (row['start'],row['end']):
                reasons[t].append('OCR identity change')
    for c in speech['candidates']:
        if c['accepted'] and not c['is_endpoint'] and c['timestamp_ms']<end:
            reasons[c['timestamp_ms']].append('topic')
    for t,v in shots:
        if v>27 and any(abs(a-t)<400 for a in audio) and not any(r['start']<t<r['end'] for r in rows if r['track']=='main'):
            reasons[t].append('audio + visual')
        if v>=30 and any(0<=r['ms']-t<=step and r['center_delta']>=20 for r in regions):
            reasons[t].append('persistent layout + strong shot')
    cuts=[0]
    for t in sorted(reasons):
        if cuts[-1]+500<t<end:
            cuts.append(t)
    cuts.append(end)
    timeline=[dict(start=a,end=b,track='main',role='unverified',reasons=reasons[a],
                   decision='NEEDS_NEXT' if b==end else 'REVIEW') for a,b in zip(cuts,cuts[1:])]
    gaps=[g for g in d['gaps'] if (g[1] if g[0]=='audio' else g[0])=='missing PTS' or
          (g[1] if g[0]=='audio' else g[0])<end]
    return dict(main=timeline,unresolved_shots=[t for t,v in shots if v>=30 and t not in cuts],placements=rows,shots=shots,region_changes=regions,audio_changes=audio,
                gaps=gaps,coverage_ms=None if gaps else end,
                sample_count=len(samples),bbox_grid=[96,54],regions=REGIONS)
