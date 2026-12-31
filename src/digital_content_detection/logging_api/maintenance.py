"""Offline schema plans and exclusive restore to a fresh project-local database."""
from pathlib import Path
import argparse
import sqlite3
from .core import migrate

ROOT=Path(__file__).resolve().parents[3]
AREA=ROOT/'work/dai/phase1'


class PostgresPlan:
    """Adapter boundary for an already authorized disposable PostgreSQL connection."""
    @staticmethod
    def sql():
        main=Path(__file__).with_name('001.sql').read_text()
        return 'BEGIN;\nCREATE SCHEMA IF NOT EXISTS dai_logging_v1;\nSET LOCAL search_path TO dai_logging_v1;\n'+main+'\nCOMMIT;\n'

    @classmethod
    def apply_disposable(cls,connection):
        # No credentials or connection construction in Phase 1.
        with connection.cursor() as cur:
            cur.execute(cls.sql())
            for name in ('002.postgresql.sql','003.postgresql.sql','004.postgresql.sql','005.postgresql.sql'):
                cur.execute(Path(__file__).with_name(name).read_text(encoding='utf8'))


def local(name):
    p=AREA/name
    if not p.is_relative_to(AREA) or '..' in p.parts or p.resolve()!=p or p.suffix!='.sqlite3':
        raise ValueError('private SQLite path required')
    for parent in [*p.parents,p]:
        if parent.exists() and getattr(parent.lstat(),'st_file_attributes',0)&1024:
            raise ValueError('linked path')
    if p.exists() and p.stat().st_nlink!=1:
        raise ValueError('hard link')
    return p


def counts(db):
    if db.execute('pragma integrity_check').fetchone()!=('ok',) or db.execute('pragma foreign_key_check').fetchone():
        raise ValueError('database integrity failure')
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return {name:db.execute('SELECT COUNT(*) FROM "' + name.replace('"','""') + '"').fetchone()[0]
            for name in names}


def snapshot(source,destination):
    source=local(source)
    dest=local(destination)
    dest.parent.mkdir(exist_ok=True,parents=True)
    if any(Path(str(dest)+x).exists() for x in ('','-wal','-shm','-journal')):
        raise FileExistsError('refusing overwrite')
    src=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)
    try:
        before=counts(src)
        dest.touch(exist_ok=False)
        dst=sqlite3.connect(dest)
        try:
            src.backup(dst)
            if counts(dst)!=before:
                raise ValueError('backup mismatch')
        finally:
            dst.close()
    finally:
        src.close()
    return before


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['backup','restore','init'])
    parser.add_argument('source')
    parser.add_argument('target',nargs='?')
    options=parser.parse_args()
    if options.action=='init':
        target=local(options.source)
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            raise FileExistsError('init requires fresh storage')
        migrate(target)
    else:
        print(snapshot(options.source,options.target))
