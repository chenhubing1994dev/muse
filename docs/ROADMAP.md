# ROADMAP — Muse 全量计划盘点（Rust 技能化改造视角）

> 最新同步：2026-12-06（`crates/muse-skill-core` 已落地 `SkillRegistry`、`ProjectContext`、`planner`、`scheduler`、`SubtitleTimelineSkill`、`StoryboardTimingSkill` 与 `muse_skill_cli`，并已正式接入 Python `commander_planner.py`、`commander_api.py` 与 `one_click_video.py` 真实视频生产链路；详见 `reports/MUSE_FULL_SYSTEM_AUDIT.md` 与 `reports/MUSE_TEST_EVIDENCE.md`）。
> 初始生成：2026-11-30（AWS Quick，续作本仓库既有工程）。
> 本文件**不取代**既有权威文件，是在它们之上新增的「单份合并索引」，专用于本轮「统一技能体系／Rust 编排引擎」改造：
> - 续作入口仍是 `QUICK_STATE.md` →「下一步」。
> - 验收真相仍是 `docs_quick_state/00–05`（AC 矩阵/拓扑/四态矩阵/缺陷总账/波次/自动账本）与 `reports/diag_latest.json`。
> - 愿景与红线仍是 `docs/VISION.md`、`AGENTS.md`、`MUSE_B391_MEGA_PROMPT.md`。
> - 本文件只做「盘点 + 到 Rust 技能化目标架构的映射」，不复述、不修改上述文件的结论；状态列全部引用既有验证记录，没有新增未验证结论。

## 范围与方法说明（必须先读）

- `docs/` 下有 289 个文件，其中约 215 个是单次里程碑快照（`PROGRESS_B###_*.md`，B-001 到 B-400+ / `PROGRESS_*.bak`）。逐条抄录会让本文件失去可读性，也会与它们本身的时间戳记录重复。**本文件按"版图/子系统"聚合**，每个聚合行给出代表性来源文件 + 里程碑编号范围；要看某一条里程碑的原始叙述，直接开对应的 `docs/PROGRESS_B###_*.md`。
- "状态"列的值只能是下列四种之一（对应补充指令的"没有第三种状态"要求）：
  - **已验证**：有 `reports/`、`docs_quick_state/05_LEDGER_AUTO.md` 或具名 PROGRESS 文档里的真实运行证据（探针/单测/样片/哈希）支持。
  - **部分验证**：代码/模块存在且过单测，但端到端真机链路、目标平台或对外集成未证实（原文常写"部分通过"/"已实现待验收"/"CONTRACT_ONLY"）。
  - **未开始**：没有对应实现，或目标是本轮新提出的 Rust 化目标尚未落地。
  - **受阻**：有明确技术/环境/人工决策阻塞（对应条目在 `docs/BLOCKERS.md` 有展开）。
- "对应的 crate / 里程碑"列：现状代码绝大多数在 `src/muse/`（Python），Rust 侧目前只有 `src-tauri/`、`desktop/src-tauri/`（两份桌面壳，是否重复见 `docs/COVERAGE.md` 与 `docs/BLOCKERS.md` RB-003）与 `server/rust/`（axum 反向代理壳，明文声明"不是第二套调度器"）。因此多数行的 crate 列写的是**提案（尚未创建）**，不是既成事实。

---

## 1. 统帅 / 调度 / 适配器 / 专家舰队

| 来源文件 | 功能 | 优先级 | 现状模块（Python） | 目标 Rust crate（提案） | 里程碑 | 状态 |
|---|---|---|---|---|---|---|
| `docs/AGENT_COMMANDER.md`, `docs_quick_state/01_FUSION_TOPOLOGY.md`, `docs_quick_state/02_SUBSYSTEM_MATRIX.md` | Muse Commander 唯一调度门面：DAG 依赖、审批、Kill Switch、超时熔断、独立审查、凭证链 | P0 | `muse_commander.py` + `task_queue.py` | `muse-commander`（规划引擎，对应补充指令「三/四」） | B391 全链路融合 | 已验证（AC-020~025/031/033/034，见 `docs_quick_state/00` 与 `05_LEDGER_AUTO.md`：57 探针 56 PASS） |
| `docs/PROGRESS_B346_VIDEO_WORKER_GRANT_BOUNDARY.md` 等 | GPU 资源仲裁与并发治理 | P0 | `resource_governor.py` | `muse-resource-governor` | B135, B346 | 部分验证（并发上限按 CPU/RAM 实测；GPU 显存探测始终 `unknown`，见 `docs/ARCHITECTURE.md`「資源治理實現邊界」） |
| `docs_quick_state/03_ISSUES_LEDGER.md` P1-02 | 两套派发路径未收口（`MuseCommander` 门面 vs `MuseRuntime.dispatch_commander_once`） | P0 | `unified_runtime.py` | 并入 `muse-commander` | Wave 1-2 | 受阻（见 BLOCKERS RB-005，内部统一未完成，683 行视频线并发维护中） |
| `docs/UNIVERSAL_SKILL_FUSION.md` | 外部开源项目 → 能力候选注册（GitHub/GitLab 归档，确定性抽取，默认 `unverified`） | P1 | `software_crafting.py` / fusion 模块 | `muse-skill-fusion`（对应补充指令「二.4」插件机制） | B-100 系列 | 部分验证（流程、安全限额已写；未见本轮新候选激活记录） |
| `docs/PLUGIN_PLATFORM_V1.md`, `docs/PLUGIN_SANDBOX_EXECUTION_AUDIT_B387.md` | 插件治理：manifest 校验、崩溃隔离、执行默认关闭 | P1 | `plugin_platform.py` | `muse-plugin-host` | B-plugin, B387 | 已验证（AC-060/061） |
| `docs/EXECUTION_PLAN.md` P0.1-0.4 | 工程回归实验 vs 研究假设验证的分层；Reviewer 独立性 | P0 | `review_gate.py` / `test_runner` | `muse-review-gate` | 持续 | 已验证（AC-025，builder≠reviewer 强制） |

## 2. 双轨记忆 / Obsidian / 项目上下文

| 来源文件 | 功能 | 优先级 | 现状模块 | 目标 crate（提案） | 里程碑 | 状态 |
|---|---|---|---|---|---|---|
| `docs/ARCHITECTURE.md`「Memory」 | User Track / Agent Track 双轨记忆，来源/置信度/修订链 | P0 | `memory.py`, `dual_track_memory.py` | `muse-memory`（对应补充指令「三.1」项目上下文 SQLite 持久化） | 持续 | 已验证（AC-010~015） |
| `docs/ARCHITECTURE.md`「Obsidian」 | 已批准记忆单向镜像到 Vault，只读哈希审计 | P1 | `obsidian_cli.py`, `obsidian_vault` | `muse-memory`（子模块） | 持续 | 已验证（AC-013） |
| `docs_quick_state/03_ISSUES_LEDGER.md` P1-08 | 旧 User Track 记忆批量认知标签迁移 | P1 | `review_legacy_memory.py` | — | T7 | 已验证（AC-015，真实库已迁移）；批量确认策略仍「待拍板」 |
| `docs/02_SUBSYSTEM_MATRIX.md` | MemPalace 语义检索 | P2 | `mempalace_adapter.py` | — | — | 部分验证（CONTRACT_ONLY，需 `MUSE_MEMPALACE_COMMAND`） |

## 3. 研究 / 知识 / 玄学灵感引擎（对应补充指令「三.3」双向联动）

| 来源文件 | 功能 | 优先级 | 现状模块 | 目标 crate（提案） | 里程碑 | 状态 |
|---|---|---|---|---|---|---|
| `docs/EXECUTION_PLAN.md` P1.1 | 易经/奇门遁甲/紫微斗数/大六壬规则知识库 | P1 | `xuanshu_fusion.py`, `metaphysics_label.py`, `ziwei_adapter.py` | `muse-xuanshu`（灵感技能） | P1.1-1.4, B384 | 部分验证（四体系已有 profile 与跨体系比较 API；"不是完整排盘器"，`source_refs` 仍为空） |
| `docs/METAPHYSICS_ENGINE_RESEARCH.md`, `docs/QIMEN_POC.md`, `docs/ZIWEI_POC.md`, `docs/KINLIUREN_POC.md` | 四体系独立 POC | P1 | 同上 | 同上 | 各自 POC | 部分验证 |
| `docs/ARIS_FUSION_RESEARCH.md` 等 `*_FUSION_RESEARCH.md`（约 20 份） | 开源项目能力调研（Harness2/Herdr/MemPalace/MoneyPrinterTurbo/NeonClipping/OMC/OpenMontage/Paperclip/Upstream 等） | P2 | 各自 adapter（存在/契约测试为主） | 经 `muse-skill-fusion` 统一接入 | B-fusion 系列 | 部分验证（多数 CONTRACT_ONLY 或 UNCONNECTED，见 `docs_quick_state/02` 行「dsh / Super Agent Party」） |
| `docs/EXECUTION_PLAN.md` P0 | 研究证据闭环：ResearchPipeline、Research Wiki 七类对象、正反证 | P0 | `research_pipeline.py`, `research_knowledge.py` | `muse-research`（对应补充指令「三.3」研究笔记反哺灵感） | 持续 | 已验证（AC-040/046/047，`research_wiki` 门面完整；P1-04：生产入口尚未全调用） |
| `docs/SELF_EVOLUTION_CREATION_ROADMAP.md`, `docs/SELF_IMPROVEMENT_RESEARCH.md` | 失败/质检反向驱动改进提案 | P0 | `evolution_guard.py`, `improvement_store` | `muse-evolution`（对应补充指令「三.4」经验库） | 持续 | 已验证（AC-051/052，版本化 + 高风险门 + 回滚） |

## 4. 多媒体工厂（文案/分镜/镜头生成/配音/字幕/合成/质检/导出）

> 对应补充指令「一/二/三」要求统一抽象的技能清单：研究→选题→文案→分镜→镜头生成→配音→字幕→合成→质检→导出。下表按该顺序列出**现状实现**与**目标 Rust 技能边界**。

| 工序 | 来源文件（代表） | 现状模块 | 目标 skill crate（提案） | 真实上限 / 契约来源 | 状态 |
|---|---|---|---|---|---|
| 选题 | `docs/BUSINESS_OPPORTUNITY_ENGINE.md`, `business_opportunities.py` | `business_opportunities.py` | `skill-topic-select` | Commander 审批后进入 Workflow C | 已验证（AC-076，Workflow C 统帅主干） |
| 研究支撑 | 见上「3. 研究」 | `research_pipeline.py` | `skill-research` | SearXNG endpoint 需显式配置 | 已验证（基础设施）/部分验证（生产接线） |
| 文案/分镜 | `docs/MUSE_VIDEO_NARRATION.md`, `MUSE_B391_MEGA_PROMPT.md`「一」 | `video_product_builder.py` | `skill-script-storyboard` | 必须读 `video-motion`(Remotion) 与 Wan/ComfyUI 的**真实**镜头时长/运动上限，不得凭估算（补充指令「三.3」） | 部分验证（`build_from_source` 的 `audio_mode=narration` 目前是"接入现成音轨"，不是"文本→TTS"，见 `MUSE_B391_MEGA_PROMPT.md` B 节） |
| 镜头生成（AI） | `MUSE_B391_MEGA_PROMPT.md`「路径 B」, `docs/PROGRESS_B166_WAN_GPU_SMOKE.md` 等 Wan 系列 | `video_task_worker.py`, Wan/ComfyUI adapter | `skill-shot-gen` | 需 Commander Admission + GPU WAL 租约；`HTTP 409 video.commander_admission_required` 是合法 fail-closed，不可绕过 | 部分验证（接线存在；ComfyUI 实机生成未在本轮复核，见 BLOCKERS RB-004） |
| 镜头生成（本地动效） | `MUSE_B391_MEGA_PROMPT.md`「路径 A」 | `video-motion/`(Remotion) + FFmpeg | `skill-shot-gen`（本地分支） | 不依赖大显存；失败必须使产品失败，禁止静默降级为无动效 MP4 | 部分验证 |
| 配音/TTS | `docs/PROGRESS_B400_TTS_HYPERFUSION.md`, `QUICK_STATE.md` B400 | `tts_hyperfusion.py`，IndexTTS-2 MLX / SoulX-Podcast 适配器，粤语 TTS | `skill-voiceover` | IndexTTS 需 Apple Silicon；SoulX 需 Linux+CUDA；Windows/AMD 当前平台均不支持真实合成 | 部分验证（单测/契约通过；目标平台真实合成**外部阻塞**） |
| 字幕（真实时间戳驱动，对应补充指令「三.3」） | `docs/PROGRESS_B146_SUBTITLE_REVIEW_WORKFLOW.md`, `docs/PROGRESS_B148_HUMAN_SUBTITLE_REVIEW_CLI.md` | ASR + 字幕时间轴模块 | `skill-subtitle` | 字幕/镜头时长必须由配音真实时间戳驱动，不得估算 | 已验证（Canto ASR/SRT 曾有真实样片证据，见 TODO.md） |
| 合成 | `docs/VIDEO_FUSION_RESEARCH.md`, FFmpeg/Remotion 混剪 | FFmpeg pipeline | `skill-compose` | 真实 `ffprobe`/全片解码 QA | 已验证（AC-070/071，"FFmpeg 实合成 LIVE"） |
| 质检（失败反向驱动返工，对应补充指令「三.3」） | `docs/PROGRESS_B132_VIDEO_QA_GATE.md`, `docs/VIDEO_REVIEWER_SIGNER.md` | `video_qa.py`, `publish_gate.py` | `skill-qa` | 字幕/文案问题 → 回创作技能；画面 → 回镜头生成；音频 → 回配音；只重做出问题环节 | 已验证（QA/非商业发布门禁有单测）；「只重做故障环节」的编排级实现未开始（见 ROADMAP 第 6 节） |
| 导出 | `docs/PRODUCT_LIFECYCLE.md` | `product_builder.py` | `skill-export` | 固定模板 + CSP + SHA-256 校验 + 幂等构建 | 已验证（B-085 验收：产品 4/4、状态 API 15/15） |

## 5. 守护 / 进化 / 插件治理

| 来源文件 | 功能 | 优先级 | 现状模块 | 目标 crate | 状态 |
|---|---|---|---|---|---|
| `docs/AUTONOMOUS_WORK_CYCLE.md` | 新会话启动规程、每项工作闭环 SOP | P0 | 流程文档（非代码） | 规程直接适用于 Rust 化改造，不需要重写 | 已验证（治理流程本身） |
| `docs/AUTONOMY_STATE.md` | 持续开发模式状态指针 | P0 | — | — | 已验证（最后更新 2026-11-28 12:08） |
| `docs_quick_state/03_ISSUES_LEDGER.md` P1-07 | 认知标签全局统一 | P1 | `epistemics.py` | `muse-epistemics` | 部分验证（映射完成；API 响应层未统一） |

## 6. 本轮新增目标：Rust 技能注册中心 + 规划编排引擎 + 桌面「计划与进度」页

> 这是补充指令「二/四/五」提出的**新架构**，当前仓库没有对应实现（Rust 侧只有桌面壳与反向代理壳）。列为独立条目，状态统一为「未开始」，避免和上面「已有 Python 能力的盘点」混淆。

| 子项 | 对应补充指令章节 | 目标 crate（提案） | 状态 | 备注 |
|---|---|---|---|---|
| 技能 trait 抽象（名称/版本/serde I/O/依赖/资源类型/成本类型/健康与能力状态/超时重试） | 二.1-2 | `muse-skill-core`（trait 定义） | 未开始 | 需先定好 trait 签名，才能把 Python 技能逐个"适配"而不是"重写"，建议先做 1-2 个薄 Rust 包装（如字幕时间轴）验证契约可行性 |
| 技能注册中心（发现/健康探测/缺依赖阻断） | 二.3 | `muse-skill-registry` | 未开始 | 与既有 `CapabilityRegistry`（Python）功能有重叠，需先决定「并存」还是「迁移」 |
| 外部工具技能后端封装（FFmpeg/ComfyUI/本地模型服务） | 二.4 | `muse-skill-backends` | 未开始 | ComfyUI/FFmpeg 控制目前都在 Python 侧；封装前需先确认本 Agent 可用的执行通道（见 BLOCKERS RB-001/002） |
| 项目上下文 SQLite 持久化（主题/研究笔记/灵感/风格/分镜/素材/质检/反馈，来源链可追溯） | 三.1 | `muse-project-context` | 未开始 | 现有 `memory.py`/`research_knowledge.py`/`task_queue.py` 已有等价的 SQLite 表，设计提案见 `docs/ARCHITECTURE.md`「Rust 技能注册中心与项目上下文设计提案」一节 |
| 目标规划器（DAG 拆解，可暂停可恢复） | 四.1 | `muse-planner` | 未开始 | 与既有 `CommanderPlanner`（Python，已有角色受限 DAG + 本地模型生成 + 安全回退）功能重叠，需先决定收编方式 |
| 资源感知调度器（GPU 串行/CPU·IO 并行/优先级/退避重试） | 四.2 | `muse-scheduler` | 未开始 | 与既有 `resource_governor.py` + `TaskQueue` 功能重叠 |
| 反思→重新规划（失败后换参数/换后端/编码回退/判定失败） | 四.3 | `muse-planner`（子模块） | 未开始 | 现状失败处理分散在各 Worker/Builder，没有统一的"重新规划"节点 |
| 计划模板与定时计划（每日灵感/夜间重跑） | 四.4 | `muse-routines`（对标 Python `routines.py`） | 部分对应已有 | Python 侧 `muse-routines`/Watchdog 已实现等价功能；是否需要 Rust 重写待决策 |
| 桌面「计划与进度」页 | 五.1 | `desktop/src-tauri` 前端新增视图 | 未开始 | 现有 `ui-prototype` CommanderPanel 已有审批/Kill/适配器四态展示，可复用其数据契约 |
| 桌面「技能中心」页 | 五.2 | 同上 | 未开始 | — |
| 桌面「经验与质检」页 | 五.3 | 同上 | 未开始 | 可复用 `video_qa`/`publish_gate` 既有质检分数数据 |
| 首页一键创作改为调用同一规划引擎 | 五.4 | — | 未开始 | 现状首页/Portal 入口分别调用各自 Builder，未统一 |

## 7. 集成验收场景（补充指令「六」）

| 场景 | 依赖 | 状态 | 说明 |
|---|---|---|---|
| A 玄学灵感→研究→文案→分镜→成片全自动 | Commander + 全部技能链 | 未开始（Rust 化编排）/ 部分验证（Python 链路已有分段证据，见本文件第 3/4 节） | 需先打通「技能注册中心」才能按本轮口径验收 |
| B 单镜头质检失败只重做该镜头 | `skill-qa` 的定向返工路由 | 未开始 | 现状 QA 失败后的"只重做故障环节"编排逻辑未实现 |
| C 中途强制关闭、重启自动恢复断点 | `muse-planner`/`muse-scheduler` 持久化 DAG | 部分验证（Python `TaskQueue` 已有租约/心跳/崩溃回收，AC-001 系列；Rust 规划引擎尚未存在） | — |
| D 关闭 ComfyUI，系统明确阻断不降级 | `skill-shot-gen` 健康探测 | 部分验证（`HTTP 409 video.commander_admission_required` 与 GPU fail-closed 原则已在 Python 侧确认；本 Agent 本轮未能实机触发关闭 ComfyUI 的验证，见 BLOCKERS RB-004） | — |
| E 批量三条主题验证 GPU 串行/CPU 并行与瓶颈 | `muse-scheduler` | 未开始（Rust）/ 部分验证（Python `resource_governor` 并发上限已验证，瓶颈分布未专项测量） | — |

全部真实命令、输出与产物证据将在实际跑通场景时写入 `docs/INTEGRATION.md`（本轮尚未创建，因为上述 Rust 侧前置条件均未开始，提前写验收记录会违反「不得宣称完成」）。
