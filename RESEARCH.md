# DemoLab × Muse 融合调研报告

日期：2026-11-29
项目：<MUSE_ROOT>
上游：[google-gemini/demolab](https://github.com/google-gemini/demolab)（main）许可证：上游主项目与两份目标 Skill 均声明 Apache-2.0。下文区分上游事实、Muse 当前代码事实与本轮验证结果。

## 执行摘要

DemoLab 当前提供两份目标 Agent Skill：deep-research 与 gemini-frontend-design。两者均已通过 Skills CLI 安装到 Muse 项目级 .agents/skills/，并由 Muse Runner 的项目 Skill 发现接口按精确名称加载成功。Muse 原有唯一 Commander、声明式插件安全边界、Skillify 人工审批以及现有 Svelte 工作台均可保留；融合采用“Agent Skills 提供方法，Muse Commander 提供权限与任务编排，前端只显示能力状态”的组合，不添加并行调度器或不受信任的代码执行通道。

## 1. 研究方法与边界

按三个互不重叠的方向并行核查：上游仓库/平台清单与技能规范；Muse 后端插件、技能和权限边界；Muse 前端技术栈、入口、布局与设计系统。当前环境没有可调用的专用 research 子代理，因此按 deep-research 的回退规则直接读取 GitHub 原始文件、项目源码及工具实测输出；没有把“并行研究”描述为真实启动了子 Agent。

本报告优先以仓库文件、完整技能正文、工具返回值和可复现命令为依据。代码存在不等于端到端功能已验收；历史进度文档不作为本轮测试证据。

## 2. DemoLab 上游结构

### 2.1 仓库与平台插件

| 来源 | 已核实事实 | 融合意义 |
|---|---|---|
| [README.md](https://github.com/google-gemini/demolab/blob/main/README.md) | 仓库使用 Skills CLI；列出 deep-research、gemini-frontend-design 两个技能，并提供按名称安装方式 | 采用上游 Skills CLI，不复制或重写技能规范 |
| [plugin.json](https://github.com/google-gemini/demolab/blob/main/plugin.json) | name=demolab、displayName=Gemini DemoLab、version=1.1.0、license=Apache-2.0、author Google | 根插件元数据，不代表所有平台都通过同一种插件执行接口加载 |
| [.agents/plugins/marketplace.json](https://github.com/google-gemini/demolab/blob/main/.agents/plugins/marketplace.json) | 本地 marketplace 元数据；版本 1.1.0；安装策略为 on-install | 属于 Agent marketplace 声明，不是 Muse 的可执行插件 |
| [.claude-plugin/marketplace.json](https://github.com/google-gemini/demolab/blob/main/.claude-plugin/marketplace.json) | Claude marketplace 名称、owner 和本地来源声明 | 平台发现/分发元数据 |
| [.claude-plugin/plugin.json](https://github.com/google-gemini/demolab/blob/main/.claude-plugin/plugin.json) | Claude 插件根元数据；技能实际内容仍位于 skills/ | Claude 插件目录不构成 Muse 的运行时接口 |
| [.codex-plugin/plugin.json](https://github.com/google-gemini/demolab/blob/main/.codex-plugin/plugin.json) | Codex 插件元数据并指向 ./skills | 与项目级 .agents/skills 兼容 |
| [.cursor-plugin/plugin.json](https://github.com/google-gemini/demolab/blob/main/.cursor-plugin/plugin.json) | Cursor 插件元数据并指向 ./skills | 可供支持该插件结构的 Cursor 环境识别 |
| [CONTRIBUTING.md](https://github.com/google-gemini/demolab/blob/main/CONTRIBUTING.md) | 新技能采用 skills/<name>/SKILL.md 与 YAML frontmatter；说明技能内容的贡献规则 | Muse 保留原始 AgentSkills 文件格式和来源 |

本轮逐项查询了根目录、skills/、plugin.json、.agents/plugins/、.claude-plugin/、.codex-plugin/、.cursor-plugin/、.github/。没有发现需要把平台 manifest 复制到 Muse plugins/ 后直接执行的通用代码入口；平台目录主要承载 manifest / marketplace 元数据，实际方法内容集中在 skills/*/SKILL.md。上游目录和文件以链接所指仓库 main 分支为来源，随上游更新可能变化。

### 2.2 目标技能：研究流程

来源：[skills/deep-research/SKILL.md](https://github.com/google-gemini/demolab/blob/main/skills/deep-research/SKILL.md)，上游 Blob SHA 840a26b78cb9c270529560fe009b686b91e48b4c。

- YAML 名称 deep-research，Apache-2.0，Google Gemini，版本 1.0.0。
- 先界定研究范围和主题全景；宽泛主题拆为 3–5 个不重叠子问题，研究慢或高思考预算场景限制为 2–3 个。
- 能使用子 Agent 时并行分工；不可用时直接执行研究轨道，不得伪称启动了 Agent。
- 优先核实主来源、原始材料与关键数字；每个轨道最多 8–12 次搜索/工具步骤，并在预算到达后报告缺口而非无限循环。
- 对重要缺口仅做一次定向补查；汇总需带可点击引用、简短结论和未解决事项。

### 2.3 目标技能：前端设计规范

来源：[skills/gemini-frontend-design/SKILL.md](https://github.com/google-gemini/demolab/blob/main/skills/gemini-frontend-design/SKILL.md)，上游 Blob SHA a9dbdc92e08e7ba7dfba3f5cc00b077bf662e357。

- 先从真实产品场景选视觉方向；沿用现有技术框架和设计 token，避免套用通用模板。
- 颜色必须有用途，弱化文本应满足 WCAG AA 4.5:1 对比；强调色与状态色需分工。
- 通常不超过两套字体、三档正文尺寸；正文统一层级，文本行宽不超过约 65ch，避免首屏出现极小文字。
- Dashboard 首屏直接呈现工作内容，不添加营销型全屏 Hero；导航紧凑、品牌标题更醒目。
- 动效以 140–240ms 的明确属性过渡为主，使用 ease-out；不使用 transition: all，尊重 prefers-reduced-motion，不做无意义循环浮动。
- 避免无意义眉题、装饰性徽章、重复卡片套卡片、按钮墙、假 LIVE/SCROLL 和装饰编号；用户可见文案直接清晰。
- 交付前检查桌面首屏、首屏以下内容和 390×844 移动视口，关注导航、碰撞、截断、横向溢出。

## 3. CLI 安装与真实发现验证

本轮在隔离 PSMUX 会话 muse-demolab-fusion 中执行用户指定命令。首次 npx 启动提示需安装 skills@1.9.1；确认后由原 Job 完成，没有并发重发。

| 命令 | 实际输出/结果 |
|---|---|
| npx skills add google-gemini/demolab --list | exit 0；Repository cloned；Found 2 skills：deep-research、gemini-frontend-design |
| npx skills add google-gemini/demolab --skill deep-research | exit 0；Installed 1 skill；复制到 .agents/skills/deep-research |
| npx skills add google-gemini/demolab --skill gemini-frontend-design | exit 0；Installed 1 skill；复制到 .agents/skills/gemini-frontend-design |

两次均选择 Project 范围，CLI 默认目标包括通用 .agents/skills 和 Codex。可选的第三方 find-skills 扩展没有安装。

CLI 同时生成根目录 skills-lock.json（version 2），将两项 Skill 固定到上游提交 6a5e364114af46a31afd64f833a41e3d83271da6。锁文件分别记录 deep-research 的 computedHash abead82a09a66d1cf6c15dd7a3b522307a7c6c9681510330a981522d8ed9fac1，以及 gemini-frontend-design 的 computedHash 9a0cfd9094b4e4c762c4a218b0da34178453004bbf350baef81f3f31800dfd36；这些是 Skills CLI 锁文件中的规范化哈希，区别于安装文件 SHA-256。建议和两个 .agents/skills 目录一起保留并审阅更新。

CLI 安全扫描摘要（这是 CLI 的扫描结果，不是独立安全审计）：deep-research 为 Gen Safe、Socket 0 alerts、Snyk Medium Risk；gemini-frontend-design 为 Gen Safe、Socket 0 alerts、Snyk Low Risk。

安装后读取实际项目文件：
- .agents/skills/deep-research/SKILL.md，21 行；SHA-256 1d4b312b5c028d4525c5060b2e995f4dbd77da58853883c7698cd26c7e274ca4。
- .agents/skills/gemini-frontend-design/SKILL.md，245 行；SHA-256 be65e89f9a69d104b158e033480b4651346850fa9d2a096301a6b6ed6c7d8ee5。

随后以 Muse load_skill 项目级发现接口分别按精确名称加载，两次均返回成功、完整定义、source_scope=project、无名称冲突。加载是只读发现，不会执行技能文本，也不会授予工具或权限。

## 4. Muse 当前代码与技术栈

### 4.1 技术栈

| 层 | 代码来源 | 实际结构 |
|---|---|---|
| 核心应用 | pyproject.toml、src/muse/ | Python ≥3.11；核心依赖轻量，许多模型/媒体能力为可选依赖；大量显式 CLI 入口 |
| 前端 | ui-prototype/package.json、ui-prototype/src/main.ts | Svelte 5、TypeScript 5.9、Vite 7、Tauri 2 API；npm run check/test/build |
| 应用界面 | ui-prototype/src/App.svelte | 约 4,000 行的 API 驱动 Svelte 工作台，包含多个功能组件；使用 5 秒轮询和现有 API client |
| 设计系统 | ui-prototype/src/design/muse.css、bridge.css | 璇玑设计系统：曜石黑、铜金、玉色状态；旧样式桥接覆盖与响应式布局 |
| 专用样式 | ui-prototype/src/value-studio.css、creative-studio.css、cyberpunk.css、workflow.css | 既有局部创作主题；部分颜色、字号和动效规则与主设计 token 分叉 |
| 后端插件 | src/muse/plugin_platform.py、plugins/README.md | 声明式 manifest，风险权限与 Commander Ticket 审批；第三方插件源码不被直接执行 |
| 技能沉淀 | src/muse/skillify.py | 从成功 Agent 运行提出技能候选；确定性评测后由人工批准；技能声明本身无工具权限 |

### 4.2 UI 结构与已有能力

入口从 ui-prototype/src/main.ts 加载全局/历史样式，再挂载 App.svelte；App 引入 design/muse.css 和 design/bridge.css。导航定义位于 App.svelte 的 VIEWS，包括总览、超融合、万象中枢、跨端设备、任务、智能体、记忆、知识、创作、进化、运行时和审查等视图。

系统视图已有“Runner 技能目录”卡片，描述明确写着“只展示技能名称，不在仪表盘执行技能内容”。它通过系统 Dashboard API 显示 Runner 技能名称和来源，不读取技能正文、不调用技能内容。现有 API 类型和 UI 视图说明这是一份只读能力快照。

### 4.3 可对接位置

1. 项目级 AgentSkills 发现：.agents/skills/<name>/SKILL.md 正好符合上游和 CLI 安装目标。Muse Runner 的 load_skill 可以按项目和精确名称加载，已实测两项成功。
2. 研究工作方式：deep-research 可作为 ChatGPT/WebCodex 或兼容 Agent 发起研究时的流程指导；研究任务真正进入 Muse 后，仍应由既有 Commander/TaskQueue 管理权限、状态和执行。
3. 前端实现：gemini-frontend-design 可指导现有 Svelte 页面；通过 App 最后的 design stylesheet 和既有 CSS token 做低风险渐进统一。
4. 技能沉淀：skillify.py 继续负责 Muse 内部由运行证据产生候选技能，DemoLab Skill 继续作为外部方法定义，两条生命周期互不混淆。

## 5. 冲突点与架构决策

| 冲突/风险 | 证据 | 本轮决策 |
|---|---|---|
| 将 Gemini 平台插件直接复制进 Muse plugins/ 并执行 | plugins/README.md、src/muse/plugin_platform.py | 不做。Muse 插件是声明数据，所有执行授权必须经 Commander；DemoLab 的 Skill 是 Agent 指导文本 |
| 将 Skill 当作具有工具权限的 Agent/服务 | src/muse/skillify.py、load_skill 返回说明 | 不做。Skill 只加载指导；实际工具权限来自既有 Host/Runner 授权 |
| 创建第二套技能执行队列/调度器 | AGENTS.md、docs/VISION.md | 不做。Muse Commander 仍为唯一调度/授权中心 |
| 把 UI 技能名显示误作技能正在运行 | App.svelte Runner 技能目录卡片与 API 型别 | 维持只读目录语义；安装完成不等于 UI 能在应用内直接执行 Skill |
| 全盘替换视觉主题 | design/muse.css 现有曜石/铜金/玉色品牌 token 与既有面板 | 不做。保留 Muse 识别度，只统一对比、字体层级、焦点态、动效和局部蓝紫/霓虹主题分叉 |
| 将 deep-research 的 research/browser 子 Agent 视为已存在 | 上游 Skill 自己规定无子代理时直接研究 | 不做。当前工具链可读取来源并直接研究；有明确可用子代理时才并行派发 |

## 6. 融合实施规格

- 保留 Skills CLI 生成的两个原始 Skill 文件和上游 frontmatter。
- README 增加 CLI 更新命令、AgentSkills 兼容条件、WebCodex 精确名称加载方式与安全边界。
- RESEARCH.md 保存本报告；NOTES.md 追加本轮假设、备份和保护策略；TODO.md 追加本次融合的可验收清单。
- UI 使用单一新增 design override 层，沿用既有曜石/铜金/玉色 token；提高正文和弱文本可读性、删掉装饰型局部 eyebrow、明确过渡属性、补齐 reduced-motion 与移动端约束；不改 API、状态流、导航和业务流程。
- 验证项目：技能文件读取与 load_skill；Svelte 类型检查；Node 测试；Vite 生产构建；从零预览启动；桌面和 390×844 视口检查（以真实可用的浏览器/截图工具为准）。

## 7. 未解决事项

- deep-research 是流程指引，未凭本次安装宣称 Muse 后端拥有自动 research sub-agent 集群。无子代理能力时遵循技能要求直接研究。
- Muse 桌面应用内部没有获得任意 Skill 正文的执行入口；Runner 的 Skill 加载与 ChatGPT/兼容 Agent 的 Skill 触发才是当前调用路径。
- CLI 报告了所选择目标兼容的 Agent 名称，但各外部 Agent 客户端是否已刷新缓存/加载最新技能，仍取决于客户端重新扫描或重启；不能从 CLI 完成日志推断每个外部客户端已实测。
