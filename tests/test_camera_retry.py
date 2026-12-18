"""Camera watchdog checks with a controlled clock and no robot processes."""
import threading
import time
from types import SimpleNamespace

import camera_retry
from engine import Engine


def test_first_retry_silence_recovery_and_session_end(monkeypatch,tmp_path):
    monkeypatch.setattr(Engine,'loop',lambda self:None)
    engine=Engine(False,tmp_path)
    engine.folder=tmp_path
    engine.phase='playing'
    engine.pilot='window'
    engine.bridge=SimpleNamespace(received={})
    engine.camera_retry_at=105.
    calls=[]
    monkeypatch.setattr(engine,'reconnect_camera',lambda client,automatic:calls.append((client,automatic)))
    engine.camera_tick(104.99)
    assert not calls
    engine.camera_tick(105.)
    assert calls==[('window',True)]
    engine.camera_connection['busy']=True
    engine.camera_tick(111.)
    engine.camera_connection['busy']=False
    engine.bridge.received['camera']=110.
    engine.camera_tick(114.99)
    assert len(calls)==1
    engine.camera_tick(115.)
    assert len(calls)==2
    engine.kind='demo'
    engine.camera_tick(120.)
    engine.kind='robot'
    engine.session_ending.set()
    engine.camera_tick(125.)
    assert len(calls)==2


def test_retry_only_resets_camera_and_does_not_overlap(monkeypatch,tmp_path):
    monkeypatch.setattr(Engine,'loop',lambda self:None)
    engine=Engine(False,tmp_path)
    started=threading.Event()
    release=threading.Event()
    calls=[]
    bridge=SimpleNamespace(received={},node=SimpleNamespace(count_publishers=lambda topic:0),
                           request_camera_reset=lambda:calls.append('subscription'))
    engine.bridge=bridge
    engine.phase='playing'
    engine.pilot='pilot'
    engine.folder=tmp_path
    engine.camera_retry_at=0.
    engine.remote=[dict(tag='bringup'),dict(tag='camera',pid=1)]
    def restart(ssh,domain,session,owned,published):
        calls.append(owned)
        started.set()
        release.wait(2)
        bridge.received['camera']=time.monotonic()
        return dict(tag='camera',pid=2)
    monkeypatch.setattr(camera_retry,'restart',restart)
    now=time.monotonic()
    engine.camera_tick(now)
    assert started.wait(1)
    assert 5<=engine.camera_retry_at-now<5.5
    engine.camera_tick(now+6)
    engine.reconnect_camera('pilot')
    release.set()
    deadline=time.monotonic()+2
    while engine.camera_connection['busy'] and time.monotonic()<deadline:time.sleep(.01)
    assert not engine.camera_connection['busy'] and not engine.camera_connection['error']
    assert calls==['subscription',[dict(tag='camera',pid=1)]]
    assert engine.remote==[dict(tag='bringup'),dict(tag='camera',pid=2)]
