"""Replace one verified old TurtleRider ROS bringup, preserving arm torque."""
import json
from pathlib import Path
import shlex

ROOT=Path(__file__).resolve().parent
QUERY=r'''
import json,os,pathlib,subprocess
rows=[]
for line in subprocess.check_output(['ps','-eo','pid,args'],text=True).splitlines():
 parts=line.strip().split(None,1)
 if len(parts)!=2 or not parts[1].startswith('/opt/ros/jazzy/lib/controller_manager/ros2_control_node'):continue
 root=pathlib.Path('/proc')/parts[0]
 fields=dict(v.decode().split('=',1) for v in (root/'environ').read_bytes().split(bytes([0])) if b'=' in v)
 rows.append({'pid':int(parts[0]),'start':(root/'stat').read_text().split()[21],
  'domain':fields.get('ROS_DOMAIN_ID'),'managed':fields.get('TURTLERIDER_MANAGED_ARM'),
  'workspace':fields.get('TURTLERIDER_ARM_WORKSPACE'),'pgid':os.getpgid(int(parts[0]))})
print(json.dumps(rows))
'''
REMOTE=r'''
import json,os,pathlib,signal,socket,sys,time
host,domain,expected,source=json.loads(sys.argv[1])
if socket.gethostname()!=host:raise RuntimeError('로봇 이름 불일치 · 제어기를 유지합니다.')
root=pathlib.Path('/proc')/str(expected['pid'])
def verified():
 if not root.exists():return False
 fields=dict(v.decode().split('=',1) for v in (root/'environ').read_bytes().split(bytes([0])) if b'=' in v)
 command=(root/'cmdline').read_bytes().replace(bytes([0]),b' ').decode()
 if root.stat().st_uid!=os.getuid() or (root/'stat').read_text().split()[21]!=expected['start']:
  raise RuntimeError('기존 제어기 PID가 바뀌었습니다. 자동 종료하지 않습니다.')
 if not command.startswith('/opt/ros/jazzy/lib/controller_manager/ros2_control_node') or fields.get('TURTLERIDER_MANAGED_ARM')!='1' or fields.get('TURTLERIDER_ARM_WORKSPACE')!=expected['workspace'] or fields.get('ROS_DOMAIN_ID')!=str(domain):
  raise RuntimeError('TurtleRider 전용 제어기가 아닙니다. 자동 종료하지 않습니다.')
 return True
if not verified():print('HANDOFF_COMPLETE · 기존 제어기는 이미 종료됨',flush=True);raise SystemExit(0)
namespace={'__name__':'turtlerider_handoff_runtime'};exec(compile(source,'power_prepare.py','exec'),namespace)
runtime=namespace['RosRuntime'](domain)
try:
 print('+ 기존 제어기 바퀴 STOP · 팔 동작 완료 대기',flush=True)
 runtime.stop_wheels();runtime.lock_wheels()
 busy={'engaging','moving_on','moving_off','releasing','moving_slider','jogging'}
 runtime.wait(lambda:runtime.fresh() and runtime.state.get('ready') and runtime.state.get('phase') not in busy,120,'팔 동작 완료를 확인하지 못했습니다. 기존 제어기와 토크를 유지합니다.')
 before=runtime.state.get('torque')
 print('+ 팔 Hold · 현재 자세와 토크 유지 (Off 아님)',flush=True)
 runtime.call('hold',runtime.Trigger.Request())
 runtime.wait(lambda:runtime.fresh() and runtime.state.get('phase') in ('holding','off') and runtime.state.get('torque')==before,10,'팔 자세 유지를 확인하지 못했습니다. 기존 제어기를 유지합니다.')
 runtime.lock_wheels()
 print('토크 유지 확인:',before,flush=True)
 if verified():
  pgid=os.getpgid(expected['pid']);leader=pathlib.Path('/proc')/str(pgid)
  command=(leader/'cmdline').read_bytes().replace(bytes([0]),b' ').decode() if leader.exists() else ''
  if pgid==expected['pgid'] and pgid!=os.getpgrp() and leader.exists() and leader.stat().st_uid==os.getuid() and 'turtlerider-manipulator/runtime/' in command and 'manipulator.launch.py' in command:
   print('+ SIGINT · 기존 TurtleRider ros2 launch 그룹',pgid,flush=True);os.killpg(pgid,signal.SIGINT)
  else:
   print('+ SIGINT · 확인된 구버전 제어기 PID',expected['pid'],flush=True);os.kill(expected['pid'],signal.SIGINT)
 deadline=time.monotonic()+15
 while root.exists():
  if time.monotonic()>deadline:raise RuntimeError('기존 제어기 정상 종료 대기 실패 · 강제 종료·보드 재시작 없음')
  time.sleep(.2)
 result=namespace['port_owners']()
 if result:raise RuntimeError('직렬 포트가 아직 사용 중입니다. 새 bringup을 시작하지 않습니다.')
 print('HANDOFF_COMPLETE · 직렬 포트 해제 · 팔 토크 유지 · 보드 재시작 없음',flush=True)
finally:runtime.close()
'''

def inspect(ssh):
    response=ssh.execute('python3 -c '+shlex.quote(QUERY),8)
    if response.returncode:raise RuntimeError('기존 제어기 조회 실패: '+response.stderr.strip())
    return json.loads(response.stdout)

def replace(ssh,host,domain,active):
    if active.get('managed')!='1' or str(active.get('domain'))!=str(domain) or not str(active.get('workspace','')).startswith('turtlerider-manipulator/slider_ws/'):
        raise ValueError('교체할 수 있는 기존 TurtleRider 제어기가 아닙니다.')
    # Reinspect the PID immediately before the replacement; never trust a cached PID.
    found=next((item for item in inspect(ssh) if item['pid']==active['pid']),None)
    if found is None:return
    if found.get('workspace')!=active.get('workspace') or (active.get('start') is not None and found['start']!=active['start']):
        raise RuntimeError('조회 중 제어기가 바뀌었습니다. 현재 제어기를 유지합니다.')
    payload=json.dumps([host,int(domain),found,(ROOT/'power_prepare.py').read_text()])
    code='source /opt/ros/jazzy/setup.bash; python3 -u -c '+shlex.quote(REMOTE)+' '+shlex.quote(payload)
    print('로봇 SSH$ 구버전 TurtleRider 정상 종료 · 현재 팔 자세·토크 유지 · 보드 재시작 없음',flush=True)
    response=ssh.execute('bash -lc '+shlex.quote(code),165)
    print(response.stdout,flush=True)
    if response.returncode or 'HANDOFF_COMPLETE' not in response.stdout:
        raise RuntimeError((response.stdout+response.stderr)[-1500:] or '기존 제어기를 유지합니다. 새 bringup은 시작하지 않았습니다.')

if __name__=='__main__':
    from robot import SSH
    from manipulator_build import bundle
    config=json.loads((ROOT/'config.json').read_text());ssh=SSH()
    try:
        ssh.connect(config['host'],config['user'],'',lambda key,value:print('현재 로봇 주소:',value,flush=True) if key=='address' else None,refresh=True)
        active=inspect(ssh);print('기존 제어기:',json.dumps(active,ensure_ascii=False),flush=True)
        if len(active)>1:raise RuntimeError('제어기가 여러 개이므로 자동 종료하지 않습니다.')
        if active and active[0].get('workspace')!=bundle()[2]:replace(ssh,config['host'],config['domain'],active[0])
        else:print('교체할 구버전 제어기 없음',flush=True)
    finally:ssh.close()
