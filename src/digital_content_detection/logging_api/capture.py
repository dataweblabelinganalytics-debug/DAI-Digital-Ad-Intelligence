"""Receive an explicitly authorized MPEG-TS relay on this PC only."""
import argparse
import json
from pathlib import Path
import socket
import subprocess
import time
from .bundle import folder, digest
from .core import uid
from .continuity import relay_epochs

LIMIT=1024**3


def convert(source,output):
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-protocol_whitelist','file',
                    '-f','mpegts','-i',str(source),'-map','0:v:0','-map','0:a:0?',
                    '-c:v','libx264','-threads','2','-preset','veryfast','-crf','22','-pix_fmt','yuv420p',
                    '-c:a','aac','-movflags','+faststart',str(output)],check=True,timeout=3600)


def capture(port,duration,authorized=False):
    if not authorized or not 1024<=port<=65535 or not 1<=duration<=3600:
        raise ValueError('Explicit authorization, port 1024–65535 and 1–3600 seconds required')
    root=folder('captures')
    root.mkdir(exist_ok=True)
    dest=root/uid('relay')
    dest.mkdir()
    events=[]
    raw=dest/'relay.ts'
    out=dest/'recording.mp4'
    size=0
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock,raw.open('xb') as f:
        sock.bind(('127.0.0.1',port))
        sock.settimeout(.2)
        started=last=time.monotonic()
        disconnected=False
        print('Listening on 127.0.0.1',port,flush=True)
        while time.monotonic()-started<duration:
            try:
                data,addr=sock.recvfrom(65535)
            except socket.timeout:
                if size and not disconnected and time.monotonic()-last>1:
                    disconnected=True
                    events.append(dict(event='GAP',seconds=round(last-started,3)))
                continue
            if addr[0]!='127.0.0.1' or not data or len(data)%188 or any(v!=71 for v in data[::188]):
                continue
            now=time.monotonic()
            if not size or disconnected:
                events.append(dict(event='RESUME' if size else 'START',seconds=round(now-started,3),offset=size))
                disconnected=False
            if size+len(data)>LIMIT:
                events.append(dict(event='BYTE_LIMIT',seconds=round(now-started,3),offset=size))
                break
            last=now
            f.write(data)
            size+=len(data)
    with (dest/'session.json').open('x') as f:
        json.dump(dict(events=events,bytes=size,port=port,seconds=duration),f,indent=2)
    if not size:
        raise ValueError('No local MPEG-TS packets received')
    epochs=relay_epochs(raw,events)
    for entry in epochs:
        target=out if len(epochs)==1 else dest/('recording-'+entry['epoch']+'.mp4')
        entry.update(session_id=dest.name,media=target.name)
        convert(dest/entry['path'],target)
        entry['media_sha256']=digest(target)
    with (dest/'epochs.json').open('x') as f:
        json.dump(epochs,f,indent=2)
    return out if len(epochs)==1 else [dest/e['media'] for e in epochs]


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--authorized',action='store_true',required=True)
    parser.add_argument('--port',type=int,required=True)
    parser.add_argument('--seconds',type=int,required=True)
    args=parser.parse_args()
    print(capture(args.port,args.seconds,args.authorized))
