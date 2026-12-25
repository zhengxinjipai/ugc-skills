# H3 引擎、分辨率与选镜

本地工坊 1.51.1 的 Flash 模型为 hancheng-ai/HyperFlow-H3-Flash-REF2VA-MLX-Serve-8bit。接口按 mode 和 sampling_mode 路由，模型精度由采样方案决定。Skill 默认 reference、flash8、resolution=768、count=1。仅指定其中一项时其余沿用默认。每镜可明确指定 1–5 条。

| 用途 | 模式 | 采样字段 |
|---|---|---|
| 单张或多张参考图、口播 | reference | flash8 默认，flash6、flash4 可选 |
| BF16 全参考 | reference | native50、ref_turbo8、ref_turbo4 |
| BF16 严格首帧或首尾帧 | image、frames | native30、turbo8、turbo6、turbo4 |
| 原生换人 | character_swap | 320P，5 秒，单独流程 |

单图默认作为参考图。要锁定首帧可指定 image 字段和 turbo8。首尾帧必须提供 last_image，省略采样时沿用兼容的 turbo4。Windows 原生入口每镜一张图。Flash 模型缺失时向用户报告。分辨率可选 320、480、704、768。旧值 720 映射为 704，1080 请求当前画幅原生上限。标准竖屏 704×1248 或 768×1344，横屏交换宽高。实际画布按 32 像素对齐。

提示词完成后问用户选哪些镜头，例「S01 开场 4 秒，S02 演示 5 秒，S03 收尾 3 秒。要生成哪几镜？」用户选择 S01 和 S03 时，示例如下。

```sh
python3 "$S/h3.py" jobs.json --shots S01,S03 --hold --submit
```

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Submit -Shots S01,S03 -Project "试片"
```

Windows PowerShell 交互调用脚本时用引号包住逗号列表。单镜无需选择参数。Mac 固定越南语口播另加 --speech speech.json，Windows 加 -Speech，口播时长 3–10 秒。音频预制通过后按所选采样提交。自动等长修复是工坊 4E 专用能力，服务器固定 ref_turbo8，每镜每策略 1 条。用户明确要求该方案时使用 production_plan.py 或 Windows -Legacy4E -Speech。若同时指定 Flash 和 4E 自动修复，说明冲突并询问选择。旧项目续交应保留原模式和参数。
