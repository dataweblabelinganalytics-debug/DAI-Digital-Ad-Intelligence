"""Offline evaluation only. Reviewed-time exposure and category-specific IoU."""
import time,sys
from collections import Counter
import psutil
from .g61run import ROOT,G5,read,save,key,union,sha256_file,media,features,observations,detect,CONFIG
from .g5report import TYPES
from pathlib import Path


def reference():
    path=G5/'reference.json'
    if sha256_file(path).upper()!='83E1B3E5C706D97E907F2F7A50D88FFDC1FAEEB82A00767D37797FF18C04EE1A':
        raise ValueError('frozen reference changed')
    return read(path)


def overlap(a,b):
    return max(0,min(a['end'],b['end'])-max(a['start'],b['start']))


def evaluate(ref,pred,split='pooled',kind='any',threshold=.5,minimum=.5):
    known=[r for r in ref if r['split'] in ('development','holdout') and split in (r['split'],'pooled')
           and r['category']!='unknown']
    assert union(known)==sum(r['end']-r['start'] for r in known)
    def selected(r):
        return r['category'] in TYPES and kind in ('any','strict',r['category'])
    truth=[r for r in known if selected(r)]
    eligible=[]
    partial=0
    censored=0
    for b in pred:
        if not selected(b):
            continue
        exposure=sum(overlap(a,b) for a in known)
        if exposure and exposure<b['end']-b['start']:
            partial+=1
        if exposure>minimum*(b['end']-b['start']):
            eligible.append(b)
        elif exposure:
            censored+=1
    pairs=[]
    fragments=Counter()
    merged=Counter()
    for i,a in enumerate(truth):
        for j,b in enumerate(eligible):
            if kind=='strict' and a['category']!=b['category']:
                continue
            common=overlap(a,b)
            if common>=.25*min(a['end']-a['start'],b['end']-b['start']):
                fragments[i]+=1
                merged[j]+=1
            iou=common/(max(a['end'],b['end'])-min(a['start'],b['start']))
            if iou>=threshold:
                pairs.append((-iou,i,j))
    used=set()
    taken=set()
    matches=[]
    for neg,i,j in sorted(pairs):
        if i in used or j in taken:
            continue
        used.add(i)
        taken.add(j)
        a,b=truth[i],eligible[j]
        x,y=b['start']-a['start'],b['end']-a['end']
        matches.append(dict(id=b['id'],reference=a['start'],actual=a['category'],predicted=b['category'],
            start_error=x,end_error=y,duration_error=y-x,iou=-neg))
    missed=[a for i,a in enumerate(truth) if i not in used]
    wrong=[b for j,b in enumerate(eligible) if j not in taken]
    def masked(seq):
        return union([dict(start=max(a['start'],b['start']),end=min(a['end'],b['end']))
                      for a in known for b in seq if overlap(a,b)])
    n,m,t=len(truth),len(eligible),len(matches)
    errors={k:sum(abs(r[k]) for r in matches)/t if t else None for k in ('start_error','end_error','duration_error')}
    return dict(tp=t,fp=m-t,fn=n-t,precision=t/m if m else None,recall=t/n if n else None,
        f1=2*t/(m+n) if m+n else None,reviewed_ms=union(known),fp_per_hour=(m-t)*3600000/union(known) if known else None,
        queue_ms=masked(eligible),missed_ms=union(missed),wrong_ms=masked(wrong),partial=partial,censored=censored,
        fragments=sum(v>1 for v in fragments.values()),merges=sum(v>1 for v in merged.values()),mae_ms=errors,
        false=[r['id'] for r in wrong],missed=[r['start'] for r in missed],matches=matches)


def run():
    ref=reference()
    folder,info=media.prepare(Path('input_videos/AAJ_TAK_1HR.mp4'))
    f=features(folder,info)
    obs=observations(info)
    cat=read(Path('config/dai.json'))['catalog']
    old=read(G5/'3600040-timeline.json')
    assert info['source']==read(G5/'probe.json')['sha']
    results={}
    for mode in 'ABCDEFG':
        start=time.perf_counter()
        if mode=='A':
            rows=[dict(p,id=key(p),category='full' if p['track']=='main' else 'overlay') for p in old['placements']]
        else:
            rows,_=detect(f,info,mode,ocr=obs,catalog=cat if mode=='G' else None)
        wall=time.perf_counter()-start
        save(ROOT/f'pred-{mode}.json',rows)
        record=dict(seconds=wall if mode!='A' else None,peak=psutil.Process().memory_info().peak_wset,
                    candidates=len(rows),union_ms=union(rows),work_ms=sum(r['end']-r['start'] for r in rows))
        for split in ('development','holdout','pooled'):
            record[split]={}
            for kind in ('any','strict',*TYPES):
                record[split][kind]={}
                for cutoff in (.3,.5,.7):
                    record[split][kind][str(cutoff)]=evaluate(ref,rows,split,kind,cutoff)
            record[split]['sensitivity']=evaluate(ref,rows,split,minimum=0)
        results[mode]=record
        print(mode,len(rows),[(r['tp'],r['fp'],r['fn'],r['mae_ms']) for r in (record[s]['any']['0.5'] for s in ('development','holdout','pooled'))])
    save(ROOT/'experiments.json',results)
    primary=results['F']['pooled']['any']['0.5']
    rows=read(ROOT/'pred-F.json')
    save(ROOT/'false-positives.json',[r for r in rows if r['id'] in primary['false']])
    save(ROOT/'false-negatives.json',[r for r in ref if r['start'] in primary['missed']])
    save(ROOT/'baseline.json',results['A'])
    failures=[]
    for a in ref:
        if a['split']!='development' or a['category'] not in TYPES:
            continue
        times=[k for k in obs if a['start']<=k<a['end']]
        failures.append(dict(start=a['start'],category=a['category'],brand=a['brand'],ocr_samples=len(times),
            nonempty=sum(bool(obs[k]) for k in times),shots=sum(a['start']<=v[0]<a['end'] for v in old['shots']),
            internal_cuts=sum(a['start']<v['start']<a['end'] for v in old['main']),
            raw_catalog_hits=sum(overlap(a,p)>0 for p in old['placements']),
            stage='No placement from catalog matcher',recovered=a['start'] not in primary['missed']))
    save(ROOT/'causes.json',failures)


if __name__=='__main__':
    run()
