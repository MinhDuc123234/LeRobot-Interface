import types
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from policy_runtime import inspect_features,load_policy,local_hf_snapshot,processor_overrides,portable_preprocessor_config

def feature(*shape): return types.SimpleNamespace(shape=shape)

class PolicyFeatureTests(unittest.TestCase):
    def test_requires_cuda_without_silent_cpu_fallback(self):
        with tempfile.TemporaryDirectory() as tmp,patch('torch.cuda.is_available',return_value=False):
            (Path(tmp)/'config.json').write_text('{"type":"act"}',encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError,'GPU CUDA'):
                load_policy(tmp)
    def config(self, cameras):
        features={'observation.state':feature(6),**cameras}
        return types.SimpleNamespace(input_features=features,output_features={'action':feature(6)},image_features=cameras)
    def test_act_camera_mapping(self):
        cameras={f'observation.images.cam_{name}':feature(3,480,640) for name in ('head','wrist','side')}
        self.assertEqual(set(inspect_features(self.config(cameras)).values()),{'head','wrist','side'})
    def test_smolvla_camera_mapping(self):
        cameras={f'observation.images.camera{i}':feature(3,256,256) for i in (1,2,3)}
        self.assertEqual(list(inspect_features(self.config(cameras)).values()),['head','wrist','side'])
    def test_checkpoint_camera_rename_controls_input_roles_and_shapes(self):
        cameras={f'observation.images.camera{i}':feature(3,256,256) for i in (1,2,3)}
        config=self.config(cameras)
        rename={'observation.images.cam_head':'observation.images.camera1','observation.images.cam_side':'observation.images.camera2','observation.images.cam_wrist':'observation.images.camera3'}
        result=inspect_features(config,rename)
        self.assertEqual(result,{'observation.images.cam_head':'head','observation.images.cam_side':'side','observation.images.cam_wrist':'wrist'})
        self.assertEqual(config._studio_image_shapes['observation.images.cam_side'],(3,256,256))
    def test_ambiguous_camera_rename_is_rejected(self):
        config=self.config({'observation.images.camera1':feature(3,8,8)})
        with self.assertRaisesRegex(ValueError,'nhiều camera'):
            inspect_features(config,{'observation.images.head':'observation.images.camera1','observation.images.side':'observation.images.camera1'})
    def test_explicit_camera_mapping_respects_checkpoint_renames(self):
        cameras={f'observation.images.camera{i}':feature(3,256,256) for i in (1,2,3)}
        rename={'observation.images.front':'observation.images.camera1','observation.images.top':'observation.images.camera2','observation.images.wrist':'observation.images.camera3'}
        with self.assertRaisesRegex(ValueError,'Chưa gán camera'):
            inspect_features(self.config(cameras),rename)
        roles={'observation.images.front':'side','observation.images.top':'head','observation.images.wrist':'wrist'}
        self.assertEqual(inspect_features(self.config(cameras),rename,roles),roles)
        with self.assertRaisesRegex(ValueError,'cùng một camera'):
            inspect_features(self.config(cameras),rename,{**roles,'observation.images.top':'side'})
    def test_unknown_camera_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'camera'):
            inspect_features(self.config({'observation.images.unknown':feature(3,480,640)}))
    def test_wrong_action_shape_is_rejected(self):
        config=self.config({'observation.images.head':feature(3,480,640)})
        config.output_features={'action':feature(7)}
        with self.assertRaisesRegex(ValueError,'6 giá trị'): inspect_features(config)
    def test_multi_observation_policy_is_rejected(self):
        config=self.config({'observation.images.head':feature(3,480,640)})
        config.n_obs_steps=2
        with self.assertRaisesRegex(ValueError,'lịch sử'): inspect_features(config)
    def test_multi_task_dit_manages_its_own_observation_history(self):
        config=self.config({'observation.images.head':feature(3,480,640)})
        config.n_obs_steps=2;config.type='multi_task_dit'
        self.assertEqual(inspect_features(config),{'observation.images.head':'head'})
    def test_finds_existing_encoder_in_same_hub_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            hub=Path(tmp)/'hub';checkpoint=hub/'models--user--model'/'snapshots'/'checkpoint';checkpoint.mkdir(parents=True)
            clip=hub/'models--openai--clip-vit-base-patch16';revision='a'*40
            (clip/'refs').mkdir(parents=True);(clip/'refs'/'main').write_text(revision,encoding='utf-8')
            snapshot=clip/'snapshots'/revision;snapshot.mkdir(parents=True)
            (snapshot/'config.json').write_text('{}',encoding='utf-8');(snapshot/'pytorch_model.bin').write_bytes(b'x')
            self.assertEqual(local_hf_snapshot('openai/clip-vit-base-patch16',checkpoint),snapshot)
            self.assertIsNone(local_hf_snapshot('../invalid',checkpoint))
    def test_tokenizer_override_keeps_checkpoint_bundled_tokenizer(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'policy_preprocessor.json';repo='HuggingFaceTB/SmolVLM2-500M-Video-Instruct'
            def write(name):path.write_text(json.dumps({'steps':[{'registry_name':'tokenizer_processor','config':{'tokenizer_name':name}}]}),encoding='utf-8')
            write(repo)
            self.assertEqual(processor_overrides(tmp,'cpu',repo,Path('/cached'))['tokenizer_processor']['tokenizer_name'],str(Path('/cached')))
            write('tokenizer')
            self.assertNotIn('tokenizer_processor',processor_overrides(tmp,'cpu',repo,Path('/cached')))
    def test_relocated_windows_tokenizer_uses_temporary_manifest(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            revision='a'*40
            cp=Path(tmp)/'models--user--model'/'snapshots'/revision/'checkpoints'/'060000'/'pretrained_model'
            (cp/'tokenizer').mkdir(parents=True);(cp/'tokenizer'/'tokenizer.json').write_text('{}')
            source='C:\\Users\\old\\hub\\models--user--model\\snapshots\\'+revision+'\\checkpoints\\060000\\pretrained_model\\tokenizer'
            manifest={'steps':[{'registry_name':'tokenizer_processor','config':{'tokenizer_name':source},'artifacts':{'tokenizer_name':source}}]}
            file=cp/'policy_preprocessor.json';file.write_text(json.dumps(manifest),encoding='utf-8');original=file.read_bytes()
            with portable_preprocessor_config(cp) as path:
                temp=Path(path);fixed=json.loads(temp.read_text(encoding='utf-8'))
                self.assertEqual(fixed['steps'][0]['artifacts']['tokenizer_name'],'tokenizer')
                self.assertEqual(file.read_bytes(),original)
            self.assertFalse(temp.exists());self.assertEqual(file.read_bytes(),original)
    def test_unverifiable_tokenizer_reference_is_not_substituted(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            cp=Path(tmp)/'pretrained_model';(cp/'tokenizer').mkdir(parents=True);(cp/'tokenizer'/'tokenizer.json').write_text('{}')
            manifest={'steps':[{'registry_name':'tokenizer_processor','config':{},'artifacts':{'tokenizer_name':'Z:\\old\\different\\tokenizer'}}]}
            (cp/'policy_preprocessor.json').write_text(json.dumps(manifest),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Không tìm thấy tokenizer gốc'):
                with portable_preprocessor_config(cp):pass
    def test_missing_relative_artifact_is_reported_before_model_load(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            manifest={'steps':[{'registry_name':'tokenizer_processor','config':{},'artifacts':{'tokenizer_name':'tokenizer'}}]}
            (Path(tmp)/'policy_preprocessor.json').write_text(json.dumps(manifest),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'thiếu artifact tokenizer'):
                with portable_preprocessor_config(tmp):pass
    def test_relative_actions_are_rejected_until_supported(self):
        config=self.config({'observation.images.head':feature(3,480,640)})
        config.use_relative_actions=True
        with self.assertRaisesRegex(ValueError,'RTC'): inspect_features(config)

if __name__=='__main__': unittest.main()
