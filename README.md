# UGC Skills · 本机 H3 与 Muse

本 fork 新增独立的 [ugc-h3-local](skills/ugc-h3-local/SKILL.md)，用 **H3 本地影像工坊** 生成商品镜头，支持图片、首尾帧、多图参考、实拍混剪、VoxCPM2 画外音、审片和竖屏 MP4。原有两个 Skill 和 Muse 补丁保持原样。

## 仅安装本机 H3 技能

```sh
npx skills add zhengxinjipai/ugc-skills -g --skill ugc-h3-local
```

前提是 Mac 已运行 H3 本地影像工坊及 MLX 引擎。需要 Python 3.9+、FFmpeg 和 FFprobe。该工坊是另行安装的本机应用，本仓库不含服务端或模型权重。接口按工坊 1.47.0 适配，默认只连接本机 8790 端口。无需安装下文 Muse 的依赖。

> 使用 $ugc-h3-local，根据我提供的商品正面图和开盖实拍，做一条 9:16 的中文商品演示。先检查服务和清单，首镜用本机 H3 生成，第二镜保留实拍，统一配画外音。

[命令、清单示例和续接说明](skills/ugc-h3-local/references/run.md) · [拍摄提示词与审片](skills/ugc-h3-local/references/shooting.md)

从克隆的仓库验证时运行下列命令。默认测试不需要工坊或 GPU。真实提交会在工坊中新增项目、素材和任务。请把制作文件放在仓库之外或已忽略的 productions/ 中。

```sh
python3 -m unittest discover -s tests -v
python3 skills/ugc-h3-local/scripts/h3.py --doctor
```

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
