"""Recording intake. Never import an inference engine from this module."""
import os
import threading
import time
from collections import Counter
from datetime import datetime
from typing import Protocol
from . import media,bundle
from .core import Storage,check,uid,key,now,clock,Path,json,re,Fault

ROOT=Path(__file__).resolve().parents[3]/'input_videos'
STORE='local-v1'

class ObjectStore(Protocol):
    def entries(self): ...
    def revision(self,name): ...
    def probe(self,name): ...
    def read(self,name,offset,count,revision): ...

class Folder:
    def __init__(self,root):
        self.root=Path(root).absolute()
        if self.root.resolve()!=self.root or self.root.is_junction():
            raise ValueError('Linked root')
    def path(self,name):
        p=self.root/name
        if not p.is_relative_to(self.root) or p.resolve()!=p or '..' in p.parts or Path(name).is_absolute():
            raise ValueError('Outside library')
        return bundle.checked(p)
    def entries(self):
        def fail(err):raise err
        for base,dirs,files in os.walk(self.root,onerror=fail):
            dirs[:]=[d for d in dirs if not d.startswith('.') and not (Path(base)/d).is_junction()
                     and not (Path(base)/d).is_symlink() and (Path(base)/d).resolve()==Path(base)/d]
            for f in sorted(files):
                p=Path(base)/f
                if not f.startswith(('.','~')) and p.suffix.lower() in ('.mp4','.mkv') and not re.search(r'\.(tmp|part|partial|crdownload)\.',f,re.I):
                    yield p.relative_to(self.root).as_posix()
    def revision(self,name):
        stat=self.path(name).stat()
        return f'{stat.st_size}-{stat.st_mtime_ns}-{stat.st_ino}-{stat.st_ctime_ns}'
    def probe(self,name):
        return media.probe(self.path(name))
    def read(self,name,offset,count,revision):
        check(offset>=0 and 0<count<=8388608 and self.revision(name)==revision,'STALE_ASSET')
        with self.path(name).open('rb') as f:
            f.seek(offset)
            data=f.read(count)
        check(self.revision(name)==revision,'STALE_ASSET')
        return data

def resolve(home,version,original=False):
    folder=home/version
    loc=folder/'locator.json'
    if loc.exists():
        info=json.loads(bundle.checked(loc).read_text(encoding='utf8'))
        try:
            store=Folder(info['root'])
            check(store.revision(info['key'])==info['stamp'],'MEDIA_CHANGED',status=409)
            if info['direct'] or original:
                return store.path(info['key'])
        except (ValueError,OSError):
            raise Fault(409,'MEDIA_OFFLINE')
    return bundle.checked(folder/'preview.mp4')

def locate(home,version,store,name,stamp,direct):
    folder=home/version
    tmp=folder/uid('locator')
    tmp.write_text(json.dumps(dict(root=str(store.root),key=name,stamp=stamp,direct=direct)),encoding='utf8')
    tmp.replace(folder/'locator.json')

def index(path,folder,rec):
    """Demux presentation timestamps, without decoding H.264 or extracting audio."""
    import av
    with av.open(str(path),options={'protocol_whitelist':'file','format_whitelist':'mov,matroska,webm'}) as c:
        v=c.streams.video[0]
        if v.width*v.height>10000000 or v.name not in ('h264','hevc','mpeg4','vp9','vp8','av1'):
            raise ValueError('Unsupported codec or dimensions')
        direct=(path.suffix.lower()=='.mp4' and v.name=='h264' and (v.start_time or 0)>=0
                and all(s.name=='aac' for s in c.streams.audio))
        if direct:
            times=sorted((p.pts,p.duration) for p in c.demux(v) if p.pts is not None)
            if not times or times[0][0]!=(v.start_time or 0) or times[-1][1]<=0 or (v.frames and v.frames!=len(times)):
                raise ValueError('Invalid frame timing')
            ticks=[t for t,_ in times]
            pts=[media.frame_ms(str(float(v.time_base*(t-times[0][0])))) for t in ticks+[ticks[-1]+times[-1][1]]]
            if any(b<=a for a,b in zip(pts,pts[1:])):
                raise ValueError('Non-monotone clock')
            (folder/'map.json').write_text(json.dumps(pts))
            (folder/'source_pts.json').write_text(json.dumps(dict(time_base=str(v.time_base),presentation_ticks=ticks)))
            rec.update(_origin=round(1000*v.time_base*times[0][0]),_audio_offset=round(1000*v.time_base*times[0][0]) - round((c.start_time or 0)/1000),_end=pts[-1],duration=clock(pts[-1]),width=v.width,height=v.height,
                       has_audio=bool(c.streams.audio),frame_lookup=True,possible_gaps=[
                       dict(start_time=clock(a),end_time=clock(b)) for a,b in zip(pts,pts[1:]) if b-a>500],
                       eof_ref=media.ref(rec['media_version'],len(ticks)),
                       preview_url='/api/v1/recordings/'+rec['id']+'/preview',state='READY')
        rec['frame_rate']=str(v.average_rate or 'unknown')
        rec['streams']=[s.type for s in c.streams]
    if not direct:
        rec.update(state='PREVIEW_REQUIRED',_end=round(float(media.probe(path)[0].get('duration') or 0)*1000),frame_lookup=False)
        rec.update(duration=clock(rec['_end']) if rec['_end'] else None)
    return direct

def infer(db,name):
    parent=Path(name).parent.as_posix()
    rule=db.db.execute('SELECT payload FROM folder_rule WHERE ws=? AND storage=? AND folder=?',(db.ws,STORE,parent)).fetchone()
    token=lambda s:re.sub(r'[\W_]+',' ',s.casefold()).strip()
    label=' '+token(Path(name).stem)+' '
    sources=[s for s in db.rows('source') if s['id']!='src_unassigned' and
             (token(parent.split('/')[-1])==token(s['name']) or label.startswith(' '+token(s['name'])+' '))]
    guess=json.loads(rule[0]) if rule else {}
    if not rule and len(sources)==1:
        s=sources[0]
        guess=dict(source_id=s['id'],language=s['language'],timezone=s['timezone'])
    m=re.search(r'(?<!\d)(\d{8})[_ -](\d\d)-(\d\d)(?!\d)',name)
    if m:
        try:
            when=datetime.strptime(m[1]+m[2],'%d%m%Y%H')
            guess.update(programme_date=when.date().isoformat(),broadcast_time=when.strftime('%H:%M:%S'))
        except ValueError:pass
    return guess,bool(rule)

def status(db):
    row=db.db.execute('select payload from library_scan where ws=? and storage=?',(db.ws,STORE)).fetchone()
    return json.loads(row[0]) if row else dict(state='Not scanned')

def scan(home,root=ROOT,stable=2):
    lock=home/'library-lock'
    lock.mkdir(exist_ok=True)
    with bundle.exclusive(lock):
        db=Storage(home/'demo.sqlite3')
        try:
            return _scan(home,Folder(root),db,stable)
        finally:
            db.db.close()

def _scan(home,store,db,stable):
    c=db.db
    ws=db.ws
    report=dict(state='Scanning',started=now(),last_success=status(db).get('last_success'),files=[],counts={})
    def save():
        c.execute('INSERT INTO library_scan VALUES(?,?,?) ON CONFLICT(ws,storage) DO UPDATE SET payload=excluded.payload',
                  (ws,STORE,json.dumps(report)))
    save()
    try:
        names=list(store.entries())
    except OSError:
        report.update(state='Root unavailable')
        save()
        return report
    # An imported profile pins each original to its existing recording. Never create
    # a replacement on filename alone or register a second copy under a new name.
    manifest=home/'handoff.json'
    pinned={}
    if manifest.exists():
        pinned={r['path']:r for r in json.loads(bundle.checked(manifest).read_text(encoding='utf8'))['videos']}
    prior={n:(stamp,v,state) for n,stamp,v,state in c.execute('SELECT relative_key,stamp,version,state FROM library_file WHERE ws=? AND storage=?',(ws,STORE))}
    known={r['media_version']:r for r in db.rows('recording') if r['state']=='READY' or r.get('linked_media')}
    for v,r in known.items():
        c.execute('insert or ignore into media_asset values(?,?,?)',(ws,r['_sha'],r['_size']))
        c.execute('insert or ignore into media_revision values(?,?,?,?,?)',(ws,v,r['id'],r['_sha'],None))
    def entry(n,stamp,v,state,reason=None):
        c.execute('INSERT OR REPLACE INTO library_file VALUES(?,?,?,?,?,?,?,?)',(ws,STORE,n,stamp,v,state,reason,now()))
        r=known.get(v,{})
        report['files'].append(dict(name=Path(n).name,location_id=key(n),state=state,recording_id=r.get('id'),
                                   reason=reason,unassigned=r.get('source_id')=='src_unassigned'))
    initial={}
    for n in names:
        try:initial[n]=store.revision(n)
        except (OSError,ValueError):pass
    if stable and initial:time.sleep(stable)
    claimed={v for n,(_,v,_) in prior.items() if n in names}
    for n in names:
        oldstamp,old,oldstate=prior.get(n,('',None,None))
        stamp=initial.get(n,'')
        try:
            path=store.path(n)
            if not stamp or stamp!=store.revision(n) or time.time()-path.stat().st_mtime<stable:
                entry(n,stamp,old,'Copying','Waiting for stable bytes')
                continue
            with path.open('rb') as f:f.read(1)
            if n in pinned:
                expected=pinned[n]
                v=expected['version']
                if v not in known or known[v]['id']!=expected['id'] or known[v]['_sha']!=expected['sha256']:
                    raise ValueError('Registration mismatch')
                if old==v and stamp==oldstamp and oldstate in ('Unchanged','Relinked'):
                    try:
                        if resolve(home,v,original=True)==path:
                            entry(n,stamp,v,'Unchanged')
                            continue
                    except (Fault,ValueError,OSError):pass
                if bundle.digest(path)!=expected['sha256'] or store.revision(n)!=stamp:
                    entry(n,stamp,v,'Failed','SHA-256 mismatch. Supply the exact original. History retained.')
                    continue
                locate(home,v,store,n,stamp,known[v]['direct'])
                entry(n,stamp,v,'Relinked')
                continue
            if old in known and stamp==oldstamp and oldstate in ('Indexed','Unchanged','Changed','Relinked'):
                entry(n,stamp,old,'Unchanged')
                continue
            sha=bundle.digest(path)
            if any(x['sha256']==sha for x in pinned.values()):
                entry(n,stamp,None,'Failed','Duplicate migrated video. Use its original relative path.')
                continue
            guess,mapped=infer(db,n)
            matches=[v for v,r in known.items() if r['_sha']==sha]
            candidates=[v for v in matches if v not in claimed and
                        guess.get('source_id',known[v]['source_id'])==known[v]['source_id']]
            if old in matches:
                candidates=[old]
            elif len(matches)==1 and old in known and known[old].get('previous_version') in matches:
                candidates=matches
                old=matches[0]
            if len(candidates)==1 and not old and len(matches)>1:
                candidates=[]
            if len(candidates)==1 and (not old or old in matches):
                v=candidates[0]
                r=known[v]
                if r.get('linked_media'):
                    locate(home,v,store,n,stamp,r['direct'])
                for prev,(_,ver,_) in prior.items():
                    if prev!=n and ver==v and prev not in names:
                        c.execute("UPDATE library_file SET state='Moved',version=NULL,reason='Relinked' WHERE ws=? AND storage=? AND relative_key=?",(ws,STORE,prev))
                claimed.add(v)
                entry(n,stamp,v,'Relinked')
                continue
            source=guess.get('source_id','src_unassigned')
            src=db.find('source',source,False)
            v=uid('mv')
            folder=home/v
            folder.mkdir()
            r=dict(id=uid('rec'),media_version=v,input_kind='LOCAL',title=path.name,source_id=source,
                   language=guess.get('language','und'),timezone=guess.get('timezone','UTC'),platform=src['platform'] if src else 'Unassigned',
                   _sha=sha,_size=path.stat().st_size,warnings=[],clock_epoch='0',run_id=uid('run'),
                   linked_media=True,metadata_status='Inferred' if guess else 'Unassigned',folder_mapped=mapped,
                   programme_date=guess.get('programme_date'),broadcast_time=guess.get('broadcast_time'),
                   duplicate_review=bool(matches),previous_version=old)
            r['direct']=index(path,folder,r)
            if store.revision(n)!=stamp:
                entry(n,stamp,old,'Copying','Changed while indexing')
                continue
            locate(home,v,store,n,stamp,r['direct'])
            db.start()
            if not src:
                db.put('source',dict(id=source,platform='Unassigned',code='UNASSIGNED',name='Unassigned',language='und',timezone='UTC'))
            db.put('recording',r)
            c.execute('INSERT INTO assignment VALUES(?,?,?)',(ws,r['id'],'demo'))
            c.execute('insert or ignore into media_asset values(?,?,?)',(ws,sha,r['_size']))
            c.execute('insert into media_revision values(?,?,?,?,?)',(ws,v,r['id'],sha,old))
            known[v]=r
            entry(n,stamp,v,'Changed' if old else 'Indexed','Check duplicate airing' if matches else None)
            c.commit()
            claimed.add(v)
        except Exception as e:
            c.rollback()
            entry(n,stamp,old,'Failed',type(e).__name__+' · Check codec, permissions or file integrity')
    for n,(stamp,v,state) in prior.items():
        if n not in names and v and v not in claimed:
            entry(n,stamp,v,'Missing','Relink original or restore file')
    labels=Counter(f['state'] for f in report['files'])
    report.update(state='Complete',last_success=now(),counts=dict(labels,discovered=len(names),
                  unassigned=sum(f['unassigned'] for f in report['files'])))
    save()
    return report

def launch(home,root=ROOT,stop=None):
    def run():
        while True:
            try:
                result=scan(home,root)
            except RuntimeError:return
            if not result['counts'].get('Copying') or (stop or threading.Event()).wait(8):return
    threading.Thread(target=run,daemon=True,name='discovery').start()
