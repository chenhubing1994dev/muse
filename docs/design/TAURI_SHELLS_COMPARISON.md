# 两套 Tauri 桌面壳对比与建议（B2，仅分析，不移动/不删除任何文件）

> 2026-12-06 自主优化 #018。依据：两份 `tauri.conf.json` 只读对比；未改动、未归档任何文件（RB-003 仍待用户拍板）。

| 维度 | 根目录 `src-tauri/` | `desktop/src-tauri/` |
|---|---|---|
| identifier | `com.muse.consciousness` | `local.muse.command-center` |
| 窗口标题 | MUSE · 星枢主控台 | MUSE · 璇玑终端（无边框） |
| 前端来源 | `../client-splash`（静态启动页） | `../../ui-prototype/dist`（Vite 构建，dev 走 127.0.0.1:1420） |
| Python 引擎 | `externalBin: binaries/muse-engine` + `sidecar-runtime/` 资源 → **内置独立引擎，用户无需安装 Python** | 打包 `src/muse/` 源码 + Linux deb 依赖 `python3 >= 3.11` → **依赖系统 Python** |
| CSP | 仅 `ipc:`，最严 | 额外允许 `http://127.0.0.1:*` 与 `https:` |
| 安装器 | NSIS 简体中文、当前用户安装、WebView 静默引导 | 默认 |
| 与现有链路关系 | `scripts/build_sidecar.py`、`muse_e2e.py`（sidecar E1/E2）均指向 sidecar 模型 | README 第五节"桌面壳"条目指向此目录 |

## 建议（待用户确认）
1. **保留根目录 `src-tauri/` 作为发行壳**：它与已真机验证的 sidecar 链路（`muse_e2e` E1 13/13、E2 10/10）一致，开箱即用、CSP 更严。
2. **`desktop/src-tauri/` 作为开发壳保留**，或将其 `ui-prototype` 前端接入并入根壳后再标注废弃；在用户确认前不做任何移动/归档。
3. 若确认，下一步只需：README 第五节与第九节目录导览改指向 `src-tauri/`，并在 `desktop/src-tauri/` 放置 README 说明用途（仍不删除）。
