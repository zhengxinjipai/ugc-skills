# 在其他电脑上使用 H3 · 从安装到选片

**Windows 11 请直接使用[原生安装与调用教程](windows.md)**。复制技能文件夹即可。Windows 只使用系统自带 Windows PowerShell 和 scripts/h3-win.ps1，跳过下文所有 Python、Shell 安装和运行步骤，不要求安装 WSL 或任何额外程序。

只想试用时，先做第 1、2 步，再复制第 3 步的第一条指令。日常使用从第 3 步开始。客户端负责看素材、写分镜和上传，GPU 任务留在工坊。建议工坊 1.50.1 或更高版本，双版本卡片需要工坊端支持。

## 1　每台电脑安装一次

在能访问工坊的 macOS 或 Linux 里执行。Codex 和脚本应在同一用户、同一环境运行。先安装 Python 3.9+。参考视频拆镜需要 FFmpeg、FFprobe，图片处理需要 Pillow。

- 收到局域网 ZIP 包时，解压，在有 install.sh 的目录打开终端，执行 `bash install.sh`。按提示配置后跳至第 3 步。只安装本技能，旧版本备份到 `~/.local/share/ugc-h3-backups/`。
- 从 GitHub 安装或更新时，先安装 Node.js，执行下面的命令，选择 Codex。更新后地址未变可只运行自检。

```sh
npx skills add zhengxinjipai/ugc-skills -g --skill ugc-h3-local
```

缺少依赖时，macOS 可运行 `brew install python ffmpeg`，Ubuntu 可运行 `sudo apt install python3 python3-venv ffmpeg`。推荐独立环境，后续终端重新打开时再执行第二行。

```sh
python3 -m venv "$HOME/.venvs/ugc-h3"
. "$HOME/.venvs/ugc-h3/bin/activate"
python3 -m pip install Pillow
ffmpeg -version
ffprobe -version
```

## 2　连接同一台工坊

管理员在「模型设置 → 局域网视频 API」启用服务。先用客户端浏览器打开工坊首页，再将下方示例 IP 换成管理员提供的内网 IPv4。浏览器用首页，脚本地址末尾要带 /api/v1。HTTP 只用于可信局域网。密钥只在终端隐藏提示时输入，不放进聊天、共享目录、项目或仓库。

```sh
S="$HOME/.agents/skills/ugc-h3-local/scripts"
python3 "$S/h3.py" --configure http://192.168.1.20:8790/api/v1
python3 "$S/h3.py" --doctor
python3 "$S/h3.py" --voices
```

看见「局域网 API 鉴权通过」就能连接。最后一行用于查询口播与独立旁白角色。若安装目录不同，把 S 改为 SKILL.md 同级的 scripts 目录。遇到 401、403、503 或找不到技能，见[连接排查](lan.md)。其他设备各自配置密钥，不复制 ~/.config 下的凭据。

## 3　重开 Codex 会话，复制指令

每条目标视频单独建一个制作文件夹。把素材放进去，用 Codex 打开这个目录。若桌面端缺少 Pillow，在指令里注明使用 ~/.venvs/ugc-h3/bin/python。

**先试运行，不花工坊 GPU 算力**

> 使用 $ugc-h3-local，检查本机依赖和工坊连接。用当前目录的 product.jpg 设计 3 秒竖屏商品试片，480P，无声，一个候选。只做离线清单校验，不上传、不提交。

**确认后投递**

> 使用 $ugc-h3-local，把刚才确认的试片提交到工坊项目「随行杯 · 试片 01」。返回工坊首页、项目名、镜号和回执路径，受理后停止。

**第一次选声**

拆镜后，先看 Codex 列出的镜号与说话人。回复「导入我的录音」「列出固定音色让我选」或「这次不要人声」。选定后核对每个角色对应的镜号，再确认提交。已指定无声的试片会跳过这一步。[录音要求和授权操作](speech.md)

**参考视频换商品**

> 使用 $ugc-h3-local，拆解 reference.mp4 的镜头和营销节奏，替换为 product.png 中的商品。拆镜后先让我决定是否使用人声。所有分镜用 ChatGPT 重新生成参考图，固定同一位美国成年女性。先给分镜表与参考图，均衡模式，720P，每镜一个候选。审核前不提交。

**20 秒越南语带货**

> 使用 $ugc-h3-local，参考内置充气枕案例，按我的商品重写两镜越南语台词，每镜 10 秒，480P，固定同一个已授权越南语女声，人物直接开口。用 4E 音频主导，开启独立修复音轨，不做 A/B，不自动重拍。先检查角色和两张图，确认后批量托管。

[充气枕模板与脚本](pillow.md) · [随行杯、换商品、口播和泰语旁白案例](workflow.md)

## 4　看任务、听两版、选成片

1. 在工坊打开「批量任务 → UGC 托管与质检」。accepted 仅表示接单。audio 正在准备声音，ready 等待提交，capacity 等容量，review 需处理原因，submitted 表示已交视频队列。视频任务编号和托管编号不同。
2. 同一个镜号可能有多条历史记录。先查是否已有视频任务，再决定是否改稿。遇到转写差异，先试听，改写误读词，只交有问题的镜头。断网时保留目录原样续交，不使用重拍选项。
3. 1.50.1 将配对成功的 H3 原片和修复音轨合并为一张卡。点击「同步对比」切换试听，核对重复、漏词、开口时间、结尾和商品是否出框。修复版用预制台词替换全部声音，画面不变，背景声会丢失，嘴型不会重做。
4. 在「视频处理 → 候选与对比」切换到满意的版本，再点「选用」。切换预览不会替你选片。两条 10 秒候选还需要放入时间线合成，回执不等于 20 秒成片。

**查不到任务时，回到原制作目录**

> 使用 $ugc-h3-local，只读查询本项目的 4E 回执与质检，按镜号列出待复核原因、已创建的视频任务和音轨修复版。不要重交或轮询。

```sh
S="$HOME/.agents/skills/ugc-h3-local/scripts"
python3 "$S/check_receipts.py" --quality
```

省略 --quality 只查托管。每次手动执行读取一次快照，显示历史尝试，实际排队位置以工坊为准。普通任务使用 `python3 "$S/h3.py" --receipt` 查看本地记录。

换设备续做时，先停止原设备的操作，复制完整制作目录，包含隐藏的 .ugc-h3、参考图、提示词和声音计划。新设备连接同一工坊后先查单。不同项目可并行，同一目录避免多台设备同时写入。
