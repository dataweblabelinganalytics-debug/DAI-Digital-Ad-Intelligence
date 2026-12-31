import json
import hashlib
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from ..dai.store import key, union

BASE='/api/v1'
TAGS=dict(zip('FS LB JB BB TB SB FR SQ BUG POP SC PIP SP PP BM QR PR ST OT UNK'.split(),
    'Full screen,L-band,J-band,Bottom / Aston,Top,Side,Frame,Squeeze-back,Corner logo,Pop-up,Branded scroller,Picture-in-picture,Sponsorship,Product placement,Brand mention,QR graphic,Promo,Studio branding,Other,Uncertain'.split(',')))
SCOPES=['CB','ITEM','RANGE']
PLACEMENTS=list(TAGS)[:12]+['IN_SCENE','SPOKEN','OTHER','UNKNOWN']
ROLES={'admin':['upload','tag','submit','review','admin','read'],'tagger':['tag','submit','read'],
       'reviewer':['review','read'],'viewer':['read']}
USERS={'demo':('ws_demo','admin'),'tagger':('ws_demo','tagger'),'second':('ws_demo','tagger'),
       'reviewer':('ws_demo','reviewer'),'viewer':('ws_demo','viewer'),'other':('ws_other','admin')}
CLOCK=r'^[0-9]{2,}:[0-5][0-9]:[0-5][0-9]$'


class Fault(Exception):
    def __init__(self,status,code,field=None):
        self.status=status
        self.code=code
        self.field=field


def check(ok,code='INVALID_INPUT',field=None,status=422):
    if not ok:
        raise Fault(status,code,field)


def uid(prefix):
    return prefix+'_'+secrets.token_hex(16)


def now():
    return datetime.now(timezone.utc).isoformat()


def clock(ms):
    if ms is None:
        return None
    seconds=(ms+500)//1000
    return f'{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02}'


def parse(value):
    check(isinstance(value,str) and len(value)<=17 and re.fullmatch(CLOCK,value),'INVALID_CLOCK')
    h,m,s=map(int,value.split(':'))
    return ((h*60+m)*60+s)*1000


def public(obj):
    if isinstance(obj,list):
        return [public(v) for v in obj]
    if isinstance(obj,dict):
        values={k:public(v) for k,v in obj.items() if not k.startswith('_')}
        if '_lo' in obj and '_hi' in obj and 'duration' in values and not obj.get('parts'):
            shown=display_duration(obj['_lo'],obj['_hi'])
            if shown!=obj['duration']:values.update(duration=shown,legacy_duration=obj['duration'],clock_version=2)
        return values
    return obj


def fields(obj,allowed,required=''):
    check(isinstance(obj,dict) and set(obj)<=set(allowed.split()) and all(k in obj for k in required.split()))


def string(v,n=200):
    return isinstance(v,str) and 0<len(v.strip()) and len(v)<=n


def zone(v):
    try:
        check(string(v))
        ZoneInfo(v)
    except (ValueError,ZoneInfoNotFoundError):
        raise Fault(422,'INVALID_TIMEZONE')


def display_duration(lo,hi):
    return clock(((hi+500)//1000-(lo+500)//1000)*1000)


def timing(lo,hi):
    check(0<=lo<hi,'INVALID_INTERVAL','end_time')
    return dict(_lo=lo,_hi=hi,start_time=clock(lo),end_time=clock(hi),
                duration=display_duration(lo,hi),subsecond=hi-lo<1000)


def total(rows):
    parts=[dict(start=x['_lo'],end=x['_hi']) for x in rows]
    return dict(summed_duration=clock(sum(p['end']-p['start'] for p in parts)),unique_duration=clock(union(parts)))


class Storage:
    """One local writer. All domain queries are scoped to a workspace."""
    def __init__(self,path,ws='ws_demo',actor='worker'):
        self.db=sqlite3.connect(path,timeout=15,isolation_level=None)
        self.db.execute('pragma foreign_keys=ON')
        self.ws=ws
        self.actor=actor

    def start(self):
        self.db.execute('BEGIN IMMEDIATE')

    def audit(self,kind,obj):
        self.db.execute('insert into audit values(?,?,?,?,?,?,?,?)',
            (uid('audit'),self.ws,self.actor,now(),kind,obj['id'],obj.get('revision',1),json.dumps(obj,ensure_ascii=False)))

    def put(self,kind,obj):
        from .classification import persist
        obj.setdefault('created_at',now())
        obj.setdefault('created_by',self.actor)
        obj.setdefault('revision',1)
        blob=json.dumps(obj,ensure_ascii=False,allow_nan=False)
        if kind=='recording':
            self.db.execute('''insert into recording values(?,?,?,?,?,?) on conflict(ws,id) do update set
             source_id=excluded.source_id,state=excluded.state,revision=excluded.revision,payload=excluded.payload''',
             (self.ws,obj['id'],obj['source_id'],obj['state'],obj['revision'],blob))
        else:
            self.db.execute('''insert into object_store values(?,?,?,?,?,?,?,?,?) on conflict(ws,kind,id)
             do update set state=excluded.state,revision=excluded.revision,lo=excluded.lo,hi=excluded.hi,payload=excluded.payload''',
             (self.ws,kind,obj['id'],obj.get('recording_id'),obj.get('state'),obj['revision'],obj.get('_lo'),obj.get('_hi'),blob))
        persist(self.db,self.ws,kind,obj)
        self.audit(kind,obj)
        return obj

    def rows(self,kind,rid=None,identity=None):
        sql='select payload from recording where ws=?' if kind=='recording' else 'select payload from object_store where ws=? and kind=?'
        args=[self.ws] if kind=='recording' else [self.ws,kind]
        if rid:
            sql+=' and rid=?'
            args.append(rid)
        if identity is not None:
            sql+=' and id=?'
            args.append(identity)
        return [json.loads(r[0]) for r in self.db.execute(sql+' order by id',args)]

    def find(self,kind,id,required=True):
        check(string(id))
        rows=self.rows(kind,identity=id)
        check(rows or not required,'NOT_FOUND',status=404)
        return rows[0] if rows else None

    def assigned(self,rid):
        return self.db.execute('select 1 from assignment where ws=? and rid=? and uid=?',(self.ws,rid,self.actor)).fetchone()


def migrate(path,analysis=False):
    db=Storage(path)
    try:
        sql='\n'.join(Path(__file__).with_name(name).read_text(encoding='utf8') for name in ('001.sql','002.sql','003.sql','004.sql','005.sql'))
        db.db.executescript('BEGIN IMMEDIATE;'+sql)
        mode='LOCAL' if analysis else 'MOCK'
        profile=db.db.execute('SELECT mode FROM processing_profile').fetchone()
        if profile and profile[0]!=mode or not profile and analysis and db.db.execute('SELECT 1 FROM object_store').fetchone():
            raise ValueError('Cannot mix simulated and local analysis stores')
        db.db.execute('INSERT OR IGNORE INTO processing_profile VALUES(1,?)',(mode,))
        for user,(ws,role) in USERS.items():
            db.db.execute('insert or ignore into workspace values(?)',(ws,))
            db.db.execute('insert or ignore into membership values(?,?,?)',(ws,user,role))
        for id,platform,name,lang in [('src_aaj','TV','Aaj Tak','hi'),('src_times','TV','Times Now','en')]:
            if not db.find('source',id,False):
                db.put('source',dict(id=id,platform=platform,name=name,language=lang,code=id.upper(),timezone='Asia/Kolkata'))
        if analysis:
            db.db.commit()
            return
        for kind,id,data in [('brand','gold',dict(name='Goldiee')),('brand','tata',dict(name='Tata Motors')),
                             ('product','P001',dict(name='Garam Masala',brand_id='gold')),
                             ('product','P002',dict(name='Garam Masala demo variant',brand_id='gold'))]:
            if not db.find(kind,id,False):
                db.put(kind,dict(id=id,simulation=True,**data))
        db.db.commit()
    finally:
        db.db.close()


def region_key(regions):
    # Group names and draw order do not change the physical footprint.
    return tuple(sorted(tuple(float(r[k]) for k in ('x','y','w','h')) for r in regions))


def event_key(rid,track,place,lo,hi,regions):
    parts=(rid,track,place,lo,hi)
    return key(*parts,region_key(regions)) if regions else key(*parts)
