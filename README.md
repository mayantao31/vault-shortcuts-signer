# vault-shortcuts-signer

Generates 3 keyless iOS 17/18 `.shortcut` binary plist files (v3) for the personal knowledge vault:

1. `vault-share.shortcut` — **万能分享归档**
   - 语音附言（中文听写，短暂停顿自动结束）
   - 分流优先级：**链接/网页优先**（防带封面缩略图误判，并提取 Safari 已渲染 `page_title` + `page_text`）→ **PDF 原件直传**（`POST /capture?type=pdf`）→ **纯图片批量上传**（JPEG 80% + `batch_id` / `index` / `total` + 失败计数）→ **纯文本摘录**
   - 静默附带元数据：`captured_at`（ISO 8601）、`source_app`、`focus_mode`、`source=ios-share`
2. `vault-screenshot.shortcut` — **截屏一键归档**
   - 直接截屏 / 相册分享图片二合一 + JPEG 80% 压缩 + 静默附带 `captured_at` / `source_app` / `focus_mode` + 失败自动存相册
3. `vault-voice.shortcut` — **知识库语音助手**
   - 三模式合一：**一键语音速记（听写文本）**、**长语音录音归档（`.m4a` 音频直传 `POST /capture?type=audio` + 失败存 iCloud）**、**快捷问知识库（音量 > 0 才朗读）**

No real tokens or passwords are stored anywhere in this repository or in the generated `.shortcut` files. Each shortcut uses native Apple `WFWorkflowImportQuestions` to prompt once for your personal knowledge vault token during iPhone import.
