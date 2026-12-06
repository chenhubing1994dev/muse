# COVERAGE — 旧功能 → Rust 新实现 覆盖矩阵

> 最新实测更新（2026-12-06）：`crates/muse-skill-core`（含 `planner.rs`、`scheduler.rs`、`storyboard_timing.rs`、`subtitle_timeline.rs`、`muse_skill_cli.rs`）已通过 `scripts/diag_rust_stage.py`（`fmt`/`clippy -D warnings`/`cargo test` 全绿），并经 `src/muse/rust_skill_bridge.py` 正式接入 `commander_planner.py`、`commander_api.py` 与 `one_click_video.py` 真实一键出片链路（实测 `skill.storyboard.timing` 658 帧 + `skill.subtitle.timeline` 3 cues，详见 `reports/MUSE_TEST_EVIDENCE.md`）。
> 初始生成：2026-11-30（AWS Quick）。与 `docs/ROADMAP.md` 配套；读取顺序建议先看 ROADMAP 再看本文件。
> 列定义：**旧功能**＝当前 `src/muse/`（Python，227+ 模块，见 `QUICK_STATE.md` 模块矩阵）里已存在、已验证或部分验证的能力。**Rust 新实现**＝对应 Rust crate 当前状态。**验证方式**＝该行状态依据的真实证据来源。**验证结果**＝原文引用的真实数字，不新增判断。
> 结论先置：截至本轮盘点，**Rust 侧除桌面壳与反向代理壳外没有任何业务技能实现**；下表因此绝大多数「Rust 新实现」列为「未开始」。这是本次全面盘点的核心发现，必须如实呈现，不得为了让覆盖矩阵看起来更完整而少报。

## 现有 Rust 代码清点（覆盖矩阵的分母基础）

> **2026-12-05 实测更新（#016 C1）**：`crates/muse-skill-core` 已完成 Slice 1（技能契约 + 注册中心 + 项目上下文）与 Slice 2（`SubtitleTimelineSkill` 字幕时间轴切分技能），并在本机通过 `cargo fmt --check`、`cargo clippy --all-targets -- -D warnings` 与 `cargo test`（**32 passed / 0 failed**）。

### `crates/muse-skill-core`（Slice 1 + Slice 2：技能契约、注册中心、项目上下文与字幕时间轴技能）

| 文件 | 内容 | 单测数 | 状态 |
|---|---|---|---|
| `src/skill.rs` | `Skill`/`ErasedSkill` trait、`SkillId`/`SkillMetadata`/`SkillHealth`/`ResourceKind`/`CostKind`/`RetryPolicy`/`BackoffStrategy`/`SkillError`（含 `InvalidInput`） | 5 | 已验证（`cargo test` + `clippy -D warnings`） |
| `src/registry.rs` | `SkillRegistry`（内存注册表）+ `RegistryPolicy`（TOML 策略文件：启停/成本覆盖）+ 健康报表（依赖缺失/策略禁用/探测不可用均显式阻断并给原因） | 6 | 已验证（`cargo test` + `clippy -D warnings`） |
| `src/project_context.rs` | `ProjectContext`（SQLite，版本化迁移）+ Project/ResearchNote/Inspiration/QaReport/Provenance CRUD + 来源链递归回溯 | 11 | 已验证（`cargo test` + `clippy -D warnings`） |
| `src/subtitle_timeline.rs` | `SubtitleTimelineSkill`（`skill.subtitle.timeline`）：纯函数词时间戳断句、Unicode 字符计数、中英混排空白保留、重叠截断、SRT 格式化与编排层 `execute_and_record_provenance`（FIPS 180-4 SHA-256 输入哈希） | 10 | 已验证（`cargo test` + `clippy -D warnings`） |
| `src/error.rs` | `RegistryError`、`ContextError` | 0（被上面测试间接覆盖） | 已验证 |

**验证证据（2026-12-05 真机执行）**：`scripts/diag_rust_stage.py` 与 `scripts/run_all_checks.py` 实跑 `cargo fmt --check`（rc=0）、`cargo clippy --all-targets -- -D warnings`（rc=0）、`cargo test`（**32 passed / 0 failed**）。

**当前明确排除在本 crate 范围外的事**：
- 除字幕时间轴切分外，研究/文案/分镜/镜头生成/配音/合成/质检/导出等技能仍在 Python 侧。
- 没有把 Python 侧的 `CapabilityRegistry`/`CommanderPlanner`/`resource_governor`/`TaskQueue` 替换或收编；`muse-skill-core` 是独立的新设施，与它们并存（取舍见 RB-004）。
- `ProjectContext` 的 SQLite 文件是全新文件，不读写 `src/muse/` 现有的任何 SQLite 库，两边数据不互通。

| 路径 | 用途 | 规模 | 备注 |
|---|---|---|---|
| `src-tauri/` | Tauri v2 桌面壳：窗口、托盘、sidecar 子进程启动、硬件信息、崩溃/备份处理 | 7 个 `.rs` 文件（`main/lib/sidecar/hardware/tray/crash/backup`） | 不含任何技能/编排逻辑 |
| `desktop/src-tauri/` | 与上面同名的第二份 Tauri 壳 | 结构同上（`Cargo.lock/toml`、`build.rs`、`capabilities/`、`gen/`、`icons/`、`src/`、`target/`） | **与 `src-tauri/` 疑似重复**，本轮未读取其 `src/` 内容逐文件比对；取舍未决，见 `docs/BLOCKERS.md` RB-003 |
| `server/rust/` | axum 反向代理 + 静态门户托管 + 受管子进程生命周期 | 1 个 `main.rs` + `Cargo.toml` | README 明文声明"不是第二套调度器"；状态/任务/审批/记忆/研究全部仍在 Python |

没有发现任何 Rust 文件实现：技能 trait、DAG 规划器、调度器、研究/灵感/文案/分镜/镜头生成/配音/字幕/合成/质检/导出中的任何一项业务逻辑。

## 覆盖明细

| 旧功能（Python） | 对应模块 | Rust 新实现 | 验证方式 | 验证结果 |
|---|---|---|---|---|
| Commander 调度 / DAG 依赖 / 审批 / Kill Switch | `muse_commander.py`, `task_queue.py` | 未开始 | `docs_quick_state/05_LEDGER_AUTO.md` | Python 版：探针 57 个 56 PASS / 0 FAIL / 1 SKIPPED_ENV（2026-11-28T12:07） |
| GPU/CPU 资源治理 | `resource_governor.py` | 未开始 | `docs/ARCHITECTURE.md` | Python 版：CPU/RAM 实测，GPU 显存探测恒为 `unknown`（非 Rust 限制，是硬件探测能力本身的限制，迁移到 Rust 不会自动解决） |
| 双轨记忆（User/Agent Track） | `memory.py`, `dual_track_memory.py` | 未开始 | `docs_quick_state/00_ACCEPTANCE_CRITERIA.md` AC-010~015 | Python 版：全部 🟢（见 `05_LEDGER_AUTO.md`「已运行实测通过」列表） |
| Research Wiki（7 类节点，正反证） | `research_knowledge.py`, `research_pipeline.py` | 未开始 | AC-040/046/047 | Python 版 🟢；生产入口未全调用（P1-04，部分验证） |
| 玄学灵感引擎（易经/紫微/奇门/六壬） | `xuanshu_fusion.py`, `metaphysics_label.py`, `ziwei_adapter.py` 等 | 未开始 | AC-044/045；`docs/EXECUTION_PLAN.md` P1.1 | Python 版 🟢（符号推演）；"不是完整排盘器"，`source_refs` 为空（原文自述限制） |
| 粤语/国语 TTS、ASR、字幕时间轴 | `cantonese_tts.py`, `cantonese_asr.py`, `piper_tts.py`, `tts_hyperfusion.py` | 字幕时间轴已在 `crates/muse-skill-core/src/subtitle_timeline.rs`（`SubtitleTimelineSkill`）实现并已验证；TTS/ASR 合成仍在 Python | `scripts/diag_rust_stage.py` + `TODO.md` B400 行 | Rust `SubtitleTimelineSkill`：10/10 单测 + `clippy -D warnings` 通过；Python TTS/Video 专项 150/150；Apple Silicon / Linux+CUDA 真实合成仍受目标硬件限制 |
| Wan/ComfyUI AI 镜头生成 | `video_task_worker.py` + Wan adapter | 未开始 | `docs/PROGRESS_B166_WAN_GPU_SMOKE.md` 等 | Python 版部分验证；ComfyUI 当前连通状态本轮未重新探测（见 BLOCKERS RB-004） |
| Remotion 本地动效 + FFmpeg 合成 | `video-motion/`（Node/TS，非 Python，非 Rust）+ FFmpeg pipeline | 未开始 | AC-070/071 | Python 侧调用链 🟢「FFmpeg 实合成 LIVE」；Remotion 曾在真机验收中因其自带 ffprobe 读取素材音轨失败（`QUICK_STATE.md`「真机验收第 5 次」），该问题与 Rust 化无关，需先在现有链路修复 |
| 视频 QA / 发布门禁 | `video_qa.py`, `publish_gate.py` | 未开始 | AC-070~075 | Python 版 🟢 |
| 产品库导出（MP4+ZIP+manifest+SHA-256） | `product_builder.py` | 未开始 | `docs/PRODUCT_LIFECYCLE.md` B-085 验收 | Python 版：产品生成专项 4/4，状态 API 15/15，实际产品 ZIP SHA-256 已记录 |
| 认知标签治理（epistemics） | `epistemics.py` | 未开始 | P1-07 | Python 版部分验证（映射完成；API 响应层未统一） |
| 插件治理（manifest 校验/崩溃隔离） | `plugin_platform.py` | 未开始 | AC-060/061 | Python 版 🟢 |
| 全局 Kill Switch / 安全熔断 | `autonomy_safety.py`, `commander_gate.py` | 未开始 | AC-034 | Python 版 🟢（覆盖 Commander 门面与 `MuseRuntime` 两条外部入口；内部派发仍双路径并存，P1-02） |
| 独立审查门（builder≠reviewer） | `review_gate.py` | 未开始 | AC-025 | Python 版 🟢 |
| 任务租约/心跳/崩溃回收 | `task_queue.py`, `worker.py` | 未开始 | AC-001 系列；`docs/CAPABILITY_BACKLOG.md` B-001 | Python 版"第一阶段完成"；服务级 kill/restart 整合测试未补 |
| Windows 常驻服务 | — | 未开始（Python 侧也未开始） | `docs/CAPABILITY_BACKLOG.md` B-003 | 两侧均「未部署」，不是 Rust 化欠的账，是本就未做的工作 |
| 桌面 UI（CommanderPanel 等 8 模块） | `ui-prototype/`（Node/TS） | 部分存在（Tauri 壳可承载，但未接入技能注册/规划引擎数据） | AC-083 | Python 侧 API 🟢；按钮未接线（P1-03 原文） |

## 本轮未逐条验证的原因（如实说明，不是遗漏）

1. 本 Agent（AWS Quick，本次会话）没有 shell/子进程/cargo 执行权限（与 `docs/KNOWN_ISSUES.md` KI-001 同根因），因此：
   - 无法运行 `cargo build` / `cargo test` / `cargo clippy` 来验证 `src-tauri/`、`desktop/src-tauri/`、`server/rust/` 当前是否能编译通过。
   - 无法启动或探测 ComfyUI/GPU 进程状态。
   - 以上两点在 `docs/BLOCKERS.md` RB-001/RB-002/RB-004 中作为阻塞项登记，不是被忽略。
2. "验证结果"列引用的全部是既有文档中已经记录的真实数字（探针数、单测数、SHA-256 等），本文件没有新造或推断任何通过/失败结论。

## 下一次更新覆盖矩阵时必须做的事

- 任何新的 Rust 技能实现落地后，必须在本表新增/更新对应行，并写明验证方式（优先复用 `scripts/diag_auto.py` 一类既有桥接机制扩展出的 cargo 检查产物，而不是口头声称）。
- 覆盖矩阵「零未开始」只能来自真实实现 + 真实验证，不能通过合并行、模糊描述或删除行来达成。
