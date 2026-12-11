# B401 — FFmpeg 隔离执行器输出路径防护

日期：2026-12-04  
范围：`src/muse/ffmpeg_skill_sandbox.py`、`tests/test_ffmpeg_skill_sandbox.py` 与本报告。

## 发现

`execute_ffmpeg_sandboxed()` 原先先执行 `output_root.mkdir(parents=True)`，之后才检查输出目录是否位于 `workspace_root`。当调用者传入工作区外的路径，或工作区内指向外部目录的符号链接后缀路径时，函数虽然最终抛出 `ValueError`，但拒绝之前已经在工作区外创建目录。

该问题由两项回归测试复现：
- 绝对输出路径位于 workspace 外：拒绝后外部目录已存在。
- 输出路径经过指向 workspace 外部的目录符号链接：拒绝后链接目标目录已存在。

## 修复

1. 对输出根路径先做绝对路径规范化。
2. 在任何目录创建之前检查符号链接/reparse ancestors，并解析候选路径后验证其仍位于 workspace 内。
3. 通过预检后才创建输出根目录；创建后再次检查并固定规范路径。
4. 对 `.muse-ffmpeg-jobs` 临时工作目录执行创建前与创建后的边界检查。
5. 对最终输出父目录先验证再创建，创建后重新验证，并使用规范化后的父目录进行发布。

没有放宽输入 allowlist、协议白名单、AppContainer、Job Object、资源限制、输出大小、FFprobe QA 或发布条件。

## 验证证据

- 修复前：新增的 2 项回归测试均失败；两项均观察到越界目录被创建。
- 修复后：2 项回归测试通过。
- Python 3.11 `py_compile`：生产模块与测试模块均通过。
- `tests.test_ffmpeg_skill_sandbox`：**13 tests passed，0 failures，0 errors，0 skipped**，约 15.9 秒。
- 本轮完整专项包含真实 MP4 剪切/转码/字幕/FFprobe/响度检查，以及 Windows AppContainer 文件隔离、网络隔离、Job Object 进程数、CPU 和内存限制测试。

## 备份与边界

修改前原件备份：
- `.qw-backups/20261204/ffmpeg_skill_sandbox.py.orig` — SHA-256 `6c519c8b9799b623205e4cce22aac3d93356351f43c8c03467deec8b55be0214`
- `.qw-backups/20261204/test_ffmpeg_skill_sandbox.py.orig` — SHA-256 `a0c798b5f82c93dc42ca6adfd7ed6cf547da597365192cb4bca6bc567ec7de88`

未安装依赖、未联网、未启动真实上游服务、未触碰 8080 服务或旧 PSMUX Job。测试通过独立 PSMUX session 执行。没有对其余工作区变更执行清理、暂存、提交、切分支或重置。

## 未覆盖

本报告只证明上述 FFmpeg 隔离执行器路径创建顺序缺陷已修复。它不代表 Muse 全仓 pytest、Rust、UI、Tauri、Gemini、OpenMotion、TTS 或真实发布链路均已完成验收。
