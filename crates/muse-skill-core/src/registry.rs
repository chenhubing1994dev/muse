//! 技能注册中心：内存注册表 + 可选文件策略覆盖（对应补充指令「二.3-4」）。
//!
//! - 自动发现：`register()` 后即可通过 `ids()`/`health_report()` 枚举。
//! - 探测真实健康状态：`health_report()` 调用每个技能自己的
//!   `health_check()`，不是缓存值。
//! - 缺失依赖时明确阻断：`health_report()` 的每个条目标注 `blocked` +
//!   具体缺什么（依赖 id 列表 / 策略禁用 / 探测不可用原因），不静默降级。
//! - 配置文件扩展：`RegistryPolicy` 是一份 TOML 文件，可以启停某个技能
//!   或覆盖其成本类型，不需要改核心代码。这只是策略层；接入新技能后端
//!   本身仍需要实现 `Skill` trait（对应补充指令「二.4」"插件机制，
//!   不是第三方 agent"的策略治理部分，不是动态加载机制）。

use std::collections::HashMap;
use std::fs;
use std::path::Path;
use std::sync::Arc;

use serde::{Deserialize, Serialize};

use crate::error::RegistryError;
use crate::skill::{CostKind, ErasedSkill, SkillHealth, SkillId};

fn default_true() -> bool {
    true
}

/// 单个技能的策略开关。
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct SkillPolicyEntry {
    #[serde(default = "default_true")]
    pub enabled: bool,
    #[serde(default)]
    pub cost_override: Option<CostKind>,
}

impl Default for SkillPolicyEntry {
    fn default() -> Self {
        SkillPolicyEntry {
            enabled: true,
            cost_override: None,
        }
    }
}

/// 整个注册中心的策略文件（TOML），key 为 `SkillId` 的字符串形式。
#[derive(Debug, Clone, Default, Serialize, Deserialize, PartialEq)]
pub struct RegistryPolicy {
    #[serde(default)]
    pub skills: HashMap<String, SkillPolicyEntry>,
}

impl RegistryPolicy {
    pub fn load_from_file(path: &Path) -> Result<Self, RegistryError> {
        let raw = fs::read_to_string(path).map_err(|e| RegistryError::PolicyLoad(e.to_string()))?;
        toml::from_str(&raw).map_err(|e| RegistryError::PolicyLoad(e.to_string()))
    }

    pub fn save_to_file(&self, path: &Path) -> Result<(), RegistryError> {
        let raw =
            toml::to_string_pretty(self).map_err(|e| RegistryError::PolicySave(e.to_string()))?;
        fs::write(path, raw).map_err(|e| RegistryError::PolicySave(e.to_string()))
    }

    fn entry_for(&self, id: &SkillId) -> SkillPolicyEntry {
        self.skills.get(id.as_str()).cloned().unwrap_or_default()
    }
}

/// 单个技能在健康报表中的条目。`blocked=true` 时 `reason` 必须给出
/// 可读原因，对应补充指令「二.3」"明确阻断…并说明缺什么，不静默降级"。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SkillHealthEntry {
    pub id: SkillId,
    pub health: SkillHealth,
    pub enabled_by_policy: bool,
    pub missing_dependencies: Vec<SkillId>,
    pub blocked: bool,
    pub reason: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RegistryHealthReport {
    pub entries: Vec<SkillHealthEntry>,
}

impl RegistryHealthReport {
    pub fn blocked_skills(&self) -> Vec<&SkillHealthEntry> {
        self.entries.iter().filter(|e| e.blocked).collect()
    }
}

/// 技能注册中心：内存注册表 + 可选文件策略覆盖。
pub struct SkillRegistry {
    skills: HashMap<SkillId, Arc<dyn ErasedSkill>>,
    policy: RegistryPolicy,
}

impl SkillRegistry {
    pub fn new() -> Self {
        SkillRegistry {
            skills: HashMap::new(),
            policy: RegistryPolicy::default(),
        }
    }

    pub fn with_policy(policy: RegistryPolicy) -> Self {
        SkillRegistry {
            skills: HashMap::new(),
            policy,
        }
    }

    pub fn load_policy_file(&mut self, path: &Path) -> Result<(), RegistryError> {
        self.policy = RegistryPolicy::load_from_file(path)?;
        Ok(())
    }

    pub fn register(&mut self, skill: Arc<dyn ErasedSkill>) -> Result<(), RegistryError> {
        let id = skill.metadata().id.clone();
        if self.skills.contains_key(&id) {
            return Err(RegistryError::DuplicateSkill(id));
        }
        self.skills.insert(id, skill);
        Ok(())
    }

    pub fn get(&self, id: &SkillId) -> Result<Arc<dyn ErasedSkill>, RegistryError> {
        let policy = self.policy.entry_for(id);
        if !policy.enabled {
            return Err(RegistryError::Disabled {
                id: id.clone(),
                reason: "disabled by registry policy file".to_string(),
            });
        }
        self.skills
            .get(id)
            .cloned()
            .ok_or_else(|| RegistryError::NotFound(id.clone()))
    }

    pub fn is_registered(&self, id: &SkillId) -> bool {
        self.skills.contains_key(id)
    }

    pub fn len(&self) -> usize {
        self.skills.len()
    }

    pub fn is_empty(&self) -> bool {
        self.skills.is_empty()
    }

    pub fn ids(&self) -> Vec<SkillId> {
        self.skills.keys().cloned().collect()
    }

    /// 对每个已注册技能做真实健康探测 + 依赖检查 + 策略检查；
    /// 缺失依赖或被策略禁用都会在报表中明确列出，调用方必须据此阻断调度，
    /// 不得把 blocked 技能当作可派发。
    pub fn health_report(&self) -> RegistryHealthReport {
        let mut entries = Vec::with_capacity(self.skills.len());
        for (id, skill) in self.skills.iter() {
            let metadata = skill.metadata();
            let policy_entry = self.policy.entry_for(id);
            let health = skill.health_check();

            let missing_dependencies: Vec<SkillId> = metadata
                .dependencies
                .iter()
                .filter(|dep| {
                    !self.skills.contains_key(*dep) || !self.policy.entry_for(dep).enabled
                })
                .cloned()
                .collect();

            let (health_blocks, health_reason) = match &health {
                SkillHealth::Healthy => (false, None),
                SkillHealth::Degraded { reason } => (false, Some(reason.clone())),
                SkillHealth::Unavailable { reason } => (true, Some(reason.clone())),
            };

            let mut blocked = false;
            let mut reason: Option<String> = None;

            if !policy_entry.enabled {
                blocked = true;
                reason = Some("disabled by registry policy file".to_string());
            } else if !missing_dependencies.is_empty() {
                blocked = true;
                reason = Some(format!(
                    "missing or disabled dependencies: {:?}",
                    missing_dependencies
                        .iter()
                        .map(|d| d.as_str())
                        .collect::<Vec<_>>()
                ));
            } else if health_blocks {
                blocked = true;
                reason = health_reason;
            } else if let Some(degraded_reason) = health_reason {
                reason = Some(degraded_reason);
            }

            entries.push(SkillHealthEntry {
                id: id.clone(),
                health,
                enabled_by_policy: policy_entry.enabled,
                missing_dependencies,
                blocked,
                reason,
            });
        }
        RegistryHealthReport { entries }
    }
}

impl Default for SkillRegistry {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::project_context::ProjectContext;
    use crate::skill::{ResourceKind, Skill, SkillError};
    use semver::Version;
    use serde::{Deserialize, Serialize};
    use std::sync::Arc;

    #[derive(Debug, Serialize, Deserialize)]
    struct NoopInput;
    #[derive(Debug, Serialize, Deserialize)]
    struct NoopOutput;

    struct NoopSkill {
        id: &'static str,
        deps: Vec<SkillId>,
        health: SkillHealth,
    }

    impl Skill for NoopSkill {
        type Input = NoopInput;
        type Output = NoopOutput;

        fn id(&self) -> SkillId {
            SkillId::new(self.id)
        }

        fn version(&self) -> Version {
            Version::new(0, 1, 0)
        }

        fn dependencies(&self) -> Vec<SkillId> {
            self.deps.clone()
        }

        fn resource_kind(&self) -> ResourceKind {
            ResourceKind::Cpu
        }

        fn health_check(&self) -> SkillHealth {
            self.health.clone()
        }

        fn execute(
            &self,
            _input: Self::Input,
            _ctx: &ProjectContext,
        ) -> Result<Self::Output, SkillError> {
            Ok(NoopOutput)
        }
    }

    fn make(id: &'static str, deps: Vec<&str>, health: SkillHealth) -> Arc<dyn ErasedSkill> {
        Arc::new(NoopSkill {
            id,
            deps: deps.into_iter().map(SkillId::new).collect(),
            health,
        })
    }

    #[test]
    fn register_and_get_roundtrip() {
        let mut registry = SkillRegistry::new();
        registry
            .register(make("skill.a", vec![], SkillHealth::Healthy))
            .unwrap();
        assert!(registry.is_registered(&SkillId::new("skill.a")));
        assert_eq!(registry.len(), 1);
        let fetched = registry.get(&SkillId::new("skill.a"));
        assert!(fetched.is_ok());
    }

    #[test]
    fn duplicate_registration_is_rejected() {
        let mut registry = SkillRegistry::new();
        registry
            .register(make("skill.a", vec![], SkillHealth::Healthy))
            .unwrap();
        let err = registry.register(make("skill.a", vec![], SkillHealth::Healthy));
        assert!(matches!(err, Err(RegistryError::DuplicateSkill(_))));
    }

    #[test]
    fn missing_dependency_blocks_with_explicit_reason() {
        let mut registry = SkillRegistry::new();
        registry
            .register(make(
                "skill.needs-ffmpeg",
                vec!["skill.ffmpeg"],
                SkillHealth::Healthy,
            ))
            .unwrap();
        let report = registry.health_report();
        let entry = report
            .entries
            .iter()
            .find(|e| e.id == SkillId::new("skill.needs-ffmpeg"))
            .unwrap();
        assert!(entry.blocked);
        assert_eq!(
            entry.missing_dependencies,
            vec![SkillId::new("skill.ffmpeg")]
        );
        assert!(entry.reason.is_some());
    }

    #[test]
    fn unavailable_health_blocks_even_without_missing_deps() {
        let mut registry = SkillRegistry::new();
        registry
            .register(make(
                "skill.comfyui",
                vec![],
                SkillHealth::Unavailable {
                    reason: "ComfyUI 未连接：127.0.0.1:8188 无响应".to_string(),
                },
            ))
            .unwrap();
        let report = registry.health_report();
        let entry = &report.entries[0];
        assert!(entry.blocked);
        assert_eq!(
            entry.reason.as_deref(),
            Some("ComfyUI 未连接：127.0.0.1:8188 无响应")
        );
    }

    #[test]
    fn disabled_by_policy_blocks_and_rejects_get() {
        let mut policy = RegistryPolicy::default();
        policy.skills.insert(
            "skill.paid-cloud".to_string(),
            SkillPolicyEntry {
                enabled: false,
                cost_override: None,
            },
        );
        let mut registry = SkillRegistry::with_policy(policy);
        registry
            .register(make("skill.paid-cloud", vec![], SkillHealth::Healthy))
            .unwrap();

        assert!(matches!(
            registry.get(&SkillId::new("skill.paid-cloud")),
            Err(RegistryError::Disabled { .. })
        ));
        let report = registry.health_report();
        assert!(report.entries[0].blocked);
    }

    #[test]
    fn policy_file_roundtrips_through_toml() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("skills_policy.toml");

        let mut policy = RegistryPolicy::default();
        policy.skills.insert(
            "skill.wan-video".to_string(),
            SkillPolicyEntry {
                enabled: false,
                cost_override: None,
            },
        );
        policy.save_to_file(&path).unwrap();

        let loaded = RegistryPolicy::load_from_file(&path).unwrap();
        assert_eq!(loaded, policy);
    }
}
