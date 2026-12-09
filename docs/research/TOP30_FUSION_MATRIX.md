# TOP 30 FUSION MATRIX · Muse Genesis (CP024–CP026)

本矩阵记录全球 Top 30 开源候选项目的最终融合决策、吸收能力、Muse 落盘代码路径、许可证边界、测试证据与后续维护策略。

| # | 项目 | 决策 | 许可证 | 吸收/融合能力 | Muse 代码/配置路径 | 依赖/边界说明 | 测试证据 | 维护策略 |
|---:|---|---|---|---|---|---|---|---|
| 1 | llama.cpp | D. 独立服务 | MIT | 本地 GGUF/LLM 推理与显存管理 | `src/muse/model_service.py`, `src/muse/gpu_resources.py` | 经 LM Studio HTTP `:1234` 边界调用，不启停用户服务 | `tests/test_wan_video.py` | 跟随 LM Studio 稳定版，仅在基准收益显著时升级 |
| 2 | FFmpeg | A. 直接集成 | LGPL/GPL (CLI) | 视频合成、ffprobe、全帧解码、响度门禁 | `src/muse/ffmpeg_skill.py`, `src/muse/video_qa.py`, `src/muse/video_audio_mix.py` | 进程级子命令调用（无动态链接污染） | `tests/test_ffmpeg_skill.py`, `tests/test_video_qa.py` | 锁定系统 PATH FFmpeg 版本，保持参数向后兼容 |
| 3 | LangGraph | C. 能力吸收 | MIT | 有状态 DAG 技能链、检查点持久化、失败重试 | `src/muse/skill_registry.py` (`CheckpointedSkillGraph`) | 纯 Python 洁净室实现，受 MuseCommander 统一调度 | `tests/test_cp024_money_engine.py` | 随 Muse SkillRegistry 演进维护 |
| 4 | PydanticAI | C. 能力吸收 | MIT | 强类型 Skill I/O 契约校验器 | `src/muse/skill_registry.py` (`StructuredContractValidator`) | 零新增第三方依赖，纯标准库强校验 | `tests/test_cp024_money_engine.py` | 与 Skill Schema 版本同步维护 |
| 5 | ComfyUI | D. 独立服务 | GPL-3.0 | Wan 2.1 图生/文生视频与 `/free` 显存释放 | `src/muse/wan_video.py`, `src/muse/video_comfy_wan_bridge.py` | 严格 HTTP 进程边界隔离 GPL，人工门禁启停 | `tests/test_wan_video.py` | 保持只读探测与人工授权启动策略 |
| 6 | MCP Python SDK | B. 适配器融合 | MIT | 工具/资源标准契约映射 | `src/muse/skill_registry.py` (`SkillContract.to_mcp_tool_schema`) | 契约兼容输出，无需额外常驻服务 | `tests/test_cp024_money_engine.py` | 跟踪 MCP JSON Schema 稳定字段 |
| 7 | Piper TTS | A. 直接集成 | MIT | 本地 CPU 普通话/英文离线语音合成 | `src/muse/video_tts_local.py`, `src/muse/one_click_video.py` | 已有本地二进制与 ONNX 模型 | `tests/test_video_tts_adapter_routing.py` | 冻结可用语音包版本 |
| 8 | faster-whisper | B. 适配器融合 | MIT | 本地 CPU ASR 字幕校验接口 | `src/muse/skill_registry.py` (`skill.voice.asr_verify` 契约) | 可选本地适配器，缺失时诚实降级不伪造 | `tests/test_cp024_money_engine.py` | 按需启用，不强制安装 |
| 9 | LLM Guard | C. 能力吸收 | MIT | 提示注入、密钥泄露、PII、路径穿越扫描 | `src/muse/skill_registry.py` (`UntrustedInputGuard`) | 确定性规则引擎，无外部模型调用 | `tests/test_cp024_money_engine.py` | 持续扩充规则集与回归用例 |
| 10 | Langfuse | C. 能力吸收 | MIT | 单任务成功成本 (Cost per Completed Task) 与 Span 追踪 | `src/muse/skill_registry.py` (`GenAITaskTracer`) | 本地 SQLite/JSONL 落盘，零数据外传 | `tests/test_cp024_money_engine.py` | 与 `usage_ledger.py` 口径对齐 |
| 11 | Promptfoo | C. 能力吸收 | MIT | 交付前确定性断言与回归评测门禁 | `src/muse/skill_registry.py` (`DeterministicEvalGate`) | 纯 Python 确定性断言引擎 | `tests/test_cp024_money_engine.py` | 纳入每次里程碑回归测试 |
| 12 | OpenTelemetry GenAI | C. 能力吸收 | Apache-2.0 | 标准化 `gen_ai.*` 追踪属性命名 | `src/muse/skill_registry.py` (`GenAITaskTracer`) | 规范兼容，未来可无痛对接任意 OTel Collector | `tests/test_cp024_money_engine.py` | 跟随 OTel GenAI 稳定字段 |
| 13 | CosyVoice 3 | B. 适配器融合 | Apache-2.0 | 粤语/方言高表现力语音合成 | `tts-engines/CosyVoice` (已有保护目录) + `src/muse/video_tts_local.py` | 保留原目录不动，经适配器按需调用 | `tests/test_video_tts_adapter_routing.py` | 保持现有本地目录零破坏 |
| 14 | Wan 2.1 | D. 独立服务 | Apache-2.0 | 真实 AI 视频镜头生成 | `src/muse/wan_video.py`, `src/muse/video_production_templates.py` | 严格区分 `wan21` 真机与 `pil` 确定性渲染 | `tests/test_ckpt020_wan_factory_delivery_nsis.py` | 遵守 12GB VRAM 礼让协议 |
| 15 | Ruff | A. 直接集成 | MIT | 静态代码检查与格式化门禁 | `pyproject.toml`, `scripts/run_all_checks.py` | 开发环境本地工具 | `scripts/run_all_checks.py` | 定期同步规则 |
| 16 | Aider | C. 能力吸收 | Apache-2.0 | 小步差异修改与备份校验工程纪律 | `.muse-backups/` + `MANIFEST.json` SHA-256 流程 | 流程级吸收 | 本轮备份清单校验 | 长期作为研发规范 |
| 17 | Opik | C. 能力吸收 | Apache-2.0 | PyTest 原生实验基线对比与晋级校验 | `src/muse/money_engine.py` (`run_autopilot_cycle`) + `src/muse/improvement.py` | 复用 `ImprovementStore`，禁止自批 | `tests/test_cp024_money_engine.py` | 保持独立评审门禁 |
| 18 | Mem0 | C. 能力吸收 | Apache-2.0 | 写穿记忆整合与来源标注 | `src/muse/philosophy.py`, `src/muse/dual_track_memory.py` | 复用现有单源记忆库，不新建重复 DB | `tests/test_cp024_money_engine.py` | 保持双轨隔离红线 |
| 19 | Graphiti | C. 能力吸收 | Apache-2.0 | 时序知识边与反面证据记录 | `src/muse/research_wiki.py`, `src/muse/commercial_autonomy.py` | 复用既有 `ResearchWiki` | `tests/test_ckpt023_commercial_autonomy.py` | 保持事实/推断/假设严格分层 |
| 20 | Temporal | C. 能力吸收 | MIT | 幂等键、状态机流转、断点恢复语义 | `src/muse/muse_commander.py`, `src/muse/money_engine.py` | 不引入 Temporal Server，纯模式吸收 | `tests/test_cp024_money_engine.py` | 保持 MuseCommander 唯一调度 |
| 21 | Kokoro-82M | B. 适配器融合 | Apache-2.0 | 轻量商用友好英文 TTS 备选 | `src/muse/skill_registry.py` (`skill.voice.tts_synthesize` 后端枚举) | 零强制下载，未安装时明确标注 `missing` | `tests/test_cp024_money_engine.py` | 待需英文出海产品时按需引入 |
| 22 | SolidInvoice | C. 能力吸收 | MIT | 多档报价→不可变订单快照→账单对账 | `src/muse/money_engine.py` (`QuoteEngine`, `OrderEngine`) | 纯 Python + SQLite 实现，复用 `RevenueLedger` | `tests/test_cp024_money_engine.py` | 核心商业引擎持续演进 |
| 23 | Smolagents | C. 能力吸收 | Apache-2.0 | 极简步骤上限与受控工具执行循环 | `src/muse/skill_registry.py` (`CheckpointedSkillGraph`) | 强制 `max_steps` 与超时保护 | `tests/test_cp024_money_engine.py` | 防止失控循环 |
| 24 | HyperFrames | C. 能力吸收 | MIT/Apache-2.0 | 模板化分镜与字幕排版规格 | `src/muse/video_plate_renderer.py`, `src/muse/video_production_templates.py` | 保持本地 FFmpeg/PIL 零浏览器依赖路径 | `tests/test_video_compose_quality.py` | 持续优化排版模板 |
| 25 | Twenty CRM | C. 能力吸收 | AGPL-3.0 (未引入源码) | 线索→客户→跟进→阶段管道数据模型 | `src/muse/money_engine.py` (`CRM` 表与服务) | 洁净室独立 SQLite 实现，零 AGPL 代码 | `tests/test_cp024_money_engine.py` | 严格保护客户隐私与草稿边界 |
| 26 | PostHog | C. 能力吸收 | MIT (FOSS) | 漏斗信号与转化归因模型 | `src/muse/commerce_attribution.py`, `src/muse/money_engine.py` | 信号永不计入已结算收入 | `tests/test_revenue_ledger.py`, `tests/test_cp024_money_engine.py` | 与 `RevenueLedger` 保持强一致 |
| 27 | Browser-Use | B. 待授权 | MIT | 自动化网页调研（需 Playwright） | `docs/research/TOP30_FUSION_MATRIX.md` (状态 `BLOCKED`) | 遵守红线 #7：未获用户批准不安装 Playwright | N/A (`BLOCKED`) | 获批后经 L3 审批接入 |
| 28 | Remotion | E. 暂不扩用 | Remotion License | 已有受控渲染边界 | 既有配置保持不变 | 商用授权随团队规模受限 | 既有回归 | 优先 FFmpeg/PIL 零授权风险方案 |
| 29 | n8n | E. 暂不采用 | SUL (非 OSI) | 不采用 | 无 | 非 OSI 许可且与 Commander 冲突 | N/A | 长期排除 |
| 30 | OpenHands / Windmill | E. 暂不采用 | MIT / AGPL-3.0 | 不采用 | 无 | 重型 Linux/Docker 依赖且冲突调度中心 | N/A | 长期排除 |

## CP026 第一批实际落地融合清单（已编码 & 测试覆盖）
1. **PydanticAI 模式 → `StructuredContractValidator`** (`src/muse/skill_registry.py`)
2. **LangGraph + Temporal + Smolagents 模式 → `CheckpointedSkillGraph`** (`src/muse/skill_registry.py`)
3. **Langfuse + OpenTelemetry GenAI 模式 → `GenAITaskTracer`** (`src/muse/skill_registry.py`)
4. **LLM Guard 模式 → `UntrustedInputGuard`** (`src/muse/skill_registry.py`)
5. **Promptfoo + Opik 模式 → `DeterministicEvalGate`** (`src/muse/skill_registry.py`)
6. **Twenty CRM + SolidInvoice + PostHog 模式 → `MoneyEngine`** (`src/muse/money_engine.py`)
