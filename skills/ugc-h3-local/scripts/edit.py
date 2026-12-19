"""从项目目录运行。先生成镜头审片图，再按清单顺序导出竖屏 MP4。"""
import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

FPS = 24


def local(value, *, output=False):
    if not isinstance(value, str) or not value:
        raise ValueError(f"文件路径无效 {value!r}")
    p = Path(value)
    if p.is_symlink() or not p.resolve().is_relative_to(Path.cwd()):
        raise ValueError(f"路径必须位于项目目录中且不可为符号链接 {p}")
    if not output and not p.is_file():
        raise ValueError(f"找不到素材 {p}")
    return p.resolve()


def probe(path):
    data = subprocess.check_output([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-of", "json",
        "-show_entries", "stream=codec_type,duration:format=duration", str(path)])
    info = json.loads(data)
    return {s["codec_type"]: float(s.get("duration") or info["format"].get("duration", 0))
            for s in reversed(info["streams"])}


def check_subtitles(path, duration):
    # MP4 muxing with -t alone can still retain the end time of an overlong cue.
    data = subprocess.check_output([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-f", "srt",
        "-show_entries", "packet=pts_time,duration_time", "-of", "json", str(path)])
    cues = json.loads(data).get("packets", [])
    if not cues:
        raise ValueError("请提供有效的 SRT 字幕")
    times = []
    for cue in cues:
        start, length = float(cue.get("pts_time", -1)), float(cue.get("duration_time", 0))
        if start < 0 or length <= 0 or start + length > duration + 0.001:
            raise ValueError(f"请检查字幕时间，成片共 {duration:.3f} 秒")
        times.append((start, start + length))
    return times


def caption_track(srt, times, width, directory, font_path):
    """Render one reusable transparent strip per cue, not a full frame per video frame."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        raise ValueError("烧录需要 Pillow，可用 uv run --with pillow python 运行本脚本") from None
    size = max(9, round(width * 0.054))
    index = 0
    if not font_path:
        if shutil.which("fc-match"):
            font_path, number = subprocess.check_output(
                ["fc-match", "-f", "%{file}\\n%{index}", "PingFang SC:style=Semibold:lang=zh-cn"],
                text=True).splitlines()
            index = int(number)
        else:
            font_path = "/System/Library/Fonts/STHeiti Medium.ttc"
    font = ImageFont.truetype(font_path, size, index=index)
    blocks = re.split(r"\n[ \t]*\n+", srt.read_text(encoding="utf-8-sig").strip())
    if len(blocks) != len(times):
        raise ValueError("请使用空行分隔的标准 SRT 字幕")
    directory = Path(directory)
    blank = Image.new("RGBA", (width, 5 * size))
    blank.save(directory / "blank.png")
    playlist = []
    cursor = 0
    for i, block in enumerate(blocks):
        start, end = (round(t * FPS) for t in times[i])
        if start < cursor or end <= start:
            raise ValueError(f"第 {i + 1} 条字幕有重叠或短于一帧")
        if start > cursor:
            playlist.append(("blank", start - cursor))
        cursor = end
        caption = re.sub(r"<[^>]+>", "", block.split("-->", 1)[-1].partition("\n")[2]).strip()
        lines = []
        for text in caption.splitlines():
            line = ""
            for token in re.findall(r"[A-Za-z0-9']+|.", text):
                if font.getlength(line + token) > width * 0.84:
                    lines.append(line.rstrip())
                    line = ""
                line = (line + token).lstrip()
            lines.append(line.rstrip())
        if not caption or len(lines) > 3 or any(font.getlength(x) > width * 0.84 for x in lines):
            raise ValueError(f"请将第 {i + 1} 条字幕分成每条不超过三行的短句")
        strip = blank.copy()
        draw = ImageDraw.Draw(strip)
        draw.multiline_text((width / 2, strip.height / 2), "\n".join(lines), font=font,
                            anchor="mm", align="center", fill="white", spacing=size // 3,
                            stroke_fill="black", stroke_width=max(1, size // 14))
        strip.save(directory / f"{i}.png")
        playlist.append((i, end - start))
    playlist.append(("blank", 1))
    track = directory / "captions.ffconcat"
    track.write_text("".join(f"file {name}.png\noption framerate {FPS}\nduration {frames / FPS:.8f}\n"
                             for name, frames in playlist))
    return track


def shots(jobs):
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("清单应为非空 JSON 数组")
    seen = set()
    for job in jobs:
        name = job.get("id") if isinstance(job, dict) else None
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name) or name.lower() in seen:
            raise ValueError(f"无效或重复镜头 ID {name!r}")
        seen.add(name.lower())
        path = local(job.get("clip", f"clips/{name}.mp4"))
        streams = probe(path)
        total = streams.get("video", 0)
        start = job.get("trim_start", 0)
        if type(start) not in (int, float) or not 0 <= start < total:
            raise ValueError(f"{name} 裁剪起点无效，可用视频时长 {total:.3f} 秒")
        length = job.get("trim_duration", total - start)
        if type(length) not in (int, float) or not 1 / FPS <= length <= total - start + 1 / FPS:
            raise ValueError(f"{name} 裁剪范围无效，可用视频时长 {total:.3f} 秒")
        yield (name, path, local(job["image"]) if job.get("image") else None,
               start, round(length * FPS), "audio" in streams)


def render(args, dest, force):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        tmp = Path(temp) / dest.name
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-filter_complex_threads", "3",
                        *args, str(tmp)], check=True)
        if not tmp.is_file() or not tmp.stat().st_size:
            raise ValueError(f"未生成有效文件 {dest}")
        if force:
            tmp.replace(dest)
        else:
            os.link(tmp, dest)  # Atomic publication without replacing a concurrent edit.


def fit(w, h):
    return (f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p")


def source(path):
    return ["-protocol_whitelist", "file", "-threads", "2", "-i", str(path)]


def sheet(shot, force):
    name, path, image, start, frames, _ = shot
    dest = local(f"review/{name}_sheet.jpg", output=True)
    if dest.exists() and not force:
        print(f"保留已有审片图 {dest}，素材或剪点变化请用 --force 更新")
        return
    args = ["-ss", str(start), "-t", str(frames / FPS), *source(path)]
    cell = fit(270, 480)
    graph = (f"[0:v]tpad=stop_mode=clone:stop_duration=1,fps={5 * FPS}/{frames},"
             f"{cell},tile=5x1")
    if image:
        args += source(image)
        graph += f"[row];[1:v]{cell}[ref];[ref][row]hstack"
    render([*args, "-filter_complex", graph, "-frames:v", "1", "-q:v", "2", "-an"], dest, force)
    print(dest)


def export(items, voice, srt, width, dest, force, burn, font):
    audio = not voice and any(item[-1] for item in items)
    duration = sum(item[4] for item in items) / FPS
    args, graph, pads = [], [], []
    fmt = "aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo,apad"
    for i, (_, path, _, start, frames, has_audio) in enumerate(items):
        args += ["-ss", str(start), "-t", str(frames / FPS), *source(path)]
        graph.append(f"[{i}:v]fps={FPS},{fit(width, width * 16 // 9)},tpad=stop_mode=clone:stop_duration=1,"
                     f"trim=end_frame={frames},setpts=PTS-STARTPTS[v{i}]")
        pads.append(f"[v{i}]")
        if audio:
            stream = f"[{i}:a]{fmt}" if has_audio else "anullsrc=r=48000:cl=stereo"
            graph.append(f"{stream},atrim=end_sample={frames * 48000 // FPS},asetpts=PTS-STARTPTS[a{i}]")
            pads.append(f"[a{i}]")
    n = len(items)
    graph.append(f"{''.join(pads)}concat=n={n}:v=1:a={int(audio)}[video]" + ("[audio]" if audio else ""))
    maps = ["-map", "[video]"]
    if voice:
        seconds = probe(voice).get("audio", 0)
        if not 0 < seconds <= duration + 1 / FPS:
            raise ValueError(f"请检查旁白时长，成片共 {duration:.3f} 秒")
        args += source(voice)
        graph.append(f"[{n}:a]{fmt},atrim=duration={duration},asetpts=PTS-STARTPTS[audio]")
        n += 1
    if voice or audio:
        maps += ["-map", "[audio]", "-c:a", "aac", "-b:a", "160k"]
    with tempfile.TemporaryDirectory() as tmp:
        if srt:
            times = check_subtitles(srt, duration)
            if burn:
                track = caption_track(srt, times, width, tmp, font)
                args += ["-f", "concat", "-safe", "0", *source(track)]
                graph.append(f"[video][{n}:v]overlay=(W-w)/2:H*0.76-h/2[captioned]")
                maps[1] = "[captioned]"
            else:
                args += ["-f", "srt", *source(srt)]
                maps += ["-map", f"{n}:s:0", "-c:s", "mov_text", "-disposition:s:0", "default"]
        render([*args, "-filter_complex", ";".join(graph), *maps, "-c:v", "libx264", "-threads", "4",
                "-preset", "fast", "-crf", "18", "-movflags", "+faststart", "-t", str(duration)], dest, force)
    print(f"{dest}  {duration:.3f} 秒")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("jobs", help="镜头 JSON 清单")
    p.add_argument("--voice", help="用旁白音频替换全部原声")
    p.add_argument("--srt", help="嵌入可切换的 UTF-8 SRT 软字幕")
    p.add_argument("--burn-srt", action="store_true", help="用 Pillow 将 --srt 字幕烧录至画面")
    p.add_argument("--font", help="烧录字幕用的字体文件，可选")
    p.add_argument("--width", type=int, default=1080, help="成片宽度，18 的倍数")
    p.add_argument("--output", default="final/ugc.mp4")
    p.add_argument("--review-only", action="store_true", help="仅生成审片图")
    p.add_argument("--force", action="store_true", help="覆盖已有审片图及指定成片")
    a = p.parse_args()
    if (a.burn_srt and not a.srt) or (a.font and not a.burn_srt):
        p.error("烧录用 --srt 字幕文件 --burn-srt，可另加 --font 字体文件")
    try:
        manifest = local(a.jobs)
        items = list(shots(json.loads(manifest.read_text(encoding="utf-8-sig"))))
        voice = local(a.voice) if a.voice else None
        srt = local(a.srt) if a.srt else None
        dest = local(a.output, output=True)
        sources = ({manifest, voice, srt} | {x for shot in items for x in shot[1:3]}) - {None}
        if dest.suffix.lower() != ".mp4" or not 18 <= a.width <= 4320 or a.width % 18:
            p.error("成片应为 .mp4，宽度需为 18 的倍数且不超过 4320")
        if not a.review_only and dest.exists() and not a.force:
            p.error(f"成片已存在 {dest}，请换文件名或使用 --force")
        outputs = {dest} | {local(f"review/{s[0]}_sheet.jpg", output=True) for s in items}
        if any(out.exists() and out.samefile(src) for out in outputs for src in sources):
            p.error("输出路径与输入素材重名，请更换路径")
        for item in items:
            sheet(item, a.force)
        if not a.review_only:
            export(items, voice, srt, a.width, dest, a.force, a.burn_srt, a.font)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
