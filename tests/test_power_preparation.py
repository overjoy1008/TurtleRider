from types import SimpleNamespace
import pytest
import power_prepare
import robot_power


class Runtime:
    def __init__(self,fail=None):self.calls=[];self.fail=fail;self.off=False
    def stop_wheels(self):self.calls.append('stop')
    def stopped(self):return self.fail!='moving'
    def lock_wheels(self):
        self.calls.append('wheel-lock')
        if self.fail=='wheel-lock':raise RuntimeError('wheel stop not confirmed')
    def arm_off(self):self.calls.append('off-ramp');self.off=self.fail!='arm'
    def is_off(self):return self.off
    def wait(self,predicate,seconds,message):
        if not predicate():raise RuntimeError(message)
        self.calls.append('confirmed')


def test_supported_off_is_verified_before_any_process_is_stopped():
    runtime=Runtime();stages=[]
    power_prepare.prepare(runtime,True,stages.append)
    assert runtime.calls==['stop','confirmed','wheel-lock','off-ramp','confirmed','wheel-lock']
    assert stages[-1].startswith('4/5')


@pytest.mark.parametrize('failure,expected',[
    ('moving',['stop']),('wheel-lock',['stop','confirmed','wheel-lock']),
    ('arm',['stop','confirmed','wheel-lock','off-ramp'])])
def test_failed_stage_never_skips_ahead_to_off_or_process_cleanup(failure,expected):
    runtime=Runtime(failure)
    with pytest.raises(RuntimeError):power_prepare.prepare(runtime,True,lambda _:None)
    assert runtime.calls==expected


@pytest.mark.parametrize('prepare_fails',[False,True])
def test_os_power_request_only_follows_verified_preparation_and_ros_cleanup(tmp_path,monkeypatch,prepare_fails):
    monkeypatch.setattr(robot_power,'ROOT',tmp_path);order=[]
    monkeypatch.setattr(robot_power.subprocess,'run',lambda *args,**kwargs:SimpleNamespace(returncode=0))
    def prepare(*args):
        order.append('verified-off')
        if prepare_fails:raise RuntimeError('Off not verified')
    monkeypatch.setattr(robot_power,'_prepare',prepare)
    def execute(*args,**kwargs):
        order.append('os-power');return SimpleNamespace(returncode=0,stdout='POWER_ACCEPTED reboot',stderr='')
    ssh=SimpleNamespace(host='tb3-52',ip='10.0.0.52',execute=execute)
    if prepare_fails:
        with pytest.raises(RuntimeError):robot_power.request(ssh,'tb3-52','reboot',True,before_power=lambda:order.append('ros-cleanup'))
        assert order==['verified-off']
    else:
        robot_power.request(ssh,'tb3-52','reboot',True,before_power=lambda:order.append('ros-cleanup'))
        assert order==['verified-off','ros-cleanup','os-power']
