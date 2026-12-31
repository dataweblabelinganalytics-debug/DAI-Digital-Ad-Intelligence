from .core import *
import subprocess
import bisect
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache

LIMIT=2147483648


def run(cmd):
    return subprocess.run(cmd,capture_output=True,check=True,timeout=1800).stdout


def probe(path):
    return json.loads(run(['ffprobe','-v','error','-protocol_whitelist','file','-format_whitelist','mov,matroska,webm',
      '-show_streams','-of','json',str(path)]))['streams']


def frame_ms(value):
    return int((Decimal(value)*1000).quantize(1,rounding=ROUND_HALF_UP))


def times(path,source_index=None):
    raw=run(['ffprobe','-v','error','-protocol_whitelist','file','-format_whitelist','mov,matroska,webm',
      '-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp,best_effort_timestamp_time,duration_time',
      '-of','json',str(path)])
    frames=json.loads(raw)['frames']
    if not frames:
        raise ValueError('empty')
    first=Decimal(frames[0]['best_effort_timestamp_time'])
    pts=[frame_ms(Decimal(f['best_effort_timestamp_time'])-first) for f in frames]
    if any(a>=b for a,b in zip(pts,pts[1:])):
        raise ValueError('ambiguous boundaries')
    tail=frame_ms(frames[-1].get('duration_time','0'))
    if tail<=0:
        raise ValueError('unknown tail')
    if source_index is not None:
        source_index['presentation_ticks']=[f['best_effort_timestamp'] for f in frames]
    return pts+[pts[-1]+tail],frame_ms(first)


def ref(version,i):
    return key(version,i)[:32]


@lru_cache(maxsize=6)
def mapping(home,version):
    a=json.loads((home/version/'map.json').read_text())
    return a,{ref(version,i):i for i in range(len(a))}


def boundary(home,rec,value,token=None,field='position'):
    try:
        t=parse(value)
    except Fault as exc:
        exc.field=field
        raise
    if token is not None:
        check(string(token),'INVALID_FRAME_REF',field)
        pts,refs=mapping(home,rec['media_version'])
        check(token in refs,'INVALID_FRAME_REF',field)
        t=pts[refs[token]]
        check(clock(t)==value,'FRAME_CLOCK_CONFLICT',field)
    check(t<=rec['_end'],'INVALID_INTERVAL',field)
    return t


def locate(home,rec,args):
    version=rec['media_version']
    pts,refs=mapping(home,version)
    check(len(args)==1)
    if 'ref' in args:
        i=refs.get(args['ref'],-1)
    elif 'at' in args:
        t=boundary(home,rec,args['at'],field='at')
        i=bisect.bisect_right(pts,t)-1
    else:
        number=args.get('frame_index','')
        check(number.isdecimal() and len(number)<12)
        i=int(number)
    check(0<=i<len(pts),'INVALID_FRAME_REF')
    token=ref(version,i)
    eof=i==len(pts)-1
    return dict(time=clock(pts[i]),frame_ref=token,previous_ref=ref(version,i-1) if i else None,
                next_ref=ref(version,i+1) if not eof else None,
                image_url=None if eof else f"{BASE}/recordings/{rec['id']}/images/{token}",_index=i)


def image(home,rec,token):
    item=locate(home,rec,{'ref':token})
    check(item['image_url'],'NO_FRAME_AT_EOF')
    import av,io
    from .library import resolve
    with av.open(str(resolve(home,rec['media_version'])),options={'protocol_whitelist':'file'}) as media:
        # Seek the browser preview to the preceding keyframe instead of decoding
        # the entire hour for every single-frame step. Verify the presentation index.
        stream=media.streams.video[0]
        pts,_=mapping(home,rec['media_version'])
        index=item['_index']
        target=pts[index]
        zero=stream.start_time or 0
        if target:
            media.seek(zero+int(target/1000/stream.time_base),stream=stream,backward=True)
        for frame in media.decode(stream):
            stamp=frame_ms(str(float((frame.pts-zero)*stream.time_base)))
            if stamp<target-1:
                continue
            if abs(stamp-target)<=1 and not any(abs(pts[j]-stamp)<=abs(target-stamp)
                                                 for j in (index-1,index+1) if 0<=j<len(pts)):
                buf=io.BytesIO()
                frame.to_image().save(buf,format='JPEG')
                return buf.getvalue()
            if stamp>target+1:
                break
    raise Fault(404,'FRAME_UNAVAILABLE')


def prepare(home,rec,source=None):
    folder=home/rec['media_version']
    path=source or folder/'original'
    streams=probe(path)
    video=next(s for s in streams if s['codec_type']=='video')
    if video['codec_name'] not in ('h264','hevc','mpeg4','vp9','vp8','av1') or video['width']*video['height']>10000000:
        raise ValueError('unsupported video')
    audio=next((s for s in streams if s['codec_type']=='audio'),None)
    source_index=dict(time_base=video['time_base'])
    pts,origin=times(path,source_index)
    preview=folder/'preview.mp4'
    # Normalize orientation, preserve VFR cadence and align audio to video PTS zero.
    args=['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file','-format_whitelist','mov,matroska,webm',
          '-copyts','-i',str(path),'-map','0:v:0','-map','0:a:0?','-vf',
          f'setpts=PTS-STARTPTS,scale=trunc(iw/2)*2:trunc(ih/2)*2','-fps_mode','passthrough','-c:v','libx264',
          '-threads','3','-preset','ultrafast','-crf','23','-pix_fmt','yuv420p','-g','50','-map_metadata','-1',
          '-af',f'asetpts=PTS-({origin}/1000)/TB,aresample=async=1:first_pts=0','-c:a','aac',
          '-movflags','+faststart','-y',str(preview)]
    run(args)
    proxy=next(s for s in probe(preview) if s['codec_type']=='video')
    mapped,zero=times(preview)
    if abs(zero)>1 or len(mapped)!=len(pts) or any(abs(a-b)>1 for a,b in zip(mapped[:-1],pts[:-1])):
        raise ValueError('proxy drift')
    (folder/'map.json').write_text(json.dumps(pts))
    (folder/'source_pts.json').write_text(json.dumps(source_index))
    intervals=[b-a for a,b in zip(pts,pts[1:])]
    typical=sorted(intervals)[len(intervals)//2]
    gaps=[dict(start_time=clock(a),end_time=clock(b)) for a,b in zip(pts,pts[1:]) if b-a>max(500,typical*5)]
    rec.update(state='READY',_origin=origin,_end=pts[-1],duration=clock(pts[-1]),width=proxy['width'],
               height=proxy['height'],has_audio=bool(audio),frame_lookup=True,possible_gaps=gaps,
               warnings=([] if audio else ['NO_AUDIO'])+(['CHECK_FRAME_GAPS'] if gaps else []),
               preview_url=f"{BASE}/recordings/{rec['id']}/preview",eof_ref=ref(rec['media_version'],len(pts)-1))
