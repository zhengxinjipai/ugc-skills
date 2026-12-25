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
import speech_plan
from h3_client import (
    Client,
    Error,
    HTTPError,
    configuration,
    configure,
    lock,
    save_json,
    uid,
)

ROOT = Path(".ugc-h3")
STATE = ROOT / "lan-v1.json"
GENERATION = {"quick": (320, "flash4"), "standard": (768, "flash8")}
GENERATION_CHOICE = (
    "请选择生成方式：快速测试（320P，HyperFlow Flash 8bit 4 步，--generation quick）"
    " 或标准生成（768P，HyperFlow Flash 8bit 8 步，--generation standard）"
)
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


def shot(row, *, preview=False):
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
    if "image" in row and "last_image" not in row and row.get("sampling_mode", "flash8") in (
        "flash8", "flash6", "flash4", "native50", "ref_turbo8", "ref_turbo4"
    ):
        if "references" in row:
            raise Error("image 与 references 不能同时使用")
        row = dict(row)
        row["references"] = [row.pop("image")]
    if "references" in row:
        refs = row["references"]
        if (
            "image" in row
            or "last_image" in row
            or not isinstance(refs, list)
            or not 1 <= len(refs) <= 9
        ):
            raise Error(f"{name} references 单独使用，提供 1–9 张图片")
        mode, samples = "reference", ("flash8", "flash6", "flash4", "ref_turbo8", "ref_turbo4", "native50")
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
        if preview:
            # Art is prepared only for the shots chosen after prompt review.
            images.append((Path(file), file))
            continue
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
        resolution=row.get("resolution", 768),
        sampling_mode=row.get("sampling_mode", samples[0]),
        audio=row.get("audio", False),
    )
    if params["sampling_mode"] not in samples or type(params["audio"]) is not bool:
        raise Error(f"{name} 采样仅支持 {samples}，audio 必须为布尔值")
    for key, choices in [
        ("duration", range(1, 11)),
        ("resolution", (320, 480, 704, 720, 768, 1080)),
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


def manifest(path, *, preview=False, selected_ids=None):
    # prepare_video keeps only plan.json until the approved frames are compiled.
    if preview and path == Path("jobs.json") and Path("plan.json").is_file():
        draft = json.loads(Path("plan.json").read_text(encoding="utf-8-sig"))
        rows = [item["job"] for item in draft["shots"]]
    else:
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
        if preview and ("clip" in row or "swap_video" in row):
            print(name, "素材或换人任务，无独立的 H3 提示词")
            continue
        needs_image = selected_ids is None or name in selected_ids
        job = shot(row, preview=preview or not needs_image)
        if job:
            jobs.append(job)
    if len({p["shot_name"].casefold() for _, p, _, _ in jobs}) != len(jobs):
        raise Error("请给不同镜头设置不同的 shot_name")
    if len(jobs) > 50:
        raise Error("每个工坊项目最多 50 个生成镜头")
    return jobs


def review_prompts(entries, *, preview):
    """Keep the exact client-side prompt copyable, including compiled speech."""
    folder = Path("prompt-review")
    if not preview and not folder.exists():
        return  # Existing projects predate prompt review.
    if folder.is_symlink():
        raise Error("请使用制作目录内的普通 prompt-review 文件夹")
    if preview:
        folder.mkdir(exist_ok=True)
    for name, params in entries:
        if "prompt" not in params:
            continue
        parts = {name: params["prompt"]}
        if "strategy" in params:
            # The legacy server adds speech timing only after intake.
            parts[name + ".dialogue"] = params["shot_meta"]["dialogue"]
        for key, value in parts.items():
            path = folder / (key + ".txt")
            if path.is_symlink():
                raise Error(f"请检查预览文件 {path}")
            if preview:
                path.write_text(value, encoding="utf-8")
                print(f"\n{path}\n{value}\n")
            elif (
                not path.is_file()
                or path.read_text(encoding="utf-8-sig") != value.replace("\r\n", "\n")
            ):
                raise Error(f"{name} 提示词与选镜稿 {path} 不一致。请核对原文或重新展示改稿。")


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
    if name not in records or "request_id" not in rec:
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
    if (
        rec["route"] not in ("videos", "video-intakes")
        or speech_plan.signature(body) != rec["body_hash"]
    ):
        raise Error("已保存的视频请求与原始参数不符")
    rec.pop("http_status", None)
    save_json(STATE, state)
    try:
        result = client.submit(body, rec["request_id"], rec["route"])
    except HTTPError as exc:
        if exc.rejected:
            rec["http_status"] = exc.status
            save_json(STATE, state)
        raise
    project = uid(result["project_id"])
    if project != state.get("project_id", project):
        raise Error("项目不符")
    if rec["route"] == "video-intakes":
        if (
            result["state"] != "held"
            or type(result["count"]) is not int
            or result["count"] != body["count"]
            or (
                "queue_status" in result
                and (
                    not isinstance(result["queue_status"], str)
                    or not result["queue_status"]
                )
            )
        ):
            raise Error("托管回执异常")
        shot_id = uid(result["shot_id"])
        ids = result.get("job_ids", [])
        if "job_ids" in result and (
            not isinstance(ids, list)
            or len(ids) != body["count"]
            or len({uid(i) for i in ids}) != len(ids)
        ):
            raise Error("托管候选编号不符")
        intake = uid(result["intake_id"])
    else:
        jobs = result["jobs"]
        intake = None
        if len(jobs) != body["count"] or len({uid(j["id"]) for j in jobs}) != len(jobs):
            raise Error("候选数量异常")
        ids = [j["id"] for j in jobs]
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
    if any(
        other is not rec
        and (
            set(ids).intersection(other.get("job_ids", []))
            or (intake and intake == other.get("intake_id"))
        )
        for other in state["shots"].values()
    ):
        raise Error("工坊返回重复任务编号")
    state["project_id"] = project
    rec.update(
        shot_id=shot_id,
        job_ids=ids,
        intake_id=intake,
        queue_status=result.get("queue_status") if intake else jobs[0].get("status"),
        replayed=result.get("replayed", False),
    )
    if not intake:
        rec["job_id"] = ids[0]
    save_json(STATE, state)


def receipt(state):
    print(f"工坊 {state['base_url'][: -len('/api/v1')]}/  项目 API · {state['title']}")
    print("项目 ID", state.get("project_id", "尚未确认"))
    from plan import history_check, video_status, narration_status

    for name, rec in state["shots"].items():
        print(name, rec["shot_name"], video_status(rec))
    for rec in state.get("narrations", {}).values():
        print("配音", ",".join(rec["shots"]), narration_status(rec))
    for note in history_check(state):
        print(note)


def shot_selection(names, value, submit):
    if not value:
        if submit and len(names) > 1:
            raise Error("请选择要生成的镜号 --shots " + ",".join(names) + "，全部请明确指定 --shots all")
        return set(names)
    if value == "all":
        return set(names)
    ids = [x.strip() for x in value.split(",")]
    if len(set(ids)) != len(ids) or not set(ids) <= set(names):
        raise Error("--shots 需要有效且不重复的镜号")
    return set(ids)


def selected(jobs, retake):
    if not retake:
        return jobs
    keys = retake.split(",")
    if len(set(keys)) != len(keys) or set(keys) - {i[0] for i in jobs}:
        raise Error("--retake 请列出不重复的生成镜号，用英文逗号分隔")
    return [i for i in jobs if i[0] in keys]


def apply_generation(jobs, choice, *, submit, records):
    """Only change the selected Flash requests. Keep the approved source files intact."""
    result = []
    for job in jobs:
        name, params, images, _ = job
        if params["mode"] != "reference" or not params["sampling_mode"].startswith("flash"):
            if choice:
                raise Error(f"{name} 当前模式或采样不支持两档 Flash 全参考生成")
            result.append(job)
            continue
        if choice:
            resolution, sampling = GENERATION[choice]
        elif submit:
            record = records.get(name)
            if not record:
                raise Error(f"{name} {GENERATION_CHOICE}")
            # An unchanged retry can reuse its submitted settings. The full
            # signature and request body are still checked before any replay.
            saved = record.get("body", {})
            resolution = saved.get("resolution", params["resolution"])
            sampling = saved.get("sampling_mode", params["sampling_mode"])
        else:
            result.append(job)
            continue
        effective = dict(params, resolution=resolution, sampling_mode=sampling)
        sig = speech_plan.signature([effective, [h for _, h in images]])
        result.append((name, effective, images, sig))
    return result


def run(client, jobs, title=None, retake=None, hold=False, segments=None):
    segments = segments or []
    if not jobs and not segments:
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
    state["schema"] = 3
    jobs = selected(jobs, retake)
    if retake:
        for name, _, _, sig in jobs:
            old = records.get(name)
            if not old or not old.get("shot_id"):
                raise Error(
                    f"{name} 请先确认原镜头回执，未确认请求用普通 --submit 恢复"
                )
            history = old.get("history", []) + [
                {k: v for k, v in old.items() if k != "history"}
            ]
            records[name] = dict(
                shot_name=old["shot_name"],
                target=old["shot_id"],
                signature=sig,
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
    pending_names = {j[0] for j in pending}
    audio_pending = []
    new_segments = []
    for segment in segments:
        saved = state.get("narrations", {}).get(speech_plan.signature(segment), {})
        if pending_names.isdisjoint(segment["shots"]):
            body = speech_plan.segment_body(segment, state)
            if saved and saved.get("body") != body:
                raise Error("配音镜头与历史回执不匹配")
        if not saved.get("narration_id"):
            for previous in state.get("narrations", {}).values():
                if (
                    previous is not saved
                    and previous.get("status") == "pending"
                    and (
                        set(previous["shots"]).intersection(segment["shots"])
                        or set(previous["body"]["line_ids"]).intersection(
                            segment["line_ids"]
                        )
                    )
                ):
                    raise Error("配音回执待确认，请先使用原台词和声音版本恢复")
            audio_pending.append(segment)
            if not saved or saved.get("status") == "rejected":
                new_segments.append(segment)
    if pending or audio_pending:
        client.ready()
        features = client.features()
        new_videos = [
            j
            for j in pending
            if "body" not in records.get(j[0], {}) or records[j[0]].get("http_status")
        ]
        speech_plan.check_roles(client, features, new_videos, new_segments)
        # Flash tiers hand off to the batch queue. Keep the route of an existing
        # project so retries continue to use the original request IDs.
        batch = hold or any(p.get("sampling_mode", "").startswith("flash") for _, p, _, _ in jobs)
        route = state.setdefault("route", "video-intakes" if batch else "videos")
        if pending and hold and route != "video-intakes":
            raise Error("现有项目使用直接提交")
        if pending and route == "video-intakes" and not features.get("video_intake"):
            raise Error("工坊未启用托管")
        if not features.get("shot_meta") and any("shot_meta" in i[1] for i in pending):
            print("旧工坊：镜头备注仅保留本地")
        if (
            pending
            and route == "video-intakes"
            and any("body" not in r and "request_id" in r for r in records.values())
        ):
            raise Error("请先直接续交旧版请求")
        speech_plan.prepare_lines(client,state,pending,features)
        save_json(STATE, state)
        for item in pending:
            try:
                send_shot(client, state, item, features, route)
            except (
                Error,
                KeyError,
                ValueError,
                OSError,
                TypeError,
                http.client.HTTPException,
            ) as exc:
                receipt(state)
                raise Error(
                    f"{item[0]} 未取得有效回执，已确认项保留。后续镜头和配音请原样续交。{exc}"
                ) from exc
            print(item[0], "已受理", flush=True)
        for segment in audio_pending:
            try:
                speech_plan.send_segment(client, state, STATE, segment)
            except (
                Error,
                KeyError,
                ValueError,
                OSError,
                TypeError,
                http.client.HTTPException,
            ) as exc:
                receipt(state)
                raise Error(
                    f"配音 {','.join(segment['line_ids'])} 未取得有效回执，保留已受理视频，原样续交配音。{exc}"
                ) from exc
    print(
        f"已取得 {len(jobs)} 个分镜回执，其中 {len(jobs) - len(pending)} 个复用本地记录。"
    )
    if segments:
        print(
            f"独立配音 {len(segments)} 段，其中 {len(segments) - len(audio_pending)} 段复用本地记录。"
        )
    receipt(state)
    print("回执交接结束。请在工坊批量任务中查看进度与效果，客户端不等待生成。")


def initialize():
    from plan import init_brief

    for folder in ("ref", "frames", "prompts"):
        Path(folder).mkdir(exist_ok=True)
    init_brief()
    files = {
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
    action.add_argument("--preview-prompts", action="store_true", help="选镜前导出逐镜完整提示词，允许参考图待制作")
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
    action.add_argument(
        "--voices", action="store_true", help="列出可用的 LAN 声音角色和版本"
    )
    parser.add_argument(
        "--speech", type=Path, help="在本地视觉清单上应用独立声音计划 JSON"
    )
    parser.add_argument(
        "--narration-only",
        action="store_true",
        help="只为已受理镜头生成配音，不投递视频",
    )
    parser.add_argument("--shots", help="选定镜号 S01,S03 或 all")
    parser.add_argument("--generation", choices=GENERATION, help=GENERATION_CHOICE)
    parser.add_argument("--retake", help="指定已有镜号重拍，英文逗号分隔")
    parser.add_argument("--hold", action="store_true")
    parser.add_argument("--project-name", help="首次提交指定的工坊项目名称，续接可省略")
    parser.add_argument(
        "--no-wait", action="store_true", help=argparse.SUPPRESS
    )  # old CLI compatibility
    parser.add_argument("--v4-voices", nargs="?", const="", help="按中文名、原名或编号查 V4 样音")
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
    if args.v4_voices is not None:
        client = Client(*configuration())
        aliases = json.loads((Path(__file__).resolve().parents[1] / "references/v4-aliases.json").read_text(encoding="utf-8"))
        conn = http.client.HTTPConnection(client.host, client.port, timeout=15)
        try:
            conn.request("GET", "/api/vieneu-v4/catalog")
            resp = conn.getresponse()
            if resp.status != 200:
                raise Error(f"V4 目录读取失败 HTTP {resp.status}")
            catalog = json.loads(resp.read())["voices"]
        finally:
            conn.close()
        query = args.v4_voices.strip().casefold()
        hits, exact = [], []
        for v in catalog:
            identity = v["id"]
            alias = aliases.get(identity, "")
            keys = [x.casefold() for x in (identity, alias, v["name"])]
            if any(query in x for x in keys):
                row = dict(alias=alias, name=v["name"], v4_id=identity, gender=v["gender"],
                           region=v["region"], style=v["style"],
                           preview=client.origin+"/api/vieneu-v4/samples/"+identity if v.get("preview_url") else None)
                hits.append(row)
                if query and query in keys:
                    exact.append(row)
        print(json.dumps(dict(source="V4", samples=exact or hits), ensure_ascii=False, indent=2))
        return
    if args.voices:
        client = Client(*configuration())
        if not client.features().get("voices"):
            raise Error("工坊未开启声音角色列表")
        print(json.dumps(client.voices(), ensure_ascii=False, indent=2))
        return
    if args.narration_only and args.generation:
        raise Error("仅配音不需要视频生成档位")
    if args.narration_only and args.retake:
        raise Error("--narration-only 不能与 --retake 一起使用")
    if args.preview_prompts and args.narration_only:
        raise Error("仅配音任务不生成视频提示词")
    from plan import guard, read

    if args.narration_only:
        if not STATE.exists():
            raise Error("配音需要已确认的工坊项目和镜头回执")
        plan = read("plan.json") if Path("plan.json").exists() else {}
        source = speech_plan.existing_shots(read(STATE))
    else:
        if args.preview_prompts:
            plan = read("plan.json") if Path("plan.json").exists() else {}
        else:
            plan = guard(args.manifest) or {}
        subset = args.retake or (args.shots if args.shots != "all" else None)
        selected_ids = {s.strip() for s in subset.split(",")} if subset else None
        source = manifest(args.manifest, preview=args.preview_prompts, selected_ids=selected_ids)
    if args.speech is not None:
        plan = read(local_file(str(args.speech)))
        if not isinstance(plan, dict) or set(plan) != speech_plan.KEYS:
            raise Error("--speech 文件需包含且仅包含 speech、lines、shot_speech")
    jobs, segments = speech_plan.compile_plan(plan, source, args.narration_only)
    if args.shots and (args.retake or args.narration_only):
        raise Error("--shots 与重拍、仅旁白互斥")
    if not args.retake and not args.narration_only:
        chosen = shot_selection([j[0] for j in jobs], args.shots, args.submit)
        jobs = [j for j in jobs if j[0] in chosen]
        if args.shots and args.shots != "all":
            segments = [s for s in segments if set(s["shots"]) <= chosen]
    jobs = selected(jobs, args.retake)
    records = {}
    if args.submit and not args.retake and jobs and STATE.exists():
        records = read(STATE).get("shots", {})
    jobs = apply_generation(jobs, args.generation, submit=args.submit, records=records)
    if records:
        jobs = [speech_plan.resume_prompt(j, records.get(j[0])) for j in jobs]
    if args.preview_prompts or args.submit:
        review_prompts(((name, p) for name, p, _, _ in jobs), preview=args.preview_prompts)
    if args.preview_prompts:
        if not args.generation and any(p.get("sampling_mode", "").startswith("flash") for _, p, _, _ in jobs):
            print(GENERATION_CHOICE)
        print("提示词预览完成。确认生成方式和镜号后再校验图片和提交参数。")
        return
    if args.retake:
        segments = [
            s for s in segments if set(s["shots"]).intersection(args.retake.split(","))
        ]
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
            json.dumps(params["voice_binding"], ensure_ascii=False)
            if "voice_binding" in params
            else "",
        )
    for group in segments:
        print(
            "独立配音",
            ",".join(group["shots"]),
            group["voice_id"],
            "v" + str(group["voice_version"]),
            group["language"],
            group["target_ms"],
            "ms",
        )
    print(
        "视频候选",
        sum(j[1]["count"] for j in jobs),
        "独立配音",
        len(segments),
        "已确认项自动复用",
    )
    if not args.submit:
        print(f"仅本地校验，{len(jobs)} 个生成镜头，未连接工坊。加 --submit 推送。")
        return
    if jobs or segments:
        with lock(ROOT):
            try:
                run(
                    Client(*configuration()),
                    jobs,
                    args.project_name,
                    args.retake,
                    args.hold,
                    segments,
                )
            finally:
                if STATE.exists():
                    from plan import report

                    report(json.loads(STATE.read_text()), jobs, segments)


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
