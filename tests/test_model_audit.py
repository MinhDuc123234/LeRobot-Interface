import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from model_audit import audit_checkpoint,checkpoint_robot_compatibility
import studio_server

class ModelAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        (self.root/'config.json').write_text(json.dumps({'type':'smolvla','vlm_model_name':'owner/base'}))
        self.module=patch('model_audit._module_available',return_value=True);self.module.start();self.addCleanup(self.module.stop)
        self.policy=patch('model_audit._policy_available',return_value=True);self.policy.start();self.addCleanup(self.policy.stop)
        self.cache=patch('model_audit._cached_file',return_value=False);self.cache.start();self.addCleanup(self.cache.stop)

    def test_reports_missing_files_and_base(self):
        issues=audit_checkpoint(self.root)
        self.assertEqual({i['detail'] for i in issues if i['code']=='missing_file'},
            {'model.safetensors','policy_preprocessor.json','policy_postprocessor.json'})
        self.assertIn({'code':'missing_base_cache','detail':'owner/base'},issues)

    def test_reports_missing_processor_state_and_tokenizer(self):
        (self.root/'model.safetensors').touch()
        (self.root/'policy_preprocessor.json').write_text(json.dumps({'steps':[
            {'registry_name':'tokenizer_processor','config':{'tokenizer_name':'owner/tokenizer'}},
            {'registry_name':'normalizer_processor','state_file':'stats.safetensors'}]}))
        (self.root/'policy_postprocessor.json').write_text(json.dumps({'steps':[]}))
        issues=audit_checkpoint(self.root)
        self.assertIn({'code':'missing_file','detail':'stats.safetensors'},issues)
        self.assertIn({'code':'missing_tokenizer_cache','detail':'owner/tokenizer'},issues)

    def test_complete_checkpoint_is_not_claimed_as_runnable(self):
        self.cache.stop();self.cache=patch('model_audit._cached_file',return_value=True);self.cache.start()
        (self.root/'model.safetensors').touch()
        for name in ('policy_preprocessor.json','policy_postprocessor.json'):
            (self.root/name).write_text(json.dumps({'steps':[]}))
        self.assertEqual(audit_checkpoint(self.root),[])

    def test_file_check_reports_declared_so101_vector_compatibility(self):
        (self.root/'config.json').write_text(json.dumps({'type':'act','input_features':{'observation.state':{'shape':[6]}},'output_features':{'action':{'shape':[6]}}}))
        self.assertEqual(checkpoint_robot_compatibility(self.root)['status'],'unverified')

    def test_invalid_processor_is_reported(self):
        (self.root/'policy_preprocessor.json').write_text('{bad json')
        self.assertIn({'code':'invalid_processor','detail':'policy_preprocessor.json'},audit_checkpoint(self.root))

    def test_reports_base_weights_when_only_config_is_cached(self):
        with patch('model_audit._cached_file',side_effect=lambda repo,name,checkpoint:name=='config.json'):
            self.assertIn({'code':'missing_base_weights','detail':'owner/base'},audit_checkpoint(self.root))

    def test_file_only_check_does_not_check_installed_libraries(self):
        with patch('model_audit._module_available',side_effect=AssertionError('should not check libraries')),patch('model_audit._policy_available',side_effect=AssertionError('should not check policy')):
            issues=audit_checkpoint(self.root,files_only=True)
        self.assertIn({'code':'missing_file','detail':'model.safetensors'},issues)
        self.assertIn({'code':'missing_base_cache','detail':'owner/base'},issues)

    def test_file_check_accepts_only_checkpoint_in_selected_model(self):
        model={'id':'m','path':str(self.root)}
        with patch.object(studio_server,'available_models',return_value=[model]),patch.object(studio_server,'checkpoints',return_value=[{'path':str(self.root)}]):
            result=studio_server.check_checkpoint_files('m',str(self.root))
            self.assertIn({'code':'missing_file','detail':'model.safetensors'},result['issues'])
            with self.assertRaises(ValueError): studio_server.check_checkpoint_files('m',str(self.root/'other'))

if __name__=='__main__': unittest.main()
