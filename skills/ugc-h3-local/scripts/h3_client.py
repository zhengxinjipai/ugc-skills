"""LAN v1 submission client and local receipt helpers. No proxies or redirects."""

import fcntl
import ipaddress
import json
import os
import re
import tempfile
import uuid
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit


class Error(Exception):
    pass


class HTTPError(Error):
    def __init__(self, route, status, hint):
        super().__init__(f"工坊 {route} HTTP {status}，{hint}")
        self.status = status
        self.rejected = status in (400, 401, 403, 404, 409, 413, 422, 429, 507)


def uid(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{32}", value):
        raise Error("H3 返回了无效的 ID")
    return value


@contextmanager
def lock(folder):
    if folder.is_symlink():
        raise Error("回执目录不可为符号链接")
    folder.mkdir(mode=0o700, exist_ok=True)
    with (folder / "lock").open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Error("该目录已有任务运行，请等待或使用独立的制作目录。") from None
        yield


def save_json(path, data):
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, encoding="utf-8", delete=False
    ) as f:
        tmp = Path(f.name)
        try:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


CONFIG = Path.home() / ".config/ugc-h3-local/studio.json"
PRIVATE = tuple(
    ipaddress.ip_network(s) for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def configuration():
    # Never send a stored credential to a different host selected by a manifest
    # or an environment override. Environment credentials come in pairs.
    base = os.environ.get("UGC_H3_BASE_URL")
    key = os.environ.get("STUDIO_KEY")
    if base is not None or key is not None:
        if not base or not key:
            raise Error(
                "请同时设置 UGC_H3_BASE_URL 与 STUDIO_KEY，或都留空以读取本机配置。"
            )
        return base, key
    if not CONFIG.is_file():
        raise Error("缺少局域网配置，请先运行 h3.py --configure")
    if CONFIG.is_symlink() or CONFIG.stat().st_mode & 0o077:
        raise Error(f"请使用权限为 600 的普通配置文件 {CONFIG}")
    data = json.loads(CONFIG.read_text(encoding="utf-8"))
    return data["base_url"], data["key"]


class Client:
    """Whitelisted LAN endpoints for a receipt-only handoff."""

    def __init__(self, base, key):
        parsed = urlsplit(base.strip().rstrip("/"))
        if (
            parsed.scheme != "http"
            or parsed.path != "/api/v1"
            or parsed.username is not None
            or parsed.query
            or parsed.fragment
            or not parsed.hostname
        ):
            raise Error("请提供完整的工坊局域网地址 http://内网IPv4:端口/api/v1")
        try:
            ip = ipaddress.IPv4Address(parsed.hostname)
        except ValueError:
            raise Error("请使用局域网 IPv4 地址") from None
        if not any(ip in network for network in PRIVATE) or not parsed.port:
            raise Error("只允许带端口的局域网地址")
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", key.strip()):
            raise Error("请检查局域网 API 密钥格式")
        self.host, self.port = str(ip), parsed.port
        self.origin = f"http://{self.host}:{self.port}"
        self.base = self.origin + "/api/v1"
        self._key = key.strip()

    def _call(self, route, body=None, content_type="application/json", request_id=None):
        expected = {
            "health": 200,
            "assets": 200,
            "videos": 202,
            "video-intakes": 202,
            "ugc-intakes": 202,
            "ugc-intakes/": 200,
            "ugc-quality/": 200,
            "capabilities": 200,
            "voices": 200,
            "narrations": 202,
            "dialogue": 200,
        }[route.split("/")[0] + ("/" if "/" in route else "")]
        headers = {"Authorization": "Bearer " + self._key}
        if body is not None:
            headers["Content-Type"] = content_type
        if request_id:
            headers["Idempotency-Key"] = str(uuid.UUID(request_id))
        conn = HTTPConnection(self.host, self.port, timeout=120)
        try:
            conn.request(
                "GET" if body is None else "POST", "/api/v1/" + route, body, headers
            )
            response = conn.getresponse()
            if route == "capabilities" and response.status == 404:
                return {}
            if response.status != expected:
                hint = {
                    401: "密钥无效",
                    403: "局域网访问被拒绝",
                    409: "提交编号、项目或容量冲突",
                    429: "队列已满，保留回执后单独续交",
                    507: "工坊存储容量不足",
                    503: "服务或接口不可用",
                }.get(response.status, "请核对地址、素材和参数")
                if response.status in (400, 409, 422, 429):
                    try:
                        detail = json.loads(response.read(4096)).get("detail")
                        if isinstance(detail, str):
                            hint = detail.replace(self._key, "[已隐藏]")[:300]
                    except (ValueError, AttributeError):
                        pass
                raise HTTPError(route, response.status, hint)
            data = json.load(response)
            if not isinstance(data, dict):
                raise Error("工坊回执格式错误")
            return data
        finally:
            conn.close()

    def intake_status(self, identity):
        return self._call("ugc-intakes/" + uid(identity))

    def quality(self, identity):
        return self._call("ugc-quality/" + uid(identity))

    def ready(self):
        info = self._call("health")
        if info.get("api") != "v1" or info.get("queue") != "studio":
            raise Error("服务未返回工坊 v1 队列标识")
        print(f"局域网 API 鉴权通过 {self.base}", flush=True)

    def features(self):
        data = self._call("capabilities")
        if data and (
            data.get("api") != "v1" or not isinstance(data.get("features", {}), dict)
        ):
            raise Error("能力声明无效")
        features = dict(data.get("features", {}))
        for k in ("voices", "native_voice_binding", "narrations"):
            if k in data and k not in features and isinstance(data[k], bool):
                features[k] = data[k]
        return features

    def voices(self):
        voices = self._call("voices").get("voices")
        if not isinstance(voices, list):
            raise Error("声音角色列表无效")
        result = []
        for v in voices:
            if (
                not isinstance(v, dict)
                or not all(
                    isinstance(v.get(k), str) and v[k]
                    for k in ("voice_id", "language", "name")
                )
                or type(v.get("voice_version")) is not int
                or v["voice_version"] < 1
                or not all(type(v.get(k)) is bool for k in ("native", "narration"))
            ):
                raise Error("声音角色格式无效")
            keys = (
                "voice_id",
                "name",
                "language",
                "voice_version",
                "native",
                "narration",
                "accent",
            )
            result.append({k: v[k] for k in keys if k in v})
        return result

    def upload(self, path, name, checksum, category="object", project="", key=None):
        import hashlib

        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != checksum:
            raise Error(f"{path} 已修改，请重新校验")
        boundary = uuid.uuid4().hex
        body = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="name"\r\n\r\n{name}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="frame{path.suffix.lower()}"\r\nContent-Type: application/octet-stream\r\n\r\n'
        )
        extra = dict(category=category)
        if key:
            extra.update(project_key=project, sha256=checksum)
        prefix = "".join(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
            for k, v in extra.items()
        )
        data = (prefix + body).encode() + raw + f"\r\n--{boundary}--\r\n".encode()
        return uid(
            self._call(
                "assets", data, "multipart/form-data; boundary=" + boundary, key
            )["id"]
        )

    def submit(self, payload, request_id, route="videos"):
        body = json.dumps(
            payload, sort_keys=True, ensure_ascii=False, allow_nan=False
        ).encode()
        return self._call(route, body, request_id=request_id)


def configure(base):
    from getpass import getpass

    key = getpass("工坊局域网 API 密钥（输入隐藏）: ").strip()
    client = Client(base, key)
    client.ready()
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    save_json(CONFIG, dict(base_url=client.base, key=key))
    print(f"已保存 {CONFIG}，权限 600")
