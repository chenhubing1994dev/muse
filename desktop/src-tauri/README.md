# `desktop/src-tauri/` — 开发 / 历史参考桌面壳

> 正式发行桌面壳已统一收敛至仓库根目录 **`src-tauri/`**（参见 [`docs/design/TAURI_SHELLS_COMPARISON.md`](../../docs/design/TAURI_SHELLS_COMPARISON.md)）。

## 定位说明

- **唯一正式发行壳**：仓库根目录 `src-tauri/`（内置 `muse-engine` sidecar 与 `sidecar-runtime/`，用户无需预装 Python，配合严格 `ipc:` CSP 与简体中文 NSIS 安装器，`scripts/build_sidecar.py` 与 `scripts/muse_e2e.py` 均以此为准）。
- **本目录用途**：保留作为开发与历史参考壳（挂载 `ui-prototype/dist` 前端及 Linux `.deb` 打包验证），不删除、不移动，避免破坏既有 CI 校验；新增发行特性与安装包构建统一在根目录 `src-tauri/` 维护。
