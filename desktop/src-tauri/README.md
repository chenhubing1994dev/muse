# `desktop/src-tauri/` — 开发参考桌面壳（非发行入口）

> 依据 [`docs/design/TAURI_SHELLS_COMPARISON.md`](../../docs/design/TAURI_SHELLS_COMPARISON.md)（RB-003/B2）：

- **正式发行桌面壳**：统一使用仓库根目录 [`src-tauri/`](../../src-tauri/)（内置独立 sidecar 引擎、严格 `ipc:` CSP、Windows NSIS 一键安装器）。
- **本目录用途**：保留用于 `ui-prototype` 本地联调、跨平台开发脚本（`scripts/Muse-Desktop.ps1`、`scripts/collect_release_artifacts.py` 等）及历史兼容，**不再作为正式发行打包入口**。
