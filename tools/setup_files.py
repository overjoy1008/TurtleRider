"""Restore only absent, pinned launch, discovery and controller files. Never replace edits."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=json.loads(Path(__file__).with_name('components.json').read_text())
BASE=('manual.launch.py','tools/find_robot.sh')


def missing():
    return [name for name in MANIFEST['files'] if not (ROOT/name).is_file()]


def recover(names):
    if not re.fullmatch('[0-9a-f]{40}',MANIFEST['commit']):
        raise ValueError('Invalid release manifest.')
    with tempfile.TemporaryDirectory(prefix='turtlerider-sources-') as temp:
        downloads=[]
        for name in names:
            if name not in MANIFEST['files'] or not (name in (*BASE,'manipulator.launch.py') or
                    name.startswith('manipulator_hardware/turtlebot3_manipulation_hardware/')):
                raise ValueError('File is outside the component list.')
            dest=ROOT/name
            if '..' in Path(name).parts or dest.resolve()!=dest:
                raise ValueError('Check the component path.')
            if dest.exists():continue
            url='https://raw.githubusercontent.com/overjoy1008/TurtleRider/'+MANIFEST['commit']+'/'+name
            print('Downloading',name,flush=True)
            with urllib.request.urlopen(url,timeout=30) as response:
                data=response.read(2_000_000)
            if hashlib.sha256(data).hexdigest()!=MANIFEST['files'][name]:
                raise ValueError('File verification failed. No code was copied.')
            source=Path(temp)/str(len(downloads))
            source.write_bytes(data)
            source.chmod(0o755 if name.endswith('.sh') else 0o644)
            downloads.append((source,dest))
        for source,dest in downloads:
            if dest.exists() or dest.resolve()!=dest:continue
            if ROOT==Path('/usr/share/turtlerider'):
                subprocess.run(['sudo','/usr/bin/mkdir','-p',str(dest.parent)],check=True)
                subprocess.run(['sudo','/usr/bin/cp','--no-clobber','--preserve=mode',str(source),str(dest)],check=True)
            else:
                dest.parent.mkdir(parents=True,exist_ok=True)
                with dest.open('xb') as file:file.write(source.read_bytes())
                dest.chmod(source.stat().st_mode & 0o777)


if __name__=='__main__':
    try:
        selected=[name for name in missing() if name in sys.argv[1:]]
        if selected:
            print('TurtleRider · Restore missing code on this PC\n'+'\n'.join(selected))
            if input('Download verified files from overjoy1008/TurtleRider? [y/N] ').lower() not in ('y','yes'):
                sys.exit(2)
            recover(selected)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print('Recovery stopped:',exc)
        input('Press Enter to return to TurtleRider.')
        sys.exit(1)
