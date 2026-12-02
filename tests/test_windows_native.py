"""Native Windows metadata and port checks, without opening robot hardware."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio_server as server

@unittest.skipUnless(os.name=='nt','Windows native only')
class WindowsPortsTests(unittest.TestCase):
    def test_matches_identity_not_old_com_number(self):
        items=[{'identity':r'USB\VID_1A86&PID_55D3\serial1','path':'COM7'}]
        with patch.object(server,'windows_serial_devices',return_value=items):
            self.assertEqual(server.match_windows_device(r'usb\vid_1a86&pid_55d3\SERIAL1'),['COM7'])
            self.assertEqual(server.match_windows_device(r'USB\VID_1A86&PID_55D3\other'),[])

    def test_native_connect_reports_port_without_opening_motor(self):
        identity=r'USB\VID_1A86&PID_55D3\serial1'
        with patch.object(server,'read_robot_ports',return_value={'leader':{'identity':identity}}),patch.object(server,'windows_serial_devices',return_value=[{'identity':identity,'path':'COM7'}]):
            result=server.connect_windows_robot('leader')
        self.assertEqual(result['state'],'native');self.assertEqual(result['port'],'COM7')
        self.assertIn('chưa xác nhận',result['message'])

    def test_preflight_finds_same_robot_after_unplug_and_com_change(self):
        identity=r'USB\VID_1A86&PID_55D3\serial1'
        saved={'leader':{'identity':identity,'port':'COM5'}}
        with patch.object(server,'read_robot_ports',return_value=saved),patch.object(server,'read_calibration_profiles',return_value={'selected':'arm'}),patch.object(server,'calibration_files',return_value={'leader':['arm'],'follower':[]}):
            with patch.object(server,'windows_serial_devices',return_value=[]):
                disconnected=server.calibration_preflight('leader','')
                self.assertIsNone(disconnected['port'])
            with patch.object(server,'windows_serial_devices',return_value=[{'identity':identity,'path':'COM9'}]):
                reconnected=server.calibration_preflight('leader','')
                self.assertTrue(reconnected['ready'],reconnected['issues'])
                self.assertEqual(reconnected['port'],'COM9')
                self.assertTrue(reconnected['existing'])

    def test_windows_pages_do_not_display_wsl_instructions(self):
        for page in (server.page(),server.device_page(),server.prepare_page()):
            self.assertNotIn('WSL',page)

    def test_removing_native_reference_keeps_shared_model_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=root/'windows';data.mkdir();model=root/'shared-model';model.mkdir()
            weight=model/'model.safetensors';weight.write_bytes(b'shared')
            library=data/'library.json';library.write_text(json.dumps([{'id':'m','path':str(model)}]))
            with patch.object(server,'DATA',data),patch.object(server,'LIB',library): server.remove_model('m')
            self.assertTrue(weight.is_file())
            self.assertEqual(json.loads(library.read_text()),[])

if __name__=='__main__':unittest.main()
