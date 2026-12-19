"""Offline scene extraction and safe handoff boundaries."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'skills/ugc-h3-local/scripts'
sys.path.insert(0, str(SCRIPTS))
import split  # noqa: E402


class TestSplit(unittest.TestCase):
    def test_long_shots_and_fast_cuts(self):
        self.assertEqual(split.segments(24, []), [(0,8), (8,16), (16,24)])
        self.assertEqual(split.segments(2,[.1,1,1.95]), [(0,1),(1,2)])
        self.assertEqual(split.segments(2,[.1],True), [(0,.1),(.1,2)])
        for cuts in ([0],[-1],[2,1],[3]):
            with self.assertRaises(ValueError):
                split.segments(3,cuts,True)
        with self.assertRaises(ValueError):
            split.segments(501,[])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs FFmpeg')
    def test_split_and_require_prompts(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / '参考 视频.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f','lavfi','-i','color=black:s=288x512:d=1:r=24',
                            '-f','lavfi','-i','color=white:s=288x512:d=2:r=24',
                            '-filter_complex','concat=n=2:v=1:a=0', str(source)],check=True)
            cmd = [sys.executable,str(SCRIPTS/'split.py'), str(source)]
            subprocess.run(cmd,cwd=root,check=True,capture_output=True)
            self.assertEqual(len(list((root/'frames').glob('*.png'))),6)
            self.assertEqual([j['duration'] for j in json.loads((root/'jobs.json').read_text())],[1,2])
            result = subprocess.run([sys.executable,str(SCRIPTS/'h3.py')],cwd=root,capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertFalse((root/'.ugc-h3').exists())
            (root/'prompts/S01.txt').write_text('saved')
            self.assertNotEqual(subprocess.run(cmd,cwd=root,capture_output=True).returncode,0)
            self.assertEqual((root/'prompts/S01.txt').read_text(),'saved')


if __name__ == '__main__':
    unittest.main()
