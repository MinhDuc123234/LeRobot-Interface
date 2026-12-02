"""Teleoperation checks with fake devices; no hardware is accessed."""
import io
import json
import sys
import threading
import time
import types
import unittest
from unittest.mock import patch

import teleoperation_worker as worker
import studio_server as server

class Config:
    def __init__(self, **kwargs): self.__dict__.update(kwargs)

class Device:
    instances=[]
    offset=0
    offsets=None
    calibrated=True
    def __init__(self, config):
        self.config=config; self.is_connected=False; self.is_calibrated=self.calibrated
        self.bus=types.SimpleNamespace(is_connected=False,disconnect=lambda:None)
        self.sent=[]; self.limits=[]; self.reads=0; self.pose={k:0.0 for k in worker.KEYS}; self.disconnected=False; self.instances.append(self)
    def connect(self, calibrate=True):
        assert not calibrate
        self.is_connected=True; self.bus.is_connected=True
    def disconnect(self): self.disconnected=True; self.is_connected=False
    def get_action(self): return dict(self.offsets) if self.offsets is not None else {k:self.offset for k in worker.KEYS}
    def get_observation(self): self.reads+=1; return dict(self.pose)
    def send_action(self, action):
        self.sent.append(dict(action)); self.limits.append(self.config.max_relative_target)
        self.pose=dict(action)

class TeleoperationTests(unittest.TestCase):
    def setUp(self):
        Device.instances=[]; Device.offset=0; Device.offsets=None; Device.calibrated=True
        while not worker.commands.empty(): worker.commands.get_nowait()
        self.modules={
            'lerobot.teleoperators.so_leader':types.SimpleNamespace(SO101Leader=Device, SO101LeaderConfig=Config),
            'lerobot.robots.so_follower':types.SimpleNamespace(SO101Follower=Device, SO101FollowerConfig=Config),
        }
    def test_moves_only_after_validation_and_stops(self):
        out=io.StringIO()
        with patch.dict(sys.modules,self.modules),patch.object(worker,'out',out):
            thread=threading.Thread(target=worker.run,args=('/leader','/follower','arm'))
            thread.start()
            deadline=time.monotonic()+2
            while len(Device.instances)<2 or not Device.instances[1].sent:
                if time.monotonic()>deadline: self.fail('worker did not send an action')
                time.sleep(.01)
            worker.commands.put('stop');thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertTrue(all(d.disconnected for d in Device.instances))
        self.assertEqual(Device.instances[0].config.calibration_dir.name,'leader')
        self.assertEqual(Device.instances[1].config.calibration_dir.name,'follower')
        self.assertEqual(Device.instances[0].config.calibration_dir.parent.name,'calibration')
        self.assertEqual(Device.instances[1].limits[0],5.0)
        self.assertIn('joints',out.getvalue())
    def test_large_initial_difference_moves_gradually_and_can_stop(self):
        Device.offset=20
        with patch.dict(sys.modules,self.modules),patch.object(worker,'out',io.StringIO()):
            thread=threading.Thread(target=worker.run,args=('/leader','/follower','arm'))
            thread.start()
            deadline=time.monotonic()+2
            while len(Device.instances)<2 or len(Device.instances[1].sent)<4:
                if time.monotonic()>deadline: self.fail('worker did not send gradual actions')
                time.sleep(.01)
            worker.commands.put('stop');thread.join(2)
        self.assertFalse(thread.is_alive())
        values=[action['shoulder_pan.pos'] for action in Device.instances[1].sent]
        self.assertGreater(values[-1],0)
        self.assertLess(values[-1],20)
        self.assertTrue(all(0 <= b-a <= 6.00001 for a,b in zip([0]+values,values)))
        self.assertTrue(all(limit == 5.0 or (isinstance(limit,dict) and all(value == 5.0 for value in limit.values())) for limit in Device.instances[1].limits))
        self.assertTrue(all(d.disconnected for d in Device.instances))
    def test_step_rate_and_lag_limits_and_reversed_direction(self):
        def all_joints(value): return {k:value for k in worker.KEYS}
        first=worker.step_towards(all_joints(0),all_joints(100),all_joints(0),10)
        self.assertEqual(first['shoulder_pan.pos'],5)
        bounded=worker.step_towards(all_joints(5),all_joints(100),all_joints(0),.1)
        self.assertEqual(bounded['shoulder_pan.pos'],5)
        reverse=worker.step_towards(all_joints(5),all_joints(-100),all_joints(5),.1)
        self.assertEqual(reverse['shoulder_pan.pos'],0)
    def test_following_is_responsive_after_initial_sync(self):
        out=io.StringIO()
        with patch.dict(sys.modules,self.modules),patch.object(worker,'out',out):
            thread=threading.Thread(target=worker.run,args=('/leader','/follower','arm'))
            thread.start()
            try:
                deadline=time.monotonic()+2
                while not any(json.loads(line).get('message','').startswith('Đang theo Leader.') for line in out.getvalue().splitlines()):
                    if time.monotonic()>deadline: self.fail('worker did not synchronize')
                    time.sleep(.01)
                Device.offset=20
                while not any(a['shoulder_pan.pos']==20 for a in Device.instances[1].sent):
                    if time.monotonic()>deadline: self.fail('leader target did not reach follower')
                    time.sleep(.01)
            finally:
                worker.commands.put('stop');thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(Device.instances[1].limits[0],5.0)
        self.assertIsNone(Device.instances[1].limits[-1])
    def test_following_does_not_read_follower_for_every_action(self):
        out=io.StringIO()
        with patch.dict(sys.modules,self.modules),patch.object(worker,'out',out):
            thread=threading.Thread(target=worker.run,args=('/leader','/follower','arm'))
            thread.start()
            try:
                deadline=time.monotonic()+2
                while len(Device.instances)<2 or len(Device.instances[1].sent)<12:
                    if time.monotonic()>deadline: self.fail('worker did not send actions')
                    time.sleep(.01)
                self.assertLess(Device.instances[1].reads,len(Device.instances[1].sent))
                self.assertGreaterEqual(Device.instances[1].reads,3)
            finally:
                worker.commands.put('stop');thread.join(2)
        self.assertFalse(thread.is_alive())
    def test_aligned_joint_follows_while_other_joints_align(self):
        Device.offsets={key:(0 if key=='shoulder_pan.pos' else 20) for key in worker.KEYS}
        with patch.dict(sys.modules,self.modules),patch.object(worker,'out',io.StringIO()):
            thread=threading.Thread(target=worker.run,args=('/leader','/follower','arm'))
            thread.start()
            try:
                deadline=time.monotonic()+2
                while len(Device.instances)<2 or len(Device.instances[1].sent)<2:
                    if time.monotonic()>deadline: self.fail('worker did not send actions')
                    time.sleep(.01)
                Device.offsets['shoulder_pan.pos']=20
                while not any(a['shoulder_pan.pos']==20 for a in Device.instances[1].sent):
                    if time.monotonic()>deadline: self.fail('aligned joint did not follow')
                    time.sleep(.01)
            finally:
                worker.commands.put('stop');thread.join(2)
        self.assertFalse(thread.is_alive())
        limits=Device.instances[1].limits[-1]
        self.assertEqual(limits['shoulder_pan'],360.0)
        self.assertEqual(limits['shoulder_lift'],5.0)
    def test_session_continues_past_forty_seconds_until_stopped(self):
        class Clock:
            current=0.0
            def monotonic(self): self.current+=.1; return self.current
            def sleep(self,seconds): pass
        class LongSessionDevice(Device):
            def send_action(self,action):
                super().send_action(action)
                worker.commands.put('stop' if len(self.sent)>=160 else 'heartbeat')
        clock=Clock()
        modules={
            'lerobot.teleoperators.so_leader':types.SimpleNamespace(SO101Leader=LongSessionDevice,SO101LeaderConfig=Config),
            'lerobot.robots.so_follower':types.SimpleNamespace(SO101Follower=LongSessionDevice,SO101FollowerConfig=Config),
        }
        with patch.dict(sys.modules,modules),patch.object(worker,'out',io.StringIO()),patch.object(worker,'time',clock):
            worker.run('/leader','/follower','arm')
        self.assertGreater(clock.current,40)
        self.assertEqual(len(Device.instances[1].sent),160)
        self.assertTrue(all(device.disconnected for device in Device.instances))
    def test_rejects_uncalibrated_motor(self):
        Device.calibrated=False
        with patch.dict(sys.modules,self.modules),self.assertRaisesRegex(RuntimeError,'calibration'):
            worker.run('/leader','/follower','arm')
        self.assertFalse(Device.instances[1].sent)
        self.assertTrue(Device.instances[0].disconnected)
    def test_heartbeat_timeout_stops_and_disconnects(self):
        with patch.dict(sys.modules,self.modules),patch.object(worker,'out',io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,'Mất kết nối'):
                worker.run('/leader','/follower','arm')
        self.assertTrue(Device.instances[1].sent)
        self.assertTrue(all(d.disconnected for d in Device.instances))
    def test_preflight_rejects_same_device(self):
        with patch.object(server,'read_calibration_profiles',return_value={'selected':'arm'}), patch.object(server,'calibration_files',return_value={'leader':['arm'],'follower':['arm']}), patch.object(server,'read_robot_ports',return_value={'leader':{'identity':'a'},'follower':{'identity':'b'}}), patch.object(server,'match_windows_device',return_value=['/dev/same']), patch.object(server.os,'access',return_value=True):
            result=server.teleoperation_preflight()
        self.assertFalse(result['ready'])
        self.assertTrue(any('khác nhau' in x for x in result['issues']))
    def test_saved_files_allow_reconnecting_ports_without_calibration(self):
        with patch.object(server,'read_calibration_profiles',return_value={'selected':'arm'}), patch.object(server,'calibration_files',return_value={'leader':['arm'],'follower':['arm']}), patch.object(server,'read_robot_ports',return_value={'leader':{'identity':'a'},'follower':{'identity':'b'}}), patch.object(server,'match_windows_device',return_value=[]), patch.object(server,'calibration_process',None), patch.object(server,'teleoperation_process',None), patch.object(server,'inference_process',None):
            result=server.teleoperation_preflight()
        self.assertFalse(result['ready'])
        self.assertTrue(result['can_attach'])
        self.assertEqual(result['attach_roles'],['leader','follower'])
    def test_missing_calibration_cannot_auto_attach_as_ready(self):
        with patch.object(server,'read_calibration_profiles',return_value={'selected':'arm'}), patch.object(server,'calibration_files',return_value={'leader':[],'follower':['arm']}), patch.object(server,'read_robot_ports',return_value={'leader':{'identity':'a'},'follower':{'identity':'b'}}), patch.object(server,'match_windows_device',return_value=[]), patch.object(server,'calibration_process',None), patch.object(server,'teleoperation_process',None), patch.object(server,'inference_process',None):
            result=server.teleoperation_preflight()
        self.assertFalse(result['can_attach'])
        self.assertTrue(any('Leader: chưa có file' in issue for issue in result['issues']))

if __name__=='__main__': unittest.main()
