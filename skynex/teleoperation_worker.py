"""SO-101 teleoperation worker. It exits when the controlling UI stops heartbeating."""
import json
import math
import queue
import sys
import threading
import time
from contextlib import redirect_stdout

out = sys.stdout
commands = queue.Queue()
JOINTS = ('shoulder_pan', 'shoulder_lift', 'elbow_flex', 'wrist_flex', 'wrist_roll', 'gripper')
KEYS = tuple(name + '.pos' for name in JOINTS)
RATE_PER_SECOND = 60.0  # degrees/second; gripper uses percentage points/second
MAX_GOAL_DISTANCE = 5.0  # degrees; gripper uses percentage points
MAX_TIME_STEP = 0.1
CONTROL_HZ = 60
TELEMETRY_HZ = 20

def emit(**event):
    print(json.dumps(event, ensure_ascii=True, allow_nan=False), file=out, flush=True)

def read_commands():
    for line in sys.stdin:
        try:
            commands.put(json.loads(line).get('command'))
        except (ValueError, AttributeError):
            pass
    commands.put('stop')

def positions(values):
    result = {}
    for key in KEYS:
        value = float(values[key])
        if not math.isfinite(value):
            raise ValueError('Đọc được vị trí khớp không hợp lệ.')
        result[key] = value
    return result

def step_towards(previous, desired, measured, elapsed):
    """Limit goal rate and distance from the latest measured follower pose."""
    step = RATE_PER_SECOND * max(0.0, min(elapsed, MAX_TIME_STEP))
    result = {}
    for key in KEYS:
        delta = max(-step, min(step, desired[key] - previous[key]))
        goal = previous[key] + delta
        result[key] = max(measured[key] - MAX_GOAL_DISTANCE,
                          min(measured[key] + MAX_GOAL_DISTANCE, goal))
    return result

def run(leader_port, follower_port, profile):
    from calibration_paths import calibration_dir
    from lerobot.teleoperators.so_leader import SO101Leader, SO101LeaderConfig
    from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
    leader = SO101Leader(SO101LeaderConfig(port=leader_port, id=profile, use_degrees=True, calibration_dir=calibration_dir('leader')))
    follower = SO101Follower(SO101FollowerConfig(port=follower_port, id=profile, use_degrees=True, max_relative_target=MAX_GOAL_DISTANCE, calibration_dir=calibration_dir('follower')))
    devices = [leader, follower]
    try:
        # Do not invoke an interactive calibration or overwrite motor calibration.
        for device in devices:
            device.connect(calibrate=False)
            if not device.is_calibrated:
                role='Leader' if device is leader else 'Follower'
                raise RuntimeError('File calibration '+role+' không khớp dữ liệu trên motor. Chưa thay đổi file hoặc hiệu chuẩn lại; kiểm tra đúng robot và hồ sơ.')
        positions(leader.get_action())
        first_pose = positions(follower.get_observation())
        goal = first_pose
        pose = first_pose
        emit(state='running', message='Đang đưa Follower từ từ theo Leader.', joints=first_pose)
        last_heartbeat = time.monotonic()
        previous_time = last_heartbeat
        last_telemetry = last_heartbeat
        synchronized = False
        synchronized_joints = set()
        while True:
            start = time.monotonic()
            while True:
                try: command = commands.get_nowait()
                except queue.Empty: break
                if command == 'stop': return
                if command == 'heartbeat': last_heartbeat = start
            if start - last_heartbeat > 2:
                raise RuntimeError('Mất kết nối giao diện; teleoperation đã dừng.')
            action = positions(leader.get_action())
            if synchronized:
                # Follow LeRobot's default direct leader-to-follower control.
                goal = action
            else:
                goal = step_towards(goal, action, pose, start - previous_time)
                for key in synchronized_joints:
                    goal[key] = action[key]
            previous_time = start
            follower.send_action(goal)
            # During alignment every target needs fresh measured feedback. Once
            # synchronized, servo commands do not need to wait for a 3D reading
            # on every cycle; keep telemetry at the UI's 20 Hz update rate.
            if not synchronized or time.monotonic()-last_telemetry >= 1 / TELEMETRY_HZ:
                pose = positions(follower.get_observation())
                last_telemetry = time.monotonic()
                if not synchronized:
                    synchronized_joints.update(k for k in KEYS if abs(action[k] - pose[k]) <= (3 if k == 'gripper.pos' else 2))
                    if len(synchronized_joints)==len(KEYS):
                        synchronized = True
                        follower.config.max_relative_target = None
                        emit(state='running', message='Đang theo Leader.', joints=pose)
                    else:
                        # Preserve LeRobot's 5-unit bound on every joint still aligning.
                        # Already-aligned joints may follow the leader immediately.
                        follower.config.max_relative_target = {
                            key.removesuffix('.pos'): (100.0 if key=='gripper.pos' else 360.0) if key in synchronized_joints else MAX_GOAL_DISTANCE
                            for key in KEYS
                        }
                        emit(state='running', message=f'Đang đồng bộ khớp ({len(synchronized_joints)}/{len(KEYS)}).', joints=pose)
                else:
                    emit(state='running', joints=pose)
            time.sleep(max(0, 1 / CONTROL_HZ - (time.monotonic() - start)))
    finally:
        for device in reversed(devices):
            try:
                if device.is_connected: device.disconnect()
                elif device.bus.is_connected: device.bus.disconnect()
            except Exception as exc:
                print('Disconnect error:', exc, file=sys.stderr, flush=True)

if __name__ == '__main__':
    threading.Thread(target=read_commands, daemon=True).start()
    try:
        with redirect_stdout(sys.stderr): run(*sys.argv[1:])
        emit(state='stopped', message='Đã dừng teleoperation và ngắt kết nối.')
    except Exception as exc:
        detail=str(exc) or type(exc).__name__
        if 'sync read' in detail.lower() or 'timed out' in detail.lower():
            detail='Không đọc được motor qua cổng serial. Kiểm tra nguồn robot, dây và cổng; file calibration không bị thay đổi. Chi tiết: '+detail
        emit(state='error', message=detail)
