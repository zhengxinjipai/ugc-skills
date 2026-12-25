新项目优先阅读[制作与审核流程](creative.md)。固定音色、人物口播、独立配音请用[声音计划与投递手册](speech.md)。以下保留基础清单兼容说明。

逐镜直接展示[中文详细提示词](shooting.md#展示与复制)，不展示简版。全文展示后，先让用户选[快速测试或标准生成](engine.md#选档后投递)，再确认镜号。每镜默认 1 条，未选档不投递。取得所选镜头批量任务回执即结束。

# 本地影音工坊局域网 API v1

工坊和 MiniMax H3 模型运行在服务器上。调用端需要 macOS 或 Linux、Python 3.9+。自动拆镜和检查实拍需 FFmpeg、FFprobe。仅推送现成图片和提示词不需要本机 GPU。工坊需启用支持 project_key、shot_name 的局域网视频 API。

## 本机配置

已有配置时只用 --doctor。首次设置时在终端输入隐藏的密钥。把地址换成工坊设置页面所示的内网 IPv4 地址和端口，保留 /api/v1。下方为示例。

```sh
S="$HOME/.agents/skills/ugc-h3-local/scripts"
python3 "$S/h3.py" --configure http://192.168.1.20:8790/api/v1
python3 "$S/h3.py" --doctor
```

配置经 GET /health 鉴权成功后保存到 ~/.config/ugc-h3-local/studio.json，权限 600。更换地址或密钥时重跑 --configure。也可由运行环境同时注入 UGC_H3_BASE_URL 和 STUDIO_KEY，脚本不混用环境变量与文件中的凭据。只允许内网 IPv4，使用 Bearer 鉴权，直连且不跟随重定向。HTTP 为明文，仅在可信局域网使用。不要把密钥放进命令参数、源码、聊天、清单或共享文件。--doctor 不加载模型或检查 GPU 余量。

## 从目标视频开始

```sh
mkdir -p "$HOME/Movies/UGC/Cup-A"
cd "$HOME/Movies/UGC/Cup-A"
python3 "$S/h3.py" --init
python3 "$S/split.py" "/完整路径/目标视频.mp4"
```

split.py 使用 FFmpeg 检测硬切。默认 --threshold 8，误切多时调高，漏切时调低。自动忽略间隔不足 0.35 秒的切点。淡入淡出、快速动作和同场景跳切可能需要手动修正。可在新目录用 --cuts 1.8,4.2 手动设定两个切点，或 --cuts none 只按长度拆分。超过 10 秒的镜头均分成更短的段，按最接近的整秒提交，最短一秒。每个工坊项目最多 50 个镜头。

- shots.json 保存原片的起止秒数和各镜头在 10%、50%、85% 处的截图路径。查看三帧，判断动作与运镜，必要时回看源视频。
- jobs.json 初始用每段第一张图。可更换为更清晰的截图、授权商品图或合成首帧。只有清单中被选中的图片会上传，其他截图、时间表、视频和音频均留在本地。
- Codex 为每镜填写 prompts/S01.txt 等文本，更新 jobs.json 的镜头名称和参考图。空提示词会阻止整个清单开始上传。重复拆镜不会覆盖已有文件。

### 从拆镜结果进入声音计划

命令行运行 split.py 不会弹出声音选项。把制作目录交给 Codex，要求它核对 shots.json、原片台词与说话人，再提示导入参考录音或手选固定角色。选定后按[声音计划](speech.md)生成 speech.json，验证和提交均带同一份 `--speech speech.json`。仅设置 audio=true 无法锁定角色。以下普通清单示例不含声音绑定。

## 清单示例

```json
[
  {"id":"S01","shot_name":"01 开场展示","image":"frames/S01_a.png","prompt_file":"prompts/S01.txt","duration":4},
  {"id":"S02","shot_name":"02 杯盖细节","image":"frames/S02_a.png","last_image":"frames/S02_c.png","prompt_file":"prompts/S02.txt","duration":3,"sampling_mode":"turbo8"},
  {"id":"S03","shot_name":"03 手持商品","references":["ref/master.png","ref/product.png"],"prompt_file":"prompts/S03.txt","sampling_mode":"ref_turbo8","resolution":480}
]
```

每份 prompts/Sxx.txt 保存该镜中文详细正文，写法见[完整示例](shooting.md#两镜选稿示例)。所有路径相对于制作目录。只保留实际需要的镜头和存在的素材。

- id 以英文字母或数字开头，可带下划线和短横线，最多 64 位。shot_name 可用中文，最多 80 个字符，省略时用 id。两者在项目中都需唯一。同镜新版本使用 --retake 和原镜号。只含 clip 的实拍剪辑条目保留在本地，输出将标记其跳过生成。
- prompt 和 prompt_file 二选一，UTF-8，1–6000 字符。image 为首帧，last_image 为可选尾帧。首尾帧采样支持 turbo4（默认）、turbo6、turbo8、native30。首帧决定比例。支持 PNG、JPEG、WebP，单图上限 30 MiB，短边至少 256 像素。
- references 单独使用，1–9 张不重复图片，按顺序写清角色和商品。多参考默认 9:16，支持 flash8（标准生成）、flash6（旧清单）、flash4（快速测试）、ref_turbo8、ref_turbo4（实验）、native50。
- duration 为整数秒 1–10，默认 5。resolution 为短边 320、480、704、768，旧值 720 对应 704，1080 对应原生上限。seed 可选整数 0–2147483647。audio 默认 false。要模型生成同步对白时，显式设 true 并在提示词中给出简短原文，指定只保留对白与自然环境声。每个镜头默认一个候选，count 可取 1–5，最终以工坊校验为准。

## 推送到一个项目

下面以已选择快速测试 S01、S03 为例。标准生成将两个 quick 改为 standard。S02 是严格首尾帧，须单独按兼容流程投递。

```sh
python3 "$S/h3.py" jobs.json --shots S01,S03 --generation quick
python3 "$S/h3.py" jobs.json --project-name "随行杯 · A" --shots S01,S03 --generation quick --hold --submit
```

第一条命令仅离线校验。提交时用 POST /assets 上传每张选定的图片。同一制作目录按内容摘要复用素材。新 Flash 项目逐镜头 POST /video-intakes，使用相同的随机 project_key 和独立的 Idempotency-Key。工坊首次受理时创建项目。收到 HTTP 202 和对应项目、分镜及任务编号后立即结束，不轮询。用户可打开工坊首页，找到「API · 随行杯 · A」或批量任务查看。--receipt 及兼容别名 --status 仅列本地记录，不查询服务端进度。

### 续交

- 一个制作目录对应一个目标视频。保留 .ugc-h3/lan-v1.json，含地址、项目标识、素材与输入摘要、提交编号和工坊回执。请勿将其复制进其他项目或上传仓库。旧版直连项目保留原记录，另建目录测试新版。
- 连接超时后保留清单、文件和目录，重跑相同命令。已受理镜头直接跳过，未确认请求复用编号和相同请求体。旧工坊上传接口本身不支持幂等，若图片上传回执丢失，重试可能额外保留一份素材。已记录请求的镜头如需改图或改词，已确认镜头使用 --retake。
- 401 检查密钥，403 检查局域网权限，400/422 检查模型配置和素材，409 核对提交编号或项目，503 检查工坊服务。部分提交失败不撤销其他镜头。不要为恢复任务删除回执或修改全局队列。
