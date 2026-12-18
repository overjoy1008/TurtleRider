"""Manipulator UI state. Lost links never become release commands."""
from pathlib import Path
import json
import math
import time

PROTOCOL=0x345A314A
TRANSITIONS={'engaging','moving_on','moving_off','releasing','requesting_on','requesting_off','requesting_move','moving_slider','jogging'}
ROOT=Path(__file__).resolve().parent


class RCArmButtons:
    """Legacy RC3/4 adapter only. RC5 executes these edges entirely on OpenCR."""
    def __init__(self):self.buttons=0;self.seen=False

    def update(self,data,enabled):
        if not isinstance(data,dict) or data.get('protocol') not in (0x31524354,0x32524354) or data.get('valid') is not True:
            self.seen=False;self.buttons=0;return None
        buttons=data.get('buttons');age=data.get('age_ms',65535)
        if not isinstance(buttons,int) or isinstance(buttons,bool) or not 0<=buttons<=1023:return None
        rising=buttons&~self.buttons if self.seen else 0
        self.buttons=buttons;self.seen=True
        if not enabled or not isinstance(age,(int,float)) or not 0<=age<=450:return None
        if buttons&(15|16|256|512):return None # Driving, profile changes, Shift and STOP take priority.
        if rising&128:return 'arm' # RC-100B 4
        if rising&64:return 'gripper' # RC-100B 3
        return None


def robot_config(host):
    try:data=json.loads((ROOT/'manipulator_config.json').read_text())[host]
    except (OSError,ValueError,KeyError):return None
    for key in ('neutral_pose','supported_pose'):
        values=data[key]
        if len(values)!=4 or any(not math.isfinite(float(v)) or abs(v)>math.pi for v in values):raise ValueError('로봇팔 자세 설정이 올바르지 않습니다.')
    percent=data.get('supported_gripper_percent',80.)
    if isinstance(percent,bool) or not isinstance(percent,(int,float)) or not math.isfinite(percent) or not 0<=percent<=100:
        raise ValueError('Off 집게 열림 설정이 올바르지 않습니다.')
    data['supported_gripper_percent']=float(percent)
    return data


def installed(ssh):
    """Receipt only. Never opens serial or starts/restarts the controller."""
    try:
        r=ssh.execute('cat ~/turtlerider-manipulator/installed.json 2>/dev/null || true',5)
        data=json.loads(r.stdout)
        return data.get('verified') is True and data.get('protocol')==PROTOCOL
    except Exception:return False


class Manipulator:
    def __init__(self,demo=False):
        self.demo=demo;self.present=demo;self.installed=demo;self.available=demo
        self.feedback_valid=demo
        self.axis_feedback=dict(rotation=demo,gripper=demo)
        self.phase='off' if demo else 'unavailable';self.progress=0;self.torque=0 if demo else None
        self.received=0.;self.error='';self.generation=0;self.pending=None;self.started=0.;self.previous_phase=self.phase
        self.lease_alive=False
        self.sliders=demo;self.rotation=0.;self.gripper=40.;self.move_id=None;self.move_axis=None;self.move_target=0.
        self.gripper_toggle=demo;self.gripper_next_open=False;self.gripper_state='idle';self.gripper_automatic=False
        self.autonomous_commands=demo;self.local_control=False;self.command_sequence=0;self.request_sequence=0;self.awaiting_sequence=False
        self.jog_supported=demo;self.pitch=-1.;self.demo_jog_axes=(0.,0.);self.demo_jog_at=0.;self.demo_jog_tick=0.
        self.demo_jog_velocity=(0.,0.)

    def prepare(self,present=False,installed=False):
        self.present=present;self.installed=installed;self.available=self.demo
        self.feedback_valid=self.demo
        self.axis_feedback=dict(rotation=self.demo,gripper=self.demo)
        if not self.demo:self.phase='waiting' if installed else 'upgrade_required' if present else 'unavailable';self.torque=None
        self.pending=None;self.error='';self.received=0.
        self.sliders=self.demo;self.move_id=None
        self.gripper_toggle=self.demo;self.gripper_state='idle';self.gripper_automatic=False
        self.autonomous_commands=self.demo;self.local_control=False;self.command_sequence=0;self.awaiting_sequence=False

    @property
    def busy(self):return self.phase in TRANSITIONS

    def request(self,on,supported=False,now=None):
        if not self.available:raise ValueError('로봇팔 On/Off 준비 상태를 먼저 확인하세요.')
        if self.busy:raise ValueError('로봇팔 전환이 끝날 때까지 기다리세요.')
        if not on and supported is not True:raise ValueError('받침과 팔 주변을 확인한 뒤 Off를 누르세요.')
        if not on:self.off_rotation_start=self.rotation;self.off_gripper_start=self.gripper
        self.generation+=1;self.previous_phase=self.phase;self.pending=(self.generation,'on' if on else 'off')
        self.request_sequence=self.command_sequence;self.awaiting_sequence=self.autonomous_commands and not self.demo
        self.phase='requesting_on' if on else 'requesting_off';self.error='';self.progress=0
        self.started=time.monotonic() if now is None else now
        return self.pending

    def acknowledge(self,generation,success,message=''):
        if generation!=self.generation:return
        if self.autonomous_commands and not self.awaiting_sequence and self.command_sequence>self.request_sequence and not success:return
        if success and self.awaiting_sequence:return # Confirm execution from Pi telemetry, not a queued service reply.
        self.pending=None
        if not success:
            self.awaiting_sequence=False
            self.phase=self.previous_phase;self.error=message or '로봇팔 요청을 확인하지 못했습니다.'
            if self.gripper_automatic:self.gripper_state='interrupted'
        elif self.demo:self.phase='moving_slider' if self.phase=='requesting_move' else 'engaging' if self.phase=='requesting_on' else 'moving_off'

    def request_move(self,axis,value,now=None):
        if axis not in ('rotation','gripper'):raise ValueError('집게 또는 좌우 회전을 선택하세요.')
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise ValueError('슬라이더 값이 올바르지 않습니다.')
        low,high=(-90,90) if axis=='rotation' else (0,100)
        if not low<=value<=high:raise ValueError('슬라이더 범위를 벗어났습니다.')
        if self.busy:raise ValueError('팔 이동이 끝날 때까지 기다리세요.')
        snapshot=self.snapshot(now)
        if not snapshot['slider_ready']:raise ValueError('Manipulator On 완료 후 팔을 조절하세요.')
        self.generation+=1;self.previous_phase=self.phase;self.pending=(self.generation,'move')
        self.request_sequence=self.command_sequence;self.awaiting_sequence=self.autonomous_commands and not self.demo
        self.move_id=self.generation;self.move_axis=axis;self.move_target=float(value)
        self.move_start=getattr(self,axis);self.move_duration=max(1.,1.875*abs(value-self.move_start)/(math.degrees(.2) if axis=='rotation' else 30.))
        self.gripper_automatic=False
        if axis=='gripper':self.gripper_next_open=value<self.move_start;self.gripper_state='idle'
        self.phase='requesting_move';self.error='';self.progress=0;self.started=time.monotonic() if now is None else now
        return self.generation

    def request_gripper_toggle(self,now=None):
        if not self.snapshot(now)['gripper_toggle_ready']:raise ValueError('Manipulator On과 새 집게 제어기 준비를 확인하세요.')
        opening=self.gripper_next_open
        generation=self.request_move('gripper',100. if opening else 0.,now)
        self.gripper_automatic=True;self.gripper_state='opening' if opening else 'closing'
        self.gripper_next_open=not opening
        return generation

    def update(self,data,now=None):
        if not isinstance(data,dict):raise ValueError('Invalid manipulator telemetry')
        self.present=True;self.installed=data.get('protocol')==PROTOCOL
        self.available=self.installed and data.get('ready') is True and data.get('valid') is True and data.get('managed') is True
        reported=str(data.get('phase','holding'))
        previous=self.phase
        self.autonomous_commands=data.get('autonomous_commands') is True
        self.local_control=data.get('local_control') is True
        self.jog_supported=data.get('jog_supported') is True
        if isinstance(data.get('pitch'),(int,float)):self.pitch=float(data['pitch'])
        seq=data.get('command_sequence')
        if isinstance(seq,int) and not isinstance(seq,bool):self.command_sequence=seq
        confirmed=self.awaiting_sequence and self.command_sequence>self.request_sequence
        if confirmed:self.awaiting_sequence=False;self.pending=None
        # Preserve an in-flight request until acknowledged or the hardware starts it.
        if not self.awaiting_sequence and (self.pending is None or reported in TRANSITIONS or reported=='holding'):self.phase=reported
        if previous in ('requesting_move','moving_slider') and reported=='on' and data.get('move_id')!=self.move_id:
            self.phase=previous
        self.sliders=data.get('sliders') is True
        self.gripper_toggle=data.get('gripper_toggle') is True
        if data.get('gripper_next') in ('open','close'):self.gripper_next_open=data['gripper_next']=='open'
        if data.get('gripper_state') in ('idle','closing','opening','contact','closed','open','interrupted'):
            self.gripper_state=data['gripper_state']
        self.feedback_valid=data.get('valid') is True
        for axis in ('rotation','gripper'):
            value=data.get(axis)
            self.axis_feedback[axis]=isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)
            if self.axis_feedback[axis]:setattr(self,axis,float(value))
        self.torque=data.get('torque');self.progress=max(0,min(100,int(data.get('progress',0))))
        self.error=str(data.get('error',''));self.lease_alive=bool(data.get('lease_alive'))
        self.received=time.monotonic() if now is None else now

    def hold(self,reason='연결 끊김 · 자세 유지'):
        self.generation+=1;self.pending=None;self.error=reason
        self.awaiting_sequence=False;self.local_control=False
        if self.gripper_state in ('closing','opening'):self.gripper_state='interrupted'
        # Unknown/lost telemetry is not evidence of torque OFF.
        if self.phase not in ('off','unavailable','upgrade_required'):self.phase='holding'
        self.lease_alive=False
        self.move_id=None

    def demo_jog(self,yaw,pitch,now):
        if not self.demo or self.phase not in ('on','jogging') or self.torque!=1:return
        if self.phase=='on' and (yaw or pitch):self.phase='jogging';self.demo_jog_tick=now;self.demo_jog_velocity=(0.,0.)
        self.demo_jog_axes=(float(yaw),float(pitch));self.demo_jog_at=now

    def demo_tick(self,now,lease_alive=True):
        if not self.demo:return
        if not lease_alive and not self.local_control:
            if self.phase!='off':self.hold()
            return
        self.available=True;self.received=now;self.lease_alive=True
        if self.pending:
            self.local_control=True
            generation,_=self.pending;self.acknowledge(generation,True);self.started=now
        elapsed=now-self.started
        if self.phase=='engaging':
            self.progress=min(100,int(elapsed/4*100));self.torque=1
            if elapsed>=4:self.phase='moving_on';self.started=now;self.progress=0
        elif self.phase in ('moving_on','moving_off'):
            duration=6/1.50;self.progress=min(100,int(elapsed/duration*100))
            if self.phase=='moving_off':
                u=min(1.,max(0.,elapsed/duration));s=u*u*u*(10+u*(-15+6*u))
                self.rotation=self.off_rotation_start*(1-s);self.gripper=self.off_gripper_start+(80-self.off_gripper_start)*s
            if elapsed>=duration:
                self.phase='on' if self.phase=='moving_on' else 'releasing';self.started=now;self.progress=0
        elif self.phase=='releasing':
            self.progress=min(100,int(elapsed/4*100))
            if elapsed>=4:self.phase='off';self.torque=0;self.progress=100;self.local_control=False
        elif self.phase=='moving_slider':
            u=min(1.,max(0.,elapsed/self.move_duration));s=u*u*u*(10+u*(-15+6*u))
            setattr(self,self.move_axis,self.move_start+(self.move_target-self.move_start)*s);self.progress=int(u*100)
            if u>=1:
                self.phase='on'
                if self.gripper_automatic:self.gripper_state='open' if self.move_target==100 else 'closed'
        elif self.phase=='jogging':
            dt=min(.05,max(0.,now-self.demo_jog_tick));self.demo_jog_tick=now
            yaw,pitch=self.demo_jog_axes if now-self.demo_jog_at<=.25 else (0.,0.)
            vy,vp=self.demo_jog_velocity;ty,tp=.25*yaw,.18*pitch
            vy+=max(-(1. if not yaw else .6)*dt,min((1. if not yaw else .6)*dt,ty-vy))
            vp+=max(-(.7 if not pitch else .45)*dt,min((.7 if not pitch else .45)*dt,tp-vp));self.demo_jog_velocity=(vy,vp)
            self.rotation=max(-90.,min(90.,self.rotation+math.degrees(vy)*dt))
            self.pitch=max(-1.5,min(.5,self.pitch+vp*dt))
            if not yaw and not pitch and abs(vy)<1e-8 and abs(vp)<1e-8:self.phase='on'

    def snapshot(self,now=None):
        now=time.monotonic() if now is None else now
        fresh=self.demo or bool(self.received and now-self.received<1.5)
        phase=self.phase if fresh or self.local_control or self.awaiting_sequence or self.phase in ('unavailable','upgrade_required','waiting') else 'holding'
        labels={'off':'Off · 토크 해제','on':'On · 자세 유지','engaging':'토크 올리는 중','moving_on':'기본 자세로 이동 중',
                'moving_off':'받침 자세로 이동 중','releasing':'토크 내리는 중','holding':'자세 유지',
                'requesting_on':'On 준비 중','requesting_off':'Off 준비 중','waiting':'로봇팔 준비 중',
                'upgrade_required':'로봇팔 기능 적용 필요','unavailable':'로봇팔 없음','error':'자세 유지 · 확인 필요',
                'requesting_move':'팔 이동 준비 중','moving_slider':'팔 이동 중','jogging':'팔 실시간 조정'}
        return {'present':self.present,'installed':self.installed,'available':self.available and fresh,
                'phase':phase,'busy':phase in TRANSITIONS,'torque':self.torque,'progress':self.progress,
                'connected':fresh,'status':labels.get(phase,'자세 유지'),'error':self.error,
                'feedback_valid':fresh and self.feedback_valid,'axis_feedback':dict(self.axis_feedback),
                'autonomous_commands':self.autonomous_commands,'local_control':self.local_control,'command_sequence':self.command_sequence,
                'jog_supported':self.jog_supported,'pitch':self.pitch,
                'sliders':self.sliders,'rotation':self.rotation,'gripper':self.gripper,
                'move_id':self.move_id,
                'slider_ready':self.sliders and self.available and fresh and phase=='on' and self.torque==1,
                'gripper_toggle':self.gripper_toggle,'gripper_next':'open' if self.gripper_next_open else 'close','gripper_state':self.gripper_state,
                'gripper_toggle_ready':self.gripper_toggle and self.available and fresh and phase=='on' and self.torque==1,
                'release_requires_support':True,'ramp_seconds':4}


def prepare_remote(ssh,host,domain,folder,workspace=None):
    """Runtime files only. This function never installs firmware or restarts a board."""
    import shlex
    import subprocess
    import yaml
    if workspace is None:
        from manipulator_build import cached
        workspace=cached(ssh)
    config=robot_config(host)
    if config is None:raise ValueError('이 로봇의 팔 받침 자세가 설정되지 않았습니다.')
    if not installed(ssh):raise ValueError('완만한 Manipulator On/Off 펌웨어를 먼저 적용해야 합니다. 보드 재시작에는 사전 허용이 필요합니다.')
    query='''import json,subprocess,pathlib
rows=[]
for row in subprocess.check_output(['ps','-eo','pid,args'],text=True).splitlines():
 parts=row.strip().split(None,1)
 if len(parts)==2 and parts[1].startswith('/opt/ros/jazzy/lib/controller_manager/ros2_control_node'):
  env=pathlib.Path('/proc/'+parts[0]+'/environ').read_bytes().split(bytes([0]))
  fields=dict(v.decode().split('=',1) for v in env if b'=' in v)
  rows.append({'pid':int(parts[0]),'domain':fields.get('ROS_DOMAIN_ID'),'managed':fields.get('TURTLERIDER_MANAGED_ARM'),
               'rest':fields.get('TURTLERIDER_ARM_REST'),'rest_gripper':fields.get('TURTLERIDER_ARM_REST_GRIPPER'),
               'workspace':fields.get('TURTLERIDER_ARM_WORKSPACE')})
print(json.dumps(rows))
'''
    response=ssh.execute('python3 -c '+shlex.quote(query),7)
    if response.returncode:raise ValueError('기존 팔 제어기를 확인하지 못했습니다.')
    active=json.loads(response.stdout)
    if active:
        if len(active)!=1 or str(active[0]['domain'])!=str(domain) or active[0]['managed']!='1':
            raise ValueError('기존 팔 bringup을 먼저 종료하세요. 프로그램은 제어기나 보드를 자동 재시작하지 않습니다.')
        try:
            rest=[float(v) for v in active[0]['rest'].split(',')]
            matches=len(rest)==4 and all(abs(a-b)<1e-6 for a,b in zip(rest,config['supported_pose'])) and abs(float(active[0]['rest_gripper'])-config['supported_gripper_percent'])<1e-6
        except (ValueError,TypeError,KeyError,AttributeError):matches=False
        if not matches:raise ValueError('Off 자세 설정이 바뀌었습니다. 기존 팔 bringup을 정상 종료한 뒤 다시 플레이하세요. 보드 재시작은 필요하지 않습니다.')
        if active[0].get('workspace')==workspace:return None
        from controller_handoff import replace
        replace(ssh,host,domain,active[0])
    response=ssh.execute('cat ~/turtlebot3_ws/src/turtlebot3_manipulation_bringup/config/hardware_controller_manager.yaml',7)
    if response.returncode:raise ValueError('로봇의 팔 제어 설정을 읽지 못했습니다.')
    params=yaml.safe_load(response.stdout)
    params['controller_manager']['ros__parameters']['update_rate']=50
    params['arm_controller']['ros__parameters']['state_publish_rate']=50.
    local=Path(folder)/'arm_controllers.yaml';local.write_text(yaml.safe_dump(params,sort_keys=False))
    sid=Path(folder).name
    if not all(c.isalnum() or c in '-_' for c in sid):raise ValueError('Invalid session directory')
    target='turtlerider-manipulator/runtime/'+sid
    response=ssh.execute('mkdir -p ~/'+target,7)
    if response.returncode:raise ValueError('팔 실행 폴더를 준비하지 못했습니다.')
    subprocess.run(['scp','-q','-o','ControlPath='+str(ssh.socket),'-o','BatchMode=yes',
                    str(ROOT/'manipulator.launch.py'),str(local),f'{ssh.user}@{ssh.ip}:~/{target}/'],check=True,timeout=15)
    neutral=shlex.quote(','.join(map(str,config['neutral_pose'])))
    rest=shlex.quote(','.join(map(str,config['supported_pose'])))
    rest_gripper=shlex.quote(str(config['supported_gripper_percent']))
    overlay='source "$HOME/'+workspace+'/install/local_setup.bash"; '
    return overlay+f'export TURTLERIDER_MANAGED_ARM=1 TURTLERIDER_ARM_WORKSPACE={shlex.quote(workspace)} TURTLERIDER_ARM_NEUTRAL={neutral} TURTLERIDER_ARM_REST={rest} TURTLERIDER_ARM_REST_GRIPPER={rest_gripper}; '+\
           f'exec ros2 launch "$HOME/{target}/manipulator.launch.py" params_file:="$HOME/{target}/arm_controllers.yaml"'
