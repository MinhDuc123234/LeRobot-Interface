"""Isolated calibration worker checks; never accesses robot hardware."""
import json
import os
import queue
import threading
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

WORKER=Path(__file__).resolve().parent.parent/"skynex"/"calibration_worker.py"
DRIVER="""
from pathlib import Path
import os,time
ROOT=Path(os.environ['MOCK_CAL_DIR'])
class SO101FollowerConfig:
    def __init__(self,port,id,calibration_dir=None): self.port=port;self.id=id;self.calibration_dir=calibration_dir
class Bus:
    def __init__(self):
        names=['shoulder_pan','shoulder_lift','elbow_flex','wrist_flex','wrist_roll','gripper']
        self.motors={x:object() for x in (names[:-1] if (ROOT/'missing_joint').exists() else names)}
        self.is_connected=False;self.tick=0
    def _get_motors_list(self,motors): return motors or list(self.motors)
    def sync_read(self,*args,**kwargs):
        self.tick+=1
        value=4000 if (ROOT/'jump').exists() and self.tick==4 else 100+self.tick*40
        return {n:(100 if n=='wrist_roll' and (ROOT/'wrist_static').exists() else value) for n in args[1]}
    def disconnect(self): self.is_connected=False
class SO101Follower:
    def __init__(self,cfg): self.calibration_fpath=ROOT/(cfg.id+'.json');self.bus=Bus()
    def connect(self,calibrate=False): time.sleep(.2);self.bus.is_connected=True
    def disconnect(self): self.bus.disconnect()
    def _save_calibration(self,path=None):
        Path(path or self.calibration_fpath).write_text('saved')
    def calibrate(self):
        if self.calibration_fpath.exists():
            answer=input('Press ENTER to use provided calibration file or c to recalibrate')
            if answer!='c': return
        input('Move the joints to the middle')
        names=[x for x in self.bus.motors if x!='wrist_roll']
        mins,maxes=self.bus.record_ranges_of_motion(names)
        self._save_calibration()
"""
class CalibrationWorkerTests(unittest.TestCase):
 def setUp(self):
    self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    for folder in ("lerobot","lerobot/robots","lerobot/robots/so_follower"):
        p=self.root/folder;p.mkdir(exist_ok=True);(p/"__init__.py").write_text("")
    (self.root/"lerobot/robots/so_follower/__init__.py").write_text(DRIVER)
    if self._testMethodName.startswith("test_existing"):
        (self.root/"test.json").write_text("old")
    if self._testMethodName=='test_missing_motor_cannot_save':
        (self.root/'missing_joint').touch()
    env={**os.environ,"PYTHONPATH":str(self.root),"MOCK_CAL_DIR":str(self.root)}
    arg="new" if self._testMethodName=="test_existing_without_confirmation" else "replace"
    self.proc=subprocess.Popen([sys.executable,"-u",str(WORKER),"follower","/dev/fake","test",arg],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
    self.events=queue.Queue()
    threading.Thread(target=lambda:[self.events.put(line) for line in self.proc.stdout],daemon=True).start()
 def tearDown(self):
    if self.proc.poll() is None:self.proc.kill()
    self.proc.wait(timeout=5)
    for stream in (self.proc.stdin,self.proc.stdout,self.proc.stderr):stream.close()
    self.temp.cleanup()
 def next_event(self):
    try: line=self.events.get(timeout=5)
    except queue.Empty:self.fail("worker did not produce an event")
    return json.loads(line)
 def wait_state(self,state):
    for _ in range(40):
        e=self.next_event()
        if e.get("state")==state:return e
    self.fail("state not reached: "+state)
 def send(self,c):
    self.proc.stdin.write(json.dumps({"command":c})+"\n");self.proc.stdin.flush()
 def test_enters_range_without_middle_confirmation(self):
    for _ in range(10):
        event=self.next_event()
        self.assertNotEqual(event.get("state"),"middle")
        if event.get("state")=="range": break
    else:self.fail("range not reached automatically")
    self.send("cancel")
    self.wait_state("cancelled")
 def test_complete_and_save(self):
    self.wait_state("range")
    for _ in range(3): self.wait_state("range")
    self.send("finish");event=self.wait_state("complete")
    self.assertEqual(len(event["joints"]),6)
    self.assertTrue((self.root/"test.json").is_file())
 def test_save_requires_all_six_joints_including_wrist_roll(self):
    (self.root/'wrist_static').touch()
    initial=self.wait_state('range');self.assertFalse(initial.get('save_ready'))
    for _ in range(4):self.wait_state('range')
    self.send('finish')
    for _ in range(15):
        event=self.next_event()
        if 'wrist_roll' in event.get('message',''):
            self.assertFalse(event['save_ready']);break
    else:self.fail('missing wrist_roll not reported')
    self.assertFalse((self.root/'test.json').exists())
    self.send('cancel');self.wait_state('cancelled')
 def test_missing_motor_cannot_save(self):
    event=self.wait_state('error')
    self.assertIn('6 khớp',event['message'])
    self.assertFalse((self.root/'test.json').exists())
 def test_existing_without_confirmation(self):
    event=self.wait_state("error")
    self.assertIn("xác nhận",event["message"])
    self.assertEqual((self.root/"test.json").read_text(),"old")
 def test_existing_confirmed_replaced_without_backup(self):
    self.wait_state("range")
    for _ in range(3): self.wait_state("range")
    self.send("finish");self.wait_state("complete")
    self.assertEqual((self.root/"test.json").read_text(),"saved")
    backups=list(self.root.glob("test.json.backup-*"))
    self.assertEqual(backups,[])
 def test_existing_cancel_preserves_original(self):
    self.wait_state("range");self.send("cancel");self.wait_state("cancelled")
    self.assertEqual((self.root/"test.json").read_text(),"old")
    self.assertFalse(list(self.root.glob("test.json.backup-*")))
 def test_existing_changed_during_calibration_not_overwritten(self):
    self.wait_state("range")
    for _ in range(3): self.wait_state("range")
    (self.root/"test.json").write_text("changed elsewhere")
    self.send("finish");event=self.wait_state("error")
    self.assertIn("đã thay đổi",event["message"])
    self.assertEqual((self.root/"test.json").read_text(),"changed elsewhere")
 def test_cancel_before_middle(self):
    self.send("cancel");self.wait_state("cancelled")
    self.assertFalse((self.root/"test.json").exists())
 def test_encoder_jump_reports_joint_and_does_not_save(self):
    (self.root/"jump").touch()
    event=self.wait_state("error")
    self.assertTrue(event["joints"]["shoulder_pan"]["error"])
    self.assertIn("hiệu chuẩn lại",event["message"])
    self.assertFalse((self.root/"test.json").exists())
 def test_cancel_after_middle_warns_offset(self):
    self.wait_state("range")
    self.send("cancel");event=self.wait_state("cancelled")
    self.assertIn("Offset motor",event["message"])
    self.assertFalse((self.root/"test.json").exists())
if __name__=="__main__":unittest.main()
