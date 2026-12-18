"""Opt-in browser video clips and local MP4 export. Never opens a capture device."""
from datetime import datetime
from pathlib import Path
import os
import secrets
import shutil
import subprocess
import threading

ROOT=Path(__file__).resolve().parent
CHAPTERS=('setup','drive','marker','home','arm','save')
MAX_CHUNK=12*1024**2


def encoder():
    program=shutil.which('ffmpeg') or ROOT/'.tools/ffmpeg'
    if not os.access(program,os.X_OK):
        raise ValueError('Install FFmpeg with sudo apt install ffmpeg and restart recording mode.')
    return str(program)


def assemble(folder):
    """Normalize each tab clip independently, including any capture-size changes."""
    folder=Path(folder)
    files=sorted(folder.glob('[0-9][0-9]-*.webm'))
    if not files:raise ValueError('No video clips were saved.')
    args=[encoder(),'-nostdin','-hide_banner','-loglevel','error','-y']
    filters=[]
    for index,file in enumerate(files):
        args+=['-threads','2','-i',str(file)]
        filters.append(f'[{index}:v]setpts=PTS-STARTPTS,fps=30,'
                       'scale=1920:1080:force_original_aspect_ratio=decrease:force_divisible_by=2,'
                       f'pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{index}]')
    filters.append(''.join(f'[v{i}]' for i in range(len(files)))+f'concat=n={len(files)}:v=1:a=0[out]')
    tmp=folder/'draft.mp4'
    args+=['-filter_complex_threads','3','-filter_complex',';'.join(filters),'-map','[out]',
           '-c:v','libx264','-threads','4','-preset','veryfast','-crf','19','-movflags','+faststart',str(tmp)]
    result=subprocess.run(args,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,text=True)
    if result.returncode or not tmp.exists() or tmp.stat().st_size<1024:
        (folder/'export.log').write_text(result.stderr)
        raise ValueError('Export failed. Original clips are safe. See export.log in the take folder.')
    return tmp.replace(folder/'TurtleRider.mp4')


class Recording:
    def __init__(self,root=None):
        self.root=Path(root or ROOT/'recordings')
        self.lock=threading.Lock()
        self.key=None
        self.folder=None
        self.status='idle'
        self.error=''
        self.worker=None

    def start(self,owner,session):
        with self.lock:
            encoder()
            if self.status in ('recording','exporting'):raise ValueError('Another recording is active.')
            if shutil.disk_usage(self.root.parent).free<1024**3:raise ValueError('Free at least 1 GB before recording.')
            self.key=secrets.token_hex(16)
            self.owner=owner
            self.session=session
            self.home_sent=False
            self.folder=self.root/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+self.key[:6])
            self.folder.mkdir(parents=True,mode=0o700)
            self.sequence=0
            self.chapter=-1
            self.status='recording'
            self.error=''
            return dict(take=self.key,folder=str(self.folder))

    def check(self,key):
        if not self.key or not secrets.compare_digest(str(key),self.key):raise ValueError('Unknown recording.')

    def append(self,key,chapter,sequence,body):
        with self.lock:
            self.check(key)
            if self.status!='recording' or not 0<=chapter<len(CHAPTERS) or chapter<self.chapter:
                raise ValueError('Invalid recording chapter.')
            if sequence!=self.sequence:raise ValueError('Out-of-order video chunk.')
            if not 0<len(body)<=MAX_CHUNK:raise ValueError('Invalid video chunk size.')
            if chapter!=self.chapter and not body.startswith(b'\x1a\x45\xdf\xa3'):
                raise ValueError('A new clip requires a WebM header.')
            if shutil.disk_usage(self.folder).free<256*1024**2:raise ValueError('Recording stopped. Disk space is low.')
            path=self.folder/f'{chapter+1:02d}-{CHAPTERS[chapter]}.webm'
            with path.open('ab') as stream:stream.write(body)
            self.sequence+=1
            self.chapter=chapter

    def send_home(self,engine,data):
        with self.lock:
            self.check(data['take'])
            if (self.status!='recording' or self.owner!=data['client'] or self.session!=data['session']
                    or self.home_sent):raise ValueError('No pending Home action for this take.')
            engine.record_home(data)
            self.home_sent=True

    def finish(self,key):
        with self.lock:
            self.check(key)
            if self.status!='recording':return
            if not self.sequence:
                self.status='empty'
                return
            self.status='exporting'
            self.worker=threading.Thread(target=self.export,name='video-export',daemon=False)
            self.worker.start()

    def export(self):
        try:
            video=assemble(self.folder)
            print('TurtleRider · Saved '+str(video),flush=True)
            with self.lock:self.status='ready'
        except Exception as exc:
            with self.lock:self.status='error';self.error=str(exc)

    def report(self,key):
        with self.lock:
            self.check(key)
            return dict(status=self.status,error=self.error,folder=str(self.folder))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Rebuild a TurtleRider recording from its WebM clips.')
    parser.add_argument('folder',type=Path)
    print(assemble(parser.parse_args().folder))
