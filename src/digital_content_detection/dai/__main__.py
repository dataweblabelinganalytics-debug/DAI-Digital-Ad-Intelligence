"""Local replay. No provider, dotenv, remote DB or downloader is initialized."""
import os
import sys


def guard(event,args):
    if event in ('socket.connect','socket.getaddrinfo','socket.sendto'):
        raise PermissionError('offline replay')


sys.addaudithook(guard)
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import psutil
import yaml
from ..media import discover_files,sha256_file,SUPPORTED_EXTENSIONS
from .detect import speech,detect
from .signals import scan
from .local import ensure_asr,fingerprints
from .provider import package,queue
from .store import Store,key,dump


def programme(meta,config,end):
    names=[]
    if meta.get('recording_start'):
        start=datetime.fromisoformat(meta['recording_start'])
        if start.tzinfo is None:
            raise ValueError('timezone required')
        for rule in config['schedules']:
            if rule['channel']!=meta.get('channel'):
                continue
            zone=ZoneInfo(rule['timezone'])
            a,b=[datetime.fromisoformat(rule[k]).replace(tzinfo=zone) for k in ('start','end')]
            if a.timestamp()<start.timestamp()+end/1000 and b.timestamp()>start.timestamp():
                names.append(rule)
    return dict(schedule=names,override=meta.get('programme'),observed_start=None,observed_end=None)


def process(path,root,settings,cfg,db,meta,base):
    started=time.perf_counter()
    digest=sha256_file(path)
    meta=dict(meta)
    if 'source_name' in meta:
        meta.setdefault('channel',meta['source_name'])
    meta.setdefault('recording_start',meta.get('recording_start_datetime'))
    meta={**cfg['channels'].get(digest,{}),**meta}
    source=key(digest,meta)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file,pipe',
        '-show_streams','-of','json',str(path)],timeout=120))
    stream=next(s for s in probe['streams'] if s['codec_type']=='video')
    step=cfg['step_ms']
    if type(step)!=int or step<=0:
        raise ValueError('invalid sample step')
    folder=base/digest/f'v3-{step}'
    hit=(folder/f'signals-v3-{step}.json').exists()
    with db.db:
        db.put('source',source,dict(path=str(path),sha256=digest,metadata=meta,streams=probe['streams']))
        db.put('job',source,dict(status='scanning'))
    d=scan(path,folder,step)
    end=d['end']
    warnings=[]
    if not d['levels']:
        warnings.append('no audio evidence')
    if stream.get('duration') and abs(round(float(stream['duration'])*1000)-end)>100:
        warnings.append('declared duration differs from decoded range')
    if stream.get('nb_frames') and int(stream['nb_frames'])!=d['frames']:
        warnings.append('frame count mismatch')
    if d['gaps']:
        warnings.append('PTS discontinuity or long frame')
    schedule=programme(meta,cfg,end)
    asr='cached local' if (folder/'local-transcript.json').exists() else ensure_asr(root,path,digest,folder,d,meta.get('language'))
    prior=None
    for stop in sorted({end,*[ms for ms in (120000,300000,600000) if ms<end]}):
        text=speech(root,settings,digest,stop,folder)
        result=detect(d,text,stop,cfg['catalog'],step)
        if stop==end:
            fingerprints(path,result['placements'],d['origin_ms'])
            with db.db:
                for row in result['placements']:
                    fp=row['fingerprint']
                    references=db.get('matches',fp) or {}
                    references[key(source,row['start'],row['track'])]=dict(source=source,start=row['start'],track=row['track'])
                    row['exact_match_count']=len(references)-1
                    db.put('matches',fp,references)
        tail=result['main'][-1]
        if stop==end:
            tail.update(decision='REVIEW',reason='EOF unresolved')
        job=key(source,stop,cfg,text,result)
        with db.db:
            db.put('programme',job,schedule)
            db.put('evidence',job,dict(folder=str(folder),speech=text,**result))
            for row in result['main']+result['placements']:
                db.put('proposal',key(job,row),dict(job=job,**row))
        if prior:
            db.piece(source,'main',prior,stop,'REVIEW' if stop==end else 'NEEDS_NEXT',[job])
        elif stop<end:
            db.piece(source,'main',tail['start'],stop,'NEEDS_NEXT',[job])
        prior=stop
        if stop==end:
            db.close_source(source)
        audit=dict(asr=asr,source=source,sha256=digest,metadata=meta,programme=schedule,job=job,
                   end_ms=stop,signals=str(folder),video_origin_ms=d['origin_ms'],ocr=d['ocr'],
                   frames=d['frames'] if stop==end else None,speech=text,warnings=warnings,
                   verified=db.rows(source),signal_cache_hit=hit,**result)
        audit['held_requests']=[]
        if stop==end:
            for row in result['main']+result['placements']:
                payload=package(audit,d,folder,row)
                request=queue(db,payload)
                if request not in audit['held_requests']:
                    audit['held_requests'].append(request)
        audit.update(elapsed_s=round(time.perf_counter()-started,3),
                     peak_process_bytes=getattr(psutil.Process().memory_info(),'peak_wset',None))
        out=base/f'{source}-{stop}.json'
        tmp=out.with_suffix('.tmp')
        tmp.write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf8')
        tmp.replace(out)
        print(out,len(result['main']),len(result['placements']),audit['elapsed_s'],audit['peak_process_bytes'])
    with db.db:
        db.put('job',source,dict(status='review',last_job=job,end=end))


def main():
    root=Path.cwd()
    settings=yaml.safe_load((root/'config/settings.yaml').read_text(encoding='utf8'))
    cfg=json.loads((root/'config/dai.json').read_text(encoding='utf8'))
    base=root/'work/dai'
    base.mkdir(parents=True,exist_ok=True)
    db=Store(base/'pilot-v1.sqlite3')
    manifest=root/settings['paths']['manifest']
    entries=json.loads(manifest.read_text(encoding='utf8'))['files'] if manifest.exists() else []
    files=[(root/e['path'],e.get('metadata',{})) for e in entries] or [
        (p,{}) for p in discover_files(root/settings['paths']['input']) if p.suffix.lower() in SUPPORTED_EXTENSIONS]
    failed=0
    for path,meta in files:
        try:
            process(path,root,settings,cfg,db,meta,base)
        except Exception as exc:
            failed+=1
            print(path.name,type(exc).__name__,str(exc)[:160])
            with db.db:
                db.put('failure',key(str(path)),dict(path=str(path),reason=type(exc).__name__))
    return int(bool(failed or not files))


if __name__=='__main__':
    sys.exit(main())
