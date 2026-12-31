"""Source-clock replay checks for local files and receiver reconnects."""
from .core import key


def reconcile(hits):
    """Only rejoin fragments carrying an explicit adapter continuation and matching evidence."""
    result=[]
    tails={}
    seen=set()
    for original in sorted(hits,key=lambda h:h['start']):
        hit=dict(original)
        lane=(hit.get('source_id'),hit.get('session_id'),hit.get('epoch',0),hit.get('run_id'),
              hit.get('track'),hit['placement'],key(hit.get('regions',[])),hit.get('event_id'))
        identity=key(lane,hit['start'],hit['end'],hit.get('evidence_hash'),hit.get('category'))
        if identity in seen:
            continue
        seen.add(identity)
        old=tails.get(lane)
        if (old and old.get('open_end') and hit.get('open_start') and not hit.get('hard_start')
                and not old.get('hard_end') and old['end']>=hit['start'] and old['end']<=hit['end']
                and old.get('evidence_hash') and old['evidence_hash']==hit.get('evidence_hash')
                and old.get('category')==hit.get('category') and not old.get('manual') and not hit.get('manual')):
            old.setdefault('parts',[dict(old)]).append(dict(hit))
            old.update(end=hit['end'],open_end=hit.get('open_end',False),hard_end=hit.get('hard_end',False),
                       reason=[*old.get('reason',[]),'Joined continuation with matching source evidence'])
        else:
            result.append(hit)
            tails[lane]=hit
    return result


def packet_clock(packet):
    """Read PES presentation timestamp and explicit discontinuity from one TS packet."""
    if len(packet)!=188 or packet[0]!=71:
        raise ValueError('bad MPEG-TS packet')
    pid=((packet[1]&31)<<8)|packet[2]
    flags=packet[3]
    reset=bool(flags&32 and packet[4] and packet[5]&128)
    pos=5+packet[4] if flags&32 else 4
    if not (flags&16 and packet[1]&64 and pos+14<=188 and packet[pos:pos+3]==b'\0\0\1'
            and packet[pos+7]&128):
        return pid,None,reset
    a,b,c,d,e=packet[pos+9:pos+14]
    return pid,((a>>1&7)<<30)|(b<<22)|((c>>1)<<15)|(d<<7)|(e>>1),reset


def relay_epochs(raw,events):
    """Keep raw bytes immutable. Split explicit resets and suppress proved reconnect replays."""
    import hashlib
    from collections import deque
    recent=deque(maxlen=6000)
    reconnects={e['offset'] for e in events if e['event']=='RESUME' and 'offset' in e}
    epochs=[]
    output=None
    offset=0
    recovered=False
    last={}
    written=0
    try:
        with raw.open('rb') as reader:
            while True:
                data=reader.read(188)
                if not data:
                    break
                pid,pts,reset=packet_clock(data)
                if offset in reconnects:
                    recovered=True
                if reset and output and written and last:
                    output.close()
                    output=None
                    last.clear()
                    recent.clear()
                    recovered=False
                if output is None:
                    path=raw.parent/('epoch-%04d.ts'%len(epochs))
                    output=path.open('xb')
                    epochs.append(dict(path=path.name,epoch=str(len(epochs)),replayed_packets=0))
                    written=0
                if recovered and pts is not None and pid in last and pts<last[pid]-90000 and (pid,pts,hashlib.sha256(data).digest()) not in recent:
                    # A backward clock with different evidence is a new airing.
                    if written:
                        output.close()
                        path=raw.parent/('epoch-%04d.ts'%len(epochs))
                        output=path.open('xb')
                        epochs.append(dict(path=path.name,epoch=str(len(epochs)),replayed_packets=0))
                        written=0
                        last.clear()
                        recent.clear()
                    recovered=False
                if pts is not None:
                    sig=(pid,pts,hashlib.sha256(data).digest())
                    if recovered and sig in recent:
                        # Compare a full packet sequence, including continuation packets, before skipping.
                        with raw.open('rb') as prior:
                            previous=last.get(('offset',sig))
                            if previous is not None:
                                prior.seek(previous)
                                reader.seek(offset)
                                skipped=0
                                while skipped<offset-previous:
                                    a,b=prior.read(188),reader.read(188)
                                    if not a or a!=b:
                                        break
                                    skipped+=188
                                if skipped>=376:
                                    offset+=skipped
                                    reader.seek(offset)
                                    epochs[-1]['replayed_packets']+=skipped//188
                                    continue
                                reader.seek(offset+188)
                    elif recovered and pid in last and pts>last[pid]:
                        recovered=False
                    if len(recent)==recent.maxlen:
                        last.pop(('offset',recent[0]),None)
                    recent.append(sig)
                    last[('offset',sig)]=offset
                    last[pid]=pts
                output.write(data)
                written+=188
                offset+=188
    finally:
        if output:
            output.close()
    return epochs
