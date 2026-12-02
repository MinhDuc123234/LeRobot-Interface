"""Compare a selected calibration file with motor registers without writing to motors."""
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

def main(role, port, profile, directory):
    if role == 'leader':
        from lerobot.teleoperators.so_leader import SO101Leader, SO101LeaderConfig
        device = SO101Leader(SO101LeaderConfig(port=port, id=profile, calibration_dir=Path(directory)))
    elif role == 'follower':
        from lerobot.robots.so_follower import SO101Follower, SO101FollowerConfig
        device = SO101Follower(SO101FollowerConfig(port=port, id=profile, calibration_dir=Path(directory)))
    else:
        raise ValueError('Invalid role')
    try:
        # Use the bus directly: robot.connect() also configures the motors.
        device.bus.connect()
        return device.bus.is_calibrated
    finally:
        if device.bus.is_connected:
            device.bus.disconnect(disable_torque=False)

if __name__ == '__main__':
    output=sys.stdout
    try:
        with redirect_stdout(sys.stderr): matched=main(*sys.argv[1:5])
        print(json.dumps({'matched':matched}),file=output,flush=True)
    except Exception as exc:
        print(json.dumps({'error':str(exc) or type(exc).__name__}),file=output,flush=True)
