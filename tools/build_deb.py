"""Build a data-free, architecture-independent Ubuntu package from a release checkout."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from desktop import desktop_entry
from dependencies import DEB_DEPENDS

ROOT = Path(__file__).resolve().parents[1]
FILES = """
app.py askpass.py camera_retry.py controller_handoff.py core.py discovery.py engine.py
hud_telemetry.py manipulator.py manipulator.launch.py manipulator_build.py
manipulator_config.json manual.launch.py nav_config.py power_prepare.py recording.py
remote_control.py robot.py robot_geometry.json robot_geometry.py robot_power.py run.sh
tools/find_robot.sh tools/desktop.py tools/dependencies.py tools/robot_setup.py tools/setup_host.py tools/setup_files.py tools/components.json
""".split()


def write(root, rel, content, mode=0o644):
    out = root/rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content)
    out.chmod(mode)


def build(output, version):
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)*', version):
        raise ValueError('Expected a numeric dotted version')
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        dest = stage/'usr/share/turtlerider'
        # Only tracked UI and hardware sources. No local credentials, sessions, or captures.
        tracked = subprocess.check_output(
            ['git','ls-files','-z','--','web','manipulator_hardware'], cwd=ROOT
        ).decode().strip('\0').split('\0')
        if 'web/index.html' not in tracked or 'manipulator_hardware/LICENSE' not in tracked:
            raise ValueError('Build from the published TurtleRider Git checkout.')
        for name in FILES + tracked:
            src = ROOT/name
            if src.is_symlink() or not src.resolve().is_relative_to(ROOT) or not src.is_file():
                raise ValueError(name)
            target = dest/name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
            target.chmod(0o755 if name in ('run.sh','askpass.py','tools/find_robot.sh') else 0o644)
        write(stage,'usr/bin/turtlerider','''#!/bin/sh
export TURTLERIDER_DATA_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/TurtleRider"
exec /bin/bash /usr/share/turtlerider/run.sh "$@"
''',0o755)
        write(stage,'usr/share/applications/TurtleRider.desktop',desktop_entry())
        write(stage,'usr/share/icons/hicolor/scalable/apps/turtlerider.svg',(ROOT/'web/turtlerider.svg').read_text())
        write(stage,'usr/share/doc/turtlerider/copyright',
              'TurtleRider — https://github.com/overjoy1008/TurtleRider\n\n' +
              (ROOT/'manipulator_hardware/LICENSE').read_text() + '\n' + (ROOT/'web/fonts/OFL.txt').read_text())
        size = sum((p.stat().st_size+1023)//1024 for p in stage.rglob('*') if p.is_file())
        write(stage,'DEBIAN/control',f"""Package: turtlerider
Version: {version}
Architecture: all
Maintainer: overjoy1008 <120941633+overjoy1008@users.noreply.github.com>
Section: education
Priority: optional
Installed-Size: {size}
Depends: {', '.join(DEB_DEPENDS)}
Homepage: https://github.com/overjoy1008/TurtleRider
Description: TurtleRider - TurtleBot3 driving HUD
 Practice in Demo or connect to a prepared TurtleBot3 Waffle Pi.
 Drive, save a map, revisit markers and control a compatible arm.
""")
        subprocess.run(['desktop-file-validate',stage/'usr/share/applications/TurtleRider.desktop'], check=True)
        subprocess.run(['dpkg-deb','--root-owner-group','-Zxz','--build',stage,output],check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--version',required=True)
    args = parser.parse_args()
    build(args.output,args.version)
