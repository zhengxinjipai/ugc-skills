"""Studio v1 test double. No network, voice models, or production media."""

import json
import os
import shutil
import subprocess
import uuid
import unittest
from pathlib import Path
from unittest.mock import patch

import test_h3
from test_h3 import Reply, h3


class VoiceStudio(test_h3.Studio):
    def __init__(self):
        super().__init__()
        self.roles = [
            dict(
                voice_id="host-vi",
                voice_version=1,
                language="vi",
                name="Host A",
                native=True,
                narration=True,
                private_path="never export",
            )
        ]
        self.features = dict(
            voices=True,
            native_voice_binding=True,
            narrations=True,
            shot_meta=True,
            video_intake=True,
        )
        self.voices = {}
        self.fail = None

    def getresponse(self):
        method, path, body, headers = self.calls[-1]
        assert headers["Authorization"] == "Bearer " + "X" * 48
        if path.endswith("/capabilities"):
            return Reply(200, dict(api="v1", features=self.features))
        if path.endswith("/voices"):
            assert method == "GET"
            return Reply(200, dict(voices=self.roles))
        if not path.endswith(("/video-intakes", "/narrations")):
            return super().getresponse()
        assert method == "POST"
        key = uuid.UUID(headers["Idempotency-Key"])
        params = json.loads(body)
        if path.endswith("/video-intakes"):
            if key in self.requests:
                assert self.requests[key] == body
            self.requests[key] = body
            result = dict(
                state="held",
                queue_status="queued",
                project_id="a" * 32,
                shot_id=params.get("shot_id", uuid.uuid5(key, "shot").hex),
                count=params["count"],
                intake_id=key.hex,
                replayed=False,
                job_ids=[uuid.uuid5(key, str(i)).hex for i in range(params["count"])],
            )
            if self.fail == "bad_count":
                result["job_ids"] = []
            if self.fail == "legacy":
                result.pop("job_ids")
                result.pop("queue_status")
            if self.fail == "video_timeout":
                raise TimeoutError
            return Reply(202, result)
        key_seen = key in self.voices
        if key_seen:
            assert body == self.voices[key]
        self.voices[key] = body
        if self.fail == "full":
            return Reply(429, dict(detail="busy"))
        if self.fail == "timeout":
            raise TimeoutError
        return Reply(
            202,
            dict(
                narration_id=key.hex,
                queue_status="queued",
                replayed=key_seen,
                project_id="b" * 32 if self.fail == "wrong_project" else "a" * 32,
                speech_job_ids=[uuid.uuid5(key, "speech").hex],
            ),
        )


def plan(mode="native"):
    return dict(
        speech=dict(
            mode=mode,
            voice_id="host-vi",
            voice_version=1,
            language="vi",
            allow_fallback=False,
            allow_reference=True,
        ),
        lines=[dict(id="L1", text="Xin chào."), dict(id="L2", text="Tiện quá ha!")],
        shot_speech=[
            dict(shot="B01", line_ids=["L1"]),
            dict(shot="B02", line_ids=["L2"]),
        ],
    )


class SpeechTests(unittest.TestCase):
    invoke = test_h3.H3Test.invoke

    def setUp(self):
        test_h3.H3Test.setUp(self)
        self.server = VoiceStudio()
        mock = patch("h3_client.HTTPConnection", return_value=self.server)
        mock.start()
        self.addCleanup(mock.stop)
        self.rows = [self.row, dict(self.row, id="B02")]
        self.file.write_text(json.dumps(self.rows))
        self.speech = Path("speech.json")

    def execute(self, data, *options, submit=True):
        self.speech.write_text(json.dumps(data))
        args = ["--speech", "speech.json", *options]
        if submit:
            if "--narration-only" not in options:
                if "--generation" not in options:
                    args.extend(["--generation", "standard"])
                if "--retake" not in options:
                    args.extend(["--shots", "all"])
            args.append("--submit")
        self.invoke(*args)

    def state(self):
        return json.loads(h3.STATE.read_text())

    def test_role_list_and_no_private_data(self):
        self.invoke("--voices")
        self.assertIn("host-vi", self.output.getvalue())
        self.assertNotIn("never export", self.output.getvalue())

    def test_review_before_images_matches_selected_request(self):
        data = plan()
        self.rows[0]["image"] = "unselected.png"
        self.rows[1].update(image="later.png", prompt=(
            "黑色口罩始终遮住口鼻，单手握住两根黄黑手柄。\n"
            "0–3 秒，剪子移到胸前，锁扣位于柄根。\n3–5 秒，手腕轻转，剪刃保持闭合。"
        ))
        self.file.write_text(json.dumps(self.rows))
        self.execute(data, "--preview-prompts", submit=False)
        reviewed = Path("prompt-review/B02.txt").read_text()
        self.assertTrue(Path("prompt-review/B01.txt").is_file())
        self.assertIn(self.rows[1]["prompt"], reviewed)
        self.assertNotIn("嘴部清晰可见", reviewed)
        self.assertEqual(reviewed.count(data["lines"][1]["text"]), 1)
        self.assertFalse(self.server.calls)

        Path("杯子.png").rename("later.png")
        args = ("--speech", "speech.json", "--shots", "B02", "--generation", "quick", "--submit")
        self.file.write_text(json.dumps([self.rows[0], dict(self.rows[1], prompt="展示剪子")]))
        with self.assertRaisesRegex(h3.Error, "选镜稿"):
            self.invoke(*args)
        self.assertFalse(self.server.calls)
        self.file.write_text(json.dumps(self.rows))
        self.invoke(*args)
        self.assertEqual(len(self.server.requests), 1)
        sent = json.loads(next(iter(self.server.requests.values())))
        self.assertEqual(sent["prompt"], reviewed)
        self.assertEqual((sent["resolution"], sent["sampling_mode"]), (320, "flash4"))
        self.assertEqual(self.server.calls[-1][1], "/api/v1/video-intakes")

    def test_legacy_language_label_resumes_only_unchanged_shots(self):
        data = plan()
        with patch.dict(h3.speech_plan.LANGUAGE_NAMES, vi="越南语（Vietnamese）"):
            self.execute(data, "--preview-prompts", submit=False)
            self.execute(data, "--hold")
        old_calls = len(self.server.calls)
        self.execute(data, "--hold")
        self.assertEqual(len(self.server.calls), old_calls)
        data["lines"][0]["text"] = "Đây là chiếc cốc."
        with self.assertRaisesRegex(h3.Error, "选镜稿"):
            self.execute(data, "--hold")
        self.assertEqual(len(self.server.calls), old_calls)

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell.exe"), "needs PowerShell")
    def test_windows_requires_generation_before_connecting(self):
        skill = Path(h3.__file__).resolve().parents[1]
        shutil.copy(skill / "references/example-jobs.json", self.file)
        Path("end.jpg").rename("product.jpg")
        cmd = [shutil.which("pwsh") or shutil.which("powershell.exe"), "-NoProfile",
               "-File", str(skill / "scripts/h3-win.ps1")]
        env = dict(os.environ, LOCALAPPDATA=str(Path.cwd()))
        blocked = subprocess.run(
            [*cmd, "Submit", "-Shots", "S01", "-Project", "test"],
            env=env, capture_output=True,
        )
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn(b"-Generation", blocked.stderr)
        self.assertFalse(h3.ROOT.exists())
        for tier, expected in (("quick", b"320P flash4 x1"), ("standard", b"768P flash8 x1")):
            checked = subprocess.run(
                [*cmd, "Check", "-Generation", tier, "-Shots", "S01"],
                env=env, capture_output=True, check=True,
            )
            self.assertIn(expected, checked.stdout)
            self.assertNotIn(b"S02", checked.stdout)

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell.exe"), "needs PowerShell")
    def test_chinese_previews_match_windows_for_both_shots(self):
        skill = Path(h3.__file__).resolve().parents[1]
        demo = skill / "references/pillow"
        rows = json.loads((demo / "jobs.json").read_text())
        rows[0]["prompt"] = rows[0]["prompt"].replace("嘴部清楚", "口罩遮住口鼻")
        self.file.write_text(json.dumps(rows))
        data = json.loads((demo / "speech.json").read_text())
        data["speech"]["voice_id"] = "offline"
        shutil.copy(demo / "recipe.json", "recipe.json")
        self.execute(data, "--preview-prompts", submit=False)
        Path("prompt-review").rename("python-preview")
        subprocess.run(
            [shutil.which("pwsh") or shutil.which("powershell.exe"), "-NoProfile",
             "-File", str(skill / "scripts/h3-win.ps1"), "Preview", "-Speech"],
            env=dict(os.environ, LOCALAPPDATA=str(Path.cwd())),
            capture_output=True, check=True,
        )
        for row, line in zip(rows, data["lines"]):
            name = row["id"] + ".txt"
            prompt = (Path("prompt-review") / name).read_text(encoding="utf-8-sig")
            self.assertEqual(prompt, (Path("python-preview") / name).read_text())
            self.assertIn(row["prompt"], prompt)
            self.assertIn("仅用越南语说出", prompt)
            self.assertEqual(prompt.count(line["text"]), 1)
        self.assertFalse(self.server.calls)

    def test_held_two_native_and_retake(self):
        data = plan()
        self.execute(data, "--hold", submit=False)
        self.assertEqual(self.server.calls, [])
        self.execute(data, "--hold")
        self.assertEqual(len(self.server.requests), 2)
        self.assertEqual(len(self.server.voices), 0)
        for i, raw in enumerate(self.server.requests.values()):
            body = json.loads(raw)
            self.assertEqual(
                body["voice_binding"], dict(voice_id="host-vi", voice_version=1)
            )
            self.assertTrue(body["audio"])
            self.assertEqual(body["mode"], "reference")
            self.assertEqual(body["reference_audio_policy"], "use")
            self.assertIn("仅用越南语说出", body["prompt"])
            self.assertNotIn("Vietnamese", body["prompt"])
            self.assertEqual(body["sampling_mode"], "flash8")
            self.assertEqual(len(body["reference_ids"]), 1)
            self.assertEqual(body["prompt"].count(data["lines"][i]["text"]), 1)
            self.assertNotIn(data["lines"][1 - i]["text"], body["prompt"])
            self.assertIn("<Audio 1>", body["prompt"])
            self.assertIn("<Picture 1>", body["prompt"])
            self.assertIn("禁止背景音乐", body["prompt"])
        old = self.state()["shots"]
        self.assertEqual(old["B01"]["queue_status"], "queued")
        self.assertIn(old["B01"]["job_ids"][0], Path("handoff.md").read_text())
        n = len(self.server.calls)
        self.invoke("--receipt")
        self.execute(data)
        self.assertEqual(n, len(self.server.calls))
        self.assertEqual(json.loads(Path("usage.json").read_text())["voice_reuse"], 1)
        self.execute(data, "--retake", "B01,B02")
        self.assertEqual(len(self.server.requests), 4)
        self.assertEqual(self.server.uploads, 1)
        for k, rec in self.state()["shots"].items():
            self.assertEqual(rec["body"]["shot_id"], old[k]["shot_id"])
            self.assertNotIn("shot_name", rec["body"])
            self.assertEqual(rec["history"][0]["job_ids"], old[k]["job_ids"])

    def test_legacy_intakes(self):
        self.server.fail = "legacy"
        self.execute(plan(), "--hold")
        self.assertIn("执行状态未知", Path("handoff.md").read_text())
        self.assertEqual(self.state()["shots"]["B01"]["job_ids"], [])

    def test_bad_held_ids_are_not_confirmed(self):
        self.server.fail = "bad_count"
        with self.assertRaises(h3.Error):
            self.execute(plan(), "--hold")
        self.assertNotIn("shot_id", self.state()["shots"]["B01"])
        self.server.fail = None
        self.execute(plan())
        self.assertEqual(len(self.server.requests), 2)

    def test_mixed_partial_full_and_resume(self):
        data = plan()
        data["shot_speech"][1].update(mode="narration", target_ms=4600)
        self.server.fail = "full"
        with self.assertRaisesRegex(h3.Error, "429"):
            self.execute(data)
        self.assertIn("配音已确认 0/1", Path("handoff.md").read_text())
        self.assertIn("未受理 HTTP 429", Path("handoff.md").read_text())
        self.assertEqual(len(self.server.requests), 2)
        self.assertFalse(self.state()["shots"]["B02"]["body"]["audio"])
        self.server.fail = None
        self.execute(data)
        self.assertEqual(len(self.server.voices), 1)
        rec = next(iter(self.state()["narrations"].values()))
        self.assertEqual(rec["body"]["target_ms"], 4600)
        self.assertEqual(
            rec["body"]["shot_ids"], [self.state()["shots"]["B02"]["shot_id"]]
        )
        self.assertEqual(rec["body"]["text"], "Tiện quá ha!")
        self.assertEqual(len(self.server.requests), 2)
        data["lines"][1]["text"] = "Xin chào bạn!"
        self.execute(data)
        self.assertEqual(len(self.server.requests), 2)
        self.assertEqual(len(self.server.voices), 2)

    def test_voice_only_cross_shot_and_lost_receipt(self):
        self.invoke("--shots", "all", "--generation", "standard", "--submit")
        data = plan("narration")
        data["shot_speech"][1]["line_ids"] = ["L1", "L2"]
        self.server.fail = "timeout"
        with self.assertRaisesRegex(h3.Error, "配音"):
            self.execute(data, "--narration-only")
        self.assertIn("待确认", Path("handoff.md").read_text())
        changed = plan("narration")
        changed["lines"][0]["text"] = "Đổi lời."
        with self.assertRaisesRegex(h3.Error, "回执待确认"):
            self.execute(changed, "--narration-only")
        Path("杯子.png").unlink()
        self.server.roles = []
        self.server.fail = None
        self.execute(data, "--narration-only")
        rec = next(iter(self.state()["narrations"].values()))
        self.assertTrue(rec["replayed"])
        self.assertEqual(rec["body"]["text"], "Xin chào. Tiện quá ha!")
        self.assertEqual(rec["body"]["target_ms"], 10000)
        self.assertEqual(len(rec["body"]["shot_ids"]), 2)
        calls = len(self.server.calls)
        self.execute(data, "--narration-only")
        self.assertEqual(calls, len(self.server.calls))
        self.assertEqual(len(self.server.voices), 1)
        self.assertEqual(len(self.server.requests), 2)
        self.assertEqual(json.loads(Path("usage.json").read_text())["candidates"], 0)

    def test_narration_only_requires_receipt(self):
        with self.assertRaises(h3.Error):
            self.execute(plan("narration"), "--narration-only")
        self.assertFalse(self.server.calls)

    def test_wrong_project_voice_response(self):
        self.server.fail = "wrong_project"
        with self.assertRaises(h3.Error):
            self.execute(plan("narration"))
        self.assertNotIn(
            "narration_id", next(iter(self.state()["narrations"].values()))
        )

    def test_missing_features_roles_and_invalid_plans(self):
        data = plan()
        for change in [
            dict(allow_reference=False),
            dict(mode="sync"),
            dict(allow_fallback=True),
            dict(voice_version=True),
            dict(language=""),
            dict(voice_id=""),
        ]:
            with self.subTest(change=change), self.assertRaises(h3.Error):
                self.execute(dict(data, speech=dict(data["speech"], **change)))
        for change in [
            dict(line_ids=["L1"]),
            dict(line_ids=[]),
            dict(voice_version=2),
            dict(shot="B01"),
        ]:
            bad = plan()
            bad["shot_speech"][1].update(**change)
            with self.subTest(change=change), self.assertRaises(h3.Error):
                self.execute(bad)
        self.file.write_text(
            json.dumps([self.row, dict(self.rows[1], last_image="end.jpg")])
        )
        with self.assertRaisesRegex(h3.Error, "首尾帧"):
            self.execute(data)
        self.assertFalse(self.server.calls)
        self.file.write_text(json.dumps(self.rows))
        self.server.features["native_voice_binding"] = False
        with self.assertRaisesRegex(h3.Error, "native_voice_binding"):
            self.execute(data)
        self.server.features["native_voice_binding"] = True
        self.server.roles[0]["native"] = False
        with self.assertRaisesRegex(h3.Error, "host-vi"):
            self.execute(data)
        self.assertEqual(self.server.uploads, 0)
        self.assertFalse(h3.STATE.exists())

    def test_segment_revision_keeps_reviewed_images(self):
        from plan import fingerprint

        data = plan("narration")
        data["shot_speech"][1]["segment"] = "part2"
        p = dict(data, round="", shots=[])
        for j in self.rows:
            item = dict(job=j, origin="product")
            item["approved"] = fingerprint(p, item)
            p["shots"].append(item)
        Path("plan.json").write_text(json.dumps(p))
        self.invoke("--shots", "all", "--generation", "standard", "--submit")
        self.assertEqual(len(self.server.voices), 2)
        p["lines"][0]["text"] = "Chào bạn."
        Path("plan.json").write_text(json.dumps(p))
        self.invoke("--shots", "all", "--generation", "standard", "--submit")
        self.assertEqual(len(self.server.voices), 3)
        self.assertEqual(len(self.server.requests), 2)
        self.assertEqual(self.server.calls[-1][1], "/api/v1/narrations")

    def test_history_readonly(self):
        self.invoke("--shots", "all", "--generation", "standard", "--submit")
        state = self.state()
        shot = state["shots"]["B01"]
        body = dict(
            shot["body"], shot_id=shot["shot_id"], audio=True, reference_ids=["a" * 32]
        )
        old = dict(
            project_id=state["project_id"],
            audio_id="a" * 32,
            requests={
                "B01": dict(
                    body=body,
                    key=str(uuid.uuid4()),
                    receipt=dict(
                        shot_id=shot["shot_id"],
                        project_id=state["project_id"],
                        state="held",
                        count=1,
                        intake_id="b" * 32,
                    ),
                )
            },
        )
        Path("vi").mkdir()
        path = Path("vi/receipt.json")
        path.write_text(json.dumps(old))
        calls = len(self.server.calls)
        self.invoke("--receipt")
        self.assertIn("待核对地址", self.output.getvalue())
        self.assertEqual(json.loads(path.read_text()), old)
        old["project_id"] = "9" * 32
        path.write_text(json.dumps(old))
        self.invoke("--receipt")
        self.assertIn("冲突", self.output.getvalue())
        self.assertEqual(calls, len(self.server.calls))


if __name__ == "__main__":
    unittest.main()


class PerLineTests(unittest.TestCase):
    def test_duration_reject_and_resume(self):
        from unittest.mock import Mock
        import speech_plan as sp

        client = Mock()
        ident = uuid.uuid4().hex
        params = dict(
            duration=5,
            voice_binding=dict(voice_id="a", voice_version=1),
            shot_meta=dict(dialogue="Xin chào", language="vi", line_ids=["L1"]),
        )
        for status, seconds in [("revise", 3.3), ("completed", 4)]:
            client.submit.return_value = dict(
                job_id=ident, status=status, seconds=seconds
            )
            item = dict(params, _per_line=True)

            def run():
                sp.prepare_lines(
                    client,
                    dict(project_key="p", shots={}),
                    [("S01", item, [], None)],
                    dict(dialogue=True),
                )

            if status == "revise":
                with self.assertRaises(sp.Error):
                    run()
            else:
                run()
                self.assertEqual(item["voice_binding"]["line_job_id"], ident)
