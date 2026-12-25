# 旧版 4E · 固定 ref_turbo8 · 4E 口播托管

逐镜直接展示[中文详细提示词](shooting.md#展示与复制)，不展示简版。本页为独立的旧版 4E 流程，不能使用两档 Flash 采样。普通全参考请按[生成方式与选镜](engine.md)操作。

[设备安装与 1.50.1 双版本选片](start.md) · [充气枕实测模板](pillow.md)

工坊 1.50 支持越南语 VieNeu 双用途角色。沿用审核后的 jobs.json、[4D 声音计划](speech.md)与已授权角色。每个目标镜头使用一张图、native、per_line、3–10 秒。首次从单首帧切换时明确 allow_reference。先按商品功能重排动作、确认台词，避免复制原片中与商品不符的动作。避免用一次按压暗示立即充满。把动作放在实际说明附近，留出手部和商品移动余量。商品框覆盖完整目标，用左上角横纵坐标、宽、高的归一化数值表示。运动模糊、遮挡或出框时需人工核对。

## 先核对选声结果

从 Codex 已确认的声音计划读取角色与版本。逐镜核对说话人、角色版本、语言与台词编号。只有录音参考时走[普通原生口播](speech.md)，无需创建 4E 托管任务。VieNeu V4 云端生成的任务号不能填入 voice_id。只做商品展示的无声镜头按普通视频路线处理。

## 制作清单

每次仅列要制作的镜头。下方示例为 480P 单镜测试。均衡制作可填写 720。要求原生 768P 时在托管清单顶层填写 `"resolution": 768`，该值会覆盖逐镜分辨率。每镜每策略一个候选，共享同一参考和种子。repair 允许工坊另存一个 CPU 原始台词替换版，原片保留。不开启自动 GPU 重拍。

```json
{
  "strategies": ["audio_led"],
  "resolution": 480,
  "seed": 27,
  "repair": true,
  "shots": {
    "S01": {
      "box": [0.12, 0.74, 0.58, 0.16],
      "actions": "先提问，约2秒看向圆泵，3秒按压，松手后闭口。",
      "take": "trial1"
    }
  }
}
```

已有工坊镜号的对照实验使用 ["text_audio","audio_led"]。A 把台词编入 H3 提示，B 将台词留在审核记录，模型按音频发声。声音不合格会标记待复核。相同请求使用相同托管编号，断线后保持清单内容原样续交。只有明确加拍才更换 take。新项目没有既有镜号时每镜只提交一个策略。不要把单次托管受理当成生成成功。

```sh
python3 "$S/production_plan.py" --speech speech.json --recipe production.json
python3 "$S/production_plan.py" --speech speech.json --recipe production.json --shots S01 --submit
```

首次可加 --project-name。保留 .ugc-h3/production-v1.json 和 handoff-4e.md。回执后退出，工坊批量任务的「UGC 托管与质检」显示声音时长、视频进度、转写差异、商品边缘、嘴部运动和替换候选。嘴部与声音相关性只能筛查整体时序，不能验证音素。替换音轨会移除原片的全部声音，须人工试听并选用。对照通过后才考虑提交其余镜头和正式分辨率。
