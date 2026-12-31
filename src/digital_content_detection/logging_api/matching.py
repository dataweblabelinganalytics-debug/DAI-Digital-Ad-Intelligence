"""Independent visual, acoustic, transcript and visible-text comparisons."""
import hashlib
import re
import unicodedata
from difflib import SequenceMatcher

import numpy as np
from ..dai.language import render
from ..dai.store import key
from .core import clock

BOXES = {
    'LB':[(0,0,.18,1),(0,.82,1,.18)], 'BB':[(0,.82,1,.18)],
    'TB':[(0,0,1,.18)], 'RIB':[(0,0,1,.18)], 'SB':[(0,0,.2,1)],
    'VT':[(0,0,.2,1)], 'BUG':[(.75,0,.25,.25)]}


def normalized(text):
    return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())


def fingerprint(packet, start, end, track, placement, regions, offset):
    info=packet['info']
    stamps=np.array(info['times'])
    indices=np.flatnonzero((stamps>=start)&(stamps<end))
    # Region-only placements cannot borrow editorial speech or background fingerprint.
    main=track=='MAIN'
    boxes=[(0,0,1,1)] if main else [(r['x'],r['y'],r['w'],r['h']) for r in regions]
    if not boxes:
        boxes=BOXES.get(placement,[])
    frames=[]
    checks=[]
    samples=indices[np.linspace(0,len(indices)-1,min(len(indices),24)).astype(int)] if len(indices) else []
    for i in samples:
        chunks=[]
        digest=hashlib.sha256()
        for x,y,w,h in boxes:
            x0,y0=int(np.ceil(x*128)),int(np.ceil(y*72))
            x1,y1=int((x+w)*128),int((y+h)*72)
            # Avoid programme bleed at resampled edges of a bounded graphic.
            if not main and min(x1-x0,y1-y0)>4:
                x0,y0,x1,y1=x0+1,y0+1,x1-1,y1-1
            if x1<=x0 or y1<=y0:
                continue
            patch=packet['images'][i][y0:y1,x0:x1]
            digest.update(patch.tobytes())
            xx=np.linspace(x0,x1-1,12).astype(int)
            yy=np.linspace(y0,y1-1,8).astype(int)
            chunks.append(packet['images'][i][yy[:,None],xx].reshape(-1))
        if chunks:
            frames.append(np.concatenate(chunks))
            checks.append(digest.hexdigest())
    visible=[]
    for t,lines in info['ocr'].items():
        if start<=t<end:
            visible.extend(r['text'] for r in lines if any(x<=r['x']<x+w and y<=r['y']<y+h for x,y,w,h in boxes))
    words=[w for w in info['words'] if start<=w['lo'] and w['hi']<=end] if main or track=='AUDIO' else []
    text=' '.join(w['text'].strip() for w in words).strip()
    hindi=bool(re.search('[ऀ-ॿ]',text))
    english=bool(re.search('[a-zA-Z]',text))
    roman=render(text) if hindi else None
    evidence=dict(transcript=text or None,roman_hindi=roman['rendering'] if roman else None,
                  roman_needs_review=bool(roman and roman['review']),english=text if english and not hindi else None,
                  mixed=text if hindi and english else None,ocr_text=list(dict.fromkeys(visible)),
                  words=[dict(start_time=clock(offset+w['lo']),end_time=clock(offset+w['hi']),
                              text=w['text'],language=w['language']) for w in words])
    pcm=packet['pcm'][start*8:end*8] if main or track=='AUDIO' else []
    acoustic=[]
    if len(pcm)>=2000 and np.max(np.abs(pcm))>.001:
        for i in np.linspace(0,len(pcm)-2000,24).astype(int):
            window=pcm[i:i+2000]
            if np.mean(window**2)<1e-6:
                acoustic.extend([0.0]*40)
                continue
            spectrum=np.abs(np.fft.rfft(window*np.hanning(2000)))[1:].reshape(40,25).mean(1)
            acoustic.extend(np.round(np.log1p(spectrum),2).tolist())
    values=np.asarray(frames,dtype=np.uint8)
    signature=dict(version='local-2',placement=placement,track=track,length=end-start,
                   sample_ms=[int(stamps[i])-start for i in samples],frame_hashes=checks,
                   languages=sorted({w['language'] for w in words}),
                   region=key(boxes),visual=values.tobytes().hex(),audio=acoustic,
                   ocr=normalized(' '.join(evidence['ocr_text'])),speech=normalized(text),
                   roman=normalized(evidence['roman_hindi'] or ''),texture=float(values.std()) if values.size else 0)
    return signature,evidence


def similarity(a,b):
    if not a or not b:
        return None
    return round(SequenceMatcher(None,a,b,autojunk=False).ratio(),4)


def compare(a,b):
    if any(a[k]!=b[k] for k in ('placement','track','region')):
        return None
    left,right=[np.frombuffer(bytes.fromhex(x['visual']),np.uint8) for x in (a,b)]
    visual=audio=None
    hidden=set()
    if left.size and left.size==right.size and min(a['texture'],b['texture'])>6:
        n=len(a.get('frame_hashes',[]))
        if n and len(b.get('frame_hashes',[]))==n and a['track']=='MAIN' and left.size==n*96*3:
            # Compare visible main pixels even during an explicitly bounded overlay.
            keep=np.ones((n,8,12),dtype=bool)
            xx=np.linspace(0,127,12).astype(int)[None,:]/128
            yy=np.linspace(0,71,8).astype(int)[:,None]/72
            for i in range(n):
                for sig in (a,b):
                    for x,y,w,h in sig.get('masks',{}).get(str(i),[]):
                        keep[i] &= ~((xx>=x-1/128)&(xx<x+w+1/128)&(yy>=y-1/72)&(yy<y+h+1/72))
            obscured=set(np.flatnonzero(~keep.all(axis=(1,2))))
            if obscured and len(obscured)<=.30*n and keep.mean(axis=(1,2)).min()>=.5:
                hidden=obscured
                left=left.reshape(n,8,12,3)[keep]
                right=right.reshape(n,8,12,3)[keep]
        visual=round(1-float(np.abs(left.astype(float)-right).mean())/255,5)
    if a['audio'] and b['audio']:
        x,y=np.array(a['audio']),np.array(b['audio'])
        audio=round(float(x@y/max(1e-9,np.linalg.norm(x)*np.linalg.norm(y))),5)
    scores=dict(visual=visual,audio=audio,ocr=similarity(a['ocr'],b['ocr']),
                transcript=similarity(a['speech'],b['speech']),roman=similarity(a['roman'],b['roman']))
    if max(visual or 0,audio or 0,scores['transcript'] or 0,scores['ocr'] or 0)<.82:
        return None
    # Any changed numeric claim, negation, language or text requires fresh review.
    changed=any(a.get(k)!=b.get(k) for k in ('speech','ocr','language','languages'))
    hashes=a.get('frame_hashes',[])
    exact=bool(hashes and len(hashes)==len(b.get('frame_hashes',[])) and
               len(hidden)<=.30*len(hashes) and all(h==b['frame_hashes'][i]
               for i,h in enumerate(hashes) if i not in hidden))
    if a['version']!=b['version']:
        state='VERSION_REVIEW'
    elif abs(a['length']-b['length'])>250:
        state='DURATION_REVIEW'
    elif changed or ((a['audio'] or b['audio']) and (audio or 0)<.99):
        state='VARIANT_REVIEW'
    elif exact and (visual or 0)>=.994 and np.array_equal(left,right) and (
            (audio or 0)>=.99 or bool(a['ocr']) or (a['track']!='MAIN' and a['length']>=1000)):
        state='VERIFIED_REPEAT_CANDIDATE'
    else:
        state='SIMILAR_REVIEW'
    return dict(state=state,scores=scores,reason=state,masked_samples=len(hidden))


def lookup(db,signature):
    matches=[]
    for creative in db.rows('creative'):
        if creative['state']!='VERIFIED' or creative.get('simulation',True):
            continue
        source=db.find('review',creative['review_id'],False)
        if not source or source['state']!='RESOLVED' or source.get('action')=='REJECT' or source['simulation']:
            continue
        if not any(o and o['state']=='VERIFIED' and o.get('creative_id')==creative['id']
                   for o in (db.find('occurrence',i,False) for i in source['occurrence_ids'])):
            continue
        result=compare(signature,creative['_signature'])
        if result:
            matches.append((result,creative))
    strong={c['id']:c for r,c in matches if r['state']=='VERIFIED_REPEAT_CANDIDATE'}
    if len(strong)>1:
        return dict(state='COMPETING_MATCHES',reason='Ambiguous approved identities',candidates=len(strong),
                    methods=[r for r,c in matches if c['id'] in strong]),None
    if strong:
        result,creative=next((r,c) for r,c in matches if c['id'] in strong)
        return dict(result,creative_id=creative['id']),creative
    if matches:
        return max((r for r,c in matches),key=lambda r:max(x or 0 for x in r['scores'].values())),None
    return dict(state='UNKNOWN',reason='No comparable verified creative'),None
