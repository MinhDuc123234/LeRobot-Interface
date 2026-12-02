"""Discover LeLab jobs without copying or changing their model files."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import studio_server as app

class LeLabModelsTests(unittest.TestCase):
    def test_optional_source_starts_disconnected_and_does_not_scan(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'DATA',Path(tmp)),patch.object(app,'read',return_value=[]),patch.object(app,'lelab_models') as discover:
            self.assertEqual(app.read_lelab_source(),{'path':''})
            self.assertEqual(app.available_models(),[])
            discover.assert_not_called()
    def test_connect_train_directory_and_disconnect_without_modifying_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=root/'app';train=root/'huggingface'/'lerobot'/'outputs'/'train';job=train/'job1';job.mkdir(parents=True)
            (job/'job.json').write_text(json.dumps({'name':'model one'}),encoding='utf-8')
            model=job/'run';model.mkdir();config=model/'config.json';config.write_text('{"type":"act"}',encoding='utf-8')
            with patch.object(app,'DATA',data),patch.object(app,'read',return_value=[]):
                result=app.set_lelab_source(str(train));self.assertEqual(result['count'],1)
                self.assertEqual(app.read_lelab_source()['path'],str(train.resolve()))
                self.assertEqual(app.available_models()[0]['name'],'model one')
                app.clear_lelab_source();self.assertEqual(app.read_lelab_source(),{'path':''})
                self.assertEqual(app.available_models(),[])
            self.assertTrue(config.is_file())
    def test_invalid_source_does_not_replace_valid_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=root/'app';model=root/'model';model.mkdir();(model/'config.json').write_text('{"type":"act"}')
            with patch.object(app,'DATA',data):
                app.set_lelab_source(str(model))
                with self.assertRaises(ValueError):app.set_lelab_source(str(root/'missing'))
                self.assertEqual(app.read_lelab_source()['path'],str(model.resolve()))
    def test_imported_job_finds_cached_checkpoint_and_missing_is_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);jobs=root/'lerobot/outputs/train'
            for name,repo in [('present','person/model'),('missing','person/missing')]:
                directory=jobs/name;directory.mkdir(parents=True)
                (directory/'job.json').write_text(json.dumps({'name':name,'hf_repo_id':repo}),encoding='utf-8')
            cache=root/'hub/models--person--model';rev='a'*40
            snapshot=cache/'snapshots'/rev;snapshot.mkdir(parents=True)
            (snapshot/'config.json').write_text('{"type":"act"}',encoding='utf-8')
            (cache/'refs').mkdir();(cache/'refs/main').write_text(rev,encoding='utf-8')
            models={m['name']:m for m in app.lelab_models([root])}
            self.assertEqual(models['present']['path'],str(snapshot.resolve()))
            self.assertEqual(models['present']['checkpoints'][0]['policy'],'act')
            self.assertFalse(models['missing']['exists'])
            self.assertEqual(models['missing']['checkpoints'],[])
            self.assertEqual(models['present']['id'],{m['name']:m for m in app.lelab_models([root])}['present']['id'])
    def test_lelab_model_is_available_for_checkpoint_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'config.json').write_text('{"type":"act"}',encoding='utf-8')
            model={'id':'lelab-test','path':str(root)}
            with patch.object(app,'available_models',return_value=[model]):
                with self.assertRaisesRegex(ValueError,'Checkpoint không thuộc'):
                    app.validate_checkpoint('lelab-test','/not/a/checkpoint')

if __name__=='__main__': unittest.main()
