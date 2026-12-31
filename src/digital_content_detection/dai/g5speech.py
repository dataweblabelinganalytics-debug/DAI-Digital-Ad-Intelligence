"""Distributed local speech probes, no uploads."""
from .g5scan import ROOT,VIDEO,time,save,read,subprocess,os,sys,Path,psutil
from .language import render
from faster_whisper import WhisperModel


def run():
    os.environ.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
    sys.addaudithook(lambda e,a:sys.exit(88) if e in ('socket.connect','socket.getaddrinfo','socket.sendto') else None)
    model=next(Path('work/models').glob('models--Systran--faster-whisper-small/snapshots/*/model.bin')).parent
    provider=WhisperModel(str(model),device='cpu',compute_type='int8',local_files_only=True,cpu_threads=2)
    out=ROOT/'asr.json'
    results=read(out) if out.exists() else []
    for start in [30,240,540,840,1740,2340,2940,3510]:
        if any(r['start']==start*1000 for r in results):
            continue
        t=time.perf_counter()
        wav=ROOT/f'{start}.wav'
        subprocess.run(['ffmpeg','-v','error','-ss',str(start+.12),'-i',str(VIDEO),'-t','12','-ac','1','-ar','16000','-y',str(wav)],check=True)
        segments,_=provider.transcribe(str(wav),language='hi',temperature=0.0,beam_size=1,
                    max_new_tokens=80,condition_on_previous_text=False,vad_filter=False)
        lines=[dict(start=start*1000+round(s.start*1000),end=start*1000+round(s.end*1000),**render(s.text)) for s in segments]
        results.append(dict(start=start*1000,lines=lines,seconds=time.perf_counter()-t,peak=psutil.Process().memory_info().peak_wset))
        save(out,results)
        print(start,len(lines),results[-1]['seconds'],flush=True)


if __name__=='__main__':
    run()
