//! 技能 trait 契约（对应补充指令「二.1-2」）。
//!
//! `Skill` 是技能作者实现的类型安全接口（`Input`/`Output` 关联类型，禁止
//! 用字符串拼接传参，对应补充指令「三.2」）；`ErasedSkill` 是注册中心
//! 实际持有的对象安全接口，由下方 blanket impl 自动从任意 `Skill` 实现
//! 生成，技能作者不需要手写这一层。

use semver::Version;
use serde::de::DeserializeOwned;
use serde::{Deserialize, Serialize};
use std::fmt;

use crate::project_context::ProjectContext;

/// 技能稳定标识，如 `"skill.subtitle.timeline"`。
#[derive(Debug, Clone, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct SkillId(pub String);

impl SkillId {
    pub fn new(id: impl Into<String>) -> Self {
        SkillId(id.into())
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl fmt::Display for SkillId {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}", self.0)
    }
}

impl From<&str> for SkillId {
    fn from(value: &str) -> Self {
        SkillId::new(value)
    }
}

impl From<String> for SkillId {
    fn from(value: String) -> Self {
        SkillId::new(value)
    }
}

/// 技能占用的资源类型；调度器据此决定 GPU 串行、CPU/IO 并行
/// （对应补充指令「二.2」「四.2」）。
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ResourceKind {
    Gpu,
    Cpu,
    Io,
    Network,
}

/// 技能成本类型：本地免费或云端付费。云端付费技能默认需要显式人工开启，
/// 继承既有「成本主权」红线（`docs/VISION.md`「安全与成本原则」：
/// "不使用付费 API 或付费 fallback；免费层及即时额度未核实时拒绝雲端调用"）。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CostKind {
    LocalFree,
    CloudPaid { provider: String },
}

impl CostKind {
    pub fn is_paid(&self) -> bool {
        matches!(self, CostKind::CloudPaid { .. })
    }
}

/// 技能健康状态；必须来自真实探测，不能是缓存的静态标志
/// （对应补充指令「二.3」"探测真实健康状态…不静默降级"）。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SkillHealth {
    Healthy,
    Degraded { reason: String },
    Unavailable { reason: String },
}

impl SkillHealth {
    /// `true` 表示技能本身报告"可以继续用"（健康或降级可用）；
    /// `false` 仅表示技能自己报告不可用。注册中心的阻断判定不是单看这一个
    /// 布尔值（还要叠加策略禁用、依赖缺失），详见 `registry::SkillRegistry`。
    pub fn is_usable(&self) -> bool {
        matches!(self, SkillHealth::Healthy | SkillHealth::Degraded { .. })
    }
}

/// 重试退避策略。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum BackoffStrategy {
    Fixed {
        delay_ms: u64,
    },
    Exponential {
        base_ms: u64,
        factor_percent: u32,
        max_ms: u64,
    },
}

impl BackoffStrategy {
    /// 第 `attempt`（从 0 开始）次重试前应等待的毫秒数。
    pub fn delay_ms(&self, attempt: u32) -> u64 {
        match self {
            BackoffStrategy::Fixed { delay_ms } => *delay_ms,
            BackoffStrategy::Exponential {
                base_ms,
                factor_percent,
                max_ms,
            } => {
                let factor = (*factor_percent as f64 / 100.0).max(1.0);
                let scaled = (*base_ms as f64) * factor.powi(attempt as i32);
                (scaled as u64).min(*max_ms)
            }
        }
    }
}

/// 超时与重试策略；由技能自己声明，调度器执行（对应补充指令「二.2」）。
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct RetryPolicy {
    pub max_attempts: u32,
    pub timeout_ms: u64,
    pub backoff: BackoffStrategy,
}

impl Default for RetryPolicy {
    fn default() -> Self {
        RetryPolicy {
            max_attempts: 1,
            timeout_ms: 30_000,
            backoff: BackoffStrategy::Fixed { delay_ms: 0 },
        }
    }
}

/// 技能的静态元数据快照；由 `Skill::metadata()` 的默认实现组装，
/// 也是注册中心做依赖图、健康报表时使用的唯一结构。
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SkillMetadata {
    pub id: SkillId,
    pub version: Version,
    pub dependencies: Vec<SkillId>,
    pub resource_kind: ResourceKind,
    pub cost_kind: CostKind,
    pub retry_policy: RetryPolicy,
}

/// 技能执行错误；不吞错，必须给出可读原因
/// （对应项目既有的"不静默降级"纪律）。
#[derive(Debug, thiserror::Error)]
pub enum SkillError {
    #[error("skill {skill} missing dependencies: {missing:?}")]
    DependencyMissing {
        skill: SkillId,
        missing: Vec<SkillId>,
    },

    #[error("skill unavailable: {reason}")]
    Unavailable { reason: String },

    #[error("failed to decode skill input: {0}")]
    InputDecode(String),

    #[error("invalid skill input: {0}")]
    InvalidInput(String),

    #[error("failed to encode skill output: {0}")]
    OutputEncode(String),

    #[error("skill execution failed: {0}")]
    Execution(String),

    #[error("skill timed out after {elapsed_ms}ms")]
    Timeout { elapsed_ms: u64 },

    #[error("project context error: {0}")]
    Context(String),
}

impl From<crate::error::ContextError> for SkillError {
    fn from(value: crate::error::ContextError) -> Self {
        SkillError::Context(value.to_string())
    }
}

/// 所有技能统一实现的 trait（对应补充指令「二.1-2」）：
/// 名称和版本 / 输入输出的 serde 数据结构 / 依赖的其他技能 /
/// 占用资源类型 / 成本类型 / 健康状态 / 超时与重试策略。
///
/// 使用关联类型保证单个技能实现时的类型安全；注册中心侧通过下方的
/// `ErasedSkill`（自动由 blanket impl 提供）做对象安全的动态分发，
/// 调用方不需要关心具体 `Input`/`Output` 类型。
pub trait Skill: Send + Sync {
    type Input: DeserializeOwned;
    type Output: Serialize;

    fn id(&self) -> SkillId;
    fn version(&self) -> Version;

    /// 本技能依赖哪些其它技能；注册中心据此做依赖图与缺失阻断，
    /// 不是隐式调用。默认无依赖。
    fn dependencies(&self) -> Vec<SkillId> {
        Vec::new()
    }

    fn resource_kind(&self) -> ResourceKind;

    fn cost_kind(&self) -> CostKind {
        CostKind::LocalFree
    }

    /// 真实探测健康状态；默认实现假定始终健康，具体技能必须覆写为真实探测
    /// （例如检查外部进程端口、模型文件是否存在），不能依赖本默认值上生产。
    fn health_check(&self) -> SkillHealth {
        SkillHealth::Healthy
    }

    fn retry_policy(&self) -> RetryPolicy {
        RetryPolicy::default()
    }

    fn execute(&self, input: Self::Input, ctx: &ProjectContext)
        -> Result<Self::Output, SkillError>;

    fn metadata(&self) -> SkillMetadata {
        SkillMetadata {
            id: self.id(),
            version: self.version(),
            dependencies: self.dependencies(),
            resource_kind: self.resource_kind(),
            cost_kind: self.cost_kind(),
            retry_policy: self.retry_policy(),
        }
    }
}

/// 对象安全的技能接口；注册中心只认识这个 trait。
pub trait ErasedSkill: Send + Sync {
    fn metadata(&self) -> SkillMetadata;
    fn health_check(&self) -> SkillHealth;
    fn execute_erased(
        &self,
        input: serde_json::Value,
        ctx: &ProjectContext,
    ) -> Result<serde_json::Value, SkillError>;
}

impl<T> ErasedSkill for T
where
    T: Skill,
{
    fn metadata(&self) -> SkillMetadata {
        Skill::metadata(self)
    }

    fn health_check(&self) -> SkillHealth {
        Skill::health_check(self)
    }

    fn execute_erased(
        &self,
        input: serde_json::Value,
        ctx: &ProjectContext,
    ) -> Result<serde_json::Value, SkillError> {
        let typed_input: T::Input =
            serde_json::from_value(input).map_err(|e| SkillError::InputDecode(e.to_string()))?;
        let output = self.execute(typed_input, ctx)?;
        serde_json::to_value(output).map_err(|e| SkillError::OutputEncode(e.to_string()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::project_context::ProjectContext;
    use serde::{Deserialize, Serialize};

    #[derive(Debug, Serialize, Deserialize)]
    struct EchoInput {
        text: String,
    }

    #[derive(Debug, Serialize, Deserialize, PartialEq)]
    struct EchoOutput {
        text: String,
        length: usize,
    }

    struct EchoSkill;

    impl Skill for EchoSkill {
        type Input = EchoInput;
        type Output = EchoOutput;

        fn id(&self) -> SkillId {
            SkillId::new("skill.test.echo")
        }

        fn version(&self) -> Version {
            Version::new(0, 1, 0)
        }

        fn resource_kind(&self) -> ResourceKind {
            ResourceKind::Cpu
        }

        fn execute(
            &self,
            input: Self::Input,
            _ctx: &ProjectContext,
        ) -> Result<Self::Output, SkillError> {
            Ok(EchoOutput {
                length: input.text.len(),
                text: input.text,
            })
        }
    }

    #[test]
    fn metadata_reflects_declared_contract() {
        let skill = EchoSkill;
        let meta = Skill::metadata(&skill);
        assert_eq!(meta.id, SkillId::new("skill.test.echo"));
        assert_eq!(meta.resource_kind, ResourceKind::Cpu);
        assert_eq!(meta.cost_kind, CostKind::LocalFree);
        assert!(!meta.cost_kind.is_paid());
    }

    #[test]
    fn erased_skill_roundtrips_typed_io_through_json() {
        let skill = EchoSkill;
        let ctx = ProjectContext::open_in_memory().expect("open in-memory context");
        let input = serde_json::json!({ "text": "muse" });
        let output = ErasedSkill::execute_erased(&skill, input, &ctx).expect("execute");
        let decoded: EchoOutput = serde_json::from_value(output).expect("decode output");
        assert_eq!(
            decoded,
            EchoOutput {
                text: "muse".to_string(),
                length: 4
            }
        );
    }

    #[test]
    fn erased_skill_reports_input_decode_error_not_panic() {
        let skill = EchoSkill;
        let ctx = ProjectContext::open_in_memory().expect("open in-memory context");
        let bad_input = serde_json::json!({ "unexpected_field": 1 });
        let result = ErasedSkill::execute_erased(&skill, bad_input, &ctx);
        assert!(matches!(result, Err(SkillError::InputDecode(_))));
    }

    #[test]
    fn backoff_fixed_is_constant() {
        let backoff = BackoffStrategy::Fixed { delay_ms: 500 };
        assert_eq!(backoff.delay_ms(0), 500);
        assert_eq!(backoff.delay_ms(5), 500);
    }

    #[test]
    fn backoff_exponential_grows_and_caps() {
        let backoff = BackoffStrategy::Exponential {
            base_ms: 100,
            factor_percent: 200,
            max_ms: 1000,
        };
        assert_eq!(backoff.delay_ms(0), 100);
        assert_eq!(backoff.delay_ms(1), 200);
        assert_eq!(backoff.delay_ms(2), 400);
        assert_eq!(backoff.delay_ms(10), 1000); // capped
    }
}
