"""Install only missing, known Ubuntu dependencies. Never run the app as root."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PYTHON = {'numpy': 'python3-numpy', 'PIL': 'python3-pil', 'yaml': 'python3-yaml'}
ROBOT = {'ssh': 'openssh-client', 'dig': 'bind9-dnsutils', 'ping': 'iputils-ping',
         'ip': 'iproute2', 'nmcli': 'network-manager', 'zenity': 'zenity'}
DESKTOP = ('python3-gi', 'gir1.2-gtk-3.0', 'gir1.2-webkit2-4.1')
DEB_DEPENDS = ('python3', *PYTHON.values(), *DESKTOP, *ROBOT.values(), 'ffmpeg', 'pkexec', 'gnome-terminal | xterm')


def missing(options):
    packages = [pkg for module, pkg in PYTHON.items() if importlib.util.find_spec(module) is None]
    desktop = '--desktop' in options
    recording = '--record' in options
    # Robot mode checks these again when selected from the Demo window.
    if '--demo' not in options:
        packages += [pkg for cmd, pkg in ROBOT.items() if not shutil.which(cmd)]
    if (desktop or os.getenv('TURTLERIDER_NATIVE')=='1') and not recording:
        try:
            import gi
        except ImportError:
            packages.append('python3-gi')
            gi = None
        for namespace, version, pkg in [('Gtk','3.0',DESKTOP[1]), ('WebKit2','4.1',DESKTOP[2])]:
            try:
                if gi is None:
                    raise ValueError
                gi.require_version(namespace, version)
            except ValueError:
                packages.append(pkg)
    if recording and not shutil.which('ffmpeg') and not os.access(ROOT/'.tools/ffmpeg', os.X_OK):
        packages.append('ffmpeg')
    return packages


def apt_command(packages):
    return ['/usr/bin/apt-get', 'install', '--no-remove', '--no-upgrade', '-y', *packages]


def browser():
    return next((cmd for cmd in ('google-chrome','google-chrome-stable','chromium','chromium-browser') if shutil.which(cmd)),None)


def recording_problem():
    if not browser():
        return 'Install Google Chrome or Chromium for tab recording.'
    encoder = shutil.which('ffmpeg') or ROOT/'.tools/ffmpeg'
    if not os.access(encoder,os.X_OK):
        return 'Install FFmpeg for recording.'
    try:
        result = subprocess.run([str(encoder),'-hide_banner','-encoders'], capture_output=True, text=True, timeout=8)
    except (OSError,subprocess.SubprocessError):
        return 'Check the FFmpeg installation.'
    if result.returncode or 'libx264' not in result.stdout.split():
        return 'Install FFmpeg with the libx264 encoder for MP4 export.'
    folder=Path(os.getenv('TURTLERIDER_DATA_DIR') or ROOT)/'recordings'
    while not folder.exists() and folder != folder.parent:
        folder=folder.parent
    if shutil.disk_usage(folder).free < 1024**3:
        return 'Free at least 1 GB before recording.'
    return ''


def main(options):
    if '--help' in options or '-h' in options:
        return
    packages = missing(options)
    if '--check' in options:
        print(' '.join(packages))
        return
    if not packages:
        return
    if not Path('/usr/bin/apt-get').exists():
        raise SystemExit('Ubuntu packages required: ' + ' '.join(packages))
    command = apt_command(packages)
    if sys.stdin.isatty():
        print('TurtleRider · sudo ' + ' '.join(command), flush=True)
        prefix = ['/usr/bin/sudo']
    else:
        if not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')) or not shutil.which('pkexec'):
            raise SystemExit('Install missing packages from Terminal: sudo apt install ' + ' '.join(packages))
        if shutil.which('zenity') and subprocess.call(['zenity','--question','--title=TurtleRider',
                '--text=Install missing Ubuntu packages?\n' + ' '.join(packages), '--ok-label=Install']):
            sys.exit(2)
        prefix = ['/usr/bin/pkexec']
    # Authentication stays with Ubuntu. No app script or user-supplied option is elevated.
    if subprocess.call(prefix + command):
        raise SystemExit('Installation did not finish. Check your connection and try sudo apt update.')
    importlib.invalidate_caches()
    if missing(options):
        raise SystemExit('Some packages are still missing. Check the installation and try again.')


if __name__ == '__main__':
    main(sys.argv[1:])
