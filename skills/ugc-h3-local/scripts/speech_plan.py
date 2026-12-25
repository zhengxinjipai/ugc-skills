"""Compile explicit voice plans, bind roles, and resume independent narration requests."""

import hashlib
import json
import re
import uuid

from h3_client import Error, HTTPError, save_json, uid


FIELDS = {
    "language",
    "mode",
    "voice_id",
    "voice_version",
    "allow_reference",
    "per_line",
}
KEYS = {"speech", "lines", "shot_speech"}
MODES = ("native", "narration", "mute")
LANGUAGE_NAMES = {
    "vi": "越南语",
    "en": "英语",
    "zh": "中文",
    "ja": "日语",
    "ko": "韩语",
    "th": "泰语",
    "fr": "法语",
    "de": "德语",
    "es": "西班牙语",
    "id": "印度尼西亚语",
    "pt": "葡萄牙语",
}


def signature(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9]{1,64}", value)


def _voice(config):
    ident, version, language = (
        config.get(k) for k in ("voice_id", "voice_version", "language")
    )
    if (
        not isinstance(ident, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", ident)
        or type(version) is not int
        or version < 1
        or not isinstance(language, str)
        or not re.fullmatch("[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*", language)
    ):
        raise Error("请填写工坊角色编号、正整数版本及语言代码")
    return dict(voice_id=ident, voice_version=version, language=language)


def _native(name, params, files, role, line_ids, words, config):
    if config.get("allow_reference") is False:
        raise Error(f"{name} 固定音色口播需要允许参考图模式")
    if len(files) != 1 or params["mode"] not in ("image", "reference"):
        raise Error(f"{name} 固定音色口播仅支持单张参考图，不能锁定首尾帧或原生换人")
    if params["mode"] == "image":
        if config.get("allow_reference") is not True:
            raise Error(
                f"{name} 原生口播需全参考模式。允许首帧改为参考图时设置 allow_reference 为 true"
            )
        params.update(mode="reference", sampling_mode="ref_turbo8")
    visual = params["prompt"]
    if re.search(r"<\s*Audio\b", visual, re.I) or words in visual:
        raise Error(f"{name} 视觉提示词请移除已有音频引用或重复台词")
    language = role["language"]
    spoken = LANGUAGE_NAMES.get(language, language)
    prompt = (
        "<Picture 1> 中唯一的出镜人物直接对镜说话，嘴部清晰可见，口型与语音同步。"
        "<Audio 1> 仅作同一人的音色、口音和韵律参考，不复述参考录音。"
        f"仅用{spoken}说出本镜台词一次，不加词、不串入其他镜头的对白。保留轻微自然环境声。禁止背景音乐、旁白、其他人声和字幕。\n"
        f"{visual}\n台词 “{words}”"
    )
    if re.search(r"口罩|面罩|\bmask(?:ed)?\b", visual, re.I):
        prompt = prompt.replace(
            "嘴部清晰可见，口型与语音同步。",
            "保持参考图的面部遮挡状态，用眼神和轻微点头配合语气。",
            1,
        )
    if config.get("per_line"):
        if (
            config["per_line"] is not True
            or language != "vi"
            or not 3 <= params["duration"] <= 10
        ):
            raise Error("逐镜参考仅支持 3–10 秒越南语原生口播")
        params["_per_line"] = True
        prompt = prompt.replace(
            "仅作同一人的音色、口音和韵律参考，不复述参考录音。",
            "是本镜完整原话。人物依照这段音频的音色、发音和时序说一次，文字仅供核对，不再重读。表情自然，避免持续咧嘴笑。",
        )
    if len(prompt) > 6000:
        raise Error(f"{name} 加入台词后超过 6000 字符")
    meta = dict(
        params.get("shot_meta", {}),
        client_shot_id=name,
        language=language,
        line_ids=line_ids,
        dialogue=words,
        voice_intent=f"H3 原生口播 {role['voice_id']} v{role['voice_version']}",
    )
    if len(json.dumps(meta, ensure_ascii=False)) > 8192:
        raise Error(f"{name} 镜头备注超过 8192 字符")
    params.update(
        prompt=prompt,
        shot_meta=meta,
        audio=True,
        reference_audio_policy="use",
        voice_binding={k: role[k] for k in ("voice_id", "voice_version")},
    )


def compile_plan(data, jobs, only=False):
    """Keep visual jobs immutable. Narration revisions do not change video signatures."""
    if not isinstance(data, dict):
        raise Error("声音计划必须是 JSON 对象")
    if not KEYS.intersection(data) and not only:
        return jobs, []
    defaults = data.get("speech")
    if (
        not isinstance(defaults, dict)
        or set(defaults) - FIELDS - {"allow_fallback"}
        or defaults.get("mode") not in MODES
        or defaults.get("allow_fallback", False) is not False
    ):
        raise Error("声音计划需指定 native、narration 或 mute，不允许自动切换")
    lines, assignments = data.get("lines", []), data.get("shot_speech")
    if (
        not isinstance(lines, list)
        or not isinstance(assignments, list)
        or not assignments
    ):
        raise Error("lines 与 shot_speech 需为数组，请逐镜指定声音模式")
    text, by_shot = {}, {}
    for line in lines:
        if not isinstance(line, dict) or set(line) != {"id", "text"}:
            raise Error("每句仅填写 id 和 text")
        ident, words = line["id"], line["text"]
        if (
            not _id(ident)
            or ident in text
            or not isinstance(words, str)
            or not words.strip()
        ):
            raise Error("台词编号重复、无效或缺少目标台词")
        if (
            words.strip().startswith(("/", ".."))
            or "://" in words
            or any(ord(c) < 32 and c not in "\r\n\t" for c in words)
            or re.search(r"<\s*(Audio|Picture)\b", words, re.I)
        ):
            raise Error("台词不能包含路径、网址或模型引用")
        text[ident] = words.strip()
    for item in assignments:
        if not isinstance(item, dict) or set(item) - FIELDS - {
            "shot",
            "line_ids",
            "segment",
            "target_ms",
            "reason",
        }:
            raise Error("shot_speech 含有无效字段")
        name = item.get("shot")
        if not isinstance(name, str) or name in by_shot:
            raise Error("镜头声音计划重复或缺少镜号")
        by_shot[name] = item
    names = {job[0] for job in jobs}
    if set(by_shot) - names or (not only and names != set(by_shot)):
        raise Error("请逐一匹配生成镜头和 shot_speech，静音镜头明确写 mute")
    new, narrations, used = [], [], set()
    current = None
    for name, original, files, _ in jobs:
        if name not in by_shot:
            current = None
            continue
        item = by_shot[name]
        config = dict(defaults, **item)
        mode = config["mode"]
        if mode not in MODES or (only and mode != "narration"):
            raise Error(f"{name} 模式无效，单独配音时仅列 narration 镜头")
        if type(config.get("allow_reference", False)) is not bool:
            raise Error("allow_reference 必须是布尔值")
        if mode != "narration" and ({"target_ms", "segment"} & set(item)):
            raise Error(f"{name} 仅独立配音允许 target_ms 或 segment")
        ids = item.get("line_ids", [])
        if (
            not isinstance(ids, list)
            or len(ids) > 100
            or any(not _id(k) or k not in text for k in ids)
            or len(set(ids)) != len(ids)
            or bool(ids) != (mode != "mute")
        ):
            raise Error(f"{name} 台词编号缺失、无效或与模式冲突")
        params = dict(original)
        if mode != "mute":
            role = _voice(config)
            if any(
                k in defaults and defaults[k] != role[k]
                for k in ("voice_id", "voice_version")
            ):
                if (
                    not isinstance(item.get("reason"), str)
                    or not item["reason"].strip()
                ):
                    raise Error(f"{name} 更换声音角色或版本须填写 reason")
                print(
                    name,
                    "使用指定声音覆盖",
                    role["voice_id"],
                    role["voice_version"],
                    item["reason"],
                )
        if mode == "native":
            words = " ".join(text[k] for k in ids)
            if len(words) > 4000 or used.intersection(ids):
                raise Error(f"{name} 原生台词过长或重复，跨镜旁白请用 narration")
            _native(name, params, files, role, ids, words, config)
        else:
            params["audio"] = False
            # Keep the mutable narration out of the immutable generation request.
            if "shot_meta" in params:
                params["shot_meta"] = {
                    k: v
                    for k, v in params["shot_meta"].items()
                    if k not in ("language", "line_ids", "dialogue", "voice_intent")
                }
        if mode == "narration":
            target = item.get("target_ms", original["duration"] * 1000)
            segment = item.get("segment", "")
            if (
                type(target) is not int
                or target <= 0
                or not isinstance(segment, str)
                or len(segment) > 80
            ):
                raise Error(f"{name} 配音时长或分段无效")
            if current != (role, segment):
                current = (role, segment)
                narrations.append(
                    dict(role, shots=[], line_ids=[], target_ms=0, count=1)
                )
            group = narrations[-1]
            for k in ids:
                if k not in used:
                    group["line_ids"].append(k)
                elif k not in group["line_ids"]:
                    raise Error(f"{name} 同一台词不能分属不同声音段")
            group["shots"].append(name)
            group["target_ms"] += target
        else:
            current = None
        used.update(ids)
        if not only:
            new.append(
                (name, params, files, signature([params, [h for _, h in files]]))
            )
    if used != set(text):
        raise Error("lines 含未分配的目标台词")
    for group in narrations:
        group["text"] = " ".join(text[k] for k in group["line_ids"])
        if group["target_ms"] > 86400000:
            raise Error("配音段目标时长超过 24 小时")
        if len(group["text"]) > 4000 or len(group["line_ids"]) > 200:
            raise Error("旁白段过长，请用 segment 明确分段")
    return new, narrations


def resume_prompt(job, record):
    """Keep prior Vietnamese requests byte-identical on an unchanged retry."""
    name, params, files, current = job
    if not record or current == record.get("signature") or "voice_binding" not in params:
        return job
    if params["shot_meta"]["language"] != "vi":
        return job
    old = dict(params, prompt=params["prompt"].replace(
        "仅用越南语说出", "仅用越南语（Vietnamese）说出", 1
    ))
    prior = signature([old, [h for _, h in files]])
    if prior == record.get("signature"):
        return name, old, files, prior
    return job


def check_roles(client, features, videos, segments):
    """Only new submissions need a published role. Exact replay uses its saved body."""
    required = [
        (p["voice_binding"], p["shot_meta"]["language"], "native")
        for _, p, _, _ in videos
        if "voice_binding" in p
    ]
    required.extend((s, s["language"], "narration") for s in segments)
    if not required:
        return
    capabilities = ["voices"]
    if any(mode == "native" for _, _, mode in required):
        capabilities.extend(["native_voice_binding", "shot_meta"])
    if segments:
        capabilities.append("narrations")
    for key in capabilities:
        if features.get(key) is not True:
            raise Error(f"工坊未开启 {key}，请核对版本和权限")
    voices = client.voices()
    for role, language, mode in required:
        matching = [
            v
            for v in voices
            if v["voice_id"] == role["voice_id"]
            and v["voice_version"] == role["voice_version"]
            and v["language"] == language
        ]
        if len(matching) != 1 or matching[0].get(mode) is not True:
            raise Error(
                f"工坊没有可用的 {role['voice_id']} v{role['voice_version']} {language} {mode} 角色"
            )


def existing_shots(state):
    """A narration-only edit needs no access to original images, clips or prompts."""
    shots = []
    for name, saved in state.get("shots", {}).items():
        if saved.get("shot_id"):
            duration = saved.get("body", {}).get("duration", 5)
            shots.append((name, {"duration": duration}, [], None))
    if not shots:
        raise Error("配音需要已确认的工坊项目和镜头回执")
    return shots


def segment_body(segment, state):
    refs = [state["shots"].get(name, {}).get("shot_id") for name in segment["shots"]]
    if not state.get("project_id") or not all(refs):
        raise Error("配音需要已确认的工坊项目和镜头回执")
    body = {k: v for k, v in segment.items() if k != "shots"}
    body.update(project_id=uid(state["project_id"]), shot_ids=[uid(k) for k in refs])
    return body


def send_segment(client, state, path, segment):
    records = state.setdefault("narrations", {})
    key = signature(segment)
    body = segment_body(segment, state)
    if key not in records:
        records[key] = dict(
            body=body,
            route="narrations",
            request_id=str(uuid.uuid4()),
            shots=segment["shots"],
            body_hash=signature(body),
        )
    rec = records[key]
    if (
        rec["body"] != body
        or rec["body_hash"] != signature(body)
        or rec["route"] != "narrations"
    ):
        raise Error("配音请求与原始版本冲突")
    if rec.get("narration_id"):
        return
    rec["status"] = "pending"
    save_json(path, state)
    try:
        result = client.submit(body, rec["request_id"], rec["route"])
    except HTTPError as exc:
        if exc.rejected:
            rec["status"] = "rejected"
            rec["http_status"] = exc.status
            save_json(path, state)
        raise
    status = result.get("queue_status")
    ids = result.get("speech_job_ids")
    identity = uid(result.get("narration_id"))
    if (
        result.get("project_id") != body["project_id"]
        or not isinstance(ids, list)
        or len(ids) != body["count"]
        or len({uid(k) for k in ids}) != len(ids)
        or not isinstance(status, str)
        or not status
        or type(result.get("replayed")) is not bool
    ):
        raise Error("配音回执与请求不一致")
    if any(
        other is not rec
        and (
            other.get("narration_id") == identity
            or set(other.get("speech_job_ids", [])).intersection(ids)
        )
        for other in records.values()
    ):
        raise Error("工坊返回重复的配音编号")
    rec.update(
        status="received",
        narration_id=identity,
        speech_job_ids=ids,
        queue_status=status,
        replayed=result["replayed"],
    )
    rec.pop("http_status", None)
    save_json(path, state)


def prepare_lines(client, state, pending, features):
    """Resolve short CPU references before the first GPU submission."""
    import time

    waiting = {}
    for shot, params, _, _ in pending:
        if not params.pop("_per_line", False):
            continue
        previous = state["shots"].get(shot, {}).get("body")
        if previous:
            params["voice_binding"] = previous["voice_binding"]
            continue
        if not features.get("dialogue"):
            raise Error("工坊未开启逐镜音频参考")
        meta = params["shot_meta"]
        body = dict(
            params["voice_binding"],
            project_key=state["project_key"],
            shot=shot,
            language=meta["language"],
            text=meta["dialogue"],
            line_ids=meta["line_ids"],
            duration=params["duration"],
        )
        waiting[shot] = (params, body)
    problems = []
    deadline = time.monotonic() + 90
    while waiting:
        for shot, (params, body) in list(waiting.items()):
            result = client.submit(body, None, "dialogue")
            status = result.get("status")
            if status in ("queued", "running"):
                continue
            del waiting[shot]
            sec = result.get("seconds", 0)
            if (
                status != "completed"
                or not max(2, body["duration"] * 0.7) <= sec <= body["duration"] * 0.9
            ):
                problems.append(
                    f"{shot} 音频 {sec}s {status}，请调整至镜头时长 70–90% 或检查声音任务"
                )
                continue
            params["voice_binding"] = dict(
                params["voice_binding"], line_job_id=uid(result["job_id"])
            )
            print(shot, "逐镜音频", sec, "秒", result["job_id"], flush=True)
        if waiting:
            if time.monotonic() > deadline:
                raise Error("CPU 口播仍在排队，未交视频，原命令可复用已生成的声音")
            time.sleep(2)
    if problems:
        raise Error("；".join(problems))
