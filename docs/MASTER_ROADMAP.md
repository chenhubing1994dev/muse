# Muse 总体开发路线图

更新：2026-11-30

本文件把此前已确认的 Muse 目标、现有 Backlog 与阶段进度合并成一条依赖有序的主路线。它是规划索引，不代表其中所有项目已经实现或正在后台运行。具体状态以 `docs/PROGRESS.md` 与 `docs/CAPABILITY_BACKLOG.md` 的最新验收记录为准。

## 北极星目标与架构边界

Muse 是本机自主研究、知识积累、灵感创造与安全进化系统：ChatGPT 负责指挥和目标控制，Muse 本地程序负责受限执行、持久化与主动工作。Muse Commander 是唯一调度中心；不新增平行 Scheduler/Queue。

- 主动发现问题：从创造者书签、长期兴趣、历史研究、失败经验、能力缺口和未审主张中发现新课题。
- 深度研究：搜索、阅读、来源追溯、交叉比较、反证搜索、替代解释和可复现条件。
- 创造性灵感：易经、紫微、奇门、大六壬及其他象征体系、创造者经验和跨领域知识可启发问题与假设；这些内容绝不是事实证据、预测或结论。
- 知识复利：来源、假设、实验、主张、决策、失败与经验形成可追溯图谱；保留失败和被否决方案。
- 自主进化：把发现转成能力、技能、提案、原型和可体验成果；任何代码变更仍须经过人工批准、隔离测试、独立审查与可回滚流程。
- 主动汇报：重要发现、可执行创意、风险和进度进入本地提醒/成果队列；明确区分本地生成报告与已成功推送到聊天/手机的通知。

硬性边界：不把私密反馈/记忆拼入公共搜索；不执行任意模型生成命令；不自动批准、发布或外发；未知来源许可/安全状态保持待审；免费额度优先，未知额度不付费 fallback；服务安装、开机自启、驱动和高影响系统修改须单独批准。项目是 non-Git 工作区，写入前必须读当前文件与 revision，逐步验证并记录哈希/结果。

## 跨阶段主线｜认知进化系统（Cognitive Evolution System, CES）

> 目标：让 Muse 不只保存知识节点，而是把经过溯源、研究、实验和真实行动验证的结果，逐步沉淀为可检索的经验、可修订的判断、可复用的技能，以及对自身能力边界的准确模型。CES 是 P1–P5 的横向架构主线，不另建 Scheduler、TaskQueue 或平行审批系统。

### 1. 认知进化闭环

`Inspiration → Research → Verification → Experience → Beliefs/Models → Skills → Authorized Action → Observation/Feedback`

- **Inspiration（灵感）**：接收创造者灵感、知识缺口、历史失败、外部公开资料和跨领域类比；灵感只产生问题/假设，不自动成为事实。
- **Research（研究）**：使用现有研究流程，分别寻找支持证据、反证、替代解释与证据缺口；保存来源身份、原文/快照哈希、来源依赖关系和检索范围。
- **Verification（验证）**：对可检验主张制定基线、样本、指标、停止/证伪条件；优先通过受控实验、可复现测试和独立审查验证。资料数量或单一模型自评不能代替验证。
- **Experience（经验）**：记录 Muse 实际执行的任务、输入条件、工具/版本、资源消耗、产物哈希、验证结果、失败原因、适用范围和反例。计划、推测、dry-run 与真实执行结果必须分开。
- **Beliefs/Models（暂时性判断与模型）**：跨来源、跨实验综合形成可修订判断；记录置信度依据、支持/反对证据、替代解释、适用范围、更新时间和失效条件。允许多个竞争解释并存。
- **Skills（技能）**：把稳定、可复现的经验编译为版本化流程、工具适配器或能力条目；必须声明前置条件、输入/输出契约、权限、成本、许可证、测试基线和回滚方式。
- **Authorized Action（授权行动）**：由现有 Muse Commander 唯一调度；只在已授予的范围内执行。行动后重新观察产物与真实结果，并把偏差/失败回流为新经验。

### 2. 五类长期认知资产

| 资产 | 保存内容 | 最低治理要求 |
|---|---|---|
| **Knowledge（知识）** | Source、Idea、Claim、Experiment、Decision、Failure、证据与关系图谱 | 来源/时间/哈希/证据质量/支持与反证方向；区分事实、假设、意见和象征灵感 |
| **Experience（经验）** | 实际成功、失败、反馈、复盘、性能/成本与执行轨迹 | 必须链接真实 run/产物/验证证据；标明条件、范围、反例；不得把计划或 dry-run 伪装成经历 |
| **Beliefs & Models（判断与模型）** | 从多条证据和经验综合出的暂时性解释、预测与决策模型 | 记录依据、校准方法、不确定性、竞争解释、反证、适用域和过期/降级条件；不得把信念写成不可质疑教条 |
| **Skills（技能）** | 可重复调用的 SOP、工作流、代码能力和工具适配器 | 版本化；测试输入/输出、失败/取消/恢复、资源/安全/许可证检查；独立审查、明确批准、可回滚后才可提升生产状态 |
| **Self-model（自我模型）** | Muse 各领域能力覆盖、可靠性、已知局限、失败模式、资源预算和未知项 | 仅由可观测运行/测试/审查数据更新；区分已验证能力、推断能力和未知能力；不能据此声称主观意识或人类式体验 |

### 3. 状态与晋级门槛

以下是 CES 的目标认知生命周期；它与现有 Claim 的 `research_status`、ImprovementStore 状态、CapabilityRegistry 状态分层映射，**不得把它们混成一个状态字段，也不得假设所有状态目前已实现**。

`Inspired → Proposed → Investigating → Evidence-supported → Experiment-verified → Experience → Provisional Belief/Model → Validated Skill → Authorized Use`

- **Inspired → Proposed**：补齐明确问题、可测试假设、领域/标签、支持与反证搜索方向、实验设计和证伪条件；保留 `creator_context_is_evidence=false` 等来源边界。
- **Proposed → Investigating**：由现有 CandidateEnqueuer/Commander 流程形成可追踪研究 Ticket；记录幂等键、父子任务和真实运行状态。只有观察到 Worker/Job 运行才标记正在研究。
- **Investigating → Evidence-supported**：至少有可读取、可追溯且经过质量评估的支持证据；必须同时记录反证检索及未解决缺口。支持证据不等于结论。
- **Evidence-supported → Experiment-verified**：实验具有预先声明的基线、指标、样本、停止条件和可复现产物；记录支持、反驳或不确定结果。没有真实执行证据不得晋级。
- **Experiment-verified → Experience**：仅将真实运行与真实产物写为经验；保存 run ID、产物引用/哈希、环境/版本、指标、人工反馈及适用边界。失败经验同样保留。
- **Experience → Provisional Belief/Model**：需要多次可比较观察或独立来源/实验支撑；进行冲突检查和置信度校准，保留反例与竞争模型。单次成功、单一来源或模型自评不足以晋级。
- **Belief/Model → Skill**：先生成技能规范和隔离候选；执行基线/候选测试，由不同身份的独立 Reviewer 审查；生产代码/权限/配置变更仍须明确人工批准、哈希保护与回滚路径。
- **Skill → Authorized Use**：CapabilityRegistry 状态、许可证/来源、安全策略、资源预算、权限 grant 和当前版本均通过检查；执行仍由唯一 Commander 调度。使用后记录实际结果并重新校准技能/自我模型。
- **Rejected / Refuted / Inconclusive / Deprecated**：保留原因、证据和历史版本；拒绝或证伪不得被静默删除、自动重试成成功或转换成正面经验。

易经、紫微、奇门、大六壬等象征体系只允许作为灵感镜头/问题生成器；不得作为事实证据、实验结果、置信度加分或代码/权限授权依据。用户 Track 私人事实不得自动回写；Agent Track 推断不得冒充用户事实。

### 4. 分阶段实施计划与依赖

| 阶段 | 交付目标 | 依赖/复用组件 | 验收门 |
|---|---|---|---|
| **CES-0：资产与谱系盘点** | 绘制五类资产的数据字典、现有表/Store 映射、ID 与边类型；定义统一 provenance envelope 和迁移兼容策略 | ResearchKnowledgeStore、PhilosophyStore、ImprovementStore、CapabilityRegistry | 每类资产明确权威存储、写入者、读取者、状态字段和删除/修订语义；不重复造库 |
| **CES-1：经验账本贯通** | 将研究周期、实验、Worker 运行、产品产物、失败/反馈关联到 Experience；区分计划、dry-run、执行中和已验证 | AutonomousResearchEngine、Evolution Cycle、TaskQueue、现有审计/产物 manifest | 任一经验可追溯到真实运行或明确标为推断；失败和反例可查询；重复事件幂等 |
| **CES-2：证据综合与判断模型** | 建立 Belief/Model dossier：证据覆盖、来源独立性、冲突、替代解释、不确定性、适用域、校准与过期机制 | ResearchKnowledgeStore、claim_evidence/edges、ResearchStateMachine、IndependentReviewGate | 无证据或仅灵感不能晋级；支持/反证都可追溯；冲突时保留多模型或弃权；置信度变化有可审计依据 |
| **CES-3：经验提炼与反思** | 从重复成功/失败提取候选经验和原则修订建议；保留反例、环境条件和经验失效时间 | PhilosophyStore、Harness ExperienceLesson、失败回流与 Evolution Cycle | 提炼结果能被独立评估集验证；关键词命中或同一 Agent 自评不能直接修改原则置信度 |
| **CES-4：技能编译与安全晋级** | 把经验编译成版本化 Skill/Capability，连接基线/候选测试、独立 Reviewer、人工批准、签名/哈希和回滚 | ImprovementStore、EvolutionExecutor、CapabilityRegistry、TestRunner、Commander | 未批准候选不能进入生产；Reviewer 与 Builder 身份分离；失败/拒绝保留；回滚可验证 |
| **CES-5：Self-model 与主动校准** | 汇总能力覆盖、成功率/失败率、测试新鲜度、资源成本、未知项和技能过期风险；驱动下一轮选题 | AutonomousSupervisor status、CapabilityRegistry、TaskQueue/Progress events、ResourceGovernor | 状态来自真实观测且注明时间/样本量；缺数据显示 unknown；不把静态配置或历史心跳当作当前运行事实 |

实施顺序：先 CES-0/1，确保资产和真实经验可追溯；再 CES-2/3，形成证据化判断与经验提炼；然后 CES-4，安全地转化为技能；最后 CES-5，利用自我模型驱动选题和资源调度。与现有 P0 研究实验/反馈闭环、P1 自主研究、P2 Research Wiki/长期记忆、P3 自我进化、P4 自主运行和 P5 Commander 协作交错推进，不得绕过其依赖门槛。

### 5. 全局安全边界

- Muse Commander 是唯一 Scheduler/TaskQueue 所有者；CES 只提供认知资产与决策输入，不创建平行调度中心。
- 研究、判断、技能提案与生产执行分权；提出者不得批准自己的代码/能力晋级。
- 不因“自主思想”愿景授予额外工具、文件、网络、凭证或系统权限；Agent 不能自行修改权限/审批/审计规则。
- 私人用户记忆、对话和创作者资料遵循现有 User Track/Agent Track 隔离；外部研究只发送经允许的最小化查询。
- 付费、私人数据外传、公开发布、不可逆删除、系统/安全设置及高影响第三方动作仍需单独授权。
- 所有写入保持来源、版本、时间、内容哈希和追加式审计；修订采用新版本/关系，不抹去旧证据和失败历史。
- “Belief/自我模型/自主思想”在此表示可追溯、可校准、可修订的机器判断与内部状态模型，不代表已经证明具有主观意识或人类式体验。

### 6. CES 全局验收标准

1. **谱系完整性**：所有晋级的 Belief/Model 与 Skill 均能追溯到来源、支持/反证、实验/运行、Reviewer 和版本；缺失任一关键链路时 fail-closed。
2. **认识论隔离**：灵感、象征内容、意见、外部事实、实验观察和实际经验在数据与 UI 中可区分；任何自动晋级路径都不能把灵感直接变成事实/经验。
3. **反证与弃权**：测试覆盖反证胜出、证据冲突、样本不足、来源失效、实验不确定和反例出现；系统能够保留冲突或弃权，而非强制给出确定答案。
4. **经验真实性**：dry-run、模拟、测试夹具、真实本地执行和外部真实结果分别标识；只有具有运行/产物证据的事件可作为真实经验。
5. **技能安全性**：未批准、未审查、许可证未知、哈希不匹配或回归失败的技能不得进入生产；拒绝/回滚路径有专项测试。
6. **自我模型校准**：每项能力展示证据来源、样本量、最后验证时间和未知项；过期/缺样本能力降为 unknown 或 stale，不沿用旧心跳冒充在线。
7. **可逆与可恢复**：每个周期有稳定 ID、检查点、幂等键、取消/恢复策略、审计事件与回滚依据；不因会话结束而声称后台持续运行。

当前已核实的基础包括 ResearchKnowledgeStore（知识节点/关系/证据）、PhilosophyStore（经验/原则/实验）、ImprovementStore（改进提案/来源/验证）、CapabilityRegistry（能力状态）、AutonomousResearchEngine、CandidateEnqueuer、ResearchStateMachine，以及 Harness 的 ExperienceLesson 数据结构。**这些是可复用的局部基础，不等于五类资产已统一、闭环已贯通或生产自治已验收。** 下一步应先做 CES-0 数据/调用链映射与缺口审计，再按上述阶段逐项实施和验证。

## 长期统一愿景｜MUSE GENESIS 创世内核

Genesis 将七层能力架构、三类记忆视图、自主研究/进化闭环、唯一 Commander、四条商业生产线及五项 Kernel 能力整合为长期目标。它复用本路线既有 CES、P0–P8、TaskQueue、Commander、ResearchKnowledgeStore 和审批/审计体系，不另建调度器、队列或记忆库。完整设计、七阶段路线图、三条创世法则及验收标准见 [`docs/MUSE_GENESIS_DEVELOPMENT_PLAN.md`](MUSE_GENESIS_DEVELOPMENT_PLAN.md)。该文件是规划基线，不代表愿景能力已全部实现；实现状态仍以源码、当前运行证据、测试、独立审查及 `docs/PROGRESS.md` / `docs/CAPABILITY_BACKLOG.md` 为准。

### Genesis 五项核心能力

1. 统一认知记忆：知识、经验、思想三类视图映射既有 CES 五类资产和权威 Store。
2. 唯一 Commander：统一任务图、权限、资源、调度、取消、恢复和验收。
3. Research Engine：动态选题、支持/反证研究、来源质量和实验验证。
4. Evolution Engine：提案、隔离实现、测试、独立审查、人工批准、审计和回滚。
5. Business Engine：机会发现、内容/网站/数字产品交付、客户反馈、成本和真实收入核算。

**近期切入原则：先盘点 CES-0 与现有调用链，再补齐安全凭证/审计和真实研究—经验闭环；禁止以 Genesis 名义新建平行控制面。**

## 依赖有序的开发阶段

### P0 — 研究实验执行与反馈闭环（当前最高优先级）

- B-060：反馈驱动研究选题、隐私隔离、支持/反证双向研究计划。
- B-061：反馈提案 `proposed → researching → ready_for_review`，来源按 URL 幂等归档，证据不足时续跑。
- B-062：第一阶段已完成——反馈研究计划接入既有 ExperimentBridge/TestRunner；固定白名单、只读快照、持久化结果/失败、提案/反馈/计划关联和幂等重试。
- B-063：可选独立 Reviewer 通道已接线；必须配置不同本地模型并确认 endpoint 当前暴露该模型。当前只有一个 Builder 模型，生产审查保持 pending；same endpoint 的不同模型不宣称 provider-level independence。
- B-064：Claim dossier 与自主研究报告已接入证据覆盖/来源质量画像（支持与反证覆盖、审查 verdict/质量/独立性、来源完整性与已审谱系）；不自动打分、不自动升级 Claim。
- B-065：事实级引用索引将综合陈述映射回 source ID、URL、citation_id 与 SHA-256 快照；仅供追溯，仍需人工核对原文。
- 后续验收：真实第二模型审查运行、来源可读率/原始文件核验、事实与引用矛盾检查、实验可复现/取消/资源边界；任何主张升级必须有独立审查，工程回归测试不得冒充事实证据。

### P1 — 自主研究与深度学习

- 完成 B-007 / B-015 / B-029 / B-039 余项：来源可读率、来源身份/可信度评估、日期与原始文件核验、跨来源事实核验、事实级引用报告、定时研究与 Planner 安全调用。
- 课题池动态化：知识缺口、重复失败、待审 Claim、未研究象征假设、创造者书签和新网站/作者/项目共同驱动选题；新课题不得抢占尚未完成的高优先级研究。
- 研究输出不只复述资料：提出跨领域组合、明确变量、Test/Falsifier、替代解释、创造候选和可交付成果。
- 对争议叙事保留原始说法、出处、支持与反面证据、证据质量、来源关系和不确定性；不因神秘、流行、前沿或争议而提高可信度。

### P2 — Research Wiki、长期记忆与哲学经验库

- 延续 B-017 / B-018 / B-028：ResearchKnowledgeStore 作为来源、Idea、Experiment、Claim、Decision、Failure 的关联图谱；支持/反驳/相关/矛盾/替代/测试/解决缺口关系。
- Obsidian Vault (<MUSE_ROOT>\vault) 保持 SQLite 权威源与安全 Markdown 镜像。B-066 已完成显式节点选择的单向 create-only export；B-067 已完成只读哈希/来源更新时间审计；B-068 已完成来源正文哈希/citation ID 校验与双来源差异候选持久化；B-069 已完成反证候选、替代解释 Idea、alternative 边与失败经验展示。
- 下一步 B-070：改进提案→人工批准→测试→Reviewer→回滚闭环，并为每个候选提供逐条审查记录。逐笔 diff、人工编辑批准回流、冲突解决和双向同步仍未实现。
- 把成功、失败、偏差、用户反馈、旧哲学原则修订与新灵感写入长期经验；允许原则被细化、降级或替换，但保留来源、版本和审查轨迹。
- 语义检索、低频 consolidation/Reflection、记忆过期与冲突治理按隐私与可审计性推进。

### P3 — 自我进化与可验证创造

- 延续 B-004 / B-005 / B-033 至 B-037：能力雷达、改进提案、独立审稿、基线/候选测试、Ticket 审批、执行 Journal、崩溃恢复、hash-guarded rollback。
- 先完善真实独立 Reviewer（不同身份；不同模型/provider 的独立性要如实说明），再接通已批准提案到代码变更 Ticket 的完整路径。
- 研究/灵感候选可自动形成静态原型、工作流或设计方案；可执行代码变更必须保留人工批准与既有安全执行器，不允许模型自行给自己授权。
- 记录实验失败、反证和未通过审查的原因，避免重复尝试；失败不自动等同外部假设被反驳。

### P4 — 自主运行、恢复与主动汇报

- 延续 B-001 / B-002 / B-010 至 B-012 / B-016 / B-019 / B-029：任务租约、心跳、进度事件、停滞检测、Routine Scheduler、本机提醒、成果报告和自主研究周期。
- 补齐暂停/恢复、崩溃续跑、取消、退避、资源降载、执行状态回报和报告去重。
- 将高价值想法、研究成果、待审事项和风险进入提醒队列；本地定时报告不能宣称为已推送聊天或手机。
- Windows 常驻服务、登出后运行、开机自启和服务自动重启需先补足停止/资源/隐私/恢复测试，并按项目已有权限规则单独批准。

### P5 — Commander、Agent 生态与并发调度

- 延续 B-018 / B-024 / B-025 / B-027：唯一 Commander、Ruflo DAG/Swarm、任务生命周期、资源感知并发、能力路由、角色协作和可审计消息交接。
- Agent 管理补齐：配置服务发现（只探测明确配置的 endpoint，不扫描/运行未知程序）、heartbeat online/busy/offline、真实任务表现评分、能力与成本/延迟画像、失败隔离、超时/取消/恢复。
- Reviewer 角色必须与 Builder 身份分离；跨 Agent 输出均视为不可信数据，不获得额外工具权限。
- 32 路逻辑编排与 DAG/Worker 压力测试已有历史验收；生产 worker 数仍由 ResourceGovernor 决定，32 路模型推理/ACP CodingAgent 不得据此宣称已验证。继续验证 OpenCode ACP Provider 时，只使用受控 Runner 配置边界。

### P6 — 桌面 Agent 调度中心

- 延续 B-022 / B-023 与 `docs/UI_PRODUCT_SPEC.md`：Rust/Tauri 桌面端、前端 UI、Python 本地后端；统一展示 Agent、DAG、任务、审查、知识、工具状态和真实事件时间线。
- 保留 Cyber-Mythic Pixel / 中国古典神话意象的视觉方向；优先可读性、真实状态、键盘可访问性和减少动态效果。
- 前端只通过 loopback 安全 API 访问数据，不直接操作 SQLite/shell；默认不开放公网或 LAN 控制。

### P7 — 运行环境与可选模型能力

- WebCodex Runner 稳定性：断线检测、session/job 状态观察、恢复原项目/会话、任务续接、执行结果核验；不能恢复时如实报告。
- 本地 llama.cpp / LM Studio 模型只作为可选快速分类、灵感综合或备用 Reviewer；核心研究/调度不依赖本地 LLM，也不依赖新增云端 AI API。Provider 必须 loopback/allowlist/免费额度与凭证边界明确。
- 外部工具/Provider 仅通过已登记 Capability/Adapter 接入；未知能力不执行。

### P8 — 视频工厂（长期暂缓，不抢占研究主线）

- B-031：Muse Commander + ComfyUI + Velorn + FFmpeg/FFprobe，目标是一键产出可验证影片。
- 先解决 RX 6750 GRE 的真实 GPU 推理兼容性，再评估模型、节点、故事生成、角色一致性、字幕配音、时间线和成片审查；GPU smoke 未通过前不扩大模型下载或安装 custom nodes。
- 此线保留在长期路线，不得挤占 P0–P5 的自主研究、知识与进化闭环。

## 当前执行顺序与阶段门

1. B-062 第一阶段已完成：固定白名单回归实验、隔离快照、ExperimentBridge/TestRunner 持久化和幂等关联；下一步扩展经过审查的研究实验类型，但不接受任意命令。
2. B-063 已提供 Reviewer 装配路径；下一步需加载并配置第二个本地模型，完成一次真实审查运行；当前只有一个模型时继续保持 pending。
3. B-064/B-065 已完成证据覆盖画像与事实级引用追溯；B-066 已建立显式选择的 Research Wiki 单向镜像。下一步做镜像审计/hash/diff，再接来源原始文件核验、跨来源事实矛盾检查及反证/替代解释/失败知识的长期图谱。
4. 完成研究候选到 ImprovementStore、Ticket、人工批准、TestRunner、Reviewer、回滚的端到端路径。
5. 再推进后台暂停/恢复/崩溃恢复和主动成果汇报。
6. 然后完善 Agent Commander、真实 Provider、Rust 桌面控制台。
7. 最后才恢复视频工厂扩展。

每一阶段必须具备：明确的状态、持久化来源/结果、幂等性、超时/失败/取消或回退路径、专项测试、完整回归与进度文档。并行研究可以扩展，但写入必须按 revision fence 顺序验证；不得用空转轮询、计划节点或模型声称代替真实执行证据。

## 产品战略支线：Muse Immortal（万道纪元）

Muse Immortal 已获用户批准作为长期产品方向：将 Muse 现有 Genesis 能力包装为个人 AI 成长与现实执行生态。它不改变 Muse 的四支柱和 P0–P8 主线，不新增平行 Commander、TaskQueue、Agent Registry、记忆库或商业账本。

- 产品愿景、源码能力映射、MVP 和分纪元路线：[MUSE_IMMORTAL_DEVELOPMENT_PLAN.md](MUSE_IMMORTAL_DEVELOPMENT_PLAN.md)。
- 第一优先级：M0 源码/身份/隐私/API/数据审计；第二步才是 M1 单人真实成长闭环。
- 师尊映射 Super Agent；分身映射已注册 Agent/Capability/Adapter；道场映射目标与 TaskQueue 任务引用；藏经阁映射 ResearchKnowledgeStore；功法进化映射 PhilosophyStore + ImprovementStore；创作/商业成果复用 Video Factory + Money Engine。
- 任何 Immortal 新功能先核对真实实现状态，并遵守唯一 Commander、审批凭证、资源治理、User Track 隔离、证据谱系和真实产物验收。
- Immortal 是产品战略支线，不得挤占当前 P0–P5 可靠性、研究与进化依赖；按 M0→M1→M2…阶段门推进。

