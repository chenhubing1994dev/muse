# Muse 外部平台与多 Agent 设计研究

更新时间：2026-11-02

## 结论摘要

Muse 应保留自有、轻量、可审计的编排核心；把 WorkBuddy、Coze、Gemini API 等视为可选外部能力，不将某个平台当成唯一大脑，也不把会员订阅误认为 API 免费额度。

## 平台观察

### Tencent WorkBuddy

官方资料将 WorkBuddy 定位为具备多步骤任务执行、MCP Server 与 Skills 扩展能力的桌面 Agent 工作台。MCP 可连接外部工具/数据源；文档给出用户级和项目级配置方式。适合先作为“外部执行工作台 / MCP 工具宿主”研究，而不是假设它提供可直接调用的通用模型 API。

- 产品能力说明：https://www.workbuddy.cn/docs/workbuddy/From-Beginner-to-Expert-Guide/Product-Guide
- MCP 指南：https://www.workbuddy.ai/docs/zh/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/MCP-Guide
- 官方站点：https://www.workbuddy.ai/

### Coze

官方 API 文档说明可将 Agent 发布为 API；当前文档列出每个注册用户 30 次免费 API 调用额度，超出后会消耗 Coze tokens。免费额度不是无限调用，也不应自动把超额请求转为付费调用。

- API overview：https://www.coze.com/open/docs/developer_guides/coze_api_overview

### Gemini

必须区分 Gemini Apps 订阅权益与 Gemini Developer API 的计费/配额。Gemini API 有独立 Free Tier，但只开放部分模型和额度；实际 RPM/TPM/RPD 依模型、项目和账户而变，应以 AI Studio 显示的当前限额为准。API 文档也明确 Free Tier 的数据使用条款与 Paid Tier 不同。用户的 Gemini AI Pro 订阅本身不能证明 API 已开通免费额度，也不代表 API 不会收费。

- API pricing：https://ai.google.dev/gemini-api/docs/pricing
- Billing / quota：https://ai.google.dev/gemini-api/docs/billing
- Rate limits：https://ai.google.dev/gemini-api/docs/rate-limits
- Gemini Apps plan limits：https://support.google.com/gemini/answer/16275805

2026-11-30 补充：已为 Google 官方 `google-gemini/gemini-api-cli` 建立可选 Muse adapter（见 `docs/GEMINI_API_CLI_INTEGRATION.md`）。仅接入受限的文本/多模态分析、图片、TTS、音乐、视频、转录及离线模型目录命令；Managed Agents、Files API 等高风险生命周期操作暂不开放。CLI 未安装时登记为 `missing`；发现二进制也不会自动信任。真实调用必须通过二进制 SHA-256 核验、显式云端/付费开关、凭证和单任务审批；本地模型仍优先，配额无法核实时不自动付费 fallback。

2026-12-01 补充：新增 `muse.gemini_api_cli_commander`，通过现有 MuseCommander 提交高风险待审批 Ticket；执行前核验 TaskQueue 中与任务内容匹配的 `human.decision` 事件，并经 AdapterHub 校验绑定 adapter 与 task ID 的 HMAC grant。执行开始/成功/失败写入 TaskQueue 事件流，成功结果沿用 Commander hash-chain receipt。输出仅允许写入 Muse workspace 内的新文件，拒绝覆盖与路径逃逸。该 HMAC 是执行范围凭证，不等于已完成强身份绑定的签名人工审批凭证；旧式 `approved=True` 入口迁移仍需单独完成。

同日修复自主研究经验沉淀：research 与 reflection 记录新增 `execution_provenance`，保留 cycle/run、研究实验、报告和来源引用；symbolic inspiration 仍严格标记为 `symbolic_only`，不冒充事实证据。


2026-12-01 Sidecar / Dashboard 继续打通：muse.gemini_sidecar_api 把 task-token 域与 Dashboard session + CSRF 审批域分开；Status API 增加 POST /v1/gemini/tasks、task detail、pending approvals、CSRF 和 decision 路由，Dashboard OS 的「自动执行」工作流增加 Gemini 审批卡与状态时间线。批准后由 TaskQueue 记录带 payload_hash 的 human.decision 并签发单次 HMAC credential，Commander run_next() 消费后通过 AdapterHub grant 调用 Gemini handler；Sidecar 不直接调用 Adapter。handler 在执行前复算请求和输入文件哈希，并验证 TaskQueue 事件链。

同轮加固 Gemini 适配器：Windows taskkill /T /F / POSIX process-group timeout、symlink/junction/reparse-point 拒绝、输出 staging + O_EXCL 原子发布，禁止覆盖既有文件。新 Sidecar 路径不再使用 approved=True / _approved=True；旧式布尔审批仍存在于其他旧 Provider 路径，尚未全仓迁移。
Commander 的 reviewer 通过后才运行 post-success hook，将已验证产物的路径、SHA-256、模型/命令、输入清单和执行来源写入现有 PhilosophyStore（kind=success, epistemic_status=experience），并写入 gemini.experience_captured 事件；审查拒绝或产物失败不写成功经验。generate/analyze 的 stdout 会被保存为受限大小的本地产物，所有 Commander 创作任务必须指定新输出路径，离线 models 查询不进入审批队列。

重要费用边界：max_cost_usd 被纳入审批哈希和 Dashboard 预览，但 Gemini CLI 未提供可验证的单任务 provider billing cap，故这只是审批声明，不是计费硬限制；真实付费使用前必须在 Google Cloud / AI Studio 另设预算与配额。此轮使用 fake adapter / 本地进程验证，没有安装 CLI、没有联网下载、没有发起 Gemini API 请求。
2026-12-02 补充：task detail 的验收证据由 Commander dispatch-completed 事件（exit_code=0、产物列表一致）与 PhilosophyStore artifact manifest 的大小/SHA-256 复核共同构成；只有两侧一致且成功经验已入库才返回 verified_artifact。新增 cloud-disabled / paid-disabled 即使 Dashboard 已批准也不启动 CLI 的回归测试，以及明确的验收字段测试。

### OpenAI Agents SDK（架构参考）

官方 SDK 的设计概念包括 Agent、Handoff、Guardrail、Session 和 Trace；适合参考专家分工、工具交接、人工审批及可观测性。Muse 当前先采用标准库实现 provider-neutral 核心，避免在验证需求前引入额外依赖。

- Agents SDK：https://developers.openai.com/api/docs/guides/agents/sdk
- Orchestration overview：https://developers.openai.com/tracks/building-agents
- Tracing：https://developers.openai.com/api/docs/guides/agents/integrations-observability
- Human review：https://developers.openai.com/api/docs/guides/agents/guardrails-approvals

## 对 Muse 的设计决定

1. 编排内核与模型/Agent 平台解耦；每个适配器声明能力、费用模式、速率限制、数据边界与超时。
2. free_only 是硬性策略：配额不明、无法读取剩余额度、免费额度耗尽、账户需要付费升级时，一律停止该适配器，不自动 fallback 到付费模型。
3. 先接 MCP/本地工作台这类有明确工具边界的入口；模型 API adapter 独立实现，避免将桌面 Agent 产品误当成模型 API。
4. 默认只发送用户明确授权的任务摘要，不上传本地记忆库、个人文件或项目资料；真实云端 smoke test 需单独批准。
5. DeepSeek 相关 Agent 产品名称尚未核实，不以语音转写猜测的名称配置 provider。

