"""Durable SQLite queue for resumable Muse tasks."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import statistics
import time
import uuid

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


class TaskQueue:
    """Small persistent queue; workers are deliberately managed elsewhere."""

    def __init__(self, database: str | Path) -> None:
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.database, timeout=10)
        try:
            self._connection.row_factory = sqlite3.Row
            self._human_decision_capability = object()
            self._connection.execute("PRAGMA busy_timeout=10000")
            self._enable_wal_mode()
            self._connection.execute("BEGIN IMMEDIATE")
            self._connection.execute(
                """CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    idempotency_key TEXT UNIQUE,
                    title TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN
                        ('queued', 'running', 'waiting_approval', 'succeeded', 'failed', 'cancelled')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    lease_owner TEXT,
                    lease_expires_at TEXT,
                    heartbeat_at TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    priority INTEGER NOT NULL DEFAULT 50,
                    estimated_seconds INTEGER NOT NULL DEFAULT 900,
                    workload_class TEXT NOT NULL DEFAULT 'general',
                    recovery_policy TEXT NOT NULL DEFAULT 'retry',
                    depends_on_json TEXT NOT NULL DEFAULT '[]'
                )"""
            )
            # Backward-compatible migration for databases created by earlier Muse versions.
            columns = {
                row["name"] for row in self._connection.execute("PRAGMA table_info(tasks)")
            }
            for name, declaration in (
                ("idempotency_key", "TEXT"),
                ("lease_owner", "TEXT"),
                ("lease_expires_at", "TEXT"),
                ("heartbeat_at", "TEXT"),
                ("attempts", "INTEGER NOT NULL DEFAULT 0"),
                ("priority", "INTEGER NOT NULL DEFAULT 50"),
                ("estimated_seconds", "INTEGER NOT NULL DEFAULT 900"),
                ("workload_class", "TEXT NOT NULL DEFAULT 'general'"),
                ("recovery_policy", "TEXT NOT NULL DEFAULT 'retry'"),
                ("depends_on_json", "TEXT NOT NULL DEFAULT '[]'"),
            ):
                if name not in columns:
                    self._add_column_idempotent("tasks", name, declaration)
            self._connection.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_tasks_idempotency_key "
                "ON tasks(idempotency_key) WHERE idempotency_key IS NOT NULL"
            )
            if "recovery_policy" not in columns:
                legacy_media = self._connection.execute(
                    "SELECT id, payload_json FROM tasks"
                ).fetchall()
                for row in legacy_media:
                    try:
                        payload = json.loads(row["payload_json"])
                    except (TypeError, ValueError):
                        continue
                    if isinstance(payload, dict) and payload.get("kind") == "ffmpeg_transcode":
                        self._connection.execute(
                            "UPDATE tasks SET recovery_policy = 'manual' WHERE id = ?",
                            (row["id"],),
                        )
            self._connection.execute("""CREATE TABLE IF NOT EXISTS task_events (
                event_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, event_type TEXT NOT NULL,
                actor TEXT NOT NULL, payload_json TEXT NOT NULL, created_at TEXT NOT NULL,
                previous_hash TEXT NOT NULL DEFAULT '', event_hash TEXT NOT NULL DEFAULT '',
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
            )""")
            self._connection.execute("CREATE INDEX IF NOT EXISTS idx_task_events_task_time ON task_events(task_id, created_at, event_id)")
            # Additive index for runtime_estimate_seconds(), which runs on every enqueue without an explicit
            # estimate: filter by event_type and read newest-first without a full scan + sort.
            self._connection.execute("CREATE INDEX IF NOT EXISTS idx_task_events_type_time ON task_events(event_type, created_at)")
            event_columns = {row["name"] for row in self._connection.execute("PRAGMA table_info(task_events)")}
            if "previous_hash" not in event_columns:
                self._add_column_idempotent("task_events", "previous_hash", "TEXT NOT NULL DEFAULT ''")
            if "event_hash" not in event_columns:
                self._add_column_idempotent("task_events", "event_hash", "TEXT NOT NULL DEFAULT ''")
            self._connection.execute("""CREATE TABLE IF NOT EXISTS approval_credentials (
                nonce_hash TEXT PRIMARY KEY, ticket_id TEXT NOT NULL, issuer TEXT NOT NULL,
                source TEXT NOT NULL, issued_at TEXT NOT NULL, expires_at TEXT NOT NULL,
                signature TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('issued','consumed','expired')),
                consumed_at TEXT, FOREIGN KEY(ticket_id) REFERENCES tasks(id) ON DELETE CASCADE
            )""")
            self._migrate_event_hash_chain()
            self._connection.commit()
        except BaseException:
            self._connection.close()
            raise

    def _add_column_idempotent(self, table: str, column: str, declaration: str) -> None:
        try:
            self._connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
        except sqlite3.OperationalError as exc:
            if "duplicate column name" not in str(exc).casefold():
                raise

    def _enable_wal_mode(self) -> None:
        """Enable WAL once, tolerating another concurrent opener doing the same."""
        for attempt in range(10):
            try:
                mode = str(self._connection.execute("PRAGMA journal_mode").fetchone()[0]).lower()
                if mode == "wal":
                    return
                mode = str(self._connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]).lower()
                if mode == "wal":
                    return
                raise sqlite3.OperationalError("database is busy while enabling WAL mode")
            except sqlite3.OperationalError as exc:
                message = str(exc).casefold()
                if "locked" not in message and "busy" not in message:
                    raise
                if attempt == 9:
                    raise
                time.sleep(min(0.05 * (attempt + 1), 0.25))

    def __enter__(self) -> TaskQueue:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
    def close(self) -> None:
        self._connection.close()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _now_datetime() -> datetime:
        return datetime.now(timezone.utc)



    @staticmethod
    def approval_timestamp_matches_event(approved_at: Any, event_created_at: Any) -> bool:
        """Bind approval metadata to the persisted human-decision event timestamp."""
        if isinstance(approved_at, str):
            try:
                approval_time = datetime.fromisoformat(approved_at.replace("Z", "+00:00"))
            except ValueError:
                return False
        elif isinstance(approved_at, (int, float)) and not isinstance(approved_at, bool):
            try:
                approval_time = datetime.fromtimestamp(float(approved_at), tz=timezone.utc)
            except (OverflowError, OSError, TypeError, ValueError):
                return False
        else:
            return False
        if approval_time.tzinfo is None or approval_time.utcoffset() is None:
            return False
        if not isinstance(event_created_at, str):
            return False
        try:
            event_time = datetime.fromisoformat(event_created_at.replace("Z", "+00:00"))
        except ValueError:
            return False
        if event_time.tzinfo is None or event_time.utcoffset() is None:
            return False
        return abs((event_time - approval_time).total_seconds()) <= 1.0

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        return {
            "id": row["id"],
            "idempotency_key": row["idempotency_key"],
            "title": row["title"],
            "payload": json.loads(row["payload_json"]),
            "status": row["status"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "lease_owner": row["lease_owner"],
            "lease_expires_at": row["lease_expires_at"],
            "heartbeat_at": row["heartbeat_at"],
            "attempts": row["attempts"],
            "priority": row["priority"],
            "estimated_seconds": row["estimated_seconds"],
            "workload_class": row["workload_class"],
            "recovery_policy": row["recovery_policy"],
            "depends_on": json.loads(row["depends_on_json"]),
        }
    def enqueue(
        self, title: str, payload: dict[str, Any], *,
        priority: int = 50, estimated_seconds: int | None = None,
        recovery_policy: str = "retry", idempotency_key: str | None = None,
        depends_on: tuple[str, ...] = (), require_approval: bool = False,
        workload_class: str = "general",
    ) -> dict[str, Any]:
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Task title must not be empty")
        if not isinstance(require_approval, bool):
            raise ValueError("require_approval must be a boolean")
        initial_status = "waiting_approval" if require_approval else "queued"
        if idempotency_key is not None and (
            not isinstance(idempotency_key, str) or not idempotency_key.strip() or len(idempotency_key) > 200
        ):
            raise ValueError("idempotency_key must be non-empty text of at most 200 characters")
        if isinstance(priority, bool) or not isinstance(priority, int) or not 0 <= priority <= 100:
            raise ValueError("priority must be an integer from 0 to 100")
        if not isinstance(workload_class, str) or workload_class not in {"general", "research", "coding", "media", "writing", "operations"}:
            raise ValueError("workload_class must be a supported class")
        if estimated_seconds is None:
            estimated_seconds = self.runtime_estimate_seconds(workload_class=workload_class)["estimated_seconds"]
        if isinstance(estimated_seconds, bool) or not isinstance(estimated_seconds, int) or estimated_seconds <= 0:
            raise ValueError("estimated_seconds must be a positive integer")
        if not isinstance(recovery_policy, str) or recovery_policy not in {"retry", "manual"}:
            raise ValueError("recovery_policy must be 'retry' or 'manual'")
        if not isinstance(depends_on, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in depends_on
        ):
            raise ValueError("depends_on must be a tuple of non-empty task IDs")
        if len(set(depends_on)) != len(depends_on):
            raise ValueError("depends_on must not contain duplicate task IDs")
        if idempotency_key is not None:
            existing = self._connection.execute(
                "SELECT id FROM tasks WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
            if existing:
                task = self.get(existing["id"])
                assert task is not None
                return task
        if depends_on:
            placeholders = ",".join("?" for _ in depends_on)
            found = {
                row["id"] for row in self._connection.execute(
                    f"SELECT id FROM tasks WHERE id IN ({placeholders})", depends_on
                ).fetchall()
            }
            missing = sorted(set(depends_on) - found)
            if missing:
                raise ValueError(f"unknown dependency task IDs: {', '.join(missing)}")
        now = self._now()
        task_id = uuid.uuid4().hex
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            self._connection.execute(
                "INSERT INTO tasks (id, idempotency_key, title, payload_json, status, created_at, updated_at, priority, estimated_seconds, workload_class, recovery_policy, depends_on_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, idempotency_key, title.strip(), json.dumps(payload, ensure_ascii=False),
                 initial_status, now, now, priority, estimated_seconds, workload_class, recovery_policy, json.dumps(depends_on)),
            )
            self._record_event(task_id, "ticket.created", "commander", {"title": title.strip(), "priority": priority})
            if require_approval:
                self._record_event(task_id, "approval.requested", "commander", {"required": True})
            self._connection.commit()
        except sqlite3.IntegrityError:
            self._connection.rollback()
            if idempotency_key is None:
                raise
            existing = self._connection.execute(
                "SELECT id FROM tasks WHERE idempotency_key = ?", (idempotency_key,)
            ).fetchone()
            if existing is None:
                raise
            task = self.get(existing["id"])
            assert task is not None
            return task
        task = self.get(task_id)
        assert task is not None
        return task

    @staticmethod
    def _canonical_event_hash(event: dict[str, Any]) -> str:
        encoded = json.dumps(event, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def _migrate_event_hash_chain(self) -> None:
        """Backfill legacy events in insertion order; future appends are chained transactionally."""
        pending = self._connection.execute(
            "SELECT 1 FROM task_events WHERE event_hash='' OR previous_hash='' LIMIT 1"
        ).fetchone()
        if pending is None:
            return
        heads: dict[str, str] = {}
        rows = self._connection.execute("SELECT rowid, * FROM task_events ORDER BY rowid").fetchall()
        for row in rows:
            previous = heads.get(row["task_id"], "0" * 64)
            stored_hash = row["event_hash"] if "event_hash" in row.keys() else ""
            if stored_hash:
                heads[row["task_id"]] = stored_hash
                continue
            event = {
                "event_id": row["event_id"], "task_id": row["task_id"],
                "event_type": row["event_type"], "actor": row["actor"],
                "payload_json": row["payload_json"], "created_at": row["created_at"],
                "previous_hash": previous,
            }
            digest = self._canonical_event_hash(event)
            self._connection.execute(
                "UPDATE task_events SET previous_hash=?, event_hash=? WHERE event_id=?",
                (previous, digest, row["event_id"]),
            )
            heads[row["task_id"]] = digest

    def _record_event(
        self, task_id: str, event_type: str, actor: str, payload: Any = None, *,
        created_at: str | None = None, _human_decision_capability: object | None = None,
    ) -> None:
        """Append a bounded lifecycle event and its per-Ticket SHA-256 chain link."""
        if isinstance(event_type, str) and event_type.strip() == "human.decision" and _human_decision_capability is not self._human_decision_capability:
            raise PermissionError("human.decision events must use the independent human approval entry")
        if not isinstance(event_type, str) or not event_type.strip() or len(event_type) > 80:
            raise ValueError("event_type must be non-empty text of at most 80 characters")
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 120:
            raise ValueError("actor must be non-empty text of at most 120 characters")
        encoded = json.dumps(payload if payload is not None else {}, ensure_ascii=False, allow_nan=False)
        if len(encoded.encode("utf-8")) > 16384:
            raise ValueError("task event payload exceeds 16 KiB")
        prior = self._connection.execute(
            "SELECT event_hash FROM task_events WHERE task_id=? ORDER BY rowid DESC LIMIT 1", (task_id,)
        ).fetchone()
        previous_hash = prior["event_hash"] if prior and prior["event_hash"] else "0" * 64
        event = {
            "event_id": uuid.uuid4().hex, "task_id": task_id, "event_type": event_type.strip(),
            "actor": actor.strip(), "payload_json": encoded, "created_at": created_at or self._now(),
            "previous_hash": previous_hash,
        }
        event_hash = self._canonical_event_hash(event)
        self._connection.execute(
            "INSERT INTO task_events (event_id,task_id,event_type,actor,payload_json,created_at,previous_hash,event_hash) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (event["event_id"], task_id, event["event_type"], event["actor"], encoded,
             event["created_at"], previous_hash, event_hash),
        )

    def _record_human_decision_event(
        self, task_id: str, actor: str, payload: dict[str, Any], *, created_at: str | None = None,
    ) -> None:
        self._record_event(
            task_id, "human.decision", actor, payload, created_at=created_at,
            _human_decision_capability=self._human_decision_capability,
        )

    def _approval_signing_key(self) -> bytes:
        """Load or atomically create a local HMAC key scoped to this TaskQueue database."""
        key_path = self.database.with_name(self.database.name + ".approval.key")
        if str(self.database) == ":memory:":
            if not hasattr(self, "_memory_approval_key"):
                self._memory_approval_key = secrets.token_bytes(32)
            return self._memory_approval_key
        key_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(str(key_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            key = b""
            for _ in range(20):
                try:
                    key = key_path.read_bytes()
                except FileNotFoundError:
                    key = b""
                if len(key) == 32:
                    break
                time.sleep(0.01)
        else:
            key = secrets.token_bytes(32)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(key)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.chmod(key_path, 0o600)
            except OSError:
                pass
        if len(key) != 32:
            raise RuntimeError("local approval signing key is malformed; dispatch is blocked")
        return key

    @staticmethod
    def _approval_claims_bytes(claims: dict[str, Any]) -> bytes:
        return json.dumps(claims, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")

    def issue_approval_credential(
        self, task_id: str, *, issuer: str, source: str, confirmation: str, ttl_seconds: int = 300,
        payload_hash: str | None = None,
    ) -> str:
        """Independent human approval entry: persist the decision and mint a short-lived Ticket token."""
        if confirmation != "APPROVE":
            raise PermissionError("explicit APPROVE confirmation is required to issue a dispatch credential")
        if not isinstance(issuer, str):
            raise PermissionError("approval issuer must be an explicit human identity")
        issuer = issuer.strip()
        issuer_kind, separator, issuer_identity = issuer.partition(":")
        if issuer_kind not in {"user", "human"} or not separator or not issuer_identity.strip() or len(issuer) > 120:
            raise PermissionError("approval issuer must be an explicit human identity")
        if not isinstance(source, str) or not source.strip() or len(source) > 120:
            raise ValueError("approval source must be non-empty text of at most 120 characters")
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= 900:
            raise ValueError("approval credential TTL must be between 1 and 900 seconds")
        if payload_hash is not None and (not isinstance(payload_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", payload_hash)):
            raise ValueError("payload_hash must be a SHA-256 hex digest")
        key = self._approval_signing_key()
        now_dt = self._now_datetime()
        issued_at = now_dt.isoformat()
        expires_at = (now_dt + timedelta(seconds=ttl_seconds)).isoformat()
        claims = {
            "schema_version": 1, "ticket_id": task_id, "issuer": issuer.strip(),
            "source": source.strip(), "issued_at": issued_at, "expires_at": expires_at,
            "nonce": secrets.token_urlsafe(24),
        }
        signature = hmac.new(key, self._approval_claims_bytes(claims), hashlib.sha256).hexdigest()
        token = base64.urlsafe_b64encode(self._approval_claims_bytes(claims)).decode("ascii").rstrip("=") + "." + signature
        nonce_hash = hashlib.sha256(claims["nonce"].encode("utf-8")).hexdigest()
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            ticket = self.get(task_id)
            if ticket is None or ticket["status"] not in {"queued", "waiting_approval"}:
                raise PermissionError("approval credential requires an existing queued or waiting-approval Ticket")
            payload = ticket.get("payload") or {}
            if not isinstance(payload, dict):
                raise PermissionError("approval credential Ticket payload is invalid")
            if ticket["status"] == "waiting_approval":
                payload["_approval"] = {"approved_by": issuer.strip(), "approved_at": issued_at}
                self._connection.execute(
                    "UPDATE tasks SET payload_json=?,status='queued',updated_at=? WHERE id=? AND status='waiting_approval'",
                    (json.dumps(payload, ensure_ascii=False), issued_at, task_id),
                )
            # A retry after a pre-dispatch block invalidates any older unconsumed token.
            self._connection.execute(
                "UPDATE approval_credentials SET status='expired' WHERE ticket_id=? AND status='issued'",
                (task_id,),
            )
            self._connection.execute(
                "INSERT INTO approval_credentials (nonce_hash,ticket_id,issuer,source,issued_at,expires_at,signature,status) "
                "VALUES (?,?,?,?,?,?,?,'issued')",
                (nonce_hash, task_id, issuer.strip(), source.strip(), issued_at, expires_at, signature),
            )
            decision_payload = {
                "decision": "approved", "scope": "single_task_dispatch", "source": source.strip(),
                "credential_nonce_sha256": nonce_hash,
            }
            if payload_hash is not None:
                decision_payload["payload_hash"] = payload_hash
            self._record_human_decision_event(task_id, issuer.strip(), decision_payload, created_at=issued_at)
            self._record_event(task_id, "approval.credential_issued", "task-queue", {
                "issuer": issuer.strip(), "source": source.strip(), "expires_at": expires_at,
                "credential_nonce_sha256": nonce_hash,
            }, created_at=issued_at)
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        return token

    def consume_approval_credential(
        self, task_id: str, credential: str, *, expected_payload_hash: str | None = None,
    ) -> dict[str, Any]:
        """Verify and atomically consume one signed credential for exactly one Ticket.

        When expected_payload_hash is supplied, the latest persisted human approval
        must still be approved and must bind that exact payload digest. A later
        rejection revokes an otherwise unconsumed credential.
        """
        if expected_payload_hash is not None and (
            not isinstance(expected_payload_hash, str)
            or not re.fullmatch(r"[0-9a-f]{64}", expected_payload_hash)
        ):
            raise ValueError("expected_payload_hash must be a SHA-256 hex digest")
        reason = "invalid credential"
        claims: dict[str, Any] | None = None
        signature = ""
        try:
            if not isinstance(credential, str) or len(credential) > 4096 or credential.count(".") != 1:
                raise ValueError("malformed token")
            encoded, signature = credential.split(".", 1)
            raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            claims = json.loads(raw.decode("utf-8"))
            if not isinstance(claims, dict) or set(claims) != {
                "schema_version", "ticket_id", "issuer", "source", "issued_at", "expires_at", "nonce"
            }:
                raise ValueError("invalid claims")
            expected = hmac.new(self._approval_signing_key(), self._approval_claims_bytes(claims), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(signature, expected):
                reason = "invalid signature"
            elif claims.get("ticket_id") != task_id:
                reason = "ticket mismatch"
            else:
                expiry = datetime.fromisoformat(str(claims["expires_at"]).replace("Z", "+00:00"))
                if expiry.tzinfo is None or expiry <= self._now_datetime():
                    reason = "expired credential"
                elif type(claims.get("schema_version")) is not int or claims["schema_version"] != 1 or not all(
                    isinstance(claims.get(field), str) and claims[field]
                    for field in ("issuer", "source", "issued_at", "expires_at", "nonce")
                ):
                    reason = "invalid claims"
                else:
                    reason = ""
        except (ValueError, TypeError, UnicodeError, json.JSONDecodeError, base64.binascii.Error):
            reason = "invalid credential"
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            if self.get(task_id) is None:
                raise KeyError(task_id)
            if reason:
                if reason == "expired credential" and claims is not None:
                    expired_nonce_hash = hashlib.sha256(str(claims.get("nonce", "")).encode("utf-8")).hexdigest()
                    self._connection.execute(
                        "UPDATE approval_credentials SET status='expired' "
                        "WHERE nonce_hash=? AND status='issued'", (expired_nonce_hash,),
                    )
                self._record_event(task_id, "approval.credential_rejected", "task-queue", {"reason": reason})
                self._connection.commit()
                raise PermissionError(reason)
            nonce_hash = hashlib.sha256(claims["nonce"].encode("utf-8")).hexdigest()
            stored = self._connection.execute(
                "SELECT * FROM approval_credentials WHERE nonce_hash=?", (nonce_hash,)
            ).fetchone()
            if (stored is None or stored["ticket_id"] != task_id or stored["signature"] != signature
                    or stored["issuer"] != claims["issuer"] or stored["source"] != claims["source"]):
                reason = "unknown or mismatched credential"
            elif stored["status"] != "issued":
                reason = "credential already consumed (replay or revoked)"
            else:
                decision_row = self._connection.execute(
                    "SELECT payload_json FROM task_events WHERE task_id=? AND event_type='human.decision' "
                    "ORDER BY rowid DESC LIMIT 1", (task_id,),
                ).fetchone()
                decision_payload: Any = None
                if decision_row is not None:
                    try:
                        decision_payload = json.loads(decision_row["payload_json"])
                    except (TypeError, ValueError, json.JSONDecodeError):
                        decision_payload = None
                if not isinstance(decision_payload, dict) or decision_payload.get("decision") != "approved":
                    reason = "approval revoked or latest human decision is not approved"
                elif (
                    expected_payload_hash is not None
                    and decision_payload.get("payload_hash") != expected_payload_hash
                ):
                    reason = "approval payload hash mismatch"
                if reason:
                    self._connection.execute(
                        "UPDATE approval_credentials SET status='expired' "
                        "WHERE nonce_hash=? AND status='issued'", (nonce_hash,),
                    )
                else:
                    consumed_at = self._now()
                    cursor = self._connection.execute(
                        "UPDATE approval_credentials SET status='consumed',consumed_at=? "
                        "WHERE nonce_hash=? AND status='issued'", (consumed_at, nonce_hash),
                    )
                    if cursor.rowcount != 1:
                        reason = "credential already consumed (replay)"
                    else:
                        self._record_event(task_id, "approval.credential_consumed", "task-queue", {
                            "issuer": claims["issuer"], "source": claims["source"],
                            "credential_nonce_sha256": nonce_hash,
                        }, created_at=consumed_at)
            if reason:
                self._record_event(task_id, "approval.credential_rejected", "task-queue", {"reason": reason})
            self._connection.commit()
        except PermissionError:
            if self._connection.in_transaction:
                self._connection.rollback()
            raise
        except Exception:
            self._connection.rollback()
            raise
        if reason:
            raise PermissionError(reason)
        return claims
    def verify_event_chain(self, task_id: str) -> dict[str, Any]:
        """Verify the per-Ticket append-only event hash chain in insertion order."""
        rows = self._connection.execute(
            "SELECT event_id,task_id,event_type,actor,payload_json,created_at,previous_hash,event_hash "
            "FROM task_events WHERE task_id=? ORDER BY rowid", (task_id,)
        ).fetchall()
        previous = "0" * 64
        for index, row in enumerate(rows):
            if row["previous_hash"] != previous:
                return {"valid": False, "reason": "previous_hash_mismatch", "event_id": row["event_id"], "checked": index}
            event = {key: row[key] for key in (
                "event_id", "task_id", "event_type", "actor", "payload_json", "created_at", "previous_hash"
            )}
            actual = self._canonical_event_hash(event)
            if not hmac.compare_digest(str(row["event_hash"]), actual):
                return {"valid": False, "reason": "event_hash_mismatch", "event_id": row["event_id"], "checked": index}
            previous = actual
        return {"valid": True, "reason": None, "checked": len(rows), "head_hash": previous}

    def record_event(self, task_id: str, event_type: str, *, actor: str, payload: Any = None) -> dict[str, Any]:
        """Persist a non-human lifecycle event; human decisions have a dedicated entry point."""
        if isinstance(event_type, str) and event_type in {
            "contextual_inquiry.context_attached",
            "contextual_inquiry.review_only_authorized",
        }:
            raise PermissionError(
                "contextual-inquiry security audit events require a trusted queue transition via the dedicated queue transition API"
            )
        if isinstance(event_type, str) and event_type.strip() == "human.decision":
            raise PermissionError("human.decision events must be created through the independent human approval entry")
        if self.get(task_id) is None:
            raise KeyError(task_id)
        self._record_event(task_id, event_type, actor, payload)
        self._connection.commit()
        return self.events(task_id)[-1]

    def record_human_decision(
        self, task_id: str, *, decision: str, actor: str, confirmation: str, source: str,
        payload_hash: str | None = None,
    ) -> dict[str, Any]:
        """Independent human decision entry; generic record_event cannot mint human decisions."""
        if confirmation not in {"APPROVE", "REJECT"}:
            raise PermissionError("explicit APPROVE or REJECT confirmation is required")
        if not isinstance(actor, str):
            raise PermissionError("human decision requires an explicit human identity")
        actor = actor.strip()
        actor_kind, separator, actor_identity = actor.partition(":")
        if actor_kind not in {"user", "human"} or not separator or not actor_identity.strip():
            raise PermissionError("human decision requires an explicit human identity")
        if decision not in {"approved", "rejected"}:
            raise ValueError("decision must be approved or rejected")
        if (decision == "approved") != (confirmation == "APPROVE"):
            raise PermissionError("decision does not match explicit confirmation")
        if not isinstance(source, str) or not source.strip() or len(source) > 120:
            raise ValueError("decision source must be non-empty text")
        if payload_hash is not None and (not isinstance(payload_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", payload_hash)):
            raise ValueError("payload_hash must be a SHA-256 hex digest")
        if self.get(task_id) is None:
            raise KeyError(task_id)
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            decision_payload = {"decision": decision, "source": source.strip()}
            if payload_hash is not None:
                decision_payload["payload_hash"] = payload_hash
            self._record_human_decision_event(task_id, actor, decision_payload)
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        return self.events(task_id)[-1]

    def workflow_revision(self, task_id: str) -> int:
        if self.get(task_id) is None:
            raise KeyError(task_id)
        return int(self._connection.execute(
            "SELECT COUNT(*) FROM task_events WHERE task_id=? AND event_type LIKE 'workflow.%'",
            (task_id,),
        ).fetchone()[0])

    def authorize_contextual_inquiry_review_only(
        self, task_id: str, *, authorized_by: str, expected_updated_at: str,
    ) -> dict[str, Any]:
        """Record a separate human authorization for review-only processing.

        This deliberately leaves the Ticket in waiting_approval and never sets
        _approved. It is an auditable decision record, not a worker dispatch,
        downstream approval, or identity/authentication boundary.
        """
        if not isinstance(authorized_by, str) or not authorized_by.strip() or len(authorized_by) > 120:
            raise ValueError("authorized_by must be non-empty text of at most 120 characters")
        if not isinstance(expected_updated_at, str) or not expected_updated_at.strip():
            raise ValueError("expected_updated_at must be a non-empty task revision timestamp")

        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT payload_json, status, updated_at FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if row is None:
                raise KeyError(task_id)
            if row["status"] != "waiting_approval":
                raise PermissionError("review-only authorization requires a waiting_approval Ticket")
            if row["updated_at"] != expected_updated_at:
                raise RuntimeError("contextual inquiry Ticket revision conflict")
            payload = json.loads(row["payload_json"])
            envelope = payload.get("case_context_envelope")
            if (
                payload.get("kind") != "contextual_inquiry_review"
                or payload.get("case_context_envelope_stored") is not True
                or not isinstance(envelope, dict)
                or set(envelope) != {"version", "protection", "ciphertext_b64"}
                or type(envelope.get("version")) is not int
                or envelope.get("version") != 1
                or envelope.get("protection") != "windows-dpapi-current-user"
                or not isinstance(envelope.get("ciphertext_b64"), str)
                or not envelope["ciphertext_b64"]
                or len(envelope["ciphertext_b64"]) > 4 * 1024 * 1024
                or payload.get("context_status") != "encrypted_pending_handler"
                or payload.get("case_context_attached") is not False
                or payload.get("requires_context_reentry") is not True
                or payload.get("long_term_storage_performed") is not False
            ):
                raise PermissionError(
                    "review-only authorization requires a pending contextual-inquiry Ticket with a well-formed DPAPI envelope"
                )
            if "_review_authorization" in payload:
                raise ValueError("contextual inquiry review-only authorization already exists")
            authorized_at = self._now()
            actor = authorized_by.strip()
            payload["_review_authorization"] = {
                "scope": "review_only",
                "authorized_by": actor,
                "authorized_at": authorized_at,
            }
            cursor = self._connection.execute(
                "UPDATE tasks SET payload_json = ?, updated_at = ? "
                "WHERE id = ? AND status = 'waiting_approval' AND updated_at = ?",
                (json.dumps(payload, ensure_ascii=False), authorized_at, task_id, expected_updated_at),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("contextual inquiry Ticket revision conflict")
            self._record_event(
                task_id,
                "contextual_inquiry.review_only_authorized",
                actor,
                {"scope": "review_only"},
            )
            event = self._connection.execute(
                "SELECT event_id, task_id, event_type, actor, payload_json, created_at "
                "FROM task_events WHERE task_id = ? ORDER BY rowid DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            self._connection.commit()
            return {
                "event_id": event["event_id"],
                "task_id": event["task_id"],
                "event_type": event["event_type"],
                "actor": event["actor"],
                "payload": json.loads(event["payload_json"]),
                "created_at": event["created_at"],
                "task": self.get(task_id),
            }
        except Exception:
            self._connection.rollback()
            raise

    def claim_contextual_inquiry_review_only(
        self, task_id: str, *, worker_id: str, lease_seconds: int = 300,
        expected_updated_at: str,
    ) -> dict[str, Any]:
        """Claim exactly one separately authorized review-only Ticket.

        This is a dedicated, auditable lease transition from waiting_approval
        to running. It never sets the Ticket's _approved flag or authorizes
        downstream knowledge persistence or action execution.
        """
        if not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 128:
            raise ValueError("task_id must be non-empty text of at most 128 characters")
        if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 120:
            raise ValueError("worker_id must be non-empty text of at most 120 characters")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or lease_seconds <= 0:
            raise ValueError("lease_seconds must be a positive integer")
        if not isinstance(expected_updated_at, str) or not expected_updated_at.strip():
            raise ValueError("expected_updated_at must be a non-empty Ticket revision timestamp")

        now = datetime.now(timezone.utc)
        timestamp = now.isoformat()
        expires = (now + timedelta(seconds=lease_seconds)).isoformat()
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT payload_json, status, updated_at FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if row is None:
                raise KeyError(task_id)
            if row["status"] != "waiting_approval":
                raise PermissionError("review-only claim requires a waiting_approval Ticket")
            if row["updated_at"] != expected_updated_at:
                raise RuntimeError("contextual inquiry Ticket revision conflict")

            payload = json.loads(row["payload_json"])
            authorization = payload.get("_review_authorization")
            envelope = payload.get("case_context_envelope")
            if (
                payload.get("kind") != "contextual_inquiry_review"
                or not isinstance(authorization, dict)
                or set(authorization) != {"scope", "authorized_by", "authorized_at"}
                or authorization.get("scope") != "review_only"
                or not isinstance(authorization.get("authorized_by"), str)
                or not authorization["authorized_by"].strip()
                or not isinstance(authorization.get("authorized_at"), str)
                or not authorization["authorized_at"].strip()
                or payload.get("case_context_envelope_stored") is not True
                or not isinstance(envelope, dict)
                or set(envelope) != {"version", "protection", "ciphertext_b64"}
                or type(envelope.get("version")) is not int
                or envelope.get("version") != 1
                or envelope.get("protection") != "windows-dpapi-current-user"
                or not isinstance(envelope.get("ciphertext_b64"), str)
                or not envelope["ciphertext_b64"]
                or len(envelope["ciphertext_b64"]) > 4 * 1024 * 1024
                or payload.get("context_status") != "encrypted_pending_handler"
                or payload.get("case_context_attached") is not False
                or payload.get("requires_context_reentry") is not True
                or payload.get("long_term_storage_performed") is not False
                or payload.get("_approved") is True
            ):
                raise PermissionError(
                    "review-only claim requires a separately authorized pending Ticket with encrypted context"
                )

            authorization_event = self._connection.execute(
                "SELECT actor, payload_json FROM task_events "
                "WHERE task_id = ? AND event_type = 'contextual_inquiry.review_only_authorized' "
                "ORDER BY rowid DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            if authorization_event is None:
                raise PermissionError("review-only claim requires its dedicated human authorization audit record")
            try:
                authorization_event_payload = json.loads(authorization_event["payload_json"])
            except (TypeError, ValueError):
                authorization_event_payload = None
            if (
                authorization_event["actor"] != authorization["authorized_by"]
                or authorization_event_payload != {"scope": "review_only"}
            ):
                raise PermissionError("review-only authorization audit record does not match the Ticket")

            cursor = self._connection.execute(
                "UPDATE tasks SET status='running', updated_at=?, lease_owner=?, "
                "lease_expires_at=?, heartbeat_at=?, attempts=attempts+1 "
                "WHERE id=? AND status='waiting_approval' AND updated_at=?",
                (timestamp, worker_id.strip(), expires, timestamp, task_id, expected_updated_at),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("contextual inquiry Ticket revision conflict")
            self._record_event(
                task_id,
                "assignment.contextual_review_only_claimed",
                worker_id.strip(),
                {"scope": "review_only", "lease_expires_at": expires},
            )
            self._connection.commit()
            claimed = self.get(task_id)
            assert claimed is not None
            return claimed
        except Exception:
            self._connection.rollback()
            raise


    def complete_contextual_inquiry_review_only(
        self, task_id: str, *, worker_id: str, expected_updated_at: str,
        encrypted_review_result: dict[str, Any],
    ) -> dict[str, Any]:
        """Atomically attach an encrypted, validated review result and release its lease.

        The result is never written to the generic _result field or event payload.
        This transition returns the Ticket to human approval; it never approves it.
        """
        if not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 128:
            raise ValueError("task_id must be non-empty text of at most 128 characters")
        if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 120:
            raise ValueError("worker_id must be non-empty text of at most 120 characters")
        if not isinstance(expected_updated_at, str) or not expected_updated_at.strip():
            raise ValueError("expected_updated_at must be a non-empty Ticket revision timestamp")
        if not isinstance(encrypted_review_result, dict):
            raise TypeError("encrypted_review_result must be a DPAPI envelope")

        import hashlib

        from muse.contextual_inquiry_security import (
            deserialize_contextual_inquiry,
            deserialize_contextual_inquiry_review_result,
            unprotect_case_bytes,
        )

        timestamp = datetime.now(timezone.utc).isoformat()
        actor = "contextual-inquiry-review-handler"
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT payload_json, status, updated_at, lease_owner, lease_expires_at, idempotency_key "
                "FROM tasks WHERE id = ?",
                (task_id,),
            ).fetchone()
            if row is None:
                raise KeyError(task_id)
            if row["status"] != "running":
                raise PermissionError("contextual inquiry review completion requires a running review-only lease")
            if row["updated_at"] != expected_updated_at:
                raise RuntimeError("contextual inquiry Ticket revision conflict")
            if row["lease_owner"] != worker_id.strip():
                raise PermissionError("contextual inquiry review completion requires the current Worker lease owner")
            try:
                expiry = datetime.fromisoformat(row["lease_expires_at"])
            except (TypeError, ValueError):
                raise PermissionError("contextual inquiry review Worker lease expiry is invalid") from None
            if expiry.tzinfo is None or expiry.astimezone(timezone.utc) <= datetime.now(timezone.utc):
                raise PermissionError("contextual inquiry review Worker lease has expired")

            payload = json.loads(row["payload_json"])
            if not isinstance(payload, dict):
                raise PermissionError("contextual inquiry review Ticket payload is invalid")
            authorization = payload.get("_review_authorization")
            case_envelope = payload.get("case_context_envelope")
            if (
                payload.get("kind") != "contextual_inquiry_review"
                or not isinstance(authorization, dict)
                or set(authorization) != {"scope", "authorized_by", "authorized_at"}
                or authorization.get("scope") != "review_only"
                or not isinstance(authorization.get("authorized_by"), str)
                or not authorization["authorized_by"].strip()
                or not isinstance(authorization.get("authorized_at"), str)
                or not authorization["authorized_at"].strip()
                or payload.get("case_context_envelope_stored") is not True
                or not isinstance(case_envelope, dict)
                or payload.get("context_status") != "encrypted_pending_handler"
                or payload.get("case_context_attached") is not False
                or payload.get("requires_context_reentry") is not True
                or payload.get("long_term_storage_performed") is not False
                or "_approved" in payload
                or "_result" in payload
                or "review_result_envelope" in payload
            ):
                raise PermissionError("Ticket is not an eligible pending contextual inquiry review")

            authorization_event = self._connection.execute(
                "SELECT actor, payload_json FROM task_events "
                "WHERE task_id = ? AND event_type = 'contextual_inquiry.review_only_authorized' "
                "ORDER BY rowid DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            if authorization_event is None:
                raise PermissionError("review completion requires its dedicated human authorization audit record")
            try:
                authorization_payload = json.loads(authorization_event["payload_json"])
            except (TypeError, ValueError):
                authorization_payload = None
            if (
                authorization_event["actor"] != authorization["authorized_by"]
                or authorization_payload != {"scope": "review_only"}
            ):
                raise PermissionError("review-only authorization audit record does not match the Ticket")

            claim_event = self._connection.execute(
                "SELECT actor, payload_json FROM task_events "
                "WHERE task_id = ? AND event_type = 'assignment.contextual_review_only_claimed' "
                "ORDER BY rowid DESC LIMIT 1",
                (task_id,),
            ).fetchone()
            if claim_event is None:
                raise PermissionError("review completion requires its dedicated Worker claim audit record")
            try:
                claim_payload = json.loads(claim_event["payload_json"])
            except (TypeError, ValueError):
                claim_payload = None
            if (
                claim_event["actor"] != worker_id.strip()
                or claim_payload != {
                    "scope": "review_only", "lease_expires_at": row["lease_expires_at"],
                }
            ):
                raise PermissionError("review-only Worker claim audit record does not match the live lease")

            existing_attachment = self._connection.execute(
                "SELECT 1 FROM task_events WHERE task_id = ? "
                "AND event_type = 'contextual_inquiry.context_attached' LIMIT 1",
                (task_id,),
            ).fetchone()
            if existing_attachment is not None:
                raise PermissionError("contextual inquiry review result has already been attached")

            inquiry = deserialize_contextual_inquiry(unprotect_case_bytes(case_envelope))
            expected_idempotency_key = (
                "contextual-inquiry-review:"
                + hashlib.sha256(inquiry.inquiry_id.encode("utf-8")).hexdigest()
            )
            if row["idempotency_key"] != expected_idempotency_key:
                raise PermissionError("encrypted inquiry identity does not match the TaskQueue Ticket")
            result_plaintext = unprotect_case_bytes(encrypted_review_result)
            deserialize_contextual_inquiry_review_result(result_plaintext, inquiry)
            # Decryption/validation can consume time; the lease must still be live
            # immediately before the lease-fenced state transition.
            if expiry.astimezone(timezone.utc) <= datetime.now(timezone.utc):
                raise PermissionError("contextual inquiry review Worker lease expired during result validation")

            payload["review_result_envelope"] = encrypted_review_result
            payload["case_context_attached"] = True
            payload["requires_context_reentry"] = False
            payload["context_status"] = "validated_attached"
            cursor = self._connection.execute(
                "UPDATE tasks SET payload_json = ?, status = 'waiting_approval', updated_at = ?, "
                "lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL "
                "WHERE id = ? AND status = 'running' AND updated_at = ? "
                "AND lease_owner = ? AND lease_expires_at = ?",
                (
                    json.dumps(payload, ensure_ascii=False), timestamp, task_id,
                    expected_updated_at, worker_id.strip(), row["lease_expires_at"],
                ),
            )
            if cursor.rowcount != 1:
                raise RuntimeError("contextual inquiry Ticket revision or lease conflict")
            self._record_event(
                task_id, "contextual_inquiry.context_attached", actor,
                {"attachment_state": "validated"},
            )
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise

        completed = self.get(task_id)
        assert completed is not None
        return completed

    def load_contextual_inquiry_review_result(self, task_id: str) -> dict[str, Any]:
        """Decrypt one validated review result only for a trusted UI caller.

        This is a read-only, non-generic access path. It does not alter Ticket
        state, persist plaintext, approve the task, or return the original case.
        Callers must not write the returned plaintext to stdout, psmux logs,
        task events, telemetry, or any persistent store.
        """
        import hashlib

        from muse.contextual_inquiry_security import (
            deserialize_contextual_inquiry,
            deserialize_contextual_inquiry_review_result,
            unprotect_case_bytes,
        )

        task = self.get(task_id)
        if task is None:
            raise KeyError(task_id)
        payload = task.get("payload")
        if (
            task.get("status") != "waiting_approval"
            or not isinstance(payload, dict)
            or payload.get("kind") != "contextual_inquiry_review"
            or payload.get("case_context_envelope_stored") is not True
            or not isinstance(payload.get("case_context_envelope"), dict)
            or payload.get("case_context_attached") is not True
            or payload.get("requires_context_reentry") is not False
            or payload.get("context_status") != "validated_attached"
            or payload.get("long_term_storage_performed") is not False
            or not isinstance(payload.get("review_result_envelope"), dict)
            or "_approved" in payload
            or "_result" in payload
            or task.get("lease_owner") is not None
            or task.get("lease_expires_at") is not None
        ):
            raise PermissionError("contextual inquiry review result is not ready for human review")

        authorization = payload.get("_review_authorization")
        if (
            not isinstance(authorization, dict)
            or set(authorization) != {"scope", "authorized_by", "authorized_at"}
            or authorization.get("scope") != "review_only"
            or not isinstance(authorization.get("authorized_by"), str)
            or not authorization["authorized_by"].strip()
            or not isinstance(authorization.get("authorized_at"), str)
            or not authorization["authorized_at"].strip()
        ):
            raise PermissionError("human review result requires a valid review-only authorization")

        rows = self._connection.execute(
            "SELECT rowid, event_type, actor, payload_json FROM task_events "
            "WHERE task_id = ? AND event_type IN ("
            "'contextual_inquiry.review_only_authorized', "
            "'assignment.contextual_review_only_claimed', "
            "'contextual_inquiry.context_attached') ORDER BY rowid",
            (task_id,),
        ).fetchall()
        authorization_events = [row for row in rows if row["event_type"] == "contextual_inquiry.review_only_authorized"]
        claim_events = [row for row in rows if row["event_type"] == "assignment.contextual_review_only_claimed"]
        attachment_events = [row for row in rows if row["event_type"] == "contextual_inquiry.context_attached"]
        if (
            len(authorization_events) != 1
            or len(claim_events) != 1
            or len(attachment_events) != 1
        ):
            raise PermissionError(
                "human review result requires exactly one authorization, Worker claim audit, and attachment audit"
            )
        try:
            authorization_payload = json.loads(authorization_events[0]["payload_json"])
            claim_payload = json.loads(claim_events[0]["payload_json"])
            attachment_payload = json.loads(attachment_events[0]["payload_json"])
            claim_expiry = datetime.fromisoformat(claim_payload["lease_expires_at"])
        except (KeyError, TypeError, ValueError):
            raise PermissionError("human review result audit records are malformed") from None
        if (
            authorization_events[0]["actor"] != authorization["authorized_by"]
            or authorization_payload != {"scope": "review_only"}
            or not isinstance(claim_events[0]["actor"], str)
            or not claim_events[0]["actor"].strip()
            or claim_payload.get("scope") != "review_only"
            or set(claim_payload) != {"scope", "lease_expires_at"}
            or claim_expiry.tzinfo is None
            or not (
                authorization_events[0]["rowid"]
                < claim_events[0]["rowid"]
                < attachment_events[0]["rowid"]
            )
            or attachment_events[0]["actor"] != "contextual-inquiry-review-handler"
            or attachment_payload != {"attachment_state": "validated"}
        ):
            raise PermissionError("human review result audit records do not match the validated Ticket")

        inquiry = deserialize_contextual_inquiry(
            unprotect_case_bytes(payload["case_context_envelope"])
        )
        expected_idempotency_key = (
            "contextual-inquiry-review:"
            + hashlib.sha256(inquiry.inquiry_id.encode("utf-8")).hexdigest()
        )
        if task.get("idempotency_key") != expected_idempotency_key:
            raise PermissionError("encrypted inquiry identity does not match the TaskQueue Ticket")
        return deserialize_contextual_inquiry_review_result(
            unprotect_case_bytes(payload["review_result_envelope"]),
            inquiry,
        )


    def workflow_events(self, task_id: str, *, limit: int = 500) -> list[dict[str, Any]]:
        """Read the binding plus recent workflow events from the existing Ticket log."""
        if not isinstance(limit, int) or isinstance(limit, bool) or not 2 <= limit <= 500:
            raise ValueError("workflow event limit must be between 2 and 500")
        if self.get(task_id) is None:
            raise KeyError(task_id)
        first = self._connection.execute(
            "SELECT event_id, task_id, event_type, actor, payload_json, created_at "
            "FROM task_events WHERE task_id=? AND event_type='workflow.bound' ORDER BY rowid LIMIT 1",
            (task_id,),
        ).fetchone()
        tail = self._connection.execute(
            "SELECT event_id, task_id, event_type, actor, payload_json, created_at "
            "FROM task_events WHERE task_id=? AND event_type LIKE 'workflow.%' "
            "AND event_type!='workflow.bound' ORDER BY rowid DESC LIMIT ?",
            (task_id, limit - (1 if first else 0)),
        ).fetchall()
        rows = ([first] if first else []) + list(reversed(tail))
        return [{"event_id": row["event_id"], "task_id": row["task_id"],
                 "event_type": row["event_type"], "actor": row["actor"],
                 "payload": json.loads(row["payload_json"]), "created_at": row["created_at"]}
                for row in rows]

    def workflow_status(self, task_id: str) -> str:
        """Derive workflow control state from the latest durable control event."""
        if self.get(task_id) is None:
            raise KeyError(task_id)
        row = self._connection.execute(
            "SELECT event_type FROM task_events WHERE task_id=? "
            "AND event_type IN ('workflow.paused','workflow.resumed','workflow.cancelled','workflow.completed','workflow.failed') "
            "ORDER BY rowid DESC LIMIT 1", (task_id,)
        ).fetchone()
        if row is None or row["event_type"] == "workflow.resumed":
            return "active"
        return {
            "workflow.paused": "paused",
            "workflow.cancelled": "cancelled",
            "workflow.completed": "completed",
            "workflow.failed": "failed",
        }[row["event_type"]]

    def record_workflow_event(
        self, task_id: str, event_type: str, *, actor: str, payload: Any = None,
        expected_revision: int | None = None, expected_worker_id: str | None = None,
    ) -> dict[str, Any]:
        """Append a workflow event with CAS and optional live-lease fencing."""
        if not isinstance(event_type, str) or not event_type.startswith("workflow.") or len(event_type) > 80:
            raise ValueError("workflow event type must use the workflow.* namespace")
        if expected_revision is not None and (
            isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 0
        ):
            raise ValueError("expected_revision must be a non-negative integer")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            task = self.get(task_id)
            if task is None:
                raise KeyError(task_id)
            revision = self.workflow_revision(task_id)
            if expected_revision is not None and revision != expected_revision:
                raise RuntimeError(f"workflow revision conflict: expected {expected_revision}, found {revision}")
            if event_type == "workflow.paused" and (
                task["status"] != "queued" or self.workflow_status(task_id) != "active"
            ):
                raise ValueError("only active queued workflow Tickets can be paused")
            if event_type == "workflow.resumed" and (
                task["status"] != "queued" or self.workflow_status(task_id) != "paused"
            ):
                raise ValueError("only paused queued workflow Tickets can be resumed")
            if event_type == "workflow.cancelled" and task["status"] != "cancelled":
                raise ValueError("workflow cancellation event requires a cancelled Ticket")
            if event_type in {"workflow.bound", "workflow.stage_changed", "workflow.completed", "workflow.failed"} and expected_worker_id is not None:
                if task["status"] != "running" or task["lease_owner"] != expected_worker_id:
                    raise PermissionError("workflow update rejected by stale or foreign Worker lease")
                expiry = datetime.fromisoformat(task["lease_expires_at"])
                if expiry.tzinfo is None or expiry.astimezone(timezone.utc) <= datetime.now(timezone.utc):
                    raise PermissionError("workflow update rejected because Worker lease has expired")
            if event_type in {"workflow.stage_changed", "workflow.completed", "workflow.failed"}:
                if self.workflow_status(task_id) != "active":
                    raise ValueError("terminal or paused workflow cannot accept further stage events")
                if event_type == "workflow.stage_changed" and not expected_worker_id:
                    raise PermissionError("workflow stage update requires a current Worker lease")
            self._record_event(task_id, event_type, actor, payload)
            row = self._connection.execute(
                "SELECT event_id, task_id, event_type, actor, payload_json, created_at "
                "FROM task_events WHERE task_id=? ORDER BY rowid DESC LIMIT 1", (task_id,)
            ).fetchone()
            self._connection.commit()
            return {"event_id": row["event_id"], "task_id": row["task_id"],
                    "event_type": row["event_type"], "actor": row["actor"],
                    "payload": json.loads(row["payload_json"]), "created_at": row["created_at"]}
        except Exception:
            self._connection.rollback()
            raise

    def record_workflow_events(self, items: list[dict[str, Any]], *, actor: str) -> list[dict[str, Any]]:
        """Atomically bind a complete Commander plan across its existing queued Tickets."""
        if not isinstance(items, list) or not 1 <= len(items) <= 32:
            raise ValueError("workflow binding requires 1-32 Ticket events")
        task_ids = [item.get("task_id") for item in items if isinstance(item, dict)]
        if len(task_ids) != len(items) or len(set(task_ids)) != len(task_ids):
            raise ValueError("workflow binding requires unique Ticket IDs")
        if any(item.get("event_type") != "workflow.bound" for item in items):
            raise ValueError("batch workflow binding accepts only workflow.bound events")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            for item in items:
                task = self.get(item["task_id"])
                if task is None:
                    raise KeyError(item["task_id"])
                if task["status"] != "queued" or self.workflow_revision(item["task_id"]) != 0:
                    raise ValueError("all bound Tickets must be queued and not already workflow-bound")
            results = []
            for item in items:
                self._record_event(item["task_id"], item["event_type"], actor, item.get("payload"))
                row = self._connection.execute(
                    "SELECT event_id, task_id, event_type, actor, payload_json, created_at "
                    "FROM task_events WHERE task_id=? ORDER BY rowid DESC LIMIT 1", (item["task_id"],)
                ).fetchone()
                results.append({"event_id": row["event_id"], "task_id": row["task_id"],
                                "event_type": row["event_type"], "actor": row["actor"],
                                "payload": json.loads(row["payload_json"]), "created_at": row["created_at"]})
            self._connection.commit()
            return results
        except Exception:
            self._connection.rollback()
            raise

    def events(self, task_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        rows = self._connection.execute(
            "SELECT event_id, task_id, event_type, actor, payload_json, created_at, previous_hash, event_hash "
            "FROM task_events WHERE task_id=? ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (task_id, limit),
        ).fetchall()
        return [{"event_id": row["event_id"], "task_id": row["task_id"],
                 "event_type": row["event_type"], "actor": row["actor"],
                 "payload": json.loads(row["payload_json"]), "created_at": row["created_at"],
                 "previous_hash": row["previous_hash"], "event_hash": row["event_hash"]}
                for row in reversed(rows)]

    def queued_work_items(self) -> list[dict[str, Any]]:
        """Return only scheduling metadata for queued work; omit payloads/titles."""
        rows = self._connection.execute(
            "SELECT id, priority, estimated_seconds FROM tasks "
            "WHERE status='queued' ORDER BY priority DESC, created_at, id"
        ).fetchall()
        return [dict(row) for row in rows]
    def get_by_idempotency_key(self, key: str) -> dict[str, Any] | None:
        row = self._connection.execute(
            "SELECT id FROM tasks WHERE idempotency_key = ?", (key,)
        ).fetchone()
        return self.get(row["id"]) if row else None

    def get(self, task_id: str) -> dict[str, Any] | None:
        row = self._connection.execute(
            "SELECT * FROM tasks WHERE id = ?", (task_id,)
        ).fetchone()
        return self._decode(row)
    def list_tasks(self, *, kind: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """List recent durable tickets, optionally filtered by payload kind."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        if kind is not None and (not isinstance(kind, str) or not kind.strip()):
            raise ValueError("kind must be non-empty text")
        if kind is None:
            rows = self._connection.execute(
                "SELECT * FROM tasks ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
            ).fetchall()
        else:
            rows = self._connection.execute(
                "SELECT * FROM tasks WHERE json_extract(payload_json, '$.kind') = ? "
                "ORDER BY created_at DESC, id DESC LIMIT ?", (kind, limit)
            ).fetchall()
        return [task for row in rows if (task := self._decode(row)) is not None]
    def runtime_estimate_seconds(
        self, *, workload_class: str = "general", default_estimate_seconds: int = 900,
        min_samples: int = 3, max_events: int = 4000,
    ) -> dict[str, Any]:
        """Calibrate a conservative class-specific estimate from successful attempts.

        Only lifecycle timestamps and the fixed succeeded status are read. Titles,
        payloads, worker identities and event contents are never returned.
        """
        if not isinstance(workload_class, str) or workload_class not in {"general", "research", "coding", "media", "writing", "operations"}:
            raise ValueError("workload_class must be a supported class")
        for name, value, minimum, maximum in (
            ("default_estimate_seconds", default_estimate_seconds, 1, 86400),
            ("min_samples", min_samples, 1, 100),
            ("max_events", max_events, 2, 20000),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise ValueError(f"{name} is outside its allowed range")
        rows = self._connection.execute(
            """SELECT task_id, event_type, payload_json, created_at FROM (
                SELECT task_events.task_id, task_events.event_type,
                       task_events.payload_json, task_events.created_at,
                       task_events.rowid AS event_rowid
                FROM task_events
                JOIN tasks ON tasks.id = task_events.task_id
                WHERE task_events.event_type IN ('assignment.claimed', 'ticket.status_changed')
                  AND tasks.workload_class = ?
                ORDER BY task_events.created_at DESC, task_events.rowid DESC LIMIT ?
            ) ORDER BY created_at ASC, event_rowid ASC""",
            (workload_class, max_events),
        ).fetchall()
        active_claims: dict[str, datetime] = {}
        durations: list[int] = []
        for row in rows:
            try:
                timestamp = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    timestamp = timestamp.replace(tzinfo=timezone.utc)
                timestamp = timestamp.astimezone(timezone.utc)
                if row["event_type"] == "assignment.claimed":
                    active_claims[row["task_id"]] = timestamp
                    continue
                payload = json.loads(row["payload_json"])
                if not isinstance(payload, dict) or payload.get("status") != "succeeded":
                    continue
                started = active_claims.pop(row["task_id"], None)
                if started is None:
                    continue
                duration = (timestamp - started).total_seconds()
                if 1 <= duration <= 86400:
                    durations.append(int(round(duration)))
            except (TypeError, ValueError, AttributeError):
                continue
        sample_count = len(durations)
        if sample_count < min_samples:
            return {
                "estimated_seconds": default_estimate_seconds,
                "median_seconds": None, "sample_count": sample_count,
                "source": "configured_default", "minimum_samples": min_samples,
                "workload_class": workload_class,
            }
        median_seconds = int(round(statistics.median(durations)))
        return {
            "estimated_seconds": median_seconds,
            "median_seconds": median_seconds, "sample_count": sample_count,
            "source": "historical_median", "minimum_samples": min_samples,
            "workload_class": workload_class,
        }

    def aggregate_attempt_metrics(self, *, since: str) -> dict[str, int]:
        """Return recent task/retry aggregates without reading titles or payloads."""
        if not isinstance(since, str) or not since.strip():
            raise ValueError("since must be a non-empty ISO-8601 timestamp")
        try:
            cutoff = datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("since must be a valid ISO-8601 timestamp") from exc
        if cutoff.tzinfo is None or cutoff.utcoffset() is None:
            raise ValueError("since must include a timezone")
        stamp = cutoff.astimezone(timezone.utc).isoformat()
        row = self._connection.execute(
            "SELECT COUNT(*) AS tasks_seen, "
            "COALESCE(SUM(CASE WHEN status='failed' THEN 1 ELSE 0 END), 0) AS failed_tasks, "
            "COALESCE(SUM(CASE WHEN attempts > 1 THEN 1 ELSE 0 END), 0) AS retried_tasks, "
            "COALESCE(SUM(CASE WHEN attempts > 1 THEN attempts - 1 ELSE 0 END), 0) AS retry_attempts "
            "FROM tasks WHERE updated_at >= ?",
            (stamp,),
        ).fetchone()
        return {key: int(row[key]) for key in ("tasks_seen", "failed_tasks", "retried_tasks", "retry_attempts")}

    def aggregate_failure_metrics(
        self, *, since: str, max_events: int = 20000
    ) -> dict[str, Any]:
        """Aggregate sanitized failure classifications without exposing task content."""
        if not isinstance(since, str) or not since.strip():
            raise ValueError("since must be a non-empty ISO-8601 timestamp")
        try:
            cutoff = datetime.fromisoformat(since.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("since must be a valid ISO-8601 timestamp") from exc
        if cutoff.tzinfo is None or cutoff.utcoffset() is None:
            raise ValueError("since must include a timezone")
        if isinstance(max_events, bool) or not isinstance(max_events, int) or not 1 <= max_events <= 20000:
            raise ValueError("max_events must be an integer between 1 and 20000")
        rows = self._connection.execute(
            "SELECT payload_json FROM task_events WHERE event_type='failure.classified' "
            "AND created_at >= ? ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (cutoff.astimezone(timezone.utc).isoformat(), max_events),
        ).fetchall()
        by_code: dict[str, int] = {}
        by_code_detail: dict[str, dict[str, Any]] = {}
        by_category: dict[str, int] = {}
        retryable = non_retryable = 0
        for row in rows:
            try:
                payload = json.loads(row["payload_json"])
            except (TypeError, ValueError):
                continue
            if not isinstance(payload, dict):
                continue
            code = payload.get("error_code")
            category = payload.get("failure_category")
            can_retry = payload.get("retryable")
            if not isinstance(code, str) or not isinstance(category, str) or not isinstance(can_retry, bool):
                continue
            by_code[code] = by_code.get(code, 0) + 1
            by_category[category] = by_category.get(category, 0) + 1
            detail = by_code_detail.setdefault(code, {
                "category": category, "occurrences": 0, "retryable": 0, "non_retryable": 0,
            })
            if detail["category"] != category:
                detail["category"] = "mixed"
            detail["occurrences"] += 1
            if can_retry:
                retryable += 1
                detail["retryable"] += 1
            else:
                non_retryable += 1
                detail["non_retryable"] += 1
        return {
            "total_failures": sum(by_code.values()),
            "by_code": dict(sorted(by_code.items())),
            "by_code_detail": {key: by_code_detail[key] for key in sorted(by_code_detail)},
            "by_category": dict(sorted(by_category.items())),
            "retryable": retryable,
            "non_retryable": non_retryable,
            "sample_limit": max_events,
        }

    def snapshot(self, *, limit: int = 20) -> dict[str, Any]:
        """Return a payload-free operational view of queue health and active work."""
        if limit < 1 or limit > 200:
            raise ValueError("limit must be between 1 and 200")
        rows = self._connection.execute(
            "SELECT status, COUNT(*) AS count FROM tasks GROUP BY status"
        ).fetchall()
        counts = {
            status: 0 for status in (
                "queued", "running", "waiting_approval", "succeeded", "failed", "cancelled"
            )
        }
        counts.update({row["status"]: row["count"] for row in rows})
        active = self._connection.execute(
            "SELECT id, title, status, updated_at, lease_owner, lease_expires_at, attempts, depends_on_json "
            "FROM tasks WHERE status IN ('queued', 'running', 'waiting_approval') "
            "ORDER BY created_at, id LIMIT ?",
            (limit,),
        ).fetchall()
        active_items = []
        for row in active:
            item = dict(row)
            item["depends_on"] = json.loads(item.pop("depends_on_json"))
            active_items.append(item)
        return {
            "counts": counts,
            "active": active_items,
            "active_truncated": counts["queued"] + counts["running"] + counts["waiting_approval"] > len(active),
        }

    def _recover_expired_locked(self, timestamp: str, max_attempts: int) -> int:
        rows = self._connection.execute(
            "SELECT id, payload_json, attempts, recovery_policy, lease_owner "
            "FROM tasks WHERE status = 'running' AND lease_expires_at IS NOT NULL "
            "AND lease_expires_at <= ?",
            (timestamp,),
        ).fetchall()
        recovered = 0
        for row in rows:
            payload_json = row["payload_json"]
            if row["attempts"] >= max_attempts:
                status = "failed"
            elif row["recovery_policy"] == "manual":
                payload = json.loads(payload_json)
                payload.pop("_approved", None)
                payload.pop("_approval", None)
                payload["_recovery"] = {
                    "reason": "worker_lease_expired",
                    "previous_worker": row["lease_owner"],
                    "detected_at": timestamp,
                    "requires_review": True,
                }
                payload_json = json.dumps(payload, ensure_ascii=False)
                status = "waiting_approval"
            else:
                status = "queued"
            cursor = self._connection.execute(
                "UPDATE tasks SET status = ?, payload_json = ?, lease_owner = NULL, "
                "lease_expires_at = NULL, heartbeat_at = NULL, updated_at = ? "
                "WHERE id = ? AND status = 'running'",
                (status, payload_json, timestamp, row["id"]),
            )
            recovered += cursor.rowcount
            if cursor.rowcount and status == "failed":
                self._record_event(row["id"], "ticket.status_changed", "queue-recovery", {"status": "failed"})
                self._record_event(row["id"], "failure.classified", "queue-recovery", {
                    "error_code": "worker.attempt_limit", "failure_category": "worker",
                    "retryable": False,
                    "recovery_guidance": "Inspect the expired Worker attempts and lease history before manually re-queuing this Ticket.",
                })
        return recovered

    def recover_expired(
        self, *, now: str | None = None, max_attempts: int = 3
    ) -> int:
        """Recover expired leases; non-idempotent work is paused for human review."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least one")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            timestamp = now or self._now_datetime().isoformat()
            recovered = self._recover_expired_locked(timestamp, max_attempts)
            self._connection.commit()
            return recovered
        except Exception:
            self._connection.rollback()
            raise
    def claim_next(
        self, *, worker_id: str = "legacy-worker", lease_seconds: int = 60,
        max_attempts: int = 3, task_id: str | None = None,
    ) -> dict[str, Any] | None:
        if task_id is not None and (not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 128):
            raise ValueError("task_id must be non-empty text of at most 128 characters")
        if not worker_id.strip():
            raise ValueError("worker_id must not be empty")
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be greater than zero")
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least one")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            now = self._now_datetime()
            timestamp = now.isoformat()
            expires = (now + timedelta(seconds=lease_seconds)).isoformat()
            self._recover_expired_locked(timestamp, max_attempts)
            query = "SELECT id, payload_json, depends_on_json FROM tasks WHERE status = 'queued'"
            parameters: tuple[Any, ...] = ()
            if task_id is not None:
                query += " AND id = ?"
                parameters = (task_id,)
            query += " ORDER BY priority DESC, created_at, id"
            rows = self._connection.execute(query, parameters).fetchall()
            task_id = None
            for candidate in rows:
                if self.workflow_status(candidate["id"]) in {"paused", "cancelled"}:
                    continue
                dependencies = json.loads(candidate["depends_on_json"])
                if dependencies:
                    placeholders = ",".join("?" for _ in dependencies)
                    dependency_rows = self._connection.execute(
                        f"SELECT id, status FROM tasks WHERE id IN ({placeholders})",
                        dependencies,
                    ).fetchall()
                    dependency_status = {row["id"]: row["status"] for row in dependency_rows}
                    failed_dependencies = sorted(
                        dependency_id for dependency_id, status in dependency_status.items()
                        if status in {"failed", "cancelled"}
                    )
                    if failed_dependencies:
                        payload = json.loads(candidate["payload_json"])
                        payload["_dependency_failure"] = {"dependencies": failed_dependencies}
                        self._connection.execute(
                            "UPDATE tasks SET status='failed', payload_json=?, updated_at=? "
                            "WHERE id=? AND status='queued'",
                            (json.dumps(payload, ensure_ascii=False), timestamp, candidate["id"]),
                        )
                        self._record_event(candidate["id"], "ticket.status_changed", worker_id, {"status": "failed"})
                        self._record_event(candidate["id"], "failure.classified", worker_id, {
                            "error_code": "dependency.failed", "failure_category": "dependency",
                            "retryable": False,
                            "recovery_guidance": "Resolve or replace the failed upstream Ticket before re-queuing this dependent task.",
                        })
                        continue
                    if any(status != "succeeded" for status in dependency_status.values()):
                        continue
                task_id = candidate["id"]
                break
            if task_id is None:
                self._connection.commit()
                return None
            self._connection.execute(
                "UPDATE tasks SET status = 'running', updated_at = ?, lease_owner = ?, "
                "lease_expires_at = ?, heartbeat_at = ?, attempts = attempts + 1 "
                "WHERE id = ? AND status = 'queued'",
                (timestamp, worker_id, expires, timestamp, task_id),
            )
            attempts = int(self._connection.execute(
                "SELECT attempts FROM tasks WHERE id=?", (task_id,)
            ).fetchone()[0])
            lease_id = f"{task_id}:{attempts}"
            self._record_event(task_id, "assignment.claimed", worker_id, {
                "attempt": attempts,
                "lease_epoch": attempts,
                "lease_id": lease_id,
                "heartbeat_at": timestamp,
                "lease_expires_at": expires,
            })
            self._connection.commit()
            return self.get(task_id)
        except Exception:
            self._connection.rollback()
            raise

    def heartbeat(
        self, task_id: str, *, worker_id: str, lease_seconds: int = 60
    ) -> dict[str, Any] | None:
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or lease_seconds <= 0:
            raise ValueError("lease_seconds must be a positive integer")
        if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 120:
            raise ValueError("worker_id must be non-empty text of at most 120 characters")
        self._connection.execute("SAVEPOINT task_queue_heartbeat")
        try:
            # Acquire SQLite's writer lock before sampling the lease clock. A
            # busy_timeout wait must not let a stale pre-lock timestamp renew
            # a lease that expired while this heartbeat was waiting.
            self._connection.execute(
                "UPDATE tasks SET updated_at = updated_at WHERE id = ?",
                (task_id,),
            )
            now = self._now_datetime()
            timestamp = now.isoformat()
            expires = (now + timedelta(seconds=lease_seconds)).isoformat()
            cursor = self._connection.execute(
                "UPDATE tasks SET heartbeat_at = ?, lease_expires_at = ?, updated_at = ? "
                "WHERE id = ? AND status = 'running' AND lease_owner = ? "
                "AND lease_expires_at IS NOT NULL AND lease_expires_at > ?",
                (timestamp, expires, timestamp, task_id, worker_id.strip(), timestamp),
            )
            if cursor.rowcount != 1:
                self._connection.execute("RELEASE SAVEPOINT task_queue_heartbeat")
                return None
            attempts = int(self._connection.execute("SELECT attempts FROM tasks WHERE id = ?", (task_id,)).fetchone()[0])
            lease_id = f"{task_id}:{attempts}"
            self._record_event(task_id, "assignment.lease_heartbeat", worker_id.strip(), {
                "attempt": attempts,
                "lease_epoch": attempts,
                "lease_id": lease_id,
                "heartbeat_at": timestamp,
                "lease_expires_at": expires,
            })
            self._connection.execute("RELEASE SAVEPOINT task_queue_heartbeat")
            return self.get(task_id)
        except Exception:
            self._connection.execute("ROLLBACK TO SAVEPOINT task_queue_heartbeat")
            self._connection.execute("RELEASE SAVEPOINT task_queue_heartbeat")
            raise

    def finish(
        self, task_id: str, *, status: str, result: Any = None,
        worker_id: str | None = None,
    ) -> dict[str, Any] | None:
        if status not in {"succeeded", "failed", "cancelled", "waiting_approval"}:
            raise ValueError("invalid terminal or paused task status")
        now = self._now()
        owner_clause = " AND lease_owner = ?" if worker_id is not None else ""
        parameters: tuple[Any, ...] = (status, now, task_id)
        if worker_id is not None:
            parameters += (worker_id,)
        cursor = self._connection.execute(
            "UPDATE tasks SET status = ?, updated_at = ?, lease_owner = NULL, "
            "lease_expires_at = NULL, heartbeat_at = NULL "
            "WHERE id = ? AND status = 'running'" + owner_clause,
            parameters,
        )
        if cursor.rowcount != 1:
            self._connection.rollback()
            return None
        self._record_event(task_id, "ticket.status_changed", worker_id or "worker", {"status": status})
        if status == "failed" and isinstance(result, dict):
            error_code = result.get("error_code")
            failure_category = result.get("failure_category")
            retryable = result.get("retryable")
            recovery_guidance = result.get("recovery_guidance")
            exception_type = result.get("exception_type")
            allowed_categories = {
                "authorization", "configuration", "dependency", "execution", "input",
                "provider", "review", "storage", "system", "handler", "worker",
            }
            if (
                isinstance(error_code, str) and len(error_code) <= 80
                and re.fullmatch(r"[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*", error_code)
                and isinstance(failure_category, str) and failure_category in allowed_categories
                and isinstance(retryable, bool)
                and isinstance(recovery_guidance, str) and recovery_guidance.strip()
                and len(recovery_guidance) <= 240
            ):
                failure_payload = {
                    "error_code": error_code, "failure_category": failure_category,
                    "retryable": retryable, "recovery_guidance": recovery_guidance.strip(),
                }
                if (
                    isinstance(exception_type, str) and len(exception_type) <= 80
                    and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", exception_type)
                ):
                    failure_payload["exception_type"] = exception_type
                self._record_event(
                    task_id, "failure.classified", worker_id or "worker", failure_payload,
                )
        if result is not None:
            self._record_event(task_id, "report.submitted", worker_id or "worker", {"has_result": True})
            row = self._connection.execute(
                "SELECT payload_json FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            payload = json.loads(row["payload_json"])
            payload["_result"] = result
            self._connection.execute(
                "UPDATE tasks SET payload_json = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), task_id),
            )
        self._connection.commit()
        return self.get(task_id)

    def cancel(
        self, task_id: str, *, cancelled_by: str, reason: str = "",
        workflow_expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Cancel work that has not started; running handlers require cooperative stop."""
        if not isinstance(cancelled_by, str) or not cancelled_by.strip() or len(cancelled_by) > 120:
            raise ValueError("cancelled_by must be non-empty text of at most 120 characters")
        if not isinstance(reason, str) or len(reason) > 500:
            raise ValueError("reason must be text of at most 500 characters")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT status, payload_json FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None or row["status"] not in {"queued", "waiting_approval"}:
                raise ValueError("only queued or waiting_approval tasks can be cancelled")
            if workflow_expected_revision is not None:
                if (isinstance(workflow_expected_revision, bool)
                        or not isinstance(workflow_expected_revision, int)
                        or workflow_expected_revision < 0):
                    raise ValueError("workflow_expected_revision must be a non-negative integer")
                actual_revision = self.workflow_revision(task_id)
                if actual_revision != workflow_expected_revision:
                    raise RuntimeError(
                        f"workflow revision conflict: expected {workflow_expected_revision}, found {actual_revision}"
                    )
            now = self._now()
            payload = json.loads(row["payload_json"])
            payload["_cancellation"] = {
                "cancelled_by": cancelled_by.strip(),
                "cancelled_at": now,
                "reason": reason.strip(),
            }
            cursor = self._connection.execute(
                "UPDATE tasks SET status = 'cancelled', payload_json = ?, updated_at = ?, "
                "lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL "
                "WHERE id = ? AND status IN ('queued', 'waiting_approval')",
                (json.dumps(payload, ensure_ascii=False), now, task_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("task is no longer cancellable")
            self._record_event(task_id, "ticket.cancelled", cancelled_by.strip(), {"reason": reason.strip()})
            if workflow_expected_revision is not None:
                self._record_event(
                    task_id, "workflow.cancelled", cancelled_by.strip(),
                    {"stop_reason": reason.strip() or "operator_cancel", "next_action": None},
                )
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        task = self.get(task_id)
        assert task is not None
        return task

    def approve(
        self, task_id: str, *, approved_by: str, payload_hash: str | None = None,
    ) -> dict[str, Any]:
        """Approve a paused task and optionally bind the human decision to an artifact SHA-256."""
        if not isinstance(approved_by, str) or not approved_by.strip():
            raise ValueError("approved_by must not be empty")
        if payload_hash is not None and (
            not isinstance(payload_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", payload_hash)
        ):
            raise ValueError("payload_hash must be a SHA-256 hex digest")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT payload_json FROM tasks WHERE id = ? AND status = 'waiting_approval'",
                (task_id,),
            ).fetchone()
            if row is None:
                raise ValueError("task is not waiting for approval")
            payload = json.loads(row["payload_json"])
            pending_review = payload.get("_signed_review")
            if isinstance(pending_review, dict) and pending_review.get("status") == "pending":
                raise PermissionError(
                    "ticket is waiting for a signed independent Reviewer attestation; submit it with "
                    "muse-signed-review instead of re-approving (re-approval would re-run the handler)"
                )
            if payload.get("kind") == "contextual_inquiry_review":
                if (
                    payload.get("case_context_attached") is not True
                    or payload.get("requires_context_reentry") is not False
                    or payload.get("context_status") != "validated_attached"
                ):
                    raise PermissionError(
                        "contextual inquiry review cannot be approved until its case context is attached and validated"
                    )
                attachment_event = self._connection.execute(
                    "SELECT actor, payload_json FROM task_events "
                    "WHERE task_id = ? AND event_type = 'contextual_inquiry.context_attached' "
                    "ORDER BY rowid DESC LIMIT 1",
                    (task_id,),
                ).fetchone()
                if attachment_event is None:
                    raise PermissionError(
                        "contextual inquiry review requires a trusted case-context attachment audit record"
                    )
                try:
                    attachment_payload = json.loads(attachment_event["payload_json"])
                except (TypeError, ValueError):
                    attachment_payload = None
                if (
                    attachment_event["actor"] != "contextual-inquiry-review-handler"
                    or attachment_payload != {"attachment_state": "validated"}
                ):
                    raise PermissionError(
                        "contextual inquiry review requires a valid trusted case-context attachment audit record"
                    )
            approved_at = self._now()
            payload["_approved"] = True
            payload["_approval"] = {"approved_by": approved_by.strip(), "approved_at": approved_at}
            cursor = self._connection.execute(
                "UPDATE tasks SET payload_json = ?, status = 'queued', updated_at = ? "
                "WHERE id = ? AND status = 'waiting_approval'",
                (json.dumps(payload, ensure_ascii=False), approved_at, task_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("task is not waiting for approval")
            decision_payload = {"decision": "approved"}
            if payload_hash is not None:
                decision_payload["payload_hash"] = payload_hash
            self._record_human_decision_event(
                task_id, approved_by.strip(), decision_payload, created_at=approved_at,
            )
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        task = self.get(task_id)
        assert task is not None
        return task

    # ------------------------------------------------------------------
    # Cryptographic independent review (Ed25519) - Omega B392
    # ------------------------------------------------------------------
    def finish_pending_signed_review(
        self, task_id: str, *, worker_id: str, result: Any, binding: dict[str, str],
    ) -> dict[str, Any] | None:
        """Park a handler result for a signed Reviewer attestation: running -> waiting_approval.

        Lease-fenced: only the current, unexpired lease owner can park the result. The
        binding must name this ticket and the exact canonical SHA-256 of ``result``.
        Returns ``None`` when the lease was lost (the result is discarded).
        """
        from muse.reviewer_attestation import build_review_binding, canonical_json, sha256_hex

        if not isinstance(worker_id, str) or not worker_id.strip() or len(worker_id) > 120:
            raise ValueError("worker_id must be non-empty text of at most 120 characters")
        if not isinstance(binding, dict):
            raise ValueError("binding must be a review binding mapping")
        normalized = build_review_binding(**binding)
        if normalized["ticket_id"] != task_id:
            raise ValueError("review binding ticket_id must equal the task id")
        if sha256_hex(canonical_json(result)) != normalized["artifact_sha256"]:
            raise ValueError("review binding artifact_sha256 does not match the handler result")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            now = self._now()
            row = self._connection.execute(
                "SELECT payload_json FROM tasks WHERE id = ? AND status = 'running' AND lease_owner = ? "
                "AND lease_expires_at IS NOT NULL AND lease_expires_at > ?",
                (task_id, worker_id.strip(), now),
            ).fetchone()
            if row is None:
                self._connection.rollback()
                return None
            payload = json.loads(row["payload_json"])
            payload["_result"] = result
            payload["_signed_review"] = {
                "status": "pending", "binding": normalized,
                "requested_at": now, "requested_by": worker_id.strip(),
            }
            cursor = self._connection.execute(
                "UPDATE tasks SET status = 'waiting_approval', payload_json = ?, updated_at = ?, "
                "lease_owner = NULL, lease_expires_at = NULL, heartbeat_at = NULL "
                "WHERE id = ? AND status = 'running' AND lease_owner = ?",
                (json.dumps(payload, ensure_ascii=False), now, task_id, worker_id.strip()),
            )
            if cursor.rowcount != 1:
                self._connection.rollback()
                return None
            self._record_event(task_id, "ticket.status_changed", worker_id.strip(), {"status": "waiting_approval"})
            self._record_event(task_id, "report.submitted", worker_id.strip(), {"has_result": True})
            self._record_event(task_id, "review.signature_requested", worker_id.strip(), {
                "artifact_sha256": normalized["artifact_sha256"],
                "test_evidence_sha256": normalized["test_evidence_sha256"],
                "proposer_id": normalized["proposer_id"],
            })
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        return self.get(task_id)

    def pending_signed_reviews(self, *, limit: int = 100) -> list[dict[str, Any]]:
        """Tickets parked for a signed Reviewer attestation, oldest first."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer from 1 to 1000")
        rows = self._connection.execute(
            "SELECT * FROM tasks WHERE status = 'waiting_approval' AND instr(payload_json, '\"_signed_review\"') > 0 "
            "ORDER BY updated_at, id"
        ).fetchall()
        pending = []
        for row in rows:
            task = self._decode(row)
            review = task["payload"].get("_signed_review") if task else None
            if isinstance(review, dict) and review.get("status") == "pending":
                pending.append(task)
            if len(pending) >= limit:
                break
        return pending

    def complete_signed_review(
        self, task_id: str, *, attestation: Any, verifier: Any, actor: str,
    ) -> dict[str, Any]:
        """Resolve a parked ticket with a verified Ed25519 Reviewer attestation.

        ``approve`` -> ``succeeded``; ``reject`` -> ``failed`` (``review.rejected``).
        Any verification failure raises ``ReviewAttestationError`` and leaves the ticket
        untouched in ``waiting_approval``. The one-time nonce is consumed only after every
        check passed; if the ticket update then fails the attestation is burned (fail-closed).
        """
        from muse.reviewer_attestation import ReviewAttestationVerifier

        if not isinstance(verifier, ReviewAttestationVerifier):
            raise PermissionError("signed review completion requires a ReviewAttestationVerifier")
        if Path(verifier.path).resolve() == self.database.resolve():
            raise ValueError("Reviewer receipts must live in a database separate from the task queue")
        if not isinstance(actor, str) or not actor.strip() or len(actor) > 120:
            raise ValueError("actor must be non-empty text of at most 120 characters")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT payload_json FROM tasks WHERE id = ? AND status = 'waiting_approval'", (task_id,)
            ).fetchone()
            if row is None:
                raise ValueError("task is not waiting for a signed review")
            payload = json.loads(row["payload_json"])
            review = payload.get("_signed_review")
            if (not isinstance(review, dict) or review.get("status") != "pending"
                    or not isinstance(review.get("binding"), dict)):
                raise ValueError("task has no pending signed review")
            binding = dict(review["binding"])
            verifier.check(attestation, binding)
            facts = verifier.verify_and_consume(attestation, binding, require_approval=False)
            now = self._now()
            approved = facts["verdict"] == "approve"
            review.update({
                "status": "attested" if approved else "rejected",
                "verdict": facts["verdict"], "key_id": facts["key_id"], "reviewer_id": facts["reviewer_id"],
                "key_purpose": facts["key_purpose"], "attestation_sha256": facts["attestation_sha256"],
                "verified_at": now, "submitted_by": actor.strip(),
            })
            payload["_signed_review"] = review
            new_status = "succeeded" if approved else "failed"
            cursor = self._connection.execute(
                "UPDATE tasks SET status = ?, payload_json = ?, updated_at = ? "
                "WHERE id = ? AND status = 'waiting_approval'",
                (new_status, json.dumps(payload, ensure_ascii=False), now, task_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("task is no longer waiting for a signed review")
            self._record_event(task_id, "review.attested" if approved else "review.rejected", facts["reviewer_id"][:120], {
                "key_id": facts["key_id"], "verdict": facts["verdict"],
                "key_purpose": facts["key_purpose"], "attestation_sha256": facts["attestation_sha256"],
            })
            self._record_event(task_id, "ticket.status_changed", actor.strip(), {"status": new_status})
            if not approved:
                self._record_event(task_id, "failure.classified", actor.strip(), {
                    "error_code": "review.rejected", "failure_category": "review", "retryable": False,
                    "recovery_guidance": "Address the signed Reviewer verdict and submit a new candidate for review.",
                })
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        task = self.get(task_id)
        assert task is not None
        return task

    def pause_task(self, task_id: str, *, actor: str, reason: str = "") -> dict[str, Any]:
        """Pause a queued task by parking it in waiting_approval with an explicit paused marker."""
        if not isinstance(actor, str) or not actor.strip().startswith(("user:", "human:")):
            raise PermissionError("pause_task requires a named human identity (user: or human:)")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT status, payload_json FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"task not found: {task_id}")
            if row["status"] != "queued":
                raise ValueError(f"only queued tasks can be paused (current status: {row['status']})")
            payload = json.loads(row["payload_json"])
            now = self._now()
            lc = dict(payload.get("_lifecycle") or {})
            lc.update({"paused": True, "paused_by": actor.strip(), "paused_at": now, "pause_reason": reason[:300]})
            payload["_lifecycle"] = lc
            self._connection.execute(
                "UPDATE tasks SET status = 'waiting_approval', payload_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), now, task_id),
            )
            self._record_event(task_id, "task.paused", actor.strip(), {"reason": reason[:300]})
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        task = self.get(task_id)
        assert task is not None
        return task

    def resume_task(self, task_id: str, *, actor: str, reason: str = "") -> dict[str, Any]:
        """Resume a previously paused task back to queued (cannot bypass normal approval gates)."""
        if not isinstance(actor, str) or not actor.strip().startswith(("user:", "human:")):
            raise PermissionError("resume_task requires a named human identity (user: or human:)")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT status, payload_json FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"task not found: {task_id}")
            payload = json.loads(row["payload_json"])
            lc = dict(payload.get("_lifecycle") or {})
            if row["status"] != "waiting_approval" or not lc.get("paused"):
                raise PermissionError("only explicitly paused tasks can be resumed via resume_task; unapproved tasks require approve()")
            now = self._now()
            lc.update({"paused": False, "resumed_by": actor.strip(), "resumed_at": now, "resume_reason": reason[:300]})
            payload["_lifecycle"] = lc
            self._connection.execute(
                "UPDATE tasks SET status = 'queued', payload_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), now, task_id),
            )
            self._record_event(task_id, "task.resumed", actor.strip(), {"reason": reason[:300]})
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        task = self.get(task_id)
        assert task is not None
        return task

    def retry_task(self, task_id: str, *, actor: str, reason: str = "") -> dict[str, Any]:
        """Re-queue a failed or cancelled task with full audit trail."""
        if not isinstance(actor, str) or not actor.strip().startswith(("user:", "human:")):
            raise PermissionError("retry_task requires a named human identity (user: or human:)")
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            row = self._connection.execute(
                "SELECT status, payload_json FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                raise ValueError(f"task not found: {task_id}")
            if row["status"] not in {"failed", "cancelled"}:
                raise ValueError(f"only failed or cancelled tasks can be retried (current status: {row['status']})")
            payload = json.loads(row["payload_json"])
            now = self._now()
            lc = dict(payload.get("_lifecycle") or {})
            lc["retry_count"] = int(lc.get("retry_count", 0)) + 1
            lc["last_retried_by"] = actor.strip()
            lc["last_retried_at"] = now
            lc["retry_reason"] = reason[:300]
            payload["_lifecycle"] = lc
            self._connection.execute(
                "UPDATE tasks SET status = 'queued', lease_owner = NULL, lease_expires_at = NULL, "
                "payload_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(payload, ensure_ascii=False), now, task_id),
            )
            self._record_event(task_id, "task.retried", actor.strip(), {"reason": reason[:300], "retry_count": lc["retry_count"]})
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise
        task = self.get(task_id)
        assert task is not None
        return task
