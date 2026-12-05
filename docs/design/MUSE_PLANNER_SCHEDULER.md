# muse-planner / muse-scheduler 最小可行切片设计（C2，仅设计与接口草案）

> 状态：**设计草案，未实现**（2026-12-06，自主优化 #017）。按决策规则 C2 只出文档与接口，不写大段实现。
> 前置：`crates/muse-skill-core`（Skill / SkillRegistry / ProjectContext / SubtitleTimelineSkill）已真机验证（cargo test 32 passed）。

## 1. 定位与红线
- **Muse Commander 仍是唯一调度与审批权威**。两者只是 Commander 可调用的**纯库**：planner 输出计划、scheduler 输出"下一批可执行步骤"，**不持有队列、不派发、不重试、不写 TaskQueue**。
- 持久化、租约、审批、取消、回执继续由 Python `TaskQueue` / `MuseCommander` 负责（P1-02 / RB-005 双派发路径统一之前，不接入生产）。
- 资源未知即 fail-closed：GPU 显存 `unknown` 时 GPU 步骤不入选。

## 2. muse-planner（DAG 规划）
```rust
pub struct PlanStep { pub key: String, pub skill: SkillId, pub depends_on: Vec<String>,
                      pub input: serde_json::Value, pub risk: RiskTier }
pub struct Plan { pub plan_id: String, pub steps: Vec<PlanStep> }
pub enum PlanError { UnknownSkill(SkillId), DuplicateKey(String), MissingDependency{step:String,dep:String},
                     Cycle(Vec<String>), SkillBlocked{skill:SkillId,reason:String} }
pub fn validate_plan(plan: &Plan, registry: &SkillRegistry) -> Result<Vec<Vec<String>>, PlanError>;
```
- 返回拓扑分层（wave）；校验：键唯一、依赖存在、无环（Kahn）、每个技能已注册且 `health_report` 未 blocked。
- 不做 LLM 规划；计划来源仍是 Python `CommanderPlanner`，Rust 只做确定性校验。

## 3. muse-scheduler（GPU 串行 / CPU 并行）
```rust
pub struct ResourceSnapshot { pub cpu_slots_free: u32, pub gpu: GpuState }   // 实测值，由调用方传入
pub enum GpuState { Free, Busy, Unknown }
pub fn next_batch(ready: &[PlanStep], registry: &SkillRegistry, res: &ResourceSnapshot,
                  hard_cap: u32) -> Vec<String>;
```
- 规则：`ResourceKind::Gpu` 每批至多 1 个且仅当 `GpuState::Free`；`Cpu/Io` 受 `min(cpu_slots_free, hard_cap)` 限制；`Network` 计入 CPU 槽；`CostKind::CloudPaid` 永不入选（需人工策略开启）。
- 纯函数、确定性（按 key 排序），便于特征化测试。

## 4. 验收（实现阶段）
- 单测：环检测、缺依赖、blocked 技能拒绝、GPU Unknown 不入选、GPU 同批≤1、CPU 不超 hard_cap、付费技能排除。
- `cargo fmt --check` / `clippy -D warnings` / `cargo test` 全通过后才在 COVERAGE 标"已验证"。
- 接入生产前置：B1（Commander 双派发路径合并）完成并经特征化测试锁定。
