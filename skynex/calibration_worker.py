"""SO-101 calibration subprocess driven by UI commands, using LeRobot's driver."""
import builtins
import json
import queue
import sys
import threading
import time
from contextlib import redirect_stdout
from calibration_range import RangeTracker,ReadingError,REQUIRED_JOINTS
from calibration_storage import capture,save
from calibration_paths import calibration_dir

output=sys.stdout
commands=queue.Queue()
homing_may_have_changed=False
tracker_ref=None
def emit(**event):
    output.write(json.dumps(event,ensure_ascii=True)+"\n")
    output.flush()
def reader():
    for line in sys.stdin:
        try: commands.put(json.loads(line).get("command"))
        except (ValueError,AttributeError): continue
    commands.put("cancel")
threading.Thread(target=reader,daemon=True).start()
class Cancelled(Exception): pass

def main(role,port,profile,allow_replace=False):
    # Report progress before importing LeRobot: a fresh Windows installation
    # can take a noticeable time to initialize its native driver.
    emit(state="connecting",message="Đang tải driver LeRobot…")
    with redirect_stdout(sys.stderr):
        if role=="leader":
            from lerobot.teleoperators.so_leader import SO101Leader,SO101LeaderConfig
            device=SO101Leader(SO101LeaderConfig(port=port,id=profile,calibration_dir=calibration_dir(role)))
        else:
            from lerobot.robots.so_follower import SO101Follower,SO101FollowerConfig
            device=SO101Follower(SO101FollowerConfig(port=port,id=profile,calibration_dir=calibration_dir(role)))
        emit(state="connecting",message="Đang chuẩn bị kết nối qua "+port+"…")
        original_hash=capture(device.calibration_fpath,allow_replace)
        original_save=device._save_calibration
        def save_calibration_safely():
            save(device.calibration_fpath,original_hash,original_save)
        device._save_calibration=save_calibration_safely
        bus=device.bus

        def read_ranges(motors=None,display_values=True):
            global tracker_ref
            recorded=bus._get_motors_list(motors)
            names=list(bus.motors)
            if len(names)!=len(REQUIRED_JOINTS) or set(names)!=set(REQUIRED_JOINTS):
                raise ValueError('Không nhận đủ 6 khớp SO-101. Kiểm tra robot và cổng kết nối trước khi lưu.')
            tracker=RangeTracker(role,names)
            tracker_ref=tracker
            # LeLab filters transient bad readings; repeated invalid values stop calibration.
            for _ in range(5):
                tracker.update(bus.sync_read("Present_Position",names,normalize=False,num_retry=5))
                if tracker.initialized(): break
                time.sleep(.1)
            if not tracker.initialized():
                missing=next(n for n in names if n not in tracker.previous)
                raise ReadingError(missing,"Không đọc được vị trí khớp "+missing+". Dừng và hiệu chuẩn lại.")
            emit(state="range",message="Di chuyển từng khớp bằng tay trong giới hạn cơ khí.",joints=tracker.snapshot(),save_ready=not tracker.insufficient(names))
            while True:
                try: command=commands.get_nowait()
                except queue.Empty: command=None
                if command=="cancel": raise Cancelled()
                if command=="finish":
                    missing=tracker.insufficient(names)
                    if missing:
                        emit(state="range",message="Chưa ghi được chuyển động đủ rõ: "+", ".join(missing),save_ready=False)
                    else:
                        return ({n:tracker.mins[n] for n in recorded},{n:tracker.maxes[n] for n in recorded})
                tracker.update(bus.sync_read("Present_Position",names,normalize=False,num_retry=5))
                emit(state="range",joints=tracker.snapshot(),save_ready=not tracker.insufficient(names))
                time.sleep(.08)
        bus.record_ranges_of_motion=read_ranges
        old_input=builtins.input
        def input_for_ui(prompt=""):
            global homing_may_have_changed
            if "provided calibration file" in prompt.lower():
                if not allow_replace: raise RuntimeError("Cần xác nhận trước khi hiệu chuẩn lại.")
                return "c"
            if "middle" not in prompt.lower():
                raise RuntimeError("LeRobot yêu cầu xác nhận ngoài quy trình đã hỗ trợ.")
            emit(state="connecting",message="Đang lấy vị trí hiện tại làm mốc giữa…")
            try: pending=commands.get_nowait()
            except queue.Empty: pending=None
            if pending=="cancel": raise Cancelled()
            homing_may_have_changed=True
            return ""
        builtins.input=input_for_ui
        connected=False
        try:
            emit(state="connecting",message="Đang kết nối robot với LeRobot…")
            device.connect(calibrate=False)
            connected=True
            try: pending=commands.get_nowait()
            except queue.Empty: pending=None
            if pending=="cancel": raise Cancelled()
            device.calibrate()
            result=tracker_ref.snapshot() if tracker_ref else {}
        finally:
            builtins.input=old_input
            if connected: device.disconnect()
            elif bus.is_connected: bus.disconnect()
        emit(state="complete",message="Đã lưu file calibration.",joints=result)

try:
    main(sys.argv[1],sys.argv[2],sys.argv[3],len(sys.argv)>4 and sys.argv[4]=="replace")
except Cancelled:
    note=" Offset motor có thể đã thay đổi; cần hiệu chuẩn lại." if homing_may_have_changed else ""
    emit(state="cancelled",message="Đã dừng calibration; không lưu file mới."+note)
except Exception as exc:
    note=" Offset motor có thể đã thay đổi; kiểm tra và hiệu chuẩn lại." if homing_may_have_changed else ""
    joints=tracker_ref.snapshot() if tracker_ref else {}
    if isinstance(exc,ReadingError):
        joints.setdefault(exc.joint,{})["error"]=True
        joints[exc.joint]["complete"]=False
    emit(state="error",message=(str(exc) or type(exc).__name__)+note,joints=joints)
    sys.exit(1)
