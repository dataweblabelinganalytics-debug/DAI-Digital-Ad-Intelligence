"""Local extraction for approved recording-relative spans only."""
import json
import os
import subprocess
from pathlib import Path

import av
import numpy as np
from scipy.signal import resample_poly
from ..dai import g61, g61features
from ..dai.g5scan import sha256_file
from ..dai.store import key
from .core import uid

ROOT = Path(__file__).resolve().parents[3]
OCR = Path(g61.__file__).with_name('ocr.ps1')
from . import speech_cache
from .bundle import checked, exclusive

CFG = ROOT/'config/g61.json'


def settings():
    return dict(speech=os.getenv('DAI_LOCAL_ASR','1')=='1',
                model='large-v3',ocr=os.getenv('DAI_LOCAL_OCR','1')=='1')


def transcript_options(home,rec,lo,hi,options,*,ranges,progress=None):
    opts=dict(options,model='large-v3',recording=rec['id'],epoch=rec.get('clock_epoch','0'))
    if not rec['has_audio'] or not options['speech']:
        return dict(opts,asr='MISSING_AUDIO' if not rec['has_audio'] else 'DISABLED',words=[])
    try:
        # Only transcribe the union of explicitly selected intervals. A job can
        # contain disjoint marks; the space between them is not selected.
        selected=sorted(ranges)
        merged=[]
        for a,b in selected:
            if not lo<=a<b<=hi:
                raise ValueError('invalid selected speech range')
            if merged and a<=merged[-1][1]:
                merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
            else:
                merged.append((a,b))
        words=[]; missing=[]; states=[]; artifacts=[]; hits=[]
        for a,b in merged:
            from .library import resolve
            path=resolve(home,rec['media_version']) if rec.get('linked_media') else home/rec['media_version']/'preview.mp4'
            token=speech_cache.observer.set(progress)
            try:
                data=speech_cache.transcribe(path,home,rec,a,b)
            finally:speech_cache.observer.reset(token)
            hits.extend(data.get('hits',[]))
            words.extend(dict(w,lo=w['lo']+a-lo,hi=w['hi']+a-lo) for w in data['words'])
            missing.extend(data.get('missing_audio',[]))
            states.append(data['state'])
            if data.get('namespace'):
                artifacts.append(data['namespace'])
        state=('PARTIAL_AUDIO' if missing and words else 'MISSING_AUDIO' if missing else
               'TRANSCRIBED' if words else 'NO_WORDS' if 'NO_WORDS' in states else 'NO_SPEECH')
        return dict(opts,asr=state,words=words,hits=hits,artifact=artifacts[0] if artifacts else None,missing_audio=missing)
    except Exception as exc:
        from .selective import Cancelled
        from .bounded_asr import SpeechPressure
        if isinstance(exc,(Cancelled,SpeechPressure)):raise
        return dict(opts,asr='ASR_UNAVAILABLE_'+type(exc).__name__,words=[])


def read_ocr(folder):
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-File',str(OCR),str(folder)],
                   check=True,capture_output=True,timeout=600)
    result={}
    for img in sorted(folder.glob('*.jpg')):
        rows=json.loads(img.with_suffix('.jpg.json').read_text(encoding='utf-8-sig'))
        result[int(img.stem)]=[dict(text=r['text'],x=float(np.ravel(r['x'])[0])/768,
                                    y=float(np.ravel(r['y'])[0])/432) for r in rows]
    return result


def extract(path, folder, lo, hi, audio, options, origin=0):
    # PTS zero is the first displayed frame. The API supplies its aligned preview.
    span=hi-lo
    if not 0<=lo<hi:
        raise ValueError('invalid selection')
    times=[]
    warnings=[]
    target=0
    with av.open(str(path),options={'protocol_whitelist':'file'}) as movie, (folder/'rgb.bin').open('xb') as out:
        stream=movie.streams.video[0]
        container_start=movie.start_time or 0
        stream.thread_count=3
        if lo:
            movie.seek((lo+origin)*1000,backward=True)
        for f in movie.decode(stream):
            t=round(f.pts*f.time_base*1000)-origin-lo
            if t>=span:
                break
            if t<target:
                continue
            if options['ocr'] and len(times)%4==0:
                f.reformat(width=768,height=432,format='rgb24').to_image().save(folder/f'{t:012}.jpg',quality=88)
            out.write(f.reformat(width=128,height=72,format='rgb24').to_ndarray().tobytes())
            times.append(t)
            target=(t//250+1)*250
    if not times:
        raise ValueError('no frame inside selection')
    pcm=np.empty(0,dtype='float32')
    if audio:
        lo+=origin-round(container_start/1000) if origin else 0
        seek=max(0,lo-1000)
        args=['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file','-ss',str(seek/1000),
              '-i',str(path),'-ss',str((lo-seek)/1000),'-t',str(span/1000),'-map','0:a:0','-ac','1','-ar','16000','-f','f32le','pipe:1']
        pcm=np.frombuffer(subprocess.run(args,check=True,capture_output=True,timeout=1200).stdout,
                          dtype='<f4')[:span*16]
    samples=resample_poly(pcm,1,2).astype('float32') if len(pcm) else pcm
    samples.tofile(folder/'pcm.bin')
    words=[]
    ocr={}
    if options['ocr']:
        try:
            ocr=read_ocr(folder)
        except Exception as e:
            warnings.append('OCR_UNAVAILABLE_'+type(e).__name__)
    else:
        warnings.append('OCR_DISABLED')
    return dict(times=times,origin=0,end=span,audio=[[0,len(samples)]] if len(samples) else [],
                words=words,ocr=ocr,warnings=warnings,
                speech_source=None)


def visual_spans(path,cache,digest,lo,hi,audio,options,origin=0,progress=None):
    # Decode and OCR only uncovered spans. Reassemble the source clock before
    # running temporal detection, so cache boundaries cannot become cuts.
    root=cache/'spans'/key(digest,options['recording'],options['epoch'],options['ocr'],
                         audio,origin,av.__version__,sha256_file(OCR),'rgb128x72-pcm8k-v1')
    if root.resolve()!=root:
        raise ValueError('linked span directory')
    root.mkdir(parents=True,exist_ok=True)
    spans=[]
    with exclusive(root):
        # Prefer the first sealed copy in case a previous worker replayed a span.
        for f in sorted(root.glob('packet_*/span.json'),key=lambda p:p.stat().st_mtime_ns):
            try:
                row=json.loads(checked(f).read_text(encoding='utf8'))
                # Restore numeric PTS before canonical signing. JSON decodes object
                # keys as strings, whose sort order differs from integer timestamps.
                row['info']['ocr']={int(t):v for t,v in row['info']['ocr'].items()}
                if row.pop('seal')!=key(row) or row['hi']<=lo or row['lo']>=hi:
                    continue
                if any(a<=row['lo'] and row['hi']<=b for a,b,_,_ in spans):
                    continue
                if all(sha256_file(checked(f.parent/n))==v for n,v in row['digests'].items()):
                    spans.append((row['lo'],row['hi'],f.parent,row['info']))
            except (ValueError,OSError,KeyError):
                continue
        added=0
        for a,b in speech_cache.uncovered(lo,hi,[(x,y) for x,y,_,_ in spans]):
            for start in range(a,b,120000):
                end=min(start+120000,b)
                chunk=root/uid('packet')
                chunk.mkdir()
                info=extract(path,chunk,start,end,audio,options,origin)
                row=dict(lo=start,hi=end,info=info,digests={n:sha256_file(chunk/n) for n in ('rgb.bin','pcm.bin')})
                row['seal']=key(row)
                if not any('UNAVAILABLE' in w for w in info['warnings']):
                    (chunk/'span.json').write_text(json.dumps(row,ensure_ascii=False),encoding='utf8')
                spans.append((start,end,chunk,info))
                added+=end-start
                if progress:
                    progress(start,end,info['warnings'])
    return sorted(spans),added


def assemble(path,folder,cache,digest,lo,hi,audio,options,origin):
    spans,added=visual_spans(path,cache,digest,lo,hi,audio,options,origin)
    times=[];warnings=[];ocr={};runs=[]
    with (folder/'rgb.bin').open('xb') as rgb,(folder/'pcm.bin').open('xb') as pcm:
        cursor=lo
        for a,b,chunk,info in spans:
            if b<=cursor:
                continue
            offset=a-lo
            indices=[i for i,t in enumerate(info['times']) if cursor<=a+t<hi]
            if indices:
                times.extend(offset+info['times'][i] for i in indices)
                with (chunk/'rgb.bin').open('rb') as f:
                    stride=128*72*3
                    f.seek(indices[0]*stride)
                    rgb.write(f.read(len(indices)*stride))
            warnings.extend(info['warnings'])
            ocr.update({int(t)+offset:v for t,v in info['ocr'].items() if cursor<=a+int(t)<hi})
            if audio:
                with (chunk/'pcm.bin').open('rb') as f:
                    # Source clocks are milliseconds, 8 samples/ms at 4 bytes each.
                    f.seek(max(0,cursor-a)*32)
                    n=pcm.write(f.read((min(hi,b)-max(cursor,a))*32))
                    if n:
                        runs.append([max(cursor-lo,offset),n//4])
            cursor=b
    if not times:
        raise ValueError('no sampled frame in selection')
    return dict(times=times,origin=0,end=hi-lo,audio=runs,ocr=ocr,warnings=sorted(set(warnings)),new_coverage=added)


def analyze(path, cache, digest, lo, hi, audio, options, context, origin=0):
    # G6.1 uses pixels, audio features and OCR. Join speech after the immutable
    # detection cache so changing the ASR configuration never changes valid cuts.
    packet=detector(path,cache,digest,lo,hi,audio,options,origin)
    info=packet['info']
    info.update(words=options['words'],speech_source='large-v3' if options['words'] else None,
                transcription=options['asr'],model=options['model'],artifact=options.get('artifact'))
    if 'UNAVAILABLE' in options['asr'] or options['asr']=='DISABLED':
        info['warnings'].append('ASR_DISABLED' if options['asr']=='DISABLED' else options['asr'])
    if options.get('missing_audio'):
        info['warnings'].append(options['asr'])
        info['missing_audio']=options['missing_audio']
    return packet


def detector(path,cache,digest,lo,hi,audio,options,origin=0):
    options={k:options[k] for k in ('recording','epoch','ocr')}
    versions=[sha256_file(p) for p in (Path(__file__),Path(g61.__file__),
              Path(g61features.__file__),CFG,OCR)]
    signature=key(digest,lo,hi,audio,options,origin,versions,av.__version__)
    parent=cache/signature
    if parent.resolve()!=parent:
        raise ValueError('linked cache')
    parent.mkdir(exist_ok=True,parents=True)
    for seal in sorted(parent.glob('packet_*/seal.json')):
        folder=seal.parent
        if folder.resolve()!=folder:
            continue
        try:
            manifest=json.loads(seal.read_text())
            if manifest['key']!=signature or not all(sha256_file(folder/n)==manifest[n]
                   for n in ('result.json','rgb.bin','pcm.bin')):
                continue
            result=json.loads((folder/'result.json').read_text(encoding='utf8'))
            if any('UNAVAILABLE' in x for x in result['info']['warnings']):
                continue
            return unpack(result,folder,True)
        except (OSError,ValueError,KeyError,TypeError):
            continue
    folder=parent/uid('packet')
    folder.mkdir()
    info=assemble(path,folder,cache,digest,lo,hi,audio,options,origin)
    info.update(words=[])
    info.update(cache=signature,path='selected',source=digest)
    features=g61features.features(folder,info)
    hits,rejected=g61.detect(features,info,mode='F',cfg=json.loads(CFG.read_text()),ocr=info['ocr'])
    result=dict(info=info,hits=hits,rejected=rejected)
    (folder/'result.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf8')
    manifest={n:sha256_file(folder/n) for n in ('result.json','rgb.bin','pcm.bin')}
    (folder/'seal.json').write_text(json.dumps(dict(manifest,key=signature)))
    return unpack(result,folder,False)


def unpack(result,folder,hit):
    info=result['info']
    info['ocr']={int(k):v for k,v in info['ocr'].items()}
    return dict(result,images=g61features.thumbnails(folder),cache_hit=hit,
                pcm=np.memmap(folder/'pcm.bin',dtype='float32',mode='r') if info['audio'] else np.empty(0))
