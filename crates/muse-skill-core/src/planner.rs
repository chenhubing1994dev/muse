//! 确定性 DAG 规划校验器（C2 `muse-planner` 纯库切片）。
//!
//! 定位与红线（见 `docs/design/MUSE_PLANNER_SCHEDULER.md`）：
//! - Muse Commander 仍是唯一调度与审批权威；本模块只是 Commander 可调用的纯校验库，
//!   不持有任务队列、不派发任务、不执行 LLM 调用。
//! - 校验：计划非空、步骤键唯一、依赖存在、无依赖环（Kahn 拓扑排序）、技能已注册且
//!   `SkillRegistry::health_report()` 未被阻断。

use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};

use serde::{Deserialize, Serialize};
use thiserror::Error;

use crate::registry::SkillRegistry;
use crate::skill::SkillId;

/// 计划步骤的风险等级（映射 Commander 审批门禁）。
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum RiskTier {
    Low,
    Medium,
    High,
}

/// DAG 中的单个步骤声明。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct PlanStep {
    pub key: String,
    pub skill: SkillId,
    #[serde(default)]
    pub depends_on: Vec<String>,
    #[serde(default)]
    pub input: serde_json::Value,
    #[serde(default = "default_risk")]
    pub risk: RiskTier,
}

fn default_risk() -> RiskTier {
    RiskTier::Low
}

/// 待校验的完整执行计划。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Plan {
    pub plan_id: String,
    pub steps: Vec<PlanStep>,
}

/// 规划校验失败原因（全部 fail-closed）。
#[derive(Debug, Error, PartialEq, Eq)]
pub enum PlanError {
    #[error("plan contains no steps")]
    EmptyPlan,

    #[error("duplicate step key: {0}")]
    DuplicateKey(String),

    #[error("step '{step}' depends on unknown step '{dep}'")]
    MissingDependency { step: String, dep: String },

    #[error("plan contains a dependency cycle involving: {0:?}")]
    Cycle(Vec<String>),

    #[error("step references unregistered skill: {0}")]
    UnknownSkill(SkillId),

    #[error("skill '{skill}' is blocked: {reason}")]
    SkillBlocked { skill: SkillId, reason: String },
}

/// 校验计划合法性并返回确定性的 Kahn 拓扑波次（每波次按步骤 `key` 字典序稳定排序）。
pub fn validate_plan(plan: &Plan, registry: &SkillRegistry) -> Result<Vec<Vec<String>>, PlanError> {
    if plan.steps.is_empty() {
        return Err(PlanError::EmptyPlan);
    }

    let mut step_by_key: HashMap<&str, &PlanStep> = HashMap::with_capacity(plan.steps.len());
    for step in &plan.steps {
        if step.key.trim().is_empty() {
            return Err(PlanError::DuplicateKey(step.key.clone()));
        }
        if step_by_key.insert(step.key.as_str(), step).is_some() {
            return Err(PlanError::DuplicateKey(step.key.clone()));
        }
    }

    // 1. 校验技能已注册且未被健康/策略/缺失依赖阻断。
    let health = registry.health_report();
    let health_map: HashMap<&SkillId, _> = health.entries.iter().map(|e| (&e.id, e)).collect();

    for step in &plan.steps {
        let Some(entry) = health_map.get(&step.skill) else {
            return Err(PlanError::UnknownSkill(step.skill.clone()));
        };
        if entry.blocked {
            let reason = entry
                .reason
                .clone()
                .unwrap_or_else(|| "skill is blocked by registry health/policy".to_string());
            return Err(PlanError::SkillBlocked {
                skill: step.skill.clone(),
                reason,
            });
        }
    }

    // 2. 校验所有依赖存在并构建入度与邻接表。
    let mut in_degree: BTreeMap<String, usize> = BTreeMap::new();
    let mut dependents: HashMap<String, Vec<String>> = HashMap::new();

    for step in &plan.steps {
        in_degree.insert(step.key.clone(), 0);
        dependents.entry(step.key.clone()).or_default();
    }

    for step in &plan.steps {
        let mut seen_deps: HashSet<&str> = HashSet::new();
        for dep in &step.depends_on {
            if !step_by_key.contains_key(dep.as_str()) {
                return Err(PlanError::MissingDependency {
                    step: step.key.clone(),
                    dep: dep.clone(),
                });
            }
            if seen_deps.insert(dep.as_str()) {
                *in_degree.get_mut(&step.key).expect("step registered") += 1;
                dependents
                    .entry(dep.clone())
                    .or_default()
                    .push(step.key.clone());
            }
        }
    }

    // 3. Kahn 分层拓扑排序（每层用 BTreeSet 保证确定性字典序）。
    let mut ready: BTreeSet<String> = in_degree
        .iter()
        .filter(|(_, &deg)| deg == 0)
        .map(|(k, _)| k.clone())
        .collect();

    let mut waves: Vec<Vec<String>> = Vec::new();
    let mut visited = 0usize;

    while !ready.is_empty() {
        let current_wave: Vec<String> = ready.iter().cloned().collect();
        ready.clear();

        let mut next_ready: BTreeSet<String> = BTreeSet::new();
        for node in &current_wave {
            visited += 1;
            if let Some(children) = dependents.get(node) {
                for child in children {
                    let deg = in_degree.get_mut(child).expect("child registered");
                    *deg -= 1;
                    if *deg == 0 {
                        next_ready.insert(child.clone());
                    }
                }
            }
        }
        waves.push(current_wave);
        ready = next_ready;
    }

    if visited != plan.steps.len() {
        let cycle_nodes: Vec<String> = in_degree
            .into_iter()
            .filter_map(|(k, deg)| (deg > 0).then_some(k))
            .collect();
        return Err(PlanError::Cycle(cycle_nodes));
    }

    Ok(waves)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::project_context::ProjectContext;
    use crate::skill::{CostKind, ResourceKind, Skill, SkillError, SkillHealth};
    use semver::Version;
    use std::sync::Arc;

    struct DummySkill {
        id: &'static str,
        health: SkillHealth,
    }

    impl Skill for DummySkill {
        type Input = serde_json::Value;
        type Output = serde_json::Value;
        fn id(&self) -> SkillId {
            SkillId::new(self.id)
        }
        fn version(&self) -> Version {
            Version::new(0, 1, 0)
        }
        fn resource_kind(&self) -> ResourceKind {
            ResourceKind::Cpu
        }
        fn cost_kind(&self) -> CostKind {
            CostKind::LocalFree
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

    fn step(key: &str, skill: &str, deps: &[&str]) -> PlanStep {
        PlanStep {
            key: key.to_string(),
            skill: SkillId::new(skill),
            depends_on: deps.iter().map(|s| s.to_string()).collect(),
            input: serde_json::json!({}),
            risk: RiskTier::Low,
        }
    }

    #[test]
    fn validates_dag_into_deterministic_waves() {
        let mut reg = SkillRegistry::new();
        reg.register(Arc::new(DummySkill {
            id: "skill.ok",
            health: SkillHealth::Healthy,
        }))
        .unwrap();

        let plan = Plan {
            plan_id: "p1".to_string(),
            steps: vec![
                step("merge", "skill.ok", &["b", "a"]),
                step("b", "skill.ok", &["root"]),
                step("a", "skill.ok", &["root"]),
                step("root", "skill.ok", &[]),
            ],
        };
        let waves = validate_plan(&plan, &reg).expect("valid DAG");
        assert_eq!(
            waves,
            vec![
                vec!["root".to_string()],
                vec!["a".to_string(), "b".to_string()],
                vec!["merge".to_string()],
            ]
        );
    }

    #[test]
    fn rejects_cycle_missing_dep_and_blocked_skill() {
        let mut reg = SkillRegistry::new();
        reg.register(Arc::new(DummySkill {
            id: "skill.ok",
            health: SkillHealth::Healthy,
        }))
        .unwrap();
        reg.register(Arc::new(DummySkill {
            id: "skill.down",
            health: SkillHealth::Unavailable {
                reason: "ComfyUI offline".to_string(),
            },
        }))
        .unwrap();

        let cyclic = Plan {
            plan_id: "c1".to_string(),
            steps: vec![step("a", "skill.ok", &["b"]), step("b", "skill.ok", &["a"])],
        };
        assert!(matches!(
            validate_plan(&cyclic, &reg),
            Err(PlanError::Cycle(_))
        ));

        let missing = Plan {
            plan_id: "m1".to_string(),
            steps: vec![step("a", "skill.ok", &["ghost"])],
        };
        assert!(matches!(
            validate_plan(&missing, &reg),
            Err(PlanError::MissingDependency { .. })
        ));

        let blocked = Plan {
            plan_id: "b1".to_string(),
            steps: vec![step("shot", "skill.down", &[])],
        };
        assert!(matches!(
            validate_plan(&blocked, &reg),
            Err(PlanError::SkillBlocked { .. })
        ));
    }
}
