"""Catalog-independent proposals. No annotation or recording name is an input."""
from pathlib import Path
import numpy as np
from scipy.ndimage import uniform_filter1d
from .store import key
from .g61media import read,sha256_file

CONFIG=Path('config/g61.json')


def peaks(strength,threshold,spacing):
    candidates=np.flatnonzero(strength>=threshold)
    busy=np.zeros(len(strength),bool)
    kept=[]
    for i in candidates[np.argsort(-strength[candidates],kind='stable')]:
        if not busy[i]:
            kept.append(int(i))
            busy[max(0,i-spacing+1):i+spacing]=True
    return sorted(kept)


def layout(g):
    smooth=uniform_filter1d(g,5,axis=0,origin=-2,mode='nearest')
    change=np.abs(smooth-np.roll(smooth,5,axis=0)).mean(3)
    change[:5]=0
    delta=np.abs(np.diff(g,axis=0,prepend=g[:1])).mean(3)
    def regions(q):
        return np.stack([q[:,:,:2],q[:,:,-2:],q[:,:2,:].transpose(0,2,1),
                         q[:,-2:,:].transpose(0,2,1)],axis=1).reshape(len(q),4,-1)
    return regions(change).mean(2),regions(delta),delta[:,2:9,3:9].mean((1,2))


def boundaries(f,cfg,visual,audio):
    m=f['motion']
    a=f['audio']
    cut=cfg['cut']
    spacing=round(cfg['separation']*4)
    if not audio:
        return peaks(m+f['color']*14,cut*3,spacing)
    quiet=(a[:,2]<cfg['quiet_db']) & (a[:,1]<-34) & (a[:,0]>0)
    if visual:
        deep=(a[:,2]<cfg['quiet_db']) & (a[:,0]>0)
        sustained=np.r_[False,deep[:-1]] | np.r_[deep[1:],False]
        quiet &= (sustained & (m<18)) | ((m<5) & (np.roll(m,-1)>90))
    score=np.zeros(len(a))
    for i in np.flatnonzero(quiet):
        if not visual:
            score[i]=a[i,4]+(-a[i,1]-35)/30
            continue
        for j in range(max(0,i+1),min(len(m),i+4)):
            if m[j]>=cut:
                score[j]=max(score[j],1+min(m[j]/75,1)+a[i,4]-.28*abs(j-i-1))
    return peaks(score,1.21 if visual else .6,spacing)


def status(score,cfg):
    if score>=cfg['strong']:
        return 'HIGH_CONFIDENCE'
    if score>=cfg['accept']:
        return 'PROBABLE_AD'
    return 'AMBIGUOUS' if score>=3 else 'PROBABLE_EDITORIAL' if score else 'INSUFFICIENT_EVIDENCE'


def classify(secs,saturation,variation,density,framed):
    if framed:
        return 'sponsor'
    if secs<10 and saturation>75:
        return 'promo'
    if secs<9 and variation<12:
        return 'sponsor'
    if density>.11 and saturation>65:
        return 'sponsor'
    return 'full'


def detect(f,info,mode='F',cfg=None,ocr=None,catalog=None):
    cfg=cfg or read(CONFIG)
    visual=mode!='C'
    audio=mode!='B' and bool(f['audio'][:,0].any())
    context=mode in 'EFG'
    ocr=ocr if mode in 'FG' and ocr else {}
    times=np.r_[f['ms'],info['end']]
    n=len(times)-1
    if n==0 or (not audio and not visual):
        return [],[]
    cuts=boundaries(f,cfg,visual,audio)
    change,delta,center=layout(f['grid']) if visual else (None,None,None)
    m=f['motion']
    a=f['audio']
    def signal(i,j):
        chunk=a[i:j]
        return chunk[chunk[:,0]>0]
    borders=set([0,n,*cuts])
    framed=set()
    if context and visual:
        # Strong edge changes delimit bumpers. A persistent outer frame may contain a run of cards.
        edge=np.minimum(change[:,3],change[:,:2].max(1))
        for j in peaks(m*((edge>62)|((m>40)&(edge>25)&(f['saturation']>95))),40,8):
            if not any(abs(j-k)<8 for k in borders):
                borders.add(j)
        # Saturated, low-density bumper onset following a cut.
        for j in peaks(m,52,10):
            section=slice(j,min(n,j+14))
            if f['saturation'][section].mean()>84 and f['density'][section].mean()<.114 and not any(abs(j-k)<9 for k in borders):
                borders.add(j)
        static=np.maximum(delta[:,:,0:].mean(2)[:,2],delta.mean(2)[:,3])
        for j in peaks(m,45,10):
            if j>=6 and j+6<n and center[j]>1 and f['grid'][j,-1].std(0).mean()<13 and f['saturation'][j]>50 and np.median(static[j-6:j+6])<2 and change[j,3]<9 and change[j,0]<34:
                if not any(abs(j-k)<8 for k in borders):
                    borders.add(j)
                framed.add(j)
    rows=[]
    rejected=[]
    model=key(cfg,mode,sha256_file(Path(__file__)))[:16]

    def emit(i,j,category,placement,score,reasons):
        start,end=int(times[i]),int(times[j])
        if end<=start:
            return
        identity=key(info['source'],start,end,placement)
        accepted=score>=cfg['accept']
        obs=[dict(ms=k,text=ocr[k]) for k in range((start+999)//1000*1000,end,1000) if ocr.get(k)]
        sound=signal(i,j)
        r=dict(id=identity,occurrence_id=identity,recording_id=info['source'],source=info['path'],
            start=start,end=end,duration_ms=end-start,category=category,placement=placement,
            score=round(float(score),2),confidence=status(score,cfg),model=model,reason=reasons,
            rejection=None if accepted else 'below threshold',review='NEEDS_REVIEW' if accepted else 'REJECTED',
            content_type='Advertisement Candidate' if accepted else 'Unclassified',
            brand='UNKNOWN',product='UNKNOWN',creative_id=None,product_id=None,ocr=obs,
            visual=dict(density=round(float(f['density'][i:j].mean()),4),motion=round(float(m[i:j].mean()),2),
                        saturation=round(float(f['saturation'][i:j].mean()),2)) if visual else None,
            audio=dict(start=start,end=end,db=round(float(sound[:,1].mean()),2),flux=round(float(sound[:,7].mean()),3)) if audio and len(sound) else None,
            temporal=dict(cuts=int((m[i:j]>cfg['cut']).sum()) if visual else None,
                          boundaries=[int(times[k]) for k in cuts if i<=k<=j]))
        (rows if accepted else rejected).append(r)

    spans=sorted(borders)
    parts=[]
    for i,j in zip(spans,spans[1:]):
        secs=(times[j]-times[i])/1000
        density=f['density'][i:j].mean()
        variation=m[i+1:j].mean() if j>i+1 else 0
        sat=f['saturation'][i:j].mean()
        frame=i in framed or j in framed
        cat=classify(secs,sat,variation,density,frame) if visual else 'full'
        cues={}
        if visual:
            if density<cfg['max_density']:
                cues['sparse graphics']=2
            if variation>7 or f['contrast'][i:j].mean()>62:
                cues['composition']=1
            if frame:
                cues['persistent frame']=2
            if i and j<n and m[i]>=cfg['cut'] and m[j]>=cfg['cut']:
                cues['paired changes']=1
        if visual and not audio and j-i>=6 and density<cfg['max_density'] and variation>6:
            if (change[i].max()>40 and j<n and change[j].max()>40) or f['black'][i:j].max()>.65:
                cues['visual bookends']=2
        sound=signal(i,j)
        if audio and len(sound):
            if len(sound)>=.8*(j-i) and sound[:,7].mean()<.627 and sound[:,3].mean()<5.5:
                cues['stable spectrum']=2
            if i in cuts and j in cuts:
                cues['paired acoustic transitions']=2
            elif i in cuts or j in cuts:
                cues['acoustic transition']=1
            if not visual and sound[:,1].mean()>-38:
                cues['sustained energy']=1
        if visual and density>=cfg['max_density'] and not frame:
            cues['dense editorial graphics']=-4
        if visual and audio and context and density>=cfg['max_density'] and sat>68 and secs<cfg['context'] and variation<9:
            cues['graphic card sequence']=3
        if context and secs>2*cfg['context'] and density>.10 and not frame:
            cues['long mixed content']=-6
        if secs<1:
            cues.clear()
        parts.append((i,j,cat,cues))
    core=[sum(p[3].values())>=cfg['accept'] for p in parts]
    for idx,(i,j,cat,cues) in enumerate(parts):
        if context and 'long mixed content' not in cues and 3<=sum(cues.values())<cfg['accept'] and any(core[max(0,idx-2):idx]+core[idx+1:idx+3]):
            cues['break context']=2
        if ocr and any(ocr.get(k) for k in range((int(times[i])+999)//1000*1000,int(times[j]),1000)):
            cues['text observed']=.25
        emit(i,j,cat,'main',sum(cues.values()),list(cues))
    if visual:
        panels(f,cfg,change,delta,center,emit)
        # Avoid two interpretations of the same framed layout. Preserve the editorial lane.
        overlays=[r for r in rows if r['category']=='overlay']
        for main in list(rows):
            if main['placement']!='main':
                continue
            if any(abs(main['start']-o['start'])<750 and abs(main['end']-o['end'])<750 for o in overlays):
                rows.remove(main)
                main.update(rejection='same extent as paired panels',review='REJECTED',content_type='Unclassified')
                rejected.append(main)
    if mode=='G' and catalog and ocr:
        from .detect import placements
        for label in placements([dict(ms=k,ocr=v) for k,v in sorted(ocr.items())],info['end'],catalog,1000):
            for row in rows:
                if row['start']<label['end'] and label['start']<row['end']:
                    row.setdefault('catalog_hints',[]).append(label)
    return sorted(rows,key=lambda r:(r['start'],r['placement'])),rejected


def panels(f,cfg,change,delta,center,emit):
    strength=np.minimum(change[:,:2].max(1),change[:,3])
    borders=peaks(strength,cfg['panel_change'],10)
    borders=[j for j in borders if change[j,:2].max()>cfg['panel_change'] and
             f['motion'][max(0,j-2):j+3].max()>20]
    # Independent strips need stationary graphics and a separately changing center.
    for k,side_name in enumerate(('left','right','top','bottom')):
        single=peaks(change[:,k],55,10)
        for i,j in zip(single,single[1:]):
            if j-i<12 or max(strength[i],strength[j])>=cfg['panel_change']:
                continue
            moving=center[i+3:j-2].mean()
            if moving>7 and np.quantile(delta[i+3:j-2,k],.8)<.5 and f['density'][i:j].mean()>.12:
                emit(i,j,'overlay',side_name,5,['stationary strip','moving center','isolated edge changes'])
    for i,j in zip(borders,borders[1:]):
        if j-i<10:
            continue
        stable=np.quantile(delta[i+3:j-2],.72,axis=(0,2))
        both=np.minimum(change[i],change[j])
        sides=[k for k in range(4) if both[k]>cfg['panel_change']*.75 and stable[k]<cfg['panel_static']]
        if not sides:
            continue
        side=min(sides,key=lambda k:stable[k])
        corner=any(k<2 for k in sides) and any(k>=2 for k in sides)
        inside=center[i+3:j-2].mean()
        cues=['paired perimeter changes']
        score=1
        if not corner and stable[side]<.4 and both[side]>50 and inside>6:
            score+=2
            cues.append('stationary strip with moving picture')
        if corner and 3 in sides and f['density'][i:j].mean()>.115:
            score+=2
            cues.append('adjacent panels')
        if stable[side]<.9:
            score+=1
            cues.append('fixed edge')
        if inside>2 and inside>3*stable[side]:
            score+=1
            cues.append('independent center')
        if max(both)>45 and f['density'][i:j].mean()>.12:
            score+=1
            cues.append('graphic change')
        emit(i,j,'overlay','L-band' if corner else ['left','right','top','bottom'][side],score,cues)
