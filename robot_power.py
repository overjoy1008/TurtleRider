"""Explicit lobby power requests. Never updates firmware or changes arm torque."""
from pathlib import Path
import shlex
import subprocess
import tempfile
import queue
import threading
import time

ROOT=Path(__file__).resolve().parent

# Runs on the verified Pi, not on the notebook. Only the final shutdown command
# is privileged; all hardware checks are read-only.
REMOTE=r'''
import json,socket,subprocess,sys,time,uuid
from pathlib import Path
host,action,arm=sys.argv[1:]
if action not in ('reboot','shutdown'):raise SystemExit('Unsupported power action')
print('+ hostname',flush=True)
print(socket.gethostname(),flush=True)
if socket.gethostname()!=host:raise SystemExit('로봇 이름 불일치 · 전원 작업 중단')
password=sys.stdin.readline().rstrip('\n')
device=Path('/dev/ttyACM0')
if arm=='1' and not device.exists():raise SystemExit('OpenCR 상태를 확인할 수 없습니다. 전원을 유지하세요.')
if device.exists():
    print('+ fuser /dev/ttyACM0 (최대 6초 대기)',flush=True)
    for attempt in range(13):
        owner=subprocess.run(['fuser',str(device)],capture_output=True,text=True)
        if owner.returncode==1:break
        if owner.returncode!=0:raise SystemExit('직렬 포트 사용 상태 확인 실패 · 전원 유지')
        if attempt==12:raise SystemExit('기존 로봇 bringup이 실행 중입니다. 먼저 종료하세요. PID: '+owner.stdout.strip())
        time.sleep(.5)
if arm=='1':
    sys.path.insert(0,'/opt/ros/jazzy/lib/python3.12/site-packages')
    from dynamixel_sdk import PacketHandler,PortHandler,COMM_SUCCESS
    print('+ OpenCR 읽기 전용 확인 (1000000 baud; 재시작 없음)',flush=True)
    port=PortHandler(str(device));packet=PacketHandler(2.0)
    if not port.openPort() or not port.setBaudRate(1000000):raise SystemExit('OpenCR 연결 실패 · 전원 유지')
    def read(address,size=1):
        method=packet.read1ByteTxRx if size==1 else packet.read4ByteTxRx
        value,result,error=method(port,200,address)
        if result!=COMM_SUCCESS or error:raise RuntimeError('OpenCR 읽기 실패 · 전원 유지')
        return value
    try:
        values={'protocol':read(400,4),'ready':read(408),'state':read(411),'torque':read(199)}
        print(json.dumps(values),flush=True)
        if values['protocol'] not in (0x325A314A,0x345A314A) or values['ready']!=1:
            raise SystemExit('팔 상태를 확인할 수 없습니다. 전원을 유지하세요.')
        if values['torque']!=0 or values['state']!=2:
            raise SystemExit('팔이 아직 Off가 아닙니다. 플레이 → Manipulator Off → 초기 화면 순서로 진행하세요.')
    finally:port.closePort()
flag='-r' if action=='reboot' else '-h'
schedule=['/usr/bin/systemd-run','--quiet','--unit=turtlerider-power-'+uuid.uuid4().hex[:12],
          '--on-active=3s','--timer-property=AccuracySec=1s','/usr/sbin/shutdown',flag,'now']
command=['sudo','-k']+(['-S','-p',''] if password else ['-n'])+schedule
print('+ sudo systemd-run --on-active=3s /usr/sbin/shutdown '+flag+' now',flush=True)
result=subprocess.run(command,input=password+'\n' if password else None,capture_output=True,text=True,timeout=10)
print(result.stdout+result.stderr,flush=True)
if result.returncode:raise SystemExit('sudo 인증 또는 Ubuntu 전원 요청 실패 · 자동 재시도하지 않습니다.')
print('POWER_ACCEPTED '+action+' · 3초 뒤 실행',flush=True)
'''


def _prepare(ssh,host,arm,domain,path,on_stage,for_firmware=False,preserve_supported_hold=False):
    """Stream supported preparation; no OS command follows a failed step."""
    program=(ROOT/'power_prepare.py').read_text()
    code='source /opt/ros/jazzy/setup.bash; python3 -u -c '+shlex.quote(program)+' '+shlex.join([host,'1' if arm else '0',str(int(domain))])
    if preserve_supported_hold:code+=' --firmware-hold-preparation'
    elif for_firmware:code+=' --firmware-preparation'
    process=subprocess.Popen(['ssh','-S',str(ssh.socket),'-o','BatchMode=yes',
        '-o','ControlMaster=no','-o','ProxyCommand=/bin/false','-o','StrictHostKeyChecking=yes',
        ssh.user+'@'+ssh.ip,'bash -lc '+shlex.quote(code)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    lines=queue.Queue();output=[]
    def reader():
        try:
            for line in process.stdout:lines.put(line)
        finally:lines.put(None)
    worker=threading.Thread(target=reader,daemon=True);worker.start();deadline=time.monotonic()+210
    try:
        with path.open('a') as log:
            while True:
                if time.monotonic()>deadline:raise RuntimeError('전원 준비 시간 초과 · 재부팅/종료 명령을 보내지 않았습니다.')
                try:line=lines.get(timeout=.2)
                except queue.Empty:continue
                if line is None:break
                output.append(line);log.write(line);log.flush()
                if line.startswith('POWER_STAGE ') and on_stage:on_stage(line[12:].strip())
        if process.wait(timeout=3) or not any('PREPARATION_COMPLETE' in line for line in output):
            raise RuntimeError(''.join(output)[-1400:] or '전원 준비 실패 · 전원 유지')
    finally:
        if process.poll() is None:process.terminate()
        worker.join(timeout=1)


def _prompt_admin(host):
    """The password travels only through private pipes, never HTTP or argv."""
    answer=subprocess.run(['/usr/bin/zenity','--password','--title=TurtleRider · '+host+' · Robot sudo password'],
                          capture_output=True,text=True,timeout=120)
    if answer.returncode or not answer.stdout.rstrip('\r\n'):
        raise RuntimeError('Robot administrator authentication canceled. Power unchanged.')
    return answer.stdout.rstrip('\r\n')


def authorize(ssh,host):
    """Verify sudo before any arm preparation. Never schedule power here."""
    if ssh.host!=host or not ssh.ip:
        raise RuntimeError('Verify the robot identity before requesting power.')
    # No timestamp reuse across SSH sessions. The final action checks sudo again.
    def check(password):
        mode="-S -k -p ''" if password else '-n -k'
        data=password+'\n' if password else ''
        for test in ('/usr/bin/true','-l -- /usr/bin/systemd-run --version'):
            command='test "$(hostname)" = '+shlex.quote(host)+' || exit 42; '+\
                    'test -x /usr/bin/systemd-run && test -x /usr/sbin/shutdown && command -v fuser >/dev/null || exit 43; '+\
                    'LC_ALL=C sudo '+mode+' '+test
            response=ssh.execute(command,15,input=data)
            if response.returncode in (42,255):
                raise RuntimeError('Robot identity or SSH connection changed. No power action was sent.')
            if response.returncode==43:
                raise RuntimeError('Robot power tools missing. Open System check and check the robot.')
            if response.returncode:return False
        return True
    if check(''):return ''
    password=_prompt_admin(host)
    if not check(password):
        raise RuntimeError('Robot sudo authentication failed. Check the robot password and sudo permissions. Power unchanged.')
    return password


def request(ssh,host,action,arm,domain=82,before_power=None,on_stage=None):
    if action=='poweroff':action='shutdown'
    if action not in ('reboot','shutdown'):raise ValueError('지원하지 않는 전원 명령입니다.')
    if ssh.host!=host or not ssh.ip:raise ValueError('현재 로봇 SSH 주소를 먼저 확인하세요.')
    command='python3 -u -c '+shlex.quote(REMOTE)+' '+shlex.join([host,action,'1' if arm else '0'])
    with tempfile.NamedTemporaryFile(prefix='turtlerider-power-',suffix='.log',delete=False) as log:
        path=Path(log.name)
        log.write(f'TurtleRider · {host} · {ssh.ip} · {action}\n로봇 SSH에서 실행한 명령과 결과입니다.\n'.encode())
        log.flush()
    # A visible terminal is required before sending any power command.
    tail=['/usr/bin/tail','-n','+1','-f',str(path)]
    if Path('/usr/bin/gnome-terminal').is_file():
        opened=subprocess.run(['/usr/bin/gnome-terminal','--title=TurtleRider · Robot power','--',*tail],
                              capture_output=True,text=True,timeout=8)
        failed=opened.returncode!=0
    else:
        terminal=subprocess.Popen(['/usr/bin/xterm','-T','TurtleRider · Robot power','-e',*tail])
        time.sleep(.3)
        failed=terminal.poll() is not None
    if failed:raise RuntimeError('Cannot open the power log in Terminal. Power unchanged.')
    try:
        if on_stage:on_stage('Verifying sudo on '+host+' before power preparation…')
        with path.open('a') as log:log.write('+ Verify robot sudo and power tools before arm preparation\n')
        password=authorize(ssh,host)
        with path.open('a') as log:log.write('Robot sudo verified. Starting safety checks.\n')
        _prepare(ssh,host,arm,domain,path,on_stage)
        if before_power:before_power()
        if on_stage:on_stage('5/5 · 최종 팔 Off 확인 · Ubuntu '+action)
        result=ssh.execute(command,25,input=password+'\n')
        output=result.stdout+result.stderr
        with path.open('a') as log:log.write(output+'\n')
        if result.returncode or 'POWER_ACCEPTED '+action not in result.stdout:
            raise RuntimeError(output.strip()[-1100:] or '전원 요청을 확인하지 못했습니다. 자동 재시도하지 않습니다.')
    except Exception as exc:
        with path.open('a') as log:log.write('전원 작업 중단: '+str(exc)+'\n')
        raise
