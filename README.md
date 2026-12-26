# vault-shortcuts-signer

Generates 3 keyless iOS 17/18 `.shortcut` binary plist files (v3.2) for the personal knowledge vault:

1. `vault-share.shortcut` — **万能分享归档**
   - 开头支持「直接归档（不说话）」与「语音附言后归档（短暂停顿自动结束）」二选一，**不说话/空附言永远正常发送**
   - 分流优先级：**链接/网页优先**（提取 Safari 已渲染 `page_title` + `page_text`）→ **PDF 原件直传**（`POST /capture?type=pdf`）→ **纯图片批量上传**（JPEG 80% + `batch_id` / `index` / `total` + 失败计数）→ **纯文本摘录**
   - 采集元数据：`source_app` + **GPS 定位**（`lat`、`lng`、`location`），全部带空值安全兜底；入库时间以服务端为准
2. `vault-screenshot.shortcut` — **截屏一键归档**
   - 纯静默无弹窗：直接截屏 / 相册分享图片二合一（先立即截屏再取 GPS）+ JPEG 80% 压缩 + `source_app` + GPS 定位 + 失败自动存相册
3. `vault-voice.shortcut` — **知识库语音助手**
   - 三模式合一：**一键语音速记（听写文本 + GPS）**、**长语音录音归档（`.m4a` 音频直传 + GPS + 失败存 iCloud）**、**快捷问知识库（跳过 GPS 即时提问 + 音量 > 0 才朗读）**

No real tokens or passwords are stored anywhere in this repository or in the generated `.shortcut` files. Each shortcut uses native Apple `WFWorkflowImportQuestions` to prompt once for your personal knowledge vault token during iPhone import.
