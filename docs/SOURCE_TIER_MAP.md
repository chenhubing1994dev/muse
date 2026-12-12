# Muse 源码分级收敛地图（SOURCE_TIER_MAP）

> 生成日期：2026-12-12 · 基于全仓 AST 导入图谱（`src/muse/` 共 483 个子模块，联动 `tests/`、`scripts/` 与 `pyproject.toml` CLI 入口）自动盘点，不破坏既有模块导入路径。

## 分级总览

| 层级 | 定位 | 模块数 | 治理策略 |
| :--- | :--- | ---: | :--- |
| **Tier 0** | 核心内核与高扇入中枢（被 ≥8 模块引用，或 ≥4 引用且为 CLI/脚本入口） | 64 | 强契约、变更必跑核心回归与性能守卫 |
| **Tier 1** | 活跃业务子系统（视频工厂、研究图谱、意识循环、商业引擎、控制台 API、Creator Studio） | 237 | 按业务域维护、禁止循环依赖与重复造轮 |
| **Tier 2** | 适配器、外部桥接、辅助工具与独立 CLI（含 `muse.__main__`） | 176 | 保持薄封装、遵循 fail-closed 边界 |
| **Tier 3** | 零内部/测试/脚本直接导入的孤立或实验候选模块 | 6 | 下一阶段优先核验合并或归档，避免继续扩张 |

## Tier 0：核心内核与高扇入中枢（按内部引用数排序）

| 模块 | 文件路径 | 行数 | 内部引用 | 测试引用 | 脚本引用 |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `muse.error_journal` | `src/muse/error_journal.py` | 100 | 89 | 1 | 1 |
| `muse.hashing` | `src/muse/hashing.py` | 17 | 69 | 8 | 0 |
| `muse.task_queue` | `src/muse/task_queue.py` | 1072 | 59 | 74 | 5 |
| `muse.research_knowledge` | `src/muse/research_knowledge.py` | 1095 | 41 | 43 | 8 |
| `muse.initiative_engine` | `src/muse/initiative_engine.py` | 1065 | 34 | 31 | 4 |
| `muse.improvement` | `src/muse/improvement.py` | 884 | 24 | 15 | 1 |
| `muse.process_utils` | `src/muse/process_utils.py` | 60 | 21 | 1 | 0 |
| `muse.media` | `src/muse/media.py` | 341 | 20 | 10 | 14 |
| `muse.philosophy` | `src/muse/philosophy.py` | 171 | 20 | 10 | 0 |
| `muse.capabilities` | `src/muse/capabilities.py` | 663 | 19 | 20 | 2 |
| `muse.model_client` | `src/muse/model_client.py` | 194 | 19 | 4 | 2 |
| `muse.progress` | `src/muse/progress.py` | 348 | 19 | 16 | 2 |
| `muse.memory` | `src/muse/memory.py` | 644 | 18 | 23 | 3 |
| `muse.ruflo_adapter` | `src/muse/ruflo_adapter.py` | 326 | 17 | 2 | 1 |
| `muse.video_product_builder` | `src/muse/video_product_builder.py` | 900 | 16 | 16 | 10 |
| `muse.commander_planner` | `src/muse/commander_planner.py` | 435 | 14 | 15 | 1 |
| `muse.creative_cover_studio` | `src/muse/creative_cover_studio.py` | 744 | 13 | 1 | 0 |
| `muse.muse_commander` | `src/muse/muse_commander.py` | 831 | 13 | 13 | 2 |
| `muse.commander_gate` | `src/muse/commander_gate.py` | 194 | 12 | 8 | 1 |
| `muse.gpu_resources` | `src/muse/gpu_resources.py` | 683 | 12 | 10 | 0 |
| `muse.model_call_context` | `src/muse/model_call_context.py` | 124 | 12 | 11 | 0 |
| `muse.resource_governor` | `src/muse/resource_governor.py` | 450 | 12 | 7 | 1 |
| `muse.commander_routes` | `src/muse/commander_routes.py` | 911 | 11 | 7 | 1 |
| `muse.research_fetch` | `src/muse/research_fetch.py` | 433 | 11 | 6 | 2 |
| `muse.review_gate` | `src/muse/review_gate.py` | 227 | 11 | 6 | 3 |
| `muse.agent_registry` | `src/muse/agent_registry.py` | 472 | 10 | 10 | 0 |
| `muse.artifact_evidence` | `src/muse/artifact_evidence.py` | 152 | 10 | 1 | 0 |
| `muse.business_opportunities` | `src/muse/business_opportunities.py` | 623 | 10 | 6 | 0 |
| `muse.local_planner` | `src/muse/local_planner.py` | 124 | 10 | 1 | 0 |
| `muse.cantonese_copy_director` | `src/muse/cantonese_copy_director.py` | 1192 | 9 | 1 | 0 |
| `muse.cantonese_tts` | `src/muse/cantonese_tts.py` | 632 | 9 | 5 | 0 |
| `muse.one_click_video` | `src/muse/one_click_video.py` | 526 | 9 | 25 | 0 |
| `muse.cantonese_asr` | `src/muse/cantonese_asr.py` | 342 | 8 | 2 | 2 |
| `muse.dual_track_memory` | `src/muse/dual_track_memory.py` | 155 | 8 | 4 | 1 |
| `muse.revenue_ledger` | `src/muse/revenue_ledger.py` | 379 | 8 | 6 | 1 |
| `muse.unified_runtime` | `src/muse/unified_runtime.py` | 1059 | 8 | 7 | 1 |
| `muse.video_engines` | `src/muse/video_engines.py` | 429 | 8 | 2 | 2 |
| `muse.video_qa` | `src/muse/video_qa.py` | 520 | 8 | 1 | 10 |
| `muse.video_workflow` | `src/muse/video_workflow.py` | 183 | 8 | 1 | 0 |
| `muse.audit` | `src/muse/audit.py` | 153 | 7 | 4 | 1 |
| `muse.experiment_bridge` | `src/muse/experiment_bridge.py` | 338 | 7 | 5 | 1 |
| `muse.research_wiki` | `src/muse/research_wiki.py` | 556 | 7 | 5 | 2 |
| `muse.wan_video` | `src/muse/wan_video.py` | 693 | 7 | 3 | 2 |
| `muse.conversations` | `src/muse/conversations.py` | 85 | 6 | 6 | 2 |
| `muse.evolution_guard` | `src/muse/evolution_guard.py` | 424 | 6 | 2 | 2 |
| `muse.product_builder` | `src/muse/product_builder.py` | 881 | 6 | 5 | 1 |
| `muse.research` | `src/muse/research.py` | 542 | 6 | 2 | 0 |
| `muse.reviewer_attestation` | `src/muse/reviewer_attestation.py` | 608 | 6 | 5 | 2 |
| `muse.video_studio` | `src/muse/video_studio.py` | 753 | 6 | 4 | 0 |
| `muse.epistemics` | `src/muse/epistemics.py` | 220 | 5 | 1 | 1 |
| `muse.inspiration` | `src/muse/inspiration.py` | 1122 | 5 | 2 | 0 |
| `muse.status_api` | `src/muse/status_api.py` | 1060 | 5 | 35 | 5 |
| `muse.video_hyperfusion_engine` | `src/muse/video_hyperfusion_engine.py` | 1114 | 5 | 3 | 2 |
| `muse.metaphysics_label` | `src/muse/metaphysics_label.py` | 213 | 4 | 2 | 1 |
| `muse.plugin_platform` | `src/muse/plugin_platform.py` | 1065 | 4 | 4 | 1 |
| `muse.software_crafting` | `src/muse/software_crafting.py` | 1191 | 4 | 3 | 0 |
| `muse.subtitle_review` | `src/muse/subtitle_review.py` | 298 | 4 | 2 | 2 |
| `muse.unit_economics` | `src/muse/unit_economics.py` | 158 | 4 | 2 | 1 |
| `muse.usage_ledger` | `src/muse/usage_ledger.py` | 306 | 4 | 14 | 1 |
| `muse.value_forge` | `src/muse/value_forge.py` | 404 | 4 | 1 | 0 |
| `muse.video_audio_mix` | `src/muse/video_audio_mix.py` | 533 | 4 | 5 | 1 |
| `muse.video_publish_package` | `src/muse/video_publish_package.py` | 932 | 4 | 5 | 4 |
| `muse.video_task_worker` | `src/muse/video_task_worker.py` | 1175 | 4 | 6 | 1 |
| `muse.xuanshu_fusion` | `src/muse/xuanshu_fusion.py` | 123 | 4 | 4 | 1 |

## Tier 3：零直接导入候选收敛清单（优先评估去重 / 归档）

| 模块 | 文件路径 | 行数 |
| :--- | :--- | ---: |
| `muse.opportunity_radar.collectors` | `src/muse/opportunity_radar/collectors.py` | 1155 |
| `muse.opportunity_radar.classifier_scorer` | `src/muse/opportunity_radar/classifier_scorer.py` | 578 |
| `muse.genesis_cpu_bench` | `src/muse/genesis_cpu_bench.py` | 82 |
| `muse.opportunity_radar` | `src/muse/opportunity_radar/__init__.py` | 28 |
| `muse.interfaces` | `src/muse/interfaces.py` | 25 |
| `muse.video_adapters` | `src/muse/video_adapters/__init__.py` | 5 |
