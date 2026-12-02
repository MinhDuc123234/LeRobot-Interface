"""Exercise LeRobot's actual BaseStrategy using fake policy, cameras and robot."""
import base64
import io
import queue
import threading
import time
import types
import unittest
import torch
from PIL import Image
from lerobot.rollout.strategies.base import BaseStrategy
from inference_worker import KEYS
from policy_runtime import inspect_features
from rollout_bridge import run_rollout

class Pipeline:
    def reset(self):pass
    def __call__(self,value):return value

class Policy:
    def __init__(self,stop=None,block=None):self.config=types.SimpleNamespace(use_amp=False);self.stop=stop;self.block=block
    def reset(self):pass
    def count_queued_actions(self):return 0
    def supports_text_generation(self):return False
    def select_action(self,obs):
        if self.block:self.block()
        return torch.tensor([[1,2,3,4,5,6]],dtype=torch.float32)

class FakeRobot:
    def __init__(self,stop=None):self.actions=[];self.stop=stop
    def get_observation(self):return dict.fromkeys(KEYS,0.0)
    def send_action(self,action):
        self.actions.append(action)
        if self.stop:self.stop.set()

class RolloutBridgeTests(unittest.TestCase):
    def setUp(self):
        self.stop=threading.Event();self.frames=queue.Queue(maxsize=1);self.events=[]
        self.config=types.SimpleNamespace(device='cpu',input_features={'observation.images.cam_head':types.SimpleNamespace(shape=(3,8,8))})
        self.cameras={'observation.images.cam_head':'head'}
        b=io.BytesIO();Image.new('RGB',(8,8)).save(b,format='JPEG');self.image=base64.b64encode(b.getvalue()).decode()
    def frame(self,images=None,age=0):self.frames.put((time.monotonic()-age,{'head':self.image} if images is None else images))
    def run_bridge(self,robot,policy=None,duration=.15):
        return run_rollout(robot,self.config,self.cameras,policy or Policy(),Pipeline(),Pipeline(),'',30,duration,self.frames,self.stop,lambda **event:self.events.append(event),KEYS)
    def test_base_strategy_sends_policy_action_and_finishes(self):
        self.frame();robot=FakeRobot()
        self.assertTrue(self.run_bridge(robot))
        self.assertGreaterEqual(len(robot.actions),2)
        self.assertEqual(robot.actions[0],dict(zip(KEYS,[1,2,3,4,5,6])))
        self.assertTrue(any(e.get('state')=='running' for e in self.events))
        self.assertTrue(any('telemetry' in e for e in self.events))
    def test_stop_during_inference_prevents_sending(self):
        self.frame();robot=FakeRobot()
        self.assertFalse(self.run_bridge(robot,Policy(block=self.stop.set)))
        self.assertEqual(robot.actions,[])
    def test_missing_or_stale_camera_does_not_send(self):
        for image,age in (({},0),({'head':self.image},5)):
            with self.subTest(age=age):
                self.frames=queue.Queue(maxsize=1);self.frame(image,age);robot=FakeRobot()
                with self.assertRaisesRegex(RuntimeError,'camera'):self.run_bridge(robot)
                self.assertEqual(robot.actions,[])
    def test_checkpoint_camera_rename_reaches_the_right_model_inputs(self):
        features={f'observation.images.camera{i}':types.SimpleNamespace(shape=(3,8,8)) for i in (1,2,3)}
        config=types.SimpleNamespace(device='cpu',n_obs_steps=1,input_features={'observation.state':types.SimpleNamespace(shape=(6,)),**features},image_features=features,output_features={'action':types.SimpleNamespace(shape=(6,))})
        rename={'observation.images.cam_head':'observation.images.camera1','observation.images.cam_side':'observation.images.camera2','observation.images.cam_wrist':'observation.images.camera3'}
        cameras=inspect_features(config,rename)
        images={}
        for role,color in [('head',(255,0,0)),('side',(0,255,0)),('wrist',(0,0,255))]:
            out=io.BytesIO();Image.new('RGB',(8,8),color).save(out,format='JPEG');images[role]=base64.b64encode(out.getvalue()).decode()
        self.frame(images)
        class Rename(Pipeline):
            def __call__(self,value):return {rename.get(k,k):v for k,v in value.items()}
        class CheckPolicy(Policy):
            def select_action(self,obs):
                self_check.assertGreater(float(obs['observation.images.camera1'][0,0].mean()),.9)
                self_check.assertGreater(float(obs['observation.images.camera2'][0,1].mean()),.9)
                self_check.assertGreater(float(obs['observation.images.camera3'][0,2].mean()),.9)
                return super().select_action(obs)
        self_check=self;robot=FakeRobot()
        self.assertTrue(run_rollout(robot,config,cameras,CheckPolicy(),Rename(),Pipeline(),'',30,.1,self.frames,self.stop,lambda **event:None,KEYS))

if __name__=='__main__':unittest.main()
