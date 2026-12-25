"""The LAN handoff must not poll, fetch outputs or touch web/queue controls."""

import io
import json
import os
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "skills/ugc-h3-local/scripts")
)
import h3
import h3_client


class Reply(io.BytesIO):
    def __init__(self, status, data):
        super().__init__(json.dumps(data).encode())
        self.status = status


class Studio:
    def __init__(self):
        self.calls = []
        self.requests = {}
        self.fail_once = False
        self.uploads = 0

    def request(self, method, path, body, headers):
        self.calls.append((method, path, body, headers))

    def close(self):
        pass

    def getresponse(self):
        method, path, body, headers = self.calls[-1]
        if path.endswith("/capabilities"):
            return Reply(200, dict(api="v1", features={"video_intake": True}))
        assert headers["Authorization"] == "Bearer " + "X" * 48
        if (method, path) == ("GET", "/api/v1/health"):
            return Reply(200, dict(api="v1", queue="studio"))
        if (method, path) == ("POST", "/api/v1/assets"):
            self.uploads += 1
            assert "multipart/form-data" in headers["Content-Type"]
            assert b'name="file"' in body
            return Reply(200, {"id": str(self.uploads) * 32})
        assert method == "POST" and path in ("/api/v1/videos", "/api/v1/video-intakes")
        key = uuid.UUID(headers["Idempotency-Key"])
        if key in self.requests:
            assert body == self.requests[key]
        self.requests[key] = body
        if self.fail_once and len(self.requests) == 2:
            self.fail_once = False
            raise TimeoutError("lost receipt")
        params = json.loads(body)
        job = dict(
            id=key.hex,
            project_id="a" * 32,
            shot_id=params.get("shot_id", uuid.uuid5(key, "shot").hex),
            shot_name=params.get("shot_name", "renamed"),
            status="queued",
        )
        if path.endswith("/video-intakes"):
            return Reply(202, dict(
                state="held", intake_id=key.hex, project_id=job["project_id"],
                queue_status="queued", count=params["count"], shot_id=job["shot_id"],
                job_ids=[uuid.uuid5(key, str(i)).hex for i in range(params["count"])],
            ))
        return Reply(
            202,
            {
                "project_id": job["project_id"],
                "jobs": [
                    dict(job, id=uuid.uuid5(key, str(i)).hex)
                    for i in range(params["count"])
                ],
            },
        )


class H3Test(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        self.server = Studio()
        self.output = io.StringIO()
        for mock in [
            patch("sys.stdout", self.output),
            patch("h3_client.HTTPConnection", return_value=self.server),
            patch.dict(
                os.environ,
                {
                    "UGC_H3_BASE_URL": "http://192.168.0.9:8790/api/v1",
                    "STUDIO_KEY": "X" * 48,
                },
            ),
        ]:
            mock.start()
            self.addCleanup(mock.stop)
        self.row = dict(id="B01", image="杯子.png", prompt="push in")
        from PIL import Image

        Image.new("RGB", (320, 480)).save("杯子.png")
        Image.new("RGB", (320, 480)).save("end.jpg")
        self.file = Path("jobs.json")

    def invoke(self, *args):
        with patch.object(sys, "argv", ["h3.py", *args]):
            h3.main()

    def submit(self, *rows):
        self.file.write_text(json.dumps(rows or [self.row]))
        self.invoke("--shots", "all", "--generation", "standard", "--submit")

    def test_choose_flash_shots(self):
        self.file.write_text(json.dumps([self.row, dict(self.row, id="S02")]))
        with self.assertRaisesRegex(h3.Error, "请选择"):
            self.invoke("--submit")
        self.assertFalse(self.server.calls)
        with self.assertRaisesRegex(h3.Error, "请选择生成方式"):
            self.invoke("--submit", "--shots", "S02")
        self.assertFalse(self.server.calls)
        self.invoke("--submit", "--shots", "S02", "--generation", "standard")
        self.assertEqual(len(self.server.requests), 1)
        body = json.loads(next(iter(self.server.requests.values())))
        self.assertEqual((body["mode"], body["resolution"], body["sampling_mode"], body["count"]),
                         ("reference", 768, "flash8", 1))

    def test_preview_managed_plan_before_art_and_approval(self):
        draft = Path("plan.json")
        row = dict(self.row, image="pending.png", prompt="0–2 秒，杯盖保持静止。\n2–5 秒，焦点落在杯沿。")
        draft.write_text(json.dumps({"shots": [{"job": row}]}))
        self.invoke("--preview-prompts")
        self.assertEqual(Path("prompt-review/B01.txt").read_text(), row["prompt"])
        self.assertFalse(self.file.exists())
        self.assertFalse(self.server.calls)

    def test_explicit_generation_and_batch_stop(self):
        original = dict(self.row, resolution=768, sampling_mode="flash8", count=2)
        self.file.write_text(json.dumps([original]))
        self.invoke("--preview-prompts")
        with self.assertRaisesRegex(h3.Error, "快速测试.*标准生成"):
            self.invoke("--submit")
        self.assertFalse(self.server.calls)
        self.invoke("--generation", "quick", "--submit")
        sent = json.loads(next(iter(self.server.requests.values())))
        self.assertEqual((sent["resolution"], sent["sampling_mode"], sent["count"]), (320, "flash4", 2))
        self.assertEqual(self.server.calls[-1][1], "/api/v1/video-intakes")
        self.assertEqual(json.loads(self.file.read_text()), [original])
        calls = len(self.server.calls)
        self.invoke("--submit")
        with self.assertRaises(h3.Error):
            self.invoke("--generation", "standard", "--submit")
        with self.assertRaisesRegex(h3.Error, "请选择生成方式"):
            self.invoke("--retake", "B01", "--submit")
        self.assertEqual(len(self.server.calls), calls)
        self.invoke("--retake", "B01", "--generation", "standard", "--submit")
        second = json.loads(list(self.server.requests.values())[-1])
        self.assertEqual((second["resolution"], second["sampling_mode"]), (768, "flash8"))
        self.assertEqual(second["prompt"], sent["prompt"])
        self.assertEqual(len(self.server.requests), 2)
        self.assertEqual(self.server.uploads, 1)

    def test_only_apply_tier_to_selected_flash_jobs(self):
        rows = [dict(self.row, last_image="end.jpg"),
                dict(self.row, id="B02", resolution=320, sampling_mode="flash4")]
        self.file.write_text(json.dumps(rows))
        with self.assertRaisesRegex(h3.Error, "不支持"):
            self.invoke("--shots", "all", "--generation", "quick", "--submit")
        self.assertFalse(self.server.calls)
        self.invoke("--shots", "B02", "--generation", "standard", "--submit")
        sent = json.loads(next(iter(self.server.requests.values())))
        self.assertEqual((sent["resolution"], sent["sampling_mode"]), (768, "flash8"))
        self.assertEqual(list(json.loads(h3.STATE.read_text())["shots"]), ["B02"])

    def test_native_768(self):
        self.submit(dict(self.row, resolution=768))
        body = json.loads(next(iter(self.server.requests.values())))
        self.assertEqual(body["resolution"], 768)

    def test_candidates_and_retake(self):
        self.submit(dict(self.row, count=2))
        rec = json.loads(h3.STATE.read_text())["shots"]["B01"]
        self.assertEqual(len(rec["job_ids"]), 2)
        self.file.write_text(json.dumps([dict(self.row, prompt="tilt")]))
        self.invoke("--retake", "B01", "--generation", "standard", "--submit")
        latest = json.loads(h3.STATE.read_text())["shots"]["B01"]
        self.assertEqual(latest["shot_id"], rec["shot_id"])
        self.assertEqual(latest["history"][0]["job_ids"], rec["job_ids"])
        self.assertNotIn("shot_name", latest["body"])
        self.assertEqual(self.server.uploads, 1)

    def test_bad_image_offline(self):
        Path("杯子.png").write_bytes(b"invalid")
        with self.assertRaises(OSError):
            self.submit()
        self.assertFalse(self.server.calls)

    def test_original_and_changed_images_blocked(self):
        from plan import fingerprint, sha

        p = dict(round="", original_hashes=[sha("杯子.png")], replace_product=True)
        s = dict(job=self.row, origin="product", masters=["end.jpg"])
        with self.assertRaises(h3.Error):
            fingerprint(p, s)
        p["replace_product"] = False
        s["approved"] = fingerprint(p, s)
        Path("plan.json").write_text(json.dumps(dict(p, shots=[s])))
        Path("杯子.png").write_bytes(Path("end.jpg").read_bytes())
        with self.assertRaises(h3.Error):
            self.submit()
        self.assertFalse(self.server.calls)

    def test_offline(self):
        self.file.write_text(json.dumps([self.row]))
        self.invoke("--init")
        self.invoke()
        self.assertEqual(json.loads(self.file.read_text()), [self.row])
        self.assertFalse(h3.ROOT.exists())
        self.assertFalse(self.server.calls)

    def test_brief_is_local_and_preserved(self):
        notes = Path("brief.md")
        self.invoke("--init")
        template = Path(h3.__file__).resolve().parents[1] / "references/brief.md"
        self.assertEqual(notes.read_bytes(), template.read_bytes())
        private = "local continuity notes for presenter 17"
        notes.write_text(private)
        self.invoke("--init")
        self.assertEqual(notes.read_text(), private)
        self.file.write_text(json.dumps([self.row]))
        self.invoke("--preview-prompts")
        self.assertEqual(Path("prompt-review/B01.txt").read_text(), self.row["prompt"])
        self.invoke("--submit", "--generation", "standard")
        for _, _, body, _ in self.server.calls:
            self.assertNotIn(private.encode(), body or b"")

    def test_one_project_different_shots_and_no_poll(self):
        self.file.write_text(
            json.dumps(
                [
                    dict(self.row, last_image="end.jpg", shot_name="开场"),
                    dict(
                        id="A02", references=["end.jpg", "杯子.png"], prompt="hold cup"
                    ),
                ]
            )
        )
        self.invoke("--shots", "B01", "--submit", "--project-name", "随行杯")
        self.invoke("--shots", "A02", "--submit", "--generation", "standard")
        self.assertEqual(self.server.uploads, 2)
        a, b = map(json.loads, self.server.requests.values())
        self.assertEqual(
            (a["mode"], a["sampling_mode"], a["audio"]), ("frames", "turbo4", False)
        )
        self.assertEqual(b["reference_ids"], [a["last_asset_id"], a["first_asset_id"]])
        self.assertEqual(b["sampling_mode"], "flash8")
        self.assertEqual(a["project_key"], b["project_key"])
        self.assertEqual(b["project_name"], "随行杯")
        self.assertEqual((a["shot_name"], b["shot_name"]), ("开场", "A02"))
        self.assertNotIn("X" * 48, h3.STATE.read_text() + self.output.getvalue())
        self.assertFalse(Path("clips").exists())
        self.invoke("--receipt")
        self.invoke("--shots", "all", "--submit")
        self.assertEqual(len(self.server.calls), 8)

    def test_partial_timeout_exact_replay(self):
        rows = [self.row, dict(self.row, id="S02"), dict(self.row, id="S03")]
        self.server.fail_once = True
        with self.assertRaisesRegex(h3.Error, "S02"):
            self.submit(*rows)
        self.assertEqual(len(self.server.requests), 2)
        self.submit(*rows)
        self.assertEqual(len(self.server.requests), 3)
        self.assertEqual(self.server.uploads, 1)
        posts = [
            headers["Idempotency-Key"]
            for _, path, _, headers in self.server.calls
            if path.endswith("/video-intakes")
        ]
        self.assertEqual(len(posts), 4)
        self.assertEqual(posts[1], posts[2])
        with self.assertRaises(h3.Error):
            self.submit(dict(self.row, prompt="new shot"))
        self.assertEqual(len(self.server.requests), 3)

    def test_no_redirects_and_no_secret_in_errors(self):
        for status in (302, 401, 422, 503):
            with patch.object(
                self.server,
                "getresponse",
                return_value=Reply(status, {"detail": "X" * 48}),
            ):
                with self.assertRaises(h3.Error) as context:
                    self.submit()
                self.assertNotIn("X" * 48, str(context.exception))
        self.assertEqual(len(self.server.calls), 4)
        self.assertFalse(h3.STATE.exists())

    def test_config_binding(self):
        for bad in (
            "http://example.com:8790/api/v1",
            "http://8.8.8.8:8790/api/v1",
            "http://User:pass@192.168.1.1:8790/api/v1",
            "http://192.168.1.1:8790/api",
        ):
            with self.assertRaises(h3.Error):
                h3_client.Client(bad, "X" * 48)
        with (
            patch.dict(os.environ, clear=True),
            patch.object(h3_client, "CONFIG", Path("cfg/studio.json")),
        ):
            with patch("getpass.getpass", return_value="X" * 48):
                self.invoke("--configure", "http://192.168.0.9:8790/api/v1")
            self.assertEqual(h3_client.CONFIG.stat().st_mode & 0o777, 0o600)
            self.invoke("--doctor")
            os.environ["UGC_H3_BASE_URL"] = "http://192.168.0.8:8790/api/v1"
            with self.assertRaises(h3.Error):
                self.invoke("--doctor")
        self.assertEqual(len(self.server.calls), 2)

    def test_no_legacy_resubmission(self):
        h3.ROOT.mkdir()
        (h3.ROOT / "video.json").write_text("{}")
        with self.assertRaises(h3.Error):
            self.submit()
        self.assertFalse(self.server.calls)

    def test_bad_manifest_before_any_requests(self):
        for params in [
            dict(duration=True),
            dict(seed=-1),
            dict(sampling_mode="flash9"),
            dict(image="../outside"),
            dict(id="../test"),
            dict(audio=1),
            dict(references=["end.jpg"]),
            dict(trim_start=6),
            dict(id="b01"),
            dict(shot_name="B01"),
            dict(shot_name=""),
            dict(base_url="http://10.0.0.9"),
        ]:
            with self.subTest(params=params), self.assertRaises(h3.Error):
                self.submit(self.row, dict(self.row, **dict({"id": "C02"}, **params)))
        self.assertFalse(self.server.calls)


if __name__ == "__main__":
    unittest.main()
