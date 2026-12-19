"""In-memory Studio double. No live tasks even if the workshop is online."""
import io
import json
import os
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/ugc-h3-local/scripts'))
import h3


class Studio:
    port = 8790

    def __init__(self):
        self.doc = dict(id='1'*32, revision=1, workflow={'shots': [dict(id='a'*32, name='镜头 1')]})
        self.assets = []
        self.jobs = {}
        self.lost = False
        self.requests = []

    def ready(self):
        pass

    def upload(self, path, name):
        self.assets.append(path)
        return str(len(self.assets))*32

    def post(self, path, body):
        if path == '/api/projects':
            self.doc.update(body)
            return self.doc
        base = '/api/projects/' + self.doc['id']
        if path == base + '/preflight':
            return dict(model='H3', warnings=[])
        if path == base + '/workflow':
            assert body['revision'] == self.doc['revision']
            self.doc['revision'] += 1
            shots = self.doc['workflow']['shots']
            if body['operation'] == 'rename':
                assert shots[0]['id'] == body['shot_id']
                shots[0]['name'] = body['name']
            else:
                assert body['operation'] == 'add'
                shots.append(dict(id='b'*32, name=body['name']))
            return self.doc
        assert path == base + '/jobs'
        self.requests.append(body)
        key = h3.uid(body['submission_id'])
        if key not in self.jobs:
            assert body['project_revision'] == self.doc['revision']
            self.doc['revision'] += 1
            job_id = str(len(self.jobs)+1)*32
            self.jobs[key] = dict(id=job_id, project_id=self.doc['id'], status='completed',
                                  output_url=f"/media/projects/{self.doc['id']}/jobs/{job_id}/result.mp4")
        if self.lost:
            self.lost = False
            raise TimeoutError
        return {'jobs': [self.jobs[key]]}

    def get(self, path):
        if path == '/api/projects/' + self.doc['id']:
            return self.doc
        return next(j for j in self.jobs.values() if path == '/api/jobs/' + j['id'])

    def download(self, url, target):
        target.write_bytes(b'video')


class H3Test(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        quiet = patch('sys.stdout', io.StringIO())
        quiet.start()
        self.addCleanup(quiet.stop)
        self.cli = Studio()
        self.args = Namespace(timeout=5, interval=1, no_wait=True)
        self.row = dict(id='B01', image='杯子.png', prompt='push in')
        Path('杯子.png').write_bytes(b'first')
        Path('end.jpg').write_bytes(b'last')
        self.file = Path('jobs.json')

    def run_manifest(self, *rows):
        self.file.write_text(json.dumps(rows or [self.row]))
        h3.run(self.cli, h3.manifest(self.file), self.args)

    def test_dry_and_init(self):
        self.file.write_text(json.dumps([self.row]))
        h3.initialize()
        with patch.object(sys, 'argv', ['h3.py']), patch.object(h3, 'Client') as client:
            h3.main()
            client.assert_not_called()
        self.assertEqual(json.loads(self.file.read_text()), [self.row])
        self.assertFalse(h3.ROOT.exists())

    def test_batch(self):
        with h3.lock(h3.ROOT):
            self.run_manifest(dict(self.row, last_image='end.jpg'),
                              dict(id='A02', references=['end.jpg', '杯子.png'], prompt='hold cup'))
            self.assertEqual(len(self.cli.jobs), 2)
            self.assertEqual(len(self.cli.assets), 2)
            a, b = self.cli.requests
            self.assertEqual((a['mode'], a['sampling_mode'], a['audio']), ('frames', 'turbo4', False))
            self.assertEqual(b['reference_ids'], [a['last_asset_id'], a['first_asset_id']])
            self.assertEqual(b['sampling_mode'], 'ref_turbo8')
            self.assertNotEqual(a['shot_id'], b['shot_id'])

    def test_transport_failure_resume_and_receipt(self):
        self.cli.lost = True
        with h3.lock(h3.ROOT):
            with self.assertRaises(TimeoutError):
                self.run_manifest()
            self.run_manifest()
            self.assertEqual(*self.cli.requests)
            self.assertEqual(len(self.cli.jobs), 1)
            self.args.no_wait = False
            with patch.object(h3, 'verify_video', return_value={}):
                self.run_manifest()
                self.run_manifest()
            self.assertEqual(len(self.cli.requests), 2)
            with self.assertRaises(h3.Error):
                self.run_manifest(dict(self.row, prompt='new shot'))
            clip = Path('clips/B01.mp4')
            clip.write_bytes(b'edited')
            with self.assertRaises(h3.Error):
                self.run_manifest()
            self.assertEqual(clip.read_bytes(), b'edited')

    def test_no_download_from_foreign_url_or_paused_job(self):
        with h3.lock(h3.ROOT):
            self.run_manifest()
            self.args.no_wait = False
            job = next(iter(self.cli.jobs.values()))
            job['output_url'] = 'https://invalid.example/clip'
            with self.assertRaises(h3.Error):
                self.run_manifest()
            job['status'] = 'paused'
            with self.assertRaises(h3.Error):
                self.run_manifest()
            self.assertFalse(Path('clips/B01.mp4').exists())
            self.assertEqual(len(self.cli.requests), 1)

    def test_bad_manifest_before_any_requests(self):
        for params in [dict(duration=True), dict(seed=-1), dict(sampling_mode='native50'),
                       dict(image='../outside'), dict(id='../test'), dict(audio=1),
                       dict(references=['end.jpg']), dict(trim_start=6), dict(id='b01')]:
            with self.subTest(params=params), self.assertRaises(h3.Error):
                self.run_manifest(self.row, dict(self.row, **dict({'id':'C02'}, **params)))
        self.assertFalse(self.cli.jobs)
        self.assertFalse(self.cli.assets)


if __name__ == '__main__':
    unittest.main()
