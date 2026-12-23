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
    monkeypatch.setattr(robot_power,'authorize',lambda ssh,host:order.append('auth') or '')
    monkeypatch.setattr(robot_power,'_prepare',prepare)
    def execute(*args,**kwargs):
        order.append('os-power');return SimpleNamespace(returncode=0,stdout='POWER_ACCEPTED reboot',stderr='')
    ssh=SimpleNamespace(host='tb3-52',ip='10.0.0.52',execute=execute)
    if prepare_fails:
        with pytest.raises(RuntimeError):robot_power.request(ssh,'tb3-52','reboot',True,before_power=lambda:order.append('ros-cleanup'))
        assert order==['auth','verified-off']
    else:
        robot_power.request(ssh,'tb3-52','reboot',True,before_power=lambda:order.append('ros-cleanup'))
        assert order==['auth','verified-off','ros-cleanup','os-power']


def test_robot_sudo_prompt_uses_only_stdin_and_the_verified_host(monkeypatch):
    prompts=[];calls=[]
    def execute(command,timeout,input):
        assert 'sample-secret' not in command and '--on-active' not in command
        calls.append((command,input))
        return SimpleNamespace(returncode=int(not input))
    monkeypatch.setattr(robot_power,'_prompt_admin',lambda host:prompts.append(host) or 'sample-secret')
    ssh=SimpleNamespace(host='tb3-07',ip='192.0.2.7',execute=execute)
    assert robot_power.authorize(ssh,'tb3-07')=='sample-secret'
    assert prompts==['tb3-07']
    assert [data for _,data in calls]==['','sample-secret\n','sample-secret\n']
    assert 'sudo -n -k' in calls[0][0] and '-l -- /usr/bin/systemd-run' in calls[-1][0]
    with pytest.raises(RuntimeError,match='identity'):robot_power.authorize(ssh,'tb3-08')
    assert len(calls)==3


@pytest.mark.parametrize('code,reason',[(1,'authentication'),(42,'identity'),(43,'tools'),(255,'SSH')])
def test_sudo_rejection_does_not_prepare_or_power_off(monkeypatch,code,reason):
    monkeypatch.setattr(robot_power.subprocess,'run',lambda *a,**kw:SimpleNamespace(returncode=0))
    monkeypatch.setattr(robot_power,'_prompt_admin',lambda host:'invalid' if code==1 else pytest.fail('No prompt'))
    monkeypatch.setattr(robot_power,'_prepare',lambda *a:pytest.fail('No preparation on rejection'))
    def execute(cmd,timeout,input):
        assert '--on-active' not in cmd
        return SimpleNamespace(returncode=code)
    ssh=SimpleNamespace(host='tb3-52',ip='192.0.2.52',execute=execute)
    with pytest.raises(RuntimeError,match=reason):
        robot_power.request(ssh,ssh.host,'reboot',True,before_power=lambda:pytest.fail('No cleanup'))


def test_sudo_cancel_and_passwordless_accounts(monkeypatch):
    monkeypatch.setattr(robot_power.subprocess,'run',lambda *a,**kw:SimpleNamespace(returncode=1,stdout=''))
    ssh=SimpleNamespace(host='tb3-52',ip='192.0.2.52',execute=lambda *a,**kw:SimpleNamespace(returncode=1))
    with pytest.raises(RuntimeError,match='canceled'):robot_power.authorize(ssh,ssh.host)
    ssh.execute=lambda *a,**kw:SimpleNamespace(returncode=0)
    assert robot_power.authorize(ssh,ssh.host)==''
