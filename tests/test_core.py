import json
import math
import time
from pathlib import Path

import numpy as np
import pytest

from core import Drive, Demo, Grid, marker, save_session
from engine import Engine


def test_acceleration_release_reverse_and_deadman():
    d=Drive();d.input(['w'],1,0)
    v,_=d.step(.1,.1);assert 0<v<d.max_speed
    for i in range(2,12):d.input(['w'],i,i*.1);d.step(.1,i*.1)
    assert d.speed==pytest.approx(.132)
    before=d.speed;d.input([],12,1.2);d.step(.1,1.2);assert 0<d.speed<before
    for i in range(13,27):d.input(['s'],i,i*.1);d.step(.1,i*.1)
    assert d.speed<0
    assert d.step(.05,4)==(0,0)


@pytest.mark.parametrize('initial_sign',[1,-1])
def test_opposite_input_brakes_and_reaccelerates_faster_than_coasting(initial_sign):
    drive=Drive(speed=initial_sign*.26);coast=Drive(speed=initial_sign*.26)
    key='s' if initial_sign>0 else 'w'
    previous=drive.speed
    for step in range(1,23):
        now=step*.05
        drive.input([key],step,now);coast.input([],step,now)
        speed,_=drive.step(.05,now);coast.step(.05,now)
        assert abs(speed-previous)<=.80*.05+1e-9
        assert abs(speed)<=.26
        if step==6:assert abs(speed)<.03 and abs(coast.speed)>.19
        if step==14:assert speed*initial_sign<-.12
        previous=speed
    assert drive.speed==pytest.approx(-initial_sign*.26)
    assert drive.reversing==0


def test_reversal_boost_cancels_on_key_release_or_direction_change():
    drive=Drive(speed=.26);drive.input(['s'],1,0);drive.step(.1,0)
    before=drive.speed;drive.input([],2,.1);drive.step(.1,.1)
    assert drive.reversing==0 and drive.output_acceleration==drive.acceleration
    assert drive.speed==pytest.approx(before-.02)
    drive.input(['w'],3,.2);drive.step(.1,.2)
    assert drive.speed==pytest.approx(before-.02+.012)
    drive.input(['s'],4,.3);drive.step(.1,.3);drive.stop()
    assert drive.reversing==0 and drive.speed==0


def test_reversal_obeys_asymmetric_sliders_and_frame_time_cap():
    drive=Drive(speed=.26)
    drive.set_limits({'forward':.26,'backward':.08,'left':1.,'right':1.})
    drive.input(['s'],1,0);drive.step(10.,0)
    assert drive.speed==pytest.approx(.18)
    for step in range(2,25):
        drive.input(['s'],step,step*.05);drive.step(.05,step*.05)
        assert drive.speed>=-.08
    assert drive.speed==pytest.approx(-.08)
    drive.input(['w'],25,1.25);drive.step(.05,1.25)
    assert drive.reversing==1
    drive.step(.05,2.)
    assert drive.reversing==0 and drive.speed==0


def test_turn_is_held_only_and_stale_input_cannot_reactivate():
    d=Drive();d.input(['a'],2,10);assert d.step(.05,10)[1]>.0
    d.input([],3,10.1);assert d.step(.05,10.1)[1]==0
    assert not d.input(['a'],2,10.2)
    d.input(['d'],4,10.2);assert d.step(.05,10.2)[1]<0
    d.stop();assert (d.speed,d.angular)==(0,0)


def test_rotated_grid_and_unknown_goal():
    grid=Grid(np.array([[0,100],[-1,0]]),.5,[2,3,math.pi/2])
    x,y=grid.point(0,0);assert grid.cell(x,y)==(0,0);assert grid.free(x,y)
    assert not grid.free(*grid.point(0,1));assert not grid.free(*grid.point(1,0))
    with pytest.raises(ValueError):marker('unsafe',{'x':float('nan'),'y':0,'yaw':0})


def test_new_demo_starts_unknown_then_maps_and_homes():
    d=Demo();assert np.all(d.grid.data==-1)
    d.scan(0);assert d.grid.free(0,0);assert np.any(d.grid.data==100)
    d.plan({'x':0,'y':0,'yaw':math.pi/2})
    for _ in range(300):
        v,w,done=d.navigation();d.move(v,w,.05)
        if done:break
    assert done;assert abs(d.pose['yaw']-math.pi/2)<.13
    with pytest.raises(ValueError):d.plan({'x':4.5,'y':4.5,'yaw':0})


def test_marker_persistence_and_map_portability(tmp_path):
    d=Demo();d.scan(0);m=marker('충전 위치',d.pose,True)
    save_session(tmp_path,d.grid,[m],d.pose,'demo')
    assert (tmp_path/'map.pgm').exists()
    result=json.loads((tmp_path/'markers.json').read_text())
    assert result['markers'][0]['name']=='충전 위치';assert result['frame']=='map'


def test_engine_ownership_pause_and_fresh_session(tmp_path):
    e=Engine(True,tmp_path)
    try:
        e.start('pilot');limit=time.monotonic()+3
        while e.phase!='playing' and time.monotonic()<limit:time.sleep(.03)
        assert e.phase=='playing';assert len(e.markers)==1 and e.markers[0]['home']
        with pytest.raises(ValueError):e.input('other',['w'],1)
        for i in range(10):e.input('pilot',['w'],i);time.sleep(.05)
        assert e.snapshot()['actual']['linear']>0
        e.stop();time.sleep(.1);assert e.mode=='paused';assert e.snapshot()['actual']['linear']==0
        e.resume('new-pilot');e.input('new-pilot',[],1)
    finally:e.close()
    assert e.closed.is_set();assert (e.folder/'markers.json').exists()


def test_reverse_steering_is_car_like_and_rate_is_limited():
    d=Drive();d.input(['w','a'],1,0);_,left_forward=d.step(.05,0)
    assert 0<left_forward<=1.82
    d.stop();d.input(['s','a'],2,.1);_,left_reverse=d.step(.05,.1)
    assert -1.82<=left_reverse<0
    d.stop();d.input(['s','d'],3,.2);_,right_reverse=d.step(.05,.2)
    assert 0<right_reverse<=1.82
    d.input(['s'],4,.3);assert d.step(.05,.3)[1]==0


def test_save_failure_does_not_skip_cleanup(tmp_path,monkeypatch):
    e=Engine(True,tmp_path);e.start('pilot')
    until=time.monotonic()+3
    while e.phase!='playing' and time.monotonic()<until:time.sleep(.03)
    def fail():raise OSError('disk full fixture')
    monkeypatch.setattr(e,'persist',fail)
    e.close();assert e.closed.is_set();assert not e.thread.is_alive()
    assert any('저장 오류' in x['text'] for x in e.events)
    assert e.folder.exists()  # Keep the recovery draft if the final save fails.


def start_demo(tmp_path):
    e=Engine(True,tmp_path);e.start('pilot')
    until=time.monotonic()+3
    while (e.phase!='playing' or e.grid is None) and time.monotonic()<until:time.sleep(.03)
    assert e.phase=='playing' and e.grid is not None
    return e


def test_discard_removes_autosave_and_stops_without_touching_other_sessions(tmp_path):
    previous=tmp_path/'previous';previous.mkdir();(previous/'markers.json').write_text('previous session')
    e=start_demo(tmp_path)
    try:
        with e.lock:e.persist()
        draft=e.folder;assert (draft/'markers.json').exists()
        e.input('pilot',['w'],1)
    finally:e.close(save=False)
    assert e.closed.is_set() and not e.thread.is_alive()
    assert e.drive.speed==0 and e.drive.angular==0
    assert not draft.exists() and not (tmp_path/draft.name).exists()
    assert (previous/'markers.json').read_text()=='previous session'


def test_discard_preserves_last_explicit_save(tmp_path):
    e=start_demo(tmp_path)
    try:
        e.add_marker({'name':'저장한 위치'});e.commit()
        draft=e.folder;saved=tmp_path/draft.name
        snapshot=(saved/'markers.json').read_bytes()
        e.add_marker({'name':'저장하지 않은 위치'})
        assert len(json.loads((draft/'markers.json').read_text())['markers'])==3
    finally:e.close(save=False)
    assert not draft.exists()
    assert (saved/'markers.json').read_bytes()==snapshot
    assert (saved/'map.yaml').exists()


def test_save_and_quit_commits_latest_map_markers_and_logs(tmp_path):
    e=start_demo(tmp_path)
    try:
        e.add_marker({'name':'마지막 위치'})
        draft=e.folder;(draft/'mapping.log').write_text('session log')
    finally:e.close(save=True)
    assert not draft.exists() and e.folder==tmp_path/draft.name
    assert (e.folder/'mapping.log').read_text()=='session log'
    assert json.loads((e.folder/'markers.json').read_text())['markers'][-1]['name']=='마지막 위치'


def test_camera_loss_allows_manual_control_but_stale_lidar_still_stops(tmp_path):
    from types import SimpleNamespace
    e=Engine(True,tmp_path)
    ages={'scan':.02,'odom':.02,'tf':.02,'camera':120.}
    try:
        with e.lock:
            e.kind='robot';e.phase='playing';e.manual_profile='safe'
            e.bridge=SimpleNamespace(thread=SimpleNamespace(is_alive=lambda:True),ready=lambda:True,manual_ready=lambda p:True,ages=lambda:ages)
            assert e.health_issue()==''
            e.resume('pilot');e.input('pilot',['w'],1)
            assert e.drive.step(.05,time.monotonic())[0]>0
            ages['scan']=1.;assert e.health_issue()=='LiDAR 수신 지연 · 정지'
            with pytest.raises(ValueError,match='LiDAR'):e.resume('pilot')
            e.phase='lobby';e.bridge=None
    finally:
        e.phase='lobby';e.bridge=None;e.close(save=False)
