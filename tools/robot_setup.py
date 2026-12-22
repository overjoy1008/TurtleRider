"""ROS checks for Robot mode. No discovery, node startup or device access here."""
import importlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import threading

from tools import dependencies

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


def installable(packages):
    """Do not promise a repair if the ROS repository or a workspace overlay is broken."""
    result = subprocess.run(['/usr/bin/apt-cache', 'policy', *packages], text=True,
                            capture_output=True, env={**os.environ,'LC_ALL':'C'}, timeout=20)
    available, installed = set(), set()
    current = None
    for line in result.stdout.splitlines():
        if line and not line[0].isspace():
            current = line.rstrip(':')
        elif line.strip().startswith('Candidate:') and '(none)' not in line:
            available.add(current)
        elif line.strip().startswith('Installed:') and '(none)' not in line:
            installed.add(current)
    if result.returncode or set(packages)-available:
        return 'Enable the ROS 2 Jazzy apt repository, run sudo apt update, then check again.'
    if set(packages) <= installed:
        return 'Packages are installed but not usable. Check the Jazzy workspace and restart TurtleRider.'
    if not all(Path('/usr/bin',cmd).is_file() for cmd in ('pkexec','zenity')):
        return 'Install the listed packages in Terminal, then restart TurtleRider.'
    return ''


class RobotSetup:
    """Nonblocking, opt-in PC installation. No package names come from the UI."""
    def __init__(self):
        self.lock = threading.Lock()
        self.result = dict(status='idle', packages=[], message='', install=False)

    def snapshot(self):
        with self.lock:
            return self.result.copy()

    def require_ready(self):
        if self.snapshot()['status'] != 'ready':
            raise ValueError('Check Robot setup on this PC first.')

    def begin(self, install=False):
        with self.lock:
            if self.result['status'] in ('checking','installing'):
                return
            if install and not self.result['install']:
                raise ValueError('Check this PC before installing packages.')
            packages = self.result['packages'] if install else []
            self.result = dict(status='installing' if install else 'checking',
                               packages=packages, message='', install=False)
        threading.Thread(target=self._work, args=(install,packages), daemon=True).start()

    def _work(self, install, packages):
        try:
            if install:
                # Only use names from the last local check that are still missing.
                missing = missing_pc()
                selected = [p for p in packages if p in missing]
                if selected:
                    answer = subprocess.call(['/usr/bin/zenity','--question','--no-markup',
                        '--title=TurtleRider · Robot setup','--ok-label=Install','--cancel-label=Cancel',
                        '--text=Install missing packages on this PC?\n\n'+'\n'.join(selected)])
                    if answer:
                        return self._set('missing',packages,'Installation canceled. Demo is still available.',True)
                    code = subprocess.call(['/usr/bin/pkexec',*dependencies.apt_command(selected)])
                    if code:
                        return self._set('missing',packages,
                            'Installation did not finish. Check your connection and run sudo apt update.',True)
                    return self._set('restart',[],'Restart TurtleRider to load ROS 2 and verify the installation.')
            packages = missing_pc()
            if not packages:
                problem = configuration_problem()
                if problem:
                    return self._set('missing',[],problem)
                return self._set('ready',[],'')
            message = installable(packages)
            self._set('missing',packages,message or 'Install the missing packages on this PC to use Robot mode.',not message)
        except (OSError,subprocess.SubprocessError,RuntimeError,ValueError,ImportError,LookupError) as exc:
            print('TurtleRider · Robot setup:',exc,flush=True)
            self._set('missing',packages,'Could not verify this PC. See the setup guide or run the check in Terminal.')

    def _set(self, status, packages, message, install=False):
        with self.lock:
            self.result = dict(status=status, packages=packages, message=message, install=install)


class RobotPrerequisiteError(ValueError):
    """A missing robot-side prerequisite should not trigger repeated SSH logins."""


def check_remote(ssh, arm):
    """Read-only check over the already verified connection, before bringup or ARM build."""
    required = ['rmw_fastrtps_cpp','robot_state_publisher','coin_d4_driver','ros2launch']
    if arm:
        required += ['controller_manager','turtlebot3_manipulation_description','xacro',
                     'diff_drive_controller','joint_state_broadcaster','imu_sensor_broadcaster',
                     'joint_trajectory_controller','dynamixel_sdk','hardware_interface',
                     'pluginlib','rclcpp','std_msgs','std_srvs','geometry_msgs','rcl_interfaces']
    else:
        required += ['turtlebot3_bringup','turtlebot3_description','turtlebot3_node']
    script = '''
for file in /opt/ros/jazzy/setup.bash "$HOME/turtlebot3_ws/install/setup.bash"; do
    if [ ! -r "$file" ]; then echo "Missing: $file"; exit 42; fi
    source "$file" >/dev/null || { echo "Missing: ROS workspace"; exit 42; }
done
command -v ros2 >/dev/null || { echo "Missing: ros2"; exit 42; }
python3 - <<'PYTHON'
from pathlib import Path
from ament_index_python.packages import get_package_share_directory
missing=[]
for name in REQUIRED:
    try:
        folder=Path(get_package_share_directory(name))
    except LookupError:
        missing.append(name)
        continue
    relative={'turtlebot3_bringup':'launch/robot.launch.py',
              'coin_d4_driver':'launch/single_lidar_node.launch.py',
              'turtlebot3_manipulation_description':'urdf/turtlebot3_manipulation.urdf.xacro'}.get(name)
    if relative and not (folder/relative).is_file():
        missing.append(name+'/'+relative)
if 'controller_manager' in REQUIRED and not (Path.home()/'turtlebot3_ws/src/turtlebot3_manipulation_bringup/config/hardware_controller_manager.yaml').is_file():
    missing.append('hardware_controller_manager.yaml')
if missing:
    print('Missing: '+', '.join(missing))
    raise SystemExit(42)
PYTHON
status=$?
if [ "$status" != 0 ]; then exit "$status"; fi
# Camera auto-start is optional. A separate publisher may already supply the feed.
if [ -r "$HOME/tb3_camera_ws/install/local_setup.bash" ]; then
    source "$HOME/tb3_camera_ws/install/local_setup.bash" >/dev/null
fi
python3 - <<'CAMERA'
from pathlib import Path
from ament_index_python.packages import get_package_share_directory
missing=[]
for name in ('turtlebot3_bringup','camera_ros','compressed_image_transport'):
    try:
        folder=Path(get_package_share_directory(name))
        if name=='turtlebot3_bringup' and not (folder/'launch/camera.launch.py').is_file():
            missing.append('camera.launch.py')
    except LookupError:
        missing.append(name)
if missing:
    print('Camera setup: '+', '.join(missing))
CAMERA
exit 0
'''.replace('REQUIRED',repr(required))
    result = ssh.execute('bash -c '+shlex.quote(script),15)
    if result.returncode == 255:
        raise ValueError('SSH connection interrupted while checking robot software.')
    if result.returncode == 42:
        detail = next((s for s in result.stdout.splitlines() if s.startswith('Missing:')), 'Check ROS 2 Jazzy')
        raise RobotPrerequisiteError('Robot setup · '+detail[:370])
    if result.returncode:
        raise RobotPrerequisiteError('Could not check the ROS 2 environment on the robot. Verify the workspace and try again.')
    return next((s[:180] for s in result.stdout.splitlines() if s.startswith('Camera setup:')), '')


def check_cli(options):
    # A read-only diagnostic, even on a machine with no ROS or saved credentials.
    packages = dependencies.missing(options)
    robot = '--demo' not in options
    if robot:
        packages = list(dict.fromkeys(packages + missing_pc()))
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
    return int(bool(packages or problem or configuration))


if __name__ == '__main__':
    import sys
    sys.exit(check_cli(sys.argv[1:]))
