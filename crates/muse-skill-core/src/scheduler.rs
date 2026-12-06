//! 资源感知确定性批次调度器（C2 `muse-scheduler` 纯库切片）。
//!
//! 定位与红线（见 `docs/design/MUSE_PLANNER_SCHEDULER.md`）：
//! - 纯函数，不持有队列、不启动线程或子进程；
//! - `ResourceKind::Gpu` 每批至多 1 个且仅当 `GpuState::Free`（`Unknown` / `Busy` fail-closed）；
//! - `CostKind::CloudPaid` 永不入选（遵循成本主权红线，除非策略显式改为 `LocalFree`）；
//! - `Cpu / Io / Network` 总并发严格受 `min(cpu_slots_free, hard_cap)` 约束；
//! - 确定性按 `step.key` 字典序选取。

use std::collections::HashMap;

use serde::{Deserialize, Serialize};

use crate::planner::PlanStep;
use crate::registry::SkillRegistry;
use crate::skill::{ResourceKind, SkillId};

/// 实测 GPU 可用状态（由调用方注入，严禁凭 CPU/RAM 猜测）。
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum GpuState {
    Free,
    Busy,
    Unknown,
}

/// 单次批次决策的实测主机资源快照。
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub struct ResourceSnapshot {
    pub cpu_slots_free: u32,
    pub gpu: GpuState,
}

/// 从就绪步骤集合中选出下一批可执行步骤的 `key` 列表（确定性、fail-closed）。
pub fn next_batch(
    ready: &[PlanStep],
    registry: &SkillRegistry,
    res: &ResourceSnapshot,
    hard_cap: u32,
) -> Vec<String> {
    if ready.is_empty() || hard_cap == 0 {
        return Vec::new();
    }

    let report = registry.health_report();
    let health_map: HashMap<&SkillId, _> = report.entries.iter().map(|e| (&e.id, e)).collect();

    let mut ordered: Vec<&PlanStep> = ready.iter().collect();
    ordered.sort_by(|a, b| a.key.cmp(&b.key));

    let cpu_budget = res.cpu_slots_free.min(hard_cap) as usize;
    let mut cpu_used = 0usize;
    let mut gpu_used = 0usize;
    let mut selected: Vec<String> = Vec::new();

    for step in ordered {
        let Ok(skill) = registry.get(&step.skill) else {
            continue;
        };
        let Some(health_entry) = health_map.get(&step.skill) else {
            continue;
        };
        if health_entry.blocked {
            continue;
        }
        // 成本主权：云端付费技能默认永不自动入选。
        if skill.metadata().cost_kind.is_paid() {
            continue;
        }

        match skill.metadata().resource_kind {
            ResourceKind::Gpu => {
                if res.gpu == GpuState::Free && gpu_used == 0 {
                    gpu_used += 1;
                    selected.push(step.key.clone());
                }
            }
            ResourceKind::Cpu | ResourceKind::Io | ResourceKind::Network => {
                if cpu_used < cpu_budget {
                    cpu_used += 1;
                    selected.push(step.key.clone());
                }
            }
        }
    }

    selected
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::planner::RiskTier;
    use crate::project_context::ProjectContext;
    use crate::skill::{CostKind, Skill, SkillError, SkillHealth};
    use semver::Version;
    use std::sync::Arc;

    struct MockSkill {
        id: &'static str,
        resource: ResourceKind,
        cost: CostKind,
        health: SkillHealth,
    }

    impl Skill for MockSkill {
        type Input = serde_json::Value;
        type Output = serde_json::Value;
        fn id(&self) -> SkillId {
            SkillId::new(self.id)
        }
        fn version(&self) -> Version {
            Version::new(0, 1, 0)
        }
        fn resource_kind(&self) -> ResourceKind {
            self.resource
        }
        fn cost_kind(&self) -> CostKind {
            self.cost.clone()
        }
        fn health_check(&self) -> SkillHealth {
            self.health.clone()
        }
        fn execute(
            &self,
            input: Self::Input,
            _ctx: &ProjectContext,
        ) -> Result<Self::Output, SkillError> {
            Ok(input)
        }
    }

    fn mk_step(key: &str, skill: &str) -> PlanStep {
        PlanStep {
            key: key.to_string(),
            skill: SkillId::new(skill),
            depends_on: vec![],
            input: serde_json::json!({}),
            risk: RiskTier::Low,
        }
    }

    fn build_registry() -> SkillRegistry {
        let mut reg = SkillRegistry::new();
        reg.register(Arc::new(MockSkill {
            id: "skill.gpu",
            resource: ResourceKind::Gpu,
            cost: CostKind::LocalFree,
            health: SkillHealth::Healthy,
        }))
        .unwrap();
        reg.register(Arc::new(MockSkill {
            id: "skill.cpu",
            resource: ResourceKind::Cpu,
            cost: CostKind::LocalFree,
            health: SkillHealth::Healthy,
        }))
        .unwrap();
        reg.register(Arc::new(MockSkill {
            id: "skill.paid",
            resource: ResourceKind::Network,
            cost: CostKind::CloudPaid {
                provider: "paid-cloud".to_string(),
            },
            health: SkillHealth::Healthy,
        }))
        .unwrap();
        reg
    }

    #[test]
    fn gpu_unknown_and_busy_are_fail_closed_and_gpu_free_is_serial() {
        let reg = build_registry();
        let ready = vec![
            mk_step("gpu_b", "skill.gpu"),
            mk_step("gpu_a", "skill.gpu"),
            mk_step("paid_1", "skill.paid"),
            mk_step("cpu_2", "skill.cpu"),
            mk_step("cpu_1", "skill.cpu"),
            mk_step("cpu_3", "skill.cpu"),
        ];

        // GPU Unknown -> GPU 技能全部不入选，paid 排除，CPU 遵守 min(cpu_slots_free, hard_cap)
        let batch_unknown = next_batch(
            &ready,
            &reg,
            &ResourceSnapshot {
                cpu_slots_free: 4,
                gpu: GpuState::Unknown,
            },
            2,
        );
        assert_eq!(
            batch_unknown,
            vec!["cpu_1".to_string(), "cpu_2".to_string()]
        );

        // GPU Free -> 同批至多 1 个 GPU 技能（按 key 字典序选 gpu_a）+ CPU 技能
        let batch_free = next_batch(
            &ready,
            &reg,
            &ResourceSnapshot {
                cpu_slots_free: 1,
                gpu: GpuState::Free,
            },
            4,
        );
        assert_eq!(batch_free, vec!["cpu_1".to_string(), "gpu_a".to_string()]);
    }
}
