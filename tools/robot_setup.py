"""ROS checks for Robot mode. No discovery, node startup or device access here."""
import importlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import threading

from tools import dependencies, setup_files, setup_host as host

GUIDE = 'https://github.com/overjoy1008/TurtleRider/blob/main/docs/robot.md#pc-setup'
# Paths are relative to an ament prefix. A sourced overlay counts just like a deb.
RESOURCES = {
    'rmw_fastrtps_cpp': ('lib/librmw_fastrtps_cpp.so',),
    'cartographer_ros': ('lib/cartographer_ros/cartographer_node',
                         'lib/cartographer_ros/cartographer_occupancy_grid_node'),
    'turtlebot3_cartographer': ('share/turtlebot3_cartographer/config/turtlebot3_lds_2d.lua',),
    'turtlebot3_navigation2': ('share/turtlebot3_navigation2/param/waffle_pi.yaml',),
    'nav2_bringup': ('share/nav2_bringup/launch/bringup_launch.py',
                     'share/nav2_bringup/launch/navigation_launch.py'),
    'nav2_smoother': ('lib/nav2_smoother/smoother_server',),
    'nav2_waypoint_follower': ('lib/nav2_waypoint_follower/waypoint_follower',),
    'nav2_costmap_2d': ('lib/libnav2_costmap_2d_core.so',),
    'nav2_navfn_planner': ('lib/libnav2_navfn_planner.so',),
    'dwb_core': ('lib/libdwb_core.so',),
    'dwb_critics': ('lib/libdwb_critics.so',),
    'dwb_plugins': (),
    'nav2_collision_monitor': ('lib/nav2_collision_monitor/collision_monitor',),
    'nav2_lifecycle_manager': ('lib/nav2_lifecycle_manager/lifecycle_manager',),
    'nav2_controller': ('lib/nav2_controller/controller_server',),
    'nav2_planner': ('lib/nav2_planner/planner_server',),
    'nav2_bt_navigator': ('lib/nav2_bt_navigator/bt_navigator',),
    'nav2_velocity_smoother': ('lib/nav2_velocity_smoother/velocity_smoother',),
    'nav2_behaviors': ('lib/nav2_behaviors/behavior_server',),
    'ros2launch': (), 'ros2run': (),
}
IMPORTS = {
    'launch': ('launch', 'LaunchDescription'),
    'launch_ros': ('launch_ros.actions', 'Node'),
    'nav2_common': ('nav2_common.launch', 'RewrittenYaml'),
    'rclpy': ('rclpy.node', 'Node'),
    'tf2_ros_py': ('tf2_ros', 'TransformListener'),
    'nav2_msgs': ('nav2_msgs.action', 'NavigateToPose'),
    'sensor_msgs': ('sensor_msgs.msg', 'LaserScan'),
    'nav_msgs': ('nav_msgs.msg', 'OccupancyGrid'),
    'geometry_msgs': ('geometry_msgs.msg', 'TwistStamped'),
    'lifecycle_msgs': ('lifecycle_msgs.srv', 'GetState'),
    'std_srvs': ('std_srvs.srv', 'Trigger'),
    'std_msgs': ('std_msgs.msg', 'UInt64'),
    'rcl_interfaces': ('rcl_interfaces.srv', 'SetParametersAtomically'),
}
BASE = 'ros-jazzy-ros-base'


def deb(name):
    return 'ros-jazzy-' + name.replace('_', '-')


def cartographer_files():
    # Cartographer itself is a CMake package with no ament index marker.
    prefixes = ['/opt/ros/jazzy']
    for key in ('AMENT_PREFIX_PATH', 'CMAKE_PREFIX_PATH'):
        prefixes.extend(filter(None,os.environ.get(key,'').split(os.pathsep)))
    return any(all((Path(p)/'share/cartographer/configuration_files'/file).is_file()
                   for file in ('map_builder.lua','trajectory_builder.lua'))
               for p in prefixes)


def missing_pc():
    needed = [p for cmd,p in dependencies.ROBOT.items() if not shutil.which(cmd)]
    if not shutil.which('ros2') or os.environ.get('ROS_DISTRO') != 'jazzy':
        needed.append(BASE)
    try:
        from ament_index_python.packages import get_package_prefix
    except ImportError:
        get_package_prefix = None
        needed.append(BASE)
    resources = list(RESOURCES.items())
    for name, files in resources:
        try:
            prefix = Path(get_package_prefix(name)) if get_package_prefix else None
            if name == 'nav2_bringup' and prefix:
                launch = (prefix/files[1]).read_text()
                # The set of servers launched by Nav2 varies across Jazzy releases.
                for pkg, exe in [('nav2_route','route_server'),('opennav_docking','opennav_docking')]:
                    if pkg in launch:
                        resources.append((pkg,(f'lib/{pkg}/{exe}',)))
        except (LookupError, EnvironmentError, ValueError):
            prefix = None
        if prefix is None or any(not (prefix/f).is_file() for f in files):
            needed.append(deb(name))
    for name, (module, symbol) in IMPORTS.items():
        try:
            getattr(importlib.import_module(module), symbol)
            if name == 'nav2_msgs':
                from nav2_msgs.msg import CollisionMonitorState
        except (ImportError, AttributeError, OSError):
            needed.append(deb(name))
    # Prefer the supported bundles on a fresh system. The two TurtleBot3
    # packages provide the model-specific Lua/YAML files independently.
    if not cartographer_files():
        needed.append(deb('cartographer'))
    if deb('nav2_bringup') in needed:
        needed.append(deb('navigation2'))
    return list(dict.fromkeys(needed))


def configuration_problem():
    """Catch stale overlays before connecting, without executing Lua or launching nodes."""
    import yaml
    from ament_index_python.packages import get_package_share_directory
    lua = Path(get_package_share_directory('turtlebot3_cartographer'))/'config/turtlebot3_lds_2d.lua'
    nav = Path(get_package_share_directory('turtlebot3_navigation2'))/'param/waffle_pi.yaml'
    if not any(line.strip().startswith('return ') for line in lua.read_text().splitlines()):
        return 'Check turtlebot3_lds_2d.lua in the active TurtleBot3 workspace.'
    try:
        data = yaml.safe_load(nav.read_text())
        sections = [data['planner_server']['ros__parameters']['GridBased'],
                    data['controller_server']['ros__parameters']['FollowPath'],
                    data['local_costmap']['local_costmap']['ros__parameters'],
                    data['velocity_smoother']['ros__parameters'],
                    data['behavior_server']['ros__parameters'],
                    data['collision_monitor']['ros__parameters']]
        if not all(isinstance(section,dict) for section in sections):
            raise ValueError('Invalid Nav2 configuration')
    except (KeyError,TypeError,ValueError,yaml.YAMLError):
        return 'Check waffle_pi.yaml in the active TurtleBot3 workspace. Use a Jazzy configuration.'
    return ''


def terminal_command():
    if Path('/usr/bin/gnome-terminal').is_file():
        return ['/usr/bin/gnome-terminal','--wait','--']
    if Path('/usr/bin/xterm').is_file():
        return ['/usr/bin/xterm','-e']
    return []


def install_terminal(packages,repository,ssh=None):
    """The web client chooses a scope, never a command, address or package."""
    if not packages:
        return 0
    terminal=terminal_command()
    if not terminal:
        raise ValueError('Install GNOME Terminal or xterm to continue.')
    args=['install',ssh.host if ssh else '', 'source' if repository else 'apt',*packages]
    if ssh:
        if not set(packages)<=host.PI_PACKAGES or ssh.closed.is_set():
            raise ValueError('Check the robot connection and its packages again.')
        # Use only the authenticated multiplexed connection. If the master has
        # gone away, prevent a new connection even if the IP was reassigned.
        remote=shlex.join(['/usr/bin/python3','-I','-c',Path(host.__file__).read_text(),*args])
        command=['/usr/bin/ssh','-tt','-S',str(ssh.socket),'-o','BatchMode=yes',
                 '-o','ControlMaster=no','-o','ProxyCommand=/bin/false','-o','StrictHostKeyChecking=yes',
                 f'{ssh.user}@{ssh.ip}',remote]
    else:
        command=['/usr/bin/python3','-I',host.__file__,*args]
    print('TurtleRider · Install on',ssh.host if ssh else 'this PC',*packages,flush=True)
    return subprocess.call([*terminal,*command],stdin=subprocess.DEVNULL)


def report(groups,plan,active=False):
    required=[g for g in groups if not g['optional']]
    ready=not any(g['missing'] for g in required)
    wanted={p for g in required for p in g['packages']}
    fixes=[p for p in plan['packages'] if p in wanted]
    optional=[p for p in plan['packages'] if p not in wanted]
    message=''
    if fixes or optional:
        if active:message='Robot services are running. Install only when the robot is idle.'
        elif not plan['supported']:message='Automatic installation requires Ubuntu 24.04 on amd64 or arm64.'
        elif not terminal_command():message='Install GNOME Terminal or xterm for guided installation.'
    blocked=bool(message)
    if not message and plan['existing']:
        message='Some packages are installed but unavailable. Check the active workspace and restart TurtleRider.'
    if not message and not ready:
        message='Review the missing software below.' if fixes else 'Review the files marked for manual setup.'
    if not message and optional:
        message='Driving is ready. Optional software is available.'
    return dict(status='ready' if ready else 'missing',groups=groups,packages=fixes,optional=optional,
                repository=plan['repository'],install=bool(fixes) and not blocked,
                install_optional=bool(optional) and not blocked,message=message,existing=plan['existing'])


def recording_group():
    missing=[]
    if not dependencies.browser():missing.append('chromium-browser')
    if not (shutil.which('ffmpeg') or os.access(dependencies.ROOT/'.tools/ffmpeg',os.X_OK)):
        missing.append('ffmpeg')
    problem=dependencies.recording_problem()
    return host.group('Recording','Chrome / Chromium · FFmpeg · 1 GB free',
                      missing or ([problem] if problem else []),missing,True)


def pc_report():
    needed=list(dict.fromkeys(dependencies.missing(['--demo'])+missing_pc()))
    groups=[]
    def add(title,ok,match):
        matches=[p for p in needed if match(p)]
        groups.append(host.group(title,ok,matches,matches))
        for p in matches:needed.remove(p)
    add('App & connection','Python · SSH · Network tools',lambda p:not p.startswith('ros-jazzy-'))
    add('ROS 2','Jazzy · Fast DDS · Python libraries',
        lambda p:not any(token in p for token in ('cartographer','nav2','navigation2','dwb-','opennav-')))
    add('Mapping','Cartographer · TurtleBot3 Lua',lambda p:'cartographer' in p)
    add('Navigation','Nav2 · Waffle Pi · Collision monitor',
        lambda p:any(key in p for key in ('nav2','navigation2','dwb-','opennav-')))
    if not any(g['missing'] for g in groups):
        problem=configuration_problem()
        if problem:
            groups[2 if 'lua' in problem else 3]['missing'].append(problem)
    files=setup_files.missing()
    groups.append(host.group('TurtleRider code','Launch files · Discovery · ARM source',
                  files,optional=not any(p in setup_files.BASE for p in files),
                  detail='Restore the missing files from GitHub.' if files else ''))
    groups.append(recording_group())
    plan=host.plan([p for g in groups for p in g['packages']])
    return dict(report(groups,plan),files=files)


def result_message(code):
    if code==2:return 'Installation canceled. No further action was taken.'
    if code:return 'Installation did not finish. Review the Terminal output and check again.'
    return ''


class RobotSetup:
    """PC diagnostics are independent of the robot and work without an existing ROS install."""
    def __init__(self):
        self.lock=threading.Lock()
        self.result=dict(status='idle',packages=[],message='',install=False)

    def snapshot(self):
        with self.lock:
            return self.result.copy()

    def require_ready(self):
        if self.snapshot()['status']!='ready':
            raise ValueError('Check Robot setup on this PC first.')

    def refresh(self):
        """Synchronous inventory for a startup worker. Never invokes an installer."""
        with self.lock:
            if self.result['status'] in ('checking','installing'):
                return self.result.copy()
            self.result=dict(status='checking',packages=[],message='',install=False)
        self._work(False,{})
        return self.snapshot()

    def begin(self, install=False, optional=False, restore=False):
        with self.lock:
            if self.result['status'] in ('checking','installing'):
                return
            if install and not self.result.get('files' if restore else 'install_optional' if optional else 'install'):
                raise ValueError('Check this PC before installing packages.')
            previous=self.result
            self.result=dict(previous,status='installing' if install else 'checking',
                             message='',install=False,install_optional=False)
        threading.Thread(target=self._work,args=(install,previous,optional,restore),daemon=True).start()

    def _work(self,install,previous,optional=False,restore=False):
        try:
            current=pc_report()
            if restore:
                selected=[p for p in previous.get('files',[]) if p in current.get('files',[])]
                if selected and terminal_command():
                    code=subprocess.call([*terminal_command(),'/usr/bin/python3','-I',setup_files.__file__,*selected],
                                         stdin=subprocess.DEVNULL)
                    current=pc_report()
                    current['message']=result_message(code) or ('Files verified.' if not current['files'] else 'Check missing files.')
            elif install:
                key='optional' if optional else 'packages'
                selected=[p for p in previous[key] if p in current[key]]
                if selected and current['install_optional' if optional else 'install']:
                    if current['repository'] and not optional and not previous['repository']:
                        raise ValueError('Repository status changed. Review the new list first.')
                    code=install_terminal(selected,current['repository'] and not optional)
                    if not code and not optional:
                        # A new process can see ROS environment variables that the
                        # current Python interpreter cannot safely load in place.
                        check=subprocess.run(['/bin/bash',str(dependencies.ROOT/'run.sh'),'--check'],
                                             capture_output=True,text=True,timeout=80)
                        if not check.returncode:
                            return self._set('restart',[],'PC verified. Restart TurtleRider to load the new ROS 2 environment.')
                    current=pc_report()
                    current['message']=result_message(code) or (
                        'Checked again. Review the remaining items.' if current[key] else 'Checked again. Installation complete.')
            with self.lock:self.result=current
        except Exception as exc:
            print('TurtleRider · PC setup:',exc,flush=True)
            self._set('missing',[],'Check the Ubuntu package index and ROS workspace, then try again.')

    def _set(self,status,packages,message,install=False):
        with self.lock:
            self.result=dict(status=status,packages=packages,message=message,install=install)


class RobotPrerequisiteError(ValueError):
    """A missing robot-side prerequisite should not trigger repeated SSH logins."""


def startup_advice(error,folder=None,arm=False):
    """Use bounded log tails for hints only. Package lists always come from inventory."""
    evidence=str(error).lower()
    for name in ('mapping','occupancy','bringup-robot','navigation','manual_collision'):
        if folder:
            try:
                with (folder/(name+'.log')).open('rb') as log:
                    log.seek(max(0,os.fstat(log.fileno()).st_size-8192))
                    evidence+='\n'+log.read().decode(errors='replace').lower()
            except OSError:
                pass
    if 'no space left' in evidence:
        return 'Check free space on this PC and the robot before trying again.'
    if any(s in evidence for s in ('기존 팔 bringup','기존 조종 노드','기존 맵핑','already in use')):
        return 'Another controller, mapping or navigation process is running. Check its owner before retrying.'
    if any(s in evidence for s in ('no module named','package not found','packagenotfounderror',
                                   'no executable found','cannot open shared object','not found in the libexec')):
        return 'A library or executable could not load. Check both tabs. If installed, check the active ROS workspace.'
    if '펌웨어' in evidence or 'firmware' in evidence:
        return 'Check the ARM firmware record and calibration for this robot. No firmware was changed.'
    if 'permission denied' in evidence or 'permissionerror' in evidence:
        return 'Check file permissions and the robot account’s access to the device.'
    if 'ssh' in evidence or isinstance(error,ConnectionError):
        return 'Check Wi-Fi and SSH. Check the robot again before retrying. An interrupted build may have finished.'
    if arm:
        return 'Check the ARM build tools, available storage and robot configuration before reconnecting.'
    if '팔 제어' in evidence or '로봇팔' in evidence:
        return 'Check the ARM controller and its configuration. Allow bringup to finish before retrying.'
    if any(s in evidence for s in ('lidar','tf','지도','scan','cartographer')):
        return 'Check LiDAR, /scan, /odom, TF and the ROS domain. Allow bringup to finish before retrying.'
    if '충돌 감시' in evidence or 'nav2' in evidence:
        return 'Check the Nav2 and collision monitor logs before retrying.'
    return 'Review both checks and the startup log before reconnecting. Drive will not restart automatically.'


def camera_notice(software):
    missing=[item for g in software['groups'] if g['title']=='Camera' for item in g['missing']]
    return 'Camera setup: '+', '.join(missing) if missing else ''


def check_remote(ssh,arm):
    """Take one read-only inventory via the verified session. No ROS launch or drive."""
    from manipulator import PROTOCOL
    from manipulator_build import bundle
    version=bundle()[1] if arm else '-'
    # Send only the inventory code, never the installer, on a scan.
    code,marker,_=Path(host.__file__).read_text().partition('# INSTALLER ONLY')
    if not marker:
        raise RobotPrerequisiteError('Reinstall the TurtleRider software check.')
    probe=shlex.join(['/usr/bin/python3','-c',code,'probe',
                      'arm' if arm else 'base',version,str(PROTOCOL)])
    script="""
if [ -r /opt/ros/jazzy/setup.bash ]; then source /opt/ros/jazzy/setup.bash >/dev/null; fi
workspace="$HOME/turtlebot3_ws/install/setup.bash"
if [ -r "$workspace" ]; then source "$workspace" >/dev/null || export TR_OVERLAY_ERROR=1; fi
camera="$HOME/tb3_camera_ws/install/local_setup.bash"
if [ -r "$camera" ]; then
    TR_CAMERA_PREFIX=$(source "$camera" >/dev/null && printf %s "$AMENT_PREFIX_PATH")
    export TR_CAMERA_PREFIX
fi
"""+probe
    response=ssh.execute('bash -c '+shlex.quote(script),55)
    if response.returncode==255:
        raise ValueError('SSH connection interrupted while checking robot software.')
    if response.returncode:
        raise RobotPrerequisiteError('Cannot inspect the robot. Check Python 3, Ubuntu and SSH.')
    try:
        line=next(s for s in response.stdout.splitlines() if s.startswith('TURTLERIDER_REPORT '))
        data=json.loads(line.split(' ',1)[1])
        if data['host']!=ssh.host or not set(data['plan']['packages'])<=host.PI_PACKAGES:
            raise ValueError
        state=report(data['groups'],data['plan'],data['active'])
        if not data.get('admin',True) and (state['packages'] or state['optional']):
            state.update(install=False,install_optional=False,
                         message='Ask the robot administrator to set up sudo before installing packages.')
        state['host']=ssh.host
        return state
    except (KeyError,TypeError,ValueError,StopIteration):
        raise RobotPrerequisiteError('Robot identity or software report could not be verified.')


def check_cli(options):
    # A read-only diagnostic, even on a machine with no ROS or saved credentials.
    packages = dependencies.missing(options)
    robot = '--demo' not in options
    if robot:
        packages = list(dict.fromkeys(packages + missing_pc()))
    files = setup_files.missing() if robot else []
    if files:print('Missing TurtleRider code. Open System check:', ' '.join(files))
    configuration = configuration_problem() if robot and not packages else ''
    if packages:
        print('Missing PC packages:', ' '.join(packages))
        if robot:
            print('Install from the Robot tab or see', GUIDE)
    elif configuration:
        print(configuration, GUIDE)
    else:
        print('PC packages OK ·', 'Robot (ROS 2 Jazzy, Cartographer, Nav2, TurtleBot3)' if robot else 'Demo')
    problem = dependencies.recording_problem() if '--record' in options else ''
    if '--record' in options:
        print(problem or 'Recording OK · Chrome/Chromium, FFmpeg, libx264 and free space')
    if robot:
        print('No robot contacted. Onboard software is checked after SSH login.')
    return int(bool(packages or problem or configuration or files))


if __name__ == '__main__':
    import sys
    sys.exit(check_cli(sys.argv[1:]))
