"""Managed 4E delivery. Only intake receipts cross the handoff boundary."""

import argparse, json, uuid
from pathlib import Path
import h3, plan, speech_plan
from h3_client import Client, Error, configuration, lock, save_json, uid

STATE = h3.ROOT / "production-v1.json"
MODES = ("text_audio", "audio_led")


def compile_batch(jobs, speech, recipe, existing, *, preview=False):
    if not isinstance(recipe, dict) or set(recipe) - {
        "shots",
        "strategies",
        "resolution",
        "seed",
        "repair",
    }:
        raise Error("请核对托管清单")
    modes = recipe.get("strategies", ["audio_led"])
    shots = recipe.get("shots")
    if not isinstance(shots, dict) or not shots or set(shots) - {x[0] for x in jobs}:
        raise Error("请在 shots 指定有效镜号")
    if (
        not isinstance(modes, list)
        or not modes
        or not all(m in MODES for m in modes)
        or len(set(modes)) != len(modes)
    ):
        raise Error("托管策略无效")
    if type(recipe.get("repair", True)) != bool:
        raise Error("repair 必须明确开关")
    compiled, _ = speech_plan.compile_plan(speech, jobs)
    bound = {j[0]: j[1] for j in compiled}
    batch = []
    for name, p, images, _ in jobs:
        if name not in shots:
            continue
        v = bound[name]
        item = shots[name]
        if not isinstance(item, dict) or set(item) - {"box", "actions", "seed", "take"}:
            raise Error("镜头设置无效")
        if not v.get("_per_line") or p["count"] != 1 or len(images) != 1:
            raise Error("4E 要求越南语逐镜口播，单张审核图，每策略一个候选")
        shot_id = existing.get(name, {}).get("shot_id")
        if not shot_id and (len(modes) > 1 or name in existing):
            raise Error("对照测试需要已确认的工坊镜头")
        image_seed = 0 if preview else int(images[0][1][:7], 16)
        seed = item.get("seed", recipe.get("seed", p.get("seed", image_seed)))
        resolution = recipe.get("resolution", p["resolution"])
        if (
            type(seed) != int
            or seed not in range(2**31)
            or type(resolution) != int
            or resolution not in (320, 480, 704, 720, 768, 1080)
        ):
            raise Error("分辨率或种子无效")
        box = item.get("box")
        if box is not None and (
            not isinstance(box, list)
            or len(box) != 4
            or not all(type(k) in (float, int) and 0 <= k <= 1 for k in box)
            or min(box[2:]) < 0.03
            or box[0] + box[2] > 1
            or box[1] + box[3] > 1
        ):
            raise Error("商品框超出图像或尺寸无效")
        actions = item.get("actions", "")
        if not isinstance(actions, str) or len(actions) > 1200:
            raise Error("动作时间表无效")
        prompt = p["prompt"] + "\n" + actions if actions else p["prompt"]
        if (
            len(prompt) > 4800
            or v["shot_meta"]["dialogue"] in prompt
            or "<Audio" in prompt
        ):
            raise Error("动作不能重复台词或声音引用")
        for mode in modes:
            data = dict(
                shot_meta=dict(
                    v["shot_meta"], take_id=str(item.get("take", "4E")) + "-" + mode
                ),
                voice_binding=v["voice_binding"],
                strategy=mode,
                seed=seed,
                resolution=resolution,
                duration=p["duration"],
                prompt=prompt,
                repair=recipe.get("repair", True),
                box=box,
            )
            if shot_id:
                data.update(shot_id=uid(shot_id))
            else:
                data.update(shot_name=p["shot_name"])
            batch.append((name, data, images[0]))
    return batch


def deliver(client, state, batch):
    if client.base != state["base_url"]:
        raise Error("工坊地址改变，已停止")
    features = client.features()
    if not features.get("production"):
        raise Error("请启用工坊 4E 托管")
    expected = uuid.uuid5(
        uuid.NAMESPACE_URL, "studio:lan:key:" + state["project_key"]
    ).hex
    if state.get("project_id", expected) != expected:
        raise Error("项目与历史回执不一致")
    for name, params, (path, digest) in batch:
        if digest not in state["assets"]:
            key = state.setdefault("uploads", {}).setdefault(digest, str(uuid.uuid4()))
            save_json(STATE, state)
            state["assets"][digest] = client.upload(
                path,
                "UGC-4E-" + digest[:10],
                digest,
                "object",
                state["project_key"],
                key,
            )
        body = dict(
            params,
            project_key=state["project_key"],
            project_name=state["title"],
            reference_ids=[uid(state["assets"][digest])],
        )
        signature = speech_plan.signature(body)
        record = state.setdefault("requests", {}).setdefault(
            signature, dict(body=body, key=str(uuid.uuid4()))
        )
        if record["body"] != body:
            raise Error("托管回执冲突")
        if "receipt" not in record:
            save_json(STATE, state)
            receipt = client.submit(body, record["key"], "ugc-intakes")
            if (
                uid(receipt["id"])
                != uuid.uuid5(uuid.UUID(record["key"]), "ugc-production-v1").hex
                or receipt.get("project_id") != expected
                or receipt.get("strategy") != params["strategy"]
                or receipt.get("shot") != name
                or receipt.get("state")
                not in ("accepted", "audio", "ready", "capacity", "submitted", "review")
            ):
                raise Error("未能验证托管回执，请原样续交")
            record["receipt"] = receipt
            save_json(STATE, state)
        receipt = record["receipt"]
        print(name, params["strategy"], receipt["id"], receipt["state"])
        lines = [
            "# 4E 托管回执",
            state["title"],
            expected,
            "以下为受理时的快照。请在工坊批量任务中查看实际进度。",
        ]
        for request in state["requests"].values():
            req = request["body"]
            r = request.get("receipt", {})
            lines.append(
                " · ".join(
                    [
                        req["shot_meta"]["client_shot_id"],
                        req["strategy"],
                        str(req["resolution"]) + "P",
                        r.get("id", "待确认"),
                        r.get("state", ""),
                    ]
                )
            )
        Path("handoff-4e.md").write_text("\n\n".join(lines) + "\n", encoding="utf8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--speech", required=True)
    ap.add_argument("--recipe", required=True)
    ap.add_argument("--shots")
    ap.add_argument("--project-name")
    action = ap.add_mutually_exclusive_group()
    action.add_argument("--submit", action="store_true")
    action.add_argument("--preview-prompts", action="store_true")
    args = ap.parse_args()
    with lock(h3.ROOT):
        path = Path("jobs.json")
        if not args.preview_prompts:
            plan.guard(path)
        recipe = json.loads(h3.local_file(args.recipe).read_text())
        if not isinstance(recipe, dict) or not isinstance(recipe.get("shots"), dict):
            raise Error("请在 shots 指定有效镜号")
        chosen = h3.shot_selection(list(recipe["shots"]), args.shots, args.submit)
        jobs = h3.manifest(path, preview=args.preview_prompts, selected_ids=chosen)
        recipe["shots"] = {key: recipe["shots"][key] for key in chosen}
        primary = json.loads(h3.STATE.read_text()) if h3.STATE.exists() else {}
        batch = compile_batch(
            jobs,
            json.loads(h3.local_file(args.speech).read_text()),
            recipe,
            primary.get("shots", {}),
            preview=args.preview_prompts,
        )
        print("4E 固定采样 ref_turbo8，Flash 请使用 h3.py --hold")
        if args.preview_prompts or args.submit:
            prompts = {name: data for name, data, _ in batch}
            h3.review_prompts(prompts.items(), preview=args.preview_prompts)
        if args.preview_prompts:
            print("以上为托管请求的原文与独立台词。工坊接单后按实际音频补充时序。")
            return
        for name, data, _ in batch:
            print(
                name,
                data["strategy"],
                data["resolution"],
                "P",
                data["duration"],
                "s",
                data["seed"],
            )
        print("H3 候选", len(batch), "GPU 自动重试 0")
        if not args.submit:
            return
        client = Client(*configuration())
        if STATE.exists():
            state = json.loads(STATE.read_text())
        elif primary:
            state = {
                k: primary[k]
                for k in ("base_url", "project_key", "title", "assets", "project_id")
            }
        else:
            state = h3.new_state(client, args.project_name)
        if primary and primary["project_key"] != state["project_key"]:
            raise Error("项目键不符")
        if args.project_name and args.project_name != state["title"]:
            raise Error("项目名称与回执不符")
        deliver(client, state, batch)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, TypeError, KeyError, Error) as exc:
        raise SystemExit(str(exc))
