"""Reconnect only the camera launch in this robot/domain; no base/arm changes."""
import json
import shlex

QUERY=r'''
import json,os,pathlib,sys
domain=sys.argv[1];rows=[]
for path in pathlib.Path('/proc').iterdir():
 if not path.name.isdigit():continue
 try:
  cmd=(path/'cmdline').read_bytes().replace(bytes([0]),b' ').decode()
  if not cmd.startswith(('/usr/bin/python3 /opt/ros/jazzy/bin/ros2 launch turtlebot3_bringup camera.launch.py','/opt/ros/jazzy/bin/ros2 launch turtlebot3_bringup camera.launch.py')) or path.stat().st_uid!=os.getuid():continue
  pid=int(path.name)
  if os.getpgid(pid)!=pid:continue
  fields=dict(v.decode().split('=',1) for v in (path/'environ').read_bytes().split(bytes([0])) if b'=' in v)
  if fields.get('ROS_DOMAIN_ID')!=domain:continue
  rows.append({'pid':pid,'start':(path/'stat').read_text().split()[21],'tag':'camera'})
 except (OSError,ValueError):continue
print(json.dumps(rows))
'''

def restart(ssh,domain,session,owned,publisher_present=False):
    response=ssh.execute('python3 -c '+shlex.quote(QUERY)+' '+shlex.quote(str(domain)),8)
    if response.returncode:raise RuntimeError('카메라 프로세스를 확인하지 못했습니다.')
    targets={item['pid']:item for item in json.loads(response.stdout)}
    for item in owned:targets[item['pid']]=item
    for item in targets.values():
        print('로봇 SSH$ 카메라 launch 정상 종료 · PID '+str(item['pid']),flush=True)
        ssh.stop_remote(item)
    if targets:
        wait=r'''import json,pathlib,sys,time
items=json.loads(sys.argv[1]);deadline=time.monotonic()+6
while True:
 active=[]
 for item in items:
  p=pathlib.Path('/proc')/str(item['pid'])/'stat'
  try:
   if p.read_text().split()[21]==item['start']:active.append(item['pid'])
  except OSError:pass
 if not active:break
 if time.monotonic()>deadline:raise SystemExit('카메라 종료 대기 실패 · 주행·팔 프로세스는 유지합니다.')
 time.sleep(.2)
'''
        result=ssh.execute('python3 -c '+shlex.quote(wait)+' '+shlex.quote(json.dumps(list(targets.values()))),9)
        if result.returncode:raise RuntimeError(result.stderr.strip() or '카메라 정상 종료 대기 실패')
    if publisher_present and not targets:return None
    command='source /opt/ros/jazzy/setup.bash; if [ -r ~/turtlebot3_ws/install/setup.bash ]; then source ~/turtlebot3_ws/install/setup.bash; fi; '
    command+=f'export ROS_DOMAIN_ID={int(domain)} RMW_IMPLEMENTATION=rmw_fastrtps_cpp; '
    command+='if [ -f ~/tb3_camera_ws/install/local_setup.bash ]; then source ~/tb3_camera_ws/install/local_setup.bash; fi; '
    command+='exec ros2 launch turtlebot3_bringup camera.launch.py'
    print('로봇 SSH$ ros2 launch turtlebot3_bringup camera.launch.py · 카메라만 재연결',flush=True)
    return ssh.start_remote(command,'camera',session)
