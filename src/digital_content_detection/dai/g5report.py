"""Read-only evaluation of frozen G5 evidence. No input to detector training."""
from collections import Counter
from .g5scan import ROOT, read, save, sha256_file
from .store import union

TYPES=('full','overlay','sponsor','promo')


def score(ref,pred,strict=True):
    pairs=[]
    for i,a in enumerate(ref):
        for j,b in enumerate(pred):
            if strict and a['category']!=b['category']:
                continue
            overlap=min(a['end'],b['end'])-max(a['start'],b['start'])
            iou=overlap/(max(a['end'],b['end'])-min(a['start'],b['start']))
            if iou>=.5:
                pairs.append((iou,i,j))
    matches=[]
    used=set()
    taken=set()
    for iou,i,j in sorted(pairs,reverse=True):
        if i in used or j in taken:
            continue
        used.add(i)
        taken.add(j)
        a,b=ref[i],pred[j]
        x,y=b['start']-a['start'],b['end']-a['end']
        matches.append(dict(at=a['start'],iou=iou,start_error=x,end_error=y,duration_error=y-x,
                            within_2s=max(abs(x),abs(y))<=2000,brand=a['brand']==b['brand'],
                            product=None if a['product']=='UNKNOWN' else a['product']==b['product'],
                            category=a['category']==b['category']))
    n,m,t=len(ref),len(pred),len(matches)
    missed=[a for i,a in enumerate(ref) if i not in used]
    fp=[b for j,b in enumerate(pred) if j not in taken]
    return dict(tp=t,fp=m-t,fn=n-t,precision=t/m if m else None,recall=t/n if n else None,
                f1=2*t/(n+m) if n+m else None,matches=matches,missed_ms=union(missed),
                missed_starts=[a['start'] for a in missed],incorrect_ms=union(fp),false=fp)


def run():
    f=ROOT/'reference.json'
    if sha256_file(f).upper()!='83E1B3E5C706D97E907F2F7A50D88FFDC1FAEEB82A00767D37797FF18C04EE1A':
        raise ValueError('reference changed')
    rows=read(f)
    fresh=read(ROOT/'progressive.json')
    cold=fresh[-1]
    t=read(ROOT/f"{cold['end']}-timeline.json")
    pred=[dict(p,category='full' if p['track']=='main' else 'overlay') for p in t['placements']]
    scores={}
    for split in ('development','holdout','pooled'):
        visible=[r for r in rows if r['split']!='crosses split' and r['category']!='unknown'
                 and split in (r['split'],'pooled')]
        p=[b for b in pred if sum(max(0,min(b['end'],a['end'])-max(b['start'],a['start'])) for a in visible)==b['end']-b['start']]
        truth=[a for a in visible if a['category'] in TYPES]
        scores[split]={k:score([a for a in truth if a['category']==k],[b for b in p if b['category']==k]) for k in TYPES}
        scores[split].update(strict=score(truth,p),time_only=score(truth,p,False),
                             commercial=score([a for a in truth if a['category']!='promo'],p))
    ads=[r for r in rows if r['category'] in TYPES[:3]]
    freq=Counter((r['brand'],r['product']) for r in ads if r['product']!='UNKNOWN')
    summary={}
    for cat in TYPES+('editorial','unknown'):
        sub=[r for r in rows if r['category']==cat]
        summary[cat]=[len(sub),union(sub)]
    breaks=[]
    for r in rows:
        if r['category']!='full':
            continue
        if not breaks or breaks[-1]['end']!=r['start']:
            breaks.append(dict(start=r['start'],count=0))
        breaks[-1].update(end=r['end'],count=breaks[-1]['count']+1)
    overlaps=[]
    for a in fresh[:-1]:
        stop=a['end']
        shorter=read(ROOT/f'{stop}-timeline.json')
        def cuts(data):
            return {r['start'] for r in data['main'] if r['start']<stop}
        overlaps.append(dict(stop=stop,extra=sorted(cuts(shorter)-cuts(t)),missing=sorted(cuts(t)-cuts(shorter)),
            shots_equal=shorter['shots']==[r for r in t['shots'] if r[0]<stop],
            placements_equal=shorter['placements']==[r for r in t['placements'] if r['end']<=stop]))
    samples=sorted((ROOT/'rate-250').glob('*.jpg.json'))
    selected=[s for s in samples if int(s.stem.split('.')[0])%2000==0 or
              any(0<=int(s.stem.split('.')[0])-x[0]<1000 for x in t['shots'])]
    costs={}
    for name,ip,op in [('GPT-5 mini',.25,2),('Gemini 2.5 Flash-Lite',.1,.4)]:
        usd=((cold['text_tokens']+500*cold['images'])*ip+cold['output_tokens']*op)/1e6
        costs[name]=dict(hour=usd,day=24*usd,text_only=usd-500*cold['images']*ip/1e6)
    result=dict(reference_summary=summary,ad_union=union(ads),brand_counts=Counter(r['brand'] for r in ads),
        product_counts=[dict(brand=k[0],product=k[1],count=v) for k,v in freq.items()],
        contiguous_full_runs=breaks,predictions=pred,scores=scores,prefix_comparison=overlaps,
        review=t['main']+pred,adaptive=dict(samples=len(selected),nonempty=sum(bool(read(s)) for s in selected)),
        hypothetical_usd=costs,actual_usd=0)
    save(ROOT/'qa.json',result)
    print(summary,union(ads),len(result['brand_counts']),len(freq),breaks,overlaps,result['adaptive'],costs)
    for k,v in scores.items():
        print(k,[(a,b['tp'],b['fp'],b['fn'],b['missed_ms']) for a,b in v.items()])


if __name__=='__main__':
    run()

def registers():
    q=read(ROOT/'qa.json')
    ref=read(ROOT/'reference.json')
    lines=['# G5 review registers','',
           'Independent AI-assisted sample only. Times in elapsed seconds. No human verification. Full recording proposals follow below.',
           '', '## Reference by occurrence and missed cases','',
           '| From | To | Type | Brand | Product | Placement | Broad class match | Evidence |',
           '|---:|---:|---|---|---|---|---|---|']
    missed=set(q['scores']['pooled']['strict']['missed_starts'])
    for a in ref:
        status='excluded' if a['category'] not in TYPES or a['split']=='crosses split' else 'miss' if a['start'] in missed else 'match'
        lines.append(f"|{a['start']/1000:g}|{a['end']/1000:g}|{a['category']}|{a['brand']}|{a['product']}|{a['placement']}|{status}|{a['evidence']}|")
    lines+=['','## Brand and product register','',
            'Counts include sponsorship and overlay observations. Recurrence of a label does not establish creative identity.',
            '', '| Brand | Events | Product labels and frequency |','|---|---:|---|']
    for brand,n in sorted(q['brand_counts'].items()):
        products=', '.join(f"{p['product']} ({p['count']})" for p in q['product_counts'] if p['brand']==brand)
        lines.append(f'|{brand}|{n}|{products or "UNKNOWN"}|')
    lines+=['','## Automated full timeline and pending review queue','',
            'Rows on other tracks can overlap the main track. Two candidate rows follow the primary timeline. All decisions need review.',
            '', '| From | To | Track | Trigger or candidate |','|---:|---:|---|---|']
    for a in q['review']:
        reason=', '.join(a.get('reasons',[])) or a.get('brand') or a.get('product') or 'start'
        lines.append(f"|{a['start']/1000:g}|{a['end']/1000:g}|{a['track']}|{reason}|")
    lines+=['','## Files','', 'Use final-* databases. Unprefixed databases and clips.sqlite3 are historical trials.','']
    for p in sorted(ROOT.iterdir()):
        if p.suffix in {'.json','.sqlite3','.xlsx'}:
            lines.append(f'- [{p.name}]({p.name})')
    (ROOT/'REGISTERS.md').write_text(chr(10).join(lines),encoding='utf8')


if __name__=='__main__':
    registers()
