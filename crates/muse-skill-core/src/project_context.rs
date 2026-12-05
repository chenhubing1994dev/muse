//! 项目上下文：单个创作项目的主题/研究笔记/灵感/角色/分镜/素材/质检报告/
//! 反馈统一存一张 SQLite 库，每份产物保留来源链（对应补充指令「三.1」）。
//!
//! 这是一份独立的新 SQLite 文件，不是现有 `src/muse/` 若干 SQLite 库
//! （memory/research/task_queue 等）的替代品；并存关系与合并时机见
//! `docs/BLOCKERS.md` RB-004。

use std::path::Path;
use std::sync::Mutex;

use rusqlite::{params, Connection, OptionalExtension};
use serde::{Deserialize, Serialize};
use uuid::Uuid;

use crate::error::ContextError;

/// 灵感记录默认必须携带的认知标签；继承 `docs/VISION.md`「四大核心支柱」
/// 第 1 条红线："玄学灵感…输出必须标记为'玄学推演／待验证假设'，
/// 不可伪装成客观事实、科学证据或确定预测"。
pub const DEFAULT_METAPHYSICS_TAG: &str = "玄学推演／待验证假设";

/// 迁移脚本列表；索引 i 对应 schema 版本 i+1。新增字段/表时在末尾追加新
/// 元素，不要修改已发布的旧版本内容（迁移必须是单向、幂等、可追溯的）。
const MIGRATIONS: &[&str] = &[r#"
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    topic TEXT,
    style TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS research_notes (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    content TEXT NOT NULL,
    source TEXT,
    confidence REAL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS inspirations (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    content TEXT NOT NULL,
    epistemic_tag TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS characters (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    name TEXT NOT NULL,
    description TEXT,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS storyboard_shots (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    shot_index INTEGER NOT NULL,
    description TEXT,
    duration_ms INTEGER,
    motion TEXT,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS materials (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    kind TEXT NOT NULL,
    path_or_uri TEXT NOT NULL,
    sha256 TEXT,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS qa_reports (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    target_kind TEXT NOT NULL,
    target_id TEXT,
    score REAL,
    passed INTEGER NOT NULL,
    failure_stage TEXT,
    details TEXT,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    content TEXT NOT NULL,
    rating INTEGER,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS provenance (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id),
    artifact_id TEXT NOT NULL,
    skill_id TEXT NOT NULL,
    skill_version TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    upstream_artifact_ids TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
"#];

fn now_ms() -> i64 {
    use std::time::{SystemTime, UNIX_EPOCH};
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as i64)
        .unwrap_or(0)
}

fn new_id() -> String {
    Uuid::new_v4().to_string()
}

fn current_version(conn: &Connection) -> Result<i64, ContextError> {
    let exists: i64 = conn.query_row(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='schema_migrations'",
        [],
        |row| row.get(0),
    )?;
    if exists == 0 {
        return Ok(0);
    }
    let version: Option<i64> =
        conn.query_row("SELECT MAX(version) FROM schema_migrations", [], |row| {
            row.get(0)
        })?;
    Ok(version.unwrap_or(0))
}

fn apply_migrations(conn: &Connection) -> Result<(), ContextError> {
    let current = current_version(conn)?;
    for (idx, sql) in MIGRATIONS.iter().enumerate() {
        let version = (idx + 1) as i64;
        if version <= current {
            continue;
        }
        conn.execute_batch(sql)?;
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?1, ?2)",
            params![version, now_ms()],
        )?;
    }
    Ok(())
}

/// 单个创作项目的 SQLite 存储层；`&self` 方法内部用 `Mutex<Connection>`
/// 串行化访问，可以安全地放进 `Arc<ProjectContext>` 跨线程共享。
pub struct ProjectContext {
    conn: Mutex<Connection>,
}

impl ProjectContext {
    pub fn open(path: &Path) -> Result<Self, ContextError> {
        let conn = Connection::open(path)?;
        conn.execute_batch("PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;")?;
        apply_migrations(&conn)?;
        Ok(ProjectContext {
            conn: Mutex::new(conn),
        })
    }

    pub fn open_in_memory() -> Result<Self, ContextError> {
        let conn = Connection::open_in_memory()?;
        conn.execute_batch("PRAGMA foreign_keys=ON;")?;
        apply_migrations(&conn)?;
        Ok(ProjectContext {
            conn: Mutex::new(conn),
        })
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, Connection> {
        self.conn
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ProjectRecord {
    pub id: String,
    pub name: String,
    pub topic: Option<String>,
    pub style: Option<String>,
    pub created_at: i64,
    pub updated_at: i64,
}

impl ProjectContext {
    pub fn create_project(
        &self,
        name: &str,
        topic: Option<&str>,
        style: Option<&str>,
    ) -> Result<ProjectRecord, ContextError> {
        let conn = self.lock();
        let id = new_id();
        let now = now_ms();
        conn.execute(
            "INSERT INTO projects (id, name, topic, style, created_at, updated_at) VALUES (?1, ?2, ?3, ?4, ?5, ?5)",
            params![id, name, topic, style, now],
        )?;
        Ok(ProjectRecord {
            id,
            name: name.to_string(),
            topic: topic.map(|s| s.to_string()),
            style: style.map(|s| s.to_string()),
            created_at: now,
            updated_at: now,
        })
    }

    pub fn get_project(&self, id: &str) -> Result<ProjectRecord, ContextError> {
        let conn = self.lock();
        conn.query_row(
            "SELECT id, name, topic, style, created_at, updated_at FROM projects WHERE id = ?1",
            params![id],
            |row| {
                Ok(ProjectRecord {
                    id: row.get(0)?,
                    name: row.get(1)?,
                    topic: row.get(2)?,
                    style: row.get(3)?,
                    created_at: row.get(4)?,
                    updated_at: row.get(5)?,
                })
            },
        )
        .optional()?
        .ok_or_else(|| ContextError::NotFound(format!("project {id}")))
    }

    pub fn update_project_style(&self, id: &str, style: &str) -> Result<(), ContextError> {
        let conn = self.lock();
        let now = now_ms();
        let changed = conn.execute(
            "UPDATE projects SET style = ?1, updated_at = ?2 WHERE id = ?3",
            params![style, now, id],
        )?;
        if changed == 0 {
            return Err(ContextError::NotFound(format!("project {id}")));
        }
        Ok(())
    }

    pub fn list_projects(&self) -> Result<Vec<ProjectRecord>, ContextError> {
        let conn = self.lock();
        let mut stmt = conn.prepare(
            "SELECT id, name, topic, style, created_at, updated_at FROM projects ORDER BY created_at ASC",
        )?;
        let rows = stmt.query_map([], |row| {
            Ok(ProjectRecord {
                id: row.get(0)?,
                name: row.get(1)?,
                topic: row.get(2)?,
                style: row.get(3)?,
                created_at: row.get(4)?,
                updated_at: row.get(5)?,
            })
        })?;
        let mut out = Vec::new();
        for r in rows {
            out.push(r?);
        }
        Ok(out)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ResearchNoteRecord {
    pub id: String,
    pub project_id: String,
    pub content: String,
    pub source: Option<String>,
    pub confidence: Option<f64>,
    pub created_at: i64,
}

impl ProjectContext {
    pub fn add_research_note(
        &self,
        project_id: &str,
        content: &str,
        source: Option<&str>,
        confidence: Option<f64>,
    ) -> Result<ResearchNoteRecord, ContextError> {
        let conn = self.lock();
        let id = new_id();
        let now = now_ms();
        conn.execute(
            "INSERT INTO research_notes (id, project_id, content, source, confidence, created_at) \
             VALUES (?1, ?2, ?3, ?4, ?5, ?6)",
            params![id, project_id, content, source, confidence, now],
        )?;
        Ok(ResearchNoteRecord {
            id,
            project_id: project_id.to_string(),
            content: content.to_string(),
            source: source.map(|s| s.to_string()),
            confidence,
            created_at: now,
        })
    }

    pub fn list_research_notes(
        &self,
        project_id: &str,
    ) -> Result<Vec<ResearchNoteRecord>, ContextError> {
        let conn = self.lock();
        let mut stmt = conn.prepare(
            "SELECT id, project_id, content, source, confidence, created_at FROM research_notes \
             WHERE project_id = ?1 ORDER BY created_at ASC",
        )?;
        let rows = stmt.query_map(params![project_id], |row| {
            Ok(ResearchNoteRecord {
                id: row.get(0)?,
                project_id: row.get(1)?,
                content: row.get(2)?,
                source: row.get(3)?,
                confidence: row.get(4)?,
                created_at: row.get(5)?,
            })
        })?;
        let mut out = Vec::new();
        for r in rows {
            out.push(r?);
        }
        Ok(out)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct InspirationRecord {
    pub id: String,
    pub project_id: String,
    pub content: String,
    pub epistemic_tag: String,
    pub created_at: i64,
}

impl ProjectContext {
    /// 新增一条灵感记录；`epistemic_tag` 缺省或传空白字符串时自动落为
    /// `DEFAULT_METAPHYSICS_TAG`，不允许把标签抹掉（对应
    /// `docs/VISION.md` 四大支柱第 1 条红线）。
    pub fn add_inspiration(
        &self,
        project_id: &str,
        content: &str,
        epistemic_tag: Option<&str>,
    ) -> Result<InspirationRecord, ContextError> {
        let tag = match epistemic_tag {
            Some(t) if !t.trim().is_empty() => t.to_string(),
            _ => DEFAULT_METAPHYSICS_TAG.to_string(),
        };
        let conn = self.lock();
        let id = new_id();
        let now = now_ms();
        conn.execute(
            "INSERT INTO inspirations (id, project_id, content, epistemic_tag, created_at) \
             VALUES (?1, ?2, ?3, ?4, ?5)",
            params![id, project_id, content, tag, now],
        )?;
        Ok(InspirationRecord {
            id,
            project_id: project_id.to_string(),
            content: content.to_string(),
            epistemic_tag: tag,
            created_at: now,
        })
    }

    pub fn list_inspirations(
        &self,
        project_id: &str,
    ) -> Result<Vec<InspirationRecord>, ContextError> {
        let conn = self.lock();
        let mut stmt = conn.prepare(
            "SELECT id, project_id, content, epistemic_tag, created_at FROM inspirations \
             WHERE project_id = ?1 ORDER BY created_at ASC",
        )?;
        let rows = stmt.query_map(params![project_id], |row| {
            Ok(InspirationRecord {
                id: row.get(0)?,
                project_id: row.get(1)?,
                content: row.get(2)?,
                epistemic_tag: row.get(3)?,
                created_at: row.get(4)?,
            })
        })?;
        let mut out = Vec::new();
        for r in rows {
            out.push(r?);
        }
        Ok(out)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct QaReportRecord {
    pub id: String,
    pub project_id: String,
    pub target_kind: String,
    pub target_id: Option<String>,
    pub score: Option<f64>,
    pub passed: bool,
    pub failure_stage: Option<String>,
    pub details: Option<String>,
    pub created_at: i64,
}

/// `get_provenance_for_artifact` 的原始查询行（8 列），抽成类型别名以消除
/// `clippy::type_complexity`。
type ProvenanceRow = (String, String, String, String, String, String, String, i64);

impl ProjectContext {
    /// 记录一次质检结果；`passed=false` 时必须给出 `failure_stage`
    /// （例如 `"subtitle"`/`"script"`/`"shot"`/`"audio"`），调度器据此
    /// 只重做出问题的环节，对应补充指令「三.3」「六.场景 B」。
    #[allow(clippy::too_many_arguments)] // 质检报告按行写库、参数与列一一对应，显式豁免 clippy 参数上限
    pub fn add_qa_report(
        &self,
        project_id: &str,
        target_kind: &str,
        target_id: Option<&str>,
        score: Option<f64>,
        passed: bool,
        failure_stage: Option<&str>,
        details: Option<&str>,
    ) -> Result<QaReportRecord, ContextError> {
        if !passed && failure_stage.is_none() {
            return Err(ContextError::InvalidState(
                "failing QA report must set failure_stage so the scheduler knows which skill to re-run"
                    .to_string(),
            ));
        }
        let conn = self.lock();
        let id = new_id();
        let now = now_ms();
        conn.execute(
            "INSERT INTO qa_reports (id, project_id, target_kind, target_id, score, passed, failure_stage, details, created_at) \
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9)",
            params![id, project_id, target_kind, target_id, score, passed as i64, failure_stage, details, now],
        )?;
        Ok(QaReportRecord {
            id,
            project_id: project_id.to_string(),
            target_kind: target_kind.to_string(),
            target_id: target_id.map(|s| s.to_string()),
            score,
            passed,
            failure_stage: failure_stage.map(|s| s.to_string()),
            details: details.map(|s| s.to_string()),
            created_at: now,
        })
    }

    /// 查询当前项目所有未通过的质检记录，供调度器做"只重做故障环节"路由。
    pub fn list_failing_qa_reports(
        &self,
        project_id: &str,
    ) -> Result<Vec<QaReportRecord>, ContextError> {
        let conn = self.lock();
        let mut stmt = conn.prepare(
            "SELECT id, project_id, target_kind, target_id, score, passed, failure_stage, details, created_at \
             FROM qa_reports WHERE project_id = ?1 AND passed = 0 ORDER BY created_at ASC",
        )?;
        let rows = stmt.query_map(params![project_id], |row| {
            Ok(QaReportRecord {
                id: row.get(0)?,
                project_id: row.get(1)?,
                target_kind: row.get(2)?,
                target_id: row.get(3)?,
                score: row.get(4)?,
                passed: row.get::<_, i64>(5)? != 0,
                failure_stage: row.get(6)?,
                details: row.get(7)?,
                created_at: row.get(8)?,
            })
        })?;
        let mut out = Vec::new();
        for r in rows {
            out.push(r?);
        }
        Ok(out)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct ProvenanceRecord {
    pub id: String,
    pub project_id: String,
    pub artifact_id: String,
    pub skill_id: String,
    pub skill_version: String,
    pub input_hash: String,
    pub upstream_artifact_ids: Vec<String>,
    pub created_at: i64,
}

impl ProjectContext {
    /// 记录一个产物的来源：由哪个技能、哪个版本、哪组参数（`input_hash`）
    /// 生成，以及它依赖的上游产物 id 列表（对应补充指令「三.1」）。
    pub fn record_provenance(
        &self,
        project_id: &str,
        artifact_id: &str,
        skill_id: &str,
        skill_version: &str,
        input_hash: &str,
        upstream_artifact_ids: &[String],
    ) -> Result<ProvenanceRecord, ContextError> {
        let conn = self.lock();
        let id = new_id();
        let now = now_ms();
        let upstream_json = serde_json::to_string(upstream_artifact_ids).map_err(|e| {
            ContextError::InvalidState(format!("failed to encode upstream_artifact_ids: {e}"))
        })?;
        conn.execute(
            "INSERT INTO provenance (id, project_id, artifact_id, skill_id, skill_version, input_hash, upstream_artifact_ids, created_at) \
             VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8)",
            params![id, project_id, artifact_id, skill_id, skill_version, input_hash, upstream_json, now],
        )?;
        Ok(ProvenanceRecord {
            id,
            project_id: project_id.to_string(),
            artifact_id: artifact_id.to_string(),
            skill_id: skill_id.to_string(),
            skill_version: skill_version.to_string(),
            input_hash: input_hash.to_string(),
            upstream_artifact_ids: upstream_artifact_ids.to_vec(),
            created_at: now,
        })
    }

    fn get_provenance_for_artifact(
        &self,
        project_id: &str,
        artifact_id: &str,
    ) -> Result<Option<ProvenanceRecord>, ContextError> {
        let conn = self.lock();
        let raw: Option<ProvenanceRow> = conn
            .query_row(
                "SELECT id, project_id, artifact_id, skill_id, skill_version, input_hash, upstream_artifact_ids, created_at \
                 FROM provenance WHERE project_id = ?1 AND artifact_id = ?2 ORDER BY created_at DESC LIMIT 1",
                params![project_id, artifact_id],
                |row| {
                    Ok((
                        row.get(0)?,
                        row.get(1)?,
                        row.get(2)?,
                        row.get(3)?,
                        row.get(4)?,
                        row.get(5)?,
                        row.get(6)?,
                        row.get(7)?,
                    ))
                },
            )
            .optional()?;

        let Some((
            record_id,
            record_project_id,
            record_artifact_id,
            skill_id,
            skill_version,
            input_hash,
            upstream_json,
            created_at,
        )) = raw
        else {
            return Ok(None);
        };

        let upstream_artifact_ids: Vec<String> =
            serde_json::from_str(&upstream_json).map_err(|e| {
                ContextError::InvalidState(format!("corrupt upstream_artifact_ids JSON: {e}"))
            })?;

        Ok(Some(ProvenanceRecord {
            id: record_id,
            project_id: record_project_id,
            artifact_id: record_artifact_id,
            skill_id,
            skill_version,
            input_hash,
            upstream_artifact_ids,
            created_at,
        }))
    }

    /// 回溯某个产物的来源链：先找到它自己的 provenance 记录，再递归查它
    /// `upstream_artifact_ids` 里每个上游产物各自的 provenance 记录，
    /// 直到没有更多上游（对应补充指令「三.1」"可追溯到由哪个技能、
    /// 哪个版本、哪组参数生成"）。
    pub fn trace_provenance_chain(
        &self,
        project_id: &str,
        artifact_id: &str,
    ) -> Result<Vec<ProvenanceRecord>, ContextError> {
        let mut chain = Vec::new();
        let mut frontier = vec![artifact_id.to_string()];
        let mut visited = std::collections::HashSet::new();

        while let Some(current) = frontier.pop() {
            if !visited.insert(current.clone()) {
                continue;
            }
            if let Some(record) = self.get_provenance_for_artifact(project_id, &current)? {
                frontier.extend(record.upstream_artifact_ids.clone());
                chain.push(record);
            }
        }
        Ok(chain)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn schema_initializes_on_in_memory_open() {
        let ctx = ProjectContext::open_in_memory().expect("open in-memory context");
        let projects = ctx.list_projects().expect("list projects on fresh schema");
        assert!(projects.is_empty());
    }

    #[test]
    fn migrations_are_idempotent_across_reopen_on_file() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("project_context.sqlite3");

        {
            let ctx = ProjectContext::open(&path).expect("first open");
            ctx.create_project("第一部短片", Some("秋收"), None)
                .expect("create project");
        }
        {
            // 重新打开同一个文件，迁移必须是幂等的：不重复建表、不报错、数据还在。
            let ctx = ProjectContext::open(&path).expect("second open");
            let projects = ctx.list_projects().expect("list after reopen");
            assert_eq!(projects.len(), 1);
            assert_eq!(projects[0].name, "第一部短片");
        }
    }

    #[test]
    fn create_and_get_project_roundtrip() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let created = ctx
            .create_project("项目A", Some("主题A"), Some("水墨风"))
            .unwrap();
        let fetched = ctx.get_project(&created.id).unwrap();
        assert_eq!(created, fetched);
    }

    #[test]
    fn get_missing_project_returns_not_found() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let err = ctx.get_project("does-not-exist");
        assert!(matches!(err, Err(ContextError::NotFound(_))));
    }

    #[test]
    fn update_project_style_persists() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let created = ctx.create_project("项目B", None, None).unwrap();
        ctx.update_project_style(&created.id, "赛博朋克").unwrap();
        let fetched = ctx.get_project(&created.id).unwrap();
        assert_eq!(fetched.style, Some("赛博朋克".to_string()));
        assert!(fetched.updated_at >= created.updated_at);
    }

    #[test]
    fn inspiration_defaults_to_metaphysics_tag_when_not_provided() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let project = ctx.create_project("灵感项目", None, None).unwrap();
        let inspiration = ctx
            .add_inspiration(&project.id, "紫微斗数：命宫逢紫微，象征主导地位", None)
            .unwrap();
        assert_eq!(inspiration.epistemic_tag, DEFAULT_METAPHYSICS_TAG);
    }

    #[test]
    fn inspiration_rejects_blank_tag_override_and_falls_back_to_default() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let project = ctx.create_project("灵感项目2", None, None).unwrap();
        let inspiration = ctx
            .add_inspiration(&project.id, "奇门遁甲：开门临值符", Some("   "))
            .unwrap();
        assert_eq!(inspiration.epistemic_tag, DEFAULT_METAPHYSICS_TAG);
    }

    #[test]
    fn research_note_list_is_ordered_by_creation() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let project = ctx.create_project("研究项目", None, None).unwrap();
        ctx.add_research_note(
            &project.id,
            "来源 A 的摘录",
            Some("https://a.example"),
            Some(0.6),
        )
        .unwrap();
        ctx.add_research_note(
            &project.id,
            "来源 B 的摘录",
            Some("https://b.example"),
            Some(0.4),
        )
        .unwrap();
        let notes = ctx.list_research_notes(&project.id).unwrap();
        assert_eq!(notes.len(), 2);
        assert_eq!(notes[0].content, "来源 A 的摘录");
    }

    #[test]
    fn qa_report_without_failure_stage_is_rejected_when_failing() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let project = ctx.create_project("质检项目", None, None).unwrap();
        let err = ctx.add_qa_report(
            &project.id,
            "shot",
            Some("shot-003"),
            Some(0.2),
            false,
            None,
            Some("画面模糊"),
        );
        assert!(matches!(err, Err(ContextError::InvalidState(_))));
    }

    #[test]
    fn failing_qa_reports_are_queryable_for_targeted_rework() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let project = ctx.create_project("质检项目2", None, None).unwrap();
        ctx.add_qa_report(
            &project.id,
            "shot",
            Some("shot-001"),
            Some(0.9),
            true,
            None,
            None,
        )
        .unwrap();
        ctx.add_qa_report(
            &project.id,
            "subtitle",
            Some("sub-002"),
            Some(0.3),
            false,
            Some("subtitle_timing_drift"),
            Some("字幕与配音时间戳偏差超过 200ms"),
        )
        .unwrap();

        let failing = ctx.list_failing_qa_reports(&project.id).unwrap();
        assert_eq!(failing.len(), 1);
        assert_eq!(failing[0].target_kind, "subtitle");
        assert_eq!(
            failing[0].failure_stage.as_deref(),
            Some("subtitle_timing_drift")
        );
    }

    #[test]
    fn provenance_chain_traces_back_through_upstream_artifacts() {
        let ctx = ProjectContext::open_in_memory().unwrap();
        let project = ctx.create_project("溯源项目", None, None).unwrap();

        ctx.record_provenance(
            &project.id,
            "artifact-research-001",
            "skill.research",
            "0.1.0",
            "hash-input-0",
            &[],
        )
        .unwrap();

        ctx.record_provenance(
            &project.id,
            "artifact-script-001",
            "skill.script-storyboard",
            "0.1.0",
            "hash-input-1",
            &["artifact-research-001".to_string()],
        )
        .unwrap();

        ctx.record_provenance(
            &project.id,
            "artifact-shot-001",
            "skill.shot-gen",
            "0.2.0",
            "hash-input-2",
            &["artifact-script-001".to_string()],
        )
        .unwrap();

        let chain = ctx
            .trace_provenance_chain(&project.id, "artifact-shot-001")
            .unwrap();
        let skill_ids: Vec<&str> = chain.iter().map(|r| r.skill_id.as_str()).collect();
        assert_eq!(chain.len(), 3);
        assert!(skill_ids.contains(&"skill.shot-gen"));
        assert!(skill_ids.contains(&"skill.script-storyboard"));
        assert!(skill_ids.contains(&"skill.research"));
    }
}
