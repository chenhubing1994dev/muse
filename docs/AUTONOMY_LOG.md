# Muse 自主持续优化日志（AUTONOMY_LOG）

## [000] 2026-12-05T15:35:47+08:00 · STARTUP-BASELINE（启动快照与当前工作区实测基线）
- **安全快照**：`%TEMP%\muse-auto\snapshot-20261205_152603\`（`git_diff_head.patch` 1,477,830 bytes SHA-256 `96bc7941d49b51598a4c2c576d1b88e6b776b1196547b79e06b2dcc7f8c13b87`；`git_status_short.txt` 191 行；`untracked_files.txt` 149 行）。
- **实测基线命令与数字**（所有后续任务对比此实测基线，不引用历史报告）：
  1. `python -m muse.main --check` → `rc=0`（`Muse Muse configuration is valid. Scheduler: disabled`）
  2. `scripts/run_all_checks.py`（`2026-12-05T15:26:29+08:00` → `15:35:47+08:00`）：`verified=4 / failed=1 / skipped=0`
     - `py_compile`（`scripts/` 119 个文件）：`verified`（0 错误，0.2s）
     - `diag_rust_stage`（`crates/muse-skill-core` fmt + clippy `-D warnings` + test）：`verified`（`PASS / verified=True`，19.6s）
     - `pytest 基线`（`D:\venvs\muse_dev`）：`failed`（`rc=1`，**3,315 passed, 19 failed, 1 skipped, 3 warnings, 337 subtests passed**，533.02s，日志 `reports/qw_smoke/pytest_20261205_152649.log`）
     - `ui-prototype 构建`（临时目录）：`verified`（Vite 7.3.7，178 modules，2.4s）
     - `muse_e2e`（sidecar 子进程 E1+E2）：`verified`（`rc=0`，E1 13/13 PASS + E2 10/10 PASS，1.6s）
- **基线失败与警告逐条分类**：
  - **真缺陷 / 代码回归 B0-1（5 项失败）**：`tests/test_video_editable_export.py` 5 个用例报 `VideoProductError: background music loudness analysis failed:`（2026-12-05 12:21–12:30 视频音频混音/响度改动引入的回归）。
  - **真缺陷 / Windows venv 解释器兼容缺陷 B0-2（14 项失败）**：
    - `tests/test_ffmpeg_skill_sandbox.py` 2 项（CPU/内存 Job Object 用例传 `sys.executable`，在 `D:\venvs\muse_dev\Scripts\python.exe` 启动器下因 Job Object `ActiveProcessLimit=1` 拦截二次 `CreateProcessW` 返回 `101`）。
    - `tests/test_video_isolated_executor.py` 10 项 + `tests/test_video_isolated_executor_commander.py` 2 项（Windows AppContainer/隔离执行器下 `sys.executable` 为 venv 重定向器时报 `process start failed (RuntimeError)`）。
  - **真缺陷警告 W0-1（2 条 `PytestUnhandledThreadExceptionWarning`）**：`tests/test_status_api.py::test_system_dashboard_endpoint_is_authenticated_and_read_only` 触发 `_readerthread` `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xc8 in position 1`（对应 Tier A 的 A1a）。
  - **环境跳过 S0-1（1 项 skipped）**：`test_zhenyi_bazi_provider.py::test_real_upstream_engine_matches_muse_with_true_solar_time_enabled`（可选包 `celestial-calendar==0.8.0` 未安装，属 `SKIPPED_ENV`）。
- **回滚**：无（纯只读启动流程）。

## [001] 2026-12-05T15:52:55+08:00 · B0（清零基线 19 项 pytest 回归失败）
- **根因**：① `windows_appcontainer.stage_python_runtime()` 与 `ffmpeg_skill_sandbox._run_bounded()` 未解析 Windows venv 启动器 `pyvenv.cfg` 的 `home` 底层解释器，导致 AppContainer 运行时暂存缺标准库报错、单进程 Job Object（`ActiveProcessLimit=1`）拦截 venv 重定向子进程返回 `101`（共 14 项失败）；② `test_video_editable_export._build_product` 的模拟 FFmpeg 桩未适配 `package_generated_clip` 新增的两遍 `loudnorm` 第一遍 JSON 分析调用（共 5 项失败）。
- **改动文件**：`src/muse/windows_appcontainer.py`、`src/muse/ffmpeg_skill_sandbox.py`、`tests/test_ffmpeg_skill_sandbox.py`、`tests/test_video_editable_export.py`（备份：`%TEMP%\muse-auto\001-B0\`；补丁：`%TEMP%\muse-auto\patches\001-B0.patch`）。
- **验证命令与结果**：
  - 定向与相关测试：`D:\venvs\muse_dev\Scripts\python.exe -m pytest tests/test_ffmpeg_skill_sandbox.py tests/test_video_editable_export.py tests/test_video_isolated_executor.py tests/test_video_isolated_executor_commander.py tests/test_video_product_builder.py -v` → `rc=0`，**119 passed, 0 failed, 9 subtests passed**（72.57s）。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；其中 `pytest` **3,335 passed, 0 failed, 1 skipped, 2 warnings, 337 subtests passed**（559.72s）。
- **与基线对比**：`pytest` 由 `3,315 passed / 19 failed` 提升至 `3,335 passed / 0 failed`（+20 passed，-19 failed）；其余 4 步均保持 `verified`。
- **是否回滚**：否。

## [002] 2026-12-05T16:08:39+08:00 · A1a（`status_api` 与 `video_reviewer_signer` 子进程字节级解码与 `unknown` 降级）
- **根因**：`status_api._query_dashboard_scheduled_tasks()` 与 `video_reviewer_signer._assert_dedicated_service_identity()` 在 `PYTHONUTF8=1` 下调用 `subprocess.run(..., text=True)` 未指定编码与 `errors`，中文 Windows 的 `schtasks.exe`/`whoami.exe` 输出 GBK（`0xc8...`）导致后台 `_readerthread` 抛 `UnicodeDecodeError`、`stdout` 变为空并把已注册任务误判为 `not_registered`。
- **改动文件**：`src/muse/process_utils.py`、`src/muse/status_api.py`、`src/muse/video_reviewer_signer.py`、`tests/test_status_api.py`、`tests/test_video_reviewer_signer.py`（备份：`%TEMP%\muse-auto\002-A1a\`；补丁：`%TEMP%\muse-auto\patches\002-A1a.patch`）。
- **验证命令与结果**：
  - 定向与相关测试：`pytest -W error::pytest.PytestUnhandledThreadExceptionWarning tests/test_status_api.py tests/test_video_reviewer_signer.py tests/test_local_dashboard.py -v` → `rc=0`，**69 passed, 3 subtests passed**（43.59s）；本机实调 `_query_dashboard_scheduled_tasks()` 返回两个已注册计划任务均为 `ready`。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,337 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（560.41s）。
- **与基线对比**：对比实测基线 #000（`3,315 passed / 19 failed / 3 warnings`）与 #001（`3,335 passed / 0 failed / 2 warnings`），新增 +2 passed，且最后 2 条 `_readerthread` `UnicodeDecodeError` 警告彻底清零（`0 warnings`）。
- **是否回滚**：否。

## [003] 2026-12-05T16:22:53+08:00 · A1b-1（`src/muse`、`tests/media_fixtures`、`build_sidecar` 子进程编码收口 + `src/muse` AST 守卫）
- **根因**：`src/muse/model_supervisor.py` 2 处 `schtasks.exe` 调用使用 `text=True` 未指定编码；`tests/media_fixtures.py` 2 处 FFmpeg 调用与 `scripts/build_sidecar.py` `rustc -vV` 调用使用 `text=True` 未指定 `encoding/errors`。
- **改动文件**：`src/muse/model_supervisor.py`、`tests/test_model_supervisor.py`、`tests/media_fixtures.py`、`scripts/build_sidecar.py`（备份：`%TEMP%\muse-auto\003-A1b-1\`；补丁：`%TEMP%\muse-auto\patches\003-A1b-1.patch`）。
- **验证命令与结果**：
  - 定向测试：`pytest tests/test_model_supervisor.py tests/test_video_editable_export.py -v` → `rc=0`，**25 passed**（9.28s）。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,339 passed, 0 failed, 1 skipped, 0 warnings**（560.48s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed`）与 #002（`3,337 passed / 0 failed`），新增 +2 passed，0 回归，0 警告。
- **是否回滚**：否。

## [004] 2026-12-05T16:34:59+08:00 · A1b-2（首批 4 个 `scripts/` 媒体与录制脚本子进程编码收口）
- **根因**：`muse-prometheus-film.py`、`muse-prometheus-teaser.py`、`record_dashboard_capture.py`、`smoke_contact_sheet.py` 中共 5 处 `subprocess.run(..., text=True)` 未传 `encoding/errors`。
- **改动文件**：`scripts/muse-prometheus-film.py`、`scripts/muse-prometheus-teaser.py`、`scripts/record_dashboard_capture.py`、`scripts/smoke_contact_sheet.py`、`tests/test_model_supervisor.py`（备份：`%TEMP%\muse-auto\004-A1b-2\`；补丁：`%TEMP%\muse-auto\patches\004-A1b-2.patch`）。
- **验证命令与结果**：
  - 定向验证：`smoke_contact_sheet.py` 实跑 `rc=0`（`MUSE_CONTACT_SHEET_SMOKE_OK`）；`pytest tests/test_model_supervisor.py -v` → **19 passed**（1.98s）。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,340 passed, 0 failed, 1 skipped, 0 warnings**（564.26s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed`）与 #003（`3,339 passed / 0 failed`），+1 passed，0 回归，0 警告。
- **是否回滚**：否。

## [005] 2026-12-05T16:46:30+08:00 · A1b-3（Antigravity 执行中断并回滚，由 Gemini-ccc 接管补记）
- **现象**：全量验证触发与本任务无关的偶发失败 `tests/test_intake_runtime.py::IntakeRuntimeTests::test_concurrent_outbox_dispatchers_share_one_idempotent_task`（`PermissionError: [WinError 32]` 无法删除 `tasks.sqlite3`），原 `005` 的 5 个文件已由 Antigravity 用 `%TEMP%\muse-auto\005-A1b-3\` 备份完整恢复（接管时逐文件 SHA-256 核对一致）。
- **是否回滚**：是（无补丁导出，待 T3 重做）。

## [000-HANDOFF] 2026-12-05T18:36:39+08:00 · 接管只读核对（Gemini-ccc 实跑）
- **工作区与补丁**：`main @ 3482861`，`git status --short` 206 项，`git diff HEAD --stat` 101 files changed；`%TEMP%\muse-auto\patches\` 含 `001-B0`、`002-A1a`、`003-A1b-1`、`004-A1b-2`。已获取 `.autonomy\LOCK`（`Gemini-ccc`）。
- **接管实测基线**：`scripts/run_all_checks.py`（venv 启动器实跑）→ `rc=1`（`verified=3 / failed=2 / skipped=0`）；`pytest` **3,339 passed / 1 failed / 1 skipped / 0 warnings / 337 subtests passed**（582.93s，唯一失败即 006-F1）；`muse_e2e` E1 13/13、E2 9/10（venv 启动器 PID 重定向导致 `ready_reports_own_pid` 失败，排入 T2）。
- **006-F1 实证根因**：日志 `reports/qw_smoke/pytest_20261205_163704.log:3573-3580` 显示 `TaskQueue.__init__` 建表缺 `previous_hash/event_hash` 引发并发 `ALTER TABLE` 报 `duplicate column name`，且建表/迁移段异常未关闭 `self._connection`，导致 traceback 持有句柄触发 `WinError 32`。
- **是否回滚**：否（纯只读核对）。

## [006] 2026-12-05T20:32:09+08:00 · F1（根治 SQLite 并发建表竞态与构造异常句柄泄漏）
- **根因**：① `TaskQueue.__init__` 建表 `task_events` 缺 `previous_hash/event_hash` 且建表/加列迁移未在 `BEGIN IMMEDIATE` 中串行化，并发首次打开同一库时后到线程抛 `sqlite3.OperationalError: duplicate column name`；② `TaskQueue.__init__` 建表/迁移段与 `TriggerStore.__init__` 缺少 `try/except BaseException` 关闭连接保护，异常栈帧持有句柄导致 Windows 删除临时目录报 `WinError 32`。
- **改动文件**：`src/muse/task_queue.py`、`src/muse/intake.py`、`tests/test_intake_runtime.py`（备份：`%TEMP%\muse-auto\006-F1\`；补丁：`%TEMP%\muse-auto\patches\006-F1.patch`）。
- **验证命令与结果**：
  - RED：`pytest tests/test_intake_runtime.py -v` → 3 个新增回归测试全部稳定复现 `duplicate column name` / `WinError 32` 失败（`3 failed, 16 passed`）。
  - GREEN 定向：`pytest tests/test_intake_runtime.py tests/test_intake.py tests/test_task_queue.py -v` → **87 passed, 3 subtests passed**（6.50s）；并发用例连续 **20/20** 通过。
  - 全量聚合：`py -3.11 scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,343 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（575.29s）。
- **与接管基线对比**：对比接管基线（`3/5 verified`，`3,339 passed / 1 failed / 1 skipped / 0 warnings`），+4 passed，-1 failed，全量恢复 **5/5 全绿**。
- **是否回滚**：否。

## [007] 2026-12-05T20:44:04+08:00 · E2（修复 `scripts/muse_e2e.py` 在 Windows venv 启动器下的 `ready_reports_own_pid` 失败）
- **根因**：在 Windows 上使用 `D:\venvs\muse_dev\Scripts\python.exe` 运行 `muse_e2e.py` 时，`sys.executable` 为 venv 重定向器，子进程实际由底层 `python.exe` 承载，导致 `ready.pid != proc.pid`。
- **改动文件**：`scripts/muse_e2e.py`、`tests/test_muse_e2e.py`（备份：`%TEMP%\muse-auto\007-E2\`；补丁：`%TEMP%\muse-auto\patches\007-E2.patch`）。保持 `ready.pid == proc.pid` 严格相等校验不放宽，同时通过 `pyvenv.cfg` 解析底层解释器并保留 venv `site-packages`；另核对 `scripts/Resolve-MusePython.ps1` 用法一致。
- **验证命令与结果**：
  - RED：`pytest tests/test_muse_e2e.py -v` → 3 failed（含 `ready.pid=34456 actual_pid=19428`）。
  - GREEN 定向：`pytest tests/test_muse_e2e.py -v` → **3 passed**（0.35s）；venv 与 `py -3.11` 双路径直跑 `scripts/muse_e2e.py` 均 **PASS**（E1 13/13、E2 10/10）。
  - 全量聚合：`D:\venvs\muse_dev\Scripts\python.exe scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,346 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（574.75s）。
- **与接管基线对比**：对比接管基线（`3/5 verified`，`3,339 passed / 1 failed`），+7 passed，-1 failed，全量 **5/5 全绿**。
- **是否回滚**：否。

## [008] 2026-12-05T21:51:30+08:00 · A1b-3（全量聚合暴露无关偶发缺陷 `test_video_isolated_executor`，按红线先回滚并优先根治 F2）
- **现象**：4 个 `scripts/validate_*.py`（13 处）编码收口与定向测试（`test_model_supervisor.py` 19 passed + 2 个 validate 脚本实跑 `rc=0`）均通过，但全量 `scripts/run_all_checks.py` 中与本改动无关的 `tests/test_video_isolated_executor.py::IsolatedVideoExecutorTests::test_commander_cancellation_completes_process_and_staging_cleanup` 报 `'cleanup_incomplete' != 'cancelled'`（`tree_cleanup_verified=False`，其余 3,345 passed）。
- **定位根因**：本机当前有 16 个已退出父 PID 仍被孤儿常驻进程（如 `psmux.exe`、`Alma.exe`、`chrome.exe`）通过 `th32ParentProcessID` 引用；`video_isolated_executor._windows_process_tree()` 仅比对 `th32ParentProcessID` 未校验进程创建时间（`GetProcessTimes`）或 Job Object 成员关系，一旦子进程复用旧父 PID 即把无关常驻进程误纳入 `observed_pids`，且收尾处对子孙 PID 缺少有界等待循环。
- **回滚与切换**：已用 `%TEMP%\muse-auto\008-A1b-3\` 原件恢复全部 5 个文件并校验 SHA-256 一致；按「先清零真实/偶发基线缺陷」优先级转入 `[009] F2` 根治该缺陷，随后在 `[010]` 重做 `A1b-3`。
- **是否回滚**：是（无补丁导出，转入 `009-F2`）。

## [009] 2026-12-05T22:06:55+08:00 · F2（根治 `video_isolated_executor` Windows 父 PID 复用假阳性与 Job Object 子孙进程退出等待竞态）
- **根因**：Windows 下父进程退出后孤儿常驻进程的 `th32ParentProcessID` 保持不变，一旦隔离执行器子进程复用该旧 PID，`_windows_process_tree()` 仅比对 `th32ParentProcessID` 会把宿主无关常驻进程误判为子进程导致 `tree_cleanup_verified=False`（`cleanup_incomplete`）；同时 `TerminateJobObject` 异步收尾缺少对 `observed_pids` 的短时有界轮询。
- **改动文件**：`src/muse/video_isolated_executor.py`、`tests/test_video_isolated_executor.py`（备份：`%TEMP%\muse-auto\009-F2\`；补丁：`%TEMP%\muse-auto\patches\009-F2.patch`）。新增 `IsProcessInJob` 句柄归属核验、`GetProcessTimes` 创建时间因果性校验与 `_wait_windows_pids_exited()` 有界轮询，保持真实未退出时 fail-closed。
- **验证命令与结果**：
  - RED：`pytest tests/test_video_isolated_executor.py -k "recycled_parent_pid or wait_windows_pids_exited" -v` → **2 failed**（100% 确定性复现 `'cleanup_incomplete' != 'cancelled'`）。
  - GREEN 定向与压力：`pytest tests/test_video_isolated_executor.py tests/test_video_isolated_executor_commander.py -v` → **35 passed, 2 subtests passed**（20.57s）；取消与进程树超时连续 **5/5** 轮通过。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,348 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（554.64s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed`）与 #007（`3,346 passed / 0 failed`），新增 +2 passed，0 失败，0 警告，全量 **5/5 全绿**。
- **是否回滚**：否。

## [010] 2026-12-05T22:18:20+08:00 · A1b-3（4 个 `scripts/validate_*.py` 共 13 处子进程编码收口与 AST 守卫扩展）
- **根因**：`validate_campaign_landing_preview.py`（2 处）、`validate_commercial_assets.py`（1 处）、`validate_ffmpeg_skill.py`（9 处）、`validate_neonclipping_cantonese_asr.py`（1 处）中 `subprocess.run(..., text=True)` 未显式指定 `encoding` 与 `errors`。
- **改动文件**：`scripts/validate_campaign_landing_preview.py`、`scripts/validate_commercial_assets.py`、`scripts/validate_ffmpeg_skill.py`、`scripts/validate_neonclipping_cantonese_asr.py`、`tests/test_model_supervisor.py`（备份：`%TEMP%\muse-auto\010-A1b-3\`；补丁：`%TEMP%\muse-auto\patches\010-A1b-3.patch`）。
- **验证命令与结果**：
  - RED：`pytest tests/test_model_supervisor.py -v` → **1 failed, 18 passed**（捕获全部 13 处违规）。
  - GREEN 定向：`pytest tests/test_model_supervisor.py -v` → **19 passed**（1.89s）；直跑 `validate_campaign_landing_preview.py` 与 `validate_commercial_assets.py` 均 `rc=0` PASS。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,348 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（561.81s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed`）与 #009（`3,348 passed / 0 failed`），0 回归，0 警告，全量 **5/5 全绿**。
- **是否回滚**：否。

## [011] 2026-12-05T22:30:40+08:00 · A1b-4（收口剩余 4 个 `scripts/` 共 11 处子进程编码并将 AST 守卫全量覆盖 `scripts/`）
- **根因**：`validate_prompt_engine.py`（1 处）、`validate_video_audio_mix.py`（1 处）、`validate_video_highlights.py`（1 处）、`verify_remotion_motion.py`（8 处）中 `subprocess.run(..., text=True)` 未显式传 `encoding` 与 `errors`。
- **改动文件**：`scripts/validate_prompt_engine.py`、`scripts/validate_video_audio_mix.py`、`scripts/validate_video_highlights.py`、`scripts/verify_remotion_motion.py`、`tests/test_model_supervisor.py`（备份：`%TEMP%\muse-auto\011-A1b-4\`；补丁：`%TEMP%\muse-auto\patches\011-A1b-4.patch`）。AST 守卫已覆盖 `scripts/**/*.py` 全部 119 个脚本。
- **验证命令与结果**：
  - RED：`pytest tests/test_model_supervisor.py -v` → **1 failed, 18 passed**（捕获全部 11 处违规）。
  - GREEN 定向：`pytest tests/test_model_supervisor.py -v` → **19 passed**（2.27s）；直跑 `validate_prompt_engine.py`（`MUSE_PROMPT_ENGINE_VALIDATION_OK`）与 `validate_video_audio_mix.py`（`MUSE_BGM_VIDEO_MUX_FFMPEG_OK`）均 `rc=0`。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,348 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（557.44s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed`）与 #010（`3,348 passed / 0 failed`），0 回归，0 警告，全量 **5/5 全绿**。
- **是否回滚**：否。

## [012] 2026-12-05T22:48:30+08:00 · A1b-5（收口 5 个 `tests/` 共 7 处子进程编码并将 AST 守卫全量覆盖 `tests/`）
- **根因**：`test_daemon_lifecycle_integration.py`（2 处 `Popen`）、`test_openmotion_render_qa.py`（1 处）、`test_video_herk_edit_kit.py`（1 处）、`test_video_shotcraft.py`（2 处）、`test_video_talking_head_adapter.py`（1 处）中 `text=True` 未显式传 `encoding/errors`。
- **改动文件**：`tests/test_daemon_lifecycle_integration.py`、`tests/test_openmotion_render_qa.py`、`tests/test_video_herk_edit_kit.py`、`tests/test_video_shotcraft.py`、`tests/test_video_talking_head_adapter.py`（备份：`%TEMP%\muse-auto\012-A1b-5\`；补丁：`%TEMP%\muse-auto\patches\012-A1b-5.patch`）。至此 `src/muse`、`scripts/`、`tests/`、`tools/`、`ember-fire/` 全仓 AST 子进程编码守卫全部落地清零。
- **验证命令与结果**：
  - RED：`pytest tests/test_daemon_lifecycle_integration.py -k subprocess_encoding -v` → **1 failed**（捕获全部 7 处违规）。
  - GREEN 定向：`pytest tests/test_daemon_lifecycle_integration.py tests/test_openmotion_render_qa.py tests/test_video_herk_edit_kit.py tests/test_video_shotcraft.py tests/test_video_talking_head_adapter.py tests/test_model_supervisor.py -v` → **68 passed, 0 warnings**（23.17s）。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,349 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（569.31s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed / 3 warnings`）与 #011（`3,348 passed / 0 failed`），新增 +1 passed（对比 #000 净增 +34 passed，-19 failed，-3 warnings），全量 **5/5 全绿**。
- **是否回滚**：否。

## [013] 2026-12-05T23:01:50+08:00 · A2（修复 `reporting.py` 读取已归档 `docs/PROGRESS.md` 输出「证据类型说明」缺陷 + 同步 10 任务里程碑）
- **根因**：`docs/PROGRESS.md` 已于 2026-11-30 归档为说明页（末尾小节为 `## 证据类型说明`），而 `src/muse/reporting.py` 的 `_latest_progress_note()` 仍固定读取该文件最后小节，导致所有半小时报告恒定输出「证据类型说明」。
- **改动文件**：`src/muse/reporting.py`、`tests/test_reporting.py`、`CHANGELOG.md`、`QUICK_STATE.md`（备份：`%TEMP%\muse-auto\013-A2\`；补丁：`%TEMP%\muse-auto\patches\013-A2.patch`）。改为优先解析 `CHANGELOG.md` / `QUICK_STATE.md` 最新条目并识别忽略归档桩，源缺失时明确输出 `Source missing`；同步将 `#001–#013` 里程碑摘要更新至 `CHANGELOG.md` 与 `QUICK_STATE.md`。
- **验证命令与结果**：
  - RED：实调 `_latest_progress_note(ROOT)` 返回 `('证据类型说明', [])`；`pytest tests/test_reporting.py -v` → **3 failed, 4 passed**。
  - GREEN 定向：`pytest tests/test_reporting.py tests/test_watchdog.py tests/test_idle_watch.py -v` → **31 passed**（3.90s）；实调 `_resolve_latest_progress_note(ROOT)` 返回 `CHANGELOG.md` 最新 2026-12-05 条目。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,352 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（571.88s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed`）与 #012（`3,349 passed / 0 failed`），新增 +3 passed，0 回归，0 警告，全量 **5/5 全绿**。
- **是否回滚**：否。

## [014] 2026-12-05T23:13:45+08:00 · A3（补齐 `tests/conftest.py` 环回 `NO_PROXY` 自动保护）
- **根因**：本机存在系统代理 `http://127.0.0.1:7890`（`HTTP_PROXY`/`HTTPS_PROXY`/`ALL_PROXY`），当不带 `NO_PROXY` 直接裸跑 `pytest` 时，`urllib.request.urlopen` 请求环回地址 `127.0.0.1`（尤其带伪造 `Host: attacker.example` 的安全用例）被代理拦截返回 502 空响应体，触发 `JSONDecodeError`。
- **改动文件**：`tests/conftest.py`（新增）、`tests/test_conftest_no_proxy.py`（新增）（备份：`%TEMP%\muse-auto\014-A3\`；补丁：`%TEMP%\muse-auto\patches\014-A3.patch`）。在 `conftest` 导入、`pytest_configure` 与每条用例 `pytest_runtest_setup` 处自动将 `127.0.0.1,localhost,::1` 幂等并入 `NO_PROXY`/`no_proxy`（保留用户已有配置与 `*` 通配符）。
- **验证命令与结果**：
  - RED：剔除 `NO_PROXY` 后裸跑 `pytest tests/test_gemini_sidecar_api.py -k test_wrong_origin_host_and_missing_csrf_are_rejected -v` → `rc=1`（稳定复现 `JSONDecodeError: Expecting value`）。
  - GREEN 定向：剔除调用端 `NO_PROXY` 后裸跑 `pytest tests/test_conftest_no_proxy.py tests/test_gemini_sidecar_api.py tests/test_daemon_lifecycle_integration.py -v` → **29 passed, 2 subtests passed**（16.40s）。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,356 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（573.97s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed`）与 #013（`3,352 passed / 0 failed`），新增 +4 passed，0 回归，0 警告，全量 **5/5 全绿**。
- **是否回滚**：否。

## [015] 2026-12-05T23:28:30+08:00 · A4（修复 `ignite_live_gates.py` 盲选损坏 `.venv` 启动器、补齐升级档案测试命令守卫并同步 `README.md` 实测快照）
- **根因**：① `scripts/ignite_live_gates.py` 的 `_python()` 仅判断 `.venv\Scripts\python.exe` 文件存在即返回，在本机 Low Mandatory Level 标签下调用即报 `rc=106 (No pyvenv.cfg file)`；② `README.md` 顶部状态快照与命令示例仍停留在 `2026-11-24（B390）/ 2,475 tests` 及损坏的 `.\.venv\Scripts\python.exe` 示例。
- **改动文件**：`scripts/ignite_live_gates.py`、`README.md`、`tests/test_inspiration_evolution.py`（备份：`%TEMP%\muse-auto\015-A4\`；补丁：`%TEMP%\muse-auto\patches\015-A4.patch`）。至此 Tier A（A1a、A1b-1..5、A2、A3、A4）全部清零。
- **验证命令与结果**：
  - RED：实调 `ignite_live_gates._python()` 返回损坏 `.venv`（`rc=106`）；`pytest tests/test_inspiration_evolution.py -k test_dossier_and_readme_and_ignite_never_rely_on_broken_repo_venv -v` → **1 failed**。
  - GREEN 定向：`pytest tests/test_inspiration_evolution.py tests/test_model_supervisor.py tests/test_daemon_lifecycle_integration.py -v` → **40 passed**（19.24s）；`ignite_live_gates.py --check-only --json` → `rc=0`。
  - 全量聚合：`scripts/run_all_checks.py` → `rc=0`，**verified=5 / failed=0 / skipped=0**；`pytest` **3,357 passed, 0 failed, 1 skipped, 0 warnings, 337 subtests passed**（580.91s）。
- **与基线对比**：对比 #000（`3,315 passed / 19 failed`）与 #014（`3,356 passed / 0 failed`），新增 +1 passed（对比 #000 净增 +42 passed，-19 failed，-3 warnings），全量 **5/5 全绿**。
- **是否回滚**：否。

## [016] 2026-12-06T00:08:00+08:00 · C1（实现 Rust `SubtitleTimelineSkill`，首个真实业务技能接入 `muse-skill-core`）
- **内容**：新增 `crates/muse-skill-core/src/subtitle_timeline.rs`（纯函数执行、Unicode 字符计数、中英混排空白保留、相邻词重叠确定性截断、超长单词独占一条、`max_chars/max_duration_ms == 0` 返回 `SkillError::InvalidInput`、SRT 渲染、编排层 `execute_and_record_provenance` 以 SHA-256 输入哈希登记来源链）；`skill.rs` 新增 `InvalidInput` 变体；`lib.rs` 导出；同步更新 `docs/COVERAGE.md`（升级为已验证）与 `docs/BLOCKERS.md`（RB-001 解除、RB-004 第 2 步落地）。
- **改动文件**：`crates/muse-skill-core/src/{subtitle_timeline.rs(新),skill.rs,lib.rs}`、`docs/COVERAGE.md`、`docs/BLOCKERS.md`（备份：`%TEMP%\muse-auto\016-C1\`）。
- **验证**：`cargo fmt --check` rc=0；`cargo clippy --all-targets -- -D warnings` rc=0（首轮 1 处 unused import 已修）；`cargo test` **32 passed / 0 failed**（新增 10）。全量 `scripts/run_all_checks.py` → **5/5 verified**。
- **是否回滚**：否。
- **插入事项（用户指令 00:07）**：已启动 GitHub Desktop（`main` 分支，221 项未提交改动）；提交与推送由用户在 GUI 中审阅后执行，本自主循环不执行 `git commit/push`。

## [017] 2026-12-06T00:10:10+08:00 · C2（`muse-planner` / `muse-scheduler` 设计文档与接口草案，仅文档）
- **内容**：新增 `docs/design/MUSE_PLANNER_SCHEDULER.md`：明确两者为 Commander 可调用的纯库（不持有队列/不派发），给出 DAG 校验（键唯一、依赖、Kahn 环检测、技能 blocked 拒绝）与批次选择（GPU 串行且仅 `Free`、CPU 受实测槽位与硬上限、付费技能排除、`Unknown` fail-closed）接口与验收清单；接入生产前置为 B1。
- **验证**：纯文档，无代码改动，基线不受影响（沿用 #016 的 5/5 verified）。
- **是否回滚**：否。

## [018] 2026-12-06T00:11:30+08:00 · B2（两套 Tauri 壳对比分析，仅文档）
- **内容**：新增 `docs/design/TAURI_SHELLS_COMPARISON.md`，对比 identifier/前端来源/引擎打包方式/CSP/安装器；建议保留根目录 `src-tauri/`（内置 sidecar 引擎、CSP 更严、与已验证 `muse_e2e` 链路一致）为发行壳。未移动、未删除任何文件，取舍写入 `PENDING_HUMAN.md` 待确认。
- **验证**：纯文档，基线不受影响。
- **是否回滚**：否。

### [019] B3 — `status_api` / `commander_routes` 灵感写入口 Commander 票据闭环与 P1-11 账实对齐（2026-12-06）
- **核查结论**：`POST /api/v1/inspirations`、`POST /api/v1/inspirations/evolve`、`POST /api/v1/control/xuanshu/hypotheses`、`daemon`、`radar`、`rollback` 已于 T2 统一经 `muse.commander_routes.submit_and_wait` 提交票据并用 `require_commander_ticket` 防绕过，但 `tests/` 缺少直接回归测试且 `docs_quick_state/03_ISSUES_LEDGER.md` P1-11 仍标 `🔴 旧入口`。
- **改动**：新增 `tests/test_commander_routes.py`（6 项回归：防绕过 `BypassCommanderError` + 哈希链 `bypass_audit.jsonl`、票据回执与同库幂等重放、跨库隔离、GPU/产品进化 medium 风险 `pending_approval`、`KILL_SWITCH` 熔断阻断、玄枢假设标签写入与过期票据拒绝）；更新 `docs_quick_state/03_ISSUES_LEDGER.md` P1-11 为 `🟢 已收口`。
- **验证**：`pytest tests/test_commander_routes.py tests/test_status_api.py tests/test_inspiration_evolution.py tests/test_b391_p2_hardening.py tests/test_workflow_a_live_research.py -v` **104 passed / 0 failed**（`muse-video-factory`）；补丁已导出 `%TEMP%\muse-auto\patches\019-B3.patch`。

### [020] B4 — 视频完成自动触发 `publish_gate`（P1-06 收口与自定义库修复，2026-12-06）
- **根因**：`video_task_worker.py` 两处成功提交路径已调用 `trigger_publish_bundle_after_video`，但 `commit_approved_ticket` 未传 `relative_path` 且未传 `self.database`，导致 `workflow_c.resolve_video_package_dir` 硬编码读取 `ws/data/initiatives/muse.sqlite3`，在自定义库路径下报 `sqlite3.OperationalError`，且仓库缺少针对该自动钩子的回归测试、`03_ISSUES_LEDGER.md` P1-06 仍标 `🔴 自动触发`。
- **改动**：`src/muse/workflow_c.py`（`resolve_video_package_dir` / `on_video_completed` / `video_bundle` 支持可选 `initiative_db` 与显式缺失报错）；`src/muse/video_task_worker.py`（`trigger_publish_bundle_after_video` 及两处提交点透传 `initiative_db=self.database`）；新增 `tests/test_video_publish_hook.py`（RED→GREEN：自定义库自动触发打包+幂等+`publish_allowed=False`+残缺包安全降级+越界路径拒绝）；同步 `docs_quick_state/03_ISSUES_LEDGER.md` P1-06 为 `🟢 已收口`。
- **验证**：`pytest tests/test_video_publish_hook.py tests/test_video_task_worker.py -v` **51 passed / 0 failed**（`muse-video-factory`）；补丁已导出 `%TEMP%\muse-auto\patches\020-B4.patch`。

### [021] B5 — `AutoresearchEvaluator` Commander Worker 治理加固与文档同步（2026-12-06）
- **核查结论**：`src/muse/autoresearch_runner.py` 已落地 3 票据 Commander DAG（`autoresearch.baseline` → `candidate` → `evaluate`）、人工审批门与 OS 沙箱执行，但缺少“提交后篡改脚本”“guardrail 越界丢弃不建提案且不写 User Track”“`KILL_SWITCH` 熔断”3 项回归测试，且 `docs/AUTORESEARCH_FUSION.md` 仍将 Commander Worker 列为未完成项。
- **改动**：在 `tests/test_autoresearch_governance.py` 新增 3 项回归测试（防篡改 `PermissionError`、guardrail `discard` 零提案 + `DualTrackMemory.contamination_audit()` 零 User Track 污染、`KILL_SWITCH` 阻断）；更新 `docs/AUTORESEARCH_FUSION.md` 区分已落地 Commander 闭环与剩余 AMD 训练后端工作。
- **验证**：`pytest tests/test_autoresearch_governance.py tests/test_autoresearch_adapter.py tests/test_research_autoresearch_philosophy_loop.py -v` **19 passed / 0 failed**（`muse-video-factory`）；补丁已导出 `%TEMP%\muse-auto\patches\021-B5.patch`。
