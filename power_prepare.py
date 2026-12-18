"""Runs on the Pi only after a supported power action is confirmed in the UI.

No OS power command or board reset is issued here. Errors preserve arm torque.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import time


def prepare(runtime,arm,stage):
    stage('1/5 · 바퀴 정지')
    runtime.stop_wheels()
    runtime.wait(runtime.stopped,10,'바퀴 정지를 확인하지 못했습니다.')
    stage('2/5 · RC 입력 무시 · 바퀴 정지 유지')
    runtime.lock_wheels()
    if arm:
        stage('3/5 · 받침 자세 이동 · 완만한 Manipulator Off')
        runtime.arm_off()
        runtime.wait(runtime.is_off,150,'팔 Off 확인 실패 · 현재 토크를 유지합니다.')
    runtime.lock_wheels()
    stage('4/5 · 팔 Off 확인 완료 · 관련 ROS 종료 준비')


def port_owners():
    result=subprocess.run(['fuser','/dev/ttyACM0'],capture_output=True,text=True)
    if result.returncode not in (0,1):raise RuntimeError('직렬 포트 점유 상태를 확인하지 못했습니다.')
    return [int(p) for p in result.stdout.split()]


def owner_info(pid):
    root=Path('/proc')/str(pid)
    command=(root/'cmdline').read_bytes().replace(b'\0',b' ').decode()
    env=dict(item.split('=',1) for item in (root/'environ').read_bytes().decode().split('\0') if '=' in item)
    # Stop only the identified TurtleRider/standard TurtleBot serial owner.
    if root.stat().st_uid!=os.getuid() or not (
        ('ros2_control_node' in command and ('turtlerider-manipulator/' in command or 'turtlebot3_manipulation' in command))
        or '/turtlebot3_node' in command):
        raise RuntimeError('자동 종료 대상이 아닌 OpenCR 점유 프로세스: '+str(pid)+' '+command)
    return {'pid':pid,'start':(root/'stat').read_text().split()[21],'command':command,'domain':env.get('ROS_DOMAIN_ID','82')}


def stop_owners(owners):
    for owner in owners:
        root=Path('/proc')/str(owner['pid'])
        if root.exists() and (root/'stat').read_text().split()[21]==owner['start']:
            pgid=os.getpgid(owner['pid']);leader=Path('/proc')/str(pgid)
            command=(leader/'cmdline').read_bytes().replace(b'\0',b' ').decode() if leader.exists() else ''
            if pgid!=os.getpgrp() and leader.exists() and leader.stat().st_uid==os.getuid() and 'turtlerider-manipulator/runtime/' in command and 'manipulator.launch.py' in command:
                print('+ SIGINT · TurtleRider launch 그룹 '+str(pgid),flush=True);os.killpg(pgid,signal.SIGINT)
            else:
                print('+ SIGINT · '+str(owner['pid'])+' · '+owner['command'],flush=True);os.kill(owner['pid'],signal.SIGINT)
    deadline=time.monotonic()+10
    while port_owners():
        if time.monotonic()>deadline:raise RuntimeError('ROS 제어기가 아직 종료되지 않았습니다. 전원은 유지합니다.')
        time.sleep(.2)


class RosRuntime:
    def __init__(self,domain):
        os.environ.update(ROS_DOMAIN_ID=str(domain),RMW_IMPLEMENTATION='rmw_fastrtps_cpp')
        import rclpy
        from rclpy.context import Context
        from rclpy.node import Node
        from rclpy.executors import SingleThreadedExecutor
        from rclpy.qos import QoSProfile,ReliabilityPolicy,DurabilityPolicy
        from rclpy.duration import Duration
        from std_msgs.msg import String,UInt64
        from std_srvs.srv import Trigger,SetBool
        from geometry_msgs.msg import TwistStamped
        from nav_msgs.msg import Odometry
        self.rclpy=rclpy;self.context=Context();rclpy.init(context=self.context)
        self.node=Node('turtlerider_supported_power_prepare',context=self.context)
        self.executor=SingleThreadedExecutor(context=self.context);self.executor.add_node(self.node)
        self.state={};self.at=0.;self.velocity=None;self.velocity_at=0.;self.sequence=0
        self.keep_stopped=False;self.stop_future=None;self.stop_sent_at=0.;self.stop_error=''
        self.UInt64=UInt64;self.Twist=TwistStamped
        self.Trigger=Trigger;self.SetBool=SetBool
        self.lease=self.node.create_publisher(UInt64,'/turtlerider/manipulator/lease',
            QoSProfile(depth=1,reliability=ReliabilityPolicy.RELIABLE,lifespan=Duration(seconds=.3)))
        self.zero=self.node.create_publisher(TwistStamped,'/cmd_vel',10)
        self.node.create_subscription(String,'/turtlerider/manipulator/state',self.feedback,
            QoSProfile(depth=1,reliability=ReliabilityPolicy.RELIABLE,durability=DurabilityPolicy.TRANSIENT_LOCAL))
        self.node.create_subscription(Odometry,'/odom',self.odometry,
            QoSProfile(depth=1,reliability=ReliabilityPolicy.BEST_EFFORT))
        self.clients={
            'stop':self.node.create_client(Trigger,'/turtlerider/drive/stop'),
            'hold':self.node.create_client(Trigger,'/turtlerider/manipulator/hold'),
            'off':self.node.create_client(SetBool,'/turtlerider/manipulator/off')}
        self.node.create_timer(.1,self.heartbeat)

    def feedback(self,message):
        try:self.state=json.loads(message.data);self.at=time.monotonic()
        except (ValueError,TypeError):pass

    def odometry(self,message):
        self.velocity=(message.twist.twist.linear.x,message.twist.twist.angular.z);self.velocity_at=time.monotonic()

    def heartbeat(self):
        self.sequence+=1;m=self.UInt64();m.data=self.sequence;self.lease.publish(m)
        m=self.Twist();m.header.stamp=self.node.get_clock().now().to_msg();m.header.frame_id='base_footprint';self.zero.publish(m)
        if self.keep_stopped:self.maintain_stop()

    def maintain_stop(self):
        # Shutdown never needs ROS/Keyboard ownership. Keep MCU STOP selected
        # even if the receiver repeats a stale button packet during arm Off.
        if self.stop_error:return
        if self.stop_future is not None:
            if not self.stop_future.done():
                if time.monotonic()-self.stop_sent_at>5:self.stop_error='바퀴 정지 유지 응답 지연 · 전원 유지'
                return
            try:
                response=self.stop_future.result()
                if not response.success:self.stop_error=response.message or '바퀴 정지 유지 거절 · 전원 유지'
            except Exception as exc:self.stop_error='바퀴 정지 유지 실패 · '+str(exc)
            self.stop_future=None
        client=self.clients['stop']
        if not self.stop_error and client.service_is_ready():
            self.stop_sent_at=time.monotonic();self.stop_future=client.call_async(self.Trigger.Request())

    def wait(self,predicate,seconds,message):
        deadline=time.monotonic()+seconds
        while True:
            if self.stop_error:raise RuntimeError(self.stop_error)
            if predicate():return
            if time.monotonic()>deadline:raise RuntimeError(message)
            self.executor.spin_once(timeout_sec=.05)

    def fresh(self):
        return time.monotonic()-self.at<1. and self.state.get('valid') is True and self.state.get('protocol')==0x345A314A

    def call(self,name,request):
        client=self.clients[name]
        self.wait(client.service_is_ready,8,'전원 준비 서비스 없음: '+name)
        future=client.call_async(request);self.wait(future.done,5,'전원 준비 서비스 응답 지연: '+name)
        response=future.result();result=getattr(response,'result',response)
        if not getattr(result,'successful',getattr(result,'success',False)):
            raise RuntimeError(getattr(result,'reason',getattr(result,'message','전원 준비 요청 거절')))

    def stop_wheels(self):
        self.call('stop',self.Trigger.Request())
        self.keep_stopped=True

    def stopped(self):
        return self.velocity is not None and time.monotonic()-self.velocity_at<.75 and abs(self.velocity[0])<=.005 and abs(self.velocity[1])<=.03

    def lock_wheels(self):
        def locked():
            drive=self.state.get('drive',{})
            return self.fresh() and drive.get('valid') is True and drive.get('owner')==3 and self.stopped()
        self.wait(locked,10,'바퀴 정지 유지를 확인하지 못했습니다. 전원을 유지합니다.')

    def arm_off(self):
        self.wait(lambda:self.fresh() and self.state.get('ready') and self.state.get('managed'),10,'완만한 팔 제어기를 확인하지 못했습니다.')
        if self.is_off():return
        busy={'engaging','moving_on','moving_off','releasing','moving_slider','jogging'}
        if self.state.get('phase') in busy:
            self.call('hold',self.Trigger.Request())
            self.wait(lambda:self.fresh() and self.state.get('phase') not in busy,10,'팔 현재 자세 유지가 확인되지 않았습니다.')
        request=self.SetBool.Request();request.data=True;self.call('off',request)

    def is_off(self):return self.fresh() and self.state.get('phase')=='off' and self.state.get('torque')==0

    def close(self):self.executor.shutdown();self.node.destroy_node();self.context.try_shutdown()


class SerialRuntime:
    """No ROS owner: use the same MCU-local 4-second release on fixed support."""
    def __init__(self):
        from dynamixel_sdk import PortHandler,PacketHandler,COMM_SUCCESS
        self.port=PortHandler('/dev/ttyACM0');self.packet=PacketHandler(2.0);self.success=COMM_SUCCESS
        if not self.port.openPort() or not self.port.setBaudRate(1000000):raise RuntimeError('OpenCR 상태 확인 실패')
        self.lease=0;self.keep_stopped=False
        if self.read(400,4)!=0x345A314A or self.read(408)!=1:raise RuntimeError('52번 완만한 토크 펌웨어를 확인하지 못했습니다.')

    def read(self,address,size=1):
        method={1:self.packet.read1ByteTxRx,2:self.packet.read2ByteTxRx,4:self.packet.read4ByteTxRx}[size]
        value,result,error=method(self.port,200,address)
        if result!=self.success or error:raise RuntimeError('OpenCR 읽기 실패 · 전원 유지')
        return value

    def write(self,address,value,size=1):
        method={1:self.packet.write1ByteTxRx,2:self.packet.write2ByteTxRx,4:self.packet.write4ByteTxRx}[size]
        result,error=method(self.port,200,address,value)
        if result!=self.success or error:raise RuntimeError('OpenCR 준비 요청 실패 · 전원 유지')

    def wait(self,predicate,seconds,message):
        deadline=time.monotonic()+seconds
        while True:
            if self.keep_stopped:self.write(437,0x5A)
            if predicate():return
            if time.monotonic()>deadline:raise RuntimeError(message)
            self.lease=(self.lease+1)%256;self.write(413,self.lease);time.sleep(.1)

    def stop_wheels(self):
        if self.read(420,4) not in (0x31524354,0x32524354,0x33524354):raise RuntimeError('RC 제어권 전환 펌웨어를 확인하지 못했습니다.')
        self.write(437,0x5A)
        self.keep_stopped=True

    def stopped(self):return self.read(128,4)==0 and self.read(132,4)==0

    def lock_wheels(self):
        self.wait(lambda:self.read(427)==3 and self.stopped(),3,'바퀴 정지 유지를 확인하지 못했습니다. 전원을 유지합니다.')

    def arm_off(self):
        if self.is_off():return
        if self.read(420,4)==0x33524354:
            # RC can be working without ROS. Use its MCU executor too, rather
            # than trying to bypass its ownership with legacy raw torque writes.
            if self.read(440,4)!=0x31414D54:raise RuntimeError('OpenCR 팔 실행기 확인 실패 · 전원 유지')
            def command(value):
                nonce=(self.read(450,2)+1)&65535
                self.write(460,nonce,2);self.write(452,value)
                self.wait(lambda:self.read(450,2)==nonce,3,'팔 명령 응답 확인 실패 · 전원 유지')
                if self.read(449)!=1:raise RuntimeError('OpenCR가 종료 준비를 거절했습니다 · 전원 유지')
            command(3)
            self.wait(lambda:self.read(444) in (1,7),8,'팔 정지 확인 실패 · 전원 유지')
            command(2)
            return
        # LOCKED/holding is engaged gradually before the supported release.
        self.lease=(self.lease+1)%256;self.write(413,self.lease)
        if self.read(411)!=0:
            self.write(410,0xA6);self.wait(lambda:self.read(411)==0,10,'팔 토크 전환 실패 · 자세 유지')
        self.write(410,0xA5)

    def is_off(self):return self.read(411)==2 and self.read(199)==0

    def close(self):self.port.closePort()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host');parser.add_argument('arm',choices=('0','1'));parser.add_argument('domain',type=int)
    parser.add_argument('--firmware-preparation',action='store_true',help='Prepare an approved flash on the old firmware; stop/Off only, no OS command')
    parser.add_argument('--firmware-hold-preparation',action='store_true',help='Supported firmware repair: stop and hold, never release arm torque')
    args=parser.parse_args()
    if socket.gethostname()!=args.host:raise RuntimeError('로봇 이름 불일치 · 전원 유지')
    owners=[owner_info(pid) for pid in port_owners()]
    if args.arm=='0':
        stop_owners(owners)
        print('PREPARATION_COMPLETE · 기본 TurtleBot ROS 제어기 종료',flush=True)
        return
    runtime=RosRuntime(owners[0]['domain'] if owners else args.domain) if owners else SerialRuntime()
    try:
        if args.firmware_hold_preparation:
            print('POWER_STAGE 펌웨어 복구 · 바퀴 정지 / 팔 현재 자세와 토크 유지',flush=True)
            runtime.stop_wheels();runtime.wait(runtime.stopped,10,'바퀴 정지 확인 실패')
            if isinstance(runtime,RosRuntime):
                runtime.call('hold',runtime.Trigger.Request())
                runtime.wait(lambda:runtime.fresh() and runtime.state.get('phase') in ('holding','off'),10,'팔 자세 유지 확인 실패')
            else:runtime.write(410,0x5A)
        elif args.firmware_preparation:
            print('POWER_STAGE 펌웨어 적용 준비 · 바퀴 정지 및 완만한 팔 Off',flush=True)
            runtime.stop_wheels();runtime.wait(runtime.stopped,10,'바퀴 정지 확인 실패')
            runtime.arm_off();runtime.wait(runtime.is_off,150,'팔 Off 확인 실패 · 전원 유지')
        else:prepare(runtime,args.arm=='1',lambda label:print('POWER_STAGE '+label,flush=True))
    finally:runtime.close()
    stop_owners(owners)
    print('PREPARATION_COMPLETE · 바퀴 정지 / '+('팔 토크 유지' if args.firmware_hold_preparation else '팔 Off')+' / 직렬 포트 해제'+(' · 펌웨어 적용 준비' if args.firmware_preparation or args.firmware_hold_preparation else ' · RC 입력 무시 / STOP 확인'),flush=True)


if __name__=='__main__':main()
