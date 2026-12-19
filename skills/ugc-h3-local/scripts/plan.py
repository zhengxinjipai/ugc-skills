"""Local storyboard validation and handoff. No model or network calls."""

import hashlib
import json
import subprocess
from pathlib import Path

from h3_client import Error, save_json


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


def report(state, jobs):
    lines = [
        "# " + state["title"],
        state["base_url"][:-7],
        state.get("project_id", "未确认"),
    ]
    for name, p, _, sig in jobs:
        r = state["shots"].get(name, {})
        status = "未提交"
        if r.get("signature") == sig:
            status = (
                "已托管 " + r["intake_id"]
                if r.get("intake_id")
                else "已受理 " + ",".join(r.get("job_ids", [r["job_id"]]))
                if r.get("job_id")
                else "未确认"
            )
        lines.append(
            name
            + " "
            + status
            + " "
            + json.dumps(p.get("shot_meta", {}), ensure_ascii=False)
        )
    save_json(Path(".ugc-h3/handoff.json"), lines)
    import tempfile

    with tempfile.NamedTemporaryFile("w", dir=".", delete=False) as tmp:
        tmp.write("\n\n".join(lines))
    Path(tmp.name).replace("handoff.md")
    save_json(
        Path("usage.json"),
        dict(
            shots=len(jobs),
            candidates=sum(p["count"] for _, p, _, _ in jobs),
            assets=len(state["assets"]),
            receipts=sum(bool(r.get("shot_id")) for r in state["shots"].values()),
        ),
    )
