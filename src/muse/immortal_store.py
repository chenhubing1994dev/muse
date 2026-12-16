"""Muse Immortal (万道纪元) M0-B Core Data Foundation.

Implements:
1. Local single-user owner profile (`immortal_profiles`) with stable `profile_id`
   (never conflating fixed labels like `user:local-dashboard` with real identity).
2. Append-only Personal Growth Event Ledger (`immortal_growth_events`) with:
   - strict idempotency (`idempotency_key` UNIQUE)
   - server-side rule-versioned scoring (`RULE_VERSION = "immortal_v1.0"`)
   - deterministic score & realm recomputation from verified real events only
   - strict separation of user actions, agent candidates, external verifications,
     project milestones, and AI simulations (simulations/candidates NEVER add official score)
   - non-punitive decline/rest/defer semantics (NEVER deducts existing growth)
   - explicit revocation & correction audit trail
3. Goals (`immortal_goals`) and Daily Destiny actions (`immortal_daily_actions`)
   that reference Muse Commander / TaskQueue tickets by ID without duplicating TaskQueue.
4. Personal Data Inventory, full Export bundle, Memory retraction, and
   audited Profile Deactivation / Hard Deletion across linked tables.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from muse.dual_track_memory import DualTrackMemory
from muse.philosophy import PhilosophyStore

SCHEMA_VERSION = 1
RULE_VERSION = "immortal_v1.0"

DIMENSIONS: tuple[dict[str, str], ...] = (
    {
        "key": "lingli",
        "name": "灵力",
        "theme": "综合能力与专注学习",
        "boundary": "反映学习与专注行动记录，非智力或医学能量测量",
    },
    {
        "key": "yangqi",
        "name": "阳气",
        "theme": "精力与行动节律",
        "boundary": "反映用户自主记录的行动状态，非生理或体质诊断",
    },
    {
        "key": "liliang",
        "name": "力量",
        "theme": "执行力与解决问题",
        "boundary": "反映任务推进与问题解决记录，训练需注意安全边界",
    },
    {
        "key": "tipo",
        "name": "体魄",
        "theme": "自主体能与身体活动",
        "boundary": "反映用户自选身体活动与恢复记录，非健康或医学诊断",
    },
    {
        "key": "linggan",
        "name": "灵感",
        "theme": "创意、探索与作品产出",
        "boundary": "反映探索与创作记录，灵感数量不代表作品质量",
    },
    {
        "key": "xinjing",
        "name": "心境",
        "theme": "专注、平衡与自我反思",
        "boundary": "反映用户自愿记录的反思与平衡习惯，非心理诊断",
    },
)
DIMENSION_KEYS = frozenset(item["key"] for item in DIMENSIONS)

TWELVE_DAO_PATHS: tuple[dict[str, str], ...] = (
    {"key": "tipo_dao", "name": "体魄道", "dimension": "tipo", "summary": "自主运动、耐力与恢复习惯"},
    {"key": "yangsheng_dao", "name": "养生道", "dimension": "yangqi", "summary": "作息节律、日常活力与休息平衡"},
    {"key": "zhihui_dao", "name": "智慧道", "dimension": "lingli", "summary": "深度阅读、编程、技能学习与思考"},
    {"key": "linggan_dao", "name": "灵感道", "dimension": "linggan", "summary": "跨界探索、创意记录与灵感碰撞"},
    {"key": "jiyi_dao", "name": "技艺道", "dimension": "liliang", "summary": "摄影、手艺、工程等专业技艺精进"},
    {"key": "caifu_dao", "name": "财富道", "dimension": "liliang", "summary": "真实项目交付、职业与商业价值积累"},
    {"key": "xinjing_dao", "name": "心境道", "dimension": "xinjing", "summary": "复盘、专注练习与情绪自我觉察"},
    {"key": "shejiao_dao", "name": "社交道", "dimension": "yangqi", "summary": "真诚连接、协作与沟通表达"},
    {"key": "tansuo_dao", "name": "探索道", "dimension": "linggan", "summary": "新领域体验、旅行观察与好奇实践"},
    {"key": "chuangzuo_dao", "name": "创作道", "dimension": "linggan", "summary": "写作、影像、代码与可展示作品"},
    {"key": "zilv_dao", "name": "自律道", "dimension": "liliang", "summary": "把长期愿望拆成每天可完成的小步"},
    {"key": "wudao_dao", "name": "悟道", "dimension": "xinjing", "summary": "方法论沉淀、长期复盘与价值澄清"},
)
DAO_PATH_KEYS = frozenset(item["key"] for item in TWELVE_DAO_PATHS)

REALMS: tuple[dict[str, Any], ...] = (
    {"level": 1, "key": "fanren", "name": "凡尘启灵", "min_score": 0, "tagline": "立下道心，迈出第一步"},
    {"level": 2, "key": "lianqi", "name": "炼气初成", "min_score": 40, "tagline": "微行成习，气机渐稳"},
    {"level": 3, "key": "zhuji", "name": "筑基凝元", "min_score": 120, "tagline": "目标清晰，真实行动可验证"},
    {"level": 4, "key": "jindan", "name": "金丹大道", "min_score": 260, "tagline": "跨周推进，形成稳定作品与方法"},
    {"level": 5, "key": "yuanying", "name": "元婴破境", "min_score": 480, "tagline": "现实项目落地，经验持续复利"},
    {"level": 6, "key": "huashen", "name": "化神通玄", "min_score": 800, "tagline": "知行合一，多道贯通"},
    {"level": 7, "key": "dacheng", "name": "大乘万道", "min_score": 1300, "tagline": "创造改变现实，生生不息"},
)

VALID_ACTOR_KINDS = frozenset({"user", "agent", "external_tool", "system"})
VALID_EVENT_TYPES = frozenset(
    {
        "user_completed",
        "user_confirmed",
        "agent_observed_candidate",
        "external_verified",
        "project_milestone",
        "ai_simulation",
        "user_rest_or_decline",
        "correction",
    }
)
VALID_SOURCE_TYPES = frozenset(
    {
        "user_action",
        "agent_execution",
        "external_tool",
        "project_milestone",
        "simulation",
        "system_event",
    }
)
VALID_VERIFICATION_STATUSES = frozenset(
    {
        "user_confirmed",
        "external_verified",
        "candidate_unverified",
        "simulation_only",
        "revoked",
    }
)
OFFICIAL_EVENT_TYPES = frozenset(
    {"user_completed", "user_confirmed", "external_verified", "project_milestone"}
)
OFFICIAL_VERIFICATION_STATUSES = frozenset({"user_confirmed", "external_verified"})

# Rule v1.0 deterministic scoring table (never trusted from client input)
RULE_V1_BASE_SCORES: dict[str, int] = {
    "user_completed": 15,
    "user_confirmed": 12,
    "external_verified": 20,
    "project_milestone": 35,
    "agent_observed_candidate": 0,
    "ai_simulation": 0,
    "user_rest_or_decline": 0,
    "correction": 0,
}

CONFIRM_DEACTIVATE_PHRASE = "CONFIRM-DEACTIVATE-IMMORTAL-PROFILE"
CONFIRM_HARD_DELETE_PHRASE = "CONFIRM-DELETE-IMMORTAL-PROFILE"


class ImmortalStoreError(ValueError):
    """Domain validation error for Muse Immortal store operations."""


class ImmortalAccessError(PermissionError):
    """Cross-profile isolation or authorization violation."""


def resolve_immortal_paths(workspace_root: str | Path) -> dict[str, Path]:
    """Resolve canonical SQLite paths under workspace_root without touching unrelated DBs."""
    ws = Path(workspace_root).resolve()
    from muse.commander_routes import commander_root_for

    return {
        "workspace_root": ws,
        "immortal_db": ws / "data" / "immortal" / "immortal.sqlite3",
        "memory_db": ws / "data" / "memory" / "memory.sqlite3",
        "philosophy_db": ws / "data" / "philosophy" / "philosophy.sqlite3",
        "commander_tasks_db": commander_root_for(ws) / "tasks.sqlite3",
        "agents_db": ws / "data" / "agents" / "agents.sqlite3",
        "capabilities_db": ws / "data" / "capabilities" / "capabilities.sqlite3",
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_str() -> str:
    return date.today().isoformat()


def _clean_text(value: Any, field: str, max_len: int, *, required: bool = True) -> str:
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise ImmortalStoreError(f"{field} must be a string")
    cleaned = value.strip()
    if required and not cleaned:
        raise ImmortalStoreError(f"{field} is required")
    if len(cleaned) > max_len:
        raise ImmortalStoreError(f"{field} exceeds maximum length of {max_len}")
    return cleaned


def compute_realm(total_score: int) -> dict[str, Any]:
    """Compute current cultivation realm and next milestone from recomputed official score."""
    safe_score = max(0, int(total_score))
    current = REALMS[0]
    next_realm: dict[str, Any] | None = None
    for idx, realm in enumerate(REALMS):
        if safe_score >= realm["min_score"]:
            current = realm
            next_realm = REALMS[idx + 1] if idx + 1 < len(REALMS) else None
        else:
            break
    if next_realm is not None:
        span = max(1, next_realm["min_score"] - current["min_score"])
        progress_pct = min(100, int(((safe_score - current["min_score"]) / span) * 100))
        points_to_next = max(0, next_realm["min_score"] - safe_score)
    else:
        progress_pct = 100
        points_to_next = 0
    return {
        "level": current["level"],
        "key": current["key"],
        "name": current["name"],
        "tagline": current["tagline"],
        "total_score": safe_score,
        "next_realm_name": next_realm["name"] if next_realm else None,
        "next_realm_score": next_realm["min_score"] if next_realm else None,
        "points_to_next": points_to_next,
        "progress_pct": progress_pct,
        "rule_version": RULE_VERSION,
    }


def compute_rule_score(
    *,
    event_type: str,
    source_type: str,
    verification_status: str,
    evidence_ref: str,
) -> tuple[int, bool]:
    """Deterministic server-side scoring rule (v1.0).

    Returns ``(score_delta, counts_as_official)``.
    - AI simulation and unverified agent candidates NEVER yield official score.
    - User decline/rest/defer NEVER deducts score (always 0).
    - Official growth requires verified status AND non-empty evidence_ref.
    """
    if event_type not in VALID_EVENT_TYPES:
        raise ImmortalStoreError(f"unsupported event_type: {event_type}")
    if source_type not in VALID_SOURCE_TYPES:
        raise ImmortalStoreError(f"unsupported source_type: {source_type}")
    if verification_status not in VALID_VERIFICATION_STATUSES:
        raise ImmortalStoreError(f"unsupported verification_status: {verification_status}")

    if source_type == "simulation" or event_type == "ai_simulation":
        return 0, False
    if event_type in {"agent_observed_candidate", "user_rest_or_decline", "correction"}:
        return 0, False
    if event_type in OFFICIAL_EVENT_TYPES and verification_status in OFFICIAL_VERIFICATION_STATUSES:
        if not evidence_ref.strip():
            raise ImmortalStoreError("official growth events require non-empty evidence_ref")
        return RULE_V1_BASE_SCORES[event_type], True
    return 0, False


_SCHEMA_INIT_LOCK = threading.Lock()
_INITIALIZED_DBS: dict[str, tuple[int, int]] = {}


class ImmortalStore:
    """SQLite-backed M0-B + M1 store for Muse Immortal."""

    def __init__(
        self,
        workspace_root: str | Path,
        *,
        db_path: str | Path | None = None,
        memory_db: str | Path | None = None,
        philosophy_db: str | Path | None = None,
    ) -> None:
        paths = resolve_immortal_paths(workspace_root)
        self.workspace_root = paths["workspace_root"]
        self.db_path = Path(db_path).resolve() if db_path else paths["immortal_db"]
        self.memory_db = Path(memory_db).resolve() if memory_db else paths["memory_db"]
        self.philosophy_db = Path(philosophy_db).resolve() if philosophy_db else paths["philosophy_db"]
        self.commander_tasks_db = paths["commander_tasks_db"]

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, timeout=10)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA busy_timeout=10000")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA temp_store=MEMORY")
        self._conn.execute("PRAGMA foreign_keys=ON")

        db_key = str(self.db_path)
        need_init = True
        try:
            st = self.db_path.stat()
            if st.st_size > 0:
                sig = (int(st.st_ino), int(st.st_ctime_ns))
                with _SCHEMA_INIT_LOCK:
                    if _INITIALIZED_DBS.get(db_key) == sig:
                        need_init = False
        except OSError:
            pass
        if need_init:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._init_schema()
            try:
                st2 = self.db_path.stat()
                if st2.st_size > 0:
                    with _SCHEMA_INIT_LOCK:
                        _INITIALIZED_DBS[db_key] = (int(st2.st_ino), int(st2.st_ctime_ns))
            except OSError:
                pass

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> ImmortalStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _init_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS immortal_schema_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS immortal_profiles (
                profile_id TEXT PRIMARY KEY,
                owner_scope TEXT NOT NULL DEFAULT 'local_single_user',
                nickname TEXT NOT NULL,
                avatar_style TEXT NOT NULL DEFAULT 'star_robe',
                mentor_persona TEXT NOT NULL DEFAULT 'xiaoyao',
                spirit_root_json TEXT NOT NULL DEFAULT '{}',
                dao_heart_json TEXT NOT NULL DEFAULT '{}',
                selected_paths_json TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK(status IN ('active', 'deactivated', 'deleted')),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                deleted_at TEXT
            );

            CREATE TABLE IF NOT EXISTS immortal_goals (
                goal_id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL REFERENCES immortal_profiles(profile_id) ON DELETE CASCADE,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                dao_path TEXT NOT NULL DEFAULT 'zhihui_dao',
                dimension TEXT NOT NULL DEFAULT 'lingli',
                target_days INTEGER NOT NULL DEFAULT 7,
                status TEXT NOT NULL DEFAULT 'active'
                    CHECK(status IN ('active', 'paused', 'completed', 'archived')),
                mentor_notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_immortal_goals_profile
                ON immortal_goals(profile_id, status, updated_at DESC);

            CREATE TABLE IF NOT EXISTS immortal_daily_actions (
                action_id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL REFERENCES immortal_profiles(profile_id) ON DELETE CASCADE,
                goal_id TEXT REFERENCES immortal_goals(goal_id) ON DELETE SET NULL,
                action_date TEXT NOT NULL,
                slot TEXT NOT NULL DEFAULT 'primary'
                    CHECK(slot IN ('primary', 'alt_1', 'alt_2')),
                title TEXT NOT NULL,
                concrete_step TEXT NOT NULL,
                verification_hint TEXT NOT NULL DEFAULT '',
                reason TEXT NOT NULL DEFAULT '',
                dimension TEXT NOT NULL DEFAULT 'lingli',
                estimated_minutes INTEGER NOT NULL DEFAULT 20,
                risk_level TEXT NOT NULL DEFAULT 'low'
                    CHECK(risk_level IN ('low', 'medium', 'high')),
                status TEXT NOT NULL DEFAULT 'recommended'
                    CHECK(status IN ('recommended', 'accepted', 'dispatched', 'completed', 'rejected', 'deferred', 'resting')),
                commander_ticket_id TEXT,
                evidence_summary TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_immortal_actions_profile_date
                ON immortal_daily_actions(profile_id, action_date DESC, slot);

            CREATE TABLE IF NOT EXISTS immortal_growth_events (
                event_id TEXT PRIMARY KEY,
                idempotency_key TEXT NOT NULL UNIQUE,
                profile_id TEXT NOT NULL REFERENCES immortal_profiles(profile_id) ON DELETE CASCADE,
                actor_kind TEXT NOT NULL
                    CHECK(actor_kind IN ('user', 'agent', 'external_tool', 'system')),
                event_type TEXT NOT NULL
                    CHECK(event_type IN (
                        'user_completed', 'user_confirmed', 'agent_observed_candidate',
                        'external_verified', 'project_milestone', 'ai_simulation',
                        'user_rest_or_decline', 'correction'
                    )),
                source_type TEXT NOT NULL
                    CHECK(source_type IN (
                        'user_action', 'agent_execution', 'external_tool',
                        'project_milestone', 'simulation', 'system_event'
                    )),
                source_ref TEXT NOT NULL,
                goal_id TEXT,
                action_id TEXT,
                dimension TEXT NOT NULL,
                evidence_ref TEXT NOT NULL DEFAULT '',
                authorization_ref TEXT NOT NULL DEFAULT '',
                verification_status TEXT NOT NULL
                    CHECK(verification_status IN (
                        'user_confirmed', 'external_verified',
                        'candidate_unverified', 'simulation_only', 'revoked'
                    )),
                rule_version TEXT NOT NULL,
                score_delta INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                corrected_by TEXT,
                revoked_at TEXT,
                revoked_reason TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_immortal_events_profile_created
                ON immortal_growth_events(profile_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS immortal_audit_log (
                audit_id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                action TEXT NOT NULL,
                actor TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_immortal_audit_profile
                ON immortal_audit_log(profile_id, created_at DESC);
            """
        )
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS immortal_mentor_messages (
                msg_id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL REFERENCES immortal_profiles(profile_id) ON DELETE CASCADE,
                role TEXT NOT NULL CHECK(role IN ('user', 'mentor')),
                content TEXT NOT NULL,
                model_id TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_immortal_mentor_messages_profile
                ON immortal_mentor_messages(profile_id, created_at DESC);
            CREATE TABLE IF NOT EXISTS immortal_connectors (
                connector_id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL REFERENCES immortal_profiles(profile_id) ON DELETE CASCADE,
                connector_type TEXT NOT NULL CHECK(connector_type IN ('local_ics_calendar', 'local_activity_csv')),
                scope TEXT NOT NULL,
                consent_status TEXT NOT NULL CHECK(consent_status IN ('granted', 'revoked')),
                imported_count INTEGER NOT NULL DEFAULT 0,
                last_synced_at TEXT NOT NULL,
                revoked_at TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_immortal_connectors_profile
                ON immortal_connectors(profile_id, last_synced_at DESC);
            CREATE TABLE IF NOT EXISTS immortal_custom_sects (
                sect_id TEXT PRIMARY KEY,
                founder_profile_id TEXT NOT NULL REFERENCES immortal_profiles(profile_id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                dao_path TEXT NOT NULL,
                dimension TEXT NOT NULL,
                creed TEXT NOT NULL DEFAULT '',
                challenge_title TEXT NOT NULL DEFAULT '',
                invite_code TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_immortal_custom_sects_founder
                ON immortal_custom_sects(founder_profile_id, created_at DESC);
            CREATE TABLE IF NOT EXISTS immortal_sect_disciples (
                disciple_id TEXT PRIMARY KEY,
                sect_id TEXT NOT NULL REFERENCES immortal_custom_sects(sect_id) ON DELETE CASCADE,
                founder_profile_id TEXT NOT NULL REFERENCES immortal_profiles(profile_id) ON DELETE CASCADE,
                disciple_name TEXT NOT NULL,
                disciple_kind TEXT NOT NULL CHECK(disciple_kind IN ('local_member', 'invited_peer', 'ai_avatar')),
                role_title TEXT NOT NULL DEFAULT '记名弟子',
                bound_agent_id TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                joined_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_immortal_sect_disciples_sect
                ON immortal_sect_disciples(sect_id, joined_at DESC);
            """
        )
        self._conn.execute(
            "INSERT OR IGNORE INTO immortal_schema_meta(key, value) VALUES('schema_version', ?)",
            (str(SCHEMA_VERSION),),
        )
        self._conn.commit()

    def append_mentor_message(
        self,
        profile_id: str,
        *,
        role: str,
        content: str,
        model_id: str = "",
    ) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        if role not in {"user", "mentor"}:
            raise ImmortalStoreError("role must be user or mentor")
        clean = str(content or "").strip()[:16000]
        if not clean:
            raise ImmortalStoreError("message content cannot be empty")
        msg_id = f"mmsg_{uuid.uuid4().hex[:16]}"
        now = _now_iso()
        self._conn.execute(
            "INSERT INTO immortal_mentor_messages(msg_id, profile_id, role, content, model_id, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (msg_id, profile_id, role, clean, str(model_id or "")[:120], now),
        )
        self._conn.commit()
        return {
            "msg_id": msg_id,
            "profile_id": profile_id,
            "role": role,
            "content": clean,
            "model_id": str(model_id or "")[:120],
            "created_at": now,
        }

    def list_mentor_messages(self, profile_id: str, *, limit: int = 20) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM immortal_mentor_messages WHERE profile_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (profile_id, max(1, min(100, int(limit)))),
        ).fetchall()
        items = [dict(r) for r in rows]
        items.reverse()
        return items

    def clear_mentor_messages(self, profile_id: str) -> int:
        self.require_active_profile(profile_id)
        cur = self._conn.execute(
            "DELETE FROM immortal_mentor_messages WHERE profile_id = ?",
            (profile_id,),
        )
        self._conn.commit()
        return int(cur.rowcount or 0)

    def upsert_connector_sync(
        self,
        profile_id: str,
        *,
        connector_type: str,
        scope: str,
        imported_count: int,
    ) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        if connector_type not in {"local_ics_calendar", "local_activity_csv"}:
            raise ImmortalStoreError(f"unsupported connector_type: {connector_type}")
        now = _now_iso()
        existing = self._conn.execute(
            "SELECT * FROM immortal_connectors WHERE profile_id = ? AND connector_type = ?",
            (profile_id, connector_type),
        ).fetchone()
        if existing is not None:
            cid = str(existing["connector_id"])
            total = int(existing["imported_count"]) + max(0, int(imported_count))
            self._conn.execute(
                """UPDATE immortal_connectors
                   SET scope = ?, consent_status = 'granted', imported_count = ?,
                       last_synced_at = ?, revoked_at = NULL
                   WHERE connector_id = ?""",
                (str(scope)[:80], total, now, cid),
            )
            self._audit(profile_id, "connector_synced", "user", {"connector_id": cid, "connector_type": connector_type, "imported_count": imported_count})
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM immortal_connectors WHERE connector_id = ?", (cid,)).fetchone()
            return dict(row)
        cid = f"conn_{uuid.uuid4().hex[:14]}"
        self._conn.execute(
            """INSERT INTO immortal_connectors
               (connector_id, profile_id, connector_type, scope, consent_status, imported_count, last_synced_at, revoked_at, created_at)
               VALUES (?, ?, ?, ?, 'granted', ?, ?, NULL, ?)""",
            (cid, profile_id, connector_type, str(scope)[:80], max(0, int(imported_count)), now, now),
        )
        self._audit(profile_id, "connector_granted", "user", {"connector_id": cid, "connector_type": connector_type, "scope": scope})
        self._conn.commit()
        row = self._conn.execute("SELECT * FROM immortal_connectors WHERE connector_id = ?", (cid,)).fetchone()
        return dict(row)

    def list_connectors(self, profile_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM immortal_connectors WHERE profile_id = ? ORDER BY last_synced_at DESC",
            (profile_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def revoke_connector(
        self,
        profile_id: str,
        connector_id: str,
        *,
        revoke_unverified_candidates: bool = True,
    ) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        row = self._conn.execute(
            "SELECT * FROM immortal_connectors WHERE connector_id = ? AND profile_id = ?",
            (connector_id, profile_id),
        ).fetchone()
        if row is None:
            raise ImmortalAccessError(f"connector {connector_id} not accessible for profile {profile_id}")
        now = _now_iso()
        self._conn.execute(
            "UPDATE immortal_connectors SET consent_status = 'revoked', revoked_at = ? WHERE connector_id = ?",
            (now, connector_id),
        )
        revoked_candidates = 0
        if revoke_unverified_candidates:
            ctype = str(row["connector_type"])
            cur = self._conn.execute(
                """UPDATE immortal_growth_events
                   SET revoked_at = ?, revoked_reason = ?
                   WHERE profile_id = ?
                     AND verification_status = 'candidate_unverified'
                     AND revoked_at IS NULL
                     AND source_ref LIKE ?""",
                (now, f"connector_revoked:{connector_id}", profile_id, f"{ctype}:%"),
            )
            revoked_candidates = int(cur.rowcount or 0)
        self._audit(
            profile_id,
            "connector_revoked",
            "user",
            {"connector_id": connector_id, "revoked_candidates": revoked_candidates},
        )
        self._conn.commit()
        updated = self._conn.execute("SELECT * FROM immortal_connectors WHERE connector_id = ?", (connector_id,)).fetchone()
        return {"connector": dict(updated), "revoked_candidates": revoked_candidates}

    # ------------------------------------------------------------------ 自创宗门与招收弟子

    def create_custom_sect(
        self,
        profile_id: str,
        *,
        name: str,
        dao_path: str,
        dimension: str,
        creed: str = "",
        challenge_title: str = "",
    ) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        clean_name = _clean_text(name, "name", 48)
        if dao_path not in DAO_PATH_KEYS:
            raise ImmortalStoreError(f"unsupported dao_path: {dao_path}")
        if dimension not in DIMENSION_KEYS:
            raise ImmortalStoreError(f"unsupported dimension: {dimension}")
        clean_creed = _clean_text(creed, "creed", 240, required=False) or "现实修行，互相成就，不设惩罚焦虑"
        clean_challenge = _clean_text(challenge_title, "challenge_title", 120, required=False) or f"7日{clean_name}入门试炼"
        sect_id = f"csect_{uuid.uuid4().hex[:12]}"
        invite_code = f"SECT-{hashlib.sha256(f'{sect_id}:{profile_id}'.encode('utf-8')).hexdigest()[:8].upper()}"
        now = _now_iso()
        self._conn.execute(
            """INSERT INTO immortal_custom_sects
               (sect_id, founder_profile_id, name, dao_path, dimension, creed, challenge_title, invite_code, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (sect_id, profile_id, clean_name, dao_path, dimension, clean_creed, clean_challenge, invite_code, now),
        )
        self._audit(profile_id, "custom_sect_founded", "user", {"sect_id": sect_id, "name": clean_name, "invite_code": invite_code})
        self._conn.commit()
        row = self._conn.execute("SELECT * FROM immortal_custom_sects WHERE sect_id = ?", (sect_id,)).fetchone()
        item = dict(row)
        item["disciples"] = []
        return item

    def list_custom_sects(self, profile_id: str) -> list[dict[str, Any]]:
        sect_rows = self._conn.execute(
            "SELECT * FROM immortal_custom_sects WHERE founder_profile_id = ? ORDER BY created_at DESC",
            (profile_id,),
        ).fetchall()
        results: list[dict[str, Any]] = []
        for sr in sect_rows:
            item = dict(sr)
            d_rows = self._conn.execute(
                "SELECT * FROM immortal_sect_disciples WHERE sect_id = ? ORDER BY joined_at ASC",
                (item["sect_id"],),
            ).fetchall()
            item["disciples"] = [dict(dr) for dr in d_rows]
            results.append(item)
        return results

    def add_sect_disciple(
        self,
        profile_id: str,
        *,
        sect_id: str,
        disciple_name: str,
        disciple_kind: str = "local_member",
        role_title: str = "记名弟子",
        bound_agent_id: str = "",
        note: str = "",
        max_disciples: int = 3,
    ) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        sect = self._conn.execute(
            "SELECT * FROM immortal_custom_sects WHERE sect_id = ? AND founder_profile_id = ?",
            (sect_id, profile_id),
        ).fetchone()
        if sect is None:
            raise ImmortalAccessError(f"custom sect {sect_id} not accessible for profile {profile_id}")
        if disciple_kind not in {"local_member", "invited_peer", "ai_avatar"}:
            raise ImmortalStoreError(f"unsupported disciple_kind: {disciple_kind}")
        cur_count = int(
            self._conn.execute(
                "SELECT COUNT(*) FROM immortal_sect_disciples WHERE sect_id = ?",
                (sect_id,),
            ).fetchone()[0]
        )
        if cur_count >= max_disciples:
            raise ImmortalStoreError(f"当前境界宗门弟子上限为 {max_disciples} 人，提升境界可解锁更多席位")
        clean_name = _clean_text(disciple_name, "disciple_name", 48)
        clean_role = _clean_text(role_title, "role_title", 32, required=False) or "记名弟子"
        clean_note = _clean_text(note, "note", 200, required=False)
        clean_agent = str(bound_agent_id or "").strip()[:80]
        did = f"disc_{uuid.uuid4().hex[:12]}"
        now = _now_iso()
        self._conn.execute(
            """INSERT INTO immortal_sect_disciples
               (disciple_id, sect_id, founder_profile_id, disciple_name, disciple_kind, role_title, bound_agent_id, note, joined_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (did, sect_id, profile_id, clean_name, disciple_kind, clean_role, clean_agent, clean_note, now),
        )
        self._audit(profile_id, "sect_disciple_recruited", "user", {"sect_id": sect_id, "disciple_id": did, "disciple_kind": disciple_kind})
        self._conn.commit()
        row = self._conn.execute("SELECT * FROM immortal_sect_disciples WHERE disciple_id = ?", (did,)).fetchone()
        return dict(row)

    def remove_sect_disciple(self, profile_id: str, disciple_id: str) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        row = self._conn.execute(
            "SELECT * FROM immortal_sect_disciples WHERE disciple_id = ? AND founder_profile_id = ?",
            (disciple_id, profile_id),
        ).fetchone()
        if row is None:
            raise ImmortalAccessError(f"disciple {disciple_id} not accessible for profile {profile_id}")
        self._conn.execute("DELETE FROM immortal_sect_disciples WHERE disciple_id = ?", (disciple_id,))
        self._audit(profile_id, "sect_disciple_dismissed", "user", {"disciple_id": disciple_id, "sect_id": row["sect_id"]})
        self._conn.commit()
        return {"removed": True, "disciple_id": disciple_id, "sect_id": row["sect_id"]}

    def _audit(self, profile_id: str, action: str, actor: str, details: dict[str, Any] | None = None) -> str:
        audit_id = f"aud_{uuid.uuid4().hex[:16]}"
        self._conn.execute(
            "INSERT INTO immortal_audit_log(audit_id, profile_id, action, actor, details_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                audit_id,
                profile_id,
                action,
                actor,
                json.dumps(details or {}, ensure_ascii=False, sort_keys=True),
                _now_iso(),
            ),
        )
        return audit_id

    # ─────────────────────────── Profiles ───────────────────────────

    @staticmethod
    def _decode_profile(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "profile_id": row["profile_id"],
            "owner_scope": row["owner_scope"],
            "nickname": row["nickname"],
            "avatar_style": row["avatar_style"],
            "mentor_persona": row["mentor_persona"],
            "spirit_root": json.loads(row["spirit_root_json"] or "{}"),
            "dao_heart": json.loads(row["dao_heart_json"] or "{}"),
            "selected_paths": json.loads(row["selected_paths_json"] or "[]"),
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "deleted_at": row["deleted_at"],
        }

    def list_profiles(self, *, include_inactive: bool = False) -> list[dict[str, Any]]:
        if include_inactive:
            rows = self._conn.execute(
                "SELECT * FROM immortal_profiles ORDER BY created_at ASC"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM immortal_profiles WHERE status = 'active' ORDER BY created_at ASC"
            ).fetchall()
        return [self._decode_profile(row) for row in rows if row is not None]

    def get_profile(self, profile_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM immortal_profiles WHERE profile_id = ?", (profile_id,)
        ).fetchone()
        return self._decode_profile(row)

    def require_active_profile(self, profile_id: str) -> dict[str, Any]:
        profile = self.get_profile(profile_id)
        if profile is None:
            raise LookupError(f"profile not found: {profile_id}")
        if profile["status"] != "active":
            raise ImmortalAccessError(f"profile {profile_id} is {profile['status']}")
        return profile

    def create_or_update_profile(
        self,
        *,
        nickname: str,
        profile_id: str | None = None,
        avatar_style: str = "star_robe",
        mentor_persona: str = "xiaoyao",
        spirit_root: dict[str, Any] | None = None,
        dao_heart: dict[str, Any] | None = None,
        selected_paths: list[str] | None = None,
    ) -> dict[str, Any]:
        clean_nick = _clean_text(nickname, "nickname", 64)
        clean_avatar = _clean_text(avatar_style, "avatar_style", 40)
        clean_mentor = _clean_text(mentor_persona, "mentor_persona", 40)

        if selected_paths is not None:
            if not isinstance(selected_paths, list) or len(selected_paths) > 12:
                raise ImmortalStoreError("selected_paths must be a list of at most 12 paths")
            invalid = [p for p in selected_paths if p not in DAO_PATH_KEYS]
            if invalid:
                raise ImmortalStoreError(f"unsupported dao paths: {', '.join(invalid)}")
            paths_list = list(dict.fromkeys(selected_paths))
        else:
            paths_list = None

        normalized_root: dict[str, Any] | None = None
        if spirit_root is not None:
            if not isinstance(spirit_root, dict):
                raise ImmortalStoreError("spirit_root must be an object")
            source = str(spirit_root.get("source") or "user_confirmed")
            if source not in {"user_confirmed", "ai_suggestion"}:
                raise ImmortalStoreError("spirit_root.source must be 'user_confirmed' or 'ai_suggestion'")
            primary = str(spirit_root.get("primary") or "木")[:16]
            secondary = str(spirit_root.get("secondary") or "水")[:16]
            normalized_root = {
                "primary": primary,
                "secondary": secondary,
                "label": str(spirit_root.get("label") or f"{primary}{secondary}双灵根")[:48],
                "source": source,
                "hypothesis_note": str(spirit_root.get("hypothesis_note") or "灵根仅为兴趣与成长倾向叙事，可随时修改")[:200],
                "hidden": bool(spirit_root.get("hidden", False)),
                "updated_at": _now_iso(),
            }

        normalized_heart: dict[str, Any] | None = None
        if dao_heart is not None:
            if not isinstance(dao_heart, dict):
                raise ImmortalStoreError("dao_heart must be an object")
            interests_raw = dao_heart.get("interests") or []
            if not isinstance(interests_raw, list):
                raise ImmortalStoreError("dao_heart.interests must be a list")
            interests = [str(x).strip()[:40] for x in interests_raw if str(x).strip()][:12]
            mentor_model = str(dao_heart.get("mentor_model") or "").strip()[:120]
            mentor_base_url = str(dao_heart.get("mentor_base_url") or "").strip().rstrip("/")[:200]
            if mentor_base_url:
                from urllib.parse import urlparse

                parsed_url = urlparse(mentor_base_url)
                if parsed_url.scheme not in ("http", "https") or parsed_url.hostname not in {
                    "127.0.0.1",
                    "localhost",
                    "::1",
                }:
                    raise ImmortalStoreError("dao_heart.mentor_base_url must be a local loopback http(s) URL")
            normalized_heart = {
                "vision": str(dao_heart.get("vision") or "").strip()[:300],
                "interests": interests,
                "weekly_hours": max(1, min(60, int(dao_heart.get("weekly_hours") or 5))),
                "boundaries": str(dao_heart.get("boundaries") or "不强制打卡，允许休息与调整").strip()[:200],
                "mentor_model": mentor_model,
                "mentor_base_url": mentor_base_url,
            }

        now = _now_iso()
        if profile_id:
            existing = self.get_profile(profile_id)
            if existing is None:
                raise LookupError(f"profile not found: {profile_id}")
            if existing["status"] == "deleted":
                raise ImmortalAccessError("cannot update a deleted profile")
            final_root = normalized_root if normalized_root is not None else existing["spirit_root"]
            final_heart = normalized_heart if normalized_heart is not None else existing["dao_heart"]
            final_paths = paths_list if paths_list is not None else existing["selected_paths"]
            self._conn.execute(
                """UPDATE immortal_profiles
                   SET nickname=?, avatar_style=?, mentor_persona=?,
                       spirit_root_json=?, dao_heart_json=?, selected_paths_json=?, updated_at=?
                   WHERE profile_id=?""",
                (
                    clean_nick,
                    clean_avatar,
                    clean_mentor,
                    json.dumps(final_root, ensure_ascii=False),
                    json.dumps(final_heart, ensure_ascii=False),
                    json.dumps(final_paths, ensure_ascii=False),
                    now,
                    profile_id,
                ),
            )
            self._audit(profile_id, "profile_updated", f"profile:{profile_id}", {"nickname": clean_nick})
            self._conn.commit()
            return self.get_profile(profile_id)  # type: ignore[return-value]

        new_id = f"prof_{uuid.uuid4().hex[:16]}"
        default_root = normalized_root or {
            "primary": "木",
            "secondary": "水",
            "label": "初启灵根（待探索）",
            "source": "ai_suggestion",
            "hypothesis_note": "初始灵根仅为视觉假设，用户可随时修改并确认",
            "hidden": False,
            "updated_at": now,
        }
        default_heart = normalized_heart or {
            "vision": "",
            "interests": [],
            "weekly_hours": 5,
            "boundaries": "不强制打卡，允许休息与调整",
        }
        default_paths = paths_list if paths_list is not None else ["zhihui_dao"]
        self._conn.execute(
            """INSERT INTO immortal_profiles
               (profile_id, owner_scope, nickname, avatar_style, mentor_persona,
                spirit_root_json, dao_heart_json, selected_paths_json, status, created_at, updated_at)
               VALUES (?, 'local_single_user', ?, ?, ?, ?, ?, ?, 'active', ?, ?)""",
            (
                new_id,
                clean_nick,
                clean_avatar,
                clean_mentor,
                json.dumps(default_root, ensure_ascii=False),
                json.dumps(default_heart, ensure_ascii=False),
                json.dumps(default_paths, ensure_ascii=False),
                now,
                now,
            ),
        )
        self._audit(new_id, "profile_created", f"profile:{new_id}", {"nickname": clean_nick})
        self._conn.commit()
        return self.get_profile(new_id)  # type: ignore[return-value]

    # ─────────────────────────── Goals ───────────────────────────

    @staticmethod
    def _decode_goal(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def create_goal(
        self,
        profile_id: str,
        *,
        title: str,
        description: str = "",
        dao_path: str = "zhihui_dao",
        dimension: str = "lingli",
        target_days: int = 7,
        mentor_notes: str = "",
    ) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        clean_title = _clean_text(title, "title", 120)
        clean_desc = _clean_text(description, "description", 800, required=False)
        if dao_path not in DAO_PATH_KEYS:
            raise ImmortalStoreError(f"unsupported dao_path: {dao_path}")
        if dimension not in DIMENSION_KEYS:
            raise ImmortalStoreError(f"unsupported dimension: {dimension}")
        days = max(1, min(365, int(target_days)))
        goal_id = f"goal_{uuid.uuid4().hex[:14]}"
        now = _now_iso()
        self._conn.execute(
            """INSERT INTO immortal_goals
               (goal_id, profile_id, title, description, dao_path, dimension,
                target_days, status, mentor_notes, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)""",
            (
                goal_id,
                profile_id,
                clean_title,
                clean_desc,
                dao_path,
                dimension,
                days,
                _clean_text(mentor_notes, "mentor_notes", 500, required=False),
                now,
                now,
            ),
        )
        self._conn.commit()
        return self.get_goal(profile_id, goal_id)  # type: ignore[return-value]

    def update_goal(
        self,
        profile_id: str,
        goal_id: str,
        *,
        title: str | None = None,
        description: str | None = None,
        status: str | None = None,
        dimension: str | None = None,
        dao_path: str | None = None,
        target_days: int | None = None,
    ) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        existing = self.get_goal(profile_id, goal_id)
        if existing is None:
            raise ImmortalAccessError(f"goal {goal_id} not accessible for profile {profile_id}")
        new_title = _clean_text(title, "title", 120) if title is not None else existing["title"]
        new_desc = _clean_text(description, "description", 800, required=False) if description is not None else existing["description"]
        new_status = status if status is not None else existing["status"]
        if new_status not in {"active", "paused", "completed", "archived"}:
            raise ImmortalStoreError(f"unsupported goal status: {new_status}")
        new_dim = dimension if dimension is not None else existing["dimension"]
        if new_dim not in DIMENSION_KEYS:
            raise ImmortalStoreError(f"unsupported dimension: {new_dim}")
        new_path = dao_path if dao_path is not None else existing["dao_path"]
        if new_path not in DAO_PATH_KEYS:
            raise ImmortalStoreError(f"unsupported dao_path: {new_path}")
        new_days = max(1, min(365, int(target_days))) if target_days is not None else existing["target_days"]
        self._conn.execute(
            """UPDATE immortal_goals
               SET title=?, description=?, dao_path=?, dimension=?, target_days=?, status=?, updated_at=?
               WHERE goal_id=? AND profile_id=?""",
            (new_title, new_desc, new_path, new_dim, new_days, new_status, _now_iso(), goal_id, profile_id),
        )
        self._conn.commit()
        return self.get_goal(profile_id, goal_id)  # type: ignore[return-value]

    def get_goal(self, profile_id: str, goal_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM immortal_goals WHERE goal_id = ? AND profile_id = ?",
            (goal_id, profile_id),
        ).fetchone()
        return self._decode_goal(row)

    def list_goals(self, profile_id: str, *, include_archived: bool = False) -> list[dict[str, Any]]:
        if include_archived:
            rows = self._conn.execute(
                "SELECT * FROM immortal_goals WHERE profile_id = ? ORDER BY updated_at DESC",
                (profile_id,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM immortal_goals WHERE profile_id = ? AND status != 'archived' ORDER BY updated_at DESC",
                (profile_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ─────────────────────────── Daily Destiny Actions ───────────────────────────

    def upsert_daily_action(
        self,
        profile_id: str,
        *,
        title: str,
        concrete_step: str,
        dimension: str,
        goal_id: str | None = None,
        action_date: str | None = None,
        slot: str = "primary",
        verification_hint: str = "",
        reason: str = "",
        estimated_minutes: int = 20,
        risk_level: str = "low",
    ) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        if goal_id is not None and self.get_goal(profile_id, goal_id) is None:
            raise ImmortalAccessError(f"goal {goal_id} does not belong to profile {profile_id}")
        if dimension not in DIMENSION_KEYS:
            raise ImmortalStoreError(f"unsupported dimension: {dimension}")
        if slot not in {"primary", "alt_1", "alt_2"}:
            raise ImmortalStoreError(f"unsupported slot: {slot}")
        if risk_level not in {"low", "medium", "high"}:
            raise ImmortalStoreError(f"unsupported risk_level: {risk_level}")
        day = action_date or _today_str()
        now = _now_iso()
        action_id = f"act_{uuid.uuid4().hex[:14]}"
        self._conn.execute(
            """INSERT INTO immortal_daily_actions
               (action_id, profile_id, goal_id, action_date, slot, title, concrete_step,
                verification_hint, reason, dimension, estimated_minutes, risk_level,
                status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'recommended', ?, ?)""",
            (
                action_id,
                profile_id,
                goal_id,
                day,
                slot,
                _clean_text(title, "title", 120),
                _clean_text(concrete_step, "concrete_step", 500),
                _clean_text(verification_hint, "verification_hint", 300, required=False),
                _clean_text(reason, "reason", 400, required=False),
                dimension,
                max(5, min(240, int(estimated_minutes))),
                risk_level,
                now,
                now,
            ),
        )
        self._conn.commit()
        return self.get_daily_action(profile_id, action_id)  # type: ignore[return-value]

    def get_daily_action(self, profile_id: str, action_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM immortal_daily_actions WHERE action_id = ? AND profile_id = ?",
            (action_id, profile_id),
        ).fetchone()
        return dict(row) if row is not None else None

    def list_daily_actions(
        self,
        profile_id: str,
        *,
        action_date: str | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        if action_date:
            rows = self._conn.execute(
                """SELECT * FROM immortal_daily_actions
                   WHERE profile_id = ? AND action_date = ?
                   ORDER BY CASE slot WHEN 'primary' THEN 1 WHEN 'alt_1' THEN 2 ELSE 3 END, created_at DESC
                   LIMIT ?""",
                (profile_id, action_date, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """SELECT * FROM immortal_daily_actions
                   WHERE profile_id = ?
                   ORDER BY action_date DESC, CASE slot WHEN 'primary' THEN 1 WHEN 'alt_1' THEN 2 ELSE 3 END, created_at DESC
                   LIMIT ?""",
                (profile_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def respond_to_daily_action(
        self,
        profile_id: str,
        action_id: str,
        *,
        decision: str,
        note: str = "",
        updated_title: str | None = None,
        updated_step: str | None = None,
    ) -> dict[str, Any]:
        """Handle user response: accept | reject | defer | rest | modify.

        Reject, defer, and rest NEVER deduct any growth score; they record a
        non-punitive ledger trace (`user_rest_or_decline`, score_delta=0).
        """
        self.require_active_profile(profile_id)
        action = self.get_daily_action(profile_id, action_id)
        if action is None:
            raise ImmortalAccessError(f"action {action_id} not accessible for profile {profile_id}")

        mapping = {
            "accept": "accepted",
            "reject": "rejected",
            "defer": "deferred",
            "rest": "resting",
            "modify": action["status"],
        }
        if decision not in mapping:
            raise ImmortalStoreError("decision must be one of accept, reject, defer, rest, modify")
        new_status = mapping[decision]
        new_title = _clean_text(updated_title, "updated_title", 120) if updated_title else action["title"]
        new_step = _clean_text(updated_step, "updated_step", 500) if updated_step else action["concrete_step"]
        now = _now_iso()
        self._conn.execute(
            """UPDATE immortal_daily_actions
               SET status=?, title=?, concrete_step=?, updated_at=?
               WHERE action_id=? AND profile_id=?""",
            (new_status, new_title, new_step, now, action_id, profile_id),
        )
        self._conn.commit()

        ledger_event: dict[str, Any] | None = None
        if decision in {"reject", "defer", "rest"}:
            idem = f"rest_decline:{profile_id}:{action_id}:{decision}"
            ledger_event = self.record_growth_event(
                profile_id=profile_id,
                idempotency_key=idem,
                actor_kind="user",
                event_type="user_rest_or_decline",
                source_type="user_action",
                source_ref=f"action:{action_id}",
                dimension=action["dimension"],
                evidence_ref=f"user_choice:{decision}:{note[:120]}",
                authorization_ref=f"profile:{profile_id}:self_choice",
                verification_status="user_confirmed",
                reason=f"用户选择{decision}（不扣除既有成长）" + (f"：{note[:120]}" if note else ""),
                goal_id=action["goal_id"],
                action_id=action_id,
            )["event"]

        return {
            "action": self.get_daily_action(profile_id, action_id),
            "ledger_event": ledger_event,
        }

    def attach_commander_ticket(self, profile_id: str, action_id: str, ticket_id: str) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        action = self.get_daily_action(profile_id, action_id)
        if action is None:
            raise ImmortalAccessError(f"action {action_id} not accessible for profile {profile_id}")
        self._conn.execute(
            """UPDATE immortal_daily_actions
               SET commander_ticket_id=?, status='dispatched', updated_at=?
               WHERE action_id=? AND profile_id=?""",
            (ticket_id, _now_iso(), action_id, profile_id),
        )
        self._conn.commit()
        return self.get_daily_action(profile_id, action_id)  # type: ignore[return-value]

    def mark_action_completed(self, profile_id: str, action_id: str, evidence_summary: str) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        action = self.get_daily_action(profile_id, action_id)
        if action is None:
            raise ImmortalAccessError(f"action {action_id} not accessible for profile {profile_id}")
        self._conn.execute(
            """UPDATE immortal_daily_actions
               SET status='completed', evidence_summary=?, updated_at=?
               WHERE action_id=? AND profile_id=?""",
            (_clean_text(evidence_summary, "evidence_summary", 500), _now_iso(), action_id, profile_id),
        )
        self._conn.commit()
        return self.get_daily_action(profile_id, action_id)  # type: ignore[return-value]

    # ─────────────────────────── Growth Event Ledger (M0-B 4.2) ───────────────────────────

    def record_growth_event(
        self,
        *,
        profile_id: str,
        idempotency_key: str,
        actor_kind: str,
        event_type: str,
        source_type: str,
        source_ref: str,
        dimension: str,
        evidence_ref: str,
        authorization_ref: str,
        verification_status: str,
        reason: str = "",
        goal_id: str | None = None,
        action_id: str | None = None,
    ) -> dict[str, Any]:
        """Append one growth event idempotently.

        Duplicate `idempotency_key` NEVER double-credits; returns existing record with `deduplicated=True`.
        """
        self.require_active_profile(profile_id)
        clean_idem = _clean_text(idempotency_key, "idempotency_key", 160)
        if actor_kind not in VALID_ACTOR_KINDS:
            raise ImmortalStoreError(f"unsupported actor_kind: {actor_kind}")
        if dimension not in DIMENSION_KEYS:
            raise ImmortalStoreError(f"unsupported dimension: {dimension}")
        clean_source_ref = _clean_text(source_ref, "source_ref", 240)
        clean_evidence = _clean_text(evidence_ref, "evidence_ref", 500, required=False)
        clean_auth = _clean_text(authorization_ref, "authorization_ref", 240, required=False)

        # Idempotency check (cross-profile collision fails closed!)
        existing = self._conn.execute(
            "SELECT * FROM immortal_growth_events WHERE idempotency_key = ?",
            (clean_idem,),
        ).fetchone()
        if existing is not None:
            if existing["profile_id"] != profile_id:
                raise ImmortalAccessError("idempotency_key belongs to another profile")
            return {
                "event": dict(existing),
                "deduplicated": True,
                "growth_summary": self.recompute_growth(profile_id),
            }

        score_delta, _counts = compute_rule_score(
            event_type=event_type,
            source_type=source_type,
            verification_status=verification_status,
            evidence_ref=clean_evidence,
        )
        event_id = f"gev_{uuid.uuid4().hex[:16]}"
        now = _now_iso()
        self._conn.execute(
            """INSERT INTO immortal_growth_events
               (event_id, idempotency_key, profile_id, actor_kind, event_type, source_type,
                source_ref, goal_id, action_id, dimension, evidence_ref, authorization_ref,
                verification_status, rule_version, score_delta, reason, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                event_id,
                clean_idem,
                profile_id,
                actor_kind,
                event_type,
                source_type,
                clean_source_ref,
                goal_id,
                action_id,
                dimension,
                clean_evidence,
                clean_auth,
                verification_status,
                RULE_VERSION,
                score_delta,
                _clean_text(reason, "reason", 400, required=False),
                now,
            ),
        )
        self._conn.commit()
        row = self._conn.execute(
            "SELECT * FROM immortal_growth_events WHERE event_id = ?", (event_id,)
        ).fetchone()
        return {
            "event": dict(row),
            "deduplicated": False,
            "growth_summary": self.recompute_growth(profile_id),
        }

    def revoke_growth_event(
        self,
        profile_id: str,
        event_id: str,
        *,
        reason: str,
    ) -> dict[str, Any]:
        """Revoke an erroneous growth event and append a correction trace."""
        self.require_active_profile(profile_id)
        row = self._conn.execute(
            "SELECT * FROM immortal_growth_events WHERE event_id = ? AND profile_id = ?",
            (event_id, profile_id),
        ).fetchone()
        if row is None:
            raise ImmortalAccessError(f"event {event_id} not accessible for profile {profile_id}")
        if row["revoked_at"] is not None:
            return {
                "revoked_event": dict(row),
                "already_revoked": True,
                "growth_summary": self.recompute_growth(profile_id),
            }
        clean_reason = _clean_text(reason, "reason", 300)
        now = _now_iso()
        correction_id = f"gev_{uuid.uuid4().hex[:16]}"
        self._conn.execute(
            """UPDATE immortal_growth_events
               SET verification_status='revoked', revoked_at=?, revoked_reason=?, corrected_by=?
               WHERE event_id=? AND profile_id=?""",
            (now, clean_reason, correction_id, event_id, profile_id),
        )
        self._conn.execute(
            """INSERT INTO immortal_growth_events
               (event_id, idempotency_key, profile_id, actor_kind, event_type, source_type,
                source_ref, goal_id, action_id, dimension, evidence_ref, authorization_ref,
                verification_status, rule_version, score_delta, reason, created_at)
               VALUES (?, ?, ?, 'user', 'correction', 'system_event', ?, ?, ?, ?, ?, ?, 'user_confirmed', ?, 0, ?, ?)""",
            (
                correction_id,
                f"revoke:{profile_id}:{event_id}",
                profile_id,
                f"revoke:{event_id}",
                row["goal_id"],
                row["action_id"],
                row["dimension"],
                f"revoked_event:{event_id}",
                f"profile:{profile_id}:revoke",
                RULE_VERSION,
                f"撤销成长记录 {event_id}：{clean_reason}",
                now,
            ),
        )
        self._audit(profile_id, "growth_event_revoked", f"profile:{profile_id}", {"event_id": event_id, "reason": clean_reason})
        self._conn.commit()
        updated = self._conn.execute(
            "SELECT * FROM immortal_growth_events WHERE event_id = ?", (event_id,)
        ).fetchone()
        return {
            "revoked_event": dict(updated),
            "correction_event_id": correction_id,
            "already_revoked": False,
            "growth_summary": self.recompute_growth(profile_id),
        }

    def list_growth_events(
        self,
        profile_id: str,
        *,
        limit: int = 100,
        include_revoked: bool = True,
    ) -> list[dict[str, Any]]:
        if include_revoked:
            rows = self._conn.execute(
                "SELECT * FROM immortal_growth_events WHERE profile_id = ? ORDER BY created_at DESC LIMIT ?",
                (profile_id, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM immortal_growth_events WHERE profile_id = ? AND revoked_at IS NULL ORDER BY created_at DESC LIMIT ?",
                (profile_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def recompute_growth(self, profile_id: str) -> dict[str, Any]:
        """Deterministically recompute 6 dimensions, total score, and realm from ledger."""
        rows = self._conn.execute(
            "SELECT * FROM immortal_growth_events WHERE profile_id = ? ORDER BY created_at ASC",
            (profile_id,),
        ).fetchall()

        dim_scores: dict[str, int] = {d["key"]: 0 for d in DIMENSIONS}
        dim_counts: dict[str, int] = {d["key"]: 0 for d in DIMENSIONS}
        dim_recent_reasons: dict[str, list[dict[str, Any]]] = {d["key"]: [] for d in DIMENSIONS}
        total_official = 0
        official_count = 0
        simulation_count = 0
        candidate_count = 0
        revoked_count = 0

        for row in rows:
            if row["revoked_at"] is not None or row["verification_status"] == "revoked":
                revoked_count += 1
                continue
            if row["source_type"] == "simulation" or row["event_type"] == "ai_simulation":
                simulation_count += 1
                continue
            if row["event_type"] == "agent_observed_candidate":
                candidate_count += 1
                continue
            if (
                row["event_type"] in OFFICIAL_EVENT_TYPES
                and row["verification_status"] in OFFICIAL_VERIFICATION_STATUSES
                and str(row["evidence_ref"] or "").strip()
            ):
                delta = max(0, int(row["score_delta"]))
                dim = row["dimension"]
                if dim in dim_scores:
                    dim_scores[dim] += delta
                    dim_counts[dim] += 1
                    dim_recent_reasons[dim].append(
                        {
                            "event_id": row["event_id"],
                            "score_delta": delta,
                            "reason": row["reason"],
                            "source_ref": row["source_ref"],
                            "evidence_ref": row["evidence_ref"],
                            "created_at": row["created_at"],
                        }
                    )
                total_official += delta
                official_count += 1

        dimensions_payload = []
        for meta in DIMENSIONS:
            key = meta["key"]
            dimensions_payload.append(
                {
                    **meta,
                    "score": dim_scores[key],
                    "event_count": dim_counts[key],
                    "recent_sources": dim_recent_reasons[key][-5:][::-1],
                }
            )

        return {
            "profile_id": profile_id,
            "rule_version": RULE_VERSION,
            "total_score": total_official,
            "realm": compute_realm(total_official),
            "dimensions": dimensions_payload,
            "counts": {
                "official_events": official_count,
                "simulation_events_excluded": simulation_count,
                "candidate_events_excluded": candidate_count,
                "revoked_events": revoked_count,
            },
        }

    def build_weekly_summary(
        self,
        profile_id: str,
        *,
        growth_summary: dict[str, Any] | None = None,
        active_goals_count: int | None = None,
    ) -> dict[str, Any]:
        """Build 7-day growth timeline recap with source evidence counts."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        rows = self._conn.execute(
            """SELECT * FROM immortal_growth_events
               WHERE profile_id = ? AND created_at >= ?
               ORDER BY created_at DESC""",
            (profile_id, cutoff),
        ).fetchall()
        weekly_score = 0
        completed_events: list[dict[str, Any]] = []
        by_dim: dict[str, int] = {d["key"]: 0 for d in DIMENSIONS}
        rest_count = 0
        for r in rows:
            if r["revoked_at"] is not None:
                continue
            if r["event_type"] == "user_rest_or_decline":
                rest_count += 1
                continue
            if (
                r["event_type"] in OFFICIAL_EVENT_TYPES
                and r["verification_status"] in OFFICIAL_VERIFICATION_STATUSES
                and r["source_type"] != "simulation"
            ):
                weekly_score += max(0, int(r["score_delta"]))
                if r["dimension"] in by_dim:
                    by_dim[r["dimension"]] += max(0, int(r["score_delta"]))
                completed_events.append(dict(r))

        if active_goals_count is None:
            row_cnt = self._conn.execute(
                "SELECT COUNT(*) FROM immortal_goals WHERE profile_id = ? AND status = 'active'",
                (profile_id,),
            ).fetchone()
            active_goals_cnt = int(row_cnt[0]) if row_cnt is not None else 0
        else:
            active_goals_cnt = int(active_goals_count)
        growth = growth_summary if growth_summary is not None else self.recompute_growth(profile_id)
        next_breakthrough = (
            f"距离【{growth['realm']['next_realm_name']}】还需 {growth['realm']['points_to_next']} 成长值"
            if growth["realm"]["next_realm_name"]
            else "已达当前纪元最高境界【大乘万道】，可继续沉淀真实作品与方法"
        )
        return {
            "window_days": 7,
            "weekly_score_delta": weekly_score,
            "completed_count": len(completed_events),
            "rest_or_decline_count": rest_count,
            "dimension_deltas": by_dim,
            "active_goals_count": active_goals_cnt,
            "next_breakthrough": next_breakthrough,
            "recent_verified_events": completed_events[:10],
        }

    # ─────────────────────────── Data Rights: Inventory, Export, Delete (M0-B 4.3) ───────────────────────────

    def _memory_project_key(self, profile_id: str) -> str:
        return f"immortal:{profile_id}"

    def _list_profile_memories(self, profile_id: str) -> dict[str, Any]:
        if not self.memory_db.is_file():
            return {"user_track": [], "pending_candidates": [], "store_exists": False}
        proj = self._memory_project_key(profile_id)
        with DualTrackMemory(self.memory_db) as dtm:
            mem_rows = dtm.store._connection.execute(
                "SELECT * FROM memories WHERE project = ? AND deleted_at IS NULL ORDER BY updated_at DESC",
                (proj,),
            ).fetchall()
            cand_rows = dtm.store._connection.execute(
                "SELECT * FROM memory_candidates WHERE project = ? ORDER BY created_at DESC",
                (proj,),
            ).fetchall()
            memories = [{**dict(r), "epistemic": dtm.stamp_of(int(r["id"]))} for r in mem_rows]
            candidates = [dict(r) for r in cand_rows]
        return {"user_track": memories, "pending_candidates": candidates, "store_exists": True}

    def _list_profile_philosophy(self, profile_id: str) -> list[dict[str, Any]]:
        if not self.philosophy_db.is_file():
            return []
        prefix = f"immortal:{profile_id}:"
        with PhilosophyStore(self.philosophy_db) as phil:
            rows = phil.connection.execute(
                "SELECT * FROM philosophy_experiences WHERE source_ref LIKE ? ORDER BY created_at DESC",
                (prefix + "%",),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_data_inventory(
        self,
        profile_id: str,
        *,
        profile: dict[str, Any] | None = None,
        mem: dict[str, Any] | None = None,
        phil: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        prof = profile if profile is not None else self.get_profile(profile_id)
        if prof is None:
            raise LookupError(f"profile not found: {profile_id}")
        cnt_row = self._conn.execute(
            """SELECT
                 (SELECT COUNT(*) FROM immortal_goals WHERE profile_id = ?) AS goals_cnt,
                 (SELECT COUNT(*) FROM immortal_daily_actions WHERE profile_id = ?) AS actions_cnt,
                 (SELECT COUNT(*) FROM immortal_growth_events WHERE profile_id = ?) AS events_cnt,
                 (SELECT COUNT(DISTINCT commander_ticket_id) FROM immortal_daily_actions
                  WHERE profile_id = ? AND commander_ticket_id IS NOT NULL AND commander_ticket_id != '') AS tickets_cnt""",
            (profile_id, profile_id, profile_id, profile_id),
        ).fetchone()
        mem_data = mem if mem is not None else self._list_profile_memories(profile_id)
        phil_data = phil if phil is not None else self._list_profile_philosophy(profile_id)
        return {
            "profile_id": profile_id,
            "profile_status": prof["status"],
            "stores": [
                {
                    "store": "immortal_primary_sqlite",
                    "path": str(self.db_path),
                    "tables": ["immortal_profiles", "immortal_goals", "immortal_daily_actions", "immortal_growth_events"],
                    "counts": {
                        "goals": int(cnt_row["goals_cnt"]),
                        "daily_actions": int(cnt_row["actions_cnt"]),
                        "growth_events": int(cnt_row["events_cnt"]),
                    },
                    "hard_delete_semantics": "主档案、目标、每日行动、成长事件级联物理删除；审计日志保留不含个人正文的最小墓碑记录",
                },
                {
                    "store": "dual_track_memory_sqlite",
                    "path": str(self.memory_db),
                    "project_scope": self._memory_project_key(profile_id),
                    "counts": {
                        "active_user_memories": len(mem_data["user_track"]),
                        "memory_candidates": len(mem_data["pending_candidates"]),
                    },
                    "hard_delete_semantics": "软删除该 profile 作用域下全部 User Track 记忆并拒绝/清理待审候选",
                },
                {
                    "store": "philosophy_store_sqlite",
                    "path": str(self.philosophy_db),
                    "counts": {"experiences": len(phil_data)},
                    "hard_delete_semantics": "移除该 profile 前缀（immortal:<profile_id>:）的个人经验条目，保留系统通用核心原则",
                },
                {
                    "store": "commander_task_queue_sqlite",
                    "path": str(self.commander_tasks_db),
                    "counts": {"linked_ticket_refs": int(cnt_row["tickets_cnt"])},
                    "hard_delete_semantics": "Commander 审计任务队列为全局系统执行日志，不在个人档案删除时篡改历史审批链",
                },
                {
                    "store": "offline_backups",
                    "path": "<local_offline_backups>",
                    "counts": {},
                    "hard_delete_semantics": "离线快照归档需由本机所有者手动清理，不会自动改写历史 ZIP 备份",
                },
            ],
        }

    def export_profile_bundle(self, profile_id: str) -> dict[str, Any]:
        profile = self.get_profile(profile_id)
        if profile is None:
            raise LookupError(f"profile not found: {profile_id}")
        mem = self._list_profile_memories(profile_id)
        phil = self._list_profile_philosophy(profile_id)
        audit_rows = self._conn.execute(
            "SELECT * FROM immortal_audit_log WHERE profile_id = ? ORDER BY created_at DESC LIMIT 200",
            (profile_id,),
        ).fetchall()
        bundle = {
            "export_version": "immortal_export_v1",
            "exported_at": _now_iso(),
            "profile": profile,
            "growth_summary": self.recompute_growth(profile_id),
            "goals": self.list_goals(profile_id, include_archived=True),
            "daily_actions": self.list_daily_actions(profile_id, limit=1000),
            "growth_events": self.list_growth_events(profile_id, limit=2000, include_revoked=True),
            "user_memories": mem["user_track"],
            "memory_candidates": mem["pending_candidates"],
            "mentor_messages": self.list_mentor_messages(profile_id, limit=100),
            "philosophy_experiences": phil,
            "audit_log": [dict(r) for r in audit_rows],
            "inventory": self.get_data_inventory(profile_id),
        }
        digest = hashlib.sha256(
            json.dumps(bundle, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        ).hexdigest()
        self._audit(profile_id, "profile_exported", f"profile:{profile_id}", {"bundle_sha256": digest})
        self._conn.commit()
        return {"bundle": bundle, "bundle_sha256": digest}

    def retract_user_memory(self, profile_id: str, memory_id: int) -> dict[str, Any]:
        self.require_active_profile(profile_id)
        if not self.memory_db.is_file():
            raise LookupError("memory store not initialized")
        proj = self._memory_project_key(profile_id)
        with DualTrackMemory(self.memory_db) as dtm:
            row = dtm.store._connection.execute(
                "SELECT id, project, track, deleted_at FROM memories WHERE id = ?",
                (int(memory_id),),
            ).fetchone()
            if row is None or row["project"] != proj:
                raise ImmortalAccessError(f"memory {memory_id} is not owned by profile {profile_id}")
            deleted = dtm.store.delete(int(memory_id))
        self._audit(profile_id, "user_memory_retracted", f"profile:{profile_id}", {"memory_id": int(memory_id)})
        self._conn.commit()
        return {"memory_id": int(memory_id), "retracted": bool(deleted)}

    def delete_or_deactivate_profile(
        self,
        profile_id: str,
        *,
        mode: str,
        confirmation_phrase: str,
    ) -> dict[str, Any]:
        profile = self.get_profile(profile_id)
        if profile is None:
            raise LookupError(f"profile not found: {profile_id}")

        if mode == "deactivate":
            if confirmation_phrase != CONFIRM_DEACTIVATE_PHRASE:
                raise ImmortalAccessError(f"confirmation_phrase must equal {CONFIRM_DEACTIVATE_PHRASE}")
            now = _now_iso()
            self._conn.execute(
                "UPDATE immortal_profiles SET status='deactivated', updated_at=? WHERE profile_id=?",
                (now, profile_id),
            )
            audit_id = self._audit(profile_id, "profile_deactivated", f"profile:{profile_id}", {"mode": "deactivate"})
            self._conn.commit()
            return {
                "profile_id": profile_id,
                "mode": "deactivate",
                "status": "deactivated",
                "audit_id": audit_id,
            }

        if mode == "hard_delete":
            if confirmation_phrase != CONFIRM_HARD_DELETE_PHRASE:
                raise ImmortalAccessError(f"confirmation_phrase must equal {CONFIRM_HARD_DELETE_PHRASE}")
            deleted_counts = {
                "goals": 0,
                "daily_actions": 0,
                "growth_events": 0,
                "user_memories_soft_deleted": 0,
                "memory_candidates_removed": 0,
                "philosophy_experiences_removed": 0,
                "artifacts_removed": 0,
            }
            deleted_counts["goals"] = self._conn.execute(
                "SELECT COUNT(*) FROM immortal_goals WHERE profile_id = ?", (profile_id,)
            ).fetchone()[0]
            deleted_counts["daily_actions"] = self._conn.execute(
                "SELECT COUNT(*) FROM immortal_daily_actions WHERE profile_id = ?", (profile_id,)
            ).fetchone()[0]
            deleted_counts["growth_events"] = self._conn.execute(
                "SELECT COUNT(*) FROM immortal_growth_events WHERE profile_id = ?", (profile_id,)
            ).fetchone()[0]

            # Cascade delete in primary SQLite
            self._conn.execute("DELETE FROM immortal_profiles WHERE profile_id = ?", (profile_id,))

            # Clean User Track memories & candidates scoped to this profile
            proj = self._memory_project_key(profile_id)
            if self.memory_db.is_file():
                with DualTrackMemory(self.memory_db) as dtm:
                    mem_ids = [
                        int(r["id"])
                        for r in dtm.store._connection.execute(
                            "SELECT id FROM memories WHERE project = ? AND deleted_at IS NULL",
                            (proj,),
                        ).fetchall()
                    ]
                    for mid in mem_ids:
                        if dtm.store.delete(mid):
                            deleted_counts["user_memories_soft_deleted"] += 1
                    cur = dtm.store._connection.execute(
                        "DELETE FROM memory_candidates WHERE project = ?",
                        (proj,),
                    )
                    deleted_counts["memory_candidates_removed"] = cur.rowcount
                    dtm.store._connection.commit()

            # Clean profile-scoped PhilosophyStore experiences
            if self.philosophy_db.is_file():
                prefix = f"immortal:{profile_id}:"
                with PhilosophyStore(self.philosophy_db) as phil:
                    exp_ids = [
                        r["id"]
                        for r in phil.connection.execute(
                            "SELECT id FROM philosophy_experiences WHERE source_ref LIKE ?",
                            (prefix + "%",),
                        ).fetchall()
                    ]
                    for eid in exp_ids:
                        phil.connection.execute("DELETE FROM philosophy_links WHERE experience_id = ?", (eid,))
                        phil.connection.execute(
                            "DELETE FROM philosophy_principle_proposals WHERE experience_id = ?", (eid,)
                        )
                        phil.connection.execute("DELETE FROM philosophy_experiences WHERE id = ?", (eid,))
                    deleted_counts["philosophy_experiences_removed"] = len(exp_ids)
                    phil.connection.commit()

            # Clean profile-scoped worker artifacts on disk
            artifact_dir = self.workspace_root / "data" / "immortal" / "artifacts" / profile_id
            if artifact_dir.is_dir():
                import shutil

                deleted_counts["artifacts_removed"] = sum(1 for p in artifact_dir.rglob("*") if p.is_file())
                shutil.rmtree(artifact_dir, ignore_errors=True)

            audit_id = self._audit(
                profile_id,
                "profile_hard_deleted",
                f"profile:{profile_id}",
                {"deleted_counts": deleted_counts, "commander_audit_preserved": True},
            )
            self._conn.commit()
            return {
                "profile_id": profile_id,
                "mode": "hard_delete",
                "status": "deleted",
                "deleted_counts": deleted_counts,
                "audit_id": audit_id,
                "retention_note": "主库档案/目标/行动/事件与归属记忆/经验已清理；Commander 全局执行审计链与离线 ZIP 备份未自动改写。",
            }

        raise ImmortalStoreError("mode must be 'deactivate' or 'hard_delete'")
