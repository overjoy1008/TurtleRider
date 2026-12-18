"""Offline regression checks for the read-only HUD data path."""
import math
import time
from types import SimpleNamespace as NS

import pytest

from engine import Engine
from hud_telemetry import Instruments, attitude_degrees, charge, wheel_feedback
from manipulator import Manipulator, PROTOCOL
from robot_geometry import scan_clearance


def test_joints_are_matched_by_name_in_driver_units():
    msg = NS(name=['joint1','tb3/wheel_right_joint','tb3/wheel_left_joint'],
             velocity=[3.,.2,-.1])
    assert wheel_feedback(msg) == (-.1,.2)
    msg.velocity[2] = math.nan
    assert wheel_feedback(msg) is None
    msg.velocity = [0.]
    assert wheel_feedback(msg) is None


def test_motion_feedback_takes_priority_and_never_reverts_to_command_odom():
    hud = Instruments()
    hud.motion(.26,0.,1.,'odom')
    assert hud.snapshot({},1.,require_wheels=True)['motion'] is None
    assert hud.snapshot({},1.)['motion']['source'] == 'odom'
    hud.wheels(-.1435,.1435,1.1)
    turning = hud.snapshot({},1.2)['motion']
    assert turning['linear'] == 0
    assert turning['angular'] == pytest.approx(1.)
    hud.motion(.26,0.,2.,'odom')
    assert hud.snapshot({},2.)['motion'] is None
    assert hud.snapshot({},2.)['trip_m'] is None


def test_trip_counts_reverse_but_not_spins_reordered_samples_or_gaps():
    hud = Instruments()
    hud.wheels(-.2,-.2,1.)
    hud.wheels(-.2,-.2,1.4)
    hud.wheels(.6,.6,1.2)
    assert hud.snapshot({},1.5)['trip_m'] == .08
    hud.wheels(-.1,.1,4.)
    hud.wheels(-.1,.1,4.2)
    assert hud.snapshot({},4.3)['trip_m'] == .08
    assert Instruments().snapshot({},4.3)['trip_m'] is None


@pytest.mark.parametrize('bad_pair', [(200000., .1), (-300000., 300000.), (.1, -100000.)])
def test_encoder_spike_invalidates_motion_without_polluting_trip(bad_pair):
    hud = Instruments()
    hud.wheels(.2, .2, 1.)
    hud.wheels(.2, .2, 1.1)
    hud.wheels(*bad_pair, 1.2)
    hud.motion(.26, 0., 1.25, 'odom')
    assert hud.snapshot({}, 1.25)['motion'] is None
    hud.wheels(-.2, -.2, 1.3)
    assert hud.snapshot({}, 1.3)['trip_m'] == .02
    hud.wheels(*bad_pair, 1.1)  # Out-of-order corruption cannot erase newer data.
    assert hud.snapshot({}, 1.33)['motion']['linear'] == -.2
    hud.wheels(-.2, -.2, 1.4)
    assert hud.snapshot({}, 1.4)['trip_m'] == .04


def test_imu_rejects_no_orientation_and_computes_signed_pitch():
    half = math.radians(-14)/2
    msg = NS(orientation=NS(x=0.,y=math.sin(half),z=0.,w=math.cos(half)),orientation_covariance=[0])
    assert attitude_degrees(msg)==dict(roll=0.,pitch=-14.,yaw=0.)
    msg.orientation_covariance[0]=-1
    assert attitude_degrees(msg) is None
    msg.orientation_covariance[0]=0
    msg.orientation.w=0.
    assert attitude_degrees(msg) is None


@pytest.mark.parametrize('yaw',[-135.,0.,90.,179.])
def test_imu_signed_yaw(yaw):
    half=math.radians(yaw)/2
    q=NS(x=0.,y=0.,z=math.sin(half),w=math.cos(half))
    assert attitude_degrees(NS(orientation=q,orientation_covariance=[0]))['yaw']==yaw


def test_polar_returns_use_robot_frame_and_nearest_sample():
    scan=[None]*360
    scan_clearance([1.,2.,3.,4.],0,math.pi/2,.05,5.,yaw=math.pi/2,scan_mm=scan)
    assert scan[::90]==[4000,1000,2000,3000]
    scan_clearance([.32,.25,math.inf,.01],0.,.001,.05,5.,scan_mm=scan)
    assert scan[0]==250 and sum(v is not None for v in scan)==4
    translated=[None]*360
    scan_clearance([.2],0.,.01,.05,5.,y=.2,scan_mm=translated)
    assert translated[45]==283


def test_battery_uses_percentage_then_labeled_voltage_estimate():
    assert charge(.78,12.1,True)==dict(percent=78,volts=12.1,estimated=False)
    assert charge(0.,10.5,True)['percent']==0
    assert charge(math.nan,11.55,True)==dict(percent=50,volts=11.55,estimated=True)
    assert charge(.4,0.,False) is None
    assert charge(math.nan,math.nan,True) is None


def test_lidar_four_quadrants_apply_mount_offset_without_changing_safety_sectors():
    args=([1.,2.,3.,4.],0.,math.pi/2,.05,5.,.1,0.,math.pi/2)
    display={}
    assert scan_clearance(*args,display=display)==scan_clearance(*args)
    assert display==pytest.approx(dict(front=4.1,left=math.hypot(1.,.1),back=1.9,right=math.hypot(3.,.1)))
    scan_clearance([math.inf,math.nan,.01,5.],0.,math.pi/2,.05,5.,display=display)
    assert display==dict.fromkeys(['front','left','back','right'])


def test_stale_data_cannot_be_displayed_as_current():
    hud=Instruments()
    hud.put('imu',{'roll':6.,'pitch':0.},10.)
    hud.put('battery',charge(.7,12.,True),10.)
    hud.ranges={'front':1.2}
    hud.scan_mm=[1200]+[None]*359
    current=hud.snapshot({'scan':.1},10.)
    assert current['scan_mm'][0]==1200 and current['attitude'] and current['battery'] and current['ranges_m']
    delayed=hud.snapshot({'scan':.31},11.)
    assert delayed['scan_mm'] is None and delayed['attitude'] is None and delayed['ranges_m'] is None
    assert delayed['battery']['percent']==70
    assert hud.snapshot({},15.1)['battery'] is None


def test_arm_defaults_and_lost_feedback_are_not_measurements():
    arm=Manipulator()
    assert not arm.snapshot()['feedback_valid']
    data=dict(protocol=PROTOCOL,valid=True,ready=True,managed=True,phase='on',torque=1,rotation=30.)
    arm.update(data,10.)
    fresh=arm.snapshot(10.)
    assert fresh['feedback_valid'] and fresh['axis_feedback']==dict(rotation=True,gripper=False)
    stale=arm.snapshot(12.)
    assert not stale['feedback_valid'] and stale['torque']==1
    arm.update(dict(data,valid=False),13.)
    assert not arm.snapshot(13.)['feedback_valid']


def test_demo_snapshot_uses_the_world_and_has_no_fake_battery(tmp_path):
    engine=Engine(True,tmp_path)
    try:
        engine.start('test')
        deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            hud=engine.snapshot()['hud']
            if hud.get('motion') and hud.get('ranges_m'):break
            time.sleep(.02)
        assert hud['motion']['source']=='demo'
        assert hud['ranges_m']['front']>0
        assert len(hud['scan_mm'])==360 and any(hud['scan_mm'])
        assert set(hud['attitude'])=={'roll','pitch','yaw'}
        assert hud['trip_m']==0. and hud['battery'] is None
    finally:
        engine.close(save=False)
