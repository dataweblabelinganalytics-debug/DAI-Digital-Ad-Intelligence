"""Streaming, timestamped quarter-second thumbnails and acoustic observations."""
from pathlib import Path
import time
import av
import numpy as np
import psutil
from .store import key
from .g5scan import read,save,sha256_file

ROOT=Path('work/dai/g6_1')
STEP=250


def clock(frame,origin):
    if frame.pts is None:
        raise ValueError('missing PTS')
    return round(frame.pts*frame.time_base*1000)-origin


def extract(path,folder):
    with av.open(str(path),options={'protocol_whitelist':'file,pipe'}) as movie:
        video=movie.streams.video[0]
        video.thread_type='AUTO'
        scaler=av.video.reformatter.VideoReformatter()
        times=[]
        audio=[]
        origin=None
        target=0
        res=av.AudioResampler(format='flt',layout='mono',rate=8000)
        streams=[video,*movie.streams.audio[:1]]
        count=0
        with (folder/'rgb.bin').open('wb') as images,(folder/'pcm.bin').open('wb') as samples:
            def sound(a):
                for b in res.resample(a):
                    audio.append((round(b.pts*b.time_base*1000),b.samples))
                    samples.write(b.to_ndarray().tobytes())
            for f in movie.decode(*streams):
                if isinstance(f,av.AudioFrame):
                    sound(f)
                    continue
                if origin is None:
                    origin=clock(f,0)
                t=clock(f,origin)
                end=t+max(1,round(f.duration*f.time_base*1000 or 1000/float(video.average_rate or 25)))
                count+=1
                if t>=target:
                    thumb=scaler.reformat(f,width=128,height=72,format='rgb24',threads=1)
                    images.write(thumb.to_ndarray().tobytes())
                    times.append(t)
                    target=(t//STEP+1)*STEP
                    if len(times)%1200==0:
                        save(folder/'checkpoint.json',dict(frames=count,last=t))
                        print('decoded',t,flush=True)
            if audio:
                sound(None)
        if not times:
            raise ValueError('no video')
        return dict(origin=origin,end=end,times=times,frames=count,audio=audio)


def prepare(path):
    start=time.perf_counter()
    digest=sha256_file(path)
    version=key(digest,sha256_file(Path(__file__)),av.__version__,STEP)
    folder=ROOT/version[:20]
    folder.mkdir(parents=True,exist_ok=True)
    index=folder/'media.json'
    names=['rgb.bin','pcm.bin','pts.json']
    hit=False
    try:
        hashes=read(index)
        hit=all(hashes[n]==sha256_file(folder/n) for n in names)
    except (ValueError,OSError,KeyError,TypeError):
        pass
    if not hit:
        save(folder/'pts.json',extract(path,folder))
        save(index,{n:sha256_file(folder/n) for n in names})
    info=read(folder/'pts.json')
    info.update(source=digest,path=str(path),cache=version,hit=hit)
    if not hit:
        save(folder/'cold.json',dict(seconds=time.perf_counter()-start,cpu=time.process_time(),
            peak=psutil.Process().memory_info().peak_wset,source=digest,frames=info['frames']))
    return folder,info


if __name__=='__main__':
    import sys
    for name in sys.argv[1:]:
        folder,d=prepare(Path(name))
        print(folder,d['end'],d['frames'],len(d['times']),flush=True)
