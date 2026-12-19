"""Offline end-to-end checks with tiny silent and noise-only local test media."""
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "ugc-h3-local" / "scripts" / "edit.py"


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "needs FFmpeg")
class EditTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "clips").mkdir()
        self.ff("-f", "lavfi", "-i", "testsrc2=size=108x192:duration=1:rate=24", "clips/A.mp4")
        self.ff("-f", "lavfi", "-i", "color=red:size=240x136:duration=2:rate=30",
                "-f", "lavfi", "-i", "anoisesrc=d=2:a=0.15", "真实 拍摄.mp4")
        self.ff("-i", "clips/A.mp4", "-frames:v", "1", "-vf", "scale=288:512", "reference.png")
        self.jobs = [{"id": "A", "image": "reference.png"},
                     {"id": "B", "clip": "真实 拍摄.mp4", "trim_start": 0.25, "trim_duration": 0.75}]
        self.video = self.root / "final" / "ugc.mp4"

    def ff(self, *args):
        return subprocess.check_output(["ffmpeg", "-v", "error", *args], cwd=self.root)

    def edit(self, *args, ok=True):
        (self.root / "jobs.json").write_text(json.dumps(self.jobs))
        result = subprocess.run([sys.executable, str(SCRIPT), "jobs.json", "--width", "180", *args],
                                capture_output=True, text=True, cwd=self.root)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result

    def probe(self, path):
        return json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-of", "json", "-show_streams", str(path)],
            cwd=self.root))["streams"]

    def test_footage_plan_before_submit(self):
        plan = self.root / "mixed.json"
        cmd = [sys.executable, str(SCRIPT.with_name("h3.py")), plan.name]
        real = self.jobs[1]
        for clip, ok in [(real, True), (dict(real, trim_duration=10), False),
                         (dict(real, clip=plan.name), False)]:
            plan.write_text(json.dumps([dict(self.jobs[0], prompt="Move closer"), clip]))
            result = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            if ok:
                self.assertIn("B 实拍 0.750 s", result.stdout)
            self.assertFalse((self.root / ".ugc-h3").exists())

    def test_mixed(self):
        self.edit("--review-only")
        self.assertFalse(self.video.exists())
        self.assertEqual(self.probe("review/A_sheet.jpg")[0]["width"], 270 * 6)
        self.assertEqual(self.probe("review/B_sheet.jpg")[0]["width"], 270 * 5)
        self.edit()
        video, audio = self.probe(self.video)
        self.assertEqual((video["width"], video["height"], video["nb_frames"]), (180, 320, "42"))
        self.assertEqual((audio["sample_rate"], audio["channels"]), ("48000", 2))
        sound = self.ff("-i", str(self.video), "-map", "0:a", "-ac", "1", "-f", "s16le", "-")
        self.assertFalse(any(sound[:80000]))
        self.assertTrue(any(sound[100000:]))
        before = self.video.read_bytes()
        self.edit(ok=False)
        self.assertEqual(before, self.video.read_bytes())
        self.jobs.pop()
        self.edit("--force")
        self.assertEqual(len(self.probe(self.video)), 1)

    def test_voice_srt(self):
        self.ff("-f", "lavfi", "-i", "anullsrc=d=1", "narration.wav")
        (self.root / "sub.srt").write_text("1\n00:00:00,000 --> 00:00:00,550\n测试\n")
        self.edit("--voice", "narration.wav", "--srt", "sub.srt")
        video, audio, sub = self.probe(self.video)
        self.assertEqual(sub["codec_name"], "mov_text")
        self.assertAlmostEqual(float(audio["duration"]), float(video["duration"]), places=2)
        self.assertFalse(any(self.ff("-i", str(self.video), "-map", "0:a", "-f", "s16le", "-")))

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "optional Pillow captions")
    def test_burn_srt(self):
        self.jobs = [self.jobs[-1]]
        (self.root / "sub.srt").write_text(
            "1\n00:00:00,100 --> 00:00:00,300\n字幕 Test\n\n"
            "2\n00:00:00,500 --> 00:00:00,650\n第二行\n")
        self.edit("--srt", "sub.srt", "--burn-srt")
        video, audio = self.probe(self.video)
        self.assertEqual(video["nb_frames"], "18")
        self.assertEqual(audio["codec_type"], "audio")
        # The reference below the horizontal source is black except during each cue.
        strip = self.ff("-i", str(self.video), "-vf", "crop=180:40:0:224", "-pix_fmt", "gray",
                        "-f", "rawvideo", "-")
        frame = 180 * 40
        self.assertEqual([max(strip[i * frame:(i + 1) * frame]) > 180 for i in (0, 4, 9, 14, 17)],
                         [False, True, False, True, False])

    def test_invalid(self):
        self.edit("--burn-srt", ok=False)
        self.edit("--force", "--output", "clips/A.mp4", ok=False)
        (self.root / "late.srt").write_text("1\n00:00:00,000 --> 00:00:04,550\nLate\n")
        self.edit("--srt", "late.srt", ok=False)
        self.edit("--voice", "真实 拍摄.mp4", ok=False)
        for job in ({"id": "a"}, {"id": "../A"}, {"id": "B", "clip": "clips/A.mp4", "trim_start": -1},
                    {"id": "B", "clip": "clips/A.mp4", "trim_duration": 5}):
            self.jobs[1] = job
            self.edit(ok=False)
        self.assertFalse(self.video.exists())


if __name__ == "__main__":
    unittest.main()
