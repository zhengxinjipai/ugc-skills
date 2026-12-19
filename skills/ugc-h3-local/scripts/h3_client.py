"""Small, loopback-only H3 Studio transport. No proxy, redirects or admin API."""
import fcntl
import json
import os
import re
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from http.client import HTTPConnection


class Error(Exception):
    pass


def uid(value):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{32}', value):
        raise Error('H3 返回了无效的 ID')
    return value


@contextmanager
def lock(folder):
    if folder.is_symlink():
        raise Error('回执目录不可为符号链接')
    folder.mkdir(mode=0o700, exist_ok=True)
    with (folder / 'lock').open('a') as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Error('该目录已有任务运行，请等待或使用独立的制作目录。') from None
        yield


def save_json(path, data):
    tmp = path.with_suffix('.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    tmp.replace(path)


class Client:
    def __init__(self):
        self.port = int(os.environ.get('UGC_H3_PORT', '8790'))
        if not 1 <= self.port <= 65535:
            raise Error('UGC_H3_PORT 应为 1–65535 之间的端口号')

    @contextmanager
    def _request(self, path, data=None, content_type='application/json'):
        if not path.startswith(('/api/', '/media/')) or '..' in path:
            raise Error('无效的 H3 路径')
        conn = HTTPConnection('127.0.0.1', self.port, timeout=90)
        try:
            conn.request('GET' if data is None else 'POST', path, data,
                         {'Content-Type': content_type} if data is not None else {})
            response = conn.getresponse()
            if response.status != 200:
                detail = response.read(1024).decode('utf-8', 'replace')
                raise Error(f'H3 {path} HTTP {response.status}: {detail}')
            yield response
        finally:
            conn.close()

    def get(self, path):
        with self._request(path) as r:
            return json.load(r)

    def post(self, path, payload):
        with self._request(path, json.dumps(payload, allow_nan=False).encode()) as r:
            return json.load(r)

    def ready(self):
        info = self.get('/api/health')
        if info.get('status') != 'ok' or not info.get('capabilities', {}).get('project_revision'):
            raise Error('工坊版本不支持项目版本检查')
        state = self.get('/api/state?compact=true')
        engine = state['engine']
        if not engine.get('online') or state['queue']['paused'] or engine.get('paused'):
            reason = state['queue'].get('reason') or engine.get('pause_reason') or engine.get('error')
            raise Error(f'引擎离线或队列暂停：{reason or "请在工坊核对"}。不会自动重启或恢复队列。')
        print(f"H3 {info['version']} | GPU active={bool(engine.get('active_id'))} "
              f"| queued={engine.get('queued')}", flush=True)
        available = state.get('resources', {}).get('available_gb')
        if available is not None:
            print(f'当前可用内存 {available:.1f} GiB，实际加载由工坊资源保护决定')
            if available < 70 and not engine.get('active_id'):
                print('警告：本机 BF16 冷启动可能触发保护性暂停。请先核对其他常驻模型的内存占用。')
        return info

    def upload(self, path, name):
        boundary = uuid.uuid4().hex
        fields = {'name': name, 'category': 'object', 'tags': 'ugc-h3-local'}
        body = ''.join(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                       for k, v in fields.items())
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                 f'filename="frame{path.suffix.lower()}"\r\nContent-Type: application/octet-stream\r\n\r\n')
        data = body.encode() + path.read_bytes() + f'\r\n--{boundary}--\r\n'.encode()
        with self._request('/api/assets', data, 'multipart/form-data; boundary=' + boundary) as r:
            return uid(json.load(r)['id'])

    def download(self, url, dest):
        if not re.fullmatch(r'/media/[a-zA-Z0-9_./-]+', url or ''):
            raise Error('拒绝非工坊媒体地址')
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._request(url) as r, tempfile.NamedTemporaryFile(dir=dest.parent) as tmp:
            shutil.copyfileobj(r, tmp)
            if not tmp.tell() or r.length:
                raise Error('下载不完整，请重新运行以续接')
            tmp.flush()
            os.link(tmp.name, dest)  # atomic no-clobber
