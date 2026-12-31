"""Cold backups of the SQLite profile, managed media and generated reports."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import re
import shutil
import sqlite3
from .maintenance import AREA, local, counts, snapshot


def folder(name):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',name):
        raise ValueError('Expected a local profile name')
    return local(name+'/demo.sqlite3').parent


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def checked(path):
    if path.resolve()!=path or path.is_symlink() or path.is_junction() or (
            getattr(path.lstat(),'st_file_attributes',0)&1024):
        raise ValueError('Linked path')
    if path.is_file() and path.stat().st_nlink!=1:
        raise ValueError('Hard link')
    return path


def managed(root):
    for entry in root.iterdir():
        if entry.name in ('reports','speech') or re.fullmatch('mv_[a-f0-9]{32}',entry.name):
            checked(entry)
            for child in entry.iterdir():
                checked(child)
                if child.is_file():
                    yield child
                elif child.is_dir():
                    for nested in child.rglob('*'):
                        if checked(nested).is_file():
                            yield nested


@contextmanager
def exclusive(root):
    """Keep the launcher and cold backup from racing another local worker."""
    path=root/'.worker.lock'
    if path.exists() or path.is_symlink():
        checked(path)
    with path.open('a+b') as handle:
        handle.seek(0)
        try:
            import os
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('Profile already running. Stop the local server before backup.') from exc
        yield


def copy_profile(action,source,target):
    if action=='backup':
        with exclusive(folder(source)):
            return _copy_profile(action,source,target)
    return _copy_profile(action,source,target)


def _copy_profile(action,source,target):
    src,dest=folder(source),folder(target)
    db=src/'demo.sqlite3'
    if action not in ('backup','restore') or not db.is_file():
        raise ValueError('Missing database or invalid mode')
    if dest.exists():
        raise FileExistsError('A fresh target is required')
    files=list(managed(src))
    if action=='restore':
        manifest=json.loads(checked(src/'bundle.json').read_text(encoding='utf8'))
        if manifest['files']!={p.relative_to(src).as_posix():digest(p) for p in [db,*files]}:
            raise ValueError('Backup integrity mismatch')
    dest.mkdir()
    expected=snapshot(db.relative_to(AREA), (dest/'demo.sqlite3').relative_to(AREA))
    conn=sqlite3.connect(dest/'demo.sqlite3')
    try:
        conn.execute('UPDATE login SET expires=0')
        conn.commit()
        if counts(conn)!=expected:
            raise ValueError('Database integrity mismatch')
        required={}
        for payload, in conn.execute('SELECT payload FROM recording'):
            row=json.loads(payload)
            if row.get('linked_media'):
                required[row['media_version']+'/locator.json']=None
            else:
                required[row['media_version']+'/original']=row['_sha']
            if row['state']=='READY':
                for name in (('map.json','source_pts.json') if row.get('direct') else ('map.json','preview.mp4','source_pts.json')):
                    required[row['media_version']+'/'+name]=None
        for payload, in conn.execute("SELECT payload FROM object_store WHERE kind='report' AND state='READY'"):
            row=json.loads(payload)
            required['reports/'+row['_file']]=row['sha256']
    finally:
        conn.close()
    hashes={'demo.sqlite3':digest(dest/'demo.sqlite3')}
    for p in files:
        name=p.relative_to(src).as_posix()
        out=dest/name
        out.parent.mkdir(exist_ok=True,parents=True)
        with p.open('rb') as reader,out.open('xb') as writer:
            shutil.copyfileobj(reader,writer)
        hashes[name]=digest(out)
        if hashes[name]!=digest(p):
            raise ValueError('Copy mismatch')
    if any(k not in hashes or (v and hashes[k]!=v) for k,v in required.items()):
        raise ValueError('Missing or modified managed artifact')
    if action=='backup':
        with (dest/'bundle.json').open('x',encoding='utf8') as f:
            json.dump(dict(files=hashes,counts=expected),f,indent=2)
    elif expected!=manifest['counts']:
        raise ValueError('Row totals mismatch')
    return dict(counts=expected,files=len(hashes))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Stop all writers before copying.')
    parser.add_argument('action',choices=['backup','restore'])
    parser.add_argument('source')
    parser.add_argument('target')
    args=parser.parse_args()
    print(copy_profile(args.action,args.source,args.target))
