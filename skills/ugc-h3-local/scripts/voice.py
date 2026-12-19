"""Generate one original spoken voiceover via H3's local VoxCPM2 design mode."""
import argparse
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import tempfile
import time
import uuid
import wave
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path

from h3_client import Error, lock, save_json, uid

LANGUAGES = "vi th en zh ar my da nl fi fr de el he hi id it ja km ko lo ms no pl pt ru es sw sv tl tr".split()
STATE = Path(".ugc-h3")
ENDPOINT = "/api/speech/jobs"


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


def fingerprint(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def duration(path):
    """Check the native PCM WAV including its last frame before publishing."""
    try:
        with wave.open(str(path), "rb") as audio:
            frames = audio.getnframes()
            if frames < 1 or audio.getframerate() != 48000:
                raise Error("工坊没有返回预期的 48 kHz 旁白")
            audio.setpos(frames - 1)
            if len(audio.readframes(1)) != audio.getsampwidth() * audio.getnchannels():
                raise Error("旁白文件不完整")
            return frames / audio.getframerate()
    except (EOFError, wave.Error) as exc:
        raise Error("工坊返回的文件不是有效的 PCM WAV") from exc


def wait_for_voice(client, receipt, timeout):
    job_id = uid(receipt["job_id"])
    deadline = time.monotonic() + timeout
    last_status = None
    while True:
        job = client.get(f"{ENDPOINT}/{job_id}")
        if job.get("id") != job_id or job.get("request_id") != receipt["request_id"]:
            raise Error("旁白任务与本地提交记录不一致")
        status = job.get("status")
        if status != last_status:
            print(f"VoxCPM2 {job_id}  {status}", flush=True)
            last_status = status
        if status == "completed":
            url = f"/media/speech/jobs/{job_id}/result.wav"
            if job.get("output_url") != url:
                raise Error("旁白下载地址与当前任务不符")
            return url
        if status not in ("queued", "running", "cancelling"):
            raise Error(f"旁白任务状态为 {status}，请在工坊检查此任务后用原命令继续")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise Error("等待旁白超时，服务端任务仍保留，使用原命令继续")
        time.sleep(min(3, remaining))


def synthesize(payload, output, timeout):
    key = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    path = STATE / f"voice-{key}.json"
    receipt = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if not isinstance(receipt, dict):
        raise Error(f"旁白记录无效 {path}")
    if output.is_symlink():
        raise Error(f"输出不可为符号链接 {output}")
    if output.exists():
        if output.is_file() and receipt.get("sha256") == fingerprint(output):
            return duration(output)
        raise Error(f"已有不同文件，请指定新的 --output 路径 {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    client = Client()
    if "job_id" not in receipt:
        client.ready()
        if "request_id" not in receipt:
            # Persist before POST. A lost HTTP response can be safely replayed.
            receipt["request_id"] = uuid.uuid4().hex
            save_json(path, receipt)
        reply = client.post(ENDPOINT, dict(payload, request_id=uid(receipt["request_id"])))
        jobs = reply.get("jobs")
        if not isinstance(jobs, list) or len(jobs) != 1 or not isinstance(jobs[0], dict):
            raise Error("未收到唯一的旁白任务，请使用原命令继续")
        receipt["job_id"] = uid(jobs[0].get("id"))
        save_json(path, receipt)
    url = wait_for_voice(client, receipt, timeout)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        wav = Path(temp) / "result.wav"
        client.download(url, wav)
        seconds = duration(wav)
        receipt.update(sha256=fingerprint(wav), seconds=seconds)
        save_json(path, receipt)
        os.link(wav, output)  # Atomic publication, never overwrite a user's file.
    return seconds


def main(argv=None):
    parser = argparse.ArgumentParser(description="本机 VoxCPM2 旁白。默认仅检查文案，不提交任务。")
    parser.add_argument("script", type=Path, help="UTF-8 纯文本，仅包含要朗读的台词")
    parser.add_argument("--language", default="zh", choices=LANGUAGES, help="朗读语言标签，不翻译")
    parser.add_argument("--style", default="成年人的自然口语，亲切，语速适中", help="通用说话风格")
    parser.add_argument("--output", type=Path, default=Path("voice.wav"))
    parser.add_argument("--timeout", type=int, default=1800, help="轮询等待秒数，默认 1800")
    parser.add_argument("--submit", action="store_true", help="提交或继续上次同文案、同风格的任务")
    args = parser.parse_args(argv)
    text = args.script.read_text(encoding="utf-8-sig").strip()
    style = args.style.strip()
    if not 1 <= len(text) <= 6000 or "\x00" in text:
        raise Error("请提供 1 至 6000 字符的纯文本台词")
    if not 1 <= len(style) <= 400 or any(c in style for c in "()（）\r\n\x00"):
        raise Error("风格描述需为 1 至 400 字符，不含括号或换行")
    if args.timeout <= 0 or args.output.suffix.lower() != ".wav":
        raise Error("请使用正整数 --timeout 和 .wav 输出路径")
    payload = dict(name="UGC 旁白", mode="design", language=args.language,
                   text=text, style=style, steps=10, count=1)
    if not args.submit:
        print(f"仅预览，未联网。VoxCPM2 design，{args.language}，{len(text)} 个字符 → {args.output}")
        return
    with lock(STATE):
        seconds = synthesize(payload, args.output, args.timeout)
    print(f"{args.output}  {seconds:.2f} 秒，48 kHz。请试听并核对台词和时长。")


if __name__ == "__main__":
    try:
        main()
    except (Error, OSError, ValueError, KeyError, http.client.HTTPException) as exc:
        sys.exit(f"旁白失败  {exc}")
