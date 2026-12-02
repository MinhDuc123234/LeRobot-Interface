"""Inference control flow with a fake policy and follower; never opens hardware."""
import base64
import io
import sys
import types
import unittest
from unittest.mock import patch
import numpy
import torch
from PIL import Image

import inference_worker as worker

class Config:
    def __init__(self,**kwargs): self.__dict__.update(kwargs)

class Follower:
    instances=[]
    calibrated=True
    stop_after=1
    def __init__(self,config):
        self.config=config;self.is_connected=False;self.is_calibrated=self.calibrated
        self.bus=types.SimpleNamespace(is_connected=False,disconnect=lambda:None)
        self.actions=[];self.action_times=[];self.disconnected=False;self.instances.append(self)
    def connect(self,calibrate=True):
        assert not calibrate
        self.is_connected=True;self.bus.is_connected=True
    def get_observation(self): return {key:0 for key in worker.KEYS}
    def send_action(self,action):
        import time
        self.actions.append(action);self.action_times.append(time.monotonic())
        if len(self.actions)>=self.stop_after: worker.stop.set()
    def disconnect(self): self.disconnected=True;self.is_connected=False

class InferenceWorkerTests(unittest.TestCase):
    def setUp(self):
        worker.stop.clear();worker.abort.clear();Follower.instances=[];Follower.calibrated=True;Follower.stop_after=1
        while not worker.frames.empty(): worker.frames.get_nowait()
        self.module=types.SimpleNamespace(SO101Follower=Follower,SO101FollowerConfig=Config)
        self.config=types.SimpleNamespace(input_features={'observation.images.cam_head':types.SimpleNamespace(shape=(3,8,8))})
    def frame(self):
        import time
        image=Image.new('RGB',(8,8));data=io.BytesIO();image.save(data,format='JPEG')
        worker.frames.put((time.monotonic(),{'head':base64.b64encode(data.getvalue()).decode()}))
    def test_delegates_to_rollout_and_disconnects(self):
        with patch.dict(sys.modules,{'lerobot.robots.so_follower':self.module}), patch('policy_runtime.load_policy',return_value=(self.config,{'observation.images.cam_head':'head'},None,None,None)),patch('rollout_bridge.run_rollout',return_value=False) as rollout,patch.object(worker,'out',io.StringIO()):
            worker.run('model','/dev/fake','profile',5,'task')
        device=Follower.instances[0];self.assertIs(rollout.call_args.args[0],device)
        self.assertFalse(hasattr(device.config,'max_relative_target'))
        self.assertEqual(device.config.calibration_dir.name,'follower')
        self.assertTrue(device.disconnected)
    def test_uncalibrated_never_sends_action(self):
        Follower.calibrated=False
        with patch.dict(sys.modules,{'lerobot.robots.so_follower':self.module}), patch('policy_runtime.load_policy',return_value=(self.config,{'observation.images.cam_head':'head'},None,None,None)),patch.object(worker,'out',io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,'Calibration'):
                worker.run('model','/dev/fake','profile',5,'task')
        self.assertEqual(Follower.instances[0].actions,[])
        self.assertTrue(Follower.instances[0].disconnected)
    def test_normal_expiry_returns_to_recorded_start_pose(self):
        with patch.dict(sys.modules,{'lerobot.robots.so_follower':self.module}), patch('policy_runtime.load_policy',return_value=(self.config,{'observation.images.cam_head':'head'},None,None,None)),patch('rollout_bridge.run_rollout',return_value=True),patch.object(worker,'return_to_start',return_value=True) as retract,patch.object(worker,'out',io.StringIO()):
            self.assertTrue(worker.run('model','/dev/fake','profile',.12,'task'))
        retract.assert_called_once_with(Follower.instances[0],[0]*6,.12)
    def test_manual_stop_returns_to_recorded_pose(self):
        def stopped(*args): worker.stop.set();return False
        with patch.dict(sys.modules,{'lerobot.robots.so_follower':self.module}), patch('policy_runtime.load_policy',return_value=(self.config,{'observation.images.cam_head':'head'},None,None,None)),patch('rollout_bridge.run_rollout',side_effect=stopped),patch.object(worker,'return_to_start',return_value=True) as retract,patch.object(worker,'out',io.StringIO()):
            self.assertTrue(worker.run('model','/dev/fake','profile',5,'task'))
        retract.assert_called_once_with(Follower.instances[0],[0]*6,5)
    def test_abort_does_not_return(self):
        def aborted(*args): worker.stop.set();worker.abort.set();return False
        with patch.dict(sys.modules,{'lerobot.robots.so_follower':self.module}), patch('policy_runtime.load_policy',return_value=(self.config,{'observation.images.cam_head':'head'},None,None,None)),patch('rollout_bridge.run_rollout',side_effect=aborted),patch.object(worker,'return_to_start') as retract,patch.object(worker,'out',io.StringIO()):
            self.assertFalse(worker.run('model','/dev/fake','profile',5,'task'))
        retract.assert_not_called()
    def test_rollout_error_disconnects_without_returning(self):
        with patch.dict(sys.modules,{'lerobot.robots.so_follower':self.module}), patch('policy_runtime.load_policy',return_value=(self.config,{'observation.images.cam_head':'head'},None,None,None)),patch('rollout_bridge.run_rollout',side_effect=RuntimeError('camera')),patch.object(worker,'return_to_start') as retract,patch.object(worker,'out',io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,'camera'):worker.run('model','/dev/fake','profile',5,'task')
        retract.assert_not_called();self.assertTrue(Follower.instances[0].disconnected)
    def test_return_moves_towards_pose_and_can_stop(self):
        device=Follower(Config()); device.stop_after=1000
        current=[0.0]*6
        device.get_observation=lambda:dict(zip(worker.KEYS,current))
        def send(action):
            current[:]=list(action.values())
        device.send_action=send
        with patch.object(worker,'out',io.StringIO()):
            self.assertTrue(worker.return_to_start(device,[1.0]*6,1))
        self.assertLessEqual(max(abs(v-1) for v in current),2)
        worker.abort.set()
        self.assertFalse(worker.return_to_start(device,[2.0]*6,1))
    def test_return_uses_50_units_per_second(self):
        device=Follower(Config());current=[0.0]*6;clock=[0.0]
        device.get_observation=lambda:dict(zip(worker.KEYS,current))
        device.send_action=lambda action:current.__setitem__(slice(None),list(action.values()))
        def wait(delay): clock[0]+=delay;return False
        with patch.object(worker,'out',io.StringIO()),patch.object(worker.time,'monotonic',side_effect=lambda:clock[0]),patch.object(worker.abort,'wait',side_effect=wait):
            self.assertTrue(worker.return_to_start(device,[10.0]*6,1))
        self.assertGreaterEqual(clock[0],.2)
        self.assertLess(clock[0],.3)
    def test_slow_motor_can_follow_without_excessive_goal_jumps(self):
        device=Follower(Config());current=[0.0]*6;clock=[0.0];jumps=[]
        device.get_observation=lambda:dict(zip(worker.KEYS,current))
        def send(action):
            for i,wanted in enumerate(action.values()):
                jumps.append(abs(wanted-current[i]));current[i]+=max(-.3,min(.3,wanted-current[i]))
        device.send_action=send
        def wait(delay):clock[0]+=delay;return False
        with patch.object(worker,'out',io.StringIO()),patch.object(worker.time,'monotonic',side_effect=lambda:clock[0]),patch.object(worker.abort,'wait',side_effect=wait):
            self.assertTrue(worker.return_to_start(device,[30.0]*6,1,50))
        self.assertGreater(clock[0],2);self.assertLessEqual(max(jumps),5.00001)
        self.assertLessEqual(max(abs(v-30) for v in current),2)
    def test_return_stops_if_one_joint_does_not_move(self):
        device=Follower(Config());clock=[0.0]
        device.get_observation=lambda:{key:0.0 for key in worker.KEYS}
        device.send_action=lambda action:None
        def wait(delay):clock[0]+=delay;return False
        with patch.object(worker,'out',io.StringIO()),patch.object(worker.time,'monotonic',side_effect=lambda:clock[0]),patch.object(worker.abort,'wait',side_effect=wait):
            with self.assertRaisesRegex(RuntimeError,'không tiến về'):
                worker.return_to_start(device,[30.0]*6,1,50)
        self.assertLess(clock[0],5)

if __name__=='__main__': unittest.main()
