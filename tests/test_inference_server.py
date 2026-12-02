"""Server preflight prevents model start when the follower is unavailable."""
import json
import unittest
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
import studio_server as app

class InferenceServerTests(unittest.TestCase):
    def test_stop_requests_return_and_second_stop_aborts(self):
        pipe=StringIO();process=SimpleNamespace(stdin=pipe)
        with patch.object(app,'inference_process',process),patch.object(app,'inference_session',{'id':'a','state':'running'}):
            app.inference_command('a','stop')
            self.assertEqual(app.inference_session['state'],'stopping')
            app.inference_session['state']='returning'
            app.inference_command('a','stop')
        self.assertEqual([json.loads(line)['command'] for line in pipe.getvalue().splitlines()],['stop','abort'])
    def test_rejects_unavailable_follower_before_launch(self):
        with patch.object(app,'inference_process',None),patch.object(app,'calibration_preflight',return_value={'ready':False,'issues':['Follower chưa được kết nối.']}),patch.object(app.subprocess,'Popen') as launch:
            with self.assertRaisesRegex(ValueError,'Follower chưa được kết nối'):
                app.inference_start('model','checkpoint',30,'')
            launch.assert_not_called()
    def test_rejects_unconfirmed_calibration_before_launch(self):
        with patch.object(app,'inference_process',None),patch.object(app,'calibration_preflight',return_value={'ready':True,'existing':False}),patch.object(app.subprocess,'Popen') as launch:
            with self.assertRaisesRegex(ValueError,'calibration'):
                app.inference_start('model','checkpoint',30,'')
            launch.assert_not_called()
    def test_rejects_concurrent_inference(self):
        with patch.object(app,'inference_process',object()):
            with self.assertRaisesRegex(ValueError,'đang chạy'):
                app.inference_start('model','checkpoint',30,'')
    def test_rejects_invalid_fps(self):
        for fps in (0,61,30.5,True):
            with self.assertRaisesRegex(ValueError,'FPS'):
                app.inference_start('model','checkpoint',30,'',fps)

if __name__=='__main__': unittest.main()
