"""Connect browser camera frames and Studio status to LeRobot's BaseStrategy."""
import base64
import io
import math
import queue
import time
from types import SimpleNamespace

class RolloutStopped(Exception):
    pass

def decode_frames(images,cameras,config):
    import numpy as np
    from PIL import Image
    output={}
    for key,role in cameras.items():
        encoded=images.get(role)
        if not isinstance(encoded,str): raise RuntimeError('Thiếu hình camera '+role+'.')
        raw=base64.b64decode(encoded,validate=True)
        if len(raw)>1200000: raise RuntimeError('Ảnh camera quá lớn.')
        with Image.open(io.BytesIO(raw)) as image:
            shapes=getattr(config,'_studio_image_shapes',{})
            _,height,width=shapes[key] if key in shapes else config.input_features[key].shape
            image=image.convert('RGB')
            if image.size!=(width,height):image=image.resize((width,height))
            output[key.removeprefix('observation.images.')]=np.array(image,copy=True)
    return output

def run_rollout(follower,config,cameras,model,pre,post,prompt,fps,duration,frames,stop,emit,keys):
    """Use LeRobot BaseStrategy with Studio's cameras and stop/telemetry adapter."""
    from lerobot.inference.sync import SyncInferenceEngine
    from lerobot.processor.factory import make_default_processors
    from lerobot.rollout.strategies.base import BaseStrategy

    features={'observation.state':{'dtype':'float32','shape':(6,), 'names':list(keys)}}
    for name in cameras:
        shapes=getattr(config,'_studio_image_shapes',{})
        _,height,width=shapes[name] if name in shapes else config.input_features[name].shape
        features[name]={'dtype':'image','shape':(height,width,3),'names':['height','width','channels']}
    device=str(config.device)
    engine=SyncInferenceEngine(policy=model,preprocessor=pre,postprocessor=post,dataset_features=features,ordered_action_keys=list(keys),task=prompt,device=device,robot_type='so_follower')
    teleop_processor,action_processor,observation_processor=make_default_processors()
    settings=SimpleNamespace(fps=fps,interpolation_multiplier=1,interactive=False,status_interval_s=0,device=device,use_torch_compile=False,duration=0,display_data=False)

    class Guard:
        started=None
        finished=False
        def is_set(self):
            if stop.is_set():return True
            if self.started is not None and time.monotonic()-self.started>=duration:
                self.finished=True;return True
            return False
    guard=Guard()

    class BrowserRobot:
        inner=follower
        supports_hold=False
        last_frame=None
        cached=None
        report_start=None
        report_count=0
        report_frames=0
        last_telemetry=None
        measured=None

        def get_observation(self):
            newest=None
            while True:
                try:newest=frames.get_nowait()
                except queue.Empty:break
            if newest is not None:
                timestamp,images=newest
                if time.monotonic()-timestamp<=2:
                    self.cached=decode_frames(images,cameras,config);self.last_frame=timestamp;self.report_frames+=1
            if self.cached is None or self.last_frame is None or time.monotonic()-self.last_frame>2:
                raise RuntimeError('Mất hình camera; đã dừng model.')
            if guard.is_set():raise RolloutStopped()
            obs=follower.get_observation()
            self.measured=[float(obs[k]) for k in keys]
            if not all(math.isfinite(v) for v in self.measured):raise RuntimeError('Vị trí khớp không hợp lệ.')
            return {**dict(zip(keys,self.measured,strict=True)),**self.cached}

        def send_action(self,action):
            if guard.is_set():raise RolloutStopped()
            if self.last_frame is None or time.monotonic()-self.last_frame>2:raise RuntimeError('Mất hình camera; đã dừng model.')
            target=[float(action[k]) for k in keys]
            if not all(math.isfinite(v) for v in target):raise RuntimeError('Model trả về action không hợp lệ.')
            follower.send_action(dict(zip(keys,target,strict=True)))
            now=time.monotonic()
            if guard.started is None:
                guard.started=now;self.report_start=now;self.report_frames=0
                emit(state='running',message=f'Model đang điều khiển Follower · mục tiêu {fps} FPS.',elapsed=0)
            if self.last_telemetry is None or now-self.last_telemetry>=.18:
                emit(telemetry={'time':round(now-guard.started,3),'measured':self.measured,'target':target});self.last_telemetry=now
            self.report_count+=1
            if now-self.report_start>=1:
                elapsed=now-self.report_start;actual=self.report_count/elapsed;camera_fps=self.report_frames/elapsed
                emit(state='running',message=f'Lệnh: {actual:.1f}/{fps} FPS · Ảnh: {camera_fps:.1f} FPS.',elapsed=round(now-guard.started,1),command_fps=round(actual,2),camera_fps=round(camera_fps,2))
                self.report_start=now;self.report_count=0;self.report_frames=0

    robot=BrowserRobot()
    runtime=SimpleNamespace(cfg=settings,shutdown_event=guard,cadence_report=None)
    context=SimpleNamespace(runtime=runtime,hardware=SimpleNamespace(robot_wrapper=robot),policy=SimpleNamespace(inference=engine),processors=SimpleNamespace(teleop_action_processor=teleop_processor,robot_action_processor=action_processor,robot_observation_processor=observation_processor),data=SimpleNamespace(dataset_features=features,ordered_action_keys=list(keys)))
    # Wait before entering BaseStrategy so its first observation is available.
    waiting=time.monotonic()
    while frames.empty() and not stop.is_set():
        if time.monotonic()-waiting>2:raise RuntimeError('Mất hình camera; đã dừng model.')
        stop.wait(.02)
    if stop.is_set():return False
    strategy=BaseStrategy(config=None)
    try:
        strategy.setup(context)
        try:strategy.run(context)
        except RolloutStopped:pass
        if guard.finished and (robot.last_frame is None or time.monotonic()-robot.last_frame>2):
            raise RuntimeError('Mất hình camera; đã dừng model.')
        return guard.finished and not stop.is_set()
    finally:
        engine.stop()
