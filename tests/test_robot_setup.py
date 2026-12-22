"""Offline checks of first-run setup. No apt transaction, SSH or ROS node."""
import json
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import time

import pytest

import engine
import manipulator_build
from tools import dependencies
from tools import robot_setup as setup


def test_workspace_is_resolved_before_suggesting_apt(monkeypatch, tmp_path):
    monkeypatch.setenv('ROS_DISTRO', 'jazzy')
    monkeypatch.setattr(setup.shutil, 'which', lambda cmd: '/usr/bin/'+cmd)
    monkeypatch.setattr(setup, 'IMPORTS', {})
    monkeypatch.setattr(setup, 'cartographer_files', lambda:True)
    def prefix(name):
        if name=='nav2_bringup':
            raise LookupError(name)
        return str(tmp_path/name)
    monkeypatch.setitem(sys.modules,'ament_index_python.packages',SimpleNamespace(get_package_prefix=prefix))
    for name, files in setup.RESOURCES.items():
        for file in files:
            path=tmp_path/name/file
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()
    (tmp_path/'turtlebot3_navigation2/share/turtlebot3_navigation2/param/waffle_pi.yaml').unlink()
    assert set(setup.missing_pc()) == {'ros-jazzy-nav2-bringup', 'ros-jazzy-navigation2',
                                      'ros-jazzy-turtlebot3-navigation2'}


def test_no_ros_install_or_probe_for_demo_check(monkeypatch):
    monkeypatch.setattr(setup,'missing_pc',lambda:pytest.fail('Demo must work without ROS'))
    monkeypatch.setattr(dependencies,'missing',lambda opts:[])
    monkeypatch.setattr(setup.subprocess,'call',lambda *a:pytest.fail('check is read-only'))
    assert setup.check_cli(['--demo','--check'])==0
    monkeypatch.setattr(dependencies,'recording_problem',lambda:'No browser')
    assert setup.check_cli(['--demo','--check','--record'])==1


def test_no_repository_and_installed_but_broken_overlay(monkeypatch):
    name='ros-jazzy-cartographer-ros'
    result=SimpleNamespace(stdout='',returncode=0)
    monkeypatch.setattr(setup.subprocess,'run',lambda *a,**kw:result)
    assert 'repository' in setup.installable([name])
    result.stdout=name+':\n  Installed: 2.0\n  Candidate: 2.0\n'
    assert 'workspace' in setup.installable([name])
    result.stdout=name+':\n  Installed: (none)\n  Candidate: 2.0\n'
    monkeypatch.setattr(Path,'is_file',lambda path:True)
    assert setup.installable([name])==''


@pytest.mark.parametrize('confirm,apt,status',[(1,0,'missing'),(0,100,'missing'),(0,0,'restart')])
def test_install_uses_only_remaining_local_packages(monkeypatch,confirm,apt,status):
    instance=setup.RobotSetup()
    with pytest.raises(ValueError):instance.begin(install=True)
    missing=['ros-jazzy-cartographer-ros','ros-jazzy-nav2-bringup']
    monkeypatch.setattr(setup,'missing_pc',lambda:missing.copy())
    monkeypatch.setattr(setup,'installable',lambda packages:'')
    calls=[]
    monkeypatch.setattr(setup.subprocess,'call',lambda cmd:calls.append(cmd) or (confirm if len(calls)==1 else apt))
    instance._work(False,[])
    assert not calls and instance.snapshot()['install']
    first=instance.snapshot()['packages']
    missing.pop()
    instance._work(True,first)
    assert calls[0][0]=='/usr/bin/zenity'
    assert instance.snapshot()['status']==status
    if confirm:assert len(calls)==1
    else:assert calls[1]==['/usr/bin/pkexec',*dependencies.apt_command(missing)]
    with pytest.raises(ValueError):instance.require_ready()


def test_automatic_reconnect_waits_for_setup_without_touching_config(monkeypatch,tmp_path):
    config=tmp_path/'config.json'
    config.write_text(json.dumps({'host':'tb3-07','user':'tb3-07','domain':37}))
    before=config.read_bytes()
    monkeypatch.setattr(engine,'interfaces',lambda:[])
    monkeypatch.setattr(engine.Engine,'loop',lambda self:None)
    setup_state=setup.RobotSetup()
    robot=engine.Engine(False,data_root=tmp_path,auto_connect=True,robot_setup=setup_state)
    calls=[]
    monkeypatch.setattr(robot,'connect',lambda *args,**kw:calls.append(args))
    try:
        robot.connection_tick(time.monotonic())
        with pytest.raises(ValueError):robot.configure_robot(52)
        assert not calls and config.read_bytes()==before
        setup_state._set('ready',[],'')
        robot.connection_tick(time.monotonic())
        assert len(calls)==1 and calls[0][0]['host']=='tb3-07'
    finally:robot.close()


def test_missing_robot_packages_do_not_start_or_repeat_ssh(monkeypatch,tmp_path):
    calls=[]
    class SSH:
        ip='192.0.2.7'
        def close(self):pass
        def connect(self,*args,**kwargs):calls.append('connect')
        def execute(self,cmd,timeout):
            assert 'coin_d4_driver' in cmd and 'turtlebot3_node' in cmd
            assert 'controller_manager' not in cmd.split('for name in ')[1].split(':')[0]
            assert not any(word in cmd for word in ['sudo','reboot','ros2 launch','/dev/tty','colcon build'])
            calls.append('check')
            return SimpleNamespace(returncode=42,stdout='Missing: coin_d4_driver\n')
    monkeypatch.setattr(engine,'SSH',SSH)
    monkeypatch.setattr(engine,'interfaces',lambda:[])
    check=setup.RobotSetup()
    check._set('ready',[],'')
    robot=engine.Engine(False,data_root=tmp_path,robot_setup=check)
    try:
        robot.configure_robot(7)
        end=time.monotonic()+2
        while robot.phase!='error' and time.monotonic()<end:time.sleep(.02)
        assert robot.phase=='error' and 'coin_d4_driver' in robot.connection['stage']
        robot.connection_tick(time.monotonic()+100)
        assert not robot.auto_connect and not robot.connected and calls==['connect','check']
        assert not robot.folder
    finally:robot.close()


def test_arm_requires_build_tools_only_for_new_controller(monkeypatch):
    def execute(cmd,timeout):
        if 'ready.sha256' in cmd:return SimpleNamespace(stdout='')
        assert 'command -v' in cmd
        return SimpleNamespace(returncode=0,stdout='colcon\n')
    monkeypatch.setattr(manipulator_build.subprocess,'run',lambda *args,**kwargs:pytest.fail('No upload'))
    with pytest.raises(ValueError,match='colcon'):
        manipulator_build.ensure(SimpleNamespace(execute=execute))


def test_recording_needs_browser_and_mp4_encoder(monkeypatch):
    monkeypatch.setattr(dependencies,'browser',lambda:None)
    assert 'Chrome' in dependencies.recording_problem()
    monkeypatch.setattr(dependencies,'browser',lambda:'chromium')
    monkeypatch.setattr(dependencies.shutil,'which',lambda _:sys.executable)
    result=SimpleNamespace(returncode=0,stdout=' V..... libx264rgb')
    monkeypatch.setattr(subprocess,'run',lambda *a,**kwargs:result)
    assert 'libx264' in dependencies.recording_problem()
    result.stdout=' V..... libx264 H.264'
    monkeypatch.setattr(dependencies.shutil,'disk_usage', lambda path:SimpleNamespace(free=1024**3))
    assert not dependencies.recording_problem()
    monkeypatch.setattr(dependencies.shutil,'disk_usage', lambda path:SimpleNamespace(free=1024**3-1))
    assert '1 GB' in dependencies.recording_problem()

def test_unusable_turtlebot_configuration_is_caught_before_connecting(monkeypatch,tmp_path):
    monkeypatch.setitem(sys.modules,'ament_index_python.packages',
        SimpleNamespace(get_package_share_directory=lambda name:str(tmp_path)))
    (tmp_path/'config').mkdir()
    (tmp_path/'param').mkdir()
    lua=tmp_path/'config/turtlebot3_lds_2d.lua'
    nav=tmp_path/'param/waffle_pi.yaml'
    lua.write_text('-- file was truncated')
    assert 'lua' in setup.configuration_problem()
    lua.write_text('return options')
    nav.write_text('planner_server: [')
    assert 'waffle_pi.yaml' in setup.configuration_problem()
    config={name:{'ros__parameters':{}} for name in (
        'planner_server','controller_server','collision_monitor','velocity_smoother','behavior_server')}
    config['local_costmap']={'local_costmap':{'ros__parameters':{}}}
    config['planner_server']['ros__parameters']['GridBased']={}
    nav.write_text(json.dumps(config))
    assert 'waffle_pi.yaml' in setup.configuration_problem()
    config['controller_server']['ros__parameters']['FollowPath']={}
    nav.write_text(json.dumps(config))
    assert not setup.configuration_problem()


@pytest.mark.parametrize('arm',[False,True])
def test_robot_software_probe_runs_offline_with_optional_camera(monkeypatch,tmp_path,arm):
    # Exercise the actual shell probe against an isolated, synthetic ament index.
    workspace=tmp_path/'turtlebot3_ws'
    (workspace/'install').mkdir(parents=True)
    (workspace/'install/setup.bash').write_text('true')
    (tmp_path/'setup.bash').write_text('true')
    (tmp_path/'ros2').touch(mode=0o755)
    module=tmp_path/'ament_index_python'
    module.mkdir()
    (module/'__init__.py').touch()
    (module/'packages.py').write_text("""
from pathlib import Path
def get_package_share_directory(name):
    if name in ('camera_ros','compressed_image_transport'):
        raise LookupError(name)
    return str(Path.home()/name)
""")
    for path in ['turtlebot3_bringup/launch/robot.launch.py','turtlebot3_bringup/launch/camera.launch.py',
                 'coin_d4_driver/launch/single_lidar_node.launch.py',
                 'turtlebot3_manipulation_description/urdf/turtlebot3_manipulation.urdf.xacro',
                 'turtlebot3_ws/src/turtlebot3_manipulation_bringup/config/hardware_controller_manager.yaml']:
        file=tmp_path/path
        file.parent.mkdir(parents=True,exist_ok=True)
        file.touch()
    def execute(cmd,timeout):
        import shlex
        args=shlex.split(cmd)
        assert args[:2]==['bash','-c']
        assert ('joint_trajectory_controller' in args[2])==arm
        assert ('turtlebot3_node' in args[2])!=arm
        args[2]=args[2].replace('/opt/ros/jazzy/setup.bash','"$HOME/setup.bash"')
        return subprocess.run(args,cwd=tmp_path,timeout=timeout,capture_output=True,text=True,
            env={'HOME':str(tmp_path),'PATH':str(tmp_path)+':/usr/bin:/bin','PYTHONNOUSERSITE':'1'})
    ssh=SimpleNamespace(execute=execute)
    assert setup.check_remote(ssh,arm)=='Camera setup: camera_ros, compressed_image_transport'
    (tmp_path/'coin_d4_driver/launch/single_lidar_node.launch.py').unlink()
    with pytest.raises(setup.RobotPrerequisiteError,match='coin_d4_driver'):
        setup.check_remote(ssh,arm)


def test_interrupted_ssh_probe_is_not_a_missing_package():
    ssh=SimpleNamespace(execute=lambda cmd,timeout:SimpleNamespace(returncode=255,stdout=''))
    with pytest.raises(ValueError,match='SSH') as err:
        setup.check_remote(ssh,False)
    assert not isinstance(err.value,setup.RobotPrerequisiteError)
