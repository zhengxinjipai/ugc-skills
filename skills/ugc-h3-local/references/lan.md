# 在另一台电脑上使用 H3 工坊

**Windows 11 请直接使用[原生安装与调用教程](windows.md)**。复制技能文件夹即可。Windows 只使用系统自带 Windows PowerShell 和 scripts/h3-win.ps1，跳过下文所有 Python、Shell 安装和运行步骤，不要求安装 WSL 或任何额外程序。

[设备安装与 1.50.1 双版本选片](start.md) · [充气枕实测模板](pillow.md)

[使用流程与四个实战案例](workflow.md) · [双镜 768P 示例清单](example-jobs.json)

客户端负责拆镜、提示词和投递，服务器负责生成。每台设备只需安装配置一次。客户端支持 macOS、Linux，Windows 请按上面的原生教程执行。纯云端运行环境必须能访问工坊内网。

## 1　准备

在服务器打开「模型设置 → 局域网视频 API」，启用 API，选择其他电脑能访问的 IPv4 地址。由管理员安全提供密钥。不要把密钥发到聊天、贴进命令或放在共享盘。HTTP 只适合可信局域网。

客户端需要 Python 3.9+。新项目建议在 Python 虚拟环境中安装 Pillow，并保证终端能运行 ffmpeg 和 ffprobe。macOS 已安装 Homebrew 时可用 `brew install ffmpeg`。用同一 Python 环境启动 Codex 或告诉 Codex 解释器路径。

## 2　安装方式二选一

**共享包**　将 ZIP 复制到本机并解压，在解压目录打开终端，运行以下命令。脚本安装到当前用户目录，保留旧版备份，提示输入密钥并自检。成功后直接跳到第 4 步。

```sh
bash install.sh
```

**GitHub**　已安装 Node.js 时，运行下面命令，选择 Codex。已有旧版也可用这个命令更新。

```sh
npx skills add zhengxinjipai/ugc-skills -g --skill ugc-h3-local
```

## 3　连接工坊

替换下面的示例地址，保留 /api/v1。密钥输入时屏幕不显示字符，粘贴后按回车。更新时密钥和地址没变，只需运行 doctor。

```sh
S="$HOME/.agents/skills/ugc-h3-local/scripts"
python3 "$S/h3.py" --configure http://192.168.1.20:8790/api/v1
python3 "$S/h3.py" --doctor
```

出现「局域网 API 鉴权通过」即连接成功。自检不生成视频。密钥保存在当前用户的 ~/.config/ugc-h3-local/studio.json，勿共享该文件。

## 4　新建 Codex 会话，复制下面的指令

先在本机为每个目标视频新建一个独立文件夹，放入参考视频和商品图。让 Codex 在该目录工作。

> 使用 $ugc-h3-local，先自检。请分析当前目录的参考视频和商品图，按原片拆镜，保留商品外形、包装文字和 LOGO。每镜 768P、一个候选，列出时长、参考图、提示词和声音安排。只做本地检查，暂不上传或提交。

核对后继续发这一条。

> 使用 $ugc-h3-local，把已确认的镜头提交到同一个项目「保温杯 A 版」。先检查每镜都是 768P，返回项目编号、镜头编号和任务回执。

打开工坊「批量任务」查看进度，点击项目查看结果。收到回执说明已受理。断网后在原目录说「检查 .ugc-h3 回执，只续交未受理的镜头」。不要删除回执、重新拆镜或在两台电脑同时提交同一制作目录。

### 能连接工坊，却看不到固定音色

先在同一客户端执行 `python3 "$S/h3.py" --voices`，Windows 用 [Voices 命令](windows.md)。能列出角色时，核对语言、版本与用途。列表为空时，请服务器管理员在「模型设置 → UGC 声音角色与授权」核对角色是否发布、启用并开放相应用途。鉴权失败时先检查工坊 LAN 密钥，不能用云端配音密钥代替。详见[声音计划](speech.md)。

## 5　分辨率与排错

- 普通清单 jobs.json 每镜填 `"resolution": 768`，新流程在 plan.json 的 shots 每项 job 内填写。4E 在托管清单顶层填写，优先于逐镜设置。使用数字，不能写成字符串 “768P”。
- 320P 快速预览，480P 试片，720P 标准，768P 原生横竖屏，1080P 输出。人物替换固定 320P。768P 标准横竖屏为 1344×768 或 768×1344，非精确 16:9。严格比例请在导出时裁切。
- 找不到技能时重开 Codex 会话，确认安装用户与启动 Codex 的用户相同。找不到 PIL 时用实际运行脚本的 Python 执行 `python3 -m pip install Pillow`，受系统管理的 Python 请使用虚拟环境。
- 连不上时先在客户端浏览器打开工坊首页，检查同网段、端口、访客网络隔离。401 请重新配置密钥，403 检查局域网访问范围，503 检查服务与 API 开关。环境变量 UGC_H3_BASE_URL 和 STUDIO_KEY 会覆盖文件配置。
- 不接受 768 时先更新客户端和工坊，再核对清单。不要盲目重复提交。

[清单与续交](run.md) · [分镜制作](creative.md) · [声音](speech.md) · [4E 托管](production.md)
