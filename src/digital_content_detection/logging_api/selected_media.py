"""Build bounded local attachments for the offline adapter test boundary."""
import base64
import io
import math
import wave

import av
import numpy as np
from PIL import Image

from . import media
from .bundle import checked
from .core import check, clock


def mask(shape, regions, inside):
    height,width=shape
    result=np.zeros(shape,dtype=bool)
    lower,upper=(math.ceil,math.floor) if inside else (math.floor,math.ceil)
    for x,y,w,h in regions:
        check(0<=x<x+w<=1 and 0<=y<y+h<=1,'INVALID_REGION')
        result[lower(y*height):upper((y+h)*height),lower(x*width):upper((x+w)*width)]=True
    return result


def aligned_pcm(path,lo,hi):
    # An input-only AAC seek can drop a partial packet and shift material
    # from the next spot into the tail. Decode preroll, then trim on output.
    seek=max(0,lo-1000)
    data=media.run(['ffmpeg','-v','error','-nostdin','-protocol_whitelist','file',
                    '-ss',str(seek/1000),'-i',str(path),'-ss',str((lo-seek)/1000),
                    '-t',str((hi-lo)/1000),'-map','0:a:0','-ac','1','-ar','16000','-f','s16le','pipe:1'])
    check(len(data)==(hi-lo)*32,'AUDIO_GAP')
    return data


def attachments(home,rec,scope):
    from .library import resolve
    path=resolve(home,rec['media_version'])
    lo,hi=scope['lo'],scope['hi']
    check(0<=lo<hi<=rec['_end'] and hi-lo<rec['_end'],'INVALID_SCOPE')
    pts,_=media.mapping(home,rec['media_version'])
    import bisect
    a,b=bisect.bisect_left(pts,lo),bisect.bisect_right(pts,hi)-1
    check(a<b,'NO_COMPLETE_FRAME')
    wanted={pts[i] for i in (a,(a+b-1)//2,b-1)}
    images=[]
    with av.open(str(path),options={'protocol_whitelist':'file'}) as clip:
        stream=clip.streams.video[0]
        zero=stream.start_time or 0
        clip.seek(zero+int(lo/1000/stream.time_base),stream=stream,backward=True)
        for frame in clip.decode(stream):
            t=media.frame_ms(str(float((frame.pts-zero)*frame.time_base)))
            if t>=hi or not wanted:
                break
            if t not in wanted:
                continue
            wanted.remove(t)
            pixels=frame.to_ndarray(format='rgb24')
            keep=np.ones(pixels.shape[:2],dtype=bool)
            if scope['regions']:
                keep=mask(keep.shape,scope['regions'],True)
            keep &= ~mask(keep.shape,scope['exclude'],False)
            check(keep.any(),'NO_ISOLATED_PIXELS')
            pixels[~keep]=0
            buf=io.BytesIO()
            Image.fromarray(pixels).save(buf,format='PNG')
            images.append((clock(t),base64.b64encode(buf.getvalue()).decode('ascii')))
    check(images and not wanted,'MISSING_FRAMES')
    audio=None
    if scope['audio'] and rec['has_audio']:
        # Exact presentation samples only. Decoder preroll never becomes an attachment.
        data=aligned_pcm(path,lo+rec.get('_audio_offset',0),hi+rec.get('_audio_offset',0))
        buf=io.BytesIO()
        with wave.open(buf,'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(data)
        audio=base64.b64encode(buf.getvalue()).decode('ascii')
    return images,audio
