"""Bounded frame batches, normalized active region and PTS-aligned acoustic features."""
import numpy as np
from pathlib import Path
from scipy.fft import dct
from .g61media import key,sha256_file,save,read,STEP


def audio_features(folder,info,n):
    out=np.zeros((n,16),np.float32)
    if not info['audio']:
        return out
    pcm=np.memmap(folder/'pcm.bin','float32','r')
    offset=0
    # Use resampler PTS per run. Break runs on discontinuities above 1 ms.
    runs=[]
    for pts,size in info['audio']:
        t=pts-info['origin']
        if not runs or abs(runs[-1][0]+(offset-runs[-1][1])/8-t)>1:
            runs.append([t,offset,offset])
        offset+=size
        runs[-1][2]=offset
    window=np.hanning(200)
    for t,lo,hi in runs:
        first=max(0,int(np.ceil(t/STEP)))
        for i in range(first,min(n,int((t+(hi-lo)/8)//STEP)),256):
            a=lo+(i*STEP-t)*8
            count=min(n-i,(hi-a)//2000,256)
            if count<1:
                break
            x=pcm[a:a+count*2000].reshape(count,10,200)
            db=10*np.log10(1e-10+(x*x).mean(2))
            spectrum=np.abs(np.fft.rfft(x*window,axis=2))[:,:,1:]
            norm=spectrum/(spectrum.sum(2,keepdims=True)+1e-8)
            bands=np.add.reduceat(spectrum,[0,2,4,6,9,12,16,21,27,35,45,57,72,88],axis=2)
            cep=dct(np.log(bands+.001),norm='ortho',axis=2)[:,:,1:8].mean(1)
            out[i:i+count]=np.column_stack([np.ones(count),db.mean(1),db.min(1),db.std(1),
                (db<-48).mean(1),((x[:,:,1:]*x[:,:,:-1])<0).mean((1,2)),
                (norm@np.arange(1,101)*40).mean(1),np.abs(np.diff(norm,axis=1)).sum(2).mean(1),
                norm.max(2).mean(1),cep])
    return out


def active(images):
    light=images[:min(len(images),240):4].mean((0,3))
    y,x=np.where(light>15)
    if len(y) and np.ptp(x)>64 and np.ptp(y)>36:
        return int(y.min()),int(y.max()+1),int(x.min()),int(x.max()+1)
    return 0,72,0,128


def thumbnails(folder):
    return np.memmap(folder/'rgb.bin','uint8','r').reshape(-1,72,128,3)


def features(folder,info):
    version=key(info['cache'],sha256_file(Path(__file__)))
    target=folder/(version+'.npz')
    check=target.with_suffix('.check')
    try:
        valid=target.exists() and check.exists() and sha256_file(target)==read(check)
    except (OSError,ValueError):
        valid=False
    if valid:
        with np.load(target) as z:
            return {k:z[k] for k in z.files}
    images=thumbnails(folder)
    y,b,x,r=active(images)
    # Twelve equal cells along each axis, sampled at regular cell centres.
    iy=np.linspace(y,b-1,60).round().astype(int)
    ix=np.linspace(x,r-1,84).round().astype(int)
    ts=np.array(info['times'])
    n=(info['end']+STEP-1)//STEP
    result={'ms':ts,'audio':audio_features(folder,info,n)[ts//STEP]}
    blocks=[]
    for i in range(0,len(ts),128):
        # Release each RGB mapping after the batch instead of retaining resident pages for the entire film.
        batch=np.memmap(folder/'rgb.bin','uint8','r',offset=i*72*128*3,shape=(min(128,len(ts)-i),72,128,3))
        v=batch[:,iy[:,None],ix].astype('float32')
        del batch
        g=v.mean(3)
        sat=v.max(3)-v.min(3)
        edge=np.abs(np.diff(g,axis=2,prepend=g[:,:,:1]))
        def grid(a):
            return a.reshape(len(v),12,5,12,7,-1).mean((2,4))
        hist=np.array([np.bincount((f//32).astype('uint8').ravel(),minlength=8) for f in g])/5040
        blocks.append(dict(grid=grid(v),texture=grid(edge)[...,0],gray=g[:,::3,::3],
            hist=hist,bright=g.mean((1,2)),contrast=g.std((1,2)),saturation=sat.mean((1,2)),
            black=(g<18).mean((1,2)),density=(edge>36).mean((1,2))))
    for k in blocks[0]:
        result[k]=np.concatenate([d[k] for d in blocks]).astype('float32')
    grid=result['grid']
    gray=result.pop('gray')
    result['motion']=np.abs(np.diff(gray,axis=0,prepend=gray[:1])).mean((1,2))
    result['hash']=np.packbits(np.diff(grid.mean(3),axis=2).reshape(len(ts),-1)>0,axis=1)
    result['color']=np.abs(np.diff(result['hist'],axis=0,prepend=result['hist'][:1])).sum(1)
    tmp=target.with_suffix('.tmp.npz')
    np.savez(tmp,**result)
    tmp.replace(target)
    save(check,sha256_file(target))
    return result
