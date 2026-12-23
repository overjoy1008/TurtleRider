"""Self-contained Ubuntu helper. Runs unprivileged on this PC or the verified Pi.
The inventory phase never installs packages or starts ROS services.
"""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.request

# Official Noble archive, independently pinned to the digest in the ROS release.
SOURCE_URL = ('https://github.com/ros-infrastructure/ros-apt-source/releases/download/'
              '1.3.0/ros2-apt-source_1.3.0.noble_all.deb')
SOURCE_DIGEST = 'f31d84adf5054c7d60ded0e82c0f776a77ea33af53d08f40b9ad7c94cca55296'
COMMON = ('rmw_fastrtps_cpp','robot_state_publisher','coin_d4_driver','ros2launch')
BASE = ('turtlebot3_bringup','turtlebot3_description','turtlebot3_node')
ARM = ('controller_manager','turtlebot3_manipulation_description','xacro',
       'diff_drive_controller','joint_state_broadcaster','imu_sensor_broadcaster',
       'joint_trajectory_controller','gripper_controllers','dynamixel_sdk','hardware_interface',
       'pluginlib','rclcpp','std_msgs','std_srvs','geometry_msgs','rcl_interfaces')
CAMERA = ('turtlebot3_bringup','camera_ros','compressed_image_transport','rclcpp_components')
TOOLS = {'colcon':'python3-colcon-common-extensions','cmake':'cmake','c++':'build-essential','make':'build-essential'}
PI_PACKAGES = {'ros-jazzy-'+p.replace('_','-') for p in COMMON+BASE+ARM+CAMERA+('ament_cmake','ros_base')}
PI_PACKAGES.update(TOOLS.values())
PI_PACKAGES.update(('psmisc','python3-serial'))
FILES = {
    'coin_d4_driver':('launch/single_lidar_node.launch.py',),
    'turtlebot3_bringup':('launch/robot.launch.py','param/waffle_pi.yaml'),
    'turtlebot3_description':('urdf/turtlebot3_waffle_pi.urdf',),
    'turtlebot3_manipulation_description':('urdf/turtlebot3_manipulation.urdf.xacro',),
}


BINARIES = {
    'rmw_fastrtps_cpp':('lib/librmw_fastrtps_cpp.so',),
    'robot_state_publisher':('lib/robot_state_publisher/robot_state_publisher',),
    'coin_d4_driver':('lib/coin_d4_driver/single_coin_d4_node',),
    'turtlebot3_node':('lib/turtlebot3_node/turtlebot3_ros',),
    'controller_manager':('lib/controller_manager/ros2_control_node','lib/controller_manager/spawner'),
    'rclcpp_components':('lib/rclcpp_components/component_container',),
}


def supported():
    os_info=platform.freedesktop_os_release()
    return os_info.get('ID')=='ubuntu' and os_info.get('VERSION_CODENAME')=='noble' and platform.machine() in ('aarch64','x86_64')


def policy(packages):
    """Look up installed versions and downloadable candidates without refreshing apt."""
    if not packages:
        return set(),set()
    result=subprocess.run(['/usr/bin/apt-cache','policy',*packages],capture_output=True,
                          text=True,env={**os.environ,'LC_ALL':'C'},timeout=35)
    if result.returncode:
        raise RuntimeError('Could not read the Ubuntu package index.')
    available,installed=set(),set()
    current=None
    for line in result.stdout.splitlines():
        if line and not line[0].isspace():
            current=line.split(':')[0]
        elif line.strip().startswith('Candidate:') and '(none)' not in line:
            available.add(current)
        elif line.strip().startswith('Installed:') and '(none)' not in line:
            installed.add(current)
    return available,installed


def needs_source(packages,available):
    if not any(p.startswith('ros-jazzy-') and p not in available for p in packages):
        return False
    paths=[Path('/etc/apt/sources.list'),*Path('/etc/apt/sources.list.d').glob('*.list'),
           *Path('/etc/apt/sources.list.d').glob('*.sources')]
    for file in paths:
        if file.is_file() and any('packages.ros.org/ros2/ubuntu' in line and not line.lstrip().startswith('#')
                                  for line in file.read_text(errors='ignore').splitlines()):
            return False
    return True


def plan(packages):
    """Never replace an already installed package that a stale overlay may shadow."""
    packages=list(dict.fromkeys(packages))
    available,installed=policy(packages)
    fixes=[p for p in packages if p not in installed]
    return dict(packages=fixes, existing=[p for p in packages if p in installed],
                repository=needs_source(fixes,available), supported=supported())


def robot_active():
    # No node creation, device access or signals. A second copy of the app may be driving.
    for proc in Path('/proc').glob('[0-9]*/cmdline'):
        try:
            args=proc.read_bytes().split(b'\0')
            if not args[0]:continue
            exe=os.path.basename(args[0])
            if exe in (b'ros2_control_node',b'turtlebot3_ros',b'single_coin_d4_node',b'camera_node'):
                return True
            if any(os.path.basename(a) in (b'robot.launch.py',b'manipulator.launch.py',b'camera.launch.py')
                   for a in args[1:6]):
                return True
        except (FileNotFoundError,ProcessLookupError,PermissionError):
            continue
    return False


def group(title,ok,missing=(),packages=(),optional=False,detail=''):
    return dict(title=title,detail=detail or ok,missing=list(missing),
                packages=list(dict.fromkeys(packages)),optional=optional)


def robot_report(arm,version,protocol):
    home=Path.home()
    try:
        from ament_index_python.packages import get_package_share_directory as share
    except ImportError:
        share=None

    def components(title,ok,names,optional=False):
        missing,packages=[],[]
        for name in names:
            try:
                folder=Path(share(name)) if share else None
            except (LookupError,ValueError,OSError):
                folder=None
            files=FILES.get(name,())
            if optional and name=='turtlebot3_bringup':
                files=('launch/camera.launch.py',)
            if not folder or not folder.is_dir():
                missing.append(name)
            elif any(not (folder/f).is_file() for f in files):
                missing.extend(name+'/'+f for f in files if not (folder/f).is_file())
            elif any(not (folder.parent.parent/f).is_file() for f in BINARIES.get(name,())):
                missing.extend(f for f in BINARIES[name] if not (folder.parent.parent/f).is_file())
            else:
                continue
            packages.append('ros-jazzy-'+name.replace('_','-'))
        return group(title,ok,missing,packages,optional)

    core=components('ROS 2 & LiDAR','Jazzy · Fast DDS · LDS-03',COMMON)
    if not (shutil.which('ros2') and share and os.getenv('ROS_DISTRO')=='jazzy'):
        core['missing'].insert(0,'ROS 2 Jazzy')
        core['packages'].insert(0,'ros-jazzy-ros-base')
    if os.getenv('TR_OVERLAY_ERROR'):
        core['missing'].append('Repair turtlebot3_ws/install/setup.bash')
    groups=[core,components('ARM & base' if arm else 'TurtleBot3',
                  'ros2_control · Xacro · DYNAMIXEL' if arm else 'Waffle Pi · Bringup · Robot model',
                  ARM if arm else BASE)]
    if arm:
        # Board-specific configuration is never synthesized or overwritten.
        workspace=home/'turtlebot3_ws'
        custom=[]
        for path in ('install/setup.bash','src/turtlebot3_manipulation_bringup/config/hardware_controller_manager.yaml'):
            if not (workspace/path).is_file(): custom.append('turtlebot3_ws/'+path)
        if not any((workspace/path).is_file() for path in (
            'src/turtlebot3_manipulation_description/urdf/turtlebot3_waffle_pi.urdf.xacro',
            'install/turtlebot3_manipulation_description/share/turtlebot3_manipulation_description/urdf/turtlebot3_waffle_pi.urdf.xacro')):
            custom.append('Calibrated TurtleBot3 arm description')
        try:
            receipt=json.loads((home/'turtlerider-manipulator/installed.json').read_text())
            if not (isinstance(receipt,dict) and receipt.get('verified') is True and receipt.get('protocol')==protocol):
                raise ValueError
        except (ValueError,OSError):
            custom.append('Verified ARM firmware receipt')
        groups.append(group('Robot-specific files','Calibration · Controller settings · Firmware receipt',
                            custom,detail='Restore from this robot’s backup. No firmware is installed.' if custom else ''))
        folder=home/'turtlerider-manipulator/slider_ws'/version[:12]
        try:
            cached=(folder/'ready.sha256').read_text().strip()==version and all((folder/f).is_file() for f in (
                'install/local_setup.bash','install/turtlebot3_manipulation_hardware/lib/libturtlebot3_manipulation_hardware.so'))
        except OSError:
            cached=False
        if cached:
            groups.append(group('ARM controller','Matching controller build found'))
        else:
            build=components('ARM controller','Bundled source · Builds on connection',('ament_cmake',))
            for tool,package in TOOLS.items():
                if not shutil.which(tool):
                    build['missing'].append(tool)
                    build['packages'].append(package)
            groups.append(build)
    power=group('Power controls','Administrator tools · Device access',optional=True)
    if not shutil.which('fuser'):
        power['missing'].append('fuser')
        power['packages'].append('psmisc')
    for tool in ('sudo','systemd-run','shutdown'):
        if not shutil.which(tool):
            power['missing'].append('Ask the robot administrator to check '+tool)
    if arm:
        try:
            from serial import Serial
        except (ImportError,OSError):
            power['missing'].append('pyserial')
            power['packages'].append('python3-serial')
        try:
            from dynamixel_sdk import PacketHandler, PortHandler
        except (ImportError,OSError):
            power['missing'].append('DYNAMIXEL SDK for Python')
            power['packages'].append('ros-jazzy-dynamixel-sdk')
    groups.append(power)
    if os.getenv('TR_CAMERA_PREFIX'):
        os.environ['AMENT_PREFIX_PATH']=os.environ['TR_CAMERA_PREFIX']
    groups.append(components('Camera','Camera driver · Compressed images',CAMERA,True))
    packages=[p for g in groups for p in g['packages']]
    return dict(groups=groups,plan=plan(packages),active=robot_active(),host=socket.gethostname(),
                admin=bool(shutil.which('sudo')))


if __name__=='__main__' and sys.argv[1:2]==['probe']:
    inventory=robot_report(sys.argv[2]=='arm',sys.argv[3],int(sys.argv[4]))
    print('TURTLERIDER_REPORT '+json.dumps(inventory))
    sys.exit(0)


# INSTALLER ONLY
def run(command):
    print('+',shlex.join(command),flush=True)
    subprocess.run(command,check=True)


def check_archive(data):
    if hashlib.sha256(data).hexdigest()!=SOURCE_DIGEST:
        raise RuntimeError('ROS repository package failed verification. Nothing was installed.')


def configure_source():
    print('Downloading the official ROS 2 repository settings for Ubuntu 24.04…',flush=True)
    with urllib.request.urlopen(SOURCE_URL,timeout=40) as response:
        data=response.read(2_000_000)
    check_archive(data)
    with tempfile.TemporaryDirectory(prefix='turtlerider-ros-') as temp:
        file=Path(temp)/'ros2-apt-source.deb'
        file.write_bytes(data)
        run(['sudo','/usr/bin/dpkg','--skip-same-version','-i',str(file)])


def install(host,packages,allow_source):
    if not supported():
        raise RuntimeError('Automatic installation requires Ubuntu 24.04 on amd64 or arm64.')
    if not packages or any(not re.fullmatch('[a-z0-9][a-z0-9+.-]+',p) for p in packages):
        raise ValueError('Invalid package selection.')
    if host:
        if host!=socket.gethostname() or not set(packages)<=PI_PACKAGES:
            raise ValueError('Robot identity or package list changed. Check the robot again.')
        if robot_active():
            raise RuntimeError('Robot services are active. No changes made.')
    print('\nTurtleRider  /  '+(host or 'This PC')+'\n',flush=True)
    print('Packages:',', '.join(packages))
    if allow_source:print('Set up the official ROS 2 repository for Ubuntu 24.04 if needed.')
    print('Ubuntu may enable Universe and install dependencies. No firmware or reboot.')
    if input('Install on '+(host or 'this PC')+'? [y/N] ').strip().lower() not in ('y','yes'):
        return 2
    fixes=plan(packages)
    packages=fixes['packages']
    if not packages:return 0
    if fixes['repository'] and not allow_source:
        raise RuntimeError('Repository settings changed. Check again before installing.')
    if fixes['repository']:
        configure_source()
    run(['sudo','/usr/bin/apt-get','update','--error-on=any'])
    available,_=policy(packages)
    if 'universe' not in subprocess.check_output(
            ['/usr/bin/apt-cache','policy'],text=True):
        if not Path('/usr/bin/add-apt-repository').is_file():
            run(['sudo','/usr/bin/apt-get','install','-y','--no-remove','--no-upgrade','software-properties-common'])
        run(['sudo','/usr/bin/add-apt-repository','-y','universe'])
        available,_=policy(packages)
    if set(packages)-available:
        raise RuntimeError('No Ubuntu candidate for: '+', '.join(sorted(set(packages)-available)))
    command=['/usr/bin/apt-get','install','--no-remove','--no-upgrade','-y',*packages]
    preview=subprocess.check_output([command[0],'--simulate',*command[1:]],env={**os.environ,'LC_ALL':'C'},text=True)
    if host:
        if any(line.startswith(('Remv ','Purg ')) or re.match(r'^Inst \S+ \[',line)
               for line in preview.splitlines()):
            raise RuntimeError('This repair would change installed software. Review the robot with your team.')
        if robot_active() or socket.gethostname()!=host:
            raise RuntimeError('Robot status changed. Installation stopped.')
    run(['sudo','/usr/bin/env','NEEDRESTART_MODE=l',*command])
    return 0


def main(argv):
    if not argv or argv[0]!='install' or len(argv)<4:
        return 2
    try:
        result=install(argv[1],argv[3:],argv[2]=='source')
        print('Installation complete. Return to TurtleRider.' if result==0 else 'Installation canceled.')
        return result
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,EOFError,KeyboardInterrupt) as error:
        print('\nInstallation stopped:',error,flush=True)
        if sys.stdin.isatty():
            try:input('Press Enter to return to TurtleRider.')
            except (EOFError,KeyboardInterrupt):pass
        return 1


if __name__=='__main__':
    sys.exit(main(sys.argv[1:]))
