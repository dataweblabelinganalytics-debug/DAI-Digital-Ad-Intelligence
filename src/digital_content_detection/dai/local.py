import hashlib
import json
from pathlib import Path
import subprocess

import av

from ..transcription.providers.faster_whisper import FasterWhisperProvider
from .store import key


def ensure_asr(root,path,digest,folder,d,language):
    """Preserve immutable Phase 2 results. Use only an already installed snapshot."""
    if not d['levels']:
        return 'no audio'
    for p in (root/'work').glob('*/transcription/*/transcript.json'):
        try:
            data=json.loads(p.read_text(encoding='utf8'))
            if (data.get('source_sha256')==digest and data.get('status') in ('completed','no_speech')
                    and data.get('model')=='large-v3' and data.get('detected_language')==language):
                return 'existing'
        except (OSError,ValueError,AttributeError):
            continue
    try:
        model=root/'work/models/large-v3'
        wav=folder/'speech.wav'
        subprocess.run(['ffmpeg','-v','error','-protocol_whitelist','file,pipe','-copyts','-i',str(path),
                        '-map','0:a:0','-af',f"asetpts=PTS-({d['origin_ms']}/1000)/TB,aresample=async=1:first_pts=0",
                        '-ar','16000','-ac','1','-y',str(wav)],check=True)
        config=dict(model='large-v3',model_path=str(model),local_files_only=True,language=language,beam_size=3)
        result=FasterWhisperProvider().transcribe(wav,config=config,env={})
        rows=[]
        for i,seg in enumerate(result.segments):
            row=seg.to_dict()
            row['segment_id']=f'L{i:06}'
            for j,w in enumerate(row['words']):
                w['word_id']=f'W{i:06}-{j}'
            rows.append(row)
        output=folder/'local-transcript.json'
        tmp=output.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(video_id=digest[:16],source_sha256=digest,segments=rows,
            video_duration_ms=d['end'],audio_timeline_mapping='first video PTS',provider='faster_whisper',
            status='completed' if rows else 'no_speech',actual_model=model.name)),encoding='utf8')
        tmp.replace(output)
        return 'local'
    except Exception as exc:
        return 'degraded '+type(exc).__name__


def fingerprints(path,rows,origin):
    """Exact encoded sequences are conservative repeat candidates across airings."""
    if not rows:
        return
    hashes=[{k:hashlib.sha256() for k in ('video','audio')} for _ in rows]
    with av.open(str(path),options={'protocol_whitelist':'file,pipe'}) as media:
        for packet in media.demux():
            if packet.pts is None or packet.stream.type not in ('audio','video'):
                continue
            t=round(packet.pts*packet.time_base*1000)-origin
            for row,h in zip(rows,hashes):
                if row['start']<=t<row['end']:
                    h[packet.stream.type].update(bytes(packet))
    for row,h in zip(rows,hashes):
        row['fingerprint']=key(row['end']-row['start'],h['video'].hexdigest(),h['audio'].hexdigest())
