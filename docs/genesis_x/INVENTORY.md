# Muse Genesis Evolution X — Phase 0 能力盘点（INVENTORY）

- 盘点日期：2026-12-10
- 工作区：`D:\AI AGENT\Muse-genesis`（分支 `genesis-x`，基线 `HEAD = 8cc331b7df35772cdadfa3e5d5c320027b2ad226`）
- 原则：仅依据当前源码与本轮隔离实测结果记录；文档规划不计入已实现。

## 1. 核心进化与治理能力矩阵

| 能力域 | 文件:关键符号 | 接线状态 | 证据与现状说明 |
|---|---|---|---|
| **唯一总调度中枢** | `src/muse/muse_commander.py`: `MuseCommander`, `submit_goal`, `approve`, `drain_plan`, `objective_reviewer` | 已接通 | 组合 `TaskQueue`、`SafetyController`、`IndependentReviewGate`、`UsageLedger`、`AdapterHub`、`resource_governor`；为唯一权威调度面。 |
| **持久化任务队列与审批凭证** | `src/muse/task_queue.py`: `TaskQueue`, `issue_approval_credential`, `consume_approval_credential`, `approval_credentials` 表 | 已接通（缺 L2 策略授权） | 支持 SQLite WAL、租约/心跳/fencing、哈希链事件、HMAC 单次短时审批凭证（`ttl_seconds` 1–900s，`scope="single_task_dispatch"`，可选绑定 `payload_hash`）。**缺口**：尚未支持时间/预算/范围受限的 L2 批量实验策略授权。 |
| **能力缺口信号扫描（雷达）** | `src/muse/capability_radar.py`: `scan_capabilities`, `_SIGNAL_SPECS` | 已接通（仅产出提案，未自动进闭环） | 聚合 `TaskQueue`、`ProgressEventStore`、`ImprovementStore` 反馈与视频失败统计，按去噪/脱敏计数向 `ImprovementStore` 写入排序提案。**缺口**：未与“提案 → 审批 → Ticket → 执行 → 复盘 → 下一轮”串成统一持续循环。 |
| **改进提案与验证升级账本** | `src/muse/improvement.py`: `ImprovementStore`, `create_proposal`, `add_source`, `review_source`, `approve`, `validate_and_promote` | 已接通 | 强制 `proposed → researching → ready_for_review → approved → implemented / rolled_back` 状态机；`validate_and_promote()` 强制比对 `ExperimentBridge` 同环境基线/候选测试与 SHA-256 指纹、拒绝 `tests_run` 缩水与非零失败、调用 `IndependentReviewGate`。 |
| **补丁规划器** | `src/muse/improvement_patch_planner.py`: `ImprovementPatchPlanner` | 已接通（局部） | 将已批准提案转化为受限 `.py` 文件范围的精确文本替换预览与审批 Ticket；模型不可直接写文件或审批。 |
| **受控代码进化执行器** | `src/muse/evolution_executor.py`: `ApprovedCodeChangeTicketHandler`, `ApprovedCodeChangeExecutor`, `build_isolated_unittest_adapter`, `run_feedback_research_experiment` | 已接通（仅限 `.py` 与旧 `_approved` 元数据） | 具备 `expected_sha256` TOCTOU 复检、原子写（`os.replace`）、`EvolutionJournal` 崩溃恢复、并发修改冲突检测即停回滚（`_rollback` preflight）、调用 `validate_and_promote()`。**缺口**：① `ApprovedCodeChangeTicketHandler` 仍检查 `payload["_approved"] is True` + `human.decision`，未强制接入 `consume_approval_credential()` 与 diff SHA-256 绑定；② 仅支持 `.py`，尚不支持 Rust/配置等文件。 |
| **受保护面、签名门禁与版本回滚账本** | `src/muse/evolution_guard.py`: `PROTECTED_SURFACES`, `GATE_DISABLING_TOKENS`, `enforce_protected_surfaces`, `PatchSignatureGate`, `EvolutionVersionLedger` | 已接通（可选注入） | 硬编码保护宪章、红线、审批门、信任库、审计日志、熔断器、资源限制、插件隔离与密钥路径；支持 Ed25519 补丁清单签名与版本号全量回滚。**缺口**：`ApprovedCodeChangeExecutor` 中 `require_signed_patches` 默认 `False`，需在 Evolution X 闭环中明确启用策略。 |
| **进化事务崩溃恢复日志** | `src/muse/evolution_journal.py`: `EvolutionJournal` | 已接通 | 持久化 `evolution_transactions`、`evolution_transaction_files`（含原始字节与前后 SHA-256）、`evolution_transaction_events`，支持中断后自动识别并安全恢复或阻塞。 |
| **可复现实验清单与结果桥** | `src/muse/experiment_bridge.py`: `ExperimentBridge`, `register_manifest`, `record_result` | 已接通 | 写入 `ResearchKnowledgeStore`（`experiment-manifest:` / `experiment-run:` 节点与 `tested_by` 边），校验允许执行器白名单与 SHA-256 代码指纹。**缺口**：`_ALLOWED_EXECUTORS` 当前仅含 `python/python3/py/unittest/pytest`，Phase 2 接入 `fast-anything` / `cargo` 基准时需显式扩展受控白名单或独立适配层。 |
| **Autoresearch 沙箱实验运行器** | `src/muse/autoresearch_runner.py`: `submit_autoresearch_experiment`, `approve_autoresearch_experiment`, `run_approved_autoresearch_experiment`, `validate_and_promote_autoresearch_proposal`, `_deterministic_independent_reviewer` | 已接通（**存在审查降级缺口**） | Windows AppContainer + Job Object 隔离执行、双阶段人审、`KEEP/DISCARD` 评估并写入 `ImprovementStore`。**关键缺口（L849）**：`validate_and_promote_autoresearch_proposal()` 在 `reviewer_call=None` 时静默回退到 `_deterministic_independent_reviewer`（纯规则检查），与“缺独立审查不得升级”铁律冲突。 |
| **实验指标评估器** | `src/muse/autoresearch_adapter.py`: `AutoresearchEvaluator` | 已接通 | 纯评估器：校验基线/候选来自同一可比 `ExperimentBridge` 清单与不同代码指纹，输出 `KEEP / DISCARD / INCONCLUSIVE` 并回写 `PhilosophyStore`。 |
| **独立审查门禁** | `src/muse/review_gate.py`: `IndependentReviewGate`, `ReviewStore`, `ReviewResult` | 已接通 | 强制 `builder_id != reviewer_id`，结构化 JSON 审查落库，可回写 `AgentRegistry`。**缺口**：当前未显式区分 `rule_check`（机械规则检查）与 `independent_review`（异上下文独立模型/人工审查）等级，导致调用方易把规则检查结果混作独立审查通过。 |
| **双轨记忆与经验沉淀** | `src/muse/dual_track_memory.py`: `DualTrackMemory`; `src/muse/philosophy.py`: `PhilosophyStore`; `src/muse/research_knowledge.py`: `ResearchKnowledgeStore` | 已接通 | User Track 与 Agent Track 严格隔离（防污染异常 `UserTrackContamination`）；`PhilosophyStore` 沉淀经验与 12 项核心原则；`ResearchKnowledgeStore` 维护 6 类节点与 9 类关系边。 |
| **资源感知治理** | `src/muse/resource_governor.py`: `probe_host_resources`, `ResourcePolicy`, `ResourceDecision` | 已接通 | 实测本机 DXGI 显存与 CPU/RAM 探测可用；未知硬件 fail-closed。 |
| **能力注册中心** | `src/muse/capabilities.py`: `CapabilityRegistry`, `LIFECYCLE_STAGES` | 已接通 | 6 阶段生命周期（`discovered → installed → registered → tested → runnable → production`），适合 Phase 2 注册 `fast-anything` 适配器。 |
| **自治运行时与自主研究** | `src/muse/autonomous_runtime.py`: `RuntimeStateStore`; `src/muse/autonomous_research.py`: `AutonomousResearchEngine` | 已接通（局部） | 提供单实例租约、pause/resume/stop、routine 调度与受控研究；尚未与 Evolution X 的“信号 → 提案 → 隔离补丁 → 独立审查 → 升级 → 经验 → 下一轮”闭环打通。 |
| **fast-anything 性能适配层** | 无（尚未实现） | 尚未实现 | Phase 2 目标：先审上游源码与许可证，再以薄 Adapter 接入 `CapabilityRegistry` 与 `MuseCommander`。 |
| **Dashboard 进化控制中心** | `ui-prototype/`（现有 Dashboard + 意识星图） | 部分实现（缺进化控制中心视图） | 现有前端已接入 Status API，但缺少进化总览、审批凭证中心、独立审查中心、回滚中心与 Rust 性能中心视图（Phase 4 目标）。 |

## 2. 历史文档口径核对
- `AUTONOMY_STATE.md` 最后更新于 `2026-12-05`，其中的 `3,357 passed` 为历史基线，不作为当前验收依据。
- 主目录 `D:\AI AGENT\Muse` 工作区存在 2 项未提交新增文件：`docs/PROGRESS_2026-12-10_FAST_ANYTHING_EVOLUTION.md` 与 `docs/genesis_x/MASTER.md`，均原样保留未改动。

## 3. Phase 1 优先缺口（最小进化闭环）
1. **区分规则检查与独立审查**：在 `review_gate.py` / `autoresearch_runner.py` 明确标注审查类型（`rule_check` vs `independent_review`），禁止 `_deterministic_independent_reviewer` 单独满足升级门禁；缺独立审查时返回 `waiting_independent_review` 而非升级。
2. **闭环串联器（不新建第二套调度/队列）**：复接 `capability_radar` / 真实失败信号 → `ImprovementStore` 提案 → `TaskQueue` 审批凭证（绑定 Ticket + diff SHA-256）→ `ApprovedCodeChangeExecutor` + `EvolutionJournal` → `ExperimentBridge` → 规则检查 + 独立审查 → `validate_and_promote()` → `PhilosophyStore` + `DualTrackMemory(Agent Track)` + `ResearchKnowledgeStore` 经验入库 → 生成下一轮提案/Ticket。
3. **补齐安全与回滚负向测试**：自批被拒、diff 变更后审批失效、缺独立审查阻止升级、测试失败阻止升级、回滚遇并发修改冲突即停、崩溃后可恢复。
