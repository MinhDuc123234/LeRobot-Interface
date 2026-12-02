"""Robot Studio's own calibration files, separate from LeRobot's shared cache."""
import os
from pathlib import Path

CALIBRATION_ROOT=Path(os.environ.get('SKYNEX_DATA_DIR',str(Path(__file__).resolve().parent/'studio_data'))).resolve()/'calibration'

def calibration_dir(role):
    if role not in ('leader','follower'): raise ValueError('Vai trò robot không hợp lệ.')
    return CALIBRATION_ROOT/role
