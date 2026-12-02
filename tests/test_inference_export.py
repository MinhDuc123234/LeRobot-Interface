import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import studio_server as app

class InferenceExportTests(unittest.TestCase):
    def test_saves_only_on_request_and_keeps_joint_values(self):
        sample={'time':1.25,'measured':[1,2,3,4,5,6],'target':[2,3,4,5,6,7],'command_fps':29.5,'camera_fps':None}
        with tempfile.TemporaryDirectory() as tmp,patch.object(app,'DATA',Path(tmp)),patch.object(app,'inference_session',{'id':'abc','state':'stopped'}):
            self.assertEqual(list(Path(tmp).iterdir()),[])
            result=app.save_inference_csv('abc',[sample])
            files=list((Path(tmp)/'inference_exports').glob('*.csv'))
            self.assertEqual(len(files),1);self.assertEqual(result['samples'],1)
            with files[0].open(encoding='utf-8-sig',newline='') as file: rows=list(csv.reader(file))
            self.assertEqual(rows[0][1],'shoulder_pan_measured')
            self.assertEqual(rows[1][0],'1.25');self.assertEqual(rows[1][1:3],['1','2'])
    def test_rejects_running_session_and_nonfinite_values(self):
        sample={'time':float('nan'),'measured':[0]*6,'target':[0]*6}
        with tempfile.TemporaryDirectory() as tmp,patch.object(app,'DATA',Path(tmp)),patch.object(app,'inference_session',{'id':'abc','state':'running'}):
            with self.assertRaises(ValueError): app.save_inference_csv('abc',[sample])
            app.inference_session['state']='stopped'
            with self.assertRaises(ValueError): app.save_inference_csv('abc',[sample])
            self.assertEqual(list(Path(tmp).iterdir()),[])

if __name__=='__main__': unittest.main()
