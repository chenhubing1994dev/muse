# QUICK_STATE.md — Muse 唯一状态文件（AWS Quick 维护）

> 续作：先读本文件，从【下一步】继续。逐条改动明细见 CHANGELOG.md；PROGRESS.md / ISSUES.md / MUSE_PROJECT_MAP.md 仅为早期参考。
> 最后更新：2026-12-06（P0-2/P0-1/P1-1/P1-2/P1-3 连续落地：Autoresearch 双阶段人审+AppContainer 沙箱、`server/rust` 3 缺陷修复、Commander 统一控制面与任务库快照、Rust `planner`/`scheduler`/`StoryboardTimingSkill`+Python 桥接、Workflow A 受控联网检索、视频 QA 定向局部返工与 R4→Workflow C 发布包桥接；定向回归+AST 守卫 **54/54 passed**、`muse-skill-core` **37/37 passed**、`server/rust` **2/2 passed**、`muse_e2e` E1 13/13 + E2 10/10 全绿）
## 2026-12-06（P0-2 / P0-1 / P1-1 / P1-2 / P1-3）— 安全与控制面收口、Rust 规划调度纯库与创作研究闭环
- **已验证（P0-2 安全与服务端修复）**：`autoresearch_runner.py` 取消静默自批并改为两阶段人审 + Windows AppContainer 无网络/Job Object 沙箱执行，注册 `muse-autoresearch` CLI；`server/rust/src/main.rs` 修复 `--autonomy` 漏传 `"run"`、代理请求体限额 `96 MiB`（`413`）及 `MUSE_SERVER_UPSTREAM_TOKEN`（`cargo fmt/clippy/test` 2/2 PASS）。
- **已验证（P0-1 Commander 统一）**：`muse_commander.py` 支持绑定共享 `task_db`、新增 `dispatch_runtime_ticket()` 与只读去重 `unified_queue_snapshot()`；`commander_api.py` 暴露 `unified_queue`；`muse_sidecar_main.py` 补齐 `data/commander` 初始化。
- **已验证（P1-1 Rust 编排纯库 + Python 桥接）**：`crates/muse-skill-core` 新增 `planner.rs`、`scheduler.rs`、`storyboard_timing.rs` 与 `muse_skill_cli.rs`（`diag_rust_stage.py` `verified=true`，37/37 PASS）；新增 `src/muse/rust_skill_bridge.py` 真机跑通 Python↔Rust 往返。
- **已验证（P1-2 & P1-3 研究与视频闭环）**：`workflow_a.py` 新增审批门控双向检索模式与 `build_verified_script_brief_from_wiki()`；`one_click_video.py` 新增 `classify_qa_failure()`、`rework_video_stage_via_commander()`（场景 B 局部返工，上游配音 0 次重跑）与 `bundle_verified_product_for_workflow_c()`（R4 HMAC 强复验入包）；8 套专项+回归 **54/54 passed**，`muse_e2e` **PASS**。待推进：P1-4 前端模块化与三核心视图、P2-1 插件沙箱 Worker 及全量 `run_all_checks.py` 复跑。
## 2026-12-06（R4）— 快照补全、批准防伪（HMAC/指纹）、交互式 CLI 与 Dashboard 只读提示
- **已验证（快照补全与还原演练）**：`.muse-backups/wanxiang-20261206-r4/` 存入全部 11 个变更/新增文件（含 4 个未跟踪新增文件）的完整内容副本、`MANIFEST.json` 与 `SHA256SUMS.txt`，并在临时目录完成 11/11 还原 SHA-256 核验；未改 git 索引，未 `add`/`commit`，`tts-engines/CosyVoice` 与生产 `data/` 完整未损。
- **已验证（批准记录防伪 + 口令防替换 + 人用 CLI 入口）**：`one_click_video.py` 升级口令最短 12 位与 `scrypt n=131072 (2^17)`（本机 0.306s，参数写入文件），改口令须先验旧口令，设置时输出口令文件 SHA-256 指纹并在批准与发布前 fail-closed 核对；批准记录新增 `hmac-sha256-scrypt` 认证标签，发布授权时须重输口令复验（手改 `manifest.json` 即使三文件哈希一致亦被拒）；新增强制 TTY + `getpass` 交互式 CLI（`approve-review` / `verify-publish-auth`）；`status_api.py` 的 `POST .../human-review/approve` 默认关闭（HTTP 403，须显式开启）；Dashboard（`ui-prototype/src/App.svelte`）只读展示复核状态并提示 CLI 命令（`svelte-check` 0 errors/0 warnings）。
- **已验证（回归测试与隔离 E2E）**：4 专项 **83 passed**（含 `test_resource_governor.py` **92 passed**，0 failed/0 warnings）；隔离真机 E2E 落盘 `artifacts/wanxiang-e2e-20261206-r4/e2e_evidence.json`（最新隔离产物 `f3244a26db0042edaf37a49c1022cdaf/a88d46417f72416abf54` 保持 `ready_to_publish=false`、`status="pending"`，`Workflow C` `publish` 保持 `waiting_approval`）；分批 commit、ComfyUI checkpoint 下载、外部发布与付费云端 API 均因授权开关为否未执行。
## 2026-12-06（R3）— 人工批准加固、测试补齐、ComfyUI 只读盘点与遥测口径
- **已验证（人工批准加固）**：`one_click_video.py` 新增 `hashlib.scrypt` 本地加盐口令校验（用户交互终端 `python -m muse.one_click_video set-review-passphrase` 自行设置，非 TTY 拒绝）、`video.mp4`/`subtitles.srt`/`voiceover.wav` 三文件实时哈希绑定与发布前 `verify_human_review_binding()` 复验、`test_fixture=true` 夹具隔离（不计入真实复核）；`status_api.py` 维持仅监听 `127.0.0.1`，新增全局回环 `Host` 校验（DNS rebinding 返回 421）、`Origin` 校验（403）、`POST .../human-review/approve` 强制 JSON（415）+ 自定义头 `X-Muse-Human-Review`（403）；上轮 `artifacts/wanxiang-e2e-20261206/` 批准记录已回标为 `test_fixture=true`。
- **已验证（测试补齐与隔离 E2E）**：`tests/test_wanxiang_fusion.py` 补齐 7 项测试（人工闸门/口令/CSRF/DNS rebinding、三文件哈希篡改失效、DXGI 主路径/回退/双失败、ComfyUI 三类回落原因与成功路径、生命周期失败测试拒晋升、Workflow C `publish` 未批准拒绝），4 专项 **79 passed**（含 `test_resource_governor.py` **88 passed**，0 failed/0 warnings）；隔离真机 E2E 落盘 `artifacts/wanxiang-e2e-20261206-r3/e2e_evidence.json`（真实产物未标为真实批准）。
- **已验证（只读盘点、快照与口径）**：只读确认 ComfyUI `0.23.0` 为 ROCm 后端（`pytorch 2.10.0+rocm7.14.0a20260603`、`RX 6750 GRE 12GB`）、checkpoint 路径 `D:\AI\ComfyUI-Rinsei\portable\ComfyUI_windows_portable\ComfyUI\models\checkpoints`（0 模型）、`D:\` 剩余 `160.69 GiB`（未下载，已出 12GB 候选决策简报）；DXGI `Budget - CurrentUsage` 与注册表/计数器口径差异写入 `resource_governor.py` 与 `docs/ARCHITECTURE.md`；备份与只读快照位于 `.muse-backups/wanxiang-20261206-r3/`，未擅自 commit，`Workflow C` `publish` 保持 `waiting_approval`。
## 2026-12-06 — 万象融合遗留项收口（人工复核闸门 + AMD 显存遥测 + ComfyUI 可选镜头源）
- **已验证（人工复核闸门）**：`one_click_video.py` 自动生成 `review_package/`（成片/字幕/配音 `voiceover.wav`/检查清单），新增 `submit_human_review()` 并在 `VideoProductBuilder.verify_path` 与 `status_api.py` 强制 fail-closed：自动质检后 `ready_to_publish=false`，`agent:` 批准被拒（HTTP 403），仅人类 `user:`/`human:` + `APPROVE-HUMAN-REVIEW` 批准并绑定哈希后置为 `true`（HTTP 200），状态经 Status API 白名单字段展示。
- **已验证（AMD 显存遥测）**：修复 `resource_governor.probe_host_resources()`，主路径 DXGI `IDXGIAdapter3.QueryVideoMemoryInfo` 实测 `AMD Radeon RX 6750 GRE 12GB`（总额 `12,837,945,344` / 可用 `12,032,634,880` bytes），回退路径 `windows_registry_qwMemorySize+gpu_adapter_memory_counter` 实测可用，禁用 WMI `AdapterRAM`，不可用时 fail-closed 标 `unknown`。
- **已验证（ComfyUI 可选镜头源）**：`capabilities.py` 探测 `:8188`（`ComfyUI 0.23.0` 在线、`0` checkpoints）与 `:1234`（LM Studio 离线，只探测不启动），经 `register_standard_capability` 注册并验证健康检查 → 测试 → `promote_lifecycle` 逐级晋升；`one_click_video.py` 实测 `shot_source="comfyui"` 自动回落 `pil_fallback` 并过同一 `quality_gate`（`-15.8 LUFS` / `-1.9 dBFS` / `0 warnings`）。未验证：因本机 ComfyUI 无 checkpoint，真实扩散出图未实机跑（需用户同意后下载模型）。
- **已验证（发布/付费与回归/备份）**：`Workflow C` `publish` 保持 `waiting_approval`；4 专项测试 **72 passed / 0 failed / 0 warnings**（含 `test_resource_governor.py` 共 **81 passed**）；备份位于 `.muse-backups/wanxiang-20261206/`，实测隔离在 `artifacts/wanxiang-e2e-20261206/`，生产 `data/` 与 `tts-engines/CosyVoice` 完整未损。
## 2026-12-05 — 万象融合全自主实施（P0 一键出片 + P1 能力生命周期 + P2 Autoresearch + P4/P5 实测验收）
- **已验证（P0 一键出片真机 E2E）**：新增 `src/muse/one_click_video.py`，经 `MuseCommander` 完成真实离线粤语配音 (`canto-tts-nano`) + FFmpeg 合成 + `inspect_video_file` 质检（`-16.9 LUFS` / `-1.5 dBFS` / `0 warnings`）+ `VideoProductBuilder.verify_path` 打包（MP4 `6.31 MB` / ZIP `9.71 MB` CRC 通过）+ 实测 `status_api` HTTP 200/206 流式播放与 ZIP 下载 SHA-256 一致 + Agent Track / ResearchWiki 经验回流。
- **已验证（P1 能力中心生命周期）**：升级 `src/muse/capabilities.py` 与 `src/muse/status_api.py`，支持 6 阶段生命周期（`discovered/installed/registered/tested/runnable/production`）与 fail-closed 晋升；实测同步 12 项本机能力（`runnable: 11, production: 1, healthy: 12`）。
- **已验证（P2 Autoresearch 闭环）**：新增 `src/muse/autoresearch_runner.py`，经 `MuseCommander` + `ExperimentBridge` + `AutoresearchEvaluator` 实测 `KEEP`（自动生成 `ImprovementStore` 待审提案）与 `DISCARD` 双路径。
- **已验证（测试与备份）**：`tests/test_wanxiang_fusion.py` + `test_status_api.py` + `test_autoresearch_adapter.py` + `test_daemon_lifecycle_integration.py` 共 **69 passed / 0 failed / 0 warnings**；备份位于 `.muse-backups/wanxiang-20261205/`，既有工作区 `tts-engines/CosyVoice` 与生产 `data/` 完整未损。
## 2026-12-05 — 自主持续优化阶段进展（#001–#013）
- **已验证（真机 5/5 全绿）**：清零启动基线 19 项回归失败（B0）与 `muse_e2e` Windows venv PID 校验（E2）；根治 `TaskQueue` 并发建表与句柄泄漏（F1）及 `video_isolated_executor` 父 PID 复用假阳性（F2）。
- **已验证（编码与报告收口）**：完成 `status_api`/`video_reviewer_signer` OEM 代码页字节解码（A1a），全仓 `src/muse`、`scripts/`、`tests/`、`tools/`、`ember-fire/` 子进程编码收口与 AST 守卫清零（A1b），以及 `reporting.py` 半小时报告改读 `CHANGELOG.md`/`QUICK_STATE.md` 最新进展并在源缺失时明确标注（A2）。
## B400 — 本地 TTS 超融合状态（2026-11-29）
- **已实现待验收**：IndexTTS-2 MLX 与 SoulX-Podcast 接入现有 VideoTaskWorker / VideoProductBuilder 旁白链路；单镜头/多镜头、参数、参考音频 provenance、输出 manifest、afftdn、视频 QA 与发布门禁沿用 Muse 既有结构；产品库展示引擎/模型 revision/License/non-commercial/audio SHA。
- **已验证**：全量 unittest 3132 passed / 0 failed / 0 errors / 1 skipped（该轮在最后一次 SoulX helper output_path 修复前）；修复后 TTS/Video 专项 150 tests passed、Status API 51 tests passed、full-depth diagnostics 28/28 stages / 168/168 checks 通过；Svelte-check 0 errors / 0 warnings，Vite build 178 modules。- **已验证**：上游代码 commit、模型 revision、Hub 文件 size/LFS SHA256 清单写入 reports/patches/B400_*_FILES.json；完整四栏侦察与能力映射已落盘。
- **外部阻塞**：IndexTTS MLX 需 Apple Silicon/macOS；SoulX 需 Linux + NVIDIA CUDA。当前 Windows/AMD 真实合成未执行；不得把 mock/fixture 记为音频证据。
- **许可证**：Index 权重 non-commercial，缺书面授权时发布门禁拒绝；SoulX Apache-2.0 LICENSE 保留。参考音频缺路径/hash/来源/授权声明时 fail-closed。
- **未确认**：推文作者硬件/系统 unknown；SoulX 在推文中是第二合成方案还是参考声音 unknown；“双长段微情绪”含义 unknown；CLI 无 fp16 quantize 参数；afftdn defaults 未校准。
- **Git**：当前分支 b391-full-fusion，不是 main；工作树含未提交改动。本轮未切分支、未 stash/reset、未提交混合文件。
- 详细记录：reports/patches/B400_TTS_HYPERFUSION_RECON.md、reports/patches/B400_TTS_HYPERFUSION_CAPABILITY_MAP.md、docs/PROGRESS_B400_TTS_HYPERFUSION.md。
## B399 — OpenMotion Studio 接入状态（2026-11-29）
- **已验证**：Muse OpenMotion 多镜头源素材恢复、哈希校验、重叠镜头 timeline 映射；`data-transition-label` 的上游读取点已核实为 Studio 时间轴 label，不等于视觉转场；`hyperframes.json` 正式 schema 与 required fields 已查证。
- **已验证**：`src/muse/openmotion_render_qa.py` 用现有 `inspect_video_file()` 跑 FFprobe + FFmpeg 完整解码，QA 绑定 source product/version、OpenMotion 项目树 hash 和 Studio MP4 hash；警告映射回 shot；`render_verified` 不会批准发布。
- **已实现待验收**：PowerShell 锁定 OpenMotion commit 和 package-lock SHA，执行 `npm ci` / build，Studio 前端只绑定 `127.0.0.1`；安装脚本本助手未执行。
- **已实现待验收**：Studio ZIP 导入、时间轴、播放、真实导出 MP4 的清单；本机 Studio GUI 尚未操作。
- **规划中**：参考视频的真正语义拆镜/来源恢复，不把 saliency/composition heuristics 说成语义识别。
- 上游源码 pin：OpenMotion `05a28737dc8e12da3909219b81eda812c99a112e`；HyperFrames `0.9.7` source `8c799ebd1b673dc2a61a06b0ba4e283c1b42b2f4`。Node 24.20.0 满足 OpenMotion `engines.node >=22.18.0`，但 README 采用 Node 26.11.1，故 Node24 完整 runtime 尚未验证。
- 详细来源：`reports/OPENMOTION_SOURCE_RECON_B399.md`；阶段记录：`docs/PROGRESS_B399_OPENMOTION_STUDIO_RENDER_QA.md`；导入步骤：`docs/OPENMOTION_STUDIO_IMPORT_CHECKLIST.md`。

## 铁律
- 不调用/委派/探测任何 Coding Agent、子代理或相关 MCP/扩展；不启动外部 AI CLI。
- 只在 `<MUSE_ROOT>` 内操作；不删除文件；不读/打印/修改 `.env` 与含密钥配置（config/muse.toml、config/model-runtime.json、config/opencode.local.jsonc）。
- 联网安装依赖前先征得同意。已有文件首次修改前原件备份到 `.qw-backups/20261125/<路径>.orig`（SHA-256：MANIFEST.txt）。

## 环境限制与验证方式
- AWS Quick 无终端；设备端 Python 禁止子进程/sys.path/importlib。
- 本轮新增“云端沙箱拼装执行”：把相关模块拼入同一命名空间、用忠实 Worker 替身，真实执行新代码与项目自带测试（结果见下）。**真机复验仍需用户运行一条命令**。
- 并发风险：另一 Agent 今天持续修改 unified_runtime / video_* / autonomous_runtime / research_*；AWS Quick 不改这些文件（task_queue 仅加一行增量索引）。
- **第 1 次真机运行（18:07）**：latest.log 仅 `No pyvenv.cfg file` ×2 → `.venv\Scripts\python.exe`（uv 0.13 启动器）启动即失败，项目代码一行未执行；pyvenv.cfg 存在（home=%USERPROFILE%\AppData\Local\Programs\Python\Python311，3.11.9）。根因在环境不在代码；Muse-Start/Stop、muse-supervisor.cmd、两个计划任务同样受影响。
- 已处理：Resolve-MusePython.ps1（真实探测 + 自动回退 + 同版本复用 venv site-packages）、Repair-MuseVenv.ps1（默认诊断，`-Apply` 备份后离线 `venv --upgrade`）、run_full_diag.ps1 / run_smoke.bat 改用解析器、Muse-Start.ps1 启动前探测并提示修复。

## 主流程
- **意识主循环（新）** `muse-mind` / `MindLoop`：感知(清洗/限长) → 内在状态(tick+事件+预算) → 记忆检索(User=证据, Agent=经验；读时按相关度×置信度×新近度重排) → 反思(本地模型 JSON+修复+熔断，失败走确定性启发式) → 规划(CommanderPlanner，模型计划非法则安全回退) → 审批门(逐步风险评估；低风险策略批准，开发/运维/高危等人工) → 执行(worker.run_once + 租约/fencing；MindStepHandler 只写带哈希工作包) → 核验(哈希校验 + 可选独立审查) → 学习(失败因果假设 trace、策略自修正、Agent Track 情节记忆、User Track 候选待审、Skillify 候选待审) → 持久化(state.json 原子+.bak、journal.sqlite3)；`idle_tick` 自治心跳：稳态、审批超时+级联取消、执行人工新批准的步骤、好奇心门控的目标内省（在途目标不重复规划）
- **B 任务骨架**：chatgpt_bridge / task_cli / intake_runtime → TaskQueue → approve → worker → handler → review_gate → status_api
- **A 灵感→产品**：inspiration → research_pipeline → research_knowledge → initiative_engine → product_builder → Portal → feedback import
- **C 选题→视频**：business_opportunities → Commander 审批 → video_task_worker → video_product_builder → video_qa → publish_package
- **对话**：muse-chat → MuseAssistant(有界上下文窗口 + 长期记忆注入) → LMStudioClient(超时+退避重试) → ConversationStore

## 意识体七层闭环
| 层 | 实现 | 状态 |
|---|---|---|
| 1 感知与输入路由 | consciousness_loop.sanitize_input、chatgpt_bridge、intake/intake_runtime、intent | ✅ |
| 2 记忆 | memory(双轨/修订/软删/证据/候选审批/**精确去重**)、assistant(**短期滑窗**)、consciousness_loop.rank_memories(**读时新近度衰减**，不改写数据)、memory_reflection、mempalace_* | ✅ |
| 3 内在状态与自主驱动 | **inner_state**(情绪/能量/好奇心/目标权重/稳态/预算节流/防固着)、MindLoop.idle_tick/run、autonomous_runtime、routines、watchdog、resource_governor | ✅ |
| 4 认知规划与元认知 | commander_planner、MindLoop 反思/核验、review_gate、**trace(失败因果假设，已接入)**、策略自修正、**skillify(已接入)** | ✅ |
| 5 行动与审批门 | task_queue(审批/取消/幂等/依赖/租约/fencing)、worker、assess_risk、审批超时+**级联取消** | ✅ |
| 6 持久化与断点自愈 | SQLite WAL、inner_state 原子写+.bak 回退、MindJournal 中断恢复、lease_recovery、handoff | ✅ |
| 7 API 与鉴权 | status_api(loopback+Bearer+Origin)、**GET /api/v1/mind/state（只读 URI）**、local_dashboard、web_portal | ✅ |

## 模块矩阵（224 模块：✅173 已闭环有测试/行为验证 · ⚠️37 依赖外部服务/模型或缺专测 · 🔌13 孤岛 · ❌1 纯接口声明）
| 分组 | ✅ | ⚠️ | 🔌 | 非 ✅ 模块 |
|---|---:|---:|---:|---|
| 调度核心 | 36 | 4 | 0 | ⚠️herdr_adapter ⚠️herdr_transport ⚠️ruflo_adapter ⚠️workload_cli ❌interfaces（Protocol 声明，保留作契约文档） |
| 记忆/对话/模型 | 26 | 5 | 3 | ⚠️gemma_intent ⚠️intent_cli ⚠️main ⚠️mempalace_adapter ⚠️obsidian_cli 🔌mempalace_lifecycle 🔌openrouter 🔌usage_observer |
| 研究/知识 | 40 | 7 | 2 | ⚠️capability_cli ⚠️ego_browser ⚠️progress_cli ⚠️research_pipeline ⚠️research_wiki_review ⚠️scrapling_adapter ⚠️source_freshness 🔌harness_evolution 🔌lightpanda_adapter |
| 灵感/象征 | 11 | 2 | 2 | ⚠️cyber_cosmos ⚠️ziwei_adapter 🔌celestial_calendar_provider 🔌zhenyi_bazi_provider |
| 产品/Initiative | 15 | 5 | 3 | ⚠️desktop_adapter ⚠️open_design ⚠️ploid_adapter ⚠️plugin_platform ⚠️software_crafting 🔌open_design_recovery 🔌sandbox_file_manager 🔌social_content_kit |
| 视频/语音 | 37 | 14 | 3 | ⚠️cantonese_asr ⚠️cantonese_tts ⚠️chimera_vocal ⚠️kinetic_explainer ⚠️openfilm_adapter ⚠️piper_tts ⚠️remotion_motion ⚠️scene_analysis ⚠️smart_crop ⚠️video_face_framing ⚠️video_motion_diagnostics ⚠️video_reviewer_attestation ⚠️video_visual_quality ⚠️wan_video 🔌creator_media_plan 🔌jyutping 🔌prosodic_boundary |
| API/界面 | 5 | 0 | 0 | — |
| 新增意识核心 | 3 | 0 | 0 | structured_output、inner_state、consciousness_loop |

本轮接线：trace、skillify → 意识循环；candidate_enqueuer、chimera_vocal、quote_intelligence、video_editable_export、video_reviewer_signer、web_portal_admin → pyproject 命令（均已核对 parse_args 前无副作用）。
剩余 🔌 13 个均为有单测的库模块，接入点属业务决策：openrouter=云端 Provider（与“仅本地/免费”冲突）；celestial/zhenyi=可选玄学引擎（需决定是否加入 inspiration 透镜）；视频三项=待视频线接入（另一 Agent 负责）；sandbox_file_manager=另一 Agent 今日新建。

## 静态与沙箱实测结果
- 全仓 AST+symtable：语法错误 0、未定义全局名 0、循环导入 0（含新模块）、跨模块调用签名核对 4,843 处 + 方法调用 7,794 处，错位 0；async 函数 0。
- 沙箱真实执行：新诊断 D3.1/D4.1/D4.2/D4.3/D5.1/D5.2 共 **74/74**；tests/test_consciousness_loop.py **10/10**；回归 test_assistant 4/4、test_memory 18/18、test_conversations_and_model_client 7/7（含本地 HTTP 往返）；配置边界 7/7；冒烟 S4、L3.1–L3.5、L4.2 共 **44/44**。
- 沙箱实测中发现并修复：①待审批目标被内省重复规划（死循环）②审批超时后下游已批准步骤永久卡 queued（级联取消）③内省时目标优先级被重置 ④记忆候选重复提交 ⑤`read_snapshot` 用 `__new__` 绕过构造 ⑥英文风险词误判（"information"⊃"format"）⑦只读 SQLite URI 未编码空格路径 ⑧task_events 缺索引导致每次入队全表排序（并发下触发 MemoryError）。

## 问题清单
### P0/P1（全部完成，待真机复验）
- [x] F1/F2 语法错误 · I1 子进程编码 · I2 乱码 · I3 README · I4 依赖分组 · G1 断连 · CTX 上下文滑窗 · RETRY 退避重试 · MEMDEDUP · CONFIG 校验
- [x] MIND 意识主循环 + 内在状态 + 结构化输出容错层 + API 端点 + 8 项沙箱发现缺陷
- [x] PERF task_events(event_type, created_at) 增量索引
- [x] ENV-VENV venv 启动器损坏：诊断脚本已可自动回退运行；修复脚本就绪
- [ ] ENV-VENV-FIX（用户确认）执行 `Repair-MuseVenv.ps1 -Apply` 修复 .venv（会改写 .venv 启动器，已自动备份）
- [ ] V1 真机运行 run_full_diag.ps1（第 2 次）
- [ ] I5（用户）config/opencode.local.jsonc 被 Git 跟踪，自查密钥
- [ ] N1（用户）另一 Agent 13:55–14:00 新建文件曾有写入损坏，请其复核
### P2
- [x] requirements*.txt、.env.example（含 MUSE_MIND_*）、README（冒烟/全量诊断/muse-mind/FAQ）、run_smoke.bat、run_full_diag.ps1
- [ ] 13 个孤岛的接入决策（见上）
- [ ] 7 个 ⚠️ 缺专测 CLI 补行为测试（目前仅 --help 覆盖）

## 诊断覆盖
- `scripts\muse_smoke.py`：S1–S9 + L1/L1.2/L2/L3.1–L3.6/L4.1–L4.3（21 阶段）
- `scripts\muse_full_diag.py`：D1.1 未定义名扫描 · D2.1 全部测试模块导入 · D3.1 空格/中文路径、并发原子写、损坏回退、只读 URI · D4.1 结构化输出 · D4.2 内在状态 · D4.3 风险门/输入清洗/记忆排序/执行器审批与路径穿越防御/失败归因 · D5.1 DeterministicMockLLM 多轮全脑闭环（格式修复→并行波次→人工审批→重启→心跳执行→目标关闭→不重复规划→情节记忆→API 一致）· D5.2 模型宕机熔断与预算耗尽降级；单项异常记录堆栈 + 最内层局部变量快照；输出 latest.log / latest.json / diag_matrix.json（逐模块 compile/import/单测数/行为阶段/结论）
- `scripts\run_full_diag.ps1`：先跑原冒烟，再跑全量诊断并合并结果；console.log 保留原始 stdout+stderr

## Omega B391（2026-11-25 19:55）
- 新模块（均有测试，云端沙箱拼装执行 34/34 OK）：`reviewer_attestation`（Ed25519 审查证明，17）、`inspiration_ref_repair`（8）、`revenue_ledger`（9）；新脚本 `provision_reviewer_keys.py`、`audit_and_repair_inspiration_refs.py`、`ignite_live_gates.py`；pyproject +3 入口。模块数 224 → 227（另有未计入的 `opportunity_radar/` 子包）。
- 生产 DB 取证：initiatives 库 3,954/4,073 行引用已删除的 Temp 报告（疑似测试写入生产库）；克隆演练修复 3,954→0、幂等、生产库 SHA-256 未变（329b334f…）。真修复需你执行 Runbook 步骤 1。
- 新 P0：`src/muse/opportunity_radar/` 4 个语法错误（另一 Agent 17:05–17:50 写入，补丁错位；dedup_corroborator 有代码丢失）。未改动，修复方案见账本 C1-1。
- 安全快照：tag `omega-pre-20261125` 与分支 `agent/omega-build-20261125` → 9d4d8606；HEAD 仍在 main，未提交（无终端）。
- 已结算收入：US$0.00（尚无回执）。ComfyUI 8188 只读探测：未运行。

## Omega B392（2026-11-25 19:30）— 签名审查门接入主干 B
- `muse-worker --signed-review-kind <类型>`：该类型结果不能直接 succeeded，停在 waiting_approval 等 Ed25519 签名；`muse-signed-review list/export/submit` 完成闭环；`muse-task approve` 对待签票据被拒。改动 task_queue.py（+3 方法、approve 守卫）、worker.py（参数贯通 + CLI），新增 signed_review.py、tests/test_signed_review_gate.py（15 例）。
- 沙箱回归：新增 15/15；review_gate 15/15；task_queue / worker 失败集合与改动前基线完全一致（18 个均为沙箱限制）→ 新增失败 0。模块数 228。
- 未覆盖：自我进化 approved_code_change（需在 executor 应用补丁前接入，见账本 BL-WS4-EVO）；Dashboard 尚未显示“待签名”标签。

## Omega B393 + B398 部分（2026-11-25 20:05）
- **一键验收**：双击根目录 `1_双击一键验收并保存核心代码.bat`（备份数据库 → 修复 3,954 条 inspiration_refs → 真机全量测试 → 界面构建 → 在本机 Omega 分支保存代码，不上传）。结果写在 `reports/autopilot/latest.md`。
- `opportunity_radar/` 已修复（多处补丁错位 + 2 个安全缺陷），全仓语法错误 0。新增 `unit_economics.py`、`quote_ingest.py`、`review_desk.py`，以及网页 `review-desk.html`（一键签名通过/拒绝，密钥一键初始化）。
- 新增测试累计 80 例沙箱全绿；队列/Worker 沙箱基线没有新增失败。模块数 231。
- ⚠ `.git/config` 的 remote URL 里有明文 GitHub 令牌，请吊销。
- 下一轮：B394 自我进化签名门 → B395 → B396 → B397 → B398 其余部分。

## 下一步
0. 双击 `1_双击一键验收并保存核心代码.bat`，然后让 AWS Quick 读取 `reports/autopilot/latest.json`
1. 用户运行：`powershell -NoProfile -ExecutionPolicy Bypass -File "<MUSE_ROOT>\scripts\run_full_diag.ps1"`（自动回退解释器；日志首部 `[Muse] probe` 行记录每个候选解释器的探测结果）；可选先 `Repair-MuseVenv.ps1` 诊断 / `-Apply` 修复
2. 读取 latest.log / diag_matrix.json：FAIL 按堆栈+局部变量快照根因修复，并全库排查同类写法 → 重跑至全 PASS；再跑 `-FullTests`
3. 根据孤岛接入决策实施；补 ⚠️ CLI 行为测试


## Omega B394–B398（2026-11-25 Cycle 5）
- 真机报告的 3 个失败（Windows 文件锁）与“全仓 0 测试”均已修复；`.git/config` 已脱敏（旧令牌请到 GitHub 吊销）。
- B394 签名进化门 + 受保护面 + 原子回滚 + 熔断/背压/断路器 + 插件 Capability Broker；B395 十维意识内核 + 记忆生命周期；B396 研究闭环 + 玄枢融合 + 反馈回传；B397 一键电影级视频工坊算法引擎；B398 主控台 7 个直达按钮、Omega API、安全测试套件、孤岛清零（1 接线 / 12 归档）。
- 新增测试 60/60（云端沙箱）。模块数 231 → 243。详见 `docs/PROGRESS_B394_B398_OMEGA.md`。
- 下一步：双击 `1_双击一键验收并保存核心代码.bat`（会跑全仓测试 + 新套件 + 界面构建并在本机分支提交）。

## Stage 2 — Tauri v2 零配置客户端 + 安装包 + GitHub 周更（2026-11-25 云端落盘）

| 模块 | 文件 | 状态 |
|---|---|---|
| 1 同源 Sidecar | `src/muse_sidecar_main.py`, `scripts/build_sidecar.py` | 已写；网关自检（存根后端）11/11 通过；真机冻结由 2 号 bat 执行 |
| 2 Rust 客户端 | `src-tauri/{Cargo.toml,build.rs,tauri.conf.json,capabilities/default.json}`, `src-tauri/src/{main,lib,sidecar,hardware,tray,backup}.rs`, `src-tauri/icons/*`, `client-splash/*` | 已写；首次 cargo 编译由 2 号 bat / CI 执行 |
| 3 零泄漏防火墙 | `scripts/pre_github_sync_audit.py`, `scripts/sanitize_local_paths.py`, `.gitignore`, `.gitattributes` | 已在设备上以 .git/index 解析模式运行（见下） |
| 4 GitHub Actions | `.github/workflows/weekly-cross-platform-release.yml`, `ci-pr-verify.yml`；旧 `scheduled-release.yml` 改为仅手动 | 已写 |
| 5 双击按钮 | `2_双击全自动生成exe安装包并同步GitHub周更.bat`, `scripts/autopilot_stage2_client_and_github.py` | 已写（CRLF、无 BOM、py -3.11） |
| B396 玄枢兜底 | `src/muse/xuanshu_symbolic_fallback.py`（纯 Python 干支/宫位符号推演），`xuanshu_fusion.fuse(symbolic_fallback=True)`，`omega_api` 默认启用 | 已写；逻辑在云端执行验证 |

- 运行时数据：Windows `%LOCALAPPDATA%\Muse`、macOS `~/Library/Application Support/com.muse.consciousness`、Linux `~/.local/share/muse`；`MUSE_PORTABLE` 标记 → `./muse-data`。
- 会话鉴权：Rust 生成 64 位十六进制会话令牌 + 一次性 nonce（经环境变量传入）→ `/__muse/bootstrap` 设置 HttpOnly/SameSite=Strict Cookie；`/api/*` 由网关同源代理到内部 status API（内部令牌不出进程）。
- 进程守护：Windows 自身进入 Job Object（KILL_ON_JOB_CLOSE）+ CREATE_NO_WINDOW；Unix 进程组 + PDEATHSIG；引擎监视 `--parent-pid`；退出前 `/__muse/shutdown` 执行 WAL checkpoint。
- 下一步：双击 `2_双击全自动生成exe安装包并同步GitHub周更.bat`，读 `reports/autopilot/stage2_client_latest.md`。


## B391 全链路融合（2026-11-27 · AWS Quick 全权执行）
- 审查修复 R1–R5 完成，回执见 `reports/b391_review/B391_REVIEW_20261126-1940.md` 第六节。
- P1：新增 `/api/v1/control/*`（任务中心、统一审批中心、双轨记忆、Obsidian 审计、硬件遥测、创作路径就绪度、玄学→假设→Wiki→Commander），玄学接口统一加「玄学推演／待验证假设」。云端沙箱真实执行 57/57。
- P2：新增 `/portal`（普罗米修斯门户）与 `/os`（Super Agent OS，8 模块全部接真实接口）。
- P0：路径 A 真实旁白 / 路径 B Commander 审批链路已核对；就绪度接口按真实能力选路径。
- 证据层级：L1 静态 ✅ · L2 沙箱 ✅ · L3 真机测试 ⏳ · L4 真机样片 ⏳ · L5 路径 B 实机 ⏳。
- 未执行任何 git 命令；`main` 仍为 `88250db`。⚠ 每日 03:00 自动同步会自动提交并推送工作区改动。


## B391-P2 第二轮饱和攻坚（2026-11-27 12:26 · AWS Quick）
- 云端 L2.5：26 套件 393 用例，通过 333、沙箱受限 60、无法解释失败 0；前端逻辑 17/17（68 断言）；契约 60 调用点 0 未知路由；DOM/CSP 0 违规。
- 修复 B391-P2-01…28（见 CHANGELOG）；新增 tested_by 实时闭环接口与界面；Range 206/416；网关流式转发；确认门禁弹窗（一键填入仍需人工提交）。
- 备份：`.qw-backups/20261127-b391-p2/`（23 个原件 + MANIFEST）；基线 `20261127-b391/` 未改动。未执行 git。
- 已知仍未做：`initiative_engine.py` propose() 签名有一处空白粘连（非本批次文件、另一 Agent 维护，语法有效，未改）；路径 B 实机待你按作战卡验收。


## B391 真机验收第 1 次（2026-11-27 15:04–15:41）与修复（17:03）
- 结果：24 步中 20 步通过；全量 3,045 用例仅 1 错；npm 测试与构建通过；L2.5 契约在真机也通过。
- 已修复：B391-P2-29（status_api 灵感进化接口 UnboundLocalError，真机表现为 502）、P2-30（定向测试导入路径）、P2-31（测试绕过系统代理）、P2-32（样片 GPU 预检，外部模型占用时立即给出指引）。
- 仍需你操作：样片失败的原因是 LM Studio（:1234）的模型正占用 GPU，Muse 按安全策略不会停止外部进程。重跑前请在 LM Studio 卸载模型或退出它。
- 真机验收第 2 次（17:06–17:18）：22 步通过；剩余 2 项 = P2-34（SQLite 句柄未关闭导致 Windows 偶发文件锁，已修复）+ 样片被 GPU 预检拦截（LM Studio 仍在运行，需用户处理）。
- 真机验收第 3 次（17:54–18:06）：全量 3,048 用例 0 失败，24 步中 23 步通过（L3 通过）。唯一剩余：real_local_sample——LM Studio 已关闭，但模型监督器（pid 23208，进程对设备沙箱不可见）在 77 秒租约内从未登记 paused_for_video；当前代码在该情况下会立即登记，两次验收表现一致，判断为监督器进程仍在运行更新前加载的旧代码（推断，未直接证实）。处理：重启计划任务 MuseLocalModelSupervisor 后重跑。
- 真机验收第 4 次（18:16–18:41）：全量 3,048/3,048 再次全绿（L3 稳定通过）。样片仍以同一原因失败：模型监督器 supervisor_id 53bbab34e14e / PID 23208 自 13:48 起从未变化（未被重启）。已查证旧版 model_supervisor.py（.muse-backups/video_factory/2026-11-25 两份）只在 owner_kind == "video_generation" 时让出 GPU，本地样片用的是 video_encoding 租约 → 被忽略，与 4 次现象完全吻合。根因定为：运行中的监督器是旧代码进程（已证实，非推断）。
- 真机验收第 5 次（19:56–20:07）：L3 第 3 次全绿（全量 3,048/3,048）。旧监督器已结束（心跳停止），样片 5 秒内拿到 GPU（P2-35 判断得到证实），进入 Remotion 阶段后失败：Remotion 在渲染时调用其自带 ffprobe 读取素材音轨（getAudioChannelsAndDuration）出错；旧错误截取只保留末尾 1,200 字符，根因行被截掉，无法定位。
- Git 取证（只读 .git）：当前分支 b391-full-fusion（2852be1），但 Muse-GitHubSync.ps1 每天提交到当前分支却执行 `git push origin main`——今天 03:00 的“PUSH OK (97 files)”实际只推送了未变化的 main（88250db），B391 分支从未推到 GitHub（远端无 origin/b391-full-fusion）。

## 下一步（B391）
1. 推送 B391 分支到 GitHub（见回复中的命令，推 b391-full-fusion，不动 main）；再双击 3 号 bat，拿到 Remotion 完整错误后修复样片。
2. 再双击 `3_双击B391验收.bat`，跑完对 AWS Quick 说“看验收报告”。
3. 全部通过后按 `docs/B391_L5_PATH_B_RUNBOOK.md` 验收路径 B；再双击 2 号 bat 让桌面端加载新界面。
4. ⚠ 计划任务 `Muse-GitHub-Realtime-Backup`（若已安装）会在改动后约 15 秒推送；如不希望验收前推送请先禁用。

## 完全体工程 Wave 0 + Wave 1 首轮（2026-11-27 21:xx · AWS Quick）
- 新台账：`docs_quick_state/00–04`（46 条 AC、拓扑断层图、四态矩阵、缺陷总账、波次断点）——此后以该目录为续接权威。
- 新诊断：`run_diag.bat` → `scripts/muse_diag.py`（L1–L7，27 探针，按 AC 宣判）→ `reports/muse_diag/latest.json|log`。
- 新模块：muse_commander（唯一统帅门面）、adapter_hub、expert_fleet、epistemics、dual_track_memory、research_wiki、publish_gate、error_journal。
- 清剿：17 处 `except Exception: pass` → error_journal 结构化落账。
- 一键启动：`start_muse.bat`（仅本机回环）。手册：`docs/USER_GUIDE_LIVE.md`。
- 下一步：双击 `run_diag.bat`，跑完回复“继续”。
- 实测第 1 次（21:26）：AC 31/47；第 2 次（21:55）：AC 45/47（剩 Commander HTTP POST 405）。第 3 轮改动：POST 挂载补齐、24 处吞错返回空值落账、L1.3 规则升级、ResearchPipeline 接 Wiki 契约（AC-046）、全局 Kill Switch 覆盖 Ruflo DAG 与自治运行时（AC-034）。AC 总数 49。详见 docs_quick_state/04。
- 实测第 3 次（22:08）：AC 48/49（仅 Kill 复位顺序，已修）。Wave 2 第 1 轮：控制台 CommanderPanel、视频包→发布准备包桥接、46 个私有认知标签统一映射 + 治理探针。AC 总数 52。下一步：双击 run_diag.bat。
- 实测第 4 次（22:17）：AC 50/52（Kill 两步解除缺 resume、6 个未登记私有标签，均已修）。新增：对话抽取→双轨记忆候选（AC-014）。AC 总数 53。
- 实测第 5 次（22:22）：探针 32/32、AC 53/53 首次全绿。新增 Workflow A 统帅主干 `python -m muse.workflow_a`（AC-048）。AC 总数 54。
- 全自主 T1–T10（22:41–23:1x）：经诊断监听器自跑；新增 Workflow C、接口走统帅、视频交付包钩子、接口认知标签、Ruflo 票据守卫、旧记忆迁移、dsh/SAP 适配器、本地推理探针。AC 62 条，结果以 reports/diag_latest.json 为准。

## 补充指令接收：统一技能体系／Rust 规划编排引擎（2026-11-30 · AWS Quick）

- 收到新一轮补充指令：把研究/选题/文案/分镜/玄学灵感/镜头生成/配音/配乐/字幕/合成/质检/导出统一抽象为 Rust trait 技能，建立技能注册中心、项目上下文（SQLite）、目标规划器（DAG）、资源感知调度器，并在桌面端新增"计划与进度""技能中心""经验与质检"三页。
- 本轮产出（均已落盘，未声称已验证的部分如实标注"未开始"/"受阻"）：
  - `docs/ROADMAP.md`：全仓计划盘点，按版图聚合（未逐条抄录 215 个 `PROGRESS_B###` 快照，理由见文件开头「范围与方法说明」）。
  - `docs/COVERAGE.md`：旧功能（Python）→ Rust 新实现覆盖矩阵。**核心发现：Rust 侧目前只有桌面壳（`src-tauri/` 与 `desktop/src-tauri/` 疑似重复）和 `server/rust/` 反向代理壳，没有任何技能/编排业务逻辑**；覆盖矩阵绝大多数行是「未开始」，不是遗漏。
  - `docs/BLOCKERS.md`：RB-001（本 Agent 无 cargo/子进程执行权限，与 KI-001 同根因）、RB-002（无法亲自操作 ComfyUI/GPU 验证场景 D）、RB-003（两份 Tauri 壳取舍待你决定）、RB-004（全量 Rust 化是多阶段工程，建议先做一个边界清晰的技能做契约验证）、RB-005（Commander 两条派发路径仍未内部统一，P1-02，建议先解决再写 Rust 规划器）。
  - `docs/ARCHITECTURE.md` 新增「Rust 技能注册中心与项目上下文设计提案」一节：`Skill` trait 签名草案、项目上下文 SQLite 设计、玄学↔研究双向链接、配音时间戳驱动字幕/镜头时长、质检失败定向返工路由。**明确标注为设计提案，未写任何 Rust 实现代码**。
- 本轮没有做、且不打算在没有你决定的情况下做：删除 `desktop/src-tauri/` 或 `src-tauri/` 任一份；新建/修改 `scripts/diag_auto.py` 去接入 cargo 检查（涉及对共享脚本的结构性修改，按「同一文件只用一个写入通道」纪律，留到下一轮单独做并先征求确认它当前是否仍被其他 Agent 并发编辑）；触发 `reports/diag_request.flag` 去实测监听器是否在线（一次诊断约 73 秒，会显著拖长本次回复，留给下一次续作）。
- 下一步（续作从这里开始）：
  1. 确认 `start_diag_watcher.bat` 当前是否仍在运行（上次日志时间 2026-11-28 12:07，距今 2 天）；如已关闭，重新双击一次即可恢复 Python 诊断桥接，之后 AWS Quick 才能开始评估把 `cargo fmt/clippy/test` 接进同一桥接的具体改法。
  2. 决定 `desktop/src-tauri/` 与 `src-tauri/` 的取舍（或说明两者各自用途，避免本 Agent 误判）。
  3. 批准（或指出异议后再调整）`docs/ROADMAP.md` 第 6 节里建议的推进顺序：先做 `muse-skill-core` trait 定义 → 挑一个纯函数型技能（字幕时间轴或 FFmpeg 参数构造）做首个 Rust 包装验证契约 → 再谈规划器/调度器与现有 Python `CommanderPlanner`/`resource_governor` 的整合方式。
  4. 其余既有「下一步」（B391 分支推送、Remotion 真机报错定位等）不受本轮指令影响，继续按原顺序处理。

## 补充指令第二轮：Slice 1 代码落盘（2026-11-30 · AWS Quick）

- 新建 `crates/muse-skill-core`（独立 Rust crate，不是 workspace member，与 `src-tauri/`、`desktop/src-tauri/`、`server/rust/` 平级）：`Skill`/`ErasedSkill` trait、`SkillRegistry`（内存 + TOML 策略文件）、`ProjectContext`（SQLite 版本化迁移 + Project/ResearchNote/Inspiration/QaReport/Provenance CRUD + 来源链回溯），共 21 个单测，代码完整无占位。
- 新建 `scripts/diag_rust_stage.py`：对 `crates/muse-skill-core/Cargo.toml` 跑 `cargo fmt --check`/`clippy -D warnings`/`test`；`cargo` 缺失时报 `SKIPPED_ENV`（同 nvidia-smi 探针待遇，不计失败）。
- 追加修改 `scripts/diag_auto.py`（已备份 `.qw-backups/20261130/scripts_diag_auto.py.orig`）：接入上面的新阶段，结果写入 `reports/diag_latest.json` 的 `rust_stage` 字段，并纳入总体 `ok` 判定；纯追加补丁，未改动任何既有探针/既有字段。
- **没有触发诊断**：本 Agent 本轮依然没有运行 `reports/diag_request.flag` 去实测上述代码。`docs/COVERAGE.md` 据此把这部分如实标为"部分验证"（代码已落盘，未 cargo 验证），不是"已验证"。
- 没有改动 `start_diag_watcher.bat`——它只固定调用 `scripts/diag_auto.py`，这条调用链本身没变，新增验证通过 `diag_auto.py` 内部的"可选阶段"模式接入（与已有的 `perf_budget`/`ledger_summary` 同一模式），不需要也不应该碰 `.bat` 的固定命令安全边界。
- 下一步（续作从这里开始，不需要再等你决定架构方向——保守默认已经写进 `docs/BLOCKERS.md` RB-004）：
  1. 触发一次诊断（确认 `start_diag_watcher.bat` 仍在运行后，写 `reports/diag_request.flag`），拿到 `crates/muse-skill-core` 的真实 `cargo fmt/clippy/test` 结果，把 `docs/COVERAGE.md` 对应行从"部分验证"按真实结果更新为"已验证"或列出具体失败。
  2. 挑选的首个真实技能包装：字幕时间轴计算——输入为配音真实时间戳序列，输出为按真实时长切分的字幕条目；只验证"技能通过 trait 接入注册中心、用 `ProjectContext` 记录来源链"这条链路，不涉及 GPU/ComfyUI，不改动任何 Python 现有 TTS/ASR 实现。

## 补充指令第三轮：验证桥接硬化，SubtitleTimelineSkill 暂缓（2026-11-30 · AWS Quick）

- 用户要求先暂停 SubtitleTimelineSkill 实现，本轮只硬化 `scripts/diag_rust_stage.py`：
  1. 每条 cargo 命令超时 600s → 可配置默认 900s（`MUSE_DIAG_RUST_TIMEOUT` 覆盖），理由是 `rusqlite(bundled)` 首次构建需编译 SQLite C 源码，比纯 Rust crate 耗时更多，600s 虽已超过用户要求的 300s 下限，但给首次构建这个最坏场景留更多余量更稳妥。
  2. 新增显式 `verified: bool` 字段（顶层 + 每个 crate），`True` 仅代表"真实跑完并 PASS"，`SKIPPED_ENV`/`FAIL` 强制为 `False`；`diag_auto.py` 的 `rust_stage` 字段与 `diag_latest.md` 摘要行都已切换为读 `verified`，不再单看 `overall`，避免"cargo 不在 PATH"被误读成"验证通过"。
- **依然没有触发真实诊断**；这次改动本身的正确性也要等第一次真实运行确认。
- `docs/BLOCKERS.md` RB-004 已追加：① 本轮桥接硬化记录；② SubtitleTimelineSkill 修正版设计的完整文字记录（无副作用执行 / Unicode 字符数计数 / 补充 4 个单测场景），**未写任何实现代码**，等用户确认 21 个测试 + clippy + fmt 全绿后再动手。
- 下一步：等待用户在本机确认 `start_diag_watcher.bat` 在线、触发诊断或直接跑 `cargo fmt/clippy/test`，把 `crates/muse-skill-core` 的真实结果带回来；AWS Quick 在那之前不会推进 SubtitleTimelineSkill 代码。

## 补充指令第四轮：全项目 overall/SKIPPED_ENV 排查 + run_all_checks.bat（2026-11-30 · AWS Quick）

- 先读了 `QUICK_RULES.md`、`PROGRESS.md`：确认当前有另一个具备真实命令执行能力的本地 Agent 正在并行工作（环境排障：`<MUSE_ROOT>` 目录带 Low Mandatory Level 完整性标签导致项目内 venv 启动失败，已用项目外 `D:\venvs\muse_dev` 绕过；该 Agent 已在今天 20:25-20:28 左右跑过 pytest）。本轮没有碰该 Agent 正在改的任何文件（`pyproject.toml`、`tests/*.py`）。
- 全项目搜索了所有读取 `overall`/`rust_stage`/`SKIPPED_ENV` 的位置（范围覆盖 `scripts/`、根目录 `.bat`、`src/muse/`、`docs*`），逐处记录在 `CHANGELOG.md`：
  - **已修复**：`scripts/diag_auto.py` 新增顶层 `rust_verified` 字段+标题行警示；`scripts/ledger_summary.py`（官方四态账本生成器）原来完全没读 `rust_stage`，已补上独立展示行；`run_diag_auto.bat` 的旧注释已改写，不再暗示"退出码0=全部已验证"。
  - **发现但未改**：`src/muse/deep_health.py` 的 `_last_diagnostic()`（供 `GET /api/v1/health/deep` 用）同样会在 `rust_stage` 为 `SKIPPED_ENV` 时报 `status: ok`——这是生产代码，超出本轮"只改诊断脚本"的范围，且与并行 Agent 当前编辑的 `src/muse/` 有冲突风险，如实记录为待办，交给你决定。
- `scripts/diag_rust_stage.py` 新增 `failure_category` 分类（missing_cargo / missing_cargo_component / missing_c_compiler / compile_failed / test_failed / fmt_check_failed / timeout / unclassified_failure）+ 只读 `probe_toolchain()`（`shutil.which` 探测 cargo/cl/gcc/cc，不安装任何东西）。
- 新增 `run_all_checks.bat` + `scripts/run_all_checks.py`：双击一次聚合跑 ① scripts/ 全量 py_compile 语法检查 ② Rust crate 验证（cargo fmt+clippy+test） ③ `D:\venvs\muse_dev` 下的 pytest 基线 ④ `ui-prototype` 构建到 `tmp/` 临时目录（不碰现有 `dist/`）；四项互相独立，任何一项失败/跳过都不中断后续项；结果写 `reports/qw_smoke/run_all_checks_latest.json`/`.log`（刻意不用裸 `latest.*`，避免与 `muse_smoke.py`/`muse_full_diag.py` 已占用的同名产物冲突，详见 CHANGELOG）；窗口结束前 `pause`。
- 已对 `run_all_checks.bat` 做静态自检：引号/路径空格（复用 `run_diag_auto.bat`/`run_diag.bat` 已验证过的解释器探测与退出码传递模式）、退出码处理（`set "RC=%ERRORLEVEL%"` 紧跟在调用之后立即捕获，`endlocal & exit /b %RC%` 保证退出码不被 `endlocal` 清空）均确认无误；项目路径含空格但无中文，脚本自身产物路径也全部是 ASCII，`chcp 65001` 已覆盖中文输出显示。
- `scripts/run_all_checks.py` 里对 `npm run build` 改用 `["cmd", "/c", npm, ...]` 而不是直接 `[npm, ...]`——因为 Windows 上 `npm` 解析为 `npm.cmd`，Python `subprocess` 不经 `cmd.exe` 直接启动 `.cmd` 文件常会报 `WinError 193`，这是实操中真实会踩的坑，不是假设性加固。
- 本轮全程未运行任何命令、未触发诊断、未执行 cargo/pytest/npm；所有"已验证/未验证"状态保持如实。
- 准确的运行命令：双击项目根目录下的 `run_all_checks.bat`（或在其所在目录执行 `run_all_checks.bat`）。
- 跑完后需要回传的内容：① `reports/qw_smoke/run_all_checks_latest.json` 里顶层 `counts` 与每个 `steps[].status`/`verified`（Rust 步骤看 `steps[].detail.verified` 或 `detail.crates[].verified`）；② 控制台打印的汇总表；③ 任何状态为"失败"的步骤，其 `tail` 字段或对应日志文件（pytest 见 `reports/qw_smoke/pytest_<时间>.log`）的最后 60 行。

## 补充指令第六轮：结果核实 + deep_health.py 修复 + G2/I2/G6 + muse_e2e.py 排查（2026-11-30 · AWS Quick）

- **关键发现**：用户声称已运行 `run_all_checks.bat`，但本 Agent 核实后发现 `reports/qw_smoke/run_all_checks_latest.json`/`.log` 均不存在；用户指向的 `reports/qw_smoke/latest.log` 是 2026-11-29 的旧文件（早于 `run_all_checks.py` 被创建），与本轮脚本无关。因此第 1 步"归类失败根因"没有真实数据可用，已跳过而不是编造分析。
- 已完成 `src/muse/deep_health.py` 修复 + `tests/test_deep_health.py`（5 用例）+ `src/muse/media.py`、`scripts/validate_desktop_rust.py`、4 个 OpenMotion PowerShell 脚本的硬编码路径修复（G2）+ `tests/test_media.py` 新增 4 用例 + `docs/PROGRESS.md` 归档重写（I2）+ 根目录杂项清单（G6，只读未移动）。详见 `CHANGELOG.md` 本轮条目、`ISSUES.md` 新增小节。
- **`scripts\muse_e2e.py` 不存在**：全仓搜索确认，`QUICK_RULES.md` 引用的这个完成标准脚本从未被创建过。这需要你决定范围（测什么、断言什么），不是本 Agent 能单方面定义的产品决策。
- 本轮全部结论为**仅静态确认**，没有运行任何命令。
- 下一步，需要你做的事（只有一件，其余都已经按顺序推进完）：
  1. 确认 `run_all_checks.bat` 是否真的双击运行过；如果没有，现在运行一次，把真实的 `reports/qw_smoke/run_all_checks_latest.json`（含 `counts`、每个 `steps[].status`/`verified`）和控制台汇总表贴回来——这是让 `crates/muse-skill-core`、`deep_health.py`、`media.py` 等全部新增/修改代码从"仅静态确认"变成"已运行验证通过"的唯一方式。
  2. 告诉我 `scripts\muse_e2e.py` 期望测什么（或者这件事交给另一位并行 Agent，本 Agent 不需要管）。

## 补充指令第七轮：发现并行 Agent 真实进度 + 交付 scripts\muse_e2e.py（2026-11-30 · AWS Quick）

- **重要发现**：续作前按记忆规则重读根目录 `PROGRESS.md`，发现具备真实执行权限的并行 Agent 在用户告知"已暂停"（20:28）之后仍继续工作到 21:35，真实跑过一次全量 pytest（**3152 passed，0 failed，0 errors，526s**），完成了 F1/F2/I1/I3/I4/I7/G1/G3/G4/G5/G7，并把 I2/G2/G6 标记为"剩余未处理，已向你确认优先级"——与本 Agent 第六轮独立处理的正是同一批积压项。已逐一核实 `ISSUES.md`/`docs/PROGRESS.md`/`media.py` 当前内容，**本轮没有发生真实覆盖冲突**（两边刚好没碰同一文件），但这是运气，不是设计使然，已如实记录在 `CHANGELOG.md`，提请你在下次让该并行 Agent 继续前先同步一下状态，避免以后在同一批积压项上重复劳动。
- **交付 `scripts\muse_e2e.py`**（此前确认不存在的文件，QUICK_RULES.md 完成标准第 (2) 条引用它）：
  - 范围：只覆盖 pytest/`muse_smoke.py` 没覆盖的东西——sidecar（`muse_sidecar_main.py`）的真实 OS 子进程边界。
  - E1：以真实子进程跑 `python -m muse_sidecar_main --self-test`，要求退出码 0 + `{"self_test":"passed"}`。
  - E2：以真实子进程跑 `--serve` 模式（走 Tauri 同款 `MUSE_SESSION_TOKEN`/`MUSE_LAUNCH_NONCE` 环境变量契约），对真实 socket 发真实 HTTP 请求，再验证 `terminate()` 能让它干净退出、端口真的释放——这是 E1 和既有 `run_self_test()` 都没覆盖过的（它们都没真正起退出过一个子进程）。
  - 已接入 `run_all_checks.bat` 作为第 5 步。
- 证据类型：**仅静态确认**，脚本本身从未被执行过。
- 下一步，需要你做的事（仍是同一件）：运行 `run_all_checks.bat`，把真实结果（含新的 muse_e2e 步骤）贴回来。
