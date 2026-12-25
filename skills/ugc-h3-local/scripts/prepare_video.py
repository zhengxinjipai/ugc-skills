"""CPU-only storyboard preparation with offline ASR and reusable analysis."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

import split
from h3_client import lock, save_json
from PIL import Image, ImageDraw
from plan import init_brief, read, sha


def runtime():
    if "UGC_ASR_RUNTIME" in os.environ:
        return os.environ["UGC_ASR_RUNTIME"]
    cfg = Path.home() / ".config/ugc-h3-local/asr-runtime"
    if cfg.is_file() and not cfg.is_symlink() and not cfg.stat().st_mode & 0o077:
        return cfg.read_text().strip()
    return None


def transcript(src, a, d):
    if a.subtitles:
        return dict(
            status="subtitles", text=a.subtitles.read_text(encoding="utf-8-sig")
        )
    audio = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(src),
        ]
    )
    if not audio.strip():
        return dict(status="silent")
    root = runtime()
    if not root:
        return dict(status="needs_transcription")
    root = Path(root).resolve()
    with tempfile.TemporaryDirectory() as temp:
        t = Path(temp)
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-i",
                str(src),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                str(t / "in.wav"),
            ],
            check=True,
        )
        save_json(
            t / "request",
            dict(
                operation="transcribe",
                input=str(t / "in.wav"),
                device="cpu",
                language=a.language,
            ),
        )
        with (d / "asr.log").open("w") as log:
            subprocess.run(
                [
                    str(root / ".venv/bin/python"),
                    str(root / "runner.py"),
                    str(t / "request"),
                    str(t / "result"),
                ],
                stdout=log,
                stderr=log,
                check=True,
            )
        data = read(t / "result")
        lines = [
            dict(
                id=f"L{i:03}",
                start_ms=round(l["start"] * 1000),
                end_ms=round(l["end"] * 1000),
                text=l["text"],
            )
            for i, l in enumerate(data["segments"], 1)
        ]
        return dict(
            status="ok" if lines else "empty",
            segments=lines,
            language=data.get("language"),
        )


def prepare(a):
    src = a.source.resolve(strict=True)
    d = Path("analysis")
    d.mkdir(exist_ok=True)
    key = [sha(src), a.cuts]
    if (d / "summary.json").exists():
        if a.replace_product and not read("plan.json")["replace_product"]:
            raise ValueError("请先将计划 replace_product 改为 true，并重新审核")
        if read(d / "summary.json")["source"] != key:
            raise ValueError("输入已变化，请新建制作目录")
    else:
        if any(
            Path(f).exists()
            for f in ("jobs.json", "plan.json", ".ugc-h3/lan-v1.json", "shots.json")
        ):
            raise ValueError("请使用新制作目录")
        cuts = (
            split.detect(src, 8)
            if a.cuts is None
            else []
            if a.cuts == "none"
            else list(map(float, a.cuts.split(",")))
        )
        split.extract(src, split.segments(split.probe(src), cuts, a.cuts is not None))
        rows = read("jobs.json")
        notes = read("shots.json")
        items = []
        for j, s in zip(rows, notes):
            j["shot_meta"] = dict(
                client_shot_id=j["id"],
                source_start_ms=round(s["start"] * 1000),
                source_end_ms=round(s["end"] * 1000),
            )
            items.append(dict(job=j, origin="original", masters=[]))
        Path(".ugc-h3/managed").touch()
        save_json(
            Path("plan.json"),
            dict(
                round="",
                preset=a.preset,
                replace_product=a.replace_product,
                original_hashes=[sha(f) for s in notes for f in s["frames"]],
                shots=items,
            ),
        )
        Path("jobs.json").unlink()
        save_json(d / "summary.json", dict(source=key, shots=len(rows)))
    notes = read("shots.json")
    for n in range(0, len(notes), 6):
        dest = d / f"contact-{n // 6 + 1}.jpg"
        if dest.exists():
            continue
        page = Image.new("RGB", (960, 310 * min(6, len(notes) - n)), "#182731")
        for i, s in enumerate(notes[n : n + 6]):
            ImageDraw.Draw(page).text(
                (10, i * 310 + 2),
                f"{s['id']}   {s['start']} - {s['end']} s",
                fill="white",
            )
            for k, f in enumerate(s["frames"]):
                with Image.open(f) as im:
                    im.thumbnail((316, 284))
                    page.paste(im, (k * 320 + (320 - im.width) // 2, i * 310 + 22))
        page.save(dest, quality=90)
    out = d / "transcript.json"
    asr_key = [
        key[0],
        a.language,
        sha(a.subtitles) if a.subtitles else None,
        runtime(),
    ]
    if not out.exists() or read(out).get("key") != asr_key:
        save_json(out, dict(transcript(src, a, d), key=asr_key))
    segments = read(out).get("segments", [])
    save_json(
        d / "lines.json",
        {
            s["id"]: [
                l["id"]
                for l in segments
                if l["start_ms"] < round(1000 * s["end"])
                and l["end_ms"] > round(1000 * s["start"])
            ]
            for s in notes
        },
    )
    # Preserve the original transcript separately. Target copy belongs only in the speech plan.
    save_json(
        d / "source-lines.json",
        [
            {k: segment[k] for k in ("id", "start_ms", "end_ms", "text")}
            for segment in segments
        ],
    )
    init_brief()
    print(
        "镜头", len(notes), "台词", read(out)["status"],
        "见 analysis/ 与 plan.json。跨镜拍摄记录见 brief.md。",
    )


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("source", type=Path)
    a.add_argument("--cuts")
    a.add_argument("--subtitles", type=Path)
    a.add_argument("--language", default="auto")
    a.add_argument(
        "--preset", choices=["balanced", "economy", "quality"], default="balanced"
    )
    a.add_argument("--replace-product", action="store_true")
    with lock(Path(".ugc-h3")):
        prepare(a.parse_args())
