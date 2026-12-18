"""Offline checks for the opt-in recording and the single approved Home goal."""
from pathlib import Path
from types import SimpleNamespace
import time

import pytest

from engine import Engine
from recording import Recording
import recording


def take(tmp_path,monkeypatch):
    monkeypatch.setattr(recording,'encoder',lambda:'ffmpeg')
    film=Recording(tmp_path/'takes')
    key=film.start('pilot','session')['take']
    return film,key


def test_clip_order_and_local_filenames(tmp_path,monkeypatch):
    film,key=take(tmp_path,monkeypatch)
    header=b'\x1a\x45\xdf\xa3test'
    for invalid in [('wrong',0,0,header),(key,0,2,header),(key,-1,0,header),(key,0,0,b'bad')]:
        with pytest.raises(ValueError):film.append(*invalid)
    film.append(key,0,0,header)
    film.append(key,0,1,b'part two')
    film.append(key,2,2,header)
    with pytest.raises(ValueError):film.append(key,1,3,header)
    assert (film.folder/'01-setup.webm').read_bytes()==header+b'part two'
    calls=[]
    monkeypatch.setattr(recording,'assemble',lambda folder:calls.append(folder))
    film.finish(key);film.worker.join(1);film.finish(key)
    assert film.report(key)['status']=='ready' and calls==[film.folder]


def test_export_error_preserves_source_clips(tmp_path,monkeypatch):
    film,key=take(tmp_path,monkeypatch)
    film.append(key,1,0,b'\x1a\x45\xdf\xa3test')
    def broken(*args):raise ValueError('Broken encoder')
    monkeypatch.setattr(recording,'assemble',broken)
    film.finish(key);film.worker.join(1)
    assert film.report(key)['status']=='error' and (film.folder/'02-drive.webm').exists()


def test_home_requires_fresh_consent_stopped_keyboard_and_matching_take(tmp_path,monkeypatch):
    film,key=take(tmp_path,monkeypatch)
    monkeypatch.setattr(Engine,'loop',lambda self:None)
    engine=Engine(True,tmp_path)
    engine.phase='playing';engine.pilot='pilot';engine.mode='manual';engine.folder=Path('session')
    engine.markers=[dict(home=True,id='origin')]
    engine.drive.heartbeat=time.monotonic()
    calls=[]
    monkeypatch.setattr(engine,'navigate',calls.append)
    data=dict(take=key,client='pilot',session='session',home='origin',confirmed=True,approved_at=time.time())
    with pytest.raises(ValueError):film.send_home(engine,data)
    engine.set_manual_profile('safe')
    for override in (dict(confirmed=False),dict(confirmed='yes'),dict(approved_at=time.time()-10),
                     dict(client='wrong'),dict(session='previous'),dict(home='not-home'),dict(take='wrong')):
        with pytest.raises(ValueError):film.send_home(engine,dict(data,**override))
    engine.actual['linear']=.2
    with pytest.raises(ValueError):film.send_home(engine,data)
    engine.actual['linear']=0.
    engine.kind='robot'
    engine.bridge=SimpleNamespace(ages=lambda:dict(odom=.1,scan=.9,tf=.1))
    with pytest.raises(ValueError):film.send_home(engine,data)
    engine.bridge=None;engine.kind='demo'
    assert not calls
    film.send_home(engine,data)
    with pytest.raises(ValueError):film.send_home(engine,data)
    assert calls==['origin']
