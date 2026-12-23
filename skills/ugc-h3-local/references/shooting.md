# 商品与人物拍摄指南

## 先把卖点变成一个镜头能验证的动作

例如展示随行杯，首镜先给杯盖滑片特写，第二镜用实拍展示开合，第三镜回到桌面全貌。杯子外观可以看图核对，保温时长、容量、防漏等级要用商品资料验证。涉及使用效果的片段标记为演示或使用实拍。人物只作解说，不假装买家。

竖屏先做 9:16，给字幕、平台按钮和安全裁切留空间。每个生成段只安排一个主动作，选图时跳过首尾过渡帧。脸、商品正面和手部避免重叠。标签文字是关键信息时，用实拍替代模型重绘。

## 人物和首帧

- 有获准使用的参考人物时，记录发型、脸部比例和自然纹理、服装、光向、机位与环境。可选用 photo-reverse-prompt。无人物素材时设计原创成年主持人。
- 保存定妆母图 ref/master.png 和实物图 ref/product.png。需要合成首帧时使用可用的参考图编辑工具，逐张和原始参考核对。不要连续用生成帧做下个镜头的人物母图。
- 用户要求商品演示配旁白时，在声音计划用 narration 提交独立声音段。需要原生对口型才开启 audio，单独验收。多图模式用有序图片明确各自作用，不能假设第一张一定被当成起始帧。

## 把声音选择落实到画面

先核对[声音计划](speech.md)。例如 S01 主持人开场、S02 手部演示、S03 主持人收尾，S01 与 S03 复用同一角色版本，给嘴部留出清晰画面。S02 若用独立旁白，只描述动作，不要求画面人物开口。固定音色由声音计划绑定，视觉提示词里不要重复台词或手写音频编号。

## 提示词示例

商品首帧模式，杯子实物图作起点：

> One continuous handheld phone shot. The camera slowly moves closer to the lid, with a slight shift in perspective. Keep the cup still, its exact outline, slider, matte orange finish and proportions unchanged. No added writing, logos, hands or cuts.

多图模式，先人后物：

> Use Picture 1 for the adult presenter’s appearance and clothing and Picture 2 for the exact product. In a softly lit kitchen the presenter holds the cup upright beside her face and turns it slightly toward the phone. Keep its proportions, label placement and color unchanged. No overlay or cut.

旧清单原生对白给出实际目标语言和短句，按时长预读，避免截字。使用固定音色计划时只把台词写入 lines，视觉提示词避免重复对白。

> The presenter looks at the phone and says only “Here’s how the slider opens.” in conversational American English. Natural room tone, no music, no subtitles, no other voices.
