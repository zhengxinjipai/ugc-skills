"""UGC shot manifest → dedicated H3 Studio storyboard → local clips."""
import argparse
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import edit
from h3_client import Client, Error, lock, save_json, uid

ROOT = Path('.ugc-h3')
STATE = ROOT / 'video.json'
FIELDS = {'id', 'image', 'last_image', 'references', 'prompt', 'prompt_file', 'duration',
          'resolution', 'sampling_mode', 'seed', 'audio', 'clip', 'trim_start', 'trim_duration'}


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def local_file(value):
    if not isinstance(value, str) or Path(value).is_absolute():
        raise Error('请使用制作目录内的相对路径')
    path = Path(value)
    if not path.resolve().is_relative_to(Path.cwd()) or not path.is_file():
        raise Error(f'文件不存在或在制作目录之外：{path}')
    return path


def shot(row):
    """Resolve all input files before contacting the server."""
    name = row['id']
    for key in ('trim_start', 'trim_duration'):
        val = row.get(key, 0)
        if type(val) not in (int, float) or not 0 <= val < float('inf') or (
                key == 'trim_duration' and key in row and val < 1/24):
            raise Error(f'{name} {key} 无效')
    if set(row) - FIELDS:
        raise Error(f'{name} 未知字段：{sorted(set(row) - FIELDS)}')
    if 'clip' in row:
        if set(row) - {'id', 'clip', 'trim_start', 'trim_duration'}:
            raise Error(f'{name} 实拍片段不可混用生成参数')
        local_file(row['clip'])
        clip = next(edit.shots([row]))
        print(f'{name} 实拍 {clip[4] / edit.FPS:.3f} s，跳过生成')
        return None
    if ('prompt' in row) == ('prompt_file' in row):
        raise Error(f'{name} 请二选一填写 prompt 或 prompt_file')
    text = (local_file(row['prompt_file']).read_text(encoding='utf-8')
            if 'prompt_file' in row else row['prompt'])
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 6000:
        raise Error(f'{name} 提示词应为 1–6000 字符')
    if 'references' in row:
        refs = row['references']
        if ('image' in row or 'last_image' in row or not isinstance(refs, list)
                or not 1 <= len(refs) <= 9):
            raise Error(f'{name} references 单独使用，提供 1–9 张图片')
        mode, samples = 'reference', ('ref_turbo8', 'ref_turbo4', 'native50')
    else:
        if 'image' not in row:
            raise Error(f'{name} 请提供 image、references 或实拍 clip')
        refs = [row['image']]
        if 'last_image' in row:
            refs.append(row['last_image'])
        mode = 'image' if len(refs) == 1 else 'frames'
        samples = ('turbo4', 'turbo6', 'turbo8', 'native30')
    images = []
    for file in refs:
        path = local_file(file)
        if path.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp') or not (
                0 < path.stat().st_size <= 30 * 1024**2):
            raise Error(f'{name} 需要 PNG/JPEG/WebP 图片，每张最大 30 MiB')
        images.append((path, digest(path)))
    if mode == 'reference' and len({h for _, h in images}) != len(images):
        raise Error(f'{name} 参考图片重复')
    params = dict(mode=mode, count=1, ratio='9:16', profile='quality', prompt=text.strip(),
                  duration=row.get('duration', 5), resolution=row.get('resolution', 320),
                  sampling_mode=row.get('sampling_mode', samples[0]), audio=row.get('audio', False))
    if params['sampling_mode'] not in samples or type(params['audio']) is not bool:
        raise Error(f'{name} 采样仅支持 {samples}，audio 必须为布尔值')
    for key, choices in [('duration', range(1, 11)), ('resolution', (320, 480, 720, 1080)),
                         ('seed', range(2**31))]:
        if key in row:
            if type(row[key]) is not int or row[key] not in choices:
                raise Error(f'{name} {key} 超出范围')
            params[key] = row[key]
    if row.get('trim_start', 0) >= params['duration'] or (
            row.get('trim_start', 0) + row.get('trim_duration', 0) > params['duration'] + 1/24):
        raise Error(f'{name} 裁剪超出生成时长')
    signature = json.dumps([params, [h for _, h in images]], sort_keys=True)
    return name, params, images, hashlib.sha256(signature.encode()).hexdigest()


def manifest(path):
    rows = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(rows, list) or not rows:
        raise Error('清单必须是非空 JSON 数组')
    names, jobs = set(), []
    for row in rows:
        name = row.get('id') if isinstance(row, dict) else None
        if not isinstance(name, str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,63}', name):
            raise Error('镜头 ID 请使用英文、数字、下划线或短横线，以字母或数字开头')
        if name.lower() in names:
            raise Error(f'镜头 ID 重复：{name}')
        names.add(name.lower())
        job = shot(row)
        if job:
            jobs.append(job)
    if len(jobs) > 50:
        raise Error('每个工坊项目最多 50 个生成镜头')
    return jobs


def project(client, state):
    if 'project' not in state:
        title = f'UGC · {Path.cwd().name[:48]} · {uuid.uuid4().hex[:8]}'
        created = client.post('/api/projects', {'name': title})
        state.update(project=uid(created['id']), title=title)
        save_json(STATE, state)
    base = '/api/projects/' + uid(state['project'])
    doc = client.get(base)
    if doc['name'] != state['title'] or doc['id'] != state['project']:
        raise Error('工坊项目名称或 ID 已变，停止写入。请检查制作目录和项目。')
    return base, doc


def storyboard(client, base, doc, name):
    shots = doc['workflow']['shots']
    if any(s['name'] == name for s in shots):
        raise Error(f'工坊中有同名镜头 {name}，请核对。')
    action = dict(operation='add', name=name, revision=doc['revision'])
    if len(shots) == 1 and doc['revision'] == 1:
        action.update(operation='rename', shot_id=uid(shots[0]['id']))
    updated = client.post(base + '/workflow', action)
    target = next(s for s in updated['workflow']['shots'] if s['name'] == name)
    return uid(target['id']), updated['revision']


def submit(client, state, job):
    name, params, images, signature = job
    base, doc = project(client, state)
    records = state['shots']
    if name not in records:
        ids = []
        for index, (path, checksum) in enumerate(images):
            if checksum not in state['assets']:
                if digest(path) != checksum:
                    raise Error(f'{path} 已修改，请重新运行')
                asset = client.upload(path, f'UGC-{name}-{index + 1}')
                state['assets'][checksum] = asset
                save_json(STATE, state)
            ids.append(uid(state['assets'][checksum]))
        data = params.copy()
        if data['mode'] == 'reference':
            data['reference_ids'] = ids
        else:
            data['first_asset_id'] = ids[0]
            if len(ids) == 2:
                data['last_asset_id'] = ids[1]
        report = client.post(base + '/preflight', data)
        print(name, report['model'], *report['warnings'], sep='\n', flush=True)
        shot_id, rev = storyboard(client, base, doc, name)
        data.update(shot_id=shot_id, project_revision=rev, submission_id=uuid.uuid4().hex)
        records[name] = {'signature': signature, 'payload': data}
        save_json(STATE, state)
    # Replay exactly the same request after a lost HTTP response. Never silently
    # rebase a conflict against an edited draft or create a second GPU job.
    rec = records[name]
    result = client.post(base + '/jobs', rec['payload'])['jobs']
    if len(result) != 1 or result[0]['project_id'] != state['project']:
        raise Error('工坊返回的任务与提交不符')
    rec['job'] = uid(result[0]['id'])
    save_json(STATE, state)
    print(f"{name} → {rec['job']}", flush=True)


def verify_video(path):
    raw = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                                   '-show_entries', 'stream=width,height,duration', '-of', 'json', str(path)])
    streams = json.loads(raw)['streams']
    if not streams or float(streams[0]['duration']) <= 0:
        raise Error(f'无有效视频：{path}')
    return streams[0]


def collect(client, state, name, deadline, interval):
    rec = state['shots'][name]
    job_id = uid(rec['job'])
    target = Path('clips') / (name + '.mp4')
    last = None
    while True:
        job = client.get('/api/jobs/' + job_id)
        if job['project_id'] != state['project'] or job['id'] != job_id:
            raise Error('返回了其他项目的任务，停止')
        status = job['status']
        progress = (status, job.get('stage'), job.get('progress'))
        if progress != last:
            print(name, *progress, flush=True)
            last = progress
        if status == 'completed':
            url = f"/media/projects/{state['project']}/jobs/{job_id}/result.mp4"
            if url != job['output_url']:
                raise Error('输出地址与任务不符')
            target.parent.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
                video = Path(tmp) / 'clip.mp4'
                client.download(url, video)
                info = verify_video(video)
                rec['sha256'] = digest(video)
                save_json(STATE, state)
                os.link(video, target)
            print(target, info, flush=True)
            return
        if status in ('failed', 'cancelled', 'interrupted', 'paused', 'canceled'):
            raise Error(f"{name} {status}: {job.get('error') or job.get('stage')}。请在工坊检查该任务。")
        if time.monotonic() >= deadline:
            raise Error('等待超时，工坊任务未取消。重跑同一命令继续查询。')
        time.sleep(min(interval, max(0, deadline - time.monotonic())))


def run(client, jobs, args):
    state = (json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists()
             else dict(port=client.port, shots={}, assets={}))
    if state['port'] != client.port:
        raise Error('端口与已保存的项目不同，请使用原端口')
    if Path('clips').is_symlink():
        raise Error('clips 不可为符号链接')
    pending = []
    for item in jobs:
        name, _, _, sig = item
        rec = state['shots'].get(name, {})
        target = Path('clips') / (name + '.mp4')
        if target.is_symlink() or any(k != name and k.lower() == name.lower() for k in state['shots']):
            raise Error(f'{name} 文件名与现有镜头冲突')
        if rec and sig != rec['signature']:
            raise Error(f'{name} 生成参数或素材已改变。请使用新镜头 ID 保留旧版本。')
        if target.exists():
            if rec.get('sha256') != digest(target):
                raise Error(f'{target} 未登记或被修改，拒绝覆盖。实拍请用 clip。')
            print(name, '已下载并核对 SHA-256')
            continue
        pending.append(item)
    if not pending:
        return
    if not shutil.which('ffprobe'):
        raise Error('缺少 ffprobe')
    if any(not state['shots'].get(j[0], {}).get('job') for j in pending):
        client.ready()
    for item in pending:
        name = item[0]
        if not state['shots'].get(name, {}).get('job'):
            submit(client, state, item)
    if not args.no_wait:
        deadline = time.monotonic() + args.timeout
        for item in pending:
            collect(client, state, item[0], deadline, args.interval)


def initialize():
    files = {
        'brief.md': '# 商品与受众\n\n市场与语言、受众、时长、卖点依据、禁用表述、行动引导。\n',
        'script.txt': '',
        'progress.md': '# 进度\n\n已建目录，待核对商品与素材。\n',
        'my-rules.md': '# 审片记录\n',
        'jobs.json': json.dumps([dict(id='B01', image='frames/B01.png', duration=5,
                                      prompt='Slow handheld push toward the product. Keep its shape, '
                                             'label and colors unchanged. No cuts or overlays.')], indent=2) + '\n'
    }
    for folder in ('ref', 'frames', 'prompts', 'clips', 'review', 'final'):
        Path(folder).mkdir(exist_ok=True)
    for name, content in files.items():
        if not Path(name).exists():
            with open(name, 'x', encoding='utf-8') as f:
                f.write(content)
    print('已补齐制作目录，保留现有文件。请准备首帧并编辑 jobs.json。')


def status(client):
    if not STATE.exists():
        print('本目录尚无 H3 视频回执')
        return
    state = json.loads(STATE.read_text(encoding='utf-8'))
    if state['port'] != client.port:
        raise Error('端口与已保存的项目不同')
    print(state['title'], state['project'])
    for name, rec in state['shots'].items():
        if 'job' not in rec:
            print(name, '待确认提交结果，使用原命令续接')
            continue
        job = client.get('/api/jobs/' + uid(rec['job']))
        if job['project_id'] != state['project'] or job['id'] != rec['job']:
            raise Error('任务与项目不符')
        print(name, job['id'], job['status'], job.get('stage'), job.get('progress'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, nargs='?', default=Path('jobs.json'))
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--init', action='store_true', help='生成示例清单和制作目录，不覆盖已有文件')
    action.add_argument('--status', action='store_true', help='只读查询本目录视频任务')
    action.add_argument('--doctor', action='store_true', help='检查工坊、MLX 和 FFmpeg，不提交')
    action.add_argument('--submit', action='store_true', help='创建独立项目并提交，默认仅离线验证')
    parser.add_argument('--no-wait', action='store_true', help='提交后返回，稍后用同一清单续接')
    parser.add_argument('--timeout', type=int, default=7200)
    parser.add_argument('--interval', type=int, default=8)
    args = parser.parse_args()
    if args.init:
        return initialize()
    if args.status:
        return status(Client())
    if args.doctor:
        for tool in ('ffmpeg', 'ffprobe'):
            if not shutil.which(tool):
                raise Error(f'缺少 {tool}')
            print(tool, shutil.which(tool))
        Client().ready()
        return
    if args.interval < 1 or args.timeout < 1:
        parser.error('时间需为正整数秒')
    jobs = manifest(args.manifest)
    for name, params, _, _ in jobs:
        print(name, params['mode'], params['sampling_mode'], params['duration'], 's',
              params['resolution'], 'P', 'audio=' + str(params['audio']))
    if not args.submit:
        print(f'仅本地校验，{len(jobs)} 个生成镜头，未连接工坊。加 --submit 执行。')
        return
    with lock(ROOT):
        run(Client(), jobs, args)


if __name__ == '__main__':
    try:
        main()
    except (Error, KeyError, ValueError, OSError, http.client.HTTPException, subprocess.SubprocessError) as e:
        sys.exit(f'UGC H3: {e}')
