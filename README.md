# UGC Skills · H3 局域网分镜推送与 Muse

## 让带货镜头像手机实拍

H3 分镜默认交代谁在拍、手在做什么、商品何时看得最清楚。固定机位口播用视线和手部动作带出反应，手持跟拍可在人物移动后稍晚调整构图，商品特写保持结构清楚。跨镜复用人物和商品基准，默认候选数不变。

> 使用 $ugc-h3-local，按我的旅行枕实物图做两镜。第一镜固定手机，人物对镜用越南语解释圆泵。第二镜拿着充气后的枕头，问观众会不会带去旅行。保持出镜人、音色和圆泵方向一致。先让我选声音，再逐镜发完整提示词，暂不生成。

[实拍感控制与铁皮剪示例](skills/ugc-h3-local/references/shooting.md#手机实拍感) · [收纳镜头的生图与视频提示词](skills/ugc-h3-local/references/pillow.md#手持跟拍示例) · [本地拍摄记录](skills/ugc-h3-local/references/brief.md)

真实感设计借鉴了 Keane 的 [AI UGC Realism Skill](https://github.com/ESRHENG/ai-ugc-realism-skill)，按 H3 单图口播、固定音色和逐镜选片流程重新编写。无需另装参考项目。

## 看完中文详细提示词，选择生成方式和镜号

每镜直接用一个可复制的代码块展示中文详细提示词，跳过简版和概览表。外语口播保留指定语言的原话，拍摄说明用中文。制作目录中另存一份纯文本。可在选镜前核对商品比例、手指接触点、分秒动作、镜头运动、灯光和口播。只保留提示词也可以。[铁皮剪两镜示例与预览命令](skills/ugc-h3-local/references/shooting.md)

在制作目录运行 `python3 "$S/h3.py" jobs.json --preview-prompts`，Windows 用 `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Preview`。选镜稿保存在 `prompt-review/`。提交前脚本核对每个选中镜头的提示词，避免详细稿被换成短版。

展示完最后一镜，Codex 会让你选一种生成方式。单镜也要选，多镜可以同时指定范围。

| 生成方式 | 分辨率 | 采样 | 回复示例 |
|---|---|---|---|
| 快速测试 | 320P | HyperFlow Flash 8bit 4 步 | 快速测试 S01、S03 |
| 标准生成 | 768P | HyperFlow Flash 8bit 8 步 | 标准生成 全部 |

没有默认档位。每镜默认 1 条。未选档或多镜未选范围时不提交。快速测试保留完整提示词和声音，测试后不会自动再生成标准版。旧版 4E、严格首尾帧和人物替换有独立限制，见[生成方式与命令](skills/ugc-h3-local/references/engine.md)。

**批量任务受理即结束。** 工坊返回所选镜头的批次和任务编号后，Codex 报告「已入队」或「已托管，待入队」并结束本次任务。无需等待视频生成，后续进度与结果在工坊「批量任务」查看。

**Windows 11 请直接使用[原生安装与调用教程](skills/ugc-h3-local/references/windows.md)**。复制技能文件夹即可。Windows 只使用系统自带 Windows PowerShell 和 scripts/h3-win.ps1，跳过下文所有 Python、Shell 安装和运行步骤，不要求安装 WSL 或任何额外程序。

**[其他设备安装与使用教程](skills/ugc-h3-local/references/start.md)** · [20 秒充气枕模板](skills/ugc-h3-local/references/pillow.md) · [使用流程与四个实战案例](skills/ugc-h3-local/references/workflow.md) · [双镜 768P 示例清单](skills/ugc-h3-local/references/example-jobs.json)

[ugc-h3-local](skills/ugc-h3-local/SKILL.md) 让 Codex 拆解目标视频、查看关键帧、确认说话人与音色、编写每镜提示词，然后通过局域网视频 API v1 把选定的参考图和提示词推送到本地影音工坊的同一个 MiniMax H3 项目。**收到全部任务回执后，Codex 结束工作。** 用户登录工坊查看进度、挑选镜头并处理成片。

[新项目流程](skills/ugc-h3-local/references/creative.md) 支持本地 CPU 语音转写、ChatGPT 逐镜重绘审核、商品替换、原生换人、多候选和批量托管。新流程需 Pillow。

## VieNeu V4 越南语选声

内置 [670 个中文音色名](skills/ugc-h3-local/references/v4-aliases.json)，支持按中文名、越南语原名或官方编号查询。可用权限取决于所连接工坊发布的角色版本。安装时复制完整技能目录，保留 references 文件夹。

> 使用 $ugc-h3-local，拆镜后查找「缘河眉」，给我试听链接。核对工坊中同名的越南语角色，用于所有主持人口播镜头。先列出镜号和绑定版本，等我确认。

[查询、角色绑定与 4E 限制](skills/ugc-h3-local/references/speech.md)

## 拆完镜头，怎样选声音？

把目标视频和商品图放在同一个制作目录，在 Codex 中发送下面这段话。

> 使用 $ugc-h3-local，分析 reference.mp4，按镜号列出时间、动作、说话人、口播和旁白。保留 product.png 上的商品细节。拆镜后先让我选声，等我确认分镜和声音计划再提交。

| 在 Codex 里选择 | 接下来怎么做 |
|---|---|
| 导入声音参考文件 | 提供一段有使用权的 2–15 秒单人干声。导入工坊素材库后，由服务器本机发布为授权角色。 |
| 手动选择固定音色 | 从工坊开放的角色列表按编号选。确认语言、口音、版本和可用用途，同一说话人跨镜复用同一版本。 |
| 本次不加人声 | 跳过角色绑定与配音。要保留环境声或全片静音，请说明。 |

这是 Codex 对话中的选项。单独运行拆镜脚本只会生成分析文件。已指定音色、明确无声或断线续交时无需重新选择。[导入与授权步骤](skills/ugc-h3-local/references/speech.md) · [可复制的对话案例](skills/ugc-h3-local/references/workflow.md)

**找不到素材库里的音色？** 局域网角色列表只显示已发布且开放的角色。VieNeu V4 云端试听列表与 UGC 角色列表分开管理。选声不会自动调用付费合成。

## 局域网设备快速上手

[安装、连接、768P 分镜示例和故障排查](skills/ugc-h3-local/references/lan.md) · 每台电脑单独配置密钥，服务器统一生成和排队。普通分镜和 4E 托管都支持 768P。

## macOS 和 Linux 仅安装 H3 技能

[固定音色与独立配音](skills/ugc-h3-local/references/speech.md) 支持同一角色跨镜头原生对白、混合旁白与单独续交声音任务。用 `h3.py --voices` 查看工坊开放的声音版本。旧版无声清单继续可用。

```sh
npx skills add zhengxinjipai/ugc-skills -g --skill ugc-h3-local
```

工坊服务器需启用局域网视频 API v1。调用端需 Python 3.9+，自动拆镜另需 FFmpeg、FFprobe。按照[配置与清单手册](skills/ugc-h3-local/references/run.md) 在终端设置地址和密钥。HTTP 仅限可信内网。原有两个 Skill 和 Muse 补丁保持原样。

> 使用 $ugc-h3-local，拆解我提供的目标视频，先让我选声，再逐镜选取参考图并写提示词。经我确认后以「随行杯 · A」为项目名提交给工坊，返回项目名和提交回执即可。

[拍摄提示词](skills/ugc-h3-local/references/shooting.md) · [局域网接口、自动切镜与续交](skills/ugc-h3-local/references/run.md)

本仓库不含工坊服务端和模型。制作文件请放在仓库外或已忽略的 productions/ 目录中。旧版配音、剪辑脚本仅保留为独立工具，推送流程不会调用它们。离线测试运行 `uv run --with pillow python -m unittest discover -s tests -v`。

---

# Muse UGC Skills

中文 | [English](README.en.md)

一套用 Muse 做真人感 AI UGC 视频的 Agent Skills。装好后跟你的 Agent 说一句「我要做一条 UGC 视频」，它会从台词脚本开始，带你一步步做到成片。

带货广告、社媒起号、推广 App、品牌内容都能用。每一步都能在网页上手动做，不用配 API，熟了再换成自动。

配套文章：《用 Muse 免费做真人级 AI UGC 视频，完整工作流 + Skills 开源》，发在 X [@0xEcho99](https://x.com/0xEcho99)

## 里面有什么

| 部分 | 是什么 |
|---|---|
| 全流程引导 Skill（`skills/muse-ugc-video`） | 先做一步准备，再按 7 步带你走。每一步开头说清楚要做什么、要你给什么，做完拿给你看，你点头了才往下走。中途关掉也没关系，下次从停下的地方接着做 |
| 避坑清单 | 我做片子时踩过的坑，写成了规则放在对应的步骤里，Agent 生成前会先对照检查。目前主要覆盖「一个人在室内用手机自拍、手里拿着产品」这类视频，会继续补 |
| 审片校准 | 你每提一条意见，它就记成一条规则。某一步连续两条片子都没再挑出新问题，这一步就交给它自己审 |
| 提示词模板 | 英文模板四类：定妆母图调整、首帧、人物说话视频（A-roll）、补充画面视频（B-roll） |
| 角色反推 Skill（`skills/photo-reverse-prompt`） | 发一张真人照片，反推成一段能还原照片的英文生图提示词 |
| 生图、生视频、审片脚本 | 用 Nano Banana Pro 生图；把多段视频一起交给 Muse 生成，做完自动下载；给每段视频抽帧，和母图、产品图拼成一张对比图 |
| muse2api 并发补丁（`muse2api-patch`） | 让一个 Muse 账号同时生成多段视频，附带部署配置 |

剪辑用开源的 [Hypit](https://github.com/hypit-ai/hypit) 官方 Skill，也可以照着 Agent 写的剪辑单在 CapCut 里手动剪。

## 7 步流程

| 步 | 做什么 | 谁主导 |
|---|---|---|
| 准备 | 选手动还是自动，建项目文件夹 | Agent |
| 1 | 台词脚本：说什么、给谁看、什么结构 | 你，Agent 引导和审核 |
| 2 | 找一张真人照片当参考，反推成提示词 | Agent |
| 3 | 生成定妆母图，后面所有镜头的人都从它来 | Agent |
| 4 | 视频脚本：拆成一个个镜头 | 你，Agent 引导和审核 |
| 5 | 按分镜给每段视频做首帧 | Agent |
| 6 | Muse 生成视频，逐段审片 | Agent |
| 7 | 剪辑成片 | Agent |

说什么由你定，怎么拍得像真人由 Agent 带着做。

## 安装

用 [skills](https://github.com/vercel-labs/skills) 命令行安装，Claude Code、Codex 等 Agent 都支持：

```bash
npx skills add Frio99/muse-ugc-skills -g
```

也可以手动把 `skills/` 下的两个文件夹复制到 Agent 的 skills 目录，Claude Code 的目录是 `~/.claude/skills/`。

## 需要准备什么

**手动做（默认）**：

- Gemini 网页版或 App，用里面的 Nano Banana Pro 生图（有次数限制）
- 一个 Muse 账号
- 一个剪辑软件，比如 CapCut
- 建议装 `ffmpeg`，审片对比图要用

**自动做（进阶）**：用到哪样配哪样，准备那一步 Agent 会带你配。

- **生图**：Google AI Studio 的 Gemini API Key。Nano Banana Pro 是我测下来效果最好的生图模型。想换别的支持参考图编辑的模型，改 `GEMINI_IMAGE_MODEL`；接口地址换成兼容 Gemini 格式的其他服务，改 `GEMINI_BASE_URL`。
- **生视频**：Docker + [muse2api](https://github.com/czg86389-hub/muse2api)，部署方法和并发补丁在 `muse2api-patch/` 里。
- **剪辑**：Node.js 22.15 以上 + Hypit。

密钥都写在你自己电脑的 `~/.muse-ugc/.env` 里，别发到对话里，也别提交到任何仓库。

## 致谢

- [muse2api](https://github.com/czg86389-hub/muse2api)：把 Muse 网页端封装成接口，MIT 协议，版权归原作者。
- [Hypit](https://github.com/hypit-ai/hypit)：用写文档的方式剪视频，剪辑点挂在台词上。

## 说明

这套流程我自己也还在边用边改，视频模型更新很快。

避坑清单来自我自己的实测，覆盖的场景有限。你做户外、多人、宠物、非英语口播、App 演示这类视频，踩到清单里没有的坑，欢迎提 Issue 或 PR：写清楚是什么现象、出在哪一步、你怎么解决的，我验证过就合进去。你跑出了更稳的提示词或更好的做法，也欢迎提交。

## License

MIT

### 4D 越南语逐镜口播

配合工坊 1.49 的 VieNeu 双用途角色，可先在 CPU 合成每镜对应的台词，检查时长后再交给 H3。出片后工坊后台检查台词与静音。见[设置及续交说明](skills/ugc-h3-local/references/speech.md)。

### 4E 等长口播与后台质检

[4E 托管说明](skills/ugc-h3-local/references/production.md)适用于工坊 1.50 及以上。工坊接管越南语台词预制、等长对齐、H3 和质检，脚本只等托管回执。开启修复时额外保存一个替换音轨的候选，原片不动。旧入口仍可用。
