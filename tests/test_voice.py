"""Offline coverage of speech design, receipt replay and non-destructive export."""
import io
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ugc-h3-local/scripts"))
import voice


class VoiceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.state = root / ".ugc-h3"
        self.script = root / "script.txt"
        self.script.write_text("试试这款杯子。", encoding="utf-8")
        self.output = root / "voice.wav"
        self.args = [str(self.script), "--language", "zh", "--style", "自然", "--output", str(self.output)]
        for item in [patch.object(voice, "STATE", self.state), patch("sys.stdout", io.StringIO())]:
            item.start()
            self.addCleanup(item.stop)
        client = patch.object(voice, "Client", autospec=True)
        self.client = client.start().return_value
        self.addCleanup(client.stop)
        self.job = "1" * 32
        self.url = f"/media/speech/jobs/{self.job}/result.wav"
        self.client.post.return_value = {"jobs": [{"id": self.job}]}
        self.client.get.side_effect = self.complete
        self.client.download.side_effect = self.download

    def complete(self, path):
        self.assertEqual(path, f"/api/speech/jobs/{self.job}")
        return {"id": self.job, "status": "completed", "output_url": self.url,
                "request_id": self.client.post.call_args.args[1]["request_id"]}

    def download(self, url, dest):
        self.assertEqual(url, self.url)
        with wave.open(str(dest), "wb") as wav:
            wav.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            wav.writeframes(bytes(9600))

    def submit(self):
        voice.main(self.args + ["--submit"])

    def test_preview_and_validation_are_offline(self):
        voice.main(self.args)
        for value in ("  ", "X" * 6001):
            self.script.write_text(value, encoding="utf-8")
            with self.assertRaises(voice.Error):
                self.submit()
        self.assertFalse(self.state.exists())
        voice.Client.assert_not_called()

    def test_speech_design_only_and_reuse(self):
        self.submit()
        self.submit()
        self.assertAlmostEqual(voice.duration(self.output), 0.1)
        self.client.post.assert_called_once()
        self.client.download.assert_called_once()
        endpoint, payload = self.client.post.call_args.args
        self.assertEqual(endpoint, "/api/speech/jobs")
        self.assertEqual(payload["mode"], "design")
        self.assertEqual(payload["text"], "试试这款杯子。")
        self.assertNotIn("voice_id", payload)
        self.assertNotIn("asset_id", payload)
        self.script.write_text("新的文案", encoding="utf-8")
        with self.assertRaises(voice.Error):
            self.submit()
        self.client.post.assert_called_once()

    def test_lost_response_replays_the_same_request(self):
        self.client.post.side_effect = [TimeoutError(), self.client.post.return_value]
        with self.assertRaises(TimeoutError):
            self.submit()
        self.submit()
        first, second = self.client.post.call_args_list
        self.assertEqual(first, second)
        self.assertRegex(first.args[1]["request_id"], "^[0-9a-f]{32}$")

    def test_wait_timeout_then_resume_without_reposting(self):
        self.client.get.side_effect = lambda path: dict(self.complete(path), status="queued")
        with patch.object(voice.time, "monotonic", side_effect=[0, 2000]):
            with self.assertRaisesRegex(voice.Error, "超时"):
                self.submit()
        self.client.get.side_effect = self.complete
        self.submit()
        self.client.post.assert_called_once()
        self.assertTrue(self.output.exists())

    def test_bad_status_or_unrelated_media_never_downloaded(self):
        for change in ({"status": "paused"}, {"status": "failed"}, {"request_id": "0" * 32},
                       {"output_url": "/media/speech/jobs/" + "0" * 32 + "/result.wav"}):
            self.client.get.side_effect = lambda path, change=change: dict(self.complete(path), **change)
            with self.assertRaises(voice.Error):
                self.submit()
        self.client.download.assert_not_called()
        self.client.post.assert_called_once()

    def test_invalid_audio_is_not_published(self):
        self.client.download.side_effect = lambda url, path: path.write_bytes(b"bad wav")
        with self.assertRaises(voice.Error):
            self.submit()
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
