# vault-shortcuts-signer

Generates and signs 3 keyless iOS 17/18 `.shortcut` files via GitHub Actions:

1. `vault-ask.shortcut` — 快捷问知识库
2. `vault-note.shortcut` — 一键语音速记
3. `vault-screenshot.shortcut` — 截屏一键归档

No real tokens or passwords are stored anywhere in this repository or in the generated `.shortcut` files. Each shortcut uses native Apple `WFWorkflowImportQuestions` to prompt once for your personal knowledge vault token during iPhone import.

> Note: GitHub-hosted `macos-latest` runners are not logged into iCloud, so Apple's local `shortcuts sign --mode anyone` exits with `In order to do this, you must be signed into iCloud.` The CI workflow signs the keyless plists through Shortcuty (`https://sign.shortcuty.app/sign`) and verifies the returned Apple `AEA1` container and certificate chain before publishing to GitHub Releases. You can also sign `dist/unsigned/*.shortcut` locally on any iCloud-signed-in Mac with `shortcuts sign --mode anyone`.
