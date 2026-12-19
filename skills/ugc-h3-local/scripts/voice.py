"""Generate one original spoken voiceover via H3's local VoxCPM2 design mode."""
import argparse
import hashlib
import http.client
import json
import os
import sys
import tempfile
import time
import uuid
import wave
from pathlib import Path

from h3_client import Client, Error, lock, save_json, uid

LANGUAGES = "vi th en zh ar my da nl fi fr de el he hi id it ja km ko lo ms no pl pt ru es sw sv tl tr".split()
STATE = Path(".ugc-h3")
ENDPOINT = "/api/speech/jobs"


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
