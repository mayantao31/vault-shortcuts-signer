# vault-shortcuts-signer

Generates 3 keyless iOS 17/18 `.shortcut` binary plist files for the personal knowledge vault:

1. `vault-share.shortcut` — **万能分享归档**（接管 iOS 共享表单，自动分流链接/文字与单张/多张图片 + 1 秒可选附言 + 压缩上传 + 失败复制剪贴板防丢失）
2. `vault-screenshot.shortcut` — **截屏一键归档**（支持直接截屏与相册分享二合一 + 自动附带当前来源 App + JPEG 80% 压缩 + 震动反馈 + 失败自动存相册）
3. `vault-voice.shortcut` — **知识库语音助手**（合并「一键语音速记」与「快捷问知识库」双模式 + 空内容防误触 + 音量 > 0 才朗读 + 失败自动复制剪贴板）

No real tokens or passwords are stored anywhere in this repository or in the generated `.shortcut` files. Each shortcut uses native Apple `WFWorkflowImportQuestions` to prompt once for your personal knowledge vault token during iPhone import.

## Local macOS Official Signing

On any iCloud-signed-in Mac (macOS 12+):

```bash
python3 generate_shortcuts.py --out-dir dist/unsigned
mkdir -p dist/signed
for f in vault-share.shortcut vault-screenshot.shortcut vault-voice.shortcut; do
  shortcuts sign --mode anyone --input "dist/unsigned/$f" --output "dist/signed/$f"
done
python3 sign_shortcuts.py --signed-dir dist/signed
```
