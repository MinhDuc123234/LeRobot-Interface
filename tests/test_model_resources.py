"""Resource resolution must reuse caches and never download during tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import studio_downloader as downloader
import studio_server as server

class ResourceDownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);(self.root/'config.json').write_text('{}')
        self.quiet=patch.object(downloader,'emit');self.quiet.start();self.addCleanup(self.quiet.stop)
    def test_existing_resources_do_not_download(self):
        with patch('model_audit.audit_checkpoint',return_value=[]),patch.object(downloader,'snapshot_download') as fetch:
            downloader.ensure_resources(self.root)
        fetch.assert_not_called()
    def test_base_and_tokenizer_share_one_download(self):
        missing=[{'code':'missing_tokenizer_cache','detail':'org/base'}, {'code':'missing_base_cache','detail':'org/base'}]
        with patch('model_audit.audit_checkpoint',side_effect=[missing,[],[]]),patch.object(downloader,'snapshot_download') as fetch:
            downloader.ensure_resources(self.root)
        fetch.assert_called_once()
        self.assertEqual(fetch.call_args.kwargs['repo_id'],'org/base')
        self.assertIn('*.safetensors',fetch.call_args.kwargs['allow_patterns'])
    def test_tokenizer_only_does_not_download_weights(self):
        missing=[{'code':'missing_tokenizer_cache','detail':'org/tokenizer'}]
        with patch('model_audit.audit_checkpoint',side_effect=[missing,[],[]]),patch.object(downloader,'snapshot_download') as fetch:
            downloader.ensure_resources(self.root)
        self.assertNotIn('*.safetensors',fetch.call_args.kwargs['allow_patterns'])
    def test_reports_remaining_missing_resources(self):
        missing=[{'code':'missing_base_weights','detail':'org/base'}]
        with patch('model_audit.audit_checkpoint',return_value=missing),patch.object(downloader,'snapshot_download'):
            with self.assertRaisesRegex(RuntimeError,'org/base'):downloader.ensure_resources(self.root)
    def test_download_failure_identifies_dependency(self):
        missing=[{'code':'missing_base_cache','detail':'org/base'}]
        with patch('model_audit.audit_checkpoint',return_value=missing),patch.object(downloader,'snapshot_download',side_effect=OSError('disk full')):
            with self.assertRaisesRegex(RuntimeError,'org/base.*disk full'):downloader.ensure_resources(self.root)
    def test_worker_failure_keeps_completed_model_in_library(self):
        from types import SimpleNamespace
        process=SimpleNamespace(stdout=[json.dumps({'type':'model_ready'}),json.dumps({'type':'error','message':'base missing'})],wait=lambda:1)
        jobs={'job':{'state':'downloading','name':''}}
        with patch.object(server,'DATA',self.root),patch.object(server,'jobs',jobs),patch.object(server,'processes',{}),patch.object(server,'save_jobs'),patch.object(server,'add') as add,patch.object(server.subprocess,'Popen',return_value=process):
            server.download('job','org/model')
        add.assert_called_once();self.assertEqual(jobs['job']['state'],'error')
        self.assertIn('base missing',jobs['job']['message']);self.assertIn('Model đã được thêm',jobs['job']['message'])
    def test_local_import_never_copies_or_reregisters_model(self):
        from types import SimpleNamespace
        process=SimpleNamespace(stdout=[],wait=lambda:0)
        jobs={'job':{'state':'downloading','name':''}}
        with patch.object(server,'jobs',jobs),patch.object(server,'processes',{}),patch.object(server,'save_jobs'),patch.object(server,'add') as add,patch.object(server.subprocess,'Popen',return_value=process) as launch:
            server.download('job','--local',str(self.root))
        add.assert_not_called();self.assertEqual(jobs['job']['state'],'done')
        self.assertEqual(launch.call_args.args[0][-2:],['--local',str(self.root)])

if __name__=='__main__': unittest.main()
