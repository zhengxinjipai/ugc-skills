# 商品与人物拍摄指南

## 先把卖点变成一个镜头能验证的动作

例如展示随行杯，首镜先给杯盖滑片特写，第二镜用实拍展示开合，第三镜回到桌面全貌。杯子外观可以看图核对，保温时长、容量、防漏等级要用商品资料验证。涉及使用效果的片段标记为演示或使用实拍。人物只作解说，不假装买家。

竖屏先做 9:16，给字幕、平台按钮和安全裁切留空间。每个生成段只安排一个主动作，剪辑时舍掉首尾不稳定部分。脸、商品正面和手部避免重叠。标签文字是关键信息时，用实拍替代模型重绘。

## 人物和首帧

- 有获准使用的参考人物时，记录发型、脸部比例和自然纹理、服装、光向、机位与环境。可选用 photo-reverse-prompt。无人物素材时设计原创成年主持人。
- 保存定妆母图 ref/master.png 和实物图 ref/product.png。需要合成首帧时使用可用的参考图编辑工具，逐张和原始参考核对。不要连续用生成帧做下个镜头的人物母图。
- 画面为产品演示时默认无声，统一旁白更容易保持音色。需要原生对口型才开启 audio，单独验收。多图模式用有序图片明确各自作用，不能假设第一张一定被当成起始帧。

## 提示词示例

商品首帧模式，杯子实物图作起点：

> One continuous handheld phone shot. The camera slowly moves closer to the lid, with a slight shift in perspective. Keep the cup still, its exact outline, slider, matte orange finish and proportions unchanged. No added writing, logos, hands or cuts.

多图模式，先人后物：

> Use Picture 1 for the adult presenter’s appearance and clothing and Picture 2 for the exact product. In a softly lit kitchen the presenter holds the cup upright beside her face and turns it slightly toward the phone. Keep its proportions, label placement and color unchanged. No overlay or cut.

原生对白给出实际目标语言和短句，按时长预读，避免截字：

> The presenter looks at the phone and says only “Here’s how the slider opens.” in conversational American English. Natural room tone, no music, no subtitles, no other voices.

## 审核记录

每条反馈写成可核对的条件，例如「C02 最后一秒滑片消失，裁掉这一秒，开盖动作换实拍」。抽帧不能替代检查整段动作、语音和字幕。确认商品、语言、广告声明及平台要求后再交付。
