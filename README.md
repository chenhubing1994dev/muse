# MUSE — 万象融合 · 自主研究 · 自我进化 · 自主创作

> **让灵感成为问题，让研究沉淀为知识，让知识推动创造与进化。**
>
> **让知识之火不断传递，让未知成为探索的起点。**

状态快照：**2026-12-10（本地 Qwen4-35B-A3B 思考引擎全仓整合与思考链可观测性落盘 + 商业自主运营 Checkpoint 025 + 粤语离线 TTS/ASR 硬字幕与 Wan 2.1 实机通关 · 全量回归 3,583+ 用例覆盖）** · 持续开发中 · 本地优先
本介绍按「已验证 / 已实现待验收 / 开发中 / 规划中」诚实分层，不把路线图包装成现成功能。

> **桌面端与 CLI 快速入口**：Windows 桌面安装包由 Tauri v2 + NSIS 构建；命令行用户可直接阅读 [`docs/MUSE_CLI_GUIDE.md`](docs/MUSE_CLI_GUIDE.md)（含 43 个精选子命令、独立绿色版 `muse.exe` 用法与 5 大可落地变现实战玩法）。

Muse 是一个由创造者发起的长期智能体项目：以唯一的 **Muse Commander** 为调度中枢，把长期记忆、研究求证、专家协作、内容创作与验证改进连接进同一条可追溯、可审计的工作循环。它不是单轮聊天助手，也不是要堆叠一群聊天机器人；"意识体""宇宙最强"等表述仅作品牌修辞与长期愿景，**不代表软件已被证明拥有主观意识或客观排名**。

---

## 一、Muse 是什么：从一次回答，到一个持续工作的创造系统

传统 AI 对话往往止于一次回答。Muse 的产品方向，是让灵感、知识、工具与成果进入同一条可追溯的工作循环——不是把多个聊天机器人简单拼接，而是由 **Muse Commander 统一规划、调度与授权**：按任务需要调用研究、记忆、专业 Agent 和创作工具，再把执行结果、失败原因与验证证据沉淀下来。

- **感知与灵感** — 从问题、知识缺口、历史经验与跨领域线索中发现值得探索的方向。
- **记忆与研究** — 保存来源与经验，检索公开资料，拆分主张，寻找支持材料、反面证据与替代解释。
- **规划与协作** — Commander 拆解任务，按角色和真实资源安排研究、设计、开发与审查。
- **创作与交付** — 把研究与想法转化为软件原型、自动化流程、视频与其他可体验成果。
- **验证与进化** — 记录测试、质检、失败与反馈，形成改进提案，经审查与授权后再升级。

> Muse 所说的"自主进化"，是可观察、可验证、受权限约束的软件改进流程；"意识体"是品牌愿景比喻，不代表机器已被证明具有主观意识。

---

## 二、品牌与宣传资料

Muse 的品牌叙事与对外介绍有一套独立的宣传资料，本处统一说明其现状与边界：

- **品牌图文宣传册（第一版）**：A4 版式、5 页，含独立封面。文案、HTML 源稿与「事实核验表」已成稿；PDF 与封面已生成并核对文件签名、页面尺寸、页数与文字抽取。**逐页视觉复核与社交分享图仍待完成**，分享目录当前为空。
- **第二版产品介绍册（0.1 内容框架）**：面向潜在试用者/合作方，规划 6–8 页；页面结构、价值主张与证据映射已建立，**完整文案审校与排版未完成**。
- **事实核验纪律**：宣传稿每项主张都映射到代码、测试或可复现产物（见「事实核验表」），并明确标注 已验证 / 已实现待验收 / 开发中 / 规划中；测试夹具、mock 与合成测试音不得包装成真实作品或真实旁白。

- 制作规范与交付清单：[`docs/MUSE_BRAND_BROCHURE_PLAN.md`](docs/MUSE_BRAND_BROCHURE_PLAN.md)
- 品牌资料进度补记：[`docs/PROGRESS_BRAND_2026-11-17.md`](docs/PROGRESS_BRAND_2026-11-17.md)
- 产品主张 → 证据映射：[`docs/MUSE_PRODUCT_EVIDENCE_MAP_2026-11-17.md`](docs/MUSE_PRODUCT_EVIDENCE_MAP_2026-11-17.md)

> 宣传册 PDF、封面及可编辑源稿位于本地 `artifacts/brand/`（含 `MUSE_BRAND_BROCHURE.pdf`、`MUSE_BRAND_COVER.png` 与 `source/` 文案源稿）。按仓库规范 `artifacts/` 不纳入版本控制，故不在本仓库提供直接下载；文件大小与 SHA-256 见上述进度补记。

---

## 三、产品宪章：五大支柱

完整宪章见 [`docs/VISION.md`](docs/VISION.md) 与 [`docs/MUSE_CONSTITUTION.md`](docs/MUSE_CONSTITUTION.md)，精神纲领见 [`docs/PROJECT_PROMETHEUS.md`](docs/PROJECT_PROMETHEUS.md)。

1. **灵感与记忆根基** — 从已批准记忆、用户目标与跨领域知识提出假设；易经、紫微、奇门、大六壬等传统术数只作文化象征与灵感生成，输出一律标记为「玄学推演／待验证假设」，绝不伪装成事实、科学证据或确定预测。不把 Agent 推测自动写成用户事实。
2. **超融合研究与代码进化** — 研究本地授权项目、官方文档、GitHub、论文与社区，保存 URL、日期、版本、license、内容哈希与可信度限制；按职责复用/适配 Ruflo（Agent/Swarm）、dsh（Ticket/授权/恢复）、Super Agent Party、agent-desktop，不复制重复控制平面。
3. **唯一 Commander 与专家调度** — Commander 是唯一权限与总调度权威；Ruflo、dsh、Party 等只能在授权范围内作适配器，不形成第二套队列或调度中心。选择执行者依据能力、在线状态、历史成功率、独立审查通过率、成本与权限匹配；没有真实可用 Agent 时明确阻塞，不伪造派发。
4. **资源感知并行引擎** — 并发受真实 CPU、可用 RAM、Runner 上限与 Provider 配额共同约束；保留系统余量，硬上限、背压、超时、取消、失败隔离、有限重试不可省略。GPU/显存只有实测验证后才参与调度，未知即标记 unknown，不超卖。
5. **万象超融合与灵感变现实** — 任何学科、文化、艺术、工程与个人灵感都可作为入口；建立「灵感捕获 → 解构 → 跨域组合 → 方案与任务图 → 专业工具编排 → 原型与作品 → 测试反馈 → 知识沉淀」闭环，创造目标不限软件，含视频、影视、艺术、音乐、游戏与虚拟世界。

工作循环：观察 → 找缺口 → 研究 → 提案 → 多 Agent 分工 → 实现 → 测试 → 独立审查 → 授权整合 → 经验回写 → 再检查。循环必须由真实任务、证据和验收驱动，不空转、不虚报。

---

## 四、当前状态速览（2026-12-10 / Checkpoint 025）

| 成熟度 | 能力 | 证据 |
|---|---|---|
| **已验证** | 唯一 **MuseCommander** / **TaskQueue** / **PhilosophyStore** 调度与持久化架构（L0–L4 规划执行分离、租约/心跳、fencing、崩溃恢复与 105 分钟 O(1) 压测）；**本地 Qwen4-35B-A3B（AD-IQ3_S ROCm）思考引擎全仓整合与思考链可观测性**（`MindLoop`、`local_planner`、`local_llm_advisor`、`chat_cli`、`autonomy`、`intake_runtime` 统一走 `config/muse.toml` 本地回环路由并绕过系统代理，`ModelChatResult.reasoning_content` 经脱敏限长摘要写入 `MindJournal` 与只读接口 `/api/v1/mind/state`，并在 `consciousness-map` 控制台展示单步耗时与推理摘要；实机复测 `MindLoop.perceive()` 36.75s、`local_llm_advisor` 直连 39.42s、结束自动释放显存）；**Omega 路由自动 AST 治理探针**（10/10 Omega POST 路由自动枚举与分类核验接入 `L4.12`，`DEBT_CEILING = 0`）；**视频工厂端到端交付闭环**（Dashboard 视频工厂、音视频 11 场景 QA 门禁、单镜头无损返工、人工视觉/听审 7 状态审批、`prompt_id`/`workflow_sha256`/`model_identity`/`artifact_sha256`/`qa_report_sha256` 全链溯源绑定、双线程原子打包 + TOCTOU 防护 + ZIP 路径穿越/重复成员/CRC 失败零解压拦截）；**统一 CLI 入口**（`muse` / `src/muse/cli.py`，含 `muse canto-video`、`muse one-click-video produce --wan21-tier --burn-subtitles`、Windows 绿色独立版 `muse.exe` 与 [`docs/MUSE_CLI_GUIDE.md`](docs/MUSE_CLI_GUIDE.md)）；**商业自主运营与反馈闭环（Checkpoint 022–025）**（零种子公网实时商机发现与去噪/候补池自动补足、7 维评分/否决引擎、粤语科技短视频 + 数字产品双流水线、`RevenueLedger` 账本对账 + 4 平台统一适配器 `draft_only` 门控、反馈信号权重校准与 `ImprovementStore` 待审提案，已结算收入如实 `US$0.00`）；`crates/muse-skill-core` Rust 三技能（含 `skill.video.qa_classify`）；Tauri v2 Windows NSIS 桌面安装包本地构建 | 2026-12-10 本机 Windows `scripts/run_all_checks.py` 全量回归：`py_compile`（126 文件 0 错误）、Rust `diag_rust_stage`（`fmt` + `clippy -D warnings` + `test`）、`ui-prototype` 隔离 `vite build`、`muse_e2e`（sidecar 端到端）均 **PASS**；`pytest` 3,583 用例初扫暴露 4 项守护回归（3,579 passed / 4 failed / 1 skipped / 337 subtests passed），当场清零 3 类根因后 5 份关联回归测试文件 **63 passed / 0 failed**；本地思考引擎与可观测性回归 `unittest` **29/29 PASS**（含脱敏/限长/落盘/Dashboard 状态读取）+ 实机 E2E 复测通过；`muse_diag.py`（`L1.3`/`L1.6`/`L4.12`）**3/3 PASS**、`pre_github_sync_audit.py` **PASS (0 findings)** |
| **已实现待完整验收** | Apple Silicon / Linux CUDA 实机语音合成；OpenMotion Studio 多镜头恢复与人工听感/视觉终审（注：**2026-12-09/10 本机 Windows 已全线通关**：① Wan 2.1 1.3B `S0`–`S3` 四档真机梯度并正式接入 `WAN21_QUALITY_TIERS` 生产桥接；② 离线粤语 ONNX TTS `canto-tts-nano` 48 kHz 实机合成 `9.05s`；③ 离线粤语 Whisper ASR `alvanlii/whisper-small-cantonese` 词级 `.srt` 硬字幕 + Wan 2.1 多镜头自动时长匹配合流管线 `src/muse/cantonese_wan21_composer.py` 实机产出 `11.68s` `832×480` 16 fps 硬字幕成片 `CER=0.1304`、`full_decode_ok=true`） | 详见 `artifacts/cantonese_wan21_subtitled_20261209/evidence.json`、`artifacts/cantonese_wan21_e2e_verify_20261209/evidence.json`、`artifacts/wan21_s3_480p_verify_20261209/evidence.json`、[`docs/PROGRESS_B400_TTS_HYPERFUSION.md`](docs/PROGRESS_B400_TTS_HYPERFUSION.md) 与 [`docs/PROGRESS_B399_OPENMOTION_STUDIO_RENDER_QA.md`](docs/PROGRESS_B399_OPENMOTION_STUDIO_RENDER_QA.md) |
| **持续演进（Checkpoint 001–025）** | 意识主循环 `muse-mind` 与 ResearchWiki 知识缺口联动；Autoresearch 沙箱假设实验与 `ImprovementStore.validate_and_promote()` 异体审查晋升；商业自主运营反馈闭环（`muse business autonomous --live-discover` / `feedback`）；FFmpeg Windows AppContainer + Job Object 沙箱；35,837 份历史快照只复制归档与可恢复校验；零密钥泄露预同步审计 `scripts/pre_github_sync_audit.py` | 详见 [`CHANGELOG.md`](CHANGELOG.md) 与 [`docs/AUTONOMY_LOG.md`](docs/AUTONOMY_LOG.md) |
| **规划中** | 经用户授权的外部平台 OAuth/API 真实发布、付费投放与真实收款；Android APK/AAB、iOS/macOS 构建与真机 PWA 验收；动态插件 WASM 执行；公网部署与反向代理安全验收 | 外部商业发布与收款默认 `draft_only` / `waiting_approval`，未经人工授权绝不执行 |

> 统计口径：2026-12-10 全量聚合以 `scripts/run_all_checks.py` 为准（`pytest` 共覆盖 **3,583** 用例 + **337** subtests，唯一跳过为可选包 `celestial-calendar==0.8.0` 未安装；初扫 4 项守护失败均已修复并完成 5 份关联回归测试文件 **63 passed / 0 failed** 复验）。正式 `data/` 与历史快照保持隔离保护。

---

## 五、核心能力地图

### 1. Commander、任务与专家协作
- **Muse Commander**：统一目标、权限、预算、TaskQueue/Ticket、审批、停止/取消与最终验收；不新增平行调度器。
- **任务生命周期**：SQLite 持久化队列、租约与心跳、`BEGIN IMMEDIATE` 原子领取、过期回收、有限重试、fencing 防止旧 Worker 完成已被接管的任务。
- **专家路由与 DAG**：角色 allowlist、依赖校验、safe fallback、并行 wave；32 是架构硬上限，**不代表 32 个真实 Agent 常驻在线或已跑满 32 路推理**。
- **独立审查门禁**：Reviewer 与 Builder 身份分离；高危发现可否决，但审查器不是自动正确性证明。
- 相关文档：[`docs/AGENT_COMMANDER.md`](docs/AGENT_COMMANDER.md)、[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)

### 2. 记忆、研究与 Research Wiki
- **双轨记忆**：User Track（用户事实）与 Agent Track（工作经验）分存；内容、来源、时间、版本、置信度、审批状态齐备；修订历史与软删除可追溯。
- **Obsidian 镜像**：SQLite 为权威源，Obsidian Vault 为**单向、只读哈希审计**的 Markdown 镜像，不双向同步。
- **研究管线**：多角度搜索（Bing RSS 无需 key、SearXNG 可配置）、来源抓取与归因、内容哈希、主张拆分、支持/反证/替代解释。
- **Research Wiki**：`idea / claim / source / experiment / decision / failure` 节点，配 `supports / refutes / relates / alternative / tested_by / addresses_gap` 等关系与证据审查数据模型。当前快照有规模积累（约 910 活跃节点、2,459 边、281 条证据候选），但 **证据审查与来源独立性数据仍不足**——这是「已有机制」，不是「所有主张均已独立审查」。
- 只读审计工具：`muse-research-wiki-audit`，`mode=ro` + `query_only`，不写知识库。

### 3. 灵感、玄学与超融合
科学、工程、艺术、文化、神话与个人灵感都可触发问题；易经、紫微斗数、奇门遁甲、大六壬等只用于象征观察、类比与假设生成，**不是科学证据**。每个灵感尽量转化为：清晰问题 → 可检验假设与替代解释 → 研究/实验计划 → 可体验原型 → 含成功/失败/局限的复盘。玄学灵感引擎（ziwei / qimen-rs / kinliuren）已做隔离依赖安装与版本核验（B384），但**尚未全部接入生产工作流**。

### 4. 视频生产线（真实链路，非低质批量生成）
`选题 → 研究 → 脚本/分镜 → 素材 → 视频生成 → 剪辑包装 → 质量检查 → 产品交付 → 发布复盘`

- 本地 Wan / ComfyUI 生成镜头，FFmpeg 完成画幅/转场/字幕/音轨，Remotion 负责动效图形，输出 MP4 + 工程 ZIP + QA 报告 + manifest。
- **AI 视频审批门禁**：`POST /api/v1/video-products` 的 `prompt_to_video` 直通 Wan 路径已 fail-closed（HTTP 409 `video.commander_admission_required`）；AI 视频必须经持久化 Commander 审批与 Video Admission 后由 `VideoTaskWorker` 执行，纯本地素材 + FFmpeg 路径保留。
- GPU 资源租约：Wan 生成与 llama.cpp 模型服务共享 AMD GPU 时，通过 SQLite WAL 独占租约、心跳续租、TTL 回收、实测显存 ≥70% 空闲才确认释放；未知状态 fail-closed，不猜测显存。
- 相关文档：[`docs/MUSE_HIGH_VALUE_VIDEO_FACTORY.md`](docs/MUSE_HIGH_VALUE_VIDEO_FACTORY.md)、[`docs/MUSE_VIDEO_NARRATION.md`](docs/MUSE_VIDEO_NARRATION.md)

### 5. 桌面、Web Portal 与平台
- **桌面壳**：根目录 `src-tauri/` 为唯一正式发行桌面壳（Tauri 2 + Rust + 内置 sidecar 引擎，无需目标机预装 Python，NSIS 安装器与严格 `ipc:` CSP）；`desktop/src-tauri/` 保留作开发/历史参考壳（详见 [`docs/design/TAURI_SHELLS_COMPARISON.md`](docs/design/TAURI_SHELLS_COMPARISON.md)）。
- **本地控制台**：loopback-only 浏览器宿主与 Status API v1（Bearer 认证），只读展示 Agent、DAG、任务、审查、知识与真实事件时间线；无连接时明确显示空态/错误。
- **Web Portal 产品库（B387）**：灵感/Commander TaskQueue/演化 Worker/Initiative → 离线产品原型，Portal 只展示 `offline_product`，对 Initiative ID、版本 ID、预览/下载路径做严格校验与 HTML 转义；固定 allowlist 只读代理、服务端 Bearer、禁用代理与重定向、仅 HTML/ZIP MIME、20 MiB 上限、严格 CSP + sandbox，缺失策略即 fail-closed。产品创建成功后轮询 Commander 账本自动刷新。
- **反馈闭环（B388–B390）**：离线产品导出的 JSON 由本地 CLI 显式导入，严格 schema、1 MiB 上限、拒绝重复键、校验产物哈希、幂等内容摘要；创作者观察作为**未验证** `experiment` 节点写入 Research Wiki，并以 `tested_by` 回链到源灵感 claim——记录测试关系，不等于支持/反驳/升级主张。
- **跨平台**：Linux x86_64 原生工作副本 + Debian 包（`artifacts/linux/Muse_0.1.0_amd64.deb`，SHA-256 `cd2b20ce…`，见 B384）；Android 仅只读 preflight，iOS/macOS 未构建。

### 6. 安全、审计与自我进化
- 本地处理私人记忆；未经明确同意不上云；不接付费 API/fallback，额度未知即 fail-closed。
- 改进闭环：研究提案 → 来源/授权审查 → 能力缺口 → Ticket → 专家执行 → 测试 → 独立 Reviewer → 人工批准/整合 → 经验回写；提案者不得自批。
- 失败诊断只持久化受限 `exception_type`（ASCII 标识符、≤80 字符），**不记录异常 message、traceback、payload、路径或 token**（B390）。
- 插件执行默认关闭；当前登记/签名只是准入审计，`execution_enabled=false`。真实执行需补齐 WASM 隔离、能力代理、资源配额、Commander 一次性授权、审计撤销与 kill switch（[`docs/PLUGIN_SANDBOX_EXECUTION_AUDIT_B387.md`](docs/PLUGIN_SANDBOX_EXECUTION_AUDIT_B387.md)）。
- 高风险、不可逆、对外发送、付款、删除或私人资料外传必须明确批准；系统需有停止/暂停、资源上限、审计、恢复与回滚。

---

## 六、宣传影片与视频素材

Muse 的视频创作能力不止于"能生成"，而是有可追溯到工程、QA 报告与哈希的真实样片。以下均为项目内的**真实产出记录**，状态按证据分层：

| 作品 | 规格 | 状态与证据 |
|---|---|---|
| **《火种不灭：致未知的征服者》** | 45.0s · 1080×1920 · 24 fps · 粤语旁白 + 繁体字幕 | Muse 原创竖屏短片工程。画面为**原创程序化动画（非 Wan 生成）**；粤语旁白 `zh-HK-HiuMaanNeural`、配乐/拟音原创合成、无商用采样。QA 全项 PASS：全片解码、-14.35 LUFS、0 黑帧段、7 条字幕；MP4 21.99 MiB，SHA-256 `f3850405…`。工程/导演方案/风格规则/QA 报告见 [`ember-fire/`](ember-fire/README.md) |
| **PROMETHEUS 品牌宣传片** | 15–30s teaser + 66s 横/竖版 | 由真实生成镜头与真实界面录屏构成：66s 完整片使用 **15 个已验证 Wan 缓存镜头 + 3 秒真实 Dashboard 产品库录屏**；交付包 ZIP CRC 通过，Dashboard 预览/下载六条路由 HTTP 200 且哈希一致。**状态仍为 testing、尚无 TTS 旁白**（本机缺中文 Piper 模型）。见 [`docs/PROJECT_PROMETHEUS.md`](docs/PROJECT_PROMETHEUS.md) |
| **Wan 2.1 × 粤语旁白演示** | 5.125s · 832×480 · 16 fps | 两个真实 Wan 2.1 GPU 镜头 + 本地粤语旁白 + 烧录字幕 + AAC/H.264；SHA-256 `9db315b3…`，测试包 ZIP CRC ok。**`production_acceptance=false`**，非正式短片。见 [`docs/PROGRESS_B169_NARRATED_DEMO.md`](docs/PROGRESS_B169_NARRATED_DEMO.md) |
| **商业视频试产** | 24.5s · 9:16 · 1080×1920 · 24 fps · 粤语字幕 | 《AI 讲得咁肯定，就一定啱？｜三步查证法》技术 QA 与 ZIP 完整性通过。**复用此前生成的 Wan 2.1 镜头，本轮未重新推理；无旁白、仍处 testing、未发布、无收入数据**。见 [`docs/COMMERCIAL_VIDEO_PILOT_20261114.md`](docs/COMMERCIAL_VIDEO_PILOT_20261114.md) |

> 用途边界：以上样片证明的是**真实的本地视频合成、旁白封装与交付路径**，不是自动商业发布。宣传片中涉及"未来愿景/规划中"的镜头必须以独立视觉语言与明确文字标识，不得冒充已实现功能。`*.mp4`、`*.wav`、`*.zip` 等大文件按仓库规范不纳入版本控制，仅保留源码、导演方案、风格规则、海报、联系表、字幕与 QA 报告。

生成/组装脚本见 [`scripts/muse-prometheus-film.py`](scripts/muse-prometheus-film.py)、[`scripts/muse-prometheus-teaser.py`](scripts/muse-prometheus-teaser.py)，以及本地视频流水线 [`pipeline/`](pipeline/)（已弃用的早期占位流水线，保留作历史）。

---

## 七、环境要求与快速开始

**环境**：Python 3.11+（核心仅用标准库；部分研究/语音/测试依赖按模块可选）；Node.js（Web Portal / UI）；Rust + Tauri（桌面壳）。无需安装全局依赖即可运行核心 CLI。

```powershell
# 核心自检
$env:PYTHONPATH = 'src'
py -3.11 -m unittest discover -s tests -v
py -3.11 -m muse.main --check

# 本地模型与记忆
py -3.11 -m muse.chat_cli "你好，Muse" --thread main
py -3.11 -m muse.memory_cli add "偏好简洁回复" --project profile --source confirmed --kind preference --track user

# 灵感 → 研究 → 自主规划
py -3.11 -m muse.inspiration "为 Muse 设计下一阶段突破方向" --project muse
py -3.11 -m muse.research "Muse autonomous agent frameworks"
py -3.11 -m muse.autonomy --loop --interval-seconds 1800
py -3.11 -m muse.autonomy --list

# 任务队列与 Worker（等待人工批准）
py -3.11 -m muse.worker --db data/tasks/muse.sqlite3
py -3.11 -m muse.task_cli --db data/tasks/muse.sqlite3 approve TASK_ID --by local-user
py -3.11 -m muse.worker --auto-workers --max-workers 32   # 硬上限，默认单并发

# Commander DAG（需显式批准与已配置 Provider）
py -3.11 -m muse.unified_runtime commander-once --task-id TICKET_ID --approve --max-workers 4

# 研究 Wiki 只读审计 / 产品反馈导入
py -3.11 -m muse.research_wiki_audit
py -3.11 -m muse.research_wiki_audit --limit 3
py -3.11 scripts/import_product_feedback.py --workspace . --file .\muse-inspiration-lab-<initiative-id>.json

# 本机状态 API 与桌面
py -3.11 -m muse.status_api --task-db data/tasks/muse.sqlite3 --progress-db data/progress/muse.sqlite3 --port 0
scripts\Muse-Desktop.ps1
```

**一键冒烟测试（推荐先跑）**：不联网、不需要模型/GPU，在临时目录中验证 编译 → 全模块导入 → 配置检查 → 任务入队/审批/执行 → 灵感生成离线产品包 → 研究状态机 → Status API，结果写入 `reports\qw_smoke\latest.log` 与 `latest.json`。
```powershell
cd "<MUSE_ROOT>"
py -3.11 scripts\muse_smoke.py          # 冒烟 + 重点回归测试
py -3.11 scripts\muse_smoke.py --full   # 冒烟 + 全量 unittest
py -3.11 scripts\run_all_checks.py      # 五步聚合检查（py_compile + Rust + pytest + Vite + muse_e2e）
& "<MUSE_ROOT>\run_smoke.bat"           # 一键：自动解析可用 Python + UTF-8 + 21 阶段分层体检
```

**全量诊断（推荐）**：一次运行原冒烟测试 + 6 层全量诊断（静态编译/未定义名、全模块与测试导入、配置与持久化、子系统单元、离线 Mock LLM 全脑闭环、API 全路由），汇总到 `reports\qw_smoke\latest.log`、`latest.json`、`diag_matrix.json`：
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "<MUSE_ROOT>\scripts\run_full_diag.ps1"
```

**意识主循环 `muse-mind`**（感知 → 内在状态 → 记忆检索 → 反思 → 规划 → 审批门 → 执行 → 核验 → 经验固化；无模型时走确定性路径，可选本地模型 `--llm-url http://127.0.0.1:1234/v1`）：
```powershell
$env:PYTHONPATH = "<MUSE_ROOT>\src"; cd "<MUSE_ROOT>"
py -3.11 -m muse.consciousness_loop perceive "请帮我规划一个离线复盘工具"   # 低风险步骤按策略自动执行，开发/运维/高危步骤等待人工审批
py -3.11 -m muse.consciousness_loop status                                 # 内在状态、最近循环、待审批步骤
py -3.11 -m muse.consciousness_loop approve <TASK_ID> --by 你的名字          # 人工批准；reject 会级联取消下游步骤
py -3.11 -m muse.consciousness_loop run --interval 60                      # 前台自治心跳（Ctrl+C 停止）
```
状态保存在 `data\mind\`（state.json 原子写 + .bak 自动回退、journal.sqlite3），只读接口 `GET /api/v1/mind/state`。执行器只写带 SHA-256 的工作包，不运行命令、不联网、不安装、不发送。

**依赖与配置**：核心只需 Python 3.11 标准库（`requirements.txt` 仅含 Windows 时区数据 `tzdata`）；语音、玄学引擎、图像、本地 LLM 等可选能力见 `requirements-optional.txt` 或 `pip install -e ".[speech]"` 等分组。复制 `config\muse.example.toml` 为 `config\muse.toml` 进行本机配置；可选环境变量（本地服务地址、工具路径、Portal 密码、云端 Key）见 `.env.example`，Muse 只从进程环境变量读取，不自动加载 .env，真实密钥切勿入库。

**常见问题**
- `No module named muse`：先执行 `$env:PYTHONPATH = 'src'`，或在项目根目录运行 `pip install -e .`。
- 中文路径/输出乱码：使用 PowerShell 7 或先执行 `$env:PYTHONUTF8 = '1'`；冒烟脚本日志始终为 UTF-8。
- 某模块提示 needs optional package：属可选能力，按 `requirements-optional.txt` 安装对应分组即可，核心流程不受影响。
- 路径含空格：所有命令中的 `<MUSE_ROOT>` 必须加双引号。
- `.venv\Scripts\python.exe` 报 `No pyvenv.cfg file`：虚拟环境启动器损坏（Muse-Start、计划任务都会受影响）。先诊断 `powershell -NoProfile -ExecutionPolicy Bypass -File "<MUSE_ROOT>\scripts\Repair-MuseVenv.ps1"`，确认后加 `-Apply` 离线修复（备份原启动器，保留已装包）。`run_full_diag.ps1` / `run_smoke.bat` 会自动回退到可用解释器继续诊断。

**日常 Windows 使用（无需 ChatGPT）**：运行 `scripts\Install-Muse-Shortcut.ps1` 安装快捷方式，双击打开本机 App 窗口；停止用 `scripts\Muse-Stop.ps1`。主电脑访问 `http://127.0.0.1:8766/`；其他设备同 Wi-Fi 连接需首次配对码（每次重启轮换，授权 12 小时）。共享服务只绑私有网络地址，**不要在公共 Wi-Fi 或端口转发环境使用**，HTTP 局域网流量未加密。

**一键视频合成（已有素材）**：
```powershell
scripts\muse-video.cmd make "D:\Media\素材" "D:\Media\成片.mp4" --audio "D:\Media\bgm.mp3" --audio-mode music --size 1920x1080
scripts\muse-video.cmd engines   # 只读探测 ComfyUI / Velorn MCP，不启动服务
```
支持图片/视频混合、循环 BGM 或旁白补静音、AMF/软件编码、FFprobe 校验；不覆盖已有输出，不修改源素材。

**宣传短片一键重建（《火种不灭》）**：
```powershell
cd "<MUSE_ROOT>\ember-fire"
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

---

## 八、验证证据与复现口径

- **当前 Windows 全量聚合基线（2026-12-05，`scripts/run_all_checks.py`）**：5/5 阶段已运行验证通过——`scripts/` 语法检查 119 文件 0 错误、`crates/muse-skill-core` `cargo fmt --check` + `clippy -D warnings` + `cargo test` 通过、`pytest`（项目外 `D:\venvs\muse_dev`）**3,356+ passed / 0 failed / 1 skipped / 0 warnings**、`ui-prototype` Vite 生产构建 178 modules 通过、`scripts/muse_e2e.py` 子进程 E1+E2 全通过。
- **历史 Linux 全量基线（B385，隔离 Linux 副本）**：Python 2,475 passed / 0 failures / 0 errors / 59 skipped，`compileall` 通过；Node 类型检查 + 66/66 tests + Vite 构建通过；Rust fmt/test/clippy/check 通过，Debian 包 6,432,880 bytes，SHA-256 `cd2b20cea19411798993191e9b4281e0d15b42c6d35b53e9250ce384b7ef6be1`，包内 Status API smoke test（loopback / Bearer / health）通过。
- **B390 专项**：Worker 40/40（canonical Windows 副本）、失败分类 149/149、自主运行 + Research + Status API + Portal 168/168、Portal 19/19、产品反馈 import 6/6、跨管线 38/38；Python `py_compile` 与 `node --check` 通过。
- **宣传/视频样片**：《火种不灭》QA 全项 PASS（见 [`ember-fire/QA_REPORT.md`](ember-fire/QA_REPORT.md)）；PROMETHEUS 66s 片与 B169 演示均有 ZIP CRC 与 Dashboard 路由校验记录。
- **事实核验底稿**：[`docs/MUSE_PRODUCT_EVIDENCE_MAP_2026-11-17.md`](docs/MUSE_PRODUCT_EVIDENCE_MAP_2026-11-17.md) 记录两批目标测试（8 文件 140 项 + 7 文件扩展）与 Research Wiki 只读快照；运行环境为项目 `.venv` Python 3.11.9，标准库 `unittest`；**环境无 pytest，不宣称 pytest 验证通过**。
- **口径纪律**：代码存在 ≠ 端到端验收；测试存在 ≠ 本轮已执行；测试夹具/合成测试音 ≠ 真实作品或真实旁白。统计均标注范围与日期，不跨基线混算。

---

## 九、目录导览

| 路径 | 用途 |
|---|---|
| `src/muse/` | 核心运行时：Commander、任务队列、记忆、研究、审查、视频、状态 API 等 |
| `tests/` | pytest / unittest 全量回归（当前实测 3,356+ passed） |
| `scripts/` | 启动/停止、桌面构建、GitHub 同步、视频、宣传片生成、反馈导入、Linux/Android 预检等 |
| `docs/` | 产品宪章、架构、路线图、品牌与宣传资料、逐批进度与事实核验底稿；从 [`docs/PROGRESS.md`](docs/PROGRESS.md) 起步 |
| `ember-fire/` | 原创竖屏宣传短片《火种不灭》工程（导演方案、风格规则、QA 报告、海报、字幕、源码） |
| `web-portal/` | 本机浏览器控制台（状态、灵感、原型库、反馈） |
| `src-tauri/` | Tauri 2 + Rust **正式发行桌面壳**（内置 sidecar 引擎与 NSIS 安装器） |
| `desktop/src-tauri/` | 开发/历史参考桌面壳（保留不删，发行统一以根目录 `src-tauri/` 为准） |
| `ui-prototype/` | 真实 API 驱动的只读桌面 UI 原型 |
| `config/` | 非敏感配置样例（真实密钥/配置不入库） |
| `deploy/`、`tools/`、`pipeline/` | 部署、本地工具与历史视频流水线脚本 |

运行态目录 `data/`、`artifacts/`、`models/`、`vault/`、`.venv/`、`node_modules/`、`target/` 及大体积媒体（`*.mp4`/`*.wav`/`*.zip`）**不纳入版本控制**。

---

## 十、原则与边界

1. 主动触达必须由明确配置的定时/事件触发器完成，不假设模型会在后台自行思考。
2. 记忆可查看、可导出、可修订；敏感资料默认不收集，私人资料默认本地保存。
3. 电脑操作按最小权限执行；删除、覆盖、付款、发送消息、部署、外部发布须独立授权。
4. 每项自动化都要有日志、结果状态和失败说明；不把模型推测写成用户事实。
5. 玄学内容只作灵感与假设；证据用于校准结论与落地风险，不作为灵感的准入门槛。
6. 未来愿景必须与当前已实现功能明确分开，不把概念演示包装成已上线能力。
7. 宣传素材只用有来源/授权记录的内容；未完成的粤语旁白、自动发布、收益闭环、无人值守运行不宣传为已全面可用。

详细运行手册见 [`docs/WEBCODEX_INTERFACE.md`](docs/WEBCODEX_INTERFACE.md)，Git 工作流见 [`docs/GIT_WORKFLOW.md`](docs/GIT_WORKFLOW.md)，功能逐项交付规范见 [`docs/MUSE_FEATURE_DELIVERY_DOCTRINE.md`](docs/MUSE_FEATURE_DELIVERY_DOCTRINE.md)。

## 十一、DemoLab Agent Skills（研究与前端设计）

Muse 集成了 Google Gemini DemoLab 的两份项目级 Agent Skills：

- deep-research：用于复杂、多角度研究；要求优先核实一手来源、拆分研究问题、控制检索预算并给出引用与未解决事项。
- gemini-frontend-design：用于前端界面设计/改造；强调内容优先的布局、可读性、明确的动效属性、移动端和 reduced-motion 验证。

技能文件位于：

- .agents/skills/deep-research/SKILL.md
- .agents/skills/gemini-frontend-design/SKILL.md

### 安装或更新

在 Muse 仓库根目录执行：

~~~powershell
npx skills add google-gemini/demolab --list
npx skills add google-gemini/demolab --skill deep-research
npx skills add google-gemini/demolab --skill gemini-frontend-design
~~~

首次使用时，Skills CLI 可能需要下载 skills npm CLI。选择 Project scope 可安装到当前项目的 .agents/skills/；请在阅读风险摘要后再确认安装。两份技能声明 Apache-2.0。每次更新上游后应审阅技能正文及版本变更，不应无审查地让第三方 Skill 指引取得执行权限。

Skills CLI 会在仓库根目录维护 skills-lock.json，用于固定上游提交和技能内容哈希。应将该锁文件与 .agents/skills/ 一并纳入版本管理，并在更新后复核差异。

### 如何调用

在支持 Agent Skills 的编码 Agent 中打开 Muse 项目，让它根据任务目标使用技能；例如：

- 研究请求：“使用 deep-research 技能，围绕……分轨研究，优先核验一手资料，输出引用和未解决项。”
- 界面请求：“使用 gemini-frontend-design 技能，按 Muse 既有曜石、铜金与玉色体系改造……并检查桌面与移动端。”

在 WebCodex 项目运行时，可按精确名称调用项目 Skill 发现接口 load_skill，参数为当前项目 ID 和 name: "deep-research" 或 name: "gemini-frontend-design"。让当前 Agent 先加载对应技能定义，再按其中的工作流程完成任务。技能加载是只读指导载入，并不自动启动 research 子 Agent，也不增加工具权限；研究执行仍受当前可用工具、项目权限与 Muse Commander 约束。

### 与 Muse 内部能力的分工

.agents/skills/ 是 AgentSkills 目录，不等于 plugins/。Muse 插件系统保持声明式和审批门禁，不直接执行第三方插件源码；Muse skillify 负责将成功运行沉淀为候选技能并经测试/人工批准。当前 Dashboard 的 Runner 技能目录仍为只读展示，不代表应用内置了任意 Skill 执行器。

完整来源分析、平台目录核对、源码对接点与限制见 [RESEARCH.md](RESEARCH.md)；本轮决策和备份记录见 [NOTES.md](NOTES.md)。

## B400：本地 TTS 超融合（2026-11-29）

Muse 现有旁白链路支持显式选择 IndexTTS-2 MLX（engine=index_mlx）或 SoulX-Podcast（engine=soulx_podcast），配置随已批准的 creator brief 进入 VideoProductBuilder，并绑定到生成输入 fingerprint。产品库展示旁白引擎、模型 revision、license、non-commercial 状态与音频 SHA，但不会向 UI 暴露参考音频本地路径。未知引擎、平台不支持、依赖/许可证/参考音频来源缺失时均 fail-closed，不回退到 Canto 或云端 API。

- IndexTTS-2 MLX：仅 Apple Silicon/macOS；模型权重按 index-model-license 非商业处理。没有书面授权记录时发布门禁拒绝。当前 Windows/AMD 只验证 unsupported 路径，真实合成未执行。
- SoulX-Podcast：固定版本依赖 Linux + CUDA；保留 Apache-2.0 LICENSE。当前 Windows/AMD 不执行真实合成。
- 每次参考声音输入必须记录路径、SHA-256、来源说明与调用者声明的授权状态。Muse 核验文件 hash 与记录，不判断授权真实性。
- 配置与平台部署步骤：IndexTTS [tts-engines/IndexTTS-2/DEPLOYMENT.md](tts-engines/IndexTTS-2/DEPLOYMENT.md)；SoulX [tts-engines/SoulX-Podcast/DEPLOYMENT.md](tts-engines/SoulX-Podcast/DEPLOYMENT.md)。Mac/Linux 手动验收脚本和限制见 [docs/MUSE_VIDEO_NARRATION.md](docs/MUSE_VIDEO_NARRATION.md)、[docs/PROGRESS_B400_TTS_HYPERFUSION.md](docs/PROGRESS_B400_TTS_HYPERFUSION.md)。固定上游 revision、模型文件 size/LFS SHA256、四栏侦察和能力映射见 reports/patches/B400_*。
- 状态：代码已实现、Windows 单测与静态诊断通过；Apple Silicon / Linux CUDA 真实 TTS 合成仍未执行，不得标记为已验证。