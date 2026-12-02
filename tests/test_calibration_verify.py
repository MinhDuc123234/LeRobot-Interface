"""Read-only calibration comparison without physical hardware."""
import json
import sys
import types
import unittest
from unittest.mock import patch

import calibration_verify_worker as worker
import studio_server as server

class VerifyTests(unittest.TestCase):
    def test_bus_reads_and_disconnects_without_disabling_torque(self):
        class Bus:
            is_connected=False
            is_calibrated=True
            def connect(self): self.is_connected=True
            def disconnect(self,disable_torque=True):
                self.disabled=disable_torque;self.is_connected=False
        bus=Bus()
        class Config:
            def __init__(self,**kwargs): self.__dict__.update(kwargs)
        class Device:
            def __init__(self,config): self.bus=bus
        module=types.ModuleType('lerobot.robots.so_follower')
        module.SO101Follower=Device;module.SO101FollowerConfig=Config
        with patch.dict(sys.modules,{'lerobot.robots.so_follower':module}):
            self.assertTrue(worker.main('follower','COM999','profile','missing'))
        self.assertFalse(bus.disabled);self.assertFalse(bus.is_connected)

    def test_server_checks_selected_profile_and_reports_result(self):
        check={'ready':True,'issues':[],'existing':True,'profile':'arm','port':'COM999'}
        proc=types.SimpleNamespace(communicate=lambda timeout:(json.dumps({'matched':False}),None))
        with patch.object(server,'calibration_preflight',return_value=check),patch.object(server.subprocess,'Popen',return_value=proc):
            result=server.verify_calibration('follower','arm')
            self.assertFalse(result['matched']);self.assertEqual(result['profile'],'arm')
            with self.assertRaisesRegex(ValueError,'Hồ sơ đã thay đổi'):
                server.verify_calibration('follower','other')

if __name__=='__main__':unittest.main()
