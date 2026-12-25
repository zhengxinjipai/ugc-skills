# H3 引擎、分辨率与选镜

本地工坊 1.51.1 的 Flash 模型为 hancheng-ai/HyperFlow-H3-Flash-REF2VA-MLX-Serve-8bit。接口按 mode 和 sampling_mode 路由，模型精度由采样方案决定。每镜默认 1 条，可明确指定 1–5 条。

## 选档后投递

逐镜完整展示[中文详细提示词](shooting.md)后，在 Codex 里等用户明确选择。普通 Flash 视频没有预选档位。单镜也要选档，多镜还要选镜号。可以一次回复「快速测试 S01、S03」或「标准生成 全部」。缺哪一项就问哪一项。只保留提示词时直接结束。

| 本轮选择 | 分辨率 | 采样方案 | Mac / Linux | Win11 |
|---|---|---|---|---|
| 快速测试 | 320P | HyperFlow Flash 8bit 4 步（flash4） | `--generation quick` | `-Generation quick` |
| 标准生成 | 768P | HyperFlow Flash 8bit 8 步（flash8） | `--generation standard` | `-Generation standard` |

档位只覆盖选中镜头实际请求的 resolution 和 sampling_mode，提示词、参考素材、时长、声音和候选数保持原设置。模板中的 768P 或旧试片的 480P 不是选择记录。不要用制作预算 preset、性能字段 profile 或 turbo_steps 代替。预览不要求选档。选档后用同样的参数校验和提交。

以下命令假设用户选了快速测试 S01、S03 且已授权投递。选择标准生成时将两条命令中的 quick 都换成 standard。单镜省略镜号参数，明确全部时用 all。

```sh
python3 "$S/h3.py" jobs.json --generation quick --shots S01,S03
python3 "$S/h3.py" jobs.json --generation quick --shots S01,S03 --hold --submit
```

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Check -Generation quick -Shots S01,S03
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Submit -Generation quick -Shots S01,S03 -Project "试片"
```

固定口播在两条命令中都加 `--speech speech.json` 或 `-Speech`。Windows 交互直接调用脚本时给逗号列表加引号。普通新项目使用批量托管，最后一个选中镜头拿到回执即结束 Codex 任务，用户在工坊查看结果。queue_status 为 held 表示已托管待入队，queued 表示已入队。不要轮询或自动再投标准生成。

中断时原样续交，沿用已保存的回执和档位。快速测试后明确要求再生成标准版时，先确认之前的回执。Python 对已确认镜号使用 `--retake S01 --generation standard --submit` 追加候选，勿同时传 --shots。Windows 使用独立制作目录和新批次，仅复制要重拍的素材和计划，重新预览。原镜头与回执保持不变。

## 兼容模式

| 用途 | 模式 | 采样字段 |
|---|---|---|
| 单张或多张参考图、口播 | reference | flash4 快速测试，flash8 标准生成 |
| BF16 全参考 | reference | native50、ref_turbo8、ref_turbo4 |
| BF16 严格首帧或首尾帧 | image、frames | native30、turbo8、turbo6、turbo4 |
| 原生换人 | character_swap | 320P，5 秒，单独流程 |

单图默认作为参考图。要锁定首帧可指定 image 字段和 turbo8。首尾帧必须提供 last_image，省略采样时沿用兼容的 turbo4。Windows 原生入口每镜一张图。Flash 模型缺失时向用户报告。分辨率可选 320、480、704、768。旧值 720 映射为 704，1080 请求当前画幅原生上限。标准竖屏 704×1248 或 768×1344，横屏交换宽高。实际画布按 32 像素对齐。

旧版 4E 越南语等长修复固定 ref_turbo8，每镜每策略 1 条。仅明确需要时用 production_plan.py 或 Windows -Legacy4E -Speech。严格首尾帧、换人和 BF16 属于独立流程。两档都不能与这些模式混用，遇到冲突先让用户确认。未明确要求特殊模式时，单图和固定音色口播均走普通全参考。旧项目续交保留原入口。
