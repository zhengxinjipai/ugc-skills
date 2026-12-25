# 分镜制作与成本控制

在独立制作目录操作。S 为本技能 scripts 绝对路径。Python 3.9+、Pillow、FFmpeg 和 FFprobe。可用 uv run --with pillow python 代替 python3。首次处理前说明将送给 ChatGPT 的必要图片、局部片段与台词范围。仅上传所选参考素材到工坊。

## 1. 本地准备

```sh
uv run --with pillow python "$S/prepare_video.py" /path/to/source.mp4 --preset balanced
```

换商品追加 --replace-product。--cuts 1.2,4.5 指定切点，--cuts none 不探测。换片或改变切点使用新目录。--subtitles 可传已有 UTF-8 字幕。没有字幕时自动尝试素材端 CPU Whisper。UGC_ASR_RUNTIME 指向可信的工坊 runtime/audio-replace 目录，或把该绝对路径写进权限 600 的 ~/.config/ugc-h3-local/asr-runtime。异机未安装运行环境会标记 needs_transcription。不能把缺失当成无声。必要识别失败时仅处理问题片段，绝不猜测台词，不调用未经指定的外部服务。无需 GPU 排队做前置工作。

## 2. ChatGPT 创作

选声后按[拍摄指南](shooting.md)直接逐镜展示中文详细视频稿，不展示简略提示词。待制作的参考图先约定文件名。选镜稿可以在生图前导出。在 prepare_video 生成的 plan.json 里填写每镜 job 和视觉稿，再用 h3.py --preview-prompts 导出。保留完整分镜计划副本。全文展示完后按[生成方式与命令](engine.md)让用户选择档位与镜号。两项确定后，仅将要投递的镜头和对应声音计划纳入本轮制图、审核与编译。

**先定连续性，再做所选镜头的参考图。** prepare_video.py 与 h3.py --init 在制作目录缺少 brief.md 时放入[拍摄记录模板](brief.md)。Codex 根据素材填写，沿用已有记录。只记录跨镜不变项和每镜状态差异，避免在每一轮重复分析原片。记录留在本地，脚本不会把它拼进工坊请求。

- 已有清晰人物照或通过审核的重点镜时，复用它核对脸、发型、服装和体态。确需跨角度统一新人物且预算允许时，可用 ChatGPT Image 制作一张同人对照图，含正面近照和等比例正、侧、背全身，穿片中服装。核对年龄、发际线、配饰和衣料。对照图只供设计与审核，避免把多视图作为口播场景。默认不额外生成人设图。
- 依次说明人物图保留哪些特征、实物图保留哪些结构、场景参考保留哪种机位。静态提示词写动作发生前的那一刻，包含手指接触点、光源与阴影、生活痕迹、商品边界和后续运动空间。不要在一张图中同时画出打开与闭合两件商品。换品时清除旧商品及其反射和包装。
- 项目内的实物和人物对照图放进 masters，仅用于本地比对。逐镜核对真正的输入图，确认按当前边距能完成动作、嘴部可见性符合设定。若入画空间不足，改机位或动作幅度，保持实物比例。图文改动按[预览和投递](shooting.md#预览和投递)重新核对。

先看 analysis/contact-*.jpg、analysis/transcript.json、analysis/lines.json、shots.json。analysis/source-lines.json 按原片时间码保留识别台词，改写稿单独存入声音计划。核实真实切点、手部动作和卖点，疑难处补连续帧。跨镜台词按编号去重。把商品事实、不可改的结构和人物基准写入 brief.md。只给商品时直接创建 plan.json，shots 每项含 job、origin 和 masters，顶层设置 round 为空字符串、original_hashes 为空数组、replace_product 为实际需求。无须源时间码。

**拆镜后先选声**。Codex 只列选声所需的镜号、时间和说话人，提示导入声音参考文件、手动选择素材库固定音色或本次不加人声。等用户选定再绑定各镜头。已指定音色或无声、仅做分析及续交时不重复询问。详见[声音选择流程](speech.md)。

修改 plan.json 中各 shots 项。job 沿用清单格式，shot_meta 可填 client_shot_id、sku、creator_id、dialogue、language、line_ids、voice_intent、source_start_ms 和 source_end_ms。单独填写 shot_meta 不会触发口播或配音。涉及声音要求请使用[声音计划与投递手册](speech.md)，先确认 --voices 中的角色版本与用途。视觉稿单独写 prompts/S01.txt 等，编译后的口播和动作全文见 prompt-review/S01.txt。图像提示词写静态构图，H3 提示词写动作、机位和结束状态。多参考按顺序说明角色，可给 categories 数组标明 character、object、scene。每次只核对发生变化的创意依赖。

- economy 复用合格图片。balanced 默认每镜需生图时先做一张，重点镜可选两个视频候选。quality 可为重点镜比选两张图和 2–3 个候选。job.count 默认 1。预设由会话落实，不能自动增加费用。先给出预算，均衡模式每镜最多自动修一次，超预算保留待复核项。
- 要求生成或修改图片时仅使用当前会话 ChatGPT Image。先做重点镜头，确认人物和商品基准后按镜生成。全量重绘开始时只执行一次下列命令，同轮续做不得再次初始化。将生成图保存到输出的 ref/轮次/，更新 job.image 等路径，origin 写 chatgpt_image。原片写 original，目标商品实拍写 product。masters 为项目目录内商品或角色基准图路径数组。换商品必须提供实物对照并禁止竞品首尾帧。精确标签优先采用真实素材。

```sh
uv run --with pillow python "$S/validate_frames.py" plan.json --new-round
```

- 原生换人仅限已获授权、单人无切镜、无需更换商品、目标明确的片段。截取 5 秒无声视频，使用 origin 为 swap 的独立条目。job 示例为 {"id":"S03","swap_video":"ref/clip.mp4","character":"ref/person.png","subject":"穿蓝衣的主人公","x":0.5,"y":0.4}。坐标按画面归一化。首版固定 320P、8 步、无声。多人或短片保留待处理，不能循环补帧或悄悄切换为重绘。

## 3. 审核与交接

```sh
uv run --with pillow python "$S/validate_frames.py" plan.json --review-sheet
```

查看 analysis/review-*.jpg 并排对照结构、颜色、商标、文字、手部和跨镜人物。审核责任在 ChatGPT 或人工，脚本只做技术检查与记录。使用 --approve 仅列出确实通过的镜号，可以分批保存。最后全量编译，审核失效时先处理异常。下例用户已选标准生成 S01、S02。

```sh
uv run --with pillow python "$S/validate_frames.py" plan.json --approve S01,S02 --compile jobs.json
python3 "$S/h3.py" jobs.json --shots S01,S02 --generation standard
python3 "$S/h3.py" jobs.json --project-name "商品 · 版本" --shots S01,S02 --generation standard --hold --submit
```

普通新项目按所选档位批量托管，拿到回执即结束。项目沿用原路径。需要提交旁白时，--hold 仅托管视频，独立配音有单独容量与回执。托管回执证明工坊接管，不能计为已生成。原样续交不用 --retake。明确批准重拍时编译新内容后单独运行 h3.py jobs.json --retake S03 --generation standard --submit，成功后再运行这一重拍命令会新增版本。未知结果先用普通 --submit 续交。保留 .ugc-h3/，检查 handoff.md 和 usage.json。不要轮询视频、等待出片或操作工坊资源。
