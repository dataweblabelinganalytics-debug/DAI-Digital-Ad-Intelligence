"""Offline handoff compatibility, no real recording or model needed."""
import json
import sqlite3
import sys
from pathlib import Path
import pytest
from digital_content_detection.logging_api import speech_cache as speech
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import transfer
sys.path.pop(0)


def test_preview_to_direct_clock(tmp_path,monkeypatch):
    rec=dict(id='r',source_id='s',_sha='abc',media_version='v',_end=5000,has_audio=True)
    cfg=dict(model='large-v3',window_ms=120000,language='hi')
    calls=[]
    def stub(path,a,b,options):
        calls.append((a,b,options.get('offset')))
        return dict(state='NO_SPEECH',segments=[],words=[])
    monkeypatch.setattr(speech,'decode',stub)
    speech.transcribe(None,tmp_path,rec,0,2000,cfg=cfg)
    packet,=(tmp_path/'speech').glob('*/asr_*.json')
    raw=packet.read_bytes()
    rec.update(_aligned_preview_cache=True,_audio_offset=120)
    hit=speech.transcribe(None,tmp_path,rec,0,3000,cfg=cfg)
    assert hit['hits']==[(0,2000)]
    assert calls==[(0,2000,None),(2000,3000,120)]
    assert packet.read_bytes()==raw
    assert not speech.transcribe(None,tmp_path,rec,0,3000,cfg=cfg)['misses']
    assert speech.transcribe(None,tmp_path,rec,0,2000,cfg=dict(cfg,language='en'))['misses']
    assert speech.transcribe(None,tmp_path,dict(rec,_aligned_preview_cache=False),0,2000,cfg=cfg)['misses']


def test_live_wal_and_auth_exclusion(tmp_path):
    c=sqlite3.connect(tmp_path/'demo.sqlite3')
    try:
        c.executescript("""
        pragma journal_mode=WAL;
        create table login(id);
        create table processing_profile(mode);
        create table object_store(kind,state,payload);
        create table recording(state);
        insert into login values(123);
        insert into processing_profile values('LOCAL');
        insert into recording values('READY');
        """)
        with transfer.closing(transfer.snapshot(tmp_path)) as copy:
            assert not list(copy.execute('select * from login'))
            restored=sqlite3.connect(':memory:')
            restored.deserialize(copy.serialize())
            assert list(restored.execute('select * from recording'))==[('READY',)]
            restored.close()
        assert list(c.execute('select * from login'))==[(123,)]
        c.execute("insert into object_store values ('job','QUEUED','{}')")
        c.commit()
        with pytest.raises(ValueError,match='Pause active jobs'):
            transfer.snapshot(tmp_path)
    finally:
        c.close()


@pytest.mark.parametrize('name',['../db','a/../b','/data','dir\\test','drive:stream','folder/file.'])
def test_unsafe_member(name):
    with pytest.raises(ValueError):
        transfer.safe_name(name)
