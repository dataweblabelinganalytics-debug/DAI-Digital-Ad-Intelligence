import hashlib
import json
import sqlite3
from pathlib import Path


def dump(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,allow_nan=False)


def key(*args):
    return hashlib.sha256(dump(args).encode()).hexdigest()


def union(rows):
    until=total=0
    for r in sorted(rows,key=lambda r:r['start']):
        total+=max(0,r['end']-max(until,r['start']))
        until=max(until,r['end'])
    return total


def report(rows):
    ordered=sorted(rows,key=lambda r:(r['start'],r['track']!='main',r['track']))
    ads=[r for r in rows if r['role'] in ('commercial','sponsor')]
    return dict(rows=[dict(r,sr_no=i+1) for i,r in enumerate(ordered)],
                main_ms=union([r for r in rows if r['track']=='main']),
                ad_ms=sum(r['end']-r['start'] for r in ads),unique_ad_ms=union(ads),
                total_ms=sum(r['end']-r['start'] for r in rows))


class Store:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=15)
        self.db.executescript(Path(__file__).with_name('001.sql').read_text())

    def get(self,kind,k):
        row=self.db.execute('SELECT payload FROM records WHERE kind=? AND id=?',(kind,k)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self,kind,k,data):
        self.db.execute('INSERT INTO records VALUES(?,?,?) ON CONFLICT(kind,id) DO UPDATE SET payload=excluded.payload',
                        (kind,k,dump(data)))

    def rows(self,source):
        return report([json.loads(r[0]) for r in self.db.execute('SELECT payload FROM occurrences WHERE source=?',(source,))])

    def piece(self,source,track,start,end,decision,evidence,*,labels=None,human=False,
              signature=None,limit=8,slot='',previous=False,nested=False):
        if type(start)!=int or type(end)!=int or not source or not track or not evidence or not 0<=start<end or decision not in {
                'COMPLETE','NEEDS_NEXT','NEEDS_PREVIOUS','REVIEW','MERGE','SPLIT'}:
            raise ValueError('invalid fragment')
        lane=key(source,track,slot)
        fid=key(lane,start,end,decision,evidence,labels,human,signature)
        from contextlib import nullcontext
        with nullcontext() if nested else self.db:
            if not nested:
                self.db.execute('BEGIN IMMEDIATE')
            if self.get('fragment',fid):
                return self.get('fragment',fid)
            pending=self.get('pending',lane)
            part=dict(start=start,end=end,evidence=evidence)
            parts=[part]
            if pending:
                if start>pending['end']:
                    self.put('review',key(lane,pending),dict(pending,decision='REVIEW',reason='gap'))
                    self.db.execute("DELETE FROM records WHERE kind='pending' AND id=?",(lane,))
                    decision='REVIEW'
                elif end<=pending['end'] or start<pending['start']:
                    decision='REVIEW'
                else:
                    parts=pending['parts']+[part]
                    start=pending['start']
                    self.db.execute("DELETE FROM records WHERE kind='pending' AND id=?",(lane,))
            if len(parts)>limit or previous or decision in ('NEEDS_PREVIOUS','SPLIT','MERGE'):
                decision='REVIEW'
            obj=dict(source=source,track=track,slot=slot,start=start,end=end,parts=parts,decision=decision)
            if decision=='NEEDS_NEXT':
                self.put('pending',lane,obj)
            if decision=='COMPLETE':
                identity=key(source,track,slot,start,end)
                conflict=self.db.execute('SELECT id,human,payload FROM occurrences WHERE source=? AND lane=? AND lo<? AND hi>?',
                                         (source,lane,end,start)).fetchone()
                if conflict:
                    if conflict[0]!=identity:
                        raise ValueError('overlapping occurrence')
                    if not human:
                        return json.loads(conflict[2])
                    self.put('revision',key(identity,conflict[2]),json.loads(conflict[2]))
                creative=None
                if signature and set(signature)=={'frames','audio','claims','language','offer','pack'} and all(signature.values()):
                    creative=key(signature,end-start)
                    if human and labels and labels.get('verified') is True:
                        self.put('creative',creative,{k:labels[k] for k in ('role','brand','product','verified','advertiser') if k in labels})
                    elif not labels:
                        labels=self.get('creative',creative)
                if not labels or labels.get('role') not in ('commercial','sponsor','editorial','promo'):
                    raise ValueError('missing reviewed labels')
                role=labels['role']
                brand,product=labels.get('brand'),labels.get('product')
                pid=None
                if role in ('commercial','sponsor') and brand and product and labels.get('verified') is True:
                    pair=tuple(' '.join(s.casefold().split()) for s in (brand,product))
                    if not all(pair):
                        raise ValueError('blank product')
                    self.db.execute('INSERT INTO products(brand,product) VALUES(?,?) ON CONFLICT DO NOTHING',pair)
                    number=self.db.execute('SELECT id FROM products WHERE brand=? AND product=?',pair).fetchone()[0]
                    pid=f'P{number:03}'
                obj.update(creative_id=creative,advertiser=labels.get('advertiser'),role=role,brand=brand,product=product,product_id=pid,labels=labels,human=human)
                self.db.execute('INSERT INTO occurrences VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET human=excluded.human,payload=excluded.payload',
                                (identity,source,lane,start,end,int(human),dump(obj)))
                self.put('outbox',identity,obj)
            if decision=='REVIEW':
                self.put('review',fid,obj)
            self.put('fragment',fid,obj)
            return obj

    def reconcile(self,source,track,parts,items,decision):
        """Require a complete, gap-free local partition before committing edits."""
        if decision not in ('SPLIT','MERGE') or not parts or not items:
            raise ValueError('bad edit')
        if decision=='SPLIT' and len(items)<2 or decision=='MERGE' and (len(parts)<2 or len(items)!=1):
            raise ValueError('bad cardinality')
        allowed={t for p in parts for t in (p['start'],p['end'],*p.get('anchors',[]))}
        if any(p['source']!=source or p['track']!=track or not p['evidence'] or p['start']>=p['end'] for p in parts):
            raise ValueError('mixed evidence')
        if any(a['end']!=b['start'] for a,b in zip(parts,parts[1:])):
            raise ValueError('gap')
        cursor=parts[0]['start']
        for item in items:
            if item['start']!=cursor or item['end'] not in allowed or item['end']<=cursor:
                raise ValueError('invalid partition')
            cursor=item['end']
        if cursor!=parts[-1]['end']:
            raise ValueError('missing tail')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if self.get('pending',key(source,track,'')):
                raise ValueError('resolve pending first')
            for item in items:
                refs=[p for p in parts if p['start']<item['end'] and p['end']>item['start']]
                self.piece(source,track,item['start'],item['end'],'COMPLETE',refs,
                           labels=item['labels'],human=True,nested=True)
            self.put('revision',key(source,track,parts,items),dict(decision=decision,parts=parts,items=items))

    def close_source(self,source):
        with self.db:
            for lane,payload in self.db.execute("SELECT id,payload FROM records WHERE kind='pending'").fetchall():
                obj=json.loads(payload)
                if obj['source']==source:
                    self.put('review',key(lane,payload),dict(obj,decision='REVIEW',reason='EOF'))
                    self.db.execute("DELETE FROM records WHERE kind='pending' AND id=?",(lane,))
