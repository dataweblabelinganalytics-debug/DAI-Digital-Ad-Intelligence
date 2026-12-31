"""Single ordered decode, resumable per-shard Windows OCR and measured prefix checkpoints."""
from pathlib import Path
import json, time, os, sys, subprocess, hashlib, statistics
import psutil
import numpy as np
import av
from .signals import REGIONS
from ..media import sha256_file

ROOT=Path('work/dai/g5_1hr')
VIDEO=next((p for p in Path('input_videos').rglob('*') if p.stem.lower()=='aaj_tak_1hr'),None)
PREFIX=[120000,300000,600000,900000,1800000]


def save(path,data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8')
    tmp.replace(path)


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def manifest(folder,sha,start,end,ocr):
    files={}
    for ms in range(start,end,1000):
        image=folder/f'{ms:09}.jpg'
        files[image.name]=sha256_file(image)
        if ocr:
            side=image.with_suffix('.jpg.json')
            lines=read(side)
            if not isinstance(lines,list) or any(not isinstance(r,dict) or not {'x','y','text'}<=r.keys() for r in lines):
                raise ValueError('bad OCR')
            files[side.name]=sha256_file(side)
    return dict(source=sha,start=start,end=end,files=files)


def seal(folder,sha,start,end,ocr=False):
    data=manifest(folder,sha,start,end,ocr)
    save(folder/('ocr.done' if ocr else 'ready'),data)


def valid(folder,sha,start,end,ocr=False):
    try:
        old=read(folder/('ocr.done' if ocr else 'ready'))
        return old==manifest(folder,sha,start,end,ocr)
    except (OSError,ValueError):
        return False


def shards(sha,end):
    for lo in range(0,end,120000):
        yield ROOT/'frames'/f'{lo//120000:03}',sha,lo,min(end,lo+120000)


def scan():
    start=time.perf_counter()
    proc=psutil.Process()
    root=ROOT/'frames'
    root.mkdir(exist_ok=True,parents=True)
    sha=sha256_file(VIDEO)
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(VIDEO)]))
    save(ROOT/'probe.json',dict(sha=sha,**info))
    origin=round(float(info['streams'][0]['start_time'])*1000)
    end=round(float(info['streams'][0]['duration'])*1000)
    prev=None
    last={}
    shots,samples,levels,gaps,corrupt,marks=[],[],[],[],[],[]
    counts={'audio':0,'video':0}
    step=1000
    with av.open(str(VIDEO),options={'protocol_whitelist':'file,pipe'}) as media:
        media.streams.video[0].thread_count=3
        scaler=av.video.reformatter.VideoReformatter()
        for f in media.decode():
            kind='video' if isinstance(f,av.VideoFrame) else 'audio'
            if f.pts is None:
                gaps.append([kind,None])
                continue
            t=round(f.pts*f.time_base*1000)-origin
            if f.is_corrupt:
                corrupt.append([kind,t])
            if kind in last and abs(t-last[kind])>1:
                gaps.append([kind,last[kind],t])
            last[kind]=t+round((f.duration*f.time_base if kind=='video' else f.samples/f.sample_rate)*1000)
            counts[kind]+=1
            if kind=='audio':
                a=f.to_ndarray()
                levels.append([t,round(float(10*np.log10(max(1e-12,np.mean(a*a)))),1)])
                continue
            small=scaler.reformat(f,width=96,height=54,format='gray',threads=1).to_ndarray().astype('int16')
            if prev is not None:
                score=round(float(np.abs(small-prev).mean()),2)
                if score>=18:
                    shots.append([t,score])
            prev=small
            if t%step==0:
                shard=root/f'{t//120000:03}'
                shard.mkdir(exist_ok=True)
                name=shard/f'{t:09}.jpg'
                if t%120000==0:
                    reuse=valid(shard,sha,t,min(end,t+120000))
                if not reuse:
                    f.reformat(width=768,height=432,format='rgb24').to_image().save(name,quality=85)
                regions={}
                for k,(x,y,r,b) in REGIONS.items():
                    regions[k]=[int(s.mean()) for row in np.array_split(small[y:b,x:r],3) for s in np.array_split(row,6,axis=1)]
                samples.append(dict(ms=t,image=name.relative_to(ROOT).as_posix(),regions=regions))
            if (t+40)%120000==0:
                seal(shard,sha,t+40-120000,t+40)
            if t+40 in PREFIX or t+40==end:
                io=proc.io_counters()
                marks.append(dict(end=t+40,frames=counts['video'],seconds=time.perf_counter()-start,cpu=time.process_time(),
                                  peak=proc.memory_info().peak_wset,rss=proc.memory_info().rss,read=io.read_bytes,write=io.write_bytes))
                print(marks[-1],flush=True)
                save(ROOT/'decode-progress.json',marks)
    save(ROOT/'signals.json',dict(sha=sha,end=end,origin=origin,counts=counts,last=last,marks=marks,gaps=gaps,corrupt=corrupt,
                samples=samples,levels=levels,shots=shots))
    if end%120000:
        seal(shard,sha,end-end%120000,end)


def ocr():
    marks=[]
    end=round(1000*float(read(ROOT/'probe.json')['streams'][0]['duration']))
    sha=sha256_file(VIDEO)
    if read(ROOT/'probe.json')['sha']!=sha:
        raise ValueError('rescan changed source')
    for i,(shard,_,lo,hi) in enumerate(shards(sha,end)):
        if valid(shard,sha,lo,hi,True) and valid(shard,sha,lo,hi):
            marks.append(dict(shard=i,seconds=0,peak=0,cpu=0,reused=True))
            continue
        deadline=time.monotonic()+600
        while not valid(shard,sha,lo,hi):
            if time.monotonic()>deadline:
                raise TimeoutError('decode checkpoint unavailable')
            time.sleep(1)
        t=time.perf_counter()
        p=psutil.Popen(['powershell.exe','-NoProfile','-NonInteractive','-File',str(Path(__file__).with_name('ocr.ps1')),str(shard.resolve())])
        peak=cpu=0
        while p.poll() is None:
            if time.perf_counter()-t>600:
                p.kill()
                p.wait()
                raise TimeoutError('OCR shard timeout')
            try:
                peak=max(peak,p.memory_info().peak_wset)
                c=p.cpu_times()
                cpu=c.user+c.system
            except psutil.Error:
                pass
            time.sleep(.15)
        if p.returncode:
            raise RuntimeError('OCR failed')
        seal(shard,sha,lo,hi,True)
        marks.append(dict(shard=i,seconds=time.perf_counter()-t,peak=peak,cpu=cpu))
        save(ROOT/'ocr-recovery.json',marks)
        print(marks[-1],flush=True)


if __name__=='__main__':
    {'scan':scan,'ocr':ocr}[sys.argv[1]]()
