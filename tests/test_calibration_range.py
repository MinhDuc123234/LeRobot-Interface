import unittest
from calibration_range import RangeTracker,ReadingError,MIN_SAVED_RANGE

class RangeTests(unittest.TestCase):
 def test_per_joint_completion_and_role_thresholds(self):
  t=RangeTracker("follower",["shoulder_pan","gripper"])
  t.update({"shoulder_pan":1000,"gripper":1000})
  t.update({"shoulder_pan":2200,"gripper":1700})
  t.update({"shoulder_pan":3400,"gripper":2400})
  result=t.snapshot()
  self.assertTrue(result["shoulder_pan"]["complete"])
  self.assertTrue(result["gripper"]["complete"])
  self.assertEqual(result["gripper"]["target"],1400)
  leader=RangeTracker("leader",["gripper"]);leader.update({"gripper":1000});leader.update({"gripper":2200})
  self.assertTrue(leader.snapshot()["gripper"]["complete"])
 def test_short_range_is_not_ready_to_save(self):
  t=RangeTracker("leader",["shoulder_pan"])
  t.update({"shoulder_pan":1000});t.update({"shoulder_pan":1000+MIN_SAVED_RANGE-1})
  self.assertEqual(t.insufficient(["shoulder_pan"]),["shoulder_pan"])
 def test_center_is_first_reading_and_save_readiness_needs_valid_range(self):
  t=RangeTracker('leader',['shoulder_pan','wrist_roll'])
  t.update({'shoulder_pan':2000,'wrist_roll':2000})
  t.update({'shoulder_pan':1850,'wrist_roll':2100})
  data=t.snapshot()
  self.assertEqual(data['shoulder_pan']['center'],2000)
  self.assertTrue(all(joint['save_ready'] for joint in data.values()))
  self.assertEqual(t.insufficient(['shoulder_pan','wrist_roll']),[])
  t.update({'shoulder_pan':0,'wrist_roll':2100})
  self.assertFalse(t.snapshot()['shoulder_pan']['save_ready'])
  self.assertEqual(t.insufficient(['shoulder_pan','wrist_roll']),['shoulder_pan'])
 def test_wrap_jumps_stop_and_identify_joint(self):
  t=RangeTracker("follower",["elbow_flex"]);t.update({"elbow_flex":500})
  with self.assertRaises(ReadingError) as e:t.update({"elbow_flex":4000})
  self.assertEqual(e.exception.joint,"elbow_flex")
 def test_transient_invalid_filtered_repeated_invalid_stops(self):
  t=RangeTracker("leader",["gripper"]);t.update({"gripper":1000})
  for _ in range(4):t.update({"gripper":0})
  self.assertEqual(t.snapshot()["gripper"]["position"],1000)
  with self.assertRaises(ReadingError):t.update({"gripper":0})
 def test_target_is_reference_not_maximum(self):
  t=RangeTracker("follower",["gripper"]);t.update({"gripper":500});t.update({"gripper":2000});t.update({"gripper":2300})
  self.assertTrue(t.snapshot()["gripper"]["complete"])
if __name__=="__main__":unittest.main()
