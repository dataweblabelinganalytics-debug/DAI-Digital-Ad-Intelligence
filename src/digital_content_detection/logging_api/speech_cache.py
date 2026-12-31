"""Local-only, versioned transcription. Sealed audio spans use recording time in ms."""
from functools import lru_cache
from contextvars import ContextVar
cancel=ContextVar("speech_cancel",default=None)
observer=ContextVar("speech_progress",default=None)
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import time

import numpy as np

from .bundle import checked, digest, exclusive
from .core import key, uid, now

MODEL = Path(__file__).resolve().parents[3]/'work/models/large-v3'
WEIGHTS = '69f74147e3334731bc3a76048724833325d2ec74642fb52620eda87352e3d4f1'
FILES = ('model.bin','config.json','tokenizer.json','vocabulary.json','preprocessor_config.json')


def uncovered(lo, hi, intervals):
    cursor = lo
    for a,b in sorted(intervals):
        if a >= hi:
            break
        if a > cursor:
            yield cursor,a
        cursor=max(cursor,b)
    if cursor < hi:
        yield cursor,hi


@lru_cache(maxsize=2)
def model_files(stamps):
    hashes={name:digest(checked(MODEL/name)) for name in FILES}
    if hashes['model.bin']!=WEIGHTS:
        raise ValueError('large-v3 model checksum mismatch')
    return hashes


def config(language):
    stamps=tuple(((MODEL/f).stat().st_size,(MODEL/f).stat().st_mtime_ns) for f in FILES)
    lang=(language or 'auto').lower().split('-')[0]
    from faster_whisper.tokenizer import _LANGUAGE_CODES
    return dict(model='large-v3',files=model_files(stamps),runtime=version('faster-whisper'),
                ct2=version('ctranslate2'),device='cpu',compute_type='int8',language=lang if lang in _LANGUAGE_CODES else None,
                task='transcribe',word_timestamps=True,beam_size=1,condition_on_previous_text=False,
                vad_filter=True,audio_track='0:a:0',pcm='aligned-preview/mono-f32le-16000/v1',window_ms=120000)


@lru_cache(maxsize=1)
def load(model_hash):
    from faster_whisper import WhisperModel
    if model_hash!=WEIGHTS:
        raise ValueError('unexpected model')
    engine=WhisperModel(str(MODEL),device='cpu',compute_type='int8',cpu_threads=3,local_files_only=True)
    if not engine.model.is_multilingual or engine.model.n_mels!=128:
        raise ValueError('unexpected Whisper architecture')
    return engine


def decode(path,lo,hi,cfg,announce=lambda stage:None):
    began=time.monotonic()
    shift=cfg.get('offset',0)
    seek=max(0,lo+shift-1000)
    args=['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file','-ss',str(seek/1000),
          '-i',str(path),'-ss',str((lo+shift-seek)/1000),'-t',str((hi-lo)/1000),'-map',cfg['audio_track'],'-ac','1','-ar','16000','-f','f32le','pipe:1']
    pcm=np.frombuffer(subprocess.run(args,check=True,capture_output=True,timeout=300).stdout,dtype='<f4')[:(hi-lo)*16]
    result=dict(words=[],segments=[],state='NO_SPEECH',samples=len(pcm),loaded=False)
    if not len(pcm):
        return dict(result,state='MISSING_AUDIO')
    if np.max(np.abs(pcm))<.001:
        return result
    before=time.monotonic()
    cold=not load.cache_info().currsize
    if cold:announce('LOADING')
    engine=load(cfg['files']['model.bin'])
    ready=time.monotonic()
    announce('INFERENCE')
    segments,info=engine.transcribe(pcm,**{k:cfg[k] for k in
        ('task','language','beam_size','word_timestamps','vad_filter','condition_on_previous_text')})
    result.update(loaded=True,language=info.language,precision=engine.model.compute_type,
                  device=engine.model.device,mels=engine.model.n_mels)
    def stamp(t):
        return min(hi,max(lo,lo+round(t*1000)))
    for s in segments:
        result['segments'].append(dict(lo=stamp(s.start),hi=stamp(s.end),text=s.text,no_speech=s.no_speech_prob))
        for w in s.words or ():
            a,b=stamp(w.start),stamp(w.end)
            if b>a and w.word.strip():
                result['words'].append(dict(lo=a,hi=b,text=w.word,language=info.language,probability=w.probability))
    result['timings']=dict(cold=cold,extraction=before-began,initialization=ready-before,inference=time.monotonic()-ready)
    if result['words'] or result['segments']:
        result['state']='TRANSCRIBED'
    return result


def transcribe(path,home,rec,lo,hi,*,cfg=None,progress=None):
    if not rec['has_audio']:
        return dict(words=[],state='MISSING_AUDIO',misses=[],hits=[])
    progress=progress or observer.get()
    cfg=cfg or config(rec['language'])
    if rec.get('_audio_offset'):cfg=dict(cfg,offset=rec['_audio_offset'])
    ident=dict(recording=rec['id'],source=rec['source_id'],epoch=rec.get('clock_epoch','0'),
               fingerprint=rec['_sha'],media=rec['media_version'],configuration=cfg)
    namespace=key(ident)
    folder=home/'speech'/namespace
    if folder.resolve()!=folder or not 0<=lo<hi<=rec['_end']:
        raise ValueError('invalid speech scope')
    folder.mkdir(parents=True,exist_ok=True)
    rows=[]
    with exclusive(folder):
        # A migrated managed preview already used the recording's zero-based
        # clock. The source seek offset applies only to new direct-file decodes.
        # Keep sealed preview packets intact and require the exact old identity.
        sources=[(folder,ident)]
        if rec.get('_aligned_preview_cache') and rec.get('_audio_offset'):
            legacy=dict(ident,configuration={k:v for k,v in cfg.items() if k!='offset'})
            previous=home/'speech'/key(legacy)
            if previous.is_dir():
                sources.append((checked(previous),legacy))
        for file,expected in [(f,identity) for source,identity in sources
                              for f in sorted(source.glob('asr_*.json'))]:
            try:
                entry=json.loads(checked(file).read_text(encoding='utf8'))
                if entry.pop('seal')!=key(entry) or entry['identity']!=expected:
                    continue
                if entry.get('state')!='MISSING_AUDIO' and entry['lo']<hi and entry['hi']>lo:
                    rows.append(entry)
            except (ValueError,KeyError,OSError):
                continue
        hits=sorted((max(lo,x['lo']),min(hi,x['hi'])) for x in rows)
        if progress:
            for a,b in hits:progress(dict(lo=a,hi=b,state='CACHE'))
        misses=[]
        for a,b in uncovered(lo,hi,hits):
            bounded=cfg.get('files',{}).get('model.bin')==WEIGHTS
            # Existing 120-second seals are still valid. Smaller checkpoints use the same model and policy.
            window=min(12000,cfg['window_ms']) if bounded else cfg['window_ms']
            for start in range(a,b,window):
                end=min(start+window,b)
                t=time.monotonic()
                if bounded:
                    from . import bounded_asr
                    packet=bounded_asr.decode(path,start,end,cfg,cancel.get())
                else:packet=decode(path,start,end,cfg)
                packet.update(lo=start,hi=end,identity=ident,at=now(),elapsed_s=round(time.monotonic()-t,2))
                packet['seal']=key(packet)
                tmp=folder/(uid('asr')+'.partial')
                with tmp.open('x',encoding='utf8') as h:
                    json.dump(packet,h,ensure_ascii=False,allow_nan=False)
                tmp.rename(tmp.with_suffix('.json'))
                rows.append(packet)
                misses.append((start,end))
                if progress:
                    progress(packet)
    rows.sort(key=lambda r:r['lo'])
    words=[dict(w,lo=max(lo,w['lo'])-lo,hi=min(hi,w['hi'])-lo)
           for r in rows for w in r['words'] if lo<=w['lo']<w['hi']<=hi]
    gaps=[(max(lo,r['lo']),min(hi,r['hi'])) for r in rows if r.get('state')=='MISSING_AUDIO']
    status='TRANSCRIBED' if words else 'NO_WORDS' if any(r['segments'] for r in rows) else 'NO_SPEECH'
    if gaps:
        status='MISSING_AUDIO' if len(gaps)==len(rows) else 'PARTIAL_AUDIO'
    return dict(words=words,hits=hits,misses=misses,model=cfg['model'],namespace=namespace,
                missing_audio=gaps,state=status)
