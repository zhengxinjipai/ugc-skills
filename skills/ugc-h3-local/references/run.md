# 工坊运行手册

需要本机 H3 本地影像工坊（已对照 1.47.0）及配套 MLX 引擎、对应 H3 权重和适配器，macOS、Python 3.9+、FFmpeg 和 FFprobe。旁白另需工坊 VoxCPM2。常规流程仅用 Python 标准库，烧录字幕另需 Pillow。工坊是独立前置服务，未随仓库分发。默认连接 127.0.0.1:8790，端口不同时可设置 UGC_H3_PORT。不要填 MLX 推理引擎端口。请在可信目录运行。

## 最小可用流程

从安装目录确定 S，新建一个制作目录，每个项目各用一个目录。克隆仓库时也可把 S 设成仓库内的 skills/ugc-h3-local/scripts 绝对路径。

```sh
S="$HOME/.agents/skills/ugc-h3-local/scripts"
mkdir -p "$HOME/Movies/UGC/Cup"
cd "$HOME/Movies/UGC/Cup"
python3 "$S/h3.py" --doctor
python3 "$S/h3.py" --init
# 准备 frames/B01.png，编辑 jobs.json 的提示词
python3 "$S/h3.py" jobs.json
python3 "$S/h3.py" jobs.json --submit
python3 "$S/edit.py" jobs.json --review-only
python3 "$S/edit.py" jobs.json
```

--init 仅补缺失文件。--doctor 只读检查工具和引擎连接，不承诺当前内存、配方或模型可用。清单预览离线检查路径和参数。--submit 在工坊新建独立项目、导入素材、按内容复用、逐镜头预检并提交；同一个目录继续用同一个项目。导入素材会出现在工坊素材库中，即使预检失败也可能保留。相同作业即使换清单文件也按镜头 ID 续接。工坊内按提交先后出现镜头，导出顺序以清单为准。

## 清单

JSON 数组，以下为可选的多种镜头组合。所有路径相对当前制作目录。先准备好实际文件，只保留需要的镜头。

```json
[
  {"id":"A01","image":"frames/A01.png","prompt_file":"prompts/A01.txt","duration":5,"sampling_mode":"turbo8","resolution":480},
  {"id":"B01","clip":"ref/open.mov","trim_start":0.2,"trim_duration":2.5},
  {"id":"B02","image":"frames/start.png","last_image":"frames/end.png","prompt":"Slow continuous push in.","duration":4},
  {"id":"A02","references":["ref/master.png","ref/product.png"],"prompt":"The presenter in Picture 1 holds the cup in Picture 2.","sampling_mode":"ref_turbo8","seed":123}
]
```

- ID 以英文字母或数字开头，最多 64 位，可带下划线和短横线，不区分大小写。工坊每项目最多 50 个镜头。每个 ID 生成一个候选，多个版本用 A01_v2 等新 ID。clip 直接参与剪辑，不上传，不能混用生成字段。
- 生成段必须提供 prompt 或 prompt_file 之一，UTF-8，最多 6000 字符。image 为首帧，last_image 为可选尾帧。首尾帧采样支持 turbo4（默认）、turbo6、turbo8、native30。首帧决定比例，请预先准备 9:16。图片为 PNG、JPEG、WebP，每张至多 30 MiB，短边至少 256 像素。
- references 单独使用，1–9 张不重复图片，按顺序指明角色和商品。多参考支持 ref_turbo8（默认）、ref_turbo4（实验）、native50。工坊预检决定配方是否可用。
- duration 为整数秒 1–10，默认 5。resolution 为短边 320（默认）、480、720、1080。seed 可选整数 0–2147483647。audio 默认 false，原生对白显式用 true 并写明只生成指定对白和自然环境声、无配乐。trim_start 和 trim_duration 为剪辑秒数。
- 视频和语音脚本默认离线验证。--submit 才写入工坊。--no-wait 仅视频可用，提交后返回，稍后重跑带 --submit 的原命令收片。--timeout 为等待秒数，默认视频 7200、旁白 1800。--interval 为视频查询间隔，默认 8 秒。

## 声音、字幕与导出

```sh
# 纯文本 script.txt 只写要读的句子
python3 "$S/voice.py" script.txt --language zh --style "自然的成年女声，轻松清晰" --submit
python3 "$S/edit.py" jobs.json --voice voice.wav --srt captions.srt --output final/narrated.mp4
```

voice.py 用工坊设计通用音色，不克隆现有声音。语言标签不翻译文案。改稿或换风格请另选 --output。也可直接传已有旁白。旁白短于成片时尾部补静音，过长会报错。没有 --voice 时保留各段原声音轨，纯静音素材不增加音轨。--srt 仅嵌入可切换字幕，平台可能不显示。SRT 时间不能超出成片。用 --width 720 可导出 720×1280。默认 1080×1920、24 fps、H.264，等比补边，放大不能增加细节。默认保留 review/ 下的旧审片图且不覆盖已有成片。改剪点后可先用 --review-only --force 刷新审片图，成片用新文件名。

社媒平台需要始终可见的字幕时，可选用 Pillow 烧录。按实际语速写标准 UTF-8 SRT，用空行分隔、时间不重叠，每条最多三行。默认选用系统中文字体，其他文字可用 --font 指定字体文件。使用 uv 时首次可能需要下载依赖。

```sh
uv run --with pillow python "$S/edit.py" jobs.json --voice voice.wav --srt captions.srt --burn-srt --output final/social.mp4
```

## 续接与异常

- 本机 BF16 冷启动对内存敏感。即使 GPU 空闲，其他应用常驻模型也会占用统一内存。工坊的初筛与引擎实际加载检查不同，贴近最低门槛时可能导致工坊保护性暂停队列。先检查可用内存，留出富余再提交。绝不擅自停掉其他应用。
- python3 "$S/h3.py" --status 只查询当前制作目录的工坊视频回执，运行中也可调用。工坊资源不足时保持原有保护，按任务提示释放资源。若任务已暂停或失败，在工坊核对本次任务再继续或重试。脚本不自动操作队列。
- 不要删改或共享 .ugc-h3/，其中有工坊标识、任务请求、输入摘要和脚本内容。已有回执的任务按原编号续接，完成后下载至 clips/。本地文件摘要不符时停止。需要重新下载时先移走该镜头对应的本地文件。不要把整个制作目录带回执复制为新项目。
- 项目创建与图片上传接口不支持幂等请求，响应丢失可能留下空项目或重复素材。任务提交有回执，重跑时沿用原请求。项目改名、版本冲突或手动改过工坊草稿时先核对，不自动覆盖。如需重新制作，用新目录或新镜头 ID。
