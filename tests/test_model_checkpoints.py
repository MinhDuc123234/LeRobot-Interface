"""Checkpoints may share a config blob in the Hugging Face cache."""
import tempfile
import unittest
from pathlib import Path

from studio_server import checkpoints

class CheckpointTests(unittest.TestCase):
    def test_distinct_checkpoints_with_shared_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            blob=root/'config-blob.json'
            blob.write_text('{"type":"act"}',encoding='utf-8')
            for step in ('090000','100000'):
                directory=root/'checkpoints'/step/'pretrained_model'
                directory.mkdir(parents=True)
                (directory/'config.json').symlink_to(blob)
            self.assertEqual([item['name'].replace('\\','/') for item in checkpoints(root)], [
                'checkpoints/090000/pretrained_model',
                'checkpoints/100000/pretrained_model',
            ])

if __name__ == '__main__': unittest.main()
