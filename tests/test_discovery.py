import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import engine as engine_module
import robot as robot_module
from discovery import number_profile,parse_robot_rows,prime_wifi_neighbours
from engine import Engine
from robot import SSH


def test_number_profile_resets_another_robots_cached_ip():
    old={'host':'tb3-52','user':'tb3-52','ip':'192.0.2.52','domain':82}
    assert number_profile('52',old)==old
    assert number_profile('53',old)=={'host':'tb3-53','user':'tb3-53','ip':'','domain':83}
    assert number_profile('1')['host']=='tb3-01'
    for invalid in ('',0,203,'52;echo hello','tb3-52',True):
        with pytest.raises(ValueError):number_profile(invalid)


def test_course_output_requires_exact_name_and_complete_valid_row():
    output='''이 PC: 198.51.100.174/23 (wlan0)
IP               NAME       MAC                 NOTE
192.0.2.49      tb3-49     02:00:00:00:00:6c
192.0.2.52      tb3-52     02:00:00:00:00:69   전에 접속한 로봇
198.51.100.71      tb3-52     02:00:00:00:00:69
192.0.2.52      tb3-52     02:00:00:00:00:69
999.2.161.52     tb3-52     02:00:00:00:00:69
192.0.2.53      tb3-520    02:00:00:00:00:70
  192.0.2.54 tb3-52
'''
    assert [r['ip'] for r in parse_robot_rows(output,'tb3-52')]==['192.0.2.52','198.51.100.71']
    assert parse_robot_rows(output,'tb3')==[]


def test_discovery_invokes_course_script_with_exact_number(monkeypatch):
    calls=[];stages=[]
    class Process:
        def __init__(self,args,**kwargs):calls.append(args)
        def communicate(self,timeout=60):return '192.0.2.52 tb3-52 02:00:00:00:00:69\n',''
    monkeypatch.setattr(robot_module,'discovery_script',lambda:Path('/course/find_robot.sh'))
    monkeypatch.setattr(robot_module.subprocess,'Popen',Process)
    ssh=SSH()
    assert ssh.discover('tb3-52',lambda *args:stages.append(args))=='192.0.2.52'
    assert calls==[['bash','/course/find_robot.sh','tb3-52']]
    assert stages[-1][1]['status']=='found'


def test_connect_does_not_trust_an_open_port_at_a_stale_cached_ip(monkeypatch):
    calls=[]
    monkeypatch.setattr(robot_module,'interfaces',lambda:[])
    monkeypatch.setattr(SSH,'port_open',lambda *args:pytest.fail('Cached IP probing must not skip appendix discovery'))
    monkeypatch.setattr(SSH,'discover',lambda self,host,stage,wifi=None:'192.0.2.57')
    monkeypatch.setattr(robot_module,'run',lambda *args,**kwargs:SimpleNamespace(returncode=0,stdout='',stderr=''))
    class Process:
        returncode=0
        def __init__(self,args,**kwargs):calls.append(args)
        def communicate(self,timeout):return '',''
    monkeypatch.setattr(robot_module.subprocess,'Popen',Process)
    ssh=SSH();ssh.execute=lambda *args:SimpleNamespace(stdout='tb3-52\n')
    ssh.connect('tb3-52','tb3-52','198.51.100.128',lambda *args:None)
    assert ssh.ip=='192.0.2.57' and calls[0][-1]=='tb3-52@192.0.2.57'


def test_failed_appendix_search_never_falls_back_to_old_ip_or_local(monkeypatch):
    monkeypatch.setattr(robot_module,'interfaces',lambda:[])
    monkeypatch.setattr(SSH,'discover',lambda *args:None)
    monkeypatch.setattr(robot_module.subprocess,'Popen',lambda *args,**kwargs:pytest.fail('SSH must not connect after failed name search'))
    with pytest.raises(ValueError,match='find_robot.sh'):
        SSH().connect('tb3-52','tb3-52','198.51.100.128',lambda *args:None)


def test_icmp_fallback_stays_within_wifi_and_bounds_scan():
    visited=[]
    prime_wifi_neighbours('203.0.113.2/30',visited.append)
    assert visited==['203.0.113.1']
    with pytest.raises(ValueError):prime_wifi_neighbours('198.51.100.174/16',visited.append)


def test_canceled_search_cannot_start_later(monkeypatch):
    monkeypatch.setattr(robot_module,'discovery_script',lambda:Path('/course/find_robot.sh'))
    monkeypatch.setattr(robot_module.subprocess,'Popen',lambda *a,**k:pytest.fail('Canceled search was launched'))
    ssh=SSH();ssh.close()
    with pytest.raises(ValueError,match='취소'):ssh.discover('tb3-52',lambda *args:None)


def test_number_change_ignores_old_inflight_results(tmp_path,monkeypatch):
    started=threading.Event();release=threading.Event()
    class FakeSSH:
        ip=''
        def close(self):pass
        def connect(self,host,user,ip,stage,refresh=False):
            if host=='tb3-52':started.set();release.wait(2)
            self.ip='192.0.2.'+host.split('-')[1]
            stage('verified',{'host':host,'ip':self.ip,'user':user})
    monkeypatch.setattr(engine_module,'ROOT',tmp_path);monkeypatch.setattr(engine_module,'SSH',FakeSSH)
    monkeypatch.setattr(engine_module,'interfaces',lambda:[])
    e=Engine(False,tmp_path)
    try:
        e.configure_robot('52');assert started.wait(1)
        e.configure_robot('53')
        deadline=time.monotonic()+2
        while not e.connected and time.monotonic()<deadline:time.sleep(.01)
        release.set();time.sleep(.06)
        assert e.connected and e.profile['host']=='tb3-53' and e.profile['ip']=='192.0.2.53'
        assert e.snapshot()['robot_number']==53 and e.profile['domain']==83
    finally:release.set();e.close(save=False)


def test_demo_to_different_robot_uses_its_native_zero_and_fresh_ip(tmp_path,monkeypatch):
    seen=[]
    class FakeSSH:
        def close(self):pass
        def connect(self,host,user,ip,stage,refresh=False):
            seen.append((host,user,ip))
            self.ip='192.0.2.'+str(int(host.split('-')[1]))
            stage('address',self.ip)
            stage('verified',dict(host=host,ip=self.ip,user=user))
    monkeypatch.setattr(engine_module,'ROOT',tmp_path)
    monkeypatch.setattr(engine_module,'SSH',FakeSSH)
    monkeypatch.setattr(engine_module,'interfaces',lambda:[])
    monkeypatch.setattr(engine_module,'arm_installed',lambda ssh:True)
    monkeypatch.setattr(engine_module,'prepare_arm_controller',lambda ssh,progress:'calibrated-52')
    e=Engine(True,tmp_path)
    try:
        assert e.snapshot()['robot_number'] is None
        for number,zero in ((52,180),(7,0),(152,0)):
            e.configure_robot(number)
            deadline=time.monotonic()+2
            while (not e.connected or e.arm_preparation['busy']) and time.monotonic()<deadline:time.sleep(.01)
            state=e.snapshot()
            assert state['connected'] and not e.manipulator.demo
            assert state['connection']['verified']['host']==f'tb3-{number:02d}'
            assert state['connection']['address']==f'192.0.2.{number}'
            assert state['profile']['domain']==30+number
            assert state['manipulator']['zero_cw_deg']==zero
            assert bool(e.arm_workspace)==(number==52)
            assert not state['manipulator']['feedback_valid']
        assert all(host==user and not ip for host,user,ip in seen) and len(seen)==3
    finally:e.close(save=False)
