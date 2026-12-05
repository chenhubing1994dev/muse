//! 注册中心与项目上下文的错误类型。
//!
//! 两者都必须给出可读原因，不允许吞错（继承项目既有的
//! `error_journal` 结构化落账纪律：`docs_quick_state/03_ISSUES_LEDGER.md` P1-01）。

use crate::skill::SkillId;

/// 技能注册中心操作失败时的错误。
#[derive(Debug, thiserror::Error)]
pub enum RegistryError {
    #[error("skill already registered: {0}")]
    DuplicateSkill(SkillId),

    #[error("skill not found: {0}")]
    NotFound(SkillId),

    #[error("skill {id} is disabled: {reason}")]
    Disabled { id: SkillId, reason: String },

    #[error("failed to load registry policy file: {0}")]
    PolicyLoad(String),

    #[error("failed to save registry policy file: {0}")]
    PolicySave(String),
}

/// 项目上下文（SQLite 存储层）操作失败时的错误。
#[derive(Debug, thiserror::Error)]
pub enum ContextError {
    #[error("sqlite error: {0}")]
    Sqlite(#[from] rusqlite::Error),

    #[error("record not found: {0}")]
    NotFound(String),

    #[error("invalid state: {0}")]
    InvalidState(String),
}
