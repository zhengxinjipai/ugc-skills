# 旧版 4E · 固定 ref_turbo8 · 实操案例 · 灰色充气枕 20 秒越南语口播

多镜头先展示提示词，请用户选择要生成的镜号。默认 768P、flash8、每镜 1 条。[选镜参数与引擎兼容说明](engine.md)

**Windows 11 请直接使用[原生安装与调用教程](windows.md)**。复制技能文件夹即可。Windows 只使用系统自带 Windows PowerShell 和 scripts/h3-win.ps1，跳过下文所有 Python、Shell 安装和运行步骤，不要求安装 WSL 或任何额外程序。

这个案例复用了实测台词和动作计划。只提供文字模板，不分发真人素材、声音样本、工坊标识或凭据。需要两张已审核竖图和自己的已授权角色。其他商品需按真实功能改写台词及动作。

| 时间 | 画面与文案意图 | 验收重点 |
|---|---|---|
| 0–10 秒 | 同一位成年女性对镜询问旅行带枕头是否占空间，展示折叠形态，演示按泵 | 手掌落在圆泵上，按压后松手，不暗示一次充满 |
| 10–20 秒 | 切到充气后的枕头，介绍内置泵和折叠收纳，以旅行提问结尾 | 泵和两侧轮廓完整，嘴部无遮挡，语音不重复 |

完整越南语台词在[声音计划](pillow/speech.json)，逐镜完整画面和动作时间轴在[镜头清单](pillow/jobs.json)，策略在[托管设置](pillow/recipe.json)。

## 给两镜选同一个声音

> 使用 $ugc-h3-local，列出已开放原生口播和旁白的越南语角色，等我按编号选择。把我确认的同一版本用于 S01 和 S02，检查两句台词时长，先不上传。

若使用自己的参考文件，先按[导入与授权](speech.md)发布角色。只有录音的角色可用普通 H3 原生口播，本例的 4E 逐句预制还需要相符的 VieNeu 合成配置。不要将样音文件名填进 voice_id。

## 离线练习

在空目录放入 S01.png 和 S02.png。前者是折叠枕，后者是充气枕，人物、服装与环境保持一致。模板只用于新目录，已有项目请勿覆盖原清单。

```sh
S="$HOME/.agents/skills/ugc-h3-local/scripts"
cp "$S"/../references/pillow/*.json .
python3 "$S/h3.py" --voices
```

把 speech.json 中 YOUR_APPROVED_VOICE_ID 和 voice_version 改成本工坊已授权的越南语 VieNeu 角色编号和版本。该角色需要 native 与 narration 均可用，商用前核对授权。jobs.json 中 audio=false 是基础画面设置，必须使用下方带声音计划的 4E 入口。不要把 jobs.json 单独提交给 h3.py。商品框依赖自己的图片，示例省略框，按[4E 说明](production.md)补充实际位置后才能做指定区域跟踪。

```sh
python3 "$S/production_plan.py" --recipe recipe.json --speech speech.json --preview-prompts
python3 "$S/production_plan.py" --recipe recipe.json --speech speech.json
```

预期出现 S01、S02，各 480P、10 秒，共两个候选，GPU 自动重试为零。离线校验不会校验服务器角色授权，也不会生成语音。

## 确认后才提交

```sh
python3 "$S/production_plan.py" --recipe recipe.json --speech speech.json --project-name "灰色充气枕 · 20秒试片" --shots S01 --submit
```

受理后在工坊查看。若第一镜转写误读、第二镜已入队，先备份 recipe.json，再让 Codex 只保留 recipe.shots 中的 S01，修改对应台词并同步清单，复查后续交。不要删 .ugc-h3。原版与修复版复用同一画面。若嘴形不合或商品被裁切，可人工插入商品特写，或用留白更大的参考图单镜重拍。此模板不自动剪辑或重建口型。

[返回局域网教程](start.md)
