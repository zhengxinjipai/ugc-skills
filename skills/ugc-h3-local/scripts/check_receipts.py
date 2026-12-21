"""Read one snapshot of 4E receipts, only when explicitly requested."""
import argparse
import json
from pathlib import Path
from h3_client import Client, Error, configuration, uid

LABELS = dict(accepted="工坊已受理", audio="准备台词", ready="待提交视频",
              capacity="等待容量", review="待复核", submitted="已交视频队列",
              cancelled="已取消")


def inspect(client, state, quality=False):
    if state["base_url"] != client.base:
        raise Error("工坊地址与原回执不一致")
    print(state["title"])
    for record in state["requests"].values():
        data = record["body"]
        shot = data["shot_meta"]["client_shot_id"]
        if not record.get("receipt"):
            print(shot, "本地缺少回执，请按原参数续交")
            continue
        receipt = record["receipt"]
        key = uid(receipt["id"])
        try:
            item = client.intake_status(key)
            if (item["id"] != key or item["shot"] != shot
                    or item["strategy"] != data["strategy"]
                    or item["project_id"] != uid(receipt["project_id"])):
                raise Error("项目、镜头或托管编号不一致")
            video = item.get("receipt") or {}
            print(shot, data["strategy"], key, LABELS.get(item["state"], item["state"]),
                  item.get("reason", ""))
            for identity in video.get("job_ids", []):
                print("  视频任务", uid(identity))
                if quality:
                    report = client.quality(identity)
                    if report.get("pending"):
                        print("  暂无质检结果")
                        continue
                    print("  原片", "、".join(report.get("flags", [])) or "未标记异常")
                    if report.get("repair"):
                        print("  修复音轨", uid(report["repair"]["job_id"]), "与原片共用画面")
        except (Error, OSError, ValueError, KeyError, TypeError) as exc:
            print(shot, key, "查询失败", exc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quality", action="store_true", help="同时查原片质检与修复版编号")
    args = parser.parse_args()
    try:
        path = Path(".ugc-h3/production-v1.json")
        inspect(Client(*configuration()), json.loads(path.read_text(encoding="utf8")), args.quality)
    except (Error, OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(str(exc))
