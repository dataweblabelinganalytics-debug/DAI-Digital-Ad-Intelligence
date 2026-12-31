"""Ordered PTS sampling. All coordinates are relative to the first video PTS."""
import json
import math
from ..media import sha256_file
import shutil
import subprocess
from pathlib import Path

import av
import numpy as np

REGIONS = dict(main=(0,0,96,54), center=(20,10,76,43), left=(0,9,16,45),
               right=(80,9,96,45), top=(15,0,81,9), bottom=(0,45,96,54),
               corner=(80,0,96,9), upper_left=(0,0,15,9))


def scan(path, folder, step=1000):
    folder.mkdir(parents=True, exist_ok=True)
    index = folder/f'signals-v3-{step}.json'
    digest=sha256_file(path)
    checksum=index.with_suffix('.sha256')
    if index.exists() and checksum.exists() and checksum.read_text()==sha256_file(index):
        try:
            cached=json.loads(index.read_text())
            if (cached.get('ocr')!='degraded' and cached.get('sha256')==digest and cached['step']==step and cached['samples']
                    and all(sha256_file(folder/s['image'])==s['sha256'] for s in cached['samples'])):
                return cached
        except (ValueError,KeyError,OSError,TypeError):
            pass
    samples, changes, gaps, levels = [], [], [], []
    last = prev = origin = None
    count = next_sample = 0
    with av.open(str(path), options={'protocol_whitelist':'file,pipe'}) as media:
        video = media.streams.video[0]
        video.thread_type = 'AUTO'
        audio = media.streams.audio[:1]
        nominal = 1000 / float(video.average_rate or 25)
        for frame in media.decode(video):
            if frame.pts is None:
                raise ValueError('missing video PTS')
            absolute = frame.pts * frame.time_base
            if origin is None:
                origin = absolute
            t = round((absolute-origin)*1000)
            if last is not None and (t <= last or t-last > max(250, 3*nominal)):
                gaps.append([last,t])
            small = frame.reformat(width=96,height=54,format='gray').to_ndarray().astype('int16')
            if prev is not None:
                diff = np.abs(small-prev)
                score = round(float(diff.mean()),2)
                if score >= 18:
                    changes.append([t,score])
            if t >= next_sample:
                name = f'{t:09}.jpg'
                frame.reformat(width=768,height=432,format='rgb24').to_image().save(folder/name,quality=85)
                signature = {}
                for key,(x,y,r,b) in REGIONS.items():
                    part = small[y:b,x:r]
                    signature[key] = [int(s.mean()) for row in np.array_split(part,3) for s in np.array_split(row,6,axis=1)]
                samples.append(dict(ms=t,image=name,sha256=sha256_file(folder/name),regions=signature))
                next_sample = (t//step+1)*step
            prev,last = small,t
            count += 1
        if last is None:
            raise ValueError('empty decode')
        end = last + round(frame.duration*frame.time_base*1000 or nominal)
    if audio:
        with av.open(str(path),options={'protocol_whitelist':'file,pipe'}) as media:
            expected=None
            for f in media.decode(audio=0):
                if f.pts is None:
                    gaps.append(['audio','missing PTS'])
                    continue
                stamp=round((f.pts*f.time_base-origin)*1000)
                if expected is not None and abs(stamp-expected)>100:
                    gaps.append(['audio',expected,stamp])
                expected=stamp+round(1000*f.samples/f.sample_rate)
                a = f.to_ndarray()
                scale = np.iinfo(a.dtype).max if a.dtype.kind in 'iu' else 1
                rms = np.mean(np.square(a.astype('float32')/scale))**.5
                levels.append([round((f.pts*f.time_base-origin)*1000),round(20*math.log10(max(rms,1e-6)),1)])
    ocr = 'unavailable'
    if shutil.which('powershell.exe'):
        try:
            subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-File',str(Path(__file__).with_name('ocr.ps1')),
                            str(folder.resolve())],check=True,timeout=max(90,len(samples)*2))
            for sample in samples:
                sample['ocr']=json.loads((folder/(sample['image']+'.json')).read_text(encoding='utf-8-sig'))
            ocr='Windows profile (English on pilot)'
        except (OSError,ValueError,subprocess.SubprocessError):
            ocr='degraded'
    data=dict(sha256=digest,step=step,samples=samples,shots=changes,gaps=gaps,levels=levels,frames=count,
              origin_ms=round(origin*1000),end=end,ocr=ocr)
    tmp=index.with_suffix('.tmp')
    tmp.write_text(json.dumps(data))
    tmp.replace(index)
    checksum.write_text(sha256_file(index))
    return data
