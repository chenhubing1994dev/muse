# Muse 源码分级收敛地图（SOURCE_TIER_MAP）

> 生成日期：2026-12-11 · 基于全仓 AST 导入图谱（`src/muse/`、`tests/`、`scripts/`）自动盘点，不破坏既有模块导入路径。

## 分级总览

| 层级 | 定位 | 模块数 | 治理策略 |
| :--- | :--- | ---: | :--- |
| **Tier 0** | 核心内核与高扇入中枢（被 ≥8 模块引用，或 ≥4 引用且为 CLI/脚本入口） | 52 | 强契约、变更必跑核心回归与性能守卫 |
| **Tier 1** | 活跃业务子系统（视频工厂、研究图谱、意识循环、商业引擎、控制台 API） | 147 | 按业务域维护、禁止循环依赖与重复造轮 |
| **Tier 2** | 适配器、外部桥接、辅助工具与独立 CLI | 213 | 保持薄封装、遵循 fail-closed 边界 |
| **Tier 3** | 零内部/测试/脚本直接导入的孤立或实验候选模块 | 7 | 下一阶段优先核验合并或归档，避免继续扩张 |

## Tier 0：核心内核与高扇入中枢（按内部引用数排序）

| 模块 | 文件路径 | 行数 | 内部引用 | 测试引用 | 脚本引用 |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `muse.task_queue` | `src/muse/task_queue.py` | 1073 | 59 | 74 | 5 |
| `muse.error_journal` | `src/muse/error_journal.py` | 101 | 47 | 1 | 1 |
| `muse.research_knowledge` | `src/muse/research_knowledge.py` | 1096 | 41 | 43 | 8 |
| `muse.initiative_engine` | `src/muse/initiative_engine.py` | 1066 | 34 | 31 | 4 |
| `muse.improvement` | `src/muse/improvement.py` | 885 | 24 | 15 | 1 |
| `muse.process_utils` | `src/muse/process_utils.py` | 61 | 21 | 1 | 0 |
| `muse.media` | `src/muse/media.py` | 342 | 20 | 10 | 14 |
| `muse.philosophy` | `src/muse/philosophy.py` | 172 | 20 | 10 | 0 |
| `muse.capabilities` | `src/muse/capabilities.py` | 664 | 19 | 20 | 2 |
| `muse.model_client` | `src/muse/model_client.py` | 195 | 19 | 4 | 2 |
| `muse.progress` | `src/muse/progress.py` | 349 | 19 | 16 | 2 |
| `muse.memory` | `src/muse/memory.py` | 645 | 18 | 23 | 3 |
| `muse.ruflo_adapter` | `src/muse/ruflo_adapter.py` | 327 | 17 | 2 | 1 |
| `muse.video_product_builder` | `src/muse/video_product_builder.py` | 901 | 16 | 16 | 10 |
| `muse.commander_planner` | `src/muse/commander_planner.py` | 436 | 14 | 15 | 1 |
| `muse.muse_commander` | `src/muse/muse_commander.py` | 832 | 13 | 13 | 2 |
| `muse.commander_gate` | `src/muse/commander_gate.py` | 195 | 12 | 8 | 1 |
| `muse.gpu_resources` | `src/muse/gpu_resources.py` | 684 | 12 | 10 | 0 |
| `muse.model_call_context` | `src/muse/model_call_context.py` | 125 | 12 | 11 | 0 |
| `muse.resource_governor` | `src/muse/resource_governor.py` | 451 | 12 | 7 | 1 |
| `muse.commander_routes` | `src/muse/commander_routes.py` | 912 | 11 | 7 | 1 |
| `muse.research_fetch` | `src/muse/research_fetch.py` | 434 | 11 | 6 | 2 |
| `muse.review_gate` | `src/muse/review_gate.py` | 227 | 11 | 6 | 3 |
| `muse.agent_registry` | `src/muse/agent_registry.py` | 473 | 10 | 10 | 0 |
| `muse.artifact_evidence` | `src/muse/artifact_evidence.py` | 153 | 10 | 1 | 0 |
| `muse.business_opportunities` | `src/muse/business_opportunities.py` | 624 | 10 | 6 | 0 |
| `muse.local_planner` | `src/muse/local_planner.py` | 125 | 10 | 1 | 0 |
| `muse.cantonese_tts` | `src/muse/cantonese_tts.py` | 633 | 9 | 5 | 0 |
| `muse.hashing` | `src/muse/hashing.py` | 18 | 9 | 2 | 0 |
| `muse.one_click_video` | `src/muse/one_click_video.py` | 527 | 9 | 25 | 0 |
| `muse.cantonese_asr` | `src/muse/cantonese_asr.py` | 343 | 8 | 2 | 2 |
| `muse.dual_track_memory` | `src/muse/dual_track_memory.py` | 156 | 8 | 4 | 1 |
| `muse.revenue_ledger` | `src/muse/revenue_ledger.py` | 380 | 8 | 6 | 1 |
| `muse.unified_runtime` | `src/muse/unified_runtime.py` | 1060 | 8 | 7 | 1 |
| `muse.video_engines` | `src/muse/video_engines.py` | 430 | 8 | 2 | 2 |
| `muse.video_qa` | `src/muse/video_qa.py` | 521 | 8 | 1 | 10 |
| `muse.video_workflow` | `src/muse/video_workflow.py` | 184 | 8 | 1 | 0 |
| `muse.audit` | `src/muse/audit.py` | 154 | 7 | 4 | 1 |
| `muse.commercial_workflows` | `src/muse/commercial_workflows.py` | 867 | 7 | 3 | 0 |
| `muse.evolution_guard` | `src/muse/evolution_guard.py` | 425 | 6 | 2 | 2 |
| `muse.lease_recovery` | `src/muse/lease_recovery.py` | 390 | 6 | 3 | 0 |
| `muse.product_builder` | `src/muse/product_builder.py` | 882 | 6 | 5 | 1 |
| `muse.research` | `src/muse/research.py` | 543 | 6 | 2 | 0 |
| `muse.reviewer_attestation` | `src/muse/reviewer_attestation.py` | 609 | 6 | 5 | 2 |
| `muse.video_studio` | `src/muse/video_studio.py` | 754 | 6 | 4 | 0 |
| `muse.inspiration` | `src/muse/inspiration.py` | 1123 | 5 | 2 | 0 |
| `muse.status_api` | `src/muse/status_api.py` | 1061 | 5 | 35 | 5 |
| `muse.plugin_platform` | `src/muse/plugin_platform.py` | 1066 | 4 | 4 | 1 |
| `muse.software_crafting` | `src/muse/software_crafting.py` | 1192 | 4 | 3 | 0 |
| `muse.value_forge` | `src/muse/value_forge.py` | 405 | 4 | 1 | 0 |
| `muse.video_publish_package` | `src/muse/video_publish_package.py` | 933 | 4 | 5 | 4 |
| `muse.video_task_worker` | `src/muse/video_task_worker.py` | 1175 | 4 | 6 | 1 |

## Tier 3：零直接导入候选收敛清单（优先评估去重 / 归档）

| 模块 | 文件路径 | 行数 |
| :--- | :--- | ---: |
| `muse.opportunity_radar.collectors` | `src/muse/opportunity_radar/collectors.py` | 1156 |
| `muse.opportunity_radar.classifier_scorer` | `src/muse/opportunity_radar/classifier_scorer.py` | 579 |
| `muse.opportunity_radar` | `src/muse/opportunity_radar/__init__.py` | 29 |
| `muse.interfaces` | `src/muse/interfaces.py` | 26 |
| `muse.opportunity_radar.source_hints` | `src/muse/opportunity_radar/source_hints.py` | 25 |
| `muse.video_adapters.base` | `src/muse/video_adapters/base.py` | 16 |
| `muse.video_adapters` | `src/muse/video_adapters/__init__.py` | 6 |
