"""将分镜和参考图提交到 H3 工坊局域网 v1 队列，收到回执即结束。"""

import argparse
import hashlib
import http.client
import json
import re
import subprocess
import sys
import uuid
from pathlib import Path

import edit
from h3_client import Client, Error, configuration, configure, lock, save_json, uid

ROOT = Path(".ugc-h3")
STATE = ROOT / "lan-v1.json"
FIELDS = {
    "id",
    "shot_name",
    "image",
    "last_image",
    "references",
    "prompt",
    "prompt_file",
    "duration",
    "resolution",
    "sampling_mode",
    "seed",
    "audio",
    "clip",
    "trim_start",
    "trim_duration",
    "count",
    "shot_meta",
    "swap_video",
    "character",
    "subject",
    "x",
    "y",
    "categories",
}


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def local_file(value):
    if not isinstance(value, str) or Path(value).is_absolute():
        raise Error("请使用制作目录内的相对路径")
    path = Path(value)
    if not path.resolve().is_relative_to(Path.cwd()) or not path.is_file():
        raise Error(f"文件不存在或在制作目录之外：{path}")
    return path


def shot(row):
    """Resolve all input files before contacting the server."""
    name = row["id"]
    for key in ("trim_start", "trim_duration"):
        val = row.get(key, 0)
        if (
            type(val) not in (int, float)
            or not 0 <= val < float("inf")
            or (key == "trim_duration" and key in row and val < 1 / 24)
        ):
            raise Error(f"{name} {key} 无效")
    if set(row) - FIELDS:
        raise Error(f"{name} 未知字段：{sorted(set(row) - FIELDS)}")
    if "clip" in row:
        if set(row) - {"id", "clip", "trim_start", "trim_duration"}:
            raise Error(f"{name} 实拍片段不可混用生成参数")
        local_file(row["clip"])
        clip = next(edit.shots([row]))
        print(f"{name} 实拍 {clip[4] / edit.FPS:.3f} s，跳过生成")
        return None
    if "swap_video" in row:
        from plan import swap

        return swap(row)
    if set(row) & {"character", "subject", "x", "y"}:
        raise Error("换人字段缺少 swap_video")
    if ("prompt" in row) == ("prompt_file" in row):
        raise Error(f"{name} 请二选一填写 prompt 或 prompt_file")
    text = (
        local_file(row["prompt_file"]).read_text(encoding="utf-8")
        if "prompt_file" in row
        else row["prompt"]
    )
    if not isinstance(text, str) or not 1 <= len(text.strip()) <= 6000:
        raise Error(f"{name} 提示词应为 1–6000 字符")
    if "references" in row:
        refs = row["references"]
        if (
            "image" in row
            or "last_image" in row
            or not isinstance(refs, list)
            or not 1 <= len(refs) <= 9
        ):
            raise Error(f"{name} references 单独使用，提供 1–9 张图片")
        mode, samples = "reference", ("ref_turbo8", "ref_turbo4", "native50")
    else:
        if "image" not in row:
            raise Error(f"{name} 请提供 image、references 或实拍 clip")
        refs = [row["image"]]
        if "last_image" in row:
            refs.append(row["last_image"])
        mode = "image" if len(refs) == 1 else "frames"
        samples = ("turbo4", "turbo6", "turbo8", "native30")
    images = []
    for file in refs:
        path = local_file(file)
        if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp") or not (
            0 < path.stat().st_size <= 30 * 1024**2
        ):
            raise Error(f"{name} 需要 PNG/JPEG/WebP 图片，每张最大 30 MiB")
        from plan import check_image

        check_image(path)
        images.append((path, digest(path)))
    if mode == "reference" and len({h for _, h in images}) != len(images):
        raise Error(f"{name} 参考图片重复")
    params = dict(
        mode=mode,
        count=1,
        ratio="9:16",
        profile="quality",
        prompt=text.strip(),
        duration=row.get("duration", 5),
        resolution=row.get("resolution", 320),
        sampling_mode=row.get("sampling_mode", samples[0]),
        audio=row.get("audio", False),
    )
    if params["sampling_mode"] not in samples or type(params["audio"]) is not bool:
        raise Error(f"{name} 采样仅支持 {samples}，audio 必须为布尔值")
    for key, choices in [
        ("duration", range(1, 11)),
        ("resolution", (320, 480, 720, 1080)),
        ("seed", range(2**31)),
    ]:
        if key in row:
            if type(row[key]) is not int or row[key] not in choices:
                raise Error(f"{name} {key} 超出范围")
            params[key] = row[key]
    if row.get("trim_start", 0) >= params["duration"] or (
        row.get("trim_start", 0) + row.get("trim_duration", 0)
        > params["duration"] + 1 / 24
    ):
        raise Error(f"{name} 裁剪超出生成时长")
    label = row.get("shot_name", name)
    if (
        not isinstance(label, str)
        or not 1 <= len(label.strip()) <= 80
        or any(ord(c) < 32 for c in label)
    ):
        raise Error(f"{name} 镜头名称需为 1–80 个字符")
    params["shot_name"] = label.strip()
    params["count"] = row.get("count", 1)
    if type(params["count"]) != int or params["count"] not in range(1, 6):
        raise Error("候选数量应为 1–5")
    if "shot_meta" in row:
        params["shot_meta"] = row["shot_meta"]
    if "categories" in row:
        cats = row["categories"]
        if (
            not isinstance(cats, list)
            or len(cats) != len(images)
            or any(x not in ("character", "scene", "object", "logo") for x in cats)
        ):
            raise Error("参考图类别不匹配")
        params["_categories"] = cats
    signature = json.dumps([params, [h for _, h in images]], sort_keys=True)
    return name, params, images, hashlib.sha256(signature.encode()).hexdigest()


def manifest(path):
    rows = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rows, list) or not rows:
        raise Error("清单必须是非空 JSON 数组")
    names, jobs = set(), []
    for row in rows:
        name = row.get("id") if isinstance(row, dict) else None
        if not isinstance(name, str) or not re.fullmatch(
            "[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name
        ):
            raise Error("镜头 ID 请使用英文、数字、下划线或短横线，以字母或数字开头")
        if name.lower() in names:
            raise Error(f"镜头 ID 重复：{name}")
        names.add(name.lower())
        job = shot(row)
        if job:
            jobs.append(job)
    if len({p["shot_name"].casefold() for _, p, _, _ in jobs}) != len(jobs):
        raise Error("请给不同镜头设置不同的 shot_name")
    if len(jobs) > 50:
        raise Error("每个工坊项目最多 50 个生成镜头")
    return jobs


def new_state(client, title):
    key = uuid.uuid4().hex
    title = (
        title if title is not None else f"{Path.cwd().name[:55]} · {key[:6]}"
    ).strip()
    if not 1 <= len(title) <= 74 or any(ord(c) < 32 for c in title):
        raise Error("项目名称需为 1–74 个字符")
    return dict(base_url=client.base, project_key=key, title=title, shots={}, assets={})


def send_shot(client, state, item, features, route):
    name, params, images, signature = item
    params = dict(params)
    categories = params.pop("_categories", ["object"] * len(images))
    rec = state["shots"].get(name, {})
    if "body" in rec:
        return receive(client, state, rec)
    if not features.get("shot_meta"):
        params.pop("shot_meta", None)
    assets = state["assets"]
    ids = []
    for index, (path, checksum) in enumerate(images):
        category = categories[index]
        cache = checksum if category == "object" else category + checksum
        if cache not in assets:
            upload = state.setdefault("uploads", {}).setdefault(
                cache, dict(key=str(uuid.uuid4()), name=f"UGC-{name}-{index + 1}")
            )
            save_json(STATE, state)
            assets[cache] = client.upload(
                path,
                upload["name"],
                checksum,
                category,
                state["project_key"],
                upload["key"] if features.get("asset_replay") else None,
            )
            save_json(STATE, state)
        ids.append(uid(assets[cache]))

    body = dict(params, project_key=state["project_key"], project_name=state["title"])
    if rec.get("target"):
        body.pop("shot_name")
        body["shot_id"] = rec["target"]
    if params["mode"] == "character_swap":
        body.update(source_video_id=ids[0], character_asset_id=ids[1])
    elif params["mode"] == "reference":
        body["reference_ids"] = ids
    else:
        body["first_asset_id"] = ids[0]
        if len(ids) == 2:
            body["last_asset_id"] = ids[1]

    # Persist the UUID before transmitting. Rebuild the exact same body from
    # validated local inputs and asset receipts after a dropped connection.
    records = state["shots"]
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    if name not in records or rec.get("target"):
        records[name] = dict(
            signature=signature,
            body_hash=digest,
            request_id=str(uuid.uuid4()),
            shot_name=params["shot_name"],
            target=rec.get("target"),
            history=rec.get("history", []),
        )
        save_json(STATE, state)
    rec = records[name]
    if rec["body_hash"] != digest:
        raise Error("提交参数与回执不一致，已停止")
    rec.update(body=body, route=route)
    save_json(STATE, state)
    return receive(client, state, rec)


def receive(client, state, rec):
    body = rec["body"]
    result = client.submit(body, rec["request_id"], rec["route"])
    project = uid(result["project_id"])
    if project != state.get("project_id", project):
        raise Error("项目不符")
    if rec["route"] == "video-intakes":
        if result["state"] != "held" or result["count"] != body["count"]:
            raise Error("托管回执异常")
        shot_id = uid(result["shot_id"])
        jobs = []
        intake = uid(result["intake_id"])
    else:
        jobs = result["jobs"]
        intake = None
        if len(jobs) != body["count"] or len({uid(j["id"]) for j in jobs}) != len(jobs):
            raise Error("候选数量异常")
        shot_id = uid(jobs[0]["shot_id"])
        for j in jobs:
            if (
                j["project_id"] != project
                or j["shot_id"] != shot_id
                or ("shot_name" in body and j["shot_name"] != body["shot_name"])
            ):
                raise Error("候选回执不一致")
    if rec.get("target") and rec["target"] != shot_id:
        raise Error("重拍镜头不符")
    if any(
        other is not rec and other.get("shot_id") == shot_id
        for other in state["shots"].values()
    ):
        raise Error("镜头重复")
    state["project_id"] = project
    rec.update(shot_id=shot_id, job_ids=[j["id"] for j in jobs], intake_id=intake)
    if jobs:
        rec["job_id"] = jobs[0]["id"]
    save_json(STATE, state)


def receipt(state):
    print(f"工坊 {state['base_url'][: -len('/api/v1')]}/  项目 API · {state['title']}")
    print("项目 ID", state.get("project_id", "尚未确认"))
    for name, rec in state["shots"].items():
        print(
            name,
            rec["shot_name"],
            rec.get("job_ids")
            or rec.get("job_id")
            or ("托管 " + rec["intake_id"] if rec.get("intake_id") else "回执待确认"),
        )


def run(client, jobs, title=None, retake=None, hold=False):
    if not jobs:
        print("没有需推送的镜头")
        return
    if not STATE.exists() and (ROOT / "video.json").exists():
        raise Error("该目录有旧版直连任务，请换新制作目录，避免重复投递。")
    state = (
        json.loads(STATE.read_text(encoding="utf-8"))
        if STATE.exists()
        else new_state(client, title)
    )
    if state["base_url"] != client.base or (
        title is not None and title.strip() != state["title"]
    ):
        raise Error("工坊地址或项目名称与回执不符，新项目请换制作目录")
    records = state["shots"]
    if STATE.exists() and "schema" not in state:
        backup = ROOT / "lan-v1.original.json"
        if not backup.exists():
            save_json(backup, state)
        state.setdefault("route", "videos")
    state["schema"] = 2
    if retake:
        old = records.get(retake)
        jobs = [item for item in jobs if item[0] == retake]
        if not old or not old.get("shot_id") or not jobs:
            raise Error("请先确认原镜头回执，未确认请求用普通 --submit 恢复")
        history = old.get("history", []) + [
            {k: v for k, v in old.items() if k != "history"}
        ]
        records[retake] = dict(
            shot_name=old["shot_name"],
            target=old["shot_id"],
            signature=jobs[0][3],
            history=history,
        )
    labels = {s["shot_name"].casefold() for s in records.values()}
    pending = []
    for item in jobs:
        name, params, _, signature = item
        rec = records.get(name)
        if rec:
            if signature != rec["signature"]:
                raise Error(
                    f"{name} 已有提交记录，请先恢复未确认的原请求，已确认镜头可显式 --retake。"
                )
            if rec.get("job_id") or rec.get("intake_id"):
                continue
        elif params["shot_name"].casefold() in labels or any(
            k.lower() == name.lower() for k in records
        ):
            raise Error(f"{name} 名称或编号与已有分镜冲突")
        pending.append(item)
    if len(set(records) | {j[0] for j in pending}) > 50:
        raise Error("追加后会超过工坊的 50 镜头上限，请分项目提交")
    if pending:
        client.ready()
        features = client.features()
        route = state.setdefault("route", "video-intakes" if hold else "videos")
        if hold and route != "video-intakes":
            raise Error("现有项目使用直接提交")
        if route == "video-intakes" and not features.get("video_intake"):
            raise Error("工坊未启用托管")
        if not features.get("shot_meta") and any("shot_meta" in i[1] for i in pending):
            print("旧工坊：镜头备注仅保留本地")

        if route == "video-intakes" and any(
            "body" not in r and "request_id" in r for r in records.values()
        ):
            raise Error("请先直接续交旧版请求")
        save_json(STATE, state)
        for item in pending:
            try:
                send_shot(client, state, item, features, route)
            except (
                Error,
                KeyError,
                ValueError,
                OSError,
                http.client.HTTPException,
            ) as exc:
                receipt(state)
                raise Error(
                    f"{item[0]} 未取得有效回执，后续镜头未提交。保留回执后重试。{exc}"
                ) from exc
            print(item[0], "已受理", flush=True)
    print(
        f"已取得 {len(jobs)} 个分镜回执，其中 {len(jobs) - len(pending)} 个复用本地记录。"
    )
    receipt(state)
    print("提交结束。请在工坊项目或批量任务中查看进度与效果。")


def initialize():
    for folder in ("ref", "frames", "prompts"):
        Path(folder).mkdir(exist_ok=True)
    files = {
        "brief.md": "# 目标视频、商品资料与受众\n",
        "script.txt": "",
        "progress.md": "# 进度\n\n待拆分镜头并确认参考素材。\n",
    }
    for name, content in files.items():
        if not Path(name).exists():
            with open(name, "x", encoding="utf-8") as f:
                f.write(content)
    print("目录已就绪。请用 split.py 拆分视频，或按运行手册准备 jobs.json。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, nargs="?", default=Path("jobs.json"))
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--init", action="store_true", help="初始化制作目录")
    action.add_argument(
        "--receipt", "--status", action="store_true", help="只读本地回执，不查询工坊"
    )
    action.add_argument(
        "--configure", metavar="BASE_URL", help="隐藏输入密钥，验证并保存本机配置"
    )
    action.add_argument(
        "--doctor", action="store_true", help="仅验证 LAN v1 的连通性和鉴权"
    )
    action.add_argument(
        "--submit", action="store_true", help="推送到一个工坊项目，全部受理后退出"
    )
    parser.add_argument("--retake")
    parser.add_argument("--hold", action="store_true")
    parser.add_argument("--project-name", help="首次提交指定的工坊项目名称，续接可省略")
    parser.add_argument(
        "--no-wait", action="store_true", help=argparse.SUPPRESS
    )  # old CLI compatibility
    args = parser.parse_args()
    if args.init:
        return initialize()
    if args.receipt:
        if not STATE.exists():
            raise Error("本目录没有局域网提交回执")
        return receipt(json.loads(STATE.read_text(encoding="utf-8")))
    if args.configure is not None:
        return configure(args.configure)
    if args.doctor:
        return Client(*configuration()).ready()
    from plan import guard

    guard(args.manifest)
    jobs = manifest(args.manifest)
    for name, params, images, _ in jobs:
        print(
            name,
            params["shot_name"],
            params["mode"],
            params.get("sampling_mode", "swap8"),
            f"{params['duration']}s",
            f"{params['resolution']}P",
            f"{len(images)} 张图",
            "有声" if params["audio"] else "无声",
        )
    if not args.submit:
        print(f"仅本地校验，{len(jobs)} 个生成镜头，未连接工坊。加 --submit 推送。")
        return
    if jobs:
        with lock(ROOT):
            try:
                run(
                    Client(*configuration()),
                    jobs,
                    args.project_name,
                    args.retake,
                    args.hold,
                )
            finally:
                if STATE.exists():
                    from plan import report

                    report(json.loads(STATE.read_text()), jobs)


if __name__ == "__main__":
    try:
        main()
    except (
        Error,
        KeyError,
        ValueError,
        OSError,
        http.client.HTTPException,
        subprocess.SubprocessError,
    ) as e:
        sys.exit(f"UGC H3: {e}")
