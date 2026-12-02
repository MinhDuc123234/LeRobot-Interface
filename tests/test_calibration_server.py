"""Tests subprocess calibration session orchestration without robot hardware."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import studio_server as app

WORKER="""
import json,sys
def emit(**data): print(json.dumps(data),flush=True)
names=['shoulder_pan','shoulder_lift','elbow_flex','wrist_flex','wrist_roll','gripper']
emit(state='range',message='range',save_ready=True,joints={n:{'position':1000,'save_ready':True} for n in names})
for line in sys.stdin:
 command=json.loads(line)['command']
 if command=='middle': emit(state='range',joints={'shoulder_pan':{'position':2,'range':1,'complete':False}})
 elif command=='finish': emit(state='complete',message='saved');break
 elif command=='cancel': emit(state='cancelled',message='stopped');break
"""
class ServerCalibrationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.oldroot=app.ROOT;app.ROOT=Path(self.tmp.name)
  (app.ROOT/"calibration_worker.py").write_text(WORKER)
  app.calibration_process=None;app.calibration_session={"state":"idle"}
  self.preflight=patch.object(app,"calibration_preflight",return_value={"ready":True,"issues":[],"port":"/dev/fake","profile":"test","existing":False})
  self.preflight.start()
 def tearDown(self):
  self.preflight.stop()
  if app.calibration_process:
   app.calibration_process.terminate();app.calibration_process.wait(timeout=5)
  app.ROOT=self.oldroot;self.tmp.cleanup()
 def wait_state(self,state):
  deadline=time.monotonic()+5
  while time.monotonic()<deadline:
   with app.lock:
    if app.calibration_session["state"]==state:return
   time.sleep(.02)
  self.fail("state not reached: "+state+" "+str(app.calibration_session))
 def test_commands_follow_real_worker_states(self):
  session=app.calibration_start("follower","usb",False,"test")["id"];self.wait_state("range")
  with self.assertRaises(ValueError):app.calibration_command(session,"middle")
  app.calibration_command(session,"finish");self.wait_state("complete")
 def test_cancel(self):
  session=app.calibration_start("leader","usb",False,"test")["id"];self.wait_state("range")
  app.calibration_command(session,"cancel");self.wait_state("cancelled")
 def test_finish_rejected_when_a_joint_is_not_ready(self):
  session=app.calibration_start("follower","usb",False,"test")["id"];self.wait_state("range")
  with app.lock:app.calibration_session['save_ready']=False
  with self.assertRaisesRegex(ValueError,'6 khớp'):app.calibration_command(session,'finish')
  app.calibration_command(session,'cancel');self.wait_state('cancelled')
 def test_finish_rejected_if_server_flag_true_but_one_joint_missing(self):
  session=app.calibration_start("follower","usb",False,"test")["id"];self.wait_state("range")
  with app.lock:del app.calibration_session['joints']['gripper']
  with self.assertRaisesRegex(ValueError,'6 khớp'):app.calibration_command(session,'finish')
  app.calibration_command(session,'cancel');self.wait_state('cancelled')
 def test_startup_timeout_reports_actionable_error(self):
  (app.ROOT/'calibration_worker.py').write_text('import time; time.sleep(3)')
  with patch.object(app,'CALIBRATION_START_TIMEOUT_SECONDS',.05):
   app.calibration_start('follower','usb',False,'test')
   self.wait_state('error')
  self.assertIn('45 giây',app.calibration_session['message'])
if __name__=="__main__":unittest.main()
