"""Local storyboard validation and handoff. No model or network calls."""

import hashlib
import json
import subprocess
from pathlib import Path

from h3_client import Error, save_json


def init_brief():
    """Seed local continuity notes once, outside the Studio request and receipts."""
    template = Path(__file__).resolve().parents[1] / "references" / "brief.md"
    content = (
        template.read_bytes()
        if template.is_file()
        else "# 目标视频、商品资料与受众\n".encode()
    )
    try:
        with Path("brief.md").open("xb") as output:
            output.write(content)
    except FileExistsError:
        pass  # A previous run or the user already supplied the brief.


def sha(p):
    from h3 import digest

    return digest(Path(p))


def read(p):
    return json.loads(Path(p).read_text())


def check_image(p):
    try:
        from PIL import Image, ImageOps
    except ImportError:
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(p.resolve()),
                "-frames:v",
                "1",
                "-f",
                "null",
                "-",
            ],
            check=True,
        )
        w, h = map(
            int,
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height",
                    "-of",
                    "csv=p=0",
                    str(p.resolve()),
                ]
            ).split(b","),
        )
        if min(w, h) < 256 or max(w, h) > 5760:
            raise Error("图片尺寸超限") from None
        return
    import io

    with Image.open(p) as im:
        if (
            im.format not in ("JPEG", "PNG", "WEBP")
            or min(im.size) < 256
            or max(im.size) > 5760
        ):
            raise Error("图片需为 PNG/JPEG/WebP，宽高 256–5760")
        buf = io.BytesIO()
        ImageOps.exif_transpose(im).convert("RGB").save(buf, "PNG")
        if buf.tell() > 50 * 1024**2:
            raise Error("规范化图片过大")


def swap(row):
    from h3 import local_file

    if set(row) - set(
        "id shot_name swap_video character subject x y count shot_meta".split()
    ):
        raise Error("原生换人不能混用其他生成参数")
    v, c = map(local_file, (row["swap_video"], row["character"]))
    check_image(c)
    if v.stat().st_size > 50 * 1024**2 or c.stat().st_size > 30 * 1024**2:
        raise Error("素材过大")
    stream = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-select_streams",
                "V:0",
                "-show_streams",
                "-of",
                "json",
                str(v.resolve()),
            ]
        )
    )["streams"]
    if not stream or not 5 <= float(stream[0].get("duration", 0)) <= 5.1:
        raise Error("请先截取 5 秒单人无切镜视频")
    x, y, count = row["x"], row["y"], row.get("count", 1)
    if (
        not all(type(t) in (int, float) and 0 <= t <= 1 for t in (x, y))
        or type(count) != int
        or count not in range(1, 6)
        or not row["subject"].strip()
    ):
        raise Error("换人参数无效")
    p = dict(
        mode="character_swap",
        duration=5,
        resolution=320,
        audio=False,
        swap_target_x=x,
        swap_target_y=y,
        swap_subject=row["subject"],
        count=count,
        shot_name=row.get("shot_name", row["id"]),
        _categories=["video", "character"],
    )
    if "shot_meta" in row:
        p["shot_meta"] = row["shot_meta"]
    files = [(f, sha(f)) for f in (v, c)]
    return (
        row["id"],
        p,
        files,
        hashlib.sha256(
            json.dumps([p, [h for _, h in files]], sort_keys=True).encode()
        ).hexdigest(),
    )


def fingerprint(plan, item):
    from h3 import local_file

    row = item["job"]
    files = row.get("references") or [
        row[k] for k in ("image", "last_image", "character", "swap_video") if k in row
    ]
    hashes = [sha(local_file(p)) for p in files]
    if item["origin"] not in ("chatgpt_image", "product", "original", "swap"):
        raise Error("请确认参考来源")
    if plan.get("replace_product") and not item.get("masters"):
        raise Error("商品替换需要提供实物对照图 masters")
    if plan.get("replace_product") and (
        item["origin"] not in ("chatgpt_image", "product")
        or set(hashes) & set(plan["original_hashes"])
    ):
        raise Error("竞品替换禁止使用原片或仅换人")
    if plan.get("round") and (
        item["origin"] != "chatgpt_image"
        or set(hashes) & set(plan.get("previous", []))
        or not all(
            Path(p).resolve().is_relative_to((Path("ref") / plan["round"]).resolve())
            for p in files
        )
    ):
        raise Error("全量重绘必须使用本轮新图")
    return [
        hashes,
        plan["round"],
        item["origin"],
        row.get("shot_meta", {}).get("sku"),
        row.get("shot_meta", {}).get("creator_id"),
        [sha(local_file(p)) for p in item.get("masters", [])],
    ]


def guard(path):
    mark = Path(".ugc-h3/managed")
    if mark.exists() or Path("plan.json").exists():
        plan = read("plan.json")
        if read(path) != [s["job"] for s in plan["shots"]] or any(
            fingerprint(plan, s) != s.get("approved") for s in plan["shots"]
        ):
            raise Error("计划或图片发生变化，请重新审核编译")
        return plan


def history_check(state):
    """Only describe the old project-local Vietnamese script receipt, never replay it."""
    import uuid
    from h3_client import uid

    path = Path("vi/receipt.json")
    if not path.exists():
        return []
    notes = []
    try:
        if (
            not path.resolve().is_relative_to(Path.cwd())
            or path.stat().st_size > 1024**2
        ):
            raise Error("历史回执路径或大小无效")
        info = read(path)
        if (
            info["project_id"] != uid(state["project_id"])
            or not info["requests"]
            or info.get("base_url", state["base_url"]) != state["base_url"]
        ):
            raise Error("项目或地址冲突")
        requests, intakes = set(), set()
        for name, entry in info["requests"].items():
            key = uuid.UUID(entry["key"])
            body, result = entry["body"], entry["receipt"]
            shot = state["shots"][name]
            target = uid(shot.get("shot_id", shot.get("target")))
            identity = uid(result["intake_id"])
            if (
                key in requests
                or identity in intakes
                or body["project_key"] != state["project_key"]
                or body["project_name"] != state["title"]
                or body["shot_id"] != target
                or result["project_id"] != state["project_id"]
                or result["shot_id"] != target
                or result["state"] != "held"
                or result["count"] != body["count"]
                or body["audio"] is not True
                or uid(info["audio_id"]) not in body["reference_ids"]
            ):
                raise Error("历史镜头请求与回执冲突")
            requests.add(key)
            intakes.add(identity)
            status = (
                "本地匹配"
                if "base_url" in info
                else "待核对地址，历史记录未保存工坊地址"
            )
            notes.append(f"历史越南语候选 {name} 托管 {identity} 请求 {key} · {status}")
    except (
        Error,
        KeyError,
        TypeError,
        ValueError,
        OSError,
        AttributeError,
        RuntimeError,
    ):
        return ["历史越南语回执待核对，缺少字段或与项目冲突，未导入或重投。"]
    return notes


def video_status(rec):
    if rec.get("http_status"):
        return f"未受理 HTTP {rec['http_status']}"
    if not rec.get("shot_id"):
        return "待确认" if rec.get("request_id") else "未提交"
    status = rec.get("queue_status") or "执行状态未知"
    status = {"queued": "已入队 (queued)", "held": "待入队 (held)"}.get(status, status)
    ids = ",".join(rec.get("job_ids") or ([rec["job_id"]] if rec.get("job_id") else []))
    prefix = "已托管 " + rec["intake_id"] if rec.get("intake_id") else "已受理"
    return f"{prefix} · {status}" + (f" · 视频 {ids}" if ids else "")


def narration_status(rec):
    if rec.get("narration_id"):
        return (
            f"已受理 {rec['narration_id']} · {rec['queue_status']} · 声音 "
            + ",".join(rec["speech_job_ids"])
        )
    if rec.get("status") == "rejected":
        return f"未受理 HTTP {rec['http_status']}"
    return "待确认" if rec else "未提交"


def report(state, jobs, segments=None):
    import tempfile
    from speech_plan import signature

    lines = [
        "# " + state["title"],
        state["base_url"][:-7],
        state.get("project_id", "未确认"),
        "以下为受理时的快照，当前进度和实际音轨请在工坊核对。",
        "## 项目镜头",
    ]
    video_count = 0
    selected = {j[0]: j for j in jobs}
    for name in dict.fromkeys([*state["shots"], *selected]):
        rec = state["shots"].get(name, {})
        if name in selected:
            _, params, _, sig = selected[name]
            if rec.get("signature") != sig:
                rec = {}
            video_count += bool(rec.get("shot_id"))
        else:
            params = rec.get("body", {})
        lines.append(
            name
            + " "
            + video_status(rec)
            + " "
            + json.dumps(params.get("shot_meta", {}), ensure_ascii=False)
        )
    audio_count = 0
    segments = segments or []
    if state.get("narrations") or segments:
        lines.append("## 独立配音")
    wanted = set()
    for seg in segments:
        key = signature(seg)
        wanted.add(key)
        rec = state.get("narrations", {}).get(key, {})
        audio_count += bool(rec.get("narration_id"))
        lines.append(
            f"{','.join(seg['shots'])} · {','.join(seg['line_ids'])} · {seg['voice_id']} v{seg['voice_version']} · {narration_status(rec)}"
        )
    for key, rec in state.get("narrations", {}).items():
        if key not in wanted:
            lines.append(
                "其他版本 " + ",".join(rec["shots"]) + " · " + narration_status(rec)
            )
    lines.extend(history_check(state))
    lines.append(
        f"本次视频镜头已确认 {video_count}/{len(jobs)}，独立配音已确认 {audio_count}/{len(segments)}。"
    )
    if video_count < len(jobs) or audio_count < len(segments):
        lines.append(
            "核对容量、权限与参数后，保留回执和原输入续交。待确认项重放原请求，勿重复重拍。"
        )
    save_json(Path(".ugc-h3/handoff.json"), lines)
    with tempfile.NamedTemporaryFile("w", dir=".", delete=False) as tmp:
        tmp.write("\n\n".join(lines))
    Path(tmp.name).replace("handoff.md")
    roles = [p["voice_binding"] for _, p, _, _ in jobs if "voice_binding" in p]
    save_json(
        Path("usage.json"),
        dict(
            shots=len(jobs),
            candidates=sum(p["count"] for _, p, _, _ in jobs),
            assets=len(state["assets"]),
            receipts=video_count,
            project_shots=len(state["shots"]),
            native_shots=len(roles),
            voice_reuse=len(roles)
            - len({(r["voice_id"], r["voice_version"]) for r in roles}),
            narration_segments=len(segments),
            narration_receipts=audio_count,
            project_narration_receipts=sum(
                bool(r.get("narration_id"))
                for r in state.get("narrations", {}).values()
            ),
        ),
    )
