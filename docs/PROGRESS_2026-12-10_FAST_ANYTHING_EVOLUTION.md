# Muse Genesis Evolution X：fast-anything 超融合与自主进化内核升级

- 日期：2026-12-10
- 类型：研发任务提示词 / 架构升级提案
- 状态：待执行；本记录仅固化任务要求，不代表融合完成或验收通过。
- 上游：https://github.com/EL4CTEO/fast-anything
- 说明：根据本轮任务要求整理为可直接交给 Muse 开发 Agent 执行的完整版本。

## 1. 总目标

你是 Muse 的首席架构师、全栈工程师、性能工程师和安全审查负责人。研究并超融合 fast-anything 的性能优化能力，并打通 Muse 自主观察、研究、提出功能、编码、测试、独立审查、审批、灰度、回滚和经验沉淀的研发闭环。

目标不是无限制自我修改，而是让 Muse 基于真实证据持续发现缺口、自主设计和实现新功能、优化自身代码；每次进化都必须可复现、可审计、可验证、可回滚。坚持本地优先、开源优先、质量优先，不默认依赖收费云端 AI API，不夸大完成度。

## 2. 开工前保护与只读盘点

1. 核实项目根目录、Runner、Session、分支、HEAD、Git 状态、未提交变更数量及文件归属。
2. 读取项目规则、架构文档、开发记录和相关实现，重点检查：
   - `src/muse/autoresearch_runner.py`
   - `src/muse/experiment_bridge.py`
   - `src/muse/improvement.py`
   - `src/muse/task_queue.py`
   - `src/muse/evolution_executor.py`
   - `tests/test_evolution_executor.py`
   - `PhilosophyStore`、`MuseCommander`、`ResourceGovernor`、`EvolutionJournal`、`IndependentReviewGate`、Capability Registry。
3. 禁止 reset、clean、强制 checkout、覆盖用户文件、删除历史证据、重写数据库或清理未知产物。修改前核实文件归属和快照，按项目规范备份并记录 SHA-256。
4. 不触碰无关项目、历史 PSMUX Job、正式安装目录和生产数据。未经明确授权不安装全局依赖、不启停服务、不调用付费 API、不执行真实发布、交易、付款或客户联系。
5. 先输出架构地图、可复用组件、缺口、风险、实施计划和验收矩阵，不得盘点前大规模重构。

## 3. fast-anything 上游研究与融合

先核验上游最新稳定版本、commit SHA、许可证、依赖、支持语言、Windows 兼容性、运行方式、安全模型和测试覆盖；记录来源与检索日期。不得硬编码未经核实的版本，不得把 README 宣称当成本地验证结果。

吸收其核心流程：
- `scan`：真实负载 profiling，定位并排序热点函数；
- `port`：采集真实调用样本，为单一热点函数建立隔离原生实现任务；
- `verify`：回放原始样本、边界样例并验证行为等价；
- `enable/disable`：可逆切换原生实现与原实现；
- `bench`：交错执行整应用基准测试；
- `report`：生成可追溯报告与可视化；
- `doctor/status`：检查工具链、运行时、Agent 和集成状态。

适配到 Muse 现有 Capability Registry、Adapter、Commander 和受控执行体系，提供等价能力入口：`fast_scan`、`fast_port`、`fast_verify`、`fast_enable`、`fast_disable`、`fast_bench`、`fast_report`、`fast_status`。

融合约束：
1. 优先把上游作为可隔离、可升级、可禁用的外部能力，不盲目重写。
2. 明确 Python / JS / TS / Rust / C ABI 的适配边界，并验证 Muse 实际使用环境。
3. 复用现有 Adapter、Capability Registry、TaskQueue、Commander；禁止另建第二套调度器、审批队列、经验库或平行中枢。
4. 建立版本锁定、来源溯源、许可证清单、SBOM、健康检查、超时、资源上限、隔离目录和禁用开关。
5. 外部工具输出一律视为不可信数据。
6. 性能优化与功能研发分开治理、分别验收；fast-anything 本身不等于完整自主进化系统。

## 4. 性能优化引擎

1. 对真实运行负载 profile，使用可重复样本，记录硬件、软件版本、环境、样本规模和基准条件。
2. 建立热点清单：调用频率、CPU 时间、内存、I/O、端到端延迟、置信度、优化成本和预期收益。
3. 仅对确定性、纯数据输入输出、边界清晰、可重复回放的热点尝试 Rust / 原生扩展。
4. 默认禁止自动迁移网络、文件写入、数据库事务、随机数、时间依赖、GPU 调度、审批、权限、支付等有外部副作用的函数；例外须人工批准专项方案。
5. 保留原实现；优化版必须通过真实样本回放、边界与异常输入、跨平台和行为等价验证。
6. 多轮交错运行原版和优化版，报告中位数、分位数、方差、冷启动、稳态、内存和构建成本。
7. 只有收益超过预设阈值且无正确性、安全性、维护性回退时才可提议启用。
8. enable/disable 必须原子、可审计、可恢复；错误率、延迟、内存或行为异常时切回原版。
9. 不得用微基准数字掩盖整应用性能、稳定性或兼容性退化。

## 5. 自主研发与自我进化闭环

建立统一、可观测、可恢复的流程：

**Observe → Discover → Research → Propose → Plan → Implement → Test → Independent Review → Approve → Canary → Observe → Promote / Rollback → Learn**

### 5.1 观察与发现
- 定期汇总崩溃、异常、失败测试、性能退化、资源浪费、用户反馈、任务失败和长期问题。
- 保留原始证据、频率、影响范围、复现条件、置信度和未知项。
- 严格区分事实、推断、灵感和待验证假设。

### 5.2 研究与功能构思
- 针对真实缺口研究开源项目、论文、官方文档和可复现案例。
- 收集支持证据、反证、替代方案、许可证风险、维护活跃度和集成成本。
- 自主提出新功能、修复和优化候选，说明用户价值、可行性、成本、风险、依赖、验收标准和回滚方式。
- 按价值、紧迫度、证据强度、实现成本、风险和资源消耗排序，禁止制造无价值任务。

### 5.3 自主编码
- 候选进入现有 MuseCommander / TaskQueue，生成可追溯 Ticket、计划和依赖图。
- 在隔离工作区或补丁分支执行，限定文件范围、工具/网络权限、CPU/内存/GPU、运行时间和并发数。
- 先实现最小垂直切片，再完善测试、文档、开发记录和迁移说明。
- 低风险、可逆、范围明确的任务可自动执行；凭证、权限扩大、生产数据、付费服务、外部发布、不可逆操作或用户专属决策必须暂停并请求授权。

### 5.4 测试与独立审查
- 覆盖单元、集成、端到端、回归、故障注入、安全负向、性能基准和必要的真实运行验证。
- 保留命令、退出码、日志、报告、产物哈希和环境信息，不接受 Agent 自述 PASS 作为唯一证据。
- 独立审查必须与实现者使用分离的审查上下文 / Agent / 规则集；审查者不得继承实现者的自我批准权限。
- `autoresearch_runner` 的确定性 reviewer fallback 只能算机械检查，不能冒充独立审查。
- 审查需求符合性、正确性、回归、安全、隐私、许可证、依赖、性能、可维护性和回滚可行性。

### 5.5 审批、灰度与回滚
- 禁止以 `approved=True`、本地布尔值或实现者自签名代替真实审批。
- 审批凭证绑定 Ticket ID、精确 diff hash、操作范围、审批人身份、有效期和防重放语义。
- 审批人必须与实现者、独立审查者分离；diff 或范围变化即使审批失效。
- 先隔离验证，再 canary；稳定后才晋级。
- enable、disable、晋级和回滚写入可校验哈希链审计日志。
- 明确回滚阈值、备份/原实现、自动步骤及回滚后验证；回滚失败即停止后续自动操作。

## 6. 经验沉淀与知识图谱

1. 沿用 `PhilosophyStore`，不新建重复记忆系统。
2. 沿用 `ImprovementStore` 管理提案、实验、基线、独立审查、验证和晋级。
3. 沿用 `ExperimentBridge` / `EvolutionJournal` 记录输入、环境、结果、代码指纹、证据和因果关系。
4. 只有真实实验、基线比较和独立审查通过的经验才可标记为已验证；其他内容标记 hypothesis / pending。
5. 保存失败实验与反证，禁止伪造收益、成功率或用户反馈。
6. 条目保留来源、时间、置信度、适用范围、失效条件和 Ticket 关联。

## 7. 三类进化能力模型

在现有架构允许且不重复建设的前提下实现：
- **Meta Architect（元架构师）**：分析依赖、接口契约、技术债和瓶颈；提出量化重构方案，先形成 RFC / ADR，再进入受控研发。
- **Evolution Lab（进化实验室）**：管理基线、实验组、对照组、指标、回放样本和回滚；进化可复现、可比较、可撤销。
- **Capability DNA（能力基因图谱）**：记录能力节点、依赖、版本、来源、信任等级、许可证、测试证据、场景和兼容性；组合须通过契约与权限检查。

以上是能力模型，不是新增平行调度系统；仍由唯一 Commander 编排。

## 8. Dashboard 与可观测性

在现有 Dashboard 展示：问题及证据、候选功能/修复/优化与优先级、研究来源和反证、许可证与风险、Ticket 和进度、资源消耗、测试与独立审查、审批状态、性能前后对比、canary、晋级/回滚、已验证能力和未验证假设。数据必须来自真实运行状态；缺失时显示 unknown / unavailable，不得用静态假数据伪装实时状态。

## 9. 安全治理红线

- 唯一调度中心仍为 MuseCommander，唯一任务事实源仍为现有 TaskQueue。
- 严格遵循 observe → approve → act → reobserve；高风险操作不得跳过审批。
- Agent 不得修改、删除或绕过自身权限、审批、审计、测试门禁和回滚机制。
- 修改治理核心、审批内核、身份系统、密钥管理、网络策略或生产数据结构，必须人工审批并独立审查。
- 密钥只从受控凭证机制读取；不得扫描、打印、复制或写入开发记录。
- 不默认上传源码、私有数据或用户内容到外部服务。
- 依赖升级检查许可证、供应链风险、锁文件和可复现构建。
- 资源不足、证据不全、测试不确定、审查冲突或环境异常时 fail-closed，不得猜测成功。
- 无法安全自动化的步骤应记录阻塞和最小人工决策请求，不得绕过。

## 10. 分阶段实施

**Phase 0 — Baseline：** 固化 Git、环境、架构、测试、性能基线和数据保护快照；绘制自我改进链路与接入点；输出风险登记表和验收矩阵。

**Phase 1 — fast-anything 接入：** 核验版本/许可证/依赖；实现适配器、能力注册、健康检查、状态和禁用开关；在隔离样例验证 scan / port / verify / enable / disable / bench / report / doctor。

**Phase 2 — 性能优化：** 选 1 个真实、低风险、可回放热点；完成原版基线、原生实现、行为等价、交错 benchmark、启用/禁用和回滚。无明确收益则保留原版。

**Phase 3 — 自主研发：** 贯通问题发现、研究、提案、Ticket、隔离编码、测试、独立审查、审批和经验沉淀；至少完成一次低风险 Bug 修复和一次新功能闭环。

**Phase 4 — 受控进化：** 实现基线对照、canary、指标监测、自动回滚和经验晋级；连续运行多个周期，验证无重复任务、越权、资源失控和虚报成果，再扩大低风险自动研发范围。

## 11. 强制验收

### fast-anything
1. 上游来源、版本、commit SHA、许可证和依赖记录完整。
2. 8 类能力入口可发现；工具不可用时明确报告。
3. scan 输出真实热点及采样环境。
4. port 生成隔离、单函数、可审查任务。
5. verify 回放真实样本和边界样例；失败时阻止启用。
6. enable/disable 可逆且审计完整。
7. bench 使用交错对照并提供统计结果。
8. report 可复现，doctor/status 反映真实环境。
9. 禁用外部工具后 Muse 核心功能仍可运行。

### 自主进化
1. 从真实异常、反馈或性能指标发现候选。
2. 自主研究并给出来源、反证和不确定性。
3. 提出新功能及明确验收条件。
4. 生成 Commander Ticket 和可追踪计划。
5. 在隔离工作区自动实现低风险变更。
6. 自动运行相关测试和回归。
7. 实现者与独立审查者身份分离。
8. 无有效审批凭证不能执行受保护动作。
9. 审批绑定精确 diff hash，变更后失效。
10. 能进行基线与实验组对照。
11. 计算真实性能收益和资源成本。
12. canary 异常时自动禁用/回滚。
13. 崩溃后可恢复状态，不重复执行不确定副作用。
14. 成功和失败经验均正确沉淀。
15. Dashboard 与审计日志完整追踪全链路。

### 三类真实演练
- Bug 修复：复现 → 提案 → 实现 → 测试 → 独立审查 → 授权 → 验证。
- 新功能：需求发现 → 研究 → 设计 → 实现 → 集成 → 回归 → 审查。
- 性能优化：profile → 基线 → port → verify → 交错 benchmark → 灰度 → 回滚演练。

所有演练保留命令、退出码、报告、环境、diff、产物哈希和审查记录；不得用模拟结果冒充真实运行。

## 12. 自主执行规则与最终交付

在授权范围内连续自主推进，不在常规技术决策处反复等待确认；凭证、权限、不可逆数据风险、生产操作、付费服务、外部发布或用户专属决策必须暂停。遇到阻塞先用安全替代方案，记录假设和原因，不得伪造通过。

最终交付：
1. 架构差距与融合研究报告；
2. 上游来源、版本、许可证和 SBOM；
3. fast-anything 适配器、能力注册、配置与禁用机制；
4. 性能基线、优化实验和 benchmark 报告；
5. 自主研发闭环实现及权限边界说明；
6. Dashboard 观测面板；
7. 自动化测试、集成测试和三类真实演练证据；
8. 回滚演练与安全审查报告；
9. 开发记录、操作手册、已知限制和下一阶段路线图。

**最终成功定义：** Muse 能基于真实证据发现自身问题和能力缺口，自主提出并实现低风险新功能或优化，经可复现测试、真正独立审查和必要审批后安全启用；效果不佳能自动回滚；每轮结果可追踪、可验证、可学习。追求持续、可靠、可控的能力增长，而非无限制自我改写。


---

# 第二部分：Meta Architect、Evolution Lab、Capability DNA 三大能力的具体实现方案与开发提示词

- 补充日期：2026-12-10
- 状态：设计方案 / 待执行
- 目的：把原先提出的三个能力模型细化为可落地的模块职责、数据结构、工作流、接口、验收测试和可直接执行的研发提示词。
- 重要说明：以下是目标设计，不代表当前仓库已经存在这些模块或已经完成实现。开发 Agent 必须先映射现有代码，再决定复用、扩展或新增文件。

## 13. 三大能力的总体架构

三者组成一个循环，而不是三个独立 Agent：

1. Meta Architect 负责“发现值得改进什么、设计如何改进”。
2. Evolution Lab 负责“设计实验、建立基线、验证改进是否有效”。
3. Capability DNA 负责“记录 Muse 已具备的能力、依赖和可信证据，并为下一轮能力组合提供依据”。

统一闭环：

**Runtime Signals / User Feedback / Research → Meta Architect → RFC / Capability Proposal → Commander Ticket → Isolated Implementation → Evolution Lab → Independent Review / Approval → Canary / Rollback → Capability DNA Update → Meta Architect**

### 13.1 架构边界

- MuseCommander 仍然是唯一调度和编排中心。
- TaskQueue 仍然是唯一任务事实源；不得为三个能力另建任务系统。
- ImprovementStore 仍然管理改进提案、实验、基线、审查和晋级状态。
- PhilosophyStore 仍然保存经过验证的经验；不要把所有运行日志和未经验证的想法塞进经验库。
- ExperimentBridge / EvolutionJournal 继续承载实验执行证据与演化记录。
- ResourceGovernor 统一限制 CPU、内存、GPU、并发、时长和预算。
- IndependentReviewGate 负责独立审查门禁；机械规则检查不能伪装成独立 Agent 审查。
- Dashboard 只展示真实数据，不得为新模块制造静态成功状态。
- 三个能力模块只能提出、分析、验证和编排；不得自行绕过 Commander 直接修改生产代码、权限、审批规则或正式数据。

建议先建立一张现有组件映射表，再决定模块边界。可参考的逻辑边界名称为 `meta_architect`、`evolution_lab`、`capability_dna`，实际文件路径、类名和接口必须服从仓库现有约定。

## 14. Meta Architect（元架构师）——让 Muse 能分析自己、设计自己

### 14.1 核心定位

Meta Architect 是 Muse 的架构研究与技术决策引擎。它不直接拥有无限制改代码权限，而是持续观察系统，发现架构瓶颈、能力缺口、重复实现、接口断裂、技术债和潜在新功能，形成有证据的 RFC / ADR / Improvement Proposal，再交给 Commander 执行。

### 14.2 输入信号

优先从现有系统读取：
- 运行健康、异常、崩溃和任务失败记录；
- 单元、集成、端到端和回归测试结果；
- 性能剖析与资源使用数据；
- 用户反馈、明确的产品需求和人工标注；
- Capability Registry、模块依赖、接口契约和版本信息；
- ImprovementStore 中已完成、失败、拒绝、回滚的历史改进；
- Research Wiki 中有来源、有反证、有置信度的研究条目；
- 许可证、依赖漏洞、维护活跃度和兼容性信息。

每条输入必须带有来源、时间、采集方式、适用版本和可信等级。缺失数据要标记 unknown，不得推断为健康或成功。

### 14.3 分析引擎

实现以下分析器，按现有架构拆分或合并：
1. **Architecture Mapper**：构建模块、包、服务、数据存储、API、Agent、工具和依赖关系图。
2. **Contract Auditor**：检查接口契约、Schema、调用方与实现方是否一致，识别孤立接口和重复能力。
3. **Failure Pattern Miner**：聚类重复故障、失败任务、回归和用户反馈，寻找共同根因。
4. **Technical Debt Analyzer**：识别高耦合、循环依赖、重复代码、复杂度异常、缺少测试和维护风险。
5. **Capability Gap Finder**：将用户目标与现有 Capability DNA 对照，找出缺失能力、薄弱环节和可复用能力。
6. **Research Synthesizer**：对外部开源项目、论文和官方文档做来源核验，整理支持证据、反证、许可证、维护状态和集成成本。
7. **Opportunity Ranker**：按照用户价值、故障影响、证据强度、实施成本、风险、资源需求和可回滚性排序。

### 14.4 标准输出：Architecture RFC

每个建议必须生成结构化 RFC，至少包含：
- RFC ID、标题、创建时间、目标版本和状态；
- 问题描述、用户价值和可复现证据；
- 当前架构图与涉及模块；
- 根因分析、事实、推断、假设和未知项；
- 至少两种可行方案（确实只有一种时说明原因）；
- 推荐方案及不选其他方案的理由；
- 影响范围、接口变更、数据迁移和兼容性；
- 外部来源、许可证、供应链和安全风险；
- 资源成本、实施成本、预期收益及收益置信度；
- 测试计划、验收指标、回滚方案；
- 是否涉及治理核心或人工审批；
- 对应 Commander Ticket ID（进入执行阶段后填写）。

RFC 状态建议：`draft → evidence_ready → proposed → accepted / rejected / deferred → implemented → verified`。状态机应复用现有 Proposal 状态规范，不得另建冲突状态。

### 14.5 自动设计新功能

Meta Architect 不只修 Bug，还要能从明确用户目标、反复出现的人工操作、任务失败和市场研究中发现产品功能机会。

每个新功能提案必须回答：
- 用户究竟要完成什么任务？
- Muse 现在为什么做不到或做得不好？
- 现有能力能否组合完成，为什么还需要新能力？
- 最小可交付版本是什么？
- 怎样证明用户价值，而不是只证明代码能运行？
- 会增加哪些维护、算力、隐私、许可证和安全成本？
- 如果失败，如何无损关闭和回滚？

禁止为了追求“功能数量”生成无价值功能；优先补齐端到端断点和真实用户痛点。

### 14.6 Meta Architect 验收

- 能从真实仓库结构生成可追溯架构图。
- 能识别至少一项真实依赖 / 接口 / 测试缺口，并附证据。
- 能把真实故障聚类成可审查的改进提案。
- 能提出一个有用户价值、边界明确的新功能 RFC。
- 每个 RFC 都包含替代方案、风险、成本、测试和回滚。
- 未经 Commander 接单，不会自行改动项目文件。
- 无证据时明确输出 unknown / insufficient evidence。
- 同一问题不会在没有新证据时无限重复生成相同 Ticket。

## 15. Evolution Lab（进化实验室）——让 Muse 能证明改进有效

### 15.1 核心定位

Evolution Lab 是 Muse 的实验设计、基线管理、对照验证、灰度观察和回滚证据引擎。它负责回答：“这次代码改动是否真的更好？改善了什么？牺牲了什么？结论是否能复现？”

它不仅用于 Rust 性能优化，也用于新功能质量、任务成功率、稳定性、资源效率和端到端业务结果。

### 15.2 实验类型

- **Performance Experiment**：延迟、吞吐、CPU、内存、GPU、启动时间和成本。
- **Correctness Experiment**：输入输出等价、边界行为、错误处理和数据一致性。
- **Reliability Experiment**：崩溃率、超时率、重试率、恢复能力和长时间稳定性。
- **Feature Experiment**：功能任务完成率、步骤数、用户操作成本、错误率和可用性。
- **Agent Workflow Experiment**：规划质量、工具调用成功率、任务完成率、人工介入次数和资源消耗。
- **Regression Experiment**：确认新版本没有损害已有能力。
- **Recovery Experiment**：故障注入、禁用、回滚和崩溃恢复验证。

### 15.3 实验生命周期

**Draft → Baseline Captured → Hypothesis Registered → Experiment Planned → Isolated Run → Results Collected → Statistical Evaluation → Independent Review → Approval → Canary → Promote / Rollback → Archived**

每个实验必须绑定：
- Experiment ID、Ticket ID、RFC ID；
- Git commit、diff hash、构建产物 hash；
- 环境、硬件、操作系统、依赖版本和配置；
- 基线版本、候选版本和数据集 / 回放样本版本；
- 假设、主要指标、次要指标和禁止退化指标；
- 样本量、运行次数、随机种子（适用时）和执行顺序；
- 原始日志、命令、退出码、测量结果和时间戳；
- 评估方法、统计结果、结论、置信度和局限；
- 独立审查结论、审批凭证引用、canary 和回滚结果。

### 15.4 基线和对照设计

1. 在修改前捕获基线，不能事后挑选有利基线。
2. 固定代表性输入与运行环境；环境变化必须标注并重新建立基线。
3. 尽可能采用交错 A/B/A/B 或随机化顺序，降低温度、缓存和系统负载带来的偏差。
4. 报告中位数、P90/P95、方差或置信区间；只报告平均值不够。
5. 区分冷启动和稳态；性能结论同时考虑内存、CPU、GPU、构建时间和整体任务耗时。
6. 功能实验要设置任务成功定义和失败分类，不能只看单元测试通过。
7. 样本量不足、波动过大或环境不可比时，结论必须为 inconclusive，不得宣称优化成功。
8. 预先定义主要指标和最低有效收益，禁止看完结果再修改成功标准。
9. 不能为了性能提升牺牲安全、正确性、隐私、兼容性和核心稳定性。

### 15.5 自动判定和回滚

建立三类结论：
- **PASS**：主要指标达到预设收益，禁止退化指标均满足，证据完整。
- **FAIL**：正确性、安全性或禁止退化指标失败，或出现超过阈值的回归。
- **INCONCLUSIVE**：样本不足、环境不一致、结果波动或证据不完整。

只有 PASS 才可进入下一审批阶段。FAIL 自动阻止晋级并生成回滚建议；INCONCLUSIVE 保持隔离，不得自动启用。

canary 监控至少覆盖错误率、超时率、延迟、资源、输出正确性和关键业务流程。达到预设回滚阈值时自动禁用候选实现，恢复已验证版本，并对回滚结果再次执行健康检查。回滚失败则 fail-closed，停止进一步自动变更并请求人工处理。

### 15.6 实验资产与复现

- 原始数据与摘要分开保存；大文件引用路径和哈希，不复制进数据库。
- 实验配置可版本化，确保相同输入可重跑。
- 对敏感数据做脱敏或使用合成数据；未经许可不得上传外部。
- 每次实验保留失败结果，不能只保存成功实验。
- 同一实验不得覆盖历史结果；新一轮创建新 Experiment ID。
- 与 ImprovementStore、ExperimentBridge、EvolutionJournal 对接，避免重复存储事实。

### 15.7 Evolution Lab 验收

- 能对一个真实改动捕获修改前基线。
- 能在隔离环境重复执行相同实验。
- 能交错比较原版和候选版，并给出统计摘要。
- 能识别正确性回归、性能退化和样本不足。
- 能正确给出 PASS / FAIL / INCONCLUSIVE。
- FAIL 和 INCONCLUSIVE 均不能自动晋级。
- 能完成一次 canary 异常检测、自动禁用和回滚演练。
- 能从 Experiment ID 追溯 Ticket、diff、commit、环境和原始证据。

## 16. Capability DNA（能力基因图谱）——让 Muse 认识自己拥有什么能力

### 16.1 核心定位

Capability DNA 是 Muse 的能力资产登记簿与依赖图谱。它不是普通 Agent 列表，也不是宣传式功能目录，而是回答：
- Muse 目前有哪些真实可调用能力？
- 每项能力由什么模块、工具、模型和数据支持？
- 依赖什么环境、权限和资源？
- 哪些能力已经真实验证，哪些只是声明或实验？
- 哪些能力可以安全组合成新工作流？
- 某个依赖升级或组件失效，会影响哪些上层能力？

### 16.2 能力实体模型

每项 Capability 建议包含以下字段（最终 Schema 应兼容现有 Registry）：
- `capability_id`：稳定唯一标识；
- `name`、`description`、`category`、`version`；
- `implementation_ref`：代码模块、插件、工具或外部服务引用；
- `input_schema`、`output_schema`、`error_contract`；
- `dependencies`：能力、包、模型、运行时和系统依赖；
- `required_permissions`：文件、网络、GPU、数据库和外部动作权限；
- `resource_profile`：CPU、RAM、VRAM、磁盘、时长和成本估算；
- `platforms`、`compatibility`、`health_status`；
- `provenance`：来源仓库、版本、commit、许可证、作者 / 维护信息；
- `evidence_refs`：测试、实验、日志、构建产物和审查记录；
- `trust_level`：当前证据支持的信任级别；
- `lifecycle_state`：候选、实验、已验证、启用、弃用、隔离；
- `created_at`、`updated_at`、`last_verified_at`；
- `owner`、`risk_class`、`rollback_ref`。

能力元数据不得包含密钥、访问令牌或敏感用户数据。所有字段必须有 Schema 版本和迁移策略。

### 16.3 信任等级和状态

建议将“是否存在”“是否可用”“是否验证”分开表达，不能混成一个绿色状态。

信任证据等级：
- **L0 Declared**：仅有文档或注册声明，没有运行证据。
- **L1 Detected**：发现实现或工具存在，但未通过端到端验证。
- **L2 Tested**：通过契约测试和基础集成测试。
- **L3 Verified**：有真实场景、可追溯实验和独立审查证据。
- **L4 Proven-in-Use**：在受控真实运行中持续达到预设指标，并有历史观察证据。

生命周期状态独立维护：candidate、experimental、verified、enabled、degraded、disabled、deprecated、quarantined。L4 不代表可以获得更高权限；信任等级绝不能自动扩大权限。

证据过期、依赖变化、连续失败或环境不兼容时，自动降低健康状态或转入 quarantine，并触发重新验证任务。

### 16.4 能力依赖图与组合规划

建立有向图：
- 节点：Capability、Agent、Adapter、Model、Runtime、Data Store、External Tool。
- 边：depends_on、calls、produces、consumes、requires_permission、verified_by、replaces。
- 每条边带版本约束、来源和验证状态。

组合规划器根据用户目标寻找可行能力路径，并检查：
1. 输入输出 Schema 是否兼容；
2. 依赖版本和平台是否匹配；
3. 所需权限是否满足最小权限；
4. 资源预算是否可承受；
5. 许可证是否允许该组合和分发方式；
6. 每个关键步骤是否有失败处理、幂等和回滚策略；
7. 路径上的能力是否达到所需证据等级。

如果某个环节能力缺失，生成 Capability Gap Proposal，交给 Meta Architect 研究；不能用虚构能力补齐流程。

### 16.5 能力进化和版本谱系

- 新能力必须有来源、实现引用、契约测试和证据。
- 能力升级保留旧版本、兼容范围、迁移说明和回滚引用。
- 替换能力时比较行为、性能、权限、资源和许可证，不允许仅因新版本号更高就自动替换。
- 能力组合形成 workflow lineage，记录组成能力版本、输入输出契约、权限和验证结果。
- 发现重复能力时先提出合并建议，不自动删除原能力。
- 外部能力失效时可禁用并提供替代路径，但替代能力必须独立验证。

### 16.6 Capability DNA 验收

- 能从现有 Capability Registry 导入能力，不重复注册。
- 能区分声明、检测、测试、验证和真实运行证明。
- 能展示依赖图、版本、来源、许可证、权限和资源需求。
- 能检测缺失依赖、版本冲突、循环依赖和不兼容平台。
- 能根据目标规划能力组合，并指出不可满足的条件。
- 未达到证据等级的能力不能被标记为 verified。
- 依赖变化或证据过期会触发重新验证 / 降级。
- 能追溯某条工作流由哪些能力版本组成，以及对应证据。

## 17. 三者协同工作流与数据契约

### 17.1 一次完整进化循环

1. Capability DNA 发现某个目标缺少能力，或某项能力证据过期。
2. Meta Architect 结合运行数据、用户需求和研究来源生成 RFC。
3. Commander 将被接受的 RFC 转成 TaskQueue Ticket。
4. 隔离执行器实现最小改动，并生成 diff 与构建产物指纹。
5. Evolution Lab 捕获基线，执行测试、对照实验和回归检查。
6. 独立审查检查代码、实验方法、权限、许可证和证据完整性。
7. 对需要审批的动作，验证绑定 Ticket、diff hash、范围和有效期的审批凭证。
8. 通过后 canary；Evolution Lab 观察关键指标。
9. PASS 且观察期达标后晋级；FAIL 自动回滚；INCONCLUSIVE 保持隔离。
10. Capability DNA 更新能力版本、依赖、证据和信任等级。
11. PhilosophyStore 仅沉淀经过验证的经验；Meta Architect 在下一轮读取新证据。

### 17.2 关键数据契约

必须使用稳定 ID 和引用关系，不要在多个数据库复制同一事实：
- `RFC_ID ↔ Ticket_ID`
- `Ticket_ID ↔ Experiment_ID`
- `Experiment_ID ↔ Baseline_ID / Candidate_ID`
- `Experiment_ID ↔ Evidence_Refs`
- `Capability_ID ↔ Version / Dependency / Evidence_Refs`
- `Capability_Version ↔ Commit_SHA / Artifact_SHA256`
- `Approval_Credential ↔ Ticket_ID / Diff_SHA256 / Scope / Expiry`

所有状态变化记录 actor、timestamp、previous_state、new_state、reason、evidence_ref 和 correlation_id。状态更新必须幂等，并考虑崩溃恢复、重复消息和并发冲突。

### 17.3 资源和运行策略

- 三个能力的后台分析任务由 Commander 统一调度。
- 使用 ResourceGovernor 的现有资源配额，不新增独立资源管理器。
- 研究、图谱构建和实验均设置 CPU / RAM / VRAM / 磁盘 / 时长 / 并发上限。
- 默认空闲时低优先级运行；前台创作、用户任务和系统健康检查优先。
- 资源不足时延后任务，不抢占用户正在运行的关键任务。
- 支持暂停、恢复、取消和崩溃恢复；不得重复执行不确定的外部副作用。

## 18. 建议实施顺序

不要一次性把三个模块做成庞大系统。按可验证价值分层：

**Stage A — Capability DNA 最小登记簿**
- 先对接现有 Registry，统一 Schema、来源、依赖、权限、健康状态和证据引用。
- 建立只读能力图和冲突检查。
- 暂不开放自动能力组合执行。

**Stage B — Meta Architect 只读架构分析**
- 从真实仓库和运行证据生成架构图、缺口清单和 RFC。
- 只允许生成提案，不直接写代码。
- 先验证提案质量和重复抑制。

**Stage C — Evolution Lab 实验闭环**
- 对接 ImprovementStore / ExperimentBridge。
- 先支持基线、重复实验、对照分析和 PASS / FAIL / INCONCLUSIVE。
- 完成一次性能实验和一次功能质量实验。

**Stage D — 三者贯通**
- RFC → Ticket → 实现 → 实验 → 独立审查 → 审批 → canary → 晋级/回滚 → DNA 更新。
- 至少完成一次真实低风险 Bug 修复、一次新功能研发和一次性能优化的端到端闭环。
- 验证崩溃恢复、审批失效、依赖失效和自动回滚。

**Stage E — 受控自主运行**
- 只对低风险、可逆、已建立测试和回滚机制的任务开放自主执行。
- 连续运行多个观察周期，测量提案有效率、任务成功率、回归率、回滚率、人工介入率和资源成本。
- 只有数据证明治理有效，才逐步扩大自动化范围。

## 19. 三大能力专项验收总表

### Meta Architect
- [ ] 架构图由当前仓库真实扫描产生，标记扫描范围和时间。
- [ ] 能找到真实模块依赖、接口断裂或技术债证据。
- [ ] 能结合运行数据识别真实问题，而非只做静态代码点评。
- [ ] RFC 包含证据、反证、替代方案、成本、风险、测试和回滚。
- [ ] 能提出至少一个有明确用户价值的新功能候选。
- [ ] 同一证据不会无限生成重复 Ticket。
- [ ] 未经 Commander 授权不会直接修改代码。

### Evolution Lab
- [ ] 能捕获不可覆盖的修改前基线。
- [ ] 能绑定 Ticket、diff、commit、构建产物和环境。
- [ ] 能执行可重复的 A/B 交错对照实验。
- [ ] 能输出中位数、分位数、波动和样本量。
- [ ] 能识别正确性失败、回归和证据不足。
- [ ] PASS / FAIL / INCONCLUSIVE 状态转换正确。
- [ ] FAIL / INCONCLUSIVE 无法晋级。
- [ ] canary 异常可自动禁用并验证回滚成功。
- [ ] 实验和原始证据可追溯且不可覆盖。

### Capability DNA
- [ ] 与现有 Registry 复用同一能力身份，不出现重复注册。
- [ ] Schema 有版本，升级可迁移、可回滚。
- [ ] 能力声明与实际验证状态分离。
- [ ] 能展示依赖、来源、许可证、权限、资源和证据。
- [ ] 能识别循环依赖、缺失依赖、版本冲突和平台不兼容。
- [ ] 组合规划执行最小权限与契约兼容检查。
- [ ] 证据过期或依赖变化会触发降级 / 重新验证。
- [ ] 能追溯能力版本到代码、构建产物和实验。

### 端到端协同
- [ ] RFC 可以关联 Commander Ticket。
- [ ] Ticket 可以关联 Experiment 和证据。
- [ ] 通过审批后才能执行受保护的启用 / 晋级动作。
- [ ] diff 变化使原审批凭证失效。
- [ ] canary 失败可回滚，回滚失败会停止自动化。
- [ ] DNA 只吸收有证据的能力状态。
- [ ] PhilosophyStore 只沉淀已验证经验。
- [ ] Dashboard 展示真实状态、证据和未知项。
- [ ] 所有状态变化有可校验审计记录。

---

# 第三部分：可直接交给 Muse 开发 Agent 执行的专项提示词

## 20. 开发任务：Muse Meta Architect + Evolution Lab + Capability DNA 超融合实现

你现在是 Muse 项目的首席系统架构师、研发负责人、Agent 工程师、测试负责人和安全审查负责人。请基于当前 `<MUSE_ROOT>` 的真实源码，把本开发记录第 13 至 19 节的三大能力方案落地，并与本记录第一部分的 fast-anything 超融合及自主进化体系衔接。

### A. 最高优先级目标

把 Muse 升级为一个能持续认识自身、发现能力缺口、提出新功能、设计实验、验证效果、积累能力、在授权范围内自主改进的本地优先智能研发系统。

三个引擎职责必须清晰：
- Meta Architect：架构认知、问题发现、研究、功能构思、RFC / ADR 生成。
- Evolution Lab：基线、实验设计、对照测试、统计评估、canary、回滚。
- Capability DNA：能力登记、依赖图、证据等级、版本谱系、组合规划。

三者共用 MuseCommander、TaskQueue、ImprovementStore、PhilosophyStore、ExperimentBridge、EvolutionJournal、ResourceGovernor 和 IndependentReviewGate。禁止建设平行调度器、重复数据库或第二套审批体系。

### B. 开工前必须完成的真实盘点

1. 确认当前项目路径、Session、分支、HEAD、Git 状态和未提交变更；不要假定旧记录中的状态仍然成立。
2. 重新读取项目规则、开发记录和相关模块；定位现有 Capability Registry、Dashboard 数据接口、审查门禁、审批凭证、资源治理和实验存储的真实实现。
3. 逐项对照本记录的目标，形成“已有 / 部分存在 / 缺失 / 证据不足”矩阵。
4. 对每个拟修改文件确认所有权、调用关系、测试覆盖和数据影响；先做安全备份并记录哈希。
5. 不得 reset、clean、覆盖用户变更、删除历史证据、重建数据库或擅自清理产物。不得触碰无关 PSMUX Job、正式安装目录和生产数据。
6. 不得将旧报告的 PASS 数字或历史架构描述当作当前事实；所有结论必须重新检查。

### C. 实施要求

**C1. Capability DNA 优先**
- 复用现有 Registry，建立可版本化能力 Schema 和迁移方案。
- 导入已有能力，避免重复 ID；补充 implementation_ref、dependencies、permissions、resource_profile、provenance、evidence_refs、trust_level 和 lifecycle_state。
- 构建依赖图、健康检查、兼容性检查和证据过期机制。
- 明确 L0–L4 证据等级与独立生命周期状态；等级不能提升权限。
- 第一阶段只做只读图谱、差异检测和组合规划，不自动调用未验证能力。
- 提供 Schema 契约测试、迁移测试、循环依赖测试、版本冲突测试和缺失依赖测试。

**C2. Meta Architect**
- 建立真实代码结构与运行依赖的架构地图。
- 接入测试、运行健康、性能、任务失败、用户反馈和 Research Wiki 等已有数据源。
- 实现问题聚类、技术债分析、接口契约审计和能力缺口分析。
- 生成结构化 RFC / ADR，必须包含证据、反证、替代方案、价值、成本、风险、资源、测试和回滚。
- 建立重复提案抑制和证据更新机制。
- 第一阶段严格只读；RFC 只能经 Commander 转为 Ticket，不能自行改代码。

**C3. Evolution Lab**
- 对接 ImprovementStore、ExperimentBridge 和 EvolutionJournal，不重复造轮子。
- 实现不可覆盖基线、实验定义、候选版本、样本集、环境指纹和原始证据引用。
- 支持性能、正确性、可靠性、功能质量、Agent 工作流和恢复能力实验。
- 支持交错 A/B、重复采样、预注册指标、统计摘要及 PASS / FAIL / INCONCLUSIVE。
- FAIL 和 INCONCLUSIVE 禁止晋级；样本不足不得宣称成功。
- 建立 canary 指标监控、自动禁用、回滚和回滚后验证。
- 先在隔离样例与低风险真实任务上演练，禁止未经审批对生产路径自动启用候选代码。

**C4. 三者贯通**
- 建立 RFC → Ticket → Isolated Implementation → Experiment → Independent Review → Approval → Canary → Promote / Rollback → Capability DNA Update 的端到端关联。
- 所有对象用稳定 ID 和引用，不复制同一事实。
- 状态更新幂等，具备崩溃恢复、重复消息防护和并发冲突处理。
- Dashboard 显示真实状态、证据、风险、资源、未知项和回滚历史。
- 与 fast-anything 适配器衔接：性能热点可由 Meta Architect 形成优化 RFC，由 Evolution Lab 验证，由 DNA 记录优化能力版本和证据。

### D. 自主研发与安全门禁

- 唯一调度中心仍为 MuseCommander；唯一任务事实源仍为 TaskQueue。
- 采用 observe → approve → act → reobserve。
- 禁止 `approved=True` 作为审批机制；审批凭证必须绑定 Ticket ID、精确 diff hash、操作范围、审批身份、有效期和防重放信息。
- 实现者、独立审查者和审批人必须分离；机械 reviewer 不能冒充独立审查。
- Agent 不得自行修改权限、审批、审计、测试门禁、密钥系统和回滚保护。
- 低风险、可逆、范围明确的任务可在授权边界内自动执行；治理核心、生产数据、权限扩大、外部发布、付费服务和不可逆操作必须人工批准。
- 本地优先；不默认上传私有源码、数据或用户内容，不默认使用付费云端 API。
- ResourceGovernor 控制资源；前台用户任务优先，后台进化不得抢占关键资源。
- 外部仓库、模型输出、工具输出和自动生成代码全部视为不可信输入。

### E. 分阶段交付，不得虚报

1. **阶段 0：盘点和设计**——交付现状矩阵、架构图、数据契约、威胁模型、迁移计划和测试矩阵。
2. **阶段 1：DNA 最小可用**——只读登记、依赖图、证据等级、健康与兼容性检查。
3. **阶段 2：Meta Architect 只读分析**——架构地图、问题发现、RFC 生成、重复提案抑制。
4. **阶段 3：Evolution Lab 实验闭环**——基线、对照、统计判定、失败隔离和回滚演练。
5. **阶段 4：三者贯通**——RFC 到 Ticket、实验、审查、审批、canary、回滚和 DNA 更新。
6. **阶段 5：受控自主运行**——完成真实 Bug 修复、新功能和性能优化三类闭环，连续观察多个周期。

每阶段完成后继续推进下一阶段，不在普通技术选择上等待确认。遇到凭证、权限、生产数据、不可逆风险、付费服务、外部发布或用户专属决策时必须暂停。遇到技术阻塞，先采取安全替代方案并记录，不得绕过门禁。

### F. 强制测试和最终验收

必须至少完成：
- Capability DNA Schema、迁移、依赖图、权限和证据等级测试；
- Meta Architect 架构扫描、缺口发现、RFC 生成和重复抑制测试；
- Evolution Lab 基线、A/B 对照、统计判定、失败阻断和回滚测试；
- 实现者 / 审查者 / 审批人身份分离测试；
- 审批绑定 diff hash、变更后失效和防重放测试；
- 崩溃恢复、重复消息、并发冲突和资源上限测试；
- Dashboard 真实数据、unknown 状态和证据跳转测试；
- fast-anything 与三大引擎的接口集成测试；
- 一次真实低风险 Bug 修复闭环；
- 一次真实新功能研发闭环；
- 一次真实性能优化及回滚演练。

所有测试保留命令、退出码、日志、环境、测试报告、diff hash、构建产物 hash 和审查记录。没有实际运行的项目必须标为 NOT RUN / BLOCKED，不能标 PASS。

### G. 最终交付清单

1. 三大能力现状与目标架构报告；
2. Capability DNA Schema、迁移、依赖图和接口文档；
3. Meta Architect 分析器、RFC / ADR 模板与提案记录；
4. Evolution Lab 实验模型、基线、统计报告和回滚机制；
5. 三大能力与 Commander / TaskQueue / ImprovementStore 的集成；
6. Dashboard 页面与真实数据接口；
7. 单元、集成、端到端、安全和恢复测试；
8. 三类真实演练的完整证据；
9. 备份、变更清单、哈希、已知限制和回滚说明；
10. 更新后的 Muse 开发记录和下一阶段路线图。

**最终成功标准：** Muse 能够准确认识自己有哪些能力、能力证据和限制；主动发现值得改进的架构和功能机会；将建议转化为受控研发任务；通过 Evolution Lab 证明改进确实有效；经独立审查和必要审批后启用；失败时自动回滚；最终把新能力及证据更新到 Capability DNA，并把经过验证的经验沉淀下来。整个过程不越权、不伪造、不丢数据、不重复建设，并且可追踪、可复现、可恢复。
