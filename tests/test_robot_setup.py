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
    monkeypatch.setattr(setup.host,'supported',lambda:True)
    monkeypatch.setattr(setup.host,'needs_source',lambda missing,available:bool(set(missing)-available))
    monkeypatch.setattr(setup.subprocess,'run',lambda *a,**kw:result)
    assert setup.host.plan([name])['repository']
    result.stdout=name+':\n  Installed: 2.0\n  Candidate: 2.0\n'
    group=setup.host.group('Cartographer','OK',[name],[name])
    report=setup.report([group],setup.host.plan([name]))
    assert not report['install'] and 'workspace' in report['message']
    result.stdout=name+':\n  Installed: (none)\n  Candidate: 2.0\n'
    monkeypatch.setattr(setup,'terminal_command',lambda:['terminal'])
    report=setup.report([group],setup.host.plan([name]))
    assert report['install'] and not report['repository']


@pytest.mark.parametrize('code,status',[(2,'missing'),(100,'missing'),(0,'restart')])
def test_install_uses_only_remaining_local_packages(monkeypatch,code,status):
    instance=setup.RobotSetup()
    with pytest.raises(ValueError):instance.begin(install=True)
    missing=['ros-jazzy-cartographer-ros','ros-jazzy-nav2-bringup']
    monkeypatch.setattr(setup,'pc_report',lambda:dict(status='missing',packages=missing.copy(),
        install=True,repository=False))
    calls=[]
    monkeypatch.setattr(setup,'install_terminal',lambda packages,repo:calls.append(packages) or code)
    monkeypatch.setattr(setup.subprocess,'run',lambda args,**kw:SimpleNamespace(returncode=0))
    instance._work(False,{})
    assert not calls and instance.snapshot()['install']
    first=instance.snapshot()
    missing.pop()
    instance._work(True,first)
    assert calls==[missing] and instance.snapshot()['status']==status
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
        host='tb3-07'
        def close(self):pass
        def connect(self,*args,**kwargs):calls.append('connect')
        def execute(self,cmd,timeout):
            assert 'coin_d4_driver' in cmd and 'turtlebot3_node' in cmd
            assert 'probe base' in cmd
            assert not any(word in cmd for word in ['sudo ','reboot','ros2 launch','/dev/tty','colcon build'])
            calls.append('check')
            name='ros-jazzy-coin-d4-driver'
            output=dict(host=self.host,active=False,groups=[setup.host.group('LiDAR','',['coin_d4_driver'],[name])],
                        plan=dict(packages=[name],repository=False,supported=True,existing=[]))
            return SimpleNamespace(returncode=0,stdout='TURTLERIDER_REPORT '+json.dumps(output))
    monkeypatch.setattr(engine,'SSH',SSH)
    monkeypatch.setattr(engine,'interfaces',lambda:[])
    check=setup.RobotSetup()
    check._set('ready',[],'')
    robot=engine.Engine(False,data_root=tmp_path,robot_setup=check)
    try:
        robot.configure_robot(7)
        end=time.monotonic()+2
        while robot.phase!='error' and time.monotonic()<end:time.sleep(.02)
        assert robot.phase=='error' and 'coin_d4_driver' in str(robot.connection['software']['groups'])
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
    # Execute the read-only probe against an isolated synthetic ament index.
    import shlex,socket
    workspace=tmp_path/'turtlebot3_ws'
    (workspace/'install').mkdir(parents=True)
    (workspace/'install/setup.bash').write_text('true')
    (tmp_path/'setup.bash').write_text('export ROS_DISTRO=jazzy')
    for tool in ['ros2','colcon','cmake','make','c++']:(tmp_path/tool).touch(mode=0o755)
    module=tmp_path/'ament_index_python'
    module.mkdir()
    (module/'__init__.py').touch()
    (module/'packages.py').write_text("""
from pathlib import Path
def get_package_share_directory(name):
    folder=Path.home()/'share'/name
    if not folder.is_dir(): raise LookupError(name)
    return str(folder)
""")
    for name in setup.host.COMMON+setup.host.BASE+setup.host.ARM+('ament_cmake','rclcpp_components'):
        (tmp_path/'share'/name).mkdir(parents=True,exist_ok=True)
    for paths in setup.host.BINARIES.values():
        for path in paths:
            tool=tmp_path/path
            tool.parent.mkdir(parents=True,exist_ok=True)
            tool.touch()
    for name,files in setup.host.FILES.items():
        for file in files:
            path=tmp_path/'share'/name/file
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()
    for name in ['share/turtlebot3_bringup/launch/camera.launch.py',
                 'turtlebot3_ws/src/turtlebot3_manipulation_description/urdf/turtlebot3_waffle_pi.urdf.xacro',
                 'turtlebot3_ws/src/turtlebot3_manipulation_bringup/config/hardware_controller_manager.yaml']:
        file=tmp_path/name
        file.parent.mkdir(parents=True,exist_ok=True)
        file.touch()
    import manipulator
    (tmp_path/'turtlerider-manipulator').mkdir()
    (tmp_path/'turtlerider-manipulator/installed.json').write_text(json.dumps(
        {'verified':True,'protocol':manipulator.PROTOCOL}))
    def execute(cmd,timeout):
        args=shlex.split(cmd)
        assert args[:2]==['bash','-c'] and 'probe '+('arm' if arm else 'base') in args[2]
        assert not any(word in args[2] for word in ('sudo ','apt-get','ros2 launch','/dev/tty','colcon build'))
        args[2]=args[2].replace('/opt/ros/jazzy/setup.bash','"$HOME/setup.bash"')
        return subprocess.run(args,cwd=tmp_path,timeout=timeout,capture_output=True,text=True,
            env={'HOME':str(tmp_path),'PATH':str(tmp_path)+':/usr/bin:/bin','PYTHONNOUSERSITE':'1'})
    ssh=SimpleNamespace(execute=execute,host=socket.gethostname())
    report=setup.check_remote(ssh,arm)
    assert setup.camera_notice(report)=='Camera setup: camera_ros, compressed_image_transport'
    assert report['status']=='ready',report
    (tmp_path/'share/coin_d4_driver/launch/single_lidar_node.launch.py').unlink()
    report=setup.check_remote(ssh,arm)
    assert report['status']=='missing'
    assert 'coin_d4_driver' in str(report['groups'][0]['missing'])


def test_interrupted_ssh_probe_is_not_a_missing_package():
    ssh=SimpleNamespace(execute=lambda cmd,timeout:SimpleNamespace(returncode=255,stdout=''))
    with pytest.raises(ValueError,match='SSH') as err:
        setup.check_remote(ssh,False)
    assert not isinstance(err.value,setup.RobotPrerequisiteError)
