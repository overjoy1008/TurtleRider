import json
import time
from types import SimpleNamespace
import pytest

from engine import Engine
from remote_control import RemoteControl,PROTOCOL


def state(epoch=1,owner=2,buttons=1,mode=2):
    return dict(protocol=PROTOCOL,valid=True,epoch=epoch,owner=owner,buttons=buttons,mode=mode)


def test_a_held_keyboard_key_cannot_automatically_reclaim_after_rc_takeover():
    remote=RemoteControl();remote.observe_keys({'w'});assert remote.update(state(),now=10)
    assert not remote.request_claim({'w'},now=10.1)
    assert not remote.request_claim(set(),now=10.2)
    remote.update(state(buttons=0),now=10.3)
    assert remote.request_claim({'w'},now=10.4)
    assert not remote.update(state(buttons=0),now=10.5)
    assert remote.claim_requested
    assert remote.update(state(epoch=2,owner=3,buttons=256),now=10.6)
    assert not remote.claim_requested and not remote.request_claim({'w'},now=10.7)


def test_explicit_claim_requires_fresh_released_rc_buttons():
    remote=RemoteControl();remote.update(state(owner=3,buttons=256),now=10)
    assert not remote.request_claim([],now=10.1,explicit=True)
    remote.update(state(owner=3,buttons=0),now=10.2)
    assert remote.request_claim([],now=10.3,explicit=True)
    assert not remote.request_claim([],now=20,explicit=True)


def test_first_keypress_claims_released_stationary_remote_without_extra_cycle():
    remote=RemoteControl();remote.update(state(buttons=0),now=10)
    assert remote.request_claim({'w'},now=10.01,stopped=True)
    remote=RemoteControl();remote.update(state(buttons=0),now=10)
    assert not remote.request_claim({'w'},now=10.01,stopped=False)


def test_new_keypress_is_not_lost_while_waiting_for_the_last_rc_packet_to_expire():
    remote=RemoteControl();remote.update(state(owner=3,buttons=1),now=10)
    assert not remote.request_claim({'w'},now=10.01,stopped=True)
    remote.update(state(owner=3,buttons=0),now=10.5)
    assert remote.request_claim({'w'},now=10.51,stopped=True)


def test_named_profiles_default_to_rider_and_keep_ros_separate_from_owner():
    remote=RemoteControl();assert remote.snapshot()['mode_name']=='Rider'
    remote.update(state(mode=1,owner=2),now=10)
    assert remote.snapshot(now=10)['mode_name']=='ROS'
    assert remote.snapshot(now=10)['owner']=='remote'
    remote.update(state(mode=2,owner=1),now=11)
    assert remote.snapshot(now=11)['mode_name']=='Rider'
    assert remote.snapshot(now=11)['owner']=='ros'


def test_remote_takeover_cancels_navigation_and_never_sends_an_rc_stop(tmp_path):
    engine=Engine(True,tmp_path);calls=[]
    class Bridge:
        last_output=(0.,0.)
        def command(self,*args,**kwargs):calls.append(('command',args))
        def request_soft_stop(self,*args):calls.append(('soft',args))
        def clear_outputs(self):calls.append(('clear',))
        def cancel(self):calls.append(('cancel',))
        def stop_drive(self):calls.append(('rc_stop',))
        def claim_drive(self,epoch):calls.append(('claim',epoch))
    try:
        with engine.lock:
            engine.kind='robot';engine.phase='playing';engine.pilot='pilot';engine.bridge=Bridge()
            engine.mode='navigation';engine.navigation['active']=True;engine.goal_in_flight=True;engine.retry_target={'id':'old'}
            engine.manipulator.phase='engaging';engine.manipulator.torque=1
            engine.update_remote_control(state())
            assert engine.manipulator.phase=='engaging' # Wheel takeover never cancels a torque ramp.
            engine.manipulator.phase='off';engine.manipulator.torque=0
            assert engine.retry_target is None and ('cancel',) in calls
            assert not any(row[0]=='rc_stop' for row in calls)
            engine.update_remote_control(state(buttons=0))
            engine.input('pilot',['w'],1,time.time())
            assert ('claim',1) in calls
            engine.input('pilot',[],2,time.time());engine.input('pilot',['w'],3,time.time())
            assert ('claim',1) in calls and engine.drive.speed==0
            engine.stop('R · 정지')
            assert ('rc_stop',) in calls
            engine.bridge=None;engine.phase='lobby';engine.navigation['active']=False
    finally:engine.close(save=False)


@pytest.mark.parametrize('release_before_ack',[False,True])
def test_keyboard_claim_preserves_first_key_until_hardware_ack(tmp_path,release_before_ack):
    e=Engine(True,tmp_path);claims=[]
    try:
        with e.lock:
            e.phase='playing';e.pilot='pilot';e.mode='paused'
            e.bridge=SimpleNamespace(claim_drive=lambda epoch:claims.append(epoch))
            e.remote_control.update(state(owner=3,buttons=0))
            e.input('pilot',['w'],1,time.time())
            assert claims==[1] and not e.drive.keys and e.control_source()=='controller'
            if release_before_ack:e.input('pilot',[],2,time.time())
            e.update_remote_control(state(owner=1,buttons=0))
            assert e.control_source()=='keyboard' and e.mode=='manual'
            assert e.drive.keys==frozenset() if release_before_ack else e.drive.keys==frozenset({'w'})
            e.bridge=None;e.phase='lobby'
    finally:e.bridge=None;e.close(save=False)


def test_control_indicator_follows_real_owner_and_navigation_not_pressed_keys(tmp_path):
    e=Engine(True,tmp_path)
    try:
        with e.lock:
            assert e.snapshot()['control_source']=='keyboard'
            e.navigation['active']=True;e.mode='navigation'
            assert e.snapshot()['control_source']=='auto'
            e.remote_control.update(state(owner=2,buttons=0))
            assert e.snapshot()['control_source']=='controller'
            e.remote_control.update(state(owner=3,buttons=0))
            assert e.snapshot()['control_source']=='controller'
            e.navigation['active']=False;e.mode='paused';e.remote_control.update(state(owner=1,buttons=0))
            assert e.snapshot()['control_source']=='keyboard'
    finally:e.close(save=False)


def test_invalid_telemetry_cannot_return_pc_ownership():
    remote=RemoteControl();remote.update(state())
    remote.update(dict(state(owner=1),valid=False))
    assert remote.owner==2 and not remote.valid


def test_running_old_plugin_is_not_reused_for_rc_control(tmp_path,monkeypatch):
    import manipulator
    monkeypatch.setattr(manipulator,'installed',lambda _:True)
    config=manipulator.robot_config('tb3-52')
    active={'domain':'82','managed':'1','rest':','.join(map(str,config['supported_pose'])),
            'rest_gripper':str(config['supported_gripper_percent']),'workspace':'old-build'}
    ssh=SimpleNamespace(execute=lambda *args:SimpleNamespace(returncode=0,stdout=json.dumps([active])))
    with pytest.raises(ValueError,match='교체할 수 있는 기존 TurtleRider 제어기가 아닙니다'):
        manipulator.prepare_remote(ssh,'tb3-52',82,tmp_path,workspace='new-build')
    active['workspace']='new-build'
    assert manipulator.prepare_remote(ssh,'tb3-52',82,tmp_path,workspace='new-build') is None
