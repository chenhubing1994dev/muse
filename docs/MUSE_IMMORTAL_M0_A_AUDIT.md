# Muse Immortal · M0-A 源码与数据能力审计

- 日期：2026-12-13
- 审计类型：源码级只读审计（未读取或修改个人数据库内容）
- 结论：**可以在现有 Muse 内核上做单机单用户 MVP；暂不具备多用户/SaaS 级身份隔离，也没有可用于个人现实成长的可信事件账本。**
- 实施状态：本报告记录审计结果；M0-B 尚未开始。

## 0. 范围与保护基线

本轮核查了身份/认证、MemoryStore 双轨记忆、Commander/TaskQueue 审批、AgentRegistry/CapabilityRegistry/AdapterHub、Dashboard 路由、现有修仙境界与成长事件存储。

审计开始时 Runner 报告：
- 分支：`main`
- HEAD：`1c06e2c3f24b74ca907ef147315cb7e1cd7416b2`
- 工作区：21 个已有变更路径；与 `origin/main` 无 ahead/behind
- 有一个此前已存在的其他会话 Job 仍在运行；本轮未启动、取消或干预它。

本轮源码审计只读；未运行测试/构建，未启动/停止服务，未安装依赖，未清理、重置、提交或推送。既有工作区变更作为保护对象。

## 1. 能力矩阵

| 审计域 | 状态 | 证据与结论 |
|---|---|---|
| 本机身份与认证 | **partial** | `status_api.py:243-260, 490-585` 创建随机 Bearer、限制 loopback/Host/Origin；`ControlContext` 没有 user_id/tenant_id，`control_center_api.py:42-49, 72-88` 固定本机审批身份并标记 `local_single_user_session`。这是本地单用户会话边界，不是多用户账号系统。 |
| Companion 设备身份 | **partial（设备级）** | `companion_security.py:141-200, 361-424, 570-603` 有配对请求、人工批准、设备 token hash、撤销/防重放；权限目前为 `status.read` / `events.read`。设备身份不能替代人的账户身份，也不授予执行权。 |
| User Track / Agent Track | **implemented（底层契约）** | `dual_track_memory.py:1-11, 78-139` 限定 User Track 只能来自用户陈述/确认；Agent 推断只能进入待确认候选，人工确认后才能晋升。可复用，不应另造记忆库。 |
| 记忆删除/导出 | **partial** | `memory.py:394-416` 有单条软删除；`memory.py:638-644` 的 JSON 导出仅导出未删除的 memories。Control Center 当前只提供记忆列表/历史/候选审批路由（`control_center_api.py:918-960`），未发现完整个人数据导出、账户级删除或跨 Store 删除接口。 |
| Commander / 审批凭证 | **implemented（底层）** | `task_queue.py:298-406, 408-524` 使用本地 HMAC 密钥、Ticket 绑定、短时效、nonce 单次消费、人工决策事件与可选 payload hash；`unified_runtime.py:526-536` 缺少凭证即 fail-closed。 |
| 审批测试 | **implemented（单元测试覆盖）** | `tests/test_approval_credentials.py:33-100` 覆盖单次消费、跨 Ticket 拒绝、过期、伪造签名、并发恰好一次和事件哈希链篡改。尚未证明 Immortal 用户目标的端到端流程。 |
| Agent Registry | **partial（目录/心跳）** | `agent_registry.py:25-92, 117-200, 239-282` 保存 Agent 元数据、能力标签、心跳/报告状态和派生在线状态；不保存可执行 callable。注册或心跳不能证明 Agent 真正可执行。 |
| Capability Registry | **metadata only** | `capabilities.py:19-43, 59-96` 明确注册只写能力元数据，不启动程序。 |
| AdapterHub / 执行绑定 | **partial** | `adapter_hub.py:183-211` 有 Commander HMAC grant 和 executor 注册/分发契约，但本轮在源码与测试中未找到默认 executor 注册调用；空注册表执行会报无 executor。另有真实的专用 Worker 路径：`worker.py:805-813` 仅在 `--enable-media` 时挂载 `build_adapter_handlers`，`adapter_handlers.py:15-45` 目前明确实现 FFmpeg handler。不能把所有 Registry Agent 都显示成在线可执行分身。 |
| Dashboard 入口 | **planned（Immortal 专属）** | `ui-prototype/src/App.svelte:136-153, 666-729` 当前 ViewKey/VIEWS 有 Soul、Money、任务、Agent、记忆、知识等视图，没有 Immortal/仙界专属入口。可复用现有 Shell、Soul 视觉和 API client。 |
| 修仙境界/技能系统 | **implemented（Muse 内部创作进度）** | `soul_72_transformations.py:2530-2647` 有九重境界和 72 变 XP，灵力由技能熟练度及工作区创作产物数量派生；明确是 workspace creative milestones，不是用户现实习惯或健康测量。 |
| 现有成长快照 | **implemented（Agent Track only；不可当个人成长账本）** | `soul_72_phase34_studio.py:307-367` 每次星图快照追加新 ID、增加 T68 XP；`soul_72_phase38_studio.py:657-716` 每次境界 checkpoint 追加新 ID、增加 T55 XP。重复调用可继续增加内部修为，因此不能直接把这套分数解释为用户现实成长。 |
| 个人成长事件契约 | **missing** | `progress.py:13-37, 250-278` 是运维进度事件，随机 UUID、没有个人 profile、证据引用、授权、评分规则版本或幂等键；`PhilosophyStore` 可按 source_ref 去重沉淀经验，但不是个人成长事件账本。 |

## 2. 关键判断

### 2.1 身份：MVP 应先明确为本机单用户

Muse 当前有本机 Bearer 会话和 Companion 设备配对，但本轮未发现贯穿个人资料、记忆、目标、任务、成长记录的稳定 user/tenant 主体。审批中的 `user:local-dashboard` 是本机固定身份标签，不是经过账户系统验证的多用户身份。

建议 M1 先明确“本机所有者档案”边界；在真实账号、租户隔离、授权撤回、导出/删除和跨用户访问测试完成前，不开放云同步、多人共享或 SaaS 多租户。

### 2.2 记忆：复用双轨，不让 AI 自动定义用户

用户兴趣、偏好、愿望和道心应进入 User Track 的用户陈述/确认路径。AI 观察到的兴趣只能先成为候选，用户确认后才晋升。Agent Track 继续保存 Muse 自己的创作经验与运行记录。

当前导出能力不足以满足完整数据可携带权；单条软删除也不能替代用户级删除。M1 前必须列清个人数据分布与备份/保留语义。

### 2.3 任务与分身：Commander 可以复用，但执行能力必须逐项验真

Immortal 目标和行动应继续使用现有 Commander + TaskQueue，不增加第二调度器。中高风险执行必须走现有单 Ticket 凭证，不把 `approved=True`、Agent 注册或 UI 点击本身当作充分授权。

数字分身的状态应拆成：已登记、能力元数据存在、执行器已绑定、Provider 当前可用、任务执行成功。只有最后几项均有当前证据时才展示“可执行”。

### 2.4 修仙视觉：复用 72 变外观，不复用其内部修为作为人的成长分

现有九重境界、星图、灵材、神通和年鉴可作为 Muse 世界观与视觉资产；其分数来源是 Muse 工作区创作产物和 Agent Track。个人成长必须从用户确认的真实行动、项目里程碑和可核验证据重新计量。

## 3. M0-B 最小安全实施顺序（建议，尚未执行）

1. **身份边界**：定义稳定的本机所有者档案 ID；所有 Immortal 个人记录显式绑定该档案。保持单用户，不提前引入复杂 SaaS。
2. **个人成长事件账本**：建立领域专用、追加式事件契约，至少包含 `event_id`、唯一 `idempotency_key`、`profile_id`、`actor_kind`、`source_type/source_ref`、证据引用、验证状态、授权引用、规则版本、积分变化、撤销/更正引用和时间戳。总分由事件重算，不直接信任客户端提交的积分。
3. **数据权利**：提供个人数据清单、导出包、删除/撤销流程和可解释保留策略；导出范围至少覆盖 User Track、目标、成长事件及其历史，不能只导出当前 memories。
4. **Commander 接线**：新增 Immortal 任务类型/handler 映射，但仍由唯一 Commander 和现有 TaskQueue 调度；完成事件必须能引用原 Ticket 与真实产物。
5. **分身绑定**：只把已注册且有实际 handler、健康检查和授权的能力显示为可执行；未连接/契约存在/环境缺失必须如实显示。
6. **Dashboard MVP**：新增仙界入口，先实现档案、目标、每日行动、任务状态、用户确认完成、成长时间线；复用现有 Shell、Memory API、Commander API。
7. **测试门槛**：覆盖重复提交幂等、跨档案隔离、AI 推断不能写 User Track、拒绝/休息不扣分、伪造完成证据、撤销与导出删除、审批凭证重放，以及真实 Worker 结果引用。

## 4. 本轮未做的事

- 未读取用户数据库内容、未检查真实用户数据或实际记忆条目。
- 未启动 API、Worker、ComfyUI 或其他本地服务。
- 未运行测试、构建或性能基准；上述测试覆盖来自源码静态阅读，不是本轮执行结果。
- 未修改业务源码、未提交/推送、未安装依赖。
- 本报告是源码级审计，不等于端到端验收。

**M0-A 源码审计结论：可以进入 M0-B 的数据契约与最小接线设计；在个人身份/数据权利和个人成长事件账本补齐前，不应开始大规模 Immortal UI 或商业化开发。**
