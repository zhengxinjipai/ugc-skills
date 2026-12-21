import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch
import test_h3
import production_plan as pp


class Managed(unittest.TestCase):
    def test_768_override(self):
        params = dict(count=1, resolution=320, prompt="pan", duration=5, shot_name="open")
        voice = dict(_per_line=True, shot_meta=dict(dialogue="Xin chào"), voice_binding={})
        with patch.object(pp.speech_plan, "compile_plan", return_value=([("A", voice)], [])):
            batch = pp.compile_batch([("A", params, [("pic", "abcdef0")], None)], {},
                                     dict(resolution=768, shots={"A": {}}), {})
        self.assertEqual(batch[0][1]["resolution"], 768)

    def test_receipt_and_offline_replay(self):
        client = Mock(base="local")
        client.features.return_value = {"production": True}
        state = dict(
            base_url="local", project_key="p", title="A", assets={"hash": "f" * 32}
        )
        batch = [
            (
                "S01",
                dict(
                    shot_meta=dict(client_shot_id="S01"),
                    strategy="audio_led",
                    resolution=480,
                ),
                ("file", "hash"),
            )
        ]

        def accept(body, key, route):
            self.assertEqual(route, "ugc-intakes")
            return dict(
                id=uuid.uuid5(uuid.UUID(key), "ugc-production-v1").hex,
                shot="S01",
                strategy="audio_led",
                project_id=uuid.uuid5(uuid.NAMESPACE_URL, "studio:lan:key:p").hex,
                state="accepted",
            )

        client.submit.side_effect = accept
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(pp, "STATE", Path(tmp) / "test.json"),
            patch.object(Path, "write_text"),
        ):
            pp.deliver(client, state, batch)
            pp.deliver(client, state, batch)
        self.assertEqual(client.submit.call_count, 1)
        client.upload.assert_not_called()

    def test_no_unknown_shots(self):
        with self.assertRaises(pp.Error):
            pp.compile_batch([], {}, dict(shots={"X": {}}), {})
