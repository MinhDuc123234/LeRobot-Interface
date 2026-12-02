import unittest
from inference_settings import validate_settings,checkpoint_options,robot_compatibility

class InferenceSettingsTests(unittest.TestCase):
    def test_robot_dimensions_only_identify_clear_incompatibility(self):
        def config(state,action):
            return {'input_features':{'observation.state':{'shape':state}},'output_features':{'action':{'shape':action}}}
        self.assertEqual(robot_compatibility(config([8],[7]))['status'],'incompatible')
        self.assertEqual(robot_compatibility(config([6],[6]))['status'],'unverified')
        self.assertEqual(robot_compatibility(config([6,1],[6]))['status'],'incompatible')
        self.assertEqual(robot_compatibility({})['status'],'unknown')
    def setUp(self): self.act={'type':'act','chunk_size':100,'n_action_steps':100,'temporal_ensemble_coeff':None}
    def test_defaults_and_cpu_selection(self):
        self.assertEqual(validate_settings(None,self.act)['device'],'cuda:0')
        self.assertEqual(validate_settings({'device':'cpu'},self.act)['device'],'cpu')
    def test_valid_act_and_bounds(self):
        settings=validate_settings({'device':'cuda:1','action_steps':50,'max_relative_target':3,'return_speed':45},self.act)
        self.assertEqual(settings['action_steps'],50);self.assertEqual(settings['max_relative_target'],3)
        for bad in (0,101,1.5,True):
            with self.assertRaises(ValueError):validate_settings({'action_steps':bad},self.act)
    def test_smoothing_requires_single_step_and_only_act(self):
        with self.assertRaisesRegex(ValueError,'bằng 1'):validate_settings({'action_steps':5,'ensemble':0.01},self.act)
        self.assertEqual(validate_settings({'action_steps':1,'ensemble':0.01},self.act)['ensemble'],0.01)
        with self.assertRaises(ValueError):validate_settings({'action_steps':1},{'type':'smolvla'})
    def test_checkpoint_defaults_are_read_without_modification(self):
        self.assertEqual(checkpoint_options(self.act)['action_steps'],100)
        self.assertFalse(checkpoint_options({'type':'smolvla'})['action_supported'])
    def test_bad_devices_and_motion_settings_rejected(self):
        for setting in ({'device':'cuda:bogus'},{'return_speed':1000},{'max_relative_target':-1},{'return_speed':float('nan')}):
            with self.assertRaises(ValueError):validate_settings(setting,self.act)
    def test_camera_mapping_validated(self):
        roles={'observation.images.front':'side','observation.images.top':'head'}
        self.assertEqual(validate_settings({'camera_roles':roles},self.act)['camera_roles'],roles)
        self.assertEqual(validate_settings({'camera_roles':{'observation.images.room.camera':'side'}},self.act)['camera_roles']['observation.images.room.camera'],'side')
        for bad in ({'x':'head'},{'observation.images.top':'bad'}, {'observation.images.top':'head','observation.images.front':'head'}):
            with self.assertRaises(ValueError):validate_settings({'camera_roles':bad},self.act)

if __name__=='__main__': unittest.main()
