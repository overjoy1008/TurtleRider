"""System check tests use only temporary files, simulated SSH and an inert package manager."""
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import threading
import time

import pytest

import engine
from tools import robot_setup as setup, setup_files as files, setup_host as host


def test_installer_cancels_before_downloading_or_elevating(monkeypatch):
    monkeypatch.setattr(host,'supported',lambda:True)
    monkeypatch.setattr('builtins.input',lambda _: 'n')
    monkeypatch.setattr(host,'run',lambda *_:pytest.fail('No sudo'))
    monkeypatch.setattr(host,'configure_source',lambda:pytest.fail('No download'))
    assert host.install('', ['ros-jazzy-ros-base'],True)==2


@pytest.mark.parametrize('bad_host,active,invalid',[(True,False,False),(False,True,False),(False,False,True)])
def test_robot_rejects_wrong_target_active_services_and_unknown_packages(monkeypatch,bad_host,active,invalid):
    monkeypatch.setattr(host,'supported',lambda:True)
    monkeypatch.setattr(host.socket,'gethostname',lambda:'tb3-10' if bad_host else 'tb3-07')
    monkeypatch.setattr(host,'robot_active',lambda:active)
    monkeypatch.setattr('builtins.input',lambda _:pytest.fail('No install prompt'))
    with pytest.raises((ValueError,RuntimeError)):
        host.install('tb3-07',['unrelated' if invalid else 'ros-jazzy-camera-ros'],False)


def test_robot_no_unrequested_repo_changes_or_dependency_upgrades(monkeypatch):
    pkg='ros-jazzy-camera-ros'
    calls=[]
    monkeypatch.setattr(host,'supported',lambda:True)
    monkeypatch.setattr(host.socket,'gethostname',lambda:'tb3-07')
    monkeypatch.setattr(host,'robot_active',lambda:False)
    monkeypatch.setattr(host,'plan',lambda names:dict(packages=names,repository=True))
    monkeypatch.setattr('builtins.input',lambda _: 'y')
    monkeypatch.setattr(host,'configure_source',lambda:calls.append('source'))
    monkeypatch.setattr(host,'run',lambda cmd:calls.append(cmd))
    monkeypatch.setattr(host,'policy',lambda names:({pkg},set()))
    with pytest.raises(RuntimeError,match='Repository'):
        host.install('tb3-07',[pkg],False)
    assert calls==[]
    monkeypatch.setattr(host.subprocess,'check_output',lambda *a,**kw:'universe\nInst existing [1] (2 Ubuntu)')
    with pytest.raises(RuntimeError,match='installed software'):host.install('tb3-07',[pkg],True)
    assert calls[0]=='source' and len(calls)==2 and 'update' in calls[-1]
    monkeypatch.setattr(host.subprocess,'check_output',lambda *a,**kw:'universe\nInst new (1 Ubuntu)')
    assert host.install('tb3-07',[pkg],True)==0
    assert calls[-1][-1]==pkg and '--no-upgrade' in calls[-1] and '--no-remove' in calls[-1]


def test_bad_repository_digest_never_installs(monkeypatch):
    monkeypatch.setattr(host.urllib.request,'urlopen',lambda *a,**kw:BytesIO(b'changed'))
    monkeypatch.setattr(host,'run',lambda *_:pytest.fail('No dpkg invocation'))
    with pytest.raises(RuntimeError,match='verification'):host.configure_source()


def test_code_restoration_does_not_replace_files_or_follow_links(tmp_path,monkeypatch):
    code=(files.ROOT/'manual.launch.py').read_bytes()
    monkeypatch.setattr(files,'ROOT',tmp_path)
    before=tmp_path/'manipulator.launch.py'
    before.write_text('teacher changes')
    monkeypatch.setattr(files.urllib.request,'urlopen',lambda *a,**kw:BytesIO(b'wrong'))
    with pytest.raises(ValueError,match='verification'):files.recover(['manual.launch.py'])
    assert not (tmp_path/'manual.launch.py').exists()
    monkeypatch.setattr(files.urllib.request,'urlopen',lambda *a,**kw:BytesIO(code))
    files.recover(['manual.launch.py','manipulator.launch.py'])
    assert before.read_text()=='teacher changes' and (tmp_path/'manual.launch.py').read_bytes()==code
    (tmp_path/'tools').symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises(ValueError):files.recover(['tools/find_robot.sh'])
    with pytest.raises(ValueError):files.recover(['../different.py'])


def test_terminal_reuses_verified_session_without_fallback(monkeypatch):
    calls=[]
    ssh=SimpleNamespace(host='tb3-07',user='tb3-07',ip='192.0.2.1',closed=threading.Event(),socket='test-socket')
    monkeypatch.setattr(setup,'terminal_command',lambda:['terminal','--wait','--'])
    monkeypatch.setattr(setup.subprocess,'call',lambda cmd,**kw:calls.append(cmd) or 0)
    with pytest.raises(ValueError):setup.install_terminal(['unexpected'],False,ssh)
    assert setup.install_terminal(['ros-jazzy-camera-ros'],False,ssh)==0
    command=calls[0]
    assert '-tt' in command and 'test-socket' in command and 'ProxyCommand=/bin/false' in command
    assert 'StrictHostKeyChecking=yes' in command and 'BatchMode=yes' in command
    ssh.closed.set()
    with pytest.raises(ValueError):setup.install_terminal(['ros-jazzy-camera-ros'],False,ssh)
    assert len(calls)==1


def finish(robot):
    until=time.monotonic()+2
    while robot.phase in ('installing','inspecting') and time.monotonic()<until:time.sleep(.01)
    assert robot.phase=='lobby'


def test_scan_and_repair_without_pc_ros_config_writes_drive_or_auto_connect(monkeypatch,tmp_path):
    calls=[]
    class SSH:
        host=''
        def __init__(self):self.closed=threading.Event()
        def close(self):self.closed.set()
        def connect(self,host,user,ip,stage):
            self.host=host
            calls.append('auth')
            stage('verified',None)
    monkeypatch.setattr(engine,'SSH',SSH)
    monkeypatch.setattr(engine,'interfaces',lambda:[])
    monkeypatch.setattr(engine.Engine,'loop',lambda self:None)
    monkeypatch.setattr(engine,'prepare_arm_controller',lambda *a:pytest.fail('No controller changes'))
    pkg='ros-jazzy-coin-d4-driver'
    def probe(ssh,arm):
        calls.append('probe')
        ready='installed' in calls
        return dict(status='ready' if ready else 'missing',host=ssh.host,groups=[],
                    packages=[] if ready else [pkg],install=not ready,optional=[],repository=False)
    monkeypatch.setattr(engine,'check_remote',probe)
    def install(packages,repository,ssh):
        assert packages==[pkg] and ssh.host=='tb3-07'
        calls.append('installed')
        return 0
    monkeypatch.setattr(engine,'install_terminal',install)
    pc=setup.RobotSetup()
    pc._set('missing',['ros-jazzy-ros-base'],'Missing ROS')
    robot=engine.Engine(True,data_root=tmp_path,robot_setup=pc)
    try:
        with pytest.raises(ValueError):robot.inspect_robot(7,install=True)
        robot.inspect_robot(7)
        finish(robot)
        with pytest.raises(ValueError):robot.inspect_robot(8,install=True)
        with pytest.raises(ValueError):robot.inspect_robot(7,install=True,optional=True)
        robot.inspect_robot(7,install=True)
        finish(robot)
        assert calls==['auth','probe','probe','installed','probe']
        assert robot.connection['software']['status']=='ready'
        assert robot.kind=='demo' and not robot.auto_connect and not robot.folder
        assert not (tmp_path/'config.json').exists()
        robot.phase='playing'
        with pytest.raises(ValueError):robot.inspect_robot(7)
        with pytest.raises(ValueError):robot.check_setup()
        robot.phase='lobby'
        robot.select_demo()
        assert not robot.connection['software']
    finally:robot.close()


def test_optional_packages_are_never_in_drive_repair(monkeypatch):
    monkeypatch.setattr(setup,'terminal_command',lambda:['terminal'])
    groups=[host.group('Base','ok',['base'],['required']),host.group('Camera','ok',['cam'],['cam'],True)]
    plan=dict(packages=['required','cam'],repository=True,supported=True,existing=[])
    result=setup.report(groups,plan)
    assert result['install'] and result['install_optional']
    assert result['packages']==['required'] and result['optional']==['cam']
    busy=setup.report(groups,plan,True)
    assert not busy['install'] and not busy['install_optional']
