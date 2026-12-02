"""Preflight checks without opening real serial devices."""
import tempfile
import os
import unittest
from pathlib import Path
from unittest.mock import patch
import studio_server as app

class PreflightTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory()
  self.original=app.DATA;app.DATA=Path(self.temp.name)
 def tearDown(self):
  app.DATA=self.original;self.temp.cleanup()
 def test_missing_identity_and_profile(self):
  result=app.calibration_preflight("follower","")
  self.assertFalse(result["ready"])
  self.assertTrue(any("hồ sơ" in issue for issue in result["issues"]))
  self.assertTrue(any("Windows" in issue for issue in result["issues"]))
 def test_only_lists_robot_studio_calibration_files(self):
  directory=app.DATA/'calibration'/'leader';directory.mkdir(parents=True)
  (directory/'studio.json').write_text('{}')
  self.assertEqual(app.calibration_files(),{'leader':['studio'],'follower':[]})
 def test_delete_selected_profile_archives_both_calibrations(self):
  app.select_calibration_profile({'name':'arm','action':'create'})
  for role in ('leader','follower'):
   directory=app.DATA/'calibration'/role;directory.mkdir(parents=True)
   (directory/'arm.json').write_text(role)
  result=app.select_calibration_profile({'name':'arm','action':'delete'})
  self.assertEqual(result['profiles'],[]);self.assertEqual(result['selected'],'')
  self.assertEqual(result['files'],{'leader':[],'follower':[]})
  backups=list((app.DATA/'calibration_archive').glob('*/leader/arm.json'))
  self.assertEqual(len(backups),1)
  self.assertEqual(backups[0].read_text(),'leader')
  self.assertEqual((backups[0].parent.parent/'follower'/'arm.json').read_text(),'follower')
 def test_delete_rejected_during_robot_activity(self):
  app.select_calibration_profile({'name':'arm','action':'create'})
  with patch.object(app,'inference_process',object()):
   with self.assertRaisesRegex(ValueError,'trước khi xóa'):
    app.select_calibration_profile({'name':'arm','action':'delete'})
  self.assertIn('arm',app.read_calibration_profiles()['profiles'])
 def test_safe_match_and_existing_file(self):
  with patch.object(app,"read_calibration_profiles",return_value={"selected":"arm","profiles":["arm"]}), patch.object(app,"match_windows_device",return_value=["/dev/fake"]), patch.object(app.os,"access",return_value=True), patch.object(app,"calibration_files",return_value={"leader":[],"follower":[]}):
   result=app.calibration_preflight("follower","USB-mocked")
   self.assertTrue(result["ready"],result)
   with patch.object(app,"calibration_files",return_value={"leader":[],"follower":["arm"]}):
    result=app.calibration_preflight("follower","USB-mocked")
    self.assertTrue(result["ready"])
    self.assertTrue(result["existing"])
 def test_usb_identity_mapping(self):
  identity=r"USB\VID_1A86&PID_55D3\5B79016810"
  with patch.object(app,"windows_serial_devices",return_value=[{'identity':identity,'path':'COM9'}]):
   self.assertEqual(app.match_windows_device(identity),['COM9'])
   self.assertEqual(app.match_windows_device(r"USB\VID_1A86&PID_55D3\OTHER"),[])
 def test_no_arbitrary_windows_identity(self):
  self.assertEqual(app.match_windows_device("COM3"),[])
  self.assertEqual(app.match_windows_device(""),[])
 def test_saved_check_device_identity_is_reused_by_calibration(self):
  identity=r'USB\VID_1A86&PID_55D3\SERIAL01'
  with patch.object(app,'windows_serial_devices',return_value=[{'path':'COM5','identity':identity}]):
   app.save_windows_robot_port('follower','COM5',identity)
  with patch.object(app,'read_calibration_profiles',return_value={'selected':'arm'}),patch.object(app,'match_windows_device',return_value=['/dev/fake']) as match,patch.object(app.os,'access',return_value=True),patch.object(app,'calibration_files',return_value={'leader':[],'follower':[]}):
   result=app.calibration_preflight('follower','outdated-identity')
  match.assert_called_once_with(identity)
  self.assertTrue(result['ready'],result)
  self.assertEqual(result['port'],'/dev/fake')
if __name__=="__main__": unittest.main()
