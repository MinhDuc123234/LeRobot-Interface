import tempfile
import unittest
from pathlib import Path
from calibration_storage import capture,save

class CalibrationStorageTests(unittest.TestCase):
 def setUp(self):self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.path=self.root/"arm.json"
 def tearDown(self):self.temp.cleanup()
 def test_new_file_and_no_backup(self):
  state=capture(self.path,False)
  save(self.path,state,lambda temp:temp.write_text("new"))
  self.assertEqual(self.path.read_text(),"new")
  self.assertFalse(list(self.root.glob("*.backup-*")))
 def test_existing_requires_permission(self):
  self.path.write_text("old")
  with self.assertRaises(ValueError):capture(self.path,False)
  self.assertEqual(self.path.read_text(),"old")
 def test_old_file_survives_writer_failure(self):
  self.path.write_text("old");state=capture(self.path,True)
  def fail(temp):temp.write_text("partial");raise OSError("failed")
  with self.assertRaises(OSError):save(self.path,state,fail)
  self.assertEqual(self.path.read_text(),"old")
  self.assertFalse(list(self.root.glob(".calibration-*")))
 def test_rejects_file_created_during_session(self):
  state=capture(self.path,False);self.path.write_text("other")
  with self.assertRaises(ValueError):save(self.path,state,lambda temp:temp.write_text("new"))
  self.assertEqual(self.path.read_text(),"other")
 def test_rejects_symlink(self):
  target=self.root/"other";target.write_text("important");self.path.symlink_to(target)
  with self.assertRaises(ValueError):capture(self.path,True)
  self.assertEqual(target.read_text(),"important")
if __name__=="__main__":unittest.main()
