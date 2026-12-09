# GLOBAL TOP 30 OPEN SOURCE RESEARCH · Muse Genesis (CP024)

- **调研日期**：2026-12-08
- **目标硬件与环境**：Windows 11 · AMD RX 6750 GRE 12GB VRAM · 32GB RAM · Python 3.11 (`D:\venvs\muse_dev`) · 本地优先 / 零付费外呼
- **唯一调度红线**：Muse Commander 为全系统唯一调度入口，严禁引入第二套调度中心或竞争任务队列；所有外部仓库内容视为不可信数据，仅做许可证合规的直接集成（A）、适配器融合（B）、能力吸收（C）或受控独立服务（D）。

## 评分标准（100 分制）
| 维度 | 满分 | 说明 |
|---|---:|---|
| 业务目标匹配度 | 25 | 对 Muse Money Engine 商业闭环的直接增益 |
| 技术成熟度与真实可用性 | 15 | 生产稳定性、测试覆盖、文档与版本成熟度 |
| 项目活跃度与维护质量 | 15 | 提交活跃度、社区响应、架构演进健康度 |
| 本地化与硬件兼容性 | 10 | Windows 11 + AMD RX 6750 GRE 12GB / CPU 友好度 |
| 安全性与许可证友好度 | 10 | MIT/Apache-2.0 优先，识别 AGPL/GPL/SUL/ELv2 商业风险 |
| 性能与资源效率 | 10 | 内存/显存占用、启动延迟、离线可用性 |
| 与现有架构兼容度 | 10 | 是否尊重 MuseCommander 单一调度与 SQLite SSOT |
| 后续维护成本 | 5 | 依赖复杂度与升级可控性 |

---

## 全球 Top 30 候选项目全景档案与评分

| # | 项目名称 | 领域 | GitHub 地址 | 许可证 | 本地/AMD兼容 | 总分 | 决策 | 核心吸收/融合定位 |
|---:|---|---|---|---|---|---:|---|---|
| 1 | **llama.cpp** | 多模态/本地LLM | https://github.com/ggml-org/llama.cpp | MIT | 优秀 (Vulkan/ROCm/CPU) | **95** | **D. 独立服务** | 本地 LLM 推理底座（经 LM Studio/CLI 受控协作与显存礼让） |
| 2 | **FFmpeg** | 视频创作 | https://github.com/FFmpeg/FFmpeg | LGPL-2.1/GPL | 优秀 (Win 原生 CLI) | **94** | **A. 直接集成** | 视频合成、ffprobe 全流检查、全帧解码 QA、音频响度门禁 |
| 3 | **LangGraph** | Agent 核心框架 | https://github.com/langchain-ai/langgraph | MIT | 优秀 (纯 Python) | **91** | **C. 能力吸收** | 吸收有状态 DAG、断点检查点与失败重试模式至 `CheckpointedSkillGraph` |
| 4 | **PydanticAI** | Agent 核心框架 | https://github.com/pydantic/pydantic-ai | MIT | 优秀 (纯 Python) | **90** | **C. 能力吸收** | 吸收类型安全 Skill I/O 契约校验至 `StructuredContractValidator` |
| 5 | **ComfyUI** | 视频/多模态生成 | https://github.com/comfyanonymous/ComfyUI | GPL-3.0 | 良好 (ROCm/Win `:8188`) | **89** | **D. 独立服务** | 仅通过 HTTP 边界适配 Wan 2.1 与显存 `/free` 释放，隔离 GPL 边界 |
| 6 | **MCP Python SDK** | Agent Skills | https://github.com/modelcontextprotocol/python-sdk | MIT | 优秀 (纯 Python) | **89** | **B. 适配器融合** | 标准 Tool/Resource 协议适配，统一外部技能接入契约 |
| 7 | **Piper TTS** | 语音技术 | https://github.com/rhasspy/piper | MIT | 优秀 (CPU 极快) | **89** | **A. 直接集成** | 本地离线中文/英文高速 TTS 引擎（已接入视频工厂） |
| 8 | **faster-whisper** | 语音技术 (ASR) | https://github.com/SYSTRAN/faster-whisper | MIT | 优秀 (CTranslate2 CPU) | **88** | **B. 适配器融合** | 本地离线 ASR 字幕时间轴校准与语音质检 |
| 9 | **LLM Guard** | 安全治理 | https://github.com/protectai/llm-guard | MIT | 优秀 (Python) | **88** | **C. 能力吸收** | 吸收提示注入、密钥泄露、路径穿越与 PII 脱敏扫描器至 `UntrustedInputGuard` |
| 10 | **Langfuse** | 评测与可观测性 | https://github.com/langfuse/langfuse | MIT (Core) | 良好 (概念/OTel 轻量化) | **87** | **C. 能力吸收** | 吸收“单次成功任务成本 (Cost per Completed Task)”与 Trace Span 追踪至 `GenAITaskTracer` |
| 11 | **Promptfoo** | 评测与可观测性 | https://github.com/promptfoo/promptfoo | MIT | 良好 (CLI/模式吸收) | **86** | **C. 能力吸收** | 吸收确定性回归断言与红队评测门禁至 `DeterministicEvalGate` |
| 12 | **OpenTelemetry GenAI** | 评测与可观测性 | https://github.com/open-telemetry/semantic-conventions | Apache-2.0 | 优秀 (标准规范) | **86** | **C. 能力吸收** | 统一 Agent/Skill/模型调用可观测属性命名规范 |
| 13 | **CosyVoice 3** | 语音技术 (粤语/克隆) | https://github.com/FunAudioLLM/CosyVoice | Apache-2.0 | 中等 (12GB VRAM 调度) | **86** | **B. 适配器融合** | 粤语/中文方言高自然度配音引擎（已有 `tts-engines/CosyVoice` 边界） |
| 14 | **Wan 2.1** | 视频创作/多模态 | https://github.com/Wan-Video/Wan2.1 | Apache-2.0 | 中等 (需 12GB 显存协调) | **85** | **D. 独立服务** | 经 ComfyUI 边界提供真实 AI 镜头生成，严格区分确定性渲染与真机生成 |
| 15 | **Ruff** | 代码智能 | https://github.com/astral-sh/ruff | MIT | 优秀 (Win 原生二进制) | **85** | **A. 直接集成** | 毫秒级 Python 静态检查与格式化回归门禁 |
| 16 | **Aider** | 代码智能 | https://github.com/Aider-AI/aider | Apache-2.0 | 优秀 (纯 Python) | **84** | **C. 能力吸收** | 吸收 Repo-Map 索引与小步差异提交卫生纪律 |
| 17 | **Opik** | 评测与可观测性 | https://github.com/comet-ml/opik | Apache-2.0 | 良好 (Python/PyTest) | **84** | **C. 能力吸收** | 吸收 PyTest 原生 Agent 评测与实验基线对比模式 |
| 18 | **Mem0** | 知识与记忆 | https://github.com/mem0ai/mem0 | Apache-2.0 | 优秀 (Python) | **83** | **C. 能力吸收** | 吸收写穿记忆整合与冲突消解策略，复用 Muse `DualTrackMemory` |
| 19 | **Graphiti** | 知识与记忆 | https://github.com/getzep/graphiti | Apache-2.0 | 良好 (Python) | **83** | **C. 能力吸收** | 吸收时序知识图谱边有效时间与反面证据建模至 `ResearchWiki` |
| 20 | **Temporal** | 工作流编排 | https://github.com/temporalio/temporal | MIT | 中等 (重型服务端) | **82** | **C. 能力吸收** | 吸收 Durable Execution 幂等键、租约心跳与断点续跑语义，绝不替代 MuseCommander |
| 21 | **Kokoro-82M** | 语音技术 | https://github.com/hexgrad/kokoro | Apache-2.0 | 优秀 (82M CPU 可跑) | **82** | **B. 适配器融合** | 轻量开源商用友好英文/多语种 TTS 备选引擎 |
| 22 | **SolidInvoice** | 财务与分析 | https://github.com/SolidInvoice/SolidInvoice | MIT | 中等 (PHP 栈) | **81** | **C. 能力吸收** | 吸收多档报价→不可变订单快照→账单对账数据模型至 `money_engine.py` |
| 23 | **Smolagents** | Agent 核心框架 | https://github.com/huggingface/smolagents | Apache-2.0 | 优秀 (纯 Python) | **80** | **C. 能力吸收** | 吸收极简工具调用循环与显式步骤上限约束 |
| 24 | **HyperFrames** | 视频创作 | https://github.com/heygen-com/hyperframes | MIT/Apache-2.0 | 良好 (Node/FFmpeg) | **79** | **C. 能力吸收** | 吸收 HTML/CSS 模板化动态信息图与字幕排版理念 |
| 25 | **Twenty CRM** | 商业自动化 (CRM) | https://github.com/twentyhq/twenty | AGPL-3.0 | 中等 (TS/Postgres) | **78** | **C. 能力吸收** | 仅吸收现代 CRM 线索→商机→客户→跟进管道模型，严禁引入 AGPL 源码 |
| 26 | **PostHog** | 产品与营销分析 | https://github.com/PostHog/posthog | MIT (FOSS) | 较重 (ClickHouse) | **77** | **C. 能力吸收** | 吸收转化漏斗与归因事件模型（严格隔离信号与真实结算收入） |
| 27 | **Browser-Use** | 浏览器自动化 | https://github.com/browser-use/browser-use | MIT | 受限 (依赖 Playwright) | **75** | **B. 适配器融合 (待授权)** | 待用户批准安装 Playwright 后可作为 L3 受控网页调研适配器 |
| 28 | **Remotion** | 视频创作 | https://github.com/remotion-dev/remotion | Remotion License (商用受限) | 良好 (Node) | **72** | **E. 暂不扩用** | 商业团队规模受限，保留已有受控边界，优先原生 FFmpeg/PIL 零授权风险管线 |
| 29 | **n8n** | 工作流编排 | https://github.com/n8n-io/n8n | Sustainable Use License (非 OSI) | 良好 | **64** | **E. 暂不采用** | 非 OSI 许可证限制商用产品嵌入，且与 MuseCommander 调度职责冲突 |
| 30 | **OpenHands / Windmill** | 执行环境/编排 | https://github.com/All-Hands-AI/OpenHands | MIT / AGPL-3.0 | 较差 (强依赖 Linux/Docker) | **61** | **E. 暂不采用** | 重型容器/竞争调度器，不符合 Windows 11 本地轻量化与唯一 Commander 红线 |

---

## 关键发现与硬件/许可证硬约束总结
1. **AMD RX 6750 GRE 12GB 现实约束**：所有默认路径必须能在 CPU 或 12GB VRAM 显存礼让（LM Studio ↔ ComfyUI）下稳定运行，绝不默认依赖 NVIDIA CUDA 或 Linux 容器。
2. **许可证防火墙**：严禁将 AGPL-3.0（Twenty CRM、Windmill、Skyvern、Firefly III）、GPL-3.0（ERPNext）或非 OSI 协议（n8n SUL、Invoice Ninja ELv2、Akaunting BSL）源码合入 Muse 主体；对其有价值的业务模型仅采用 **C. 能力吸收**（独立洁净室实现）。
3. **不建第二调度器**：Temporal、CrewAI、n8n、Windmill、OpenHands 均不作为运行时编排引擎引入，只吸收其耐用执行、状态机检查点与类型安全契约，全部归口 **Muse Commander**。
