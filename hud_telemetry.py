"""Display-only telemetry. No command, safety, or controller state is changed here."""
import math
import time


TRACK_M = 0.287
MOTION_TIMEOUT = 0.75
BATTERY_TIMEOUT = 5.0
# Even simultaneous maximum translation and yaw would give about 0.52 m/s
# at one wheel (0.26 + 1.82 * TRACK_M / 2). Allow generous encoder headroom.
WHEEL_FEEDBACK_LIMIT_MPS = 1.0


def stamp_seconds(message):
    stamp = message.header.stamp
    return stamp.sec + stamp.nanosec * 1e-9


def observation_time(message):
    """Map a header to our monotonic clock, including any transport delay."""
    stamp = stamp_seconds(message)
    return time.monotonic() - (max(0., time.time() - stamp) if stamp > 0 else 0.)


def attitude_degrees(message):
    if message.orientation_covariance[0] < 0:
        return None
    q = message.orientation
    norm = math.hypot(q.x, q.y, q.z, q.w)
    if not .95 <= norm <= 1.05:
        return None
    x, y, z, w = (a / norm for a in (q.x, q.y, q.z, q.w))
    roll = math.atan2(2 * (w*x + y*z), 1 - 2 * (x*x + y*y))
    pitch = math.asin(max(-1., min(1., 2 * (w*y - z*x))))
    yaw = math.atan2(2 * (w*z + x*y), 1 - 2 * (y*y + z*z))
    return dict(roll=round(math.degrees(roll), 2), pitch=round(math.degrees(pitch), 2),
                yaw=round(math.degrees(yaw), 2))


def wheel_feedback(message):
    # Both installed TB3 drivers multiply motor RPM by the wheel circumference
    # before publishing velocity. These two wheel channels are already m/s.
    names = [name.rsplit('/', 1)[-1] for name in message.name]
    if not any(name in names for name in ('wheel_left_joint', 'wheel_right_joint')):
        return None
    try:
        pair = tuple(message.velocity[names.index('wheel_' + side + '_joint')]
                     for side in ('left', 'right'))
    except (IndexError, ValueError):
        return None
    return pair if all(math.isfinite(v) for v in pair) else None


def charge(percentage, voltage, present):
    if not present:
        return None
    volts = voltage if math.isfinite(voltage) and voltage > 0 else None
    if 0 <= percentage <= 1:
        return dict(percent=round(100 * percentage), volts=volts, estimated=False)
    if volts is not None:
        # Retain TurtleRider's existing 3S voltage approximation, with a visible flag.
        return dict(percent=round(max(0., min(1., (volts-10.5)/2.1))*100),
                    volts=volts, estimated=True)
    return None


class Instruments:
    """Per-session samples. Access under the engine lock, including snapshot()."""
    def __init__(self):
        self.samples = {}
        self.ranges = None
        self.scan_mm = None
        self.trip = 0.
        self.last_motion = None

    def put(self, key, value, when):
        if when >= self.samples.get(key, (-math.inf, None))[0]:
            self.samples[key] = (when, value)

    def fresh(self, key, now, timeout=MOTION_TIMEOUT):
        when, value = self.samples.get(key, (-math.inf, None))
        return value if now - when <= timeout else None

    def wheels(self, left, right, when):
        if not all(math.isfinite(v) and abs(v) <= WHEEL_FEEDBACK_LIMIT_MPS for v in (left, right)):
            # A corrupt yet finite sample can add kilometres in one integration
            # step. Invalidate the reading and do not integrate across the gap.
            if when >= self.samples.get('encoders', (-math.inf, None))[0]:
                self.put('encoders', None, when)
                self.last_motion = None
            return
        self.motion((left + right) / 2, (right - left) / TRACK_M, when,
                    'encoders', left, right)

    def motion(self, linear, angular, when, source, left=None, right=None, *, step=None):
        # A robot with an open-loop controller can report command-derived odometry
        # even during RC control. Never replace lost wheel feedback with that value.
        if source == 'odom' and 'encoders' in self.samples:
            return
        if not (math.isfinite(linear) and math.isfinite(angular)):
            return
        if left is None:
            left, right = linear - angular*TRACK_M/2, linear + angular*TRACK_M/2
        if self.last_motion:
            previous, velocity, origin = self.last_motion
            dt = when - previous
            if source == origin:
                if dt <= 0:
                    return
                if dt <= .5 and step is None:
                    self.trip += (abs(velocity) + abs(linear)) * .5 * dt
        if step is not None:
            # Simulation uses a bounded physics timestep, independent of CPU time.
            self.trip += abs(linear) * step
        self.last_motion = when, linear, source
        self.put(source, dict(linear=linear, angular=angular, left=left, right=right,
                              source=source), when)

    def snapshot(self, ages, now=None, demo=False, require_wheels=False):
        now = time.monotonic() if now is None else now
        source = 'demo' if demo else 'encoders' if require_wheels or 'encoders' in self.samples else 'odom'
        motion = self.fresh(source, now)
        return {
            'motion': motion,
            'trip_m': round(self.trip, 3) if motion else None,
            'ranges_m': self.ranges if ages.get('scan', math.inf) <= .3 else None,
            'scan_mm': self.scan_mm if ages.get('scan', math.inf) <= .3 else None,
            'attitude': self.fresh('imu', now),
            'battery': self.fresh('battery', now, BATTERY_TIMEOUT),
        }
