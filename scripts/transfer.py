"""Offline, one-writer DAI transfers. Run from the checkout with Python 3.12."""
from pathlib import Path, PurePosixPath
import argparse, base64, collections, ctypes, getpass, hashlib, io, json, os, re
import secrets, sqlite3, subprocess, sys, time, zipfile
from datetime import datetime, timezone
from contextlib import closing
# Same fallback as phase1.py for older installations. Prefer the project venv.
import site
for path in (site.getusersitepackages(), str(Path(sys.base_prefix)/'Lib/site-packages')):
    if Path(path).is_dir() and path not in sys.path:
        sys.path.append(path)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from digital_content_detection.logging_api import bundle
from digital_content_detection.logging_api.core import clock, key

AREA=bundle.AREA
OUT=ROOT/'work'/'handoff'
SELECT=AREA/'desk-8011.profile'
MAGIC=b'DAI-PORTABLE-01\n'
sha=lambda data:hashlib.sha256(data).hexdigest()
encode=lambda data:json.dumps(data,ensure_ascii=False,sort_keys=True,indent=2).encode()
def require(test,message):
    if not test:raise ValueError(message)

def read_json(path):
    return json.loads(bundle.checked(path).read_text(encoding='utf8'))

def dpapi(data,protect):
    """Windows current-user protection. No plaintext key files or process arguments."""
    class Blob(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint32),('ptr',ctypes.c_void_p)]
    raw=ctypes.create_string_buffer(data)
    src,out=Blob(len(data),ctypes.addressof(raw)),Blob()
    api=ctypes.windll.crypt32
    call=api.CryptProtectData if protect else api.CryptUnprotectData
    require(call(ctypes.byref(src),None,None,None,None,1,ctypes.byref(out)),
            'Key unavailable. Use the original Windows account or enter the transfer key.')
    try:return ctypes.string_at(out.ptr,out.size)
    finally:ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(out.ptr))

def unlock(path):
    return dpapi(bundle.checked(path).read_bytes(),False)

def checkdb(db):
    counts=bundle.counts(db)
    require(db.execute('select mode from processing_profile').fetchone()==('LOCAL',),'Not an offline DAI profile')
    require(not db.execute('select 1 from login').fetchone(),'Login data present')
    require(not db.execute("select 1 from object_store where kind='job' and (state in ('RUNNING','QUEUED','CANCELLING') or json_extract(payload,'$.processing.state') in ('QUEUED','RUNNING','BACKOFF'))").fetchone(),'Pause active jobs and retry')
    require(not db.execute("select 1 from recording where state='PREPARING'").fetchone(),'Wait for indexing')
    return counts

def snapshot(home):
    path=bundle.checked(home/'demo.sqlite3')
    db=sqlite3.connect(':memory:')
    db.execute('pragma temp_store=memory')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as src:
        src.execute('pragma query_only=ON')
        src.backup(db)
    # Operate only on the in-memory SQLite backup. Remove all session pages.
    db.execute('pragma secure_delete=ON')
    db.execute('delete from login')
    db.commit()
    db.execute('vacuum')
    checkdb(db)
    return db

def rows(db,kind):
    return [json.loads(x) for x, in db.execute('select payload from object_store where kind=?',(kind,))]

def stats(db):
    result=dict(tables=checkdb(db))
    for k in ('review','occurrence','report','creative','annotation','job','supplement'):
        result[k]=dict(collections.Counter(x.get('state') for x in rows(db,k)))
    jobs=[j for j in rows(db,'job') if 'processing' in j]
    result['processing']=dict(collections.Counter(j['processing']['state'] for j in jobs))
    result['remaining']={}
    total=0
    for rid, in db.execute('select id from recording'):
        group=[j for j in jobs if j['recording_id']==rid]
        if group:
            from digital_content_detection.logging_api.selective import merge
            from digital_content_detection.logging_api.speech_cache import uncovered
            planned=merge([(a,b) for j in group for a,b in j['_plan']['ranges']])
            done=merge([(a,b) for j in group for a,b,_ in j['_plan']['done']])
            left=sum(y-x for a,b in planned for x,y in uncovered(a,b,done))
            result['remaining'][rid]=clock(left)
            total+=left
    result['remaining_total']=clock(total)
    return result

def business_digest(db):
    # Ignore playback/session and local filesystem discovery noise, never marks/QC/jobs.
    h=hashlib.sha256()
    for name in sorted(checkdb(db)):
        if name in ('login','replay','library_file','library_scan'):continue
        require(re.fullmatch(r'\w+',name),'Invalid table name')
        cond=" where kind!='resume'" if name in ('object_store','audit') else ''
        h.update(name.encode())
        for row in db.execute(f'select * from "{name}"'+cond+' order by rowid'):
            h.update(encode(row))
    return h.hexdigest()

def safe_name(name):
    p=PurePosixPath(name)
    require(p.parts and p.as_posix()==name and not p.is_absolute() and '..' not in p.parts
            and not re.search(r'[\\:\x00-\x1f]',name) and not Path(name).is_reserved()
            and all(x==x.rstrip('. ') for x in p.parts),'Unsafe archive path')
    return p

def videos(db,home):
    result=[]
    sources={s['id']:s['name'] for s in rows(db,'source')}
    previous={v['id']:v for v in read_json(home/'handoff.json')['videos']} if (home/'handoff.json').exists() else {}
    for x, in db.execute('select payload from recording order by id'):
        r=json.loads(x)
        v=r['media_version']
        require(re.fullmatch(r'mv_[0-9a-f]{32}',v),'Unexpected version')
        item=db.execute("select relative_key from library_file where version=? and state!='Moved' order by last_seen desc limit 1",(v,)).fetchone()
        name=previous.get(r['id'],{}).get('path') or (item[0] if item else r['title'])
        safe_name(name)
        p=ROOT/'input_videos'/name
        present=p.is_file()
        old=previous.get(r['id'],{})
        rate=r.get('frame_rate') or old.get('fps')
        offset=r.get('_audio_offset',old.get('offset',0))
        if present:
            require(p.resolve()==p and p.stat().st_size==r['_size'] and bundle.digest(bundle.checked(p))==r['_sha'],'Original mismatch: '+name)
            probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file','-show_entries',
                'format=start_time:stream=codec_type,codec_name,start_time,avg_frame_rate,width,height','-of','json',str(p)]))
            stream=next(s for s in probe['streams'] if s['codec_type']=='video')
            rate=stream['avg_frame_rate']
            if not r.get('linked_media'):
                require(stream['codec_name']=='h264' and all(s['codec_name']=='aac' for s in probe['streams'] if s['codec_type']=='audio'),'Managed preview needed, cannot export this codec directly')
                offset=r['_origin']-round(1000*float(probe['format'].get('start_time',0)))
        else:
            print('Missing original, keeping history:',name)
            require(r.get('linked_media') or old,'Need managed original to verify playback format')
        require(r.get('direct') or not r.get('linked_media'),'This migration requires directly playable originals')
        result.append(dict(path=name,filename=Path(name).name,id=r['id'],version=v,sha256=r['_sha'],bytes=r['_size'],
            duration=r['duration'],resolution=f"{r['width']}x{r['height']}",fps=rate,channel=sources[r['source_id']],
            source_id=r['source_id'],platform=r['platform'],offset=offset,at_export='Verified' if present else 'Missing'))
    require(len({v['path'].casefold() for v in result})==len(result),'Ambiguous original filenames')
    return result

def sidecars(home,db):
    for version, in db.execute("select json_extract(payload,'$.media_version') from recording"):
        for n in ('map.json','source_pts.json'):yield bundle.checked(home/version/n)
    for report in rows(db,'report'):
        if report['state']=='READY':
            f=bundle.checked(home/'reports'/safe_name(report['_file']))
            require(bundle.digest(f)==report['sha256'],'Report checksum mismatch')
            yield f
    for folder in ['speech','analysis']:
        for f in sorted((home/folder).rglob('*')):
            if not f.is_file():continue
            if folder=='speech' and f.match('asr_*.json'):
                packet=read_json(f)
                require(packet.pop('seal')==key(packet),'Damaged speech packet')
            elif folder!='analysis' or f.suffix not in ('.json','.check','.npz'):continue
            yield bundle.checked(f)

def inventory(home,db):
    return {p.relative_to(home).as_posix():bundle.digest(p) for p in sidecars(home,db)}

def revision(db,files):
    return sha(encode([business_digest(db),files]))

def write_new(p,b):
    with p.open('xb') as f:f.write(b)

def decrypt(package,secret):
    data=bundle.checked(package).read_bytes()
    checksum=package.with_suffix('.sha256').read_text().split()[0]
    require(sha(data)==checksum and data.startswith(MAGIC),'Bad package checksum')
    i=len(MAGIC)
    raw=AESGCM(secret).decrypt(data[i:i+12],data[i+12:],MAGIC)
    z=zipfile.ZipFile(io.BytesIO(raw))
    m=json.loads(z.read('handoff.json'))
    require(m['format']==1 and sorted(z.namelist())==sorted([*m['files'],'handoff.json']),'Invalid inventory')
    require(len(set(n.casefold() for n in z.namelist()))==len(z.namelist()),'Duplicate entries')
    for n,h in m['files'].items():
        safe_name(n)
        require(sha(z.read(n))==h,'Damaged member '+n)
    with closing(sqlite3.connect(':memory:')) as tmp:
        tmp.deserialize(z.read('demo.sqlite3'))
        tmp.execute('pragma trusted_schema=OFF')
        require(stats(tmp)==m['audit'] and revision(tmp,{k:v for k,v in m['files'].items() if k!='demo.sqlite3'})==m['revision'],'Database mismatch')
    return z,m

def active():
    return bundle.folder(bundle.checked(SELECT).read_text(encoding='utf8').strip())

def backup(home):
    """SQLite online backup plus two-pass sidecar/domain comparison."""
    OUT.mkdir(exist_ok=True,parents=True)
    bundle.checked(OUT)
    with closing(snapshot(home)) as db:
        listing=videos(db,home)
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            files={}
            for p in sidecars(home,db):
                n=p.relative_to(home).as_posix()
                b=p.read_bytes()
                files[n]=sha(b)
                z.writestr(n,b)
            rev=revision(db,files)
            previous=home/'handoff.json'
            parent=read_json(previous)['revision'] if previous.exists() else None
            b=db.serialize()
            files['demo.sqlite3']=sha(b)
            z.writestr('demo.sqlite3',b)
            manifest=dict(format=1,created=datetime.now(timezone.utc).isoformat(),videos=listing,
                          revision=rev,parent=parent,files=files,audit=stats(db))
            z.writestr('handoff.json',encode(manifest))
    with closing(snapshot(home)) as final:
        require(revision(final,inventory(home,final))==rev,'Data changed during export. Stop writers, retry.')
    stem='DAI-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(4)
    folder=OUT/stem
    folder.mkdir()
    package=folder/(stem+'.dai')
    secret=AESGCM.generate_key(bit_length=256)
    nonce=os.urandom(12)
    sealed=MAGIC+nonce+AESGCM(secret).encrypt(nonce,data.getvalue(),MAGIC)
    write_new(package.with_suffix('.dpapi'),dpapi(secret,True))
    write_new(package,sealed)
    write_new(package.with_suffix('.sha256'),(sha(sealed)+'  '+package.name+'\n').encode())
    del sealed,data,b
    restored,check=decrypt(package,unlock(package.with_suffix('.dpapi')))
    restored.close()
    require(check==manifest,'Recovery test failed')
    write_new(folder/'video_manifest.json',encode(listing))
    print('Verified encrypted backup:',package)
    print('SHA256',bundle.digest(package))
    print('Saved speech packets',sum(n.startswith('speech/') for n in files))
    print(json.dumps(manifest['audit'],indent=2))
    return manifest

def extract(package,secret):
    z,m=decrypt(package,secret)
    with z:
        dest=bundle.folder('transfer_'+secrets.token_hex(12))
        dest.mkdir(exist_ok=False)
        for n in z.namelist():
            require(n in ('demo.sqlite3','handoff.json') or re.fullmatch(
                r'(?:mv_[a-f0-9]{32}/(?:map|source_pts)\.json|reports/[\w.-]+\.(?:xlsx|csv)|speech/[\w-]+/asr_\w+\.json|analysis/[\w./-]+\.(?:json|npz|check))',n),
                'Unexpected file '+n)
            path=dest/safe_name(n)
            path.parent.mkdir(parents=True,exist_ok=True)
            write_new(path,z.read(n))
    with closing(sqlite3.connect(dest/'demo.sqlite3')) as db:
        require(revision(db,inventory(dest,db))==m['revision'],'Restored media metadata mismatch')
        for item in m['videos']:
            r=json.loads(db.execute('select payload from recording where id=?',(item['id'],)).fetchone()[0])
            require((r['_sha'],r['media_version'],r['_size'])==(item['sha256'],item['version'],item['bytes']),'Recording mismatch')
            # Old uploaded H.264/AAC originals are remapped to direct playback
            # in this new profile only. Keep the original presentation clock.
            if not r.get('linked_media'):
                r.update(linked_media=True,direct=True,_audio_offset=item['offset'],
                         _aligned_preview_cache=bool(item['offset']))
                db.execute('update recording set payload=? where id=?',(json.dumps(r,ensure_ascii=False),r['id']))
            db.execute("update library_file set stamp='',state='Missing' where version=?",(item['version'],))
        db.commit()
        require(stats(db)==m['audit'],'Unexpected changes after remap')
    return dest,m

def verify(home):
    from digital_content_detection.logging_api import library
    m=read_json(home/'handoff.json')
    with closing(snapshot(home)) as db:
        print('Current processing:',stats(db)['processing'])
        store=library.Folder(ROOT/'input_videos')
        bad=[]
        for r in m['videos']:
            name=r['path']
            try:
                path=store.path(name)
                stamp=store.revision(name)
                if path.stat().st_size!=r['bytes'] or bundle.digest(path)!=r['sha256'] or store.revision(name)!=stamp:
                    bad.append(name)
                    print('SHA-256 MISMATCH. Original required:',name)
                    continue
                require(db.execute('select count(*) from recording where id=? and json_extract(payload,"$._sha")=? and json_extract(payload,"$.media_version")=?',
                                   (r['id'],r['sha256'],r['version'])).fetchone()==(1,),'Recording identity mismatch')
                library.locate(home,r['version'],store,name,stamp,True)
                print('Verified',r['id'],name)
            except FileNotFoundError:
                print('WARNING missing original, history retained:',name)
                if r['at_export']!='Missing':bad.append(name)
        require(not bad,'Missing or different original(s). No jobs started.')
        for p in (home/'speech').glob('*/asr_*.json'):
            packet=read_json(p)
            require(packet.pop('seal')==key(packet),'Invalid packet seal')
    print('Verified media and speech. No analysis or resume requested.')

def activate(dest,m):
    name=(dest.name+'\n').encode()
    if not SELECT.exists():
        write_new(SELECT,name)
        return
    old=active()
    with bundle.exclusive(old):
        with closing(snapshot(old)) as db:
            current=revision(db,inventory(old,db))
        require(m['parent'] and m['parent']==current,'CONFLICT: no shared baseline or original changed. Active profile untouched. Keep both copies.')
        print('Saving rollback backup for',old.name)
        before=backup(old)
        require(before['revision']==current,'Base changed')
        require(input('Type SWITCH to activate the returned profile and retain the old one: ')=='SWITCH','Switch declined')
        require(active()==old,'Active profile changed')
        with closing(snapshot(old)) as db:
            require(revision(db,inventory(old,db))==current,'CONFLICT: changed before switch')
        tmp=AREA/('selector-'+secrets.token_hex(12))
        write_new(tmp,name)
        tmp.replace(SELECT)
        print('Previous profile retained:',old.name)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['backup','restore','verify','key'])
    parser.add_argument('--package',type=Path)
    parser.add_argument('--stage-only',action='store_true')
    args=parser.parse_args()
    AREA.mkdir(exist_ok=True,parents=True)
    bundle.checked(AREA)
    if args.action=='backup':return backup(active())
    if args.action=='verify':return verify(active())
    package=args.package.absolute()
    local=package.with_suffix('.dpapi')
    if args.action=='key':
        require(sys.stdout.isatty(),'Use a private interactive console only')
        print(base64.urlsafe_b64encode(unlock(local)).decode())
        return
    if local.exists():secret=unlock(local)
    else:
        require(sys.stdin.isatty(),'Use a private interactive terminal')
        secret=base64.urlsafe_b64decode(getpass.getpass('Transfer key (hidden): ').strip())
    dest,m=extract(package,secret)
    print('Verified side-by-side restore:',dest.name)
    if not args.stage_only:
        activate(dest,m)
        print('Selected:',dest.name,'Copy originals then run verification before starting.')

if __name__=='__main__':
    main()
