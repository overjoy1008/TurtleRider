#!/usr/bin/env python3
"""Local-only, dependency-light desktop web application."""
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import argparse
import json
import mimetypes
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time

from engine import Engine
from tools.robot_setup import RobotSetup
from recording import Recording, MAX_CHUNK, encoder

ROOT=Path(__file__).resolve().parent


def make_server(engine,port=8768,recording=None,offline=False):
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,status,body,kind='application/json'):
            if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
            self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.end_headers()
            try:self.wfile.write(body)
            except (BrokenPipeError,ConnectionResetError):pass
        def host_ok(self):
            return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
        def do_GET(self):
            if not self.host_ok():return self.send(403,{'error':'허용되지 않은 호스트입니다.'})
            path=urlsplit(self.path).path
            if path=='/api/state':return self.send(200,engine.snapshot())
            if path=='/api/map.png':
                with engine.lock:
                    requested=parse_qs(urlsplit(self.path).query).get('r',[''])[-1]
                    data=engine.map_history.get(int(requested),b'') if requested.isdigit() else engine.png
                return self.send(200 if data else 204,data,'image/png')
            if path=='/api/camera.mjpg':
                self.send_response(200);self.send_header('Content-Type','multipart/x-mixed-replace; boundary=frame');self.send_header('Cache-Control','no-store');self.end_headers()
                session=engine.folder
                while not engine.closing.is_set() and engine.folder==session and engine.phase in ('starting','playing'):
                    with engine.lock:data=engine.jpeg
                    if data:
                        try:self.wfile.write(b'--frame\r\nContent-Type: image/jpeg\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data+b'\r\n');self.wfile.flush()
                        except (BrokenPipeError,ConnectionResetError):break
                    time.sleep(.08)
                return
            if path=='/':
                html=(ROOT/'web/index.html').read_text().replace('__TOKEN__',token)
                if recording:
                    html=html.replace('</head>','<link rel="stylesheet" href="/tour.css"></head>')
                    html=html.replace('</body>','<script src="/tour.js"></script></body>')
                return self.send(200,html.encode(),'text/html; charset=utf-8')
            assets={'/app.js','/style.css','/setup.js','/setup.css','/geometry.js','/hud.css','/hud.js','/messages.js','/demo.js',
                    '/fonts/HudWide.woff2','/fonts/Michroma-Regular.ttf','/fonts/OFL.txt'}
            if recording:assets.update(('/tour.css','/tour.js','/tour-cover.png'))
            if path in assets:
                file=ROOT/'web'/path[1:]
                mime=mimetypes.guess_type(file)[0] or 'application/octet-stream'
                return self.send(200,file.read_bytes(),mime if mime.startswith(('font/','image/')) else mime+'; charset=utf-8')
            self.send(404,{'error':'찾을 수 없습니다.'})
        def do_POST(self):
            if not self.host_ok():return self.send(403,{'error':'허용되지 않은 호스트입니다.'})
            origin=self.headers.get('Origin')
            if origin and origin not in (f'http://127.0.0.1:{self.server.server_port}',f'http://localhost:{self.server.server_port}'):
                return self.send(403,{'error':'다른 사이트의 명령을 거절했습니다.'})
            try:
                length=int(self.headers.get('Content-Length','0'))
                path=urlsplit(self.path).path
                if recording and path=='/api/record/chunk':
                    if not secrets.compare_digest(self.headers.get('X-TurtleRider-Token',''),token):
                        return self.send(403,{'error':'Invalid recording token.'})
                    if not 0<length<=MAX_CHUNK:raise ValueError('Invalid video chunk size.')
                    data=self.rfile.read(length)
                    if len(data)!=length:raise ValueError('Incomplete video chunk.')
                    recording.append(self.headers['X-Take'],int(self.headers['X-Chapter']),int(self.headers['X-Sequence']),data)
                    return self.send(200,{'ok':True})
                if not 0<length<16000:raise ValueError('요청 크기가 올바르지 않습니다.')
                data=json.loads(self.rfile.read(length))
                if not secrets.compare_digest(str(self.headers.get('X-TurtleRider-Token',data.pop('token',''))),token):return self.send(403,{'error':'인증되지 않은 명령입니다.'})
                if offline and (path.startswith('/api/setup/') or path in ('/api/connect','/api/robot-number','/api/power','/api/camera/reconnect')):
                    return self.send(403,{'error':'Offline rehearsal only.'})
                if recording and path=='/api/record/start':
                    with engine.lock:
                        if engine.phase!='playing' or not engine.folder or engine.pilot!=data['client']:
                            raise ValueError('Start recording in the active driving window.')
                        session=engine.folder.name
                    return self.send(200,recording.start(str(data['client']),session))
                if recording and path in ('/api/record/finish','/api/record/status'):
                    if path.endswith('finish'):recording.finish(data['take'])
                    return self.send(200,recording.report(data['take']))
                if recording and path=='/api/record/home':
                    recording.send_home(engine,data)
                    return self.send(200,{'ok':True})
                if recording and recording.status=='recording' and path=='/api/navigate':
                    raise ValueError('Check the route and use the guided Home button.')
                if path=='/api/setup/check':
                    if data:raise ValueError('No options accepted for a PC check.')
                    engine.check_setup()
                elif path in ('/api/setup/install','/api/setup/recording','/api/setup/files'):
                    if data!={'confirmed':True} or data['confirmed'] is not True:
                        raise ValueError('Confirm the installation from Robot setup.')
                    if path.endswith('/files'):engine.check_setup(install=True,restore=True)
                    elif path.endswith('/recording'):engine.check_setup(install=True,optional=True)
                    else:engine.check_setup(install=True)
                elif path in ('/api/setup/robot','/api/setup/robot/install','/api/setup/robot/optional','/api/setup/robot/camera'):
                    install=path!='/api/setup/robot'
                    if (set(data)!=({'number','confirmed'} if install else {'number'}) or
                            type(data['number']) is not int or not 1<=data['number']<=202 or
                            (install and data.get('confirmed') is not True)):
                        raise ValueError('Check the robot number and confirm the selected action.')
                    engine.inspect_robot(data['number'],install,optional=path.endswith(('/optional','/camera')))
                elif path=='/api/connect':engine.connect(data)
                elif path=='/api/robot-number':engine.configure_robot(data['number'])
                elif path=='/api/demo':engine.select_demo()
                elif path=='/api/disconnect':engine.disconnect()
                elif path=='/api/play':
                    with engine.lock:
                        if recording and engine.kind=='robot':
                            if (data.get('robot')!=engine.profile['host'] or data.get('route_clear') is not True
                                    or engine.connection.get('ssh') is not True
                                    or (engine.snapshot()['power']['requires_support'] and data.get('arm_supported') is not True)):
                                raise ValueError('Verify the robot, route and arm support before starting.')
                        engine.start(str(data['client']))
                elif path=='/api/input':engine.input(str(data['client']),data.get('keys',[]),data['sequence'],data.get('sent_at'),data.get('arm_keys',[]))
                elif path=='/api/stop':engine.stop(str(data.get('reason','정지')),bool(data.get('pause',True)),hard=bool(data.get('hard',True)))
                elif path=='/api/takeover':engine.take_over(str(data['client']),data.get('keys',[]),data['sequence'],data.get('sent_at'))
                elif path=='/api/resume':engine.resume(data.get('client'))
                elif path=='/api/markers':return self.send(200,engine.add_marker(data))
                elif path=='/api/markers/delete':engine.delete_marker(data['id'])
                elif path=='/api/navigate':engine.navigate(data['id'])
                elif path=='/api/limits':engine.set_limits(data)
                elif path=='/api/manual-profile':engine.set_manual_profile(str(data['profile']),data.get('client'))
                # elif path=='/api/radio/play':engine.radio_play(str(data['client']))
                # elif path=='/api/radio/stop':engine.radio_stop()
                # elif path=='/api/radio/install':engine.install_radio(data.get('confirmed',False))
                elif path=='/api/manipulator':engine.set_manipulator(str(data['client']),data['enabled'],data.get('supported',False))
                elif path=='/api/manipulator/move':return self.send(200,{'ok':True,'move_id':engine.move_manipulator(str(data['client']),data['axis'],data['value'])})
                elif path=='/api/manipulator/gripper-toggle':return self.send(200,{'ok':True,'move_id':engine.toggle_gripper(str(data['client']))})
                elif path=='/api/camera/reconnect':engine.reconnect_camera(str(data['client']))
                elif path=='/api/save':engine.commit()
                elif path=='/api/quit':
                    save=data.get('save',True)
                    if not isinstance(save,bool):raise ValueError('저장 여부는 true 또는 false여야 합니다.')
                    engine.end_session(save=save)
                elif path=='/api/power':engine.request_power(data['action'],data.get('confirmed',False),data.get('supported',False))
                elif path=='/api/exit':
                    with engine.lock:
                        if (engine.phase not in ('lobby','error','connecting') or engine.folder or engine.power['busy']
                                or (engine.robot_setup and engine.robot_setup.snapshot()['status']=='installing')):
                            raise ValueError('주행을 종료하고 초기 화면에서 Exit를 누르세요.')
                        engine.auto_connect=False
                    threading.Thread(target=engine.close,kwargs={'save':False},daemon=True).start()
                else:return self.send(404,{'error':'지원하지 않는 명령입니다.'})
                self.send(200,{'ok':True})
            except (ValueError,KeyError,TypeError) as exc:self.send(400,{'error':str(exc)})
            except Exception as exc:engine.event(str(exc),'error');self.send(500,{'error':'실행 로그를 확인하세요: '+str(exc)})
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler);server.daemon_threads=True;return server


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--demo',action='store_true');parser.add_argument('--no-browser',action='store_true');parser.add_argument('--port',type=int,default=8768)
    parser.add_argument('--record',action='store_true',help='Guide a take, record this tab only after permission, and export MP4.')
    parser.add_argument('--desktop',action='store_true',help='Open the Ubuntu app without reconnecting to a saved robot.')
    args=parser.parse_args()
    if args.record:
        try:encoder()
        except ValueError as exc:parser.exit(1,str(exc)+'\n')
    # A .deb installs read-only resources. Git checkouts keep their existing data layout.
    data_root=Path(os.environ.get('TURTLERIDER_DATA_DIR') or ROOT)
    data_root.mkdir(mode=0o700,parents=True,exist_ok=True)
    reconnect=not (args.demo or args.record or args.desktop) and (data_root/'config.json').is_file()
    setup=None if args.demo and args.record else RobotSetup()
    if not args.demo:setup.begin()
    engine=Engine(args.demo,auto_connect=reconnect,data_root=data_root,robot_setup=setup)
    if args.record:engine.set_manual_profile('safe')
    recording=Recording(data_root/'recordings') if args.record else None
    try:server=make_server(engine,args.port,recording=recording,offline=args.demo and args.record)
    except OSError:
        engine.close();parser.exit(1,'Cannot open the port. Close the existing instance or pass --port with another number.\n')
    threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}'
    print('TurtleRider · '+url,flush=True);browser=None;profile=None
    def stop(*_):threading.Thread(target=engine.close,daemon=True).start()
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    native=args.desktop or data_root != ROOT or os.environ.get('TURTLERIDER_NATIVE')=='1'
    if native and not args.no_browser and not args.record:
        browser=subprocess.Popen([sys.executable,str(ROOT/'tools/desktop.py'),'--window',url])
    elif not args.no_browser:
        from tools.dependencies import browser as find_browser
        chrome=find_browser()
        if chrome:
            profile=tempfile.TemporaryDirectory(prefix='turtlerider-browser-')
            browser=subprocess.Popen([chrome,url if args.record else '--app='+url,'--start-fullscreen' if args.record else '--window-size=1440,810','--no-first-run','--no-default-browser-check',
                                      '--disable-background-networking','--user-data-dir='+profile.name],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        else:print('Open the address above in your browser. Press Ctrl+C in this terminal to exit.',flush=True)
    window_error=False
    while not engine.closed.wait(.2):
        if browser is not None and browser.poll() is not None and not engine.closing.is_set():
            window_error=bool(browser.returncode)
            stop()
    server.shutdown();server.server_close()
    if browser and browser.poll() is None:
        browser.terminate()
        try:browser.wait(timeout=4)
        except subprocess.TimeoutExpired:browser.kill()
    if recording and recording.status=='recording':recording.finish(recording.key)
    if profile:
        try:profile.cleanup()
        except OSError:pass
    if window_error:raise SystemExit('TurtleRider window could not start. Check the desktop session.')

if __name__=='__main__':main()
