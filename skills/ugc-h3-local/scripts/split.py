"""Extract local storyboard references. No network calls or audio extraction."""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def probe(source):
    data = subprocess.check_output([
        'ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-of', 'json',
        '-select_streams', 'V:0', '-show_entries', 'stream=duration:format=duration', str(source)])
    info = json.loads(data)
    if not info.get('streams'):
        raise ValueError('找不到视频轨')
    duration = float(info['streams'][0].get('duration') or info['format']['duration'])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError('无法确定视频时长')
    return duration


def video(source, seek=None):
    cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-threads', '2',
           '-protocol_whitelist', 'file']
    if seek is not None:
        cmd += ['-ss', str(seek)]
    return [*cmd, '-i', str(source), '-map', '0:V:0', '-an', '-sn']


def detect(source, threshold):
    filters = (f'setpts=PTS-STARTPTS,scale=256:-2,scdet=t={threshold},'
               'metadata=mode=print:key=lavfi.scd.time:file=-')
    output = subprocess.check_output([*video(source), '-vf', filters, '-f', 'null', '-'], text=True)
    return [float(t) for t in re.findall(r'lavfi.scd.time=([0-9.]+)', output)]


def segments(duration, cuts, manual=False):
    bounds = [0.0]
    for t in cuts:
        if not bounds[-1] < t < duration:
            raise ValueError('切点应为递增秒数，位于视频起止之间')
        if manual or min(t - bounds[-1], duration - t) >= 0.35:
            bounds.append(t)
    bounds.append(duration)
    result = []
    for start, end in zip(bounds, bounds[1:]):
        # Evenly split long takes to stay within the studio's 10-second limit.
        count = math.ceil((end - start) / 10)
        if len(result) + count > 50:
            raise ValueError('超过每个工坊项目 50 个镜头的限制，请分段处理')
        step = (end - start) / count
        for i in range(count):
            result.append((start + step * i, start + step * (i + 1)))
    return result


def extract(source, spans):
    rows, notes, files = [], [], []
    if Path('jobs.json').exists() or Path('.ugc-h3/lan-v1.json').exists():
        raise ValueError('当前目录已有清单或回执，请换新的制作目录')
    with tempfile.TemporaryDirectory(dir='.') as temp:
        root = Path(temp)
        for index, (start, end) in enumerate(spans, 1):
            name = f'S{index:02d}'
            paths = []
            span = end - start
            for part, fraction in [('a', .10), ('b', .50), ('c', .85)]:
                path = Path('frames') / f'{name}_{part}.png'
                (root / path.parent).mkdir(exist_ok=True)
                pos = start + fraction * span
                subprocess.run([*video(source, pos), '-frames:v', '1', '-threads', '2',
                                str(root / path)], check=True)
                if not (root / path).is_file():
                    raise ValueError(f'{name} 的 {pos:.3f} 秒处无法取帧，请核对切点')
                files.append(path)
                paths.append(str(path))
            prompt = Path('prompts') / (name + '.txt')
            (root / prompt.parent).mkdir(exist_ok=True)
            (root / prompt).touch()
            files.append(prompt)
            rows.append(dict(id=name, image=paths[0], duration=min(10, max(1, int(span + 0.5))),
                             prompt_file=str(prompt)))
            notes.append(dict(id=name, start=round(start, 4), end=round(end, 4), frames=paths))
        for name, data in [('shots.json', notes), ('jobs.json', rows)]:
            path = Path(name)
            (root / path).write_text(json.dumps(data, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
            files.append(path)
        if any(p.exists() or p.is_symlink() or p.parent.is_symlink() for p in files):
            raise ValueError('存在重名文件或链接，请换新的制作目录')
        for path in files:
            path.parent.mkdir(exist_ok=True)
            os.link(root / path, path)
    print(f'已拆成 {len(rows)} 个镜头。查看 shots.json 的时间和三帧对照，填写 prompts/ 后校验 jobs.json。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--threshold', type=float, default=8, help='FFmpeg scdet 阈值 0–100')
    group.add_argument('--cuts', help='指定切点秒数，逗号分隔，none 表示不检测硬切')
    args = parser.parse_args()
    if not 0 < args.threshold <= 100:
        parser.error('阈值需大于 0，最大 100')
    source = args.source.resolve(strict=True)
    duration = probe(source)
    if args.cuts is not None:
        cuts = [] if args.cuts == 'none' else [float(t) for t in args.cuts.split(',')]
    else:
        cuts = detect(source, args.threshold)
    extract(source, segments(duration, cuts, args.cuts is not None))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f'分镜失败：{exc}')
