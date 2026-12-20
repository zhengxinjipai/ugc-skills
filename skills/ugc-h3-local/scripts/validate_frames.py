"""Record explicit visual reviews and compile a checked plan."""

import argparse
import uuid
from pathlib import Path

from h3 import ROOT, manifest, shot
from h3_client import lock, save_json
from speech_plan import compile_plan
from plan import fingerprint, read


def review(p):
    from h3 import local_file
    from PIL import Image, ImageDraw, ImageOps

    out = Path("analysis")
    out.mkdir(exist_ok=True)
    for s in p["shots"]:
        j = s["job"]
        if (
            not j["id"].isalnum()
            and not j["id"].replace("-", "").replace("_", "").isalnum()
        ):
            raise ValueError("镜号无效")
        files = s.get("masters", []) + (
            j.get("references")
            or [j[k] for k in ("image", "last_image", "character") if k in j]
        )
        if not 1 <= len(files) <= 16:
            raise ValueError("对照图数量应在 1–16")
        sheet = Image.new(
            "RGB", (400 * min(3, len(files)), 460 * ((len(files) + 2) // 3)), "#15242b"
        )
        for i, f in enumerate(files):
            x, y = (i % 3) * 400, (i // 3) * 460
            with Image.open(local_file(f)) as original:
                im = ImageOps.exif_transpose(original)
                im.thumbnail((394, 430))
                sheet.paste(im, (x + (400 - im.width) // 2, y + 24))
            ImageDraw.Draw(sheet).text(
                (x + 8, y + 4),
                f"{j['id']}  {i + 1} "
                + ("MASTER" if i < len(s.get("masters", [])) else "INPUT"),
                fill="white",
            )
        sheet.save(out / ("review-" + j["id"] + ".jpg"), quality=93)
    print("对照图已保存到 analysis/review-*.jpg")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("plan", type=Path)
    a.add_argument("--approve", help="逗号分隔已经对照实物审核通过的镜号")
    a.add_argument("--new-round", action="store_true")
    a.add_argument("--compile", type=Path)
    a.add_argument("--review-sheet", action="store_true")
    args = a.parse_args()
    if args.plan != Path("plan.json"):
        a.error("请在项目目录使用 plan.json")
    with lock(ROOT):
        p = read(args.plan)
        if args.review_sheet:
            review(p)
            return
        if args.new_round:
            if args.approve or args.compile:
                a.error("重绘须先完成再审核")
            p["round"] = uuid.uuid4().hex[:12]
            dest = Path("ref") / p["round"]
            dest.mkdir(parents=True)
            for s in p["shots"]:
                p.setdefault("previous", []).extend(s.pop("approved", [[]])[0])
            save_json(args.plan, p)
            print("新图保存位置", dest)
            return
        rows = []
        for s in p["shots"]:
            j = s["job"]
            if args.approve and j["id"] in args.approve.split(","):
                shot(j)
                s["approved"] = fingerprint(p, s)
            if args.compile and fingerprint(p, s) != s.get("approved"):
                a.error(j["id"] + " 未审核或素材已变化")
            rows.append(j)
        save_json(args.plan, p)
        if args.compile:
            tmp = ROOT / "validated.json"
            save_json(tmp, rows)
            compile_plan(p, manifest(tmp))
            if args.compile != Path("jobs.json"):
                a.error("仅可输出 jobs.json")
            save_json(args.compile, rows)
            print("已校验", len(rows), "镜")


if __name__ == "__main__":
    main()
