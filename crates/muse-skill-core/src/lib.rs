//! Muse 技能核心库（muse-skill-core）
//!
//! 对应 `docs/ARCHITECTURE.md`「Rust 技能注册中心与项目上下文设计提案」、
//! `docs/BLOCKERS.md` RB-004 与 `docs/design/MUSE_PLANNER_SCHEDULER.md`：
//! 包含 `Skill` trait 契约、`SkillRegistry`、`ProjectContext`、纯函数技能
//! （`SubtitleTimelineSkill`、`StoryboardTimingSkill`）以及确定性纯库
//! `planner`（Kahn DAG 校验）与 `scheduler`（GPU 串行 / CPU 并行批次选择）。

pub mod error;
pub mod ffi;
pub mod planner;
pub mod project_context;
pub mod qa_classifier;
pub mod registry;
pub mod scheduler;
pub mod skill;
pub mod storyboard_timing;
pub mod subtitle_timeline;

pub use error::{ContextError, RegistryError};
pub use planner::{validate_plan, Plan, PlanError, PlanStep, RiskTier};
pub use project_context::{
    InspirationRecord, ProjectContext, ProjectRecord, ProvenanceRecord, QaReportRecord,
    ResearchNoteRecord, DEFAULT_METAPHYSICS_TAG,
};
pub use qa_classifier::{
    classify_and_record_qa_report, VideoQaClassifierSkill, VideoQaClassifyInput,
    VideoQaClassifyOutput, VIDEO_QA_CLASSIFY_SKILL_ID,
};
pub use registry::{
    RegistryHealthReport, RegistryPolicy, SkillHealthEntry, SkillPolicyEntry, SkillRegistry,
};
pub use scheduler::{next_batch, GpuState, ResourceSnapshot};
pub use skill::{
    BackoffStrategy, CostKind, ErasedSkill, ResourceKind, RetryPolicy, Skill, SkillError,
    SkillHealth, SkillId, SkillMetadata,
};
pub use storyboard_timing::{
    SceneAudioTiming, ScheduledShot, StoryboardTimingInput, StoryboardTimingOutput,
    StoryboardTimingSkill, STORYBOARD_TIMING_SKILL_ID,
};
pub use subtitle_timeline::{
    execute_and_record_provenance, sha256_hex, SubtitleCue, SubtitleTimelineInput,
    SubtitleTimelineOutput, SubtitleTimelineSkill, WordTimestamp, SUBTITLE_TIMELINE_SKILL_ID,
};
