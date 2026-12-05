//! Muse 技能核心库（muse-skill-core）
//!
//! 对应 `docs/ARCHITECTURE.md`「Rust 技能注册中心与项目上下文设计提案」与
//! `docs/BLOCKERS.md` RB-004 建议的落地顺序第 1 步：先定义技能 trait 契约、
//! 注册中心与项目上下文存储层，再挑一个边界清晰的技能做首个 Rust 包装验证
//! 契约可行性（见本 crate 之外的下一轮计划，不在本 crate 范围内）。
//!
//! 本 crate 不替换任何现有 Python 实现，也不是第二套调度器或第二套记忆库：
//! `ProjectContext` 的 SQLite 文件是独立的新文件，用于 Rust 侧技能验证闭环，
//! 与 `src/muse/` 现有的 SQLite 库（memory/research/task_queue 等）并行存在，
//! 收编/合并时机见 `docs/BLOCKERS.md` RB-004 第 4 点、RB-005。

pub mod error;
pub mod project_context;
pub mod registry;
pub mod skill;
pub mod subtitle_timeline;

pub use error::{ContextError, RegistryError};
pub use project_context::{
    InspirationRecord, ProjectContext, ProjectRecord, ProvenanceRecord, QaReportRecord,
    ResearchNoteRecord, DEFAULT_METAPHYSICS_TAG,
};
pub use registry::{
    RegistryHealthReport, RegistryPolicy, SkillHealthEntry, SkillPolicyEntry, SkillRegistry,
};
pub use skill::{
    BackoffStrategy, CostKind, ErasedSkill, ResourceKind, RetryPolicy, Skill, SkillError,
    SkillHealth, SkillId, SkillMetadata,
};
pub use subtitle_timeline::{
    execute_and_record_provenance, sha256_hex, SubtitleCue, SubtitleTimelineInput,
    SubtitleTimelineOutput, SubtitleTimelineSkill, WordTimestamp, SUBTITLE_TIMELINE_SKILL_ID,
};
