# Windows 11 直连影像工坊

逐镜直接展示[中文详细提示词](shooting.md#展示与复制)，不展示简版。全文展示后，先让用户选[快速测试或标准生成](engine.md#选档后投递)，再确认镜号。每镜默认 1 条，未选档不投递。取得所选镜头批量任务回执即结束。

### 在 Codex 定位 VieNeu V4 音色

用户说「缘河眉」时，先查 V4 样音，再单独查询已授权的 UGC 角色。macOS/Linux 用 `python3 "$S/h3.py" --v4-voices "缘河眉"`，Windows 用 `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H V4Voices -VoiceName "缘河眉"`。去掉查询词可列出全部样音，Windows 同时去掉 -VoiceName。查询只读，不消耗配音额度。

本技能内置 670 个 V4 中文音色名。拆镜后提供按中文名、越南语原名或编号搜索的选项。用户选定后，用中文别名精确匹配当前工坊的已发布角色（Python 用 --voices，Windows 用 Voices -VoiceName）。核对语言为 vi、native 可用、版本唯一且来源相符，再将角色的 voice_id、voice_version 写入声音计划，同一说话人跨镜复用。已发布的音色无需重复导入或授权。多个版本请用户选择，找不到时保留草稿。仅支持 native 时使用普通 H3 全参考口播，关闭 per_line，跳过 4E。Windows 原生脚本可查找这类角色，投递用工坊全参考界面或 macOS/Linux 普通口播流程。

示例匹配为「缘河眉 · Duyên Hà My · duyen-ha-my」。返回中文名、原名、口音、音色特点和局域网试听链接。出现多个匹配时请用户试听选择。V4 编号不能直接填入 voice_id。若尚未发布角色，可在工坊全参考中添加该样音，再由服务器本机核对授权并发布 H3 参考角色。仅有样音不能直接用于 4E。


Win11 按名称选音色时，先运行 `Voices -VoiceName "音色名称"`。完整名称优先，也支持唯一匹配的简称。仅已确认同时支持 native 与 narration 的越南语角色才可使用 `Check -Speech -VoiceName "音色名称"` 和 `Submit -Speech -VoiceName "音色名称" -Project "项目名"`（两条命令都加所选 -Generation 和 -Shots），脚本从工坊读取角色编号和版本，可直接覆盖模板中的占位值。

只需已有的 Codex 和 Windows 自带的 Windows PowerShell 5.1。不要安装 WSL、Linux、Python、Node.js、FFmpeg 或其他运行环境。无需管理员权限。

**拆镜后先选声**。Codex 只列选声所需的镜号、时间和说话人，提示导入声音参考文件、手动选择素材库固定音色或本次不加人声。等用户选定再绑定各镜头。已指定音色或无声、仅做分析及续交时不重复询问。详见[声音选择流程](speech.md)。

## 首次安装

1. 解压共享包，或在 GitHub 仓库下载 ZIP 后解压，从 skills 目录取出 ugc-h3-local。
2. 在文件资源管理器地址栏输入 `%USERPROFILE%\.agents\skills`。若不存在就创建目录。把整个 ugc-h3-local 文件夹复制进去，确保路径为 `%USERPROFILE%\.agents\skills\ugc-h3-local\SKILL.md`。更新时先将旧目录移到 skills 外备份。也可让 Codex 在解压目录中完成这一步。
3. 在 Windows PowerShell 里执行以下命令。地址为本局域网示例，若工坊迁移请改成管理员确认的地址。密钥在提示时输入，不发给 Codex。仅在可信内网使用 HTTP。

```powershell
$H = "$HOME\.agents\skills\ugc-h3-local\scripts\h3-win.ps1"
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Configure -Base http://192.168.1.23:8790/api/v1
```

显示 OK 后重新打开 Codex 会话。凭据由 Windows 当前用户加密保存到 %LOCALAPPDATA%\ugc-h3-local\studio.xml，不随共享包分发。换用户、换电脑或更换密钥后重新配置。如果 Windows 标记下载的脚本，确认来源和内容后在文件属性里解除该文件的锁定。不要更改系统执行策略，组织策略禁止脚本时联系管理员。

## 日常指令

> 使用 $ugc-h3-local，按 Win11 原生方式检查连接和可用音色，不提交。

> 使用 $ugc-h3-local，用当前目录 product.jpg 和 detail.jpg 做两个竖屏无声镜头，分别 4 秒和 3 秒，每镜一个候选。展示完中文详细提示词后让我选档和选镜，确认后再提交到工坊「随行杯 A」，收到回执后停止。

> 使用 $ugc-h3-local，按内置充气枕案例制作两个 10 秒越南语口播镜头，480P，同一授权女声，开启修复音轨。先列出两张图和台词，确认后托管。

> 使用 $ugc-h3-local，读取当前 Windows 项目的托管状态和质检，列出待复核原因，不重交。

## 给 Codex 的执行步骤

按[手机实拍感](shooting.md#手机实拍感)设计人物、现场和机位。多镜头制作时由 Codex 将[拍摄记录模板](brief.md)复制到新项目的 brief.md 并根据素材填写。已有记录直接复用。每镜只将审核后的单张场景图写入 image，人物对照图和商品细节图用于制图时核对。保持 Win11 原生流程，静音镜不加环境声指令，固定口播不加第二人对白。

使用本技能所在目录的 scripts\h3-win.ps1。以下示例适用于默认安装位置。每个新项目使用独立文件夹，在制作目录运行，所有 JSON 用 UTF-8 保存。每次开新终端重新定义 $H。若用户只要求检查，停在 Check。只有用户授权提交才运行 Submit。

```powershell
$H = "$HOME\.agents\skills\ugc-h3-local\scripts\h3-win.ps1"
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Doctor
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Voices
```

**在 Codex 中手选声音**

> 使用 $ugc-h3-local，分析目标视频后运行 Voices。用中文把越南语角色按编号列出，写明口音、版本和两种用途是否可用。等我选定后再准备清单，先不提交。

Voices 只读查询。新录音按[服务器授权步骤](speech.md)发布后再运行 Voices。Windows 脚本的有声路线只支持具备双用途的越南语角色。只有 H3 录音参考时，可在工坊全参考中直接选音频，或改用 macOS、Linux 的普通原生口播流程。不要直接运行下面的无声示例替代口播。

选镜时执行 `powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Preview`，固定口播加 `-Speech`。此时图片可以尚未制作，填好计划文件名即可。逐镜原文导出到 prompt-review 目录。Submit 会核对选中镜头的全文。

选档时展示「快速测试 · 320P · HyperFlow Flash 8bit 4 步」和「标准生成 · 768P · HyperFlow Flash 8bit 8 步」。确认后分别用 -Generation quick 或 -Generation standard，搭配相同的 -Shots。仅保留提示词时结束，不上传。以下分别演示两档，批量任务返回受理编号后立即结束，不自动运行 Status 或 Quality。

**无声图生视频** 参考 [jobs.json 示例](example-jobs.json)，仅使用 jobs.json，每镜一张本目录 PNG、JPEG 或 WebP，id 为 S01 等，提示词内联，1–10 秒，9:16，按选档使用 flash4 或 flash8，audio=false，count=1。

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Check -Generation quick -Shots S01
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Submit -Generation quick -Shots S01 -Project "随行杯 A"
```

**越南语固定口播** 复制 references\pillow 的三个 JSON 到新目录（原模板为 480P，普通 Flash 投递按 -Generation 覆盖，旧版 -Legacy4E 保留原配置），放入审核后的 S01.png、S02.png。用 Voices 确认双用途越南语 VieNeu 角色，替换 speech.json 的 voice_id 和 voice_version。每镜一条台词。完整动作时间轴写进 jobs.json 的 prompt。旧版 recipe.json 的 actions 会追加到正文，避免重复。策略仅 audio_led。改变商品时同步修改三份文件，台词以 speech.json 为准。两个命令均加 -Speech。

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Check -Generation standard -Shots S01 -Speech
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Submit -Generation standard -Shots S01 -Speech -Project "充气枕 A"
```

**查单和断线续交** 仅用户要求时执行 Status 或 Quality。普通任务显示提交回执，4E 查询最新托管状态和质检。accepted 只表示受理，后续进度在工坊批量任务查看。修复音轨与原片共用画面，支持同步对比。若传输中断，保留 .ugc-h3\windows.json 与原素材，原样重跑同一 Submit 命令。一次只由一个客户端操作。已改稿请另建目录，仅提交需重拍的镜头。Windows 回执与 Python 版不混用。

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Status
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File $H Quality
```

参考视频优先由 Codex 已有的视频理解能力分析，参考图使用已有图片或 ChatGPT 生图。若客户端无法读取视频，请提供关键帧。当前 Windows 原生入口只覆盖以上两种提交模式，不执行 Python 拆镜、独立配音、原生换人或本地合成。禁止无提示改为无声。
