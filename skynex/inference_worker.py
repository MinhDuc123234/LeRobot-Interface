"""Run a local policy with browser camera frames and a calibrated SO-101 follower."""
import json
import math
import os
import queue
import sys
import threading
import time
from contextlib import redirect_stdout

os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'

out=sys.stdout
frames=queue.Queue(maxsize=1)
stop=threading.Event()
abort=threading.Event()
KEYS=('shoulder_pan.pos','shoulder_lift.pos','elbow_flex.pos','wrist_flex.pos','wrist_roll.pos','gripper.pos')
RETURN_SPEED=50.0

def emit(**event):
    print(json.dumps(event,ensure_ascii=True,allow_nan=False),file=out,flush=True)

def read_commands():
    for line in sys.stdin:
        try: data=json.loads(line)
        except ValueError: continue
        if data.get('command')=='stop': stop.set(); continue
        if data.get('command')=='abort': abort.set(); stop.set(); return
        if data.get('command')=='frame':
            try: frames.get_nowait()
            except queue.Empty: pass
            try: frames.put_nowait((time.monotonic(),data.get('images',{})))
            except queue.Full: pass
    abort.set(); stop.set()

def joint_positions(follower):
    measured=follower.get_observation()
    state=[float(measured[k]) for k in KEYS]
    if not all(math.isfinite(v) for v in state): raise RuntimeError('Vị trí khớp không hợp lệ.')
    return state

def return_to_start(follower,target,duration,speed=RETURN_SPEED):
    """Return to the recorded pose unless an immediate abort is requested."""
    if abort.is_set(): return False
    start=joint_positions(follower)
    distance=max(abs(a-b) for a,b in zip(start,target,strict=True))
    if distance>600: raise RuntimeError('Tư thế thu về quá xa; đã dừng robot.')
    travel_time=distance/speed
    emit(state='returning',message='Đang đưa Follower về tư thế lúc bắt đầu.')
    began=time.monotonic();best=[abs(a-b) for a,b in zip(start,target,strict=True)];last_progress=[began]*len(KEYS)
    deadline=min(90.0,max(12.0,travel_time*5+6))
    while not abort.is_set():
        now=time.monotonic();elapsed=now-began
        fraction=min(1.0,elapsed/travel_time) if travel_time else 1.0
        planned=[a+(b-a)*fraction for a,b in zip(start,target,strict=True)]
        measured=joint_positions(follower)
        remaining=[abs(a-b) for a,b in zip(measured,target,strict=True)]
        for i,error in enumerate(remaining):
            if best[i]-error>=.25:best[i]=error;last_progress[i]=now
            if error>2 and now-last_progress[i]>4:
                raise RuntimeError('Khớp '+KEYS[i].removesuffix('.pos')+' không tiến về tư thế ban đầu; đã dừng thu robot.')
        if fraction>=1 and max(remaining)<=2: return True
        if elapsed>deadline: raise RuntimeError('Follower chưa tới tư thế ban đầu trong thời gian cho phép; đã dừng thu robot.')
        requested=[actual+max(-5.0,min(5.0,wanted-actual)) for actual,wanted in zip(measured,planned,strict=True)]
        if abort.is_set(): return False
        follower.send_action(dict(zip(KEYS,requested,strict=True)))
        abort.wait(1/30)
    return False

def run(path,port,profile,duration,prompt,fps=30,settings=None):
    emit(state='loading',message='Đang khởi tạo thư viện model…')
    from calibration_paths import calibration_dir
    from lerobot.robots.so_follower import SO101Follower,SO101FollowerConfig
    from policy_runtime import load_policy
    from rollout_bridge import run_rollout
    # On Windows a thread blocked on the stdin pipe can prevent NumPy's native
    # extension from loading. Start the command reader only after these imports.
    if __name__=='__main__':
        threading.Thread(target=read_commands,daemon=True).start()
    emit(state='loading',message='Đang nạp model và bộ xử lý…')
    config,cameras,model,pre,post=load_policy(path,settings) if settings is not None else load_policy(path)
    if stop.is_set(): return
    emit(state='connecting',message='Đang kết nối Follower…',cameras=list(set(cameras.values())))
    kwargs={'port':port,'id':profile,'use_degrees':True,'calibration_dir':calibration_dir('follower')}
    if settings is not None and settings.get('max_relative_target') is not None: kwargs['max_relative_target']=settings['max_relative_target']
    follower=SO101Follower(SO101FollowerConfig(**kwargs))
    try:
        follower.connect(calibrate=False)
        if not follower.is_calibrated: raise RuntimeError('Calibration Follower không khớp với motor.')
        if stop.is_set(): return
        start_pose=joint_positions(follower)
        emit(state='waiting',message='Đang chờ hình camera để chạy model.',cameras=list(set(cameras.values())))
        finished=run_rollout(follower,config,cameras,model,pre,post,prompt,fps,duration,frames,stop,emit,KEYS)
        if (finished or stop.is_set()) and not abort.is_set():
            speed=settings.get('return_speed',RETURN_SPEED) if settings else RETURN_SPEED
            return return_to_start(follower,start_pose,duration,speed) if speed!=RETURN_SPEED else return_to_start(follower,start_pose,duration)
        return False
    finally:
        try:
            if follower.is_connected: follower.disconnect()
            elif follower.bus.is_connected: follower.bus.disconnect()
        except Exception as exc: print('Disconnect error:',exc,file=sys.stderr,flush=True)

if __name__=='__main__':
    try:
        duration=int(sys.argv[4])
        settings=json.loads(sys.argv[7]) if len(sys.argv)>7 else None
        with redirect_stdout(sys.stderr): finished=run(sys.argv[1],sys.argv[2],sys.argv[3],duration,sys.argv[5],int(sys.argv[6]),settings)
        if finished: emit(state='stopped',message='Follower đã về tư thế ban đầu.')
        else: emit(state='stopped',message='Đã dừng model và ngắt Follower.')
    except Exception as exc: emit(state='error',message=str(exc) or type(exc).__name__)
