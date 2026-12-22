"""Session and password authentication store extracted from muse.web_portal."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from muse.turso_sql import connect_sql

SESSION_TTL_SECONDS = 8 * 60 * 60


class PortalError(ValueError):
    pass


class PortalSessionStore:
    def __init__(self, database: str | Path, password: str) -> None:
        if not isinstance(password, str):
            raise PortalError("MUSE_WEB_PASSWORD must contain 32-1024 UTF-8 bytes")
        try:
            password_bytes = password.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise PortalError("MUSE_WEB_PASSWORD must contain valid UTF-8 text") from exc
        if not 32 <= len(password_bytes) <= 1024:
            raise PortalError("MUSE_WEB_PASSWORD must contain 32-1024 UTF-8 bytes")
        database_path = Path(database)
        if database_path.is_symlink() or (database_path.exists() and not database_path.is_file()):
            raise PortalError("web session database must be a regular non-symlink file")
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = connect_sql(database_path, timeout=5.0, check_same_thread=False, wal=True)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA busy_timeout=5000")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self._lock = threading.Lock()
        try:
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS web_sessions (
                    session_sha256 TEXT PRIMARY KEY,
                    csrf_sha256 TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL
                )
            """)
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS web_login_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_address TEXT NOT NULL,
                    outcome TEXT NOT NULL CHECK(outcome IN ('login_failure','login_success','login_rate_limited','logout')),
                    attempted_at REAL NOT NULL
                )
            """)
            self.connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_web_login_events_address_time "
                "ON web_login_events(client_address, attempted_at DESC)"
            )
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS web_admin_credentials (
                    credential_id INTEGER PRIMARY KEY CHECK(credential_id=1),
                    algorithm TEXT NOT NULL CHECK(algorithm='scrypt'),
                    salt BLOB NOT NULL CHECK(length(salt)=16),
                    password_hash BLOB NOT NULL CHECK(length(password_hash)=32),
                    updated_at REAL NOT NULL
                )
            """)
            self.connection.commit()
            self.connection.execute("BEGIN IMMEDIATE")
            credential = self.connection.execute(
                "SELECT algorithm,salt,password_hash FROM web_admin_credentials WHERE credential_id=1"
            ).fetchone()
            if credential is None:
                self._salt = secrets.token_bytes(16)
                self._password_digest = hashlib.scrypt(
                    password_bytes, salt=self._salt, n=2**14, r=8, p=1, dklen=32,
                )
                self.connection.execute(
                    "INSERT INTO web_admin_credentials(credential_id,algorithm,salt,password_hash,updated_at) "
                    "VALUES(1,'scrypt',?,?,?)",
                    (self._salt, self._password_digest, time.time()),
                )
            else:
                self._salt = bytes(credential["salt"])
                self._password_digest = bytes(credential["password_hash"])
                if credential["algorithm"] != "scrypt" or len(self._salt) != 16 or len(self._password_digest) != 32:
                    raise PortalError("stored administrator credential record is invalid")
                candidate = hashlib.scrypt(
                    password_bytes, salt=self._salt, n=2**14, r=8, p=1, dklen=32,
                )
                if not hmac.compare_digest(candidate, self._password_digest):
                    raise PortalError("MUSE_WEB_PASSWORD does not match stored administrator credential")
            self.connection.execute("DELETE FROM web_sessions")
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            self.connection.close()
            raise

    def login_allowed(self, address: str, *, now: float | None = None) -> bool:
        if not isinstance(address, str) or not address or len(address) > 128:
            return False
        current = time.time() if now is None else float(now)
        window_start = current - 900
        with self._lock:
            row = self.connection.execute(
                "SELECT COUNT(*) AS failures FROM web_login_events "
                "WHERE client_address=? AND outcome='login_failure' AND attempted_at>? "
                "AND attempted_at>COALESCE((SELECT MAX(attempted_at) FROM web_login_events "
                "WHERE client_address=? AND outcome='login_success'), ?)",
                (address, window_start, address, window_start),
            ).fetchone()
        return bool(row and int(row["failures"]) < 5)

    def record_login_event(self, address: str, outcome: str, *, now: float | None = None) -> None:
        if not isinstance(address, str) or not address or len(address) > 128:
            address = "unknown"
        if outcome not in {"login_failure", "login_success", "login_rate_limited", "logout"}:
            raise PortalError("unsupported portal login audit event")
        current = time.time() if now is None else float(now)
        with self._lock:
            self.connection.execute(
                "DELETE FROM web_login_events WHERE attempted_at<?", (current - 7 * 86400,)
            )
            self.connection.execute(
                "INSERT INTO web_login_events(client_address,outcome,attempted_at) VALUES(?,?,?)",
                (address, outcome, current),
            )
            self.connection.execute(
                "DELETE FROM web_login_events WHERE id NOT IN "
                "(SELECT id FROM web_login_events ORDER BY attempted_at DESC,id DESC LIMIT 10000)"
            )
            self.connection.commit()

    def authenticate(self, address: str, supplied: Any, *, now: float | None = None) -> str:
        """Atomically rate-limit, verify credentials, and persist the login outcome.

        The lock spans the failure-count read, password verification, and audit write so
        concurrent request threads cannot all pass the same pre-check.
        """
        if not isinstance(address, str) or not address or len(address) > 128:
            address = "unknown"
        current = time.time() if now is None else float(now)
        window_start = current - 900
        with self._lock:
            row = self.connection.execute(
                "SELECT COUNT(*) AS failures FROM web_login_events "
                "WHERE client_address=? AND outcome='login_failure' AND attempted_at>? "
                "AND attempted_at>COALESCE((SELECT MAX(attempted_at) FROM web_login_events "
                "WHERE client_address=? AND outcome='login_success'), ?)",
                (address, window_start, address, window_start),
            ).fetchone()
            if not row or int(row["failures"]) >= 5:
                outcome, result = "login_rate_limited", "rate_limited"
            else:
                matched = False
                if isinstance(supplied, str):
                    try:
                        encoded = supplied.encode("utf-8")
                    except UnicodeEncodeError:
                        encoded = b""
                    if len(encoded) <= 1024:
                        credential = self.connection.execute(
                            "SELECT algorithm,salt,password_hash FROM web_admin_credentials WHERE credential_id=1"
                        ).fetchone()
                        if credential and credential["algorithm"] == "scrypt":
                            salt = bytes(credential["salt"])
                            expected = bytes(credential["password_hash"])
                            if len(salt) == 16 and len(expected) == 32:
                                candidate = hashlib.scrypt(encoded, salt=salt, n=2**14, r=8, p=1, dklen=32)
                                matched = hmac.compare_digest(candidate, expected)
                                if matched:
                                    self._salt, self._password_digest = salt, expected
                outcome = "login_success" if matched else "login_failure"
                result = "authenticated" if matched else "invalid"
            self.connection.execute(
                "DELETE FROM web_login_events WHERE attempted_at<?", (current - 7 * 86400,)
            )
            self.connection.execute(
                "INSERT INTO web_login_events(client_address,outcome,attempted_at) VALUES(?,?,?)",
                (address, outcome, current),
            )
            self.connection.execute(
                "DELETE FROM web_login_events WHERE id NOT IN "
                "(SELECT id FROM web_login_events ORDER BY attempted_at DESC,id DESC LIMIT 10000)"
            )
            self.connection.commit()
            return result

    def verify_password(self, supplied: str) -> bool:
        if not isinstance(supplied, str):
            return False
        try:
            encoded = supplied.encode("utf-8")
        except UnicodeEncodeError:
            return False
        if len(encoded) > 1024:
            return False
        with self._lock:
            credential = self.connection.execute(
                "SELECT algorithm,salt,password_hash FROM web_admin_credentials WHERE credential_id=1"
            ).fetchone()
            if credential is None or credential["algorithm"] != "scrypt":
                return False
            salt = bytes(credential["salt"])
            expected = bytes(credential["password_hash"])
            if len(salt) != 16 or len(expected) != 32:
                return False
            candidate = hashlib.scrypt(encoded, salt=salt, n=2**14, r=8, p=1, dklen=32)
            matched = hmac.compare_digest(candidate, expected)
            if matched:
                self._salt = salt
                self._password_digest = expected
            return matched

    def rotate_password(self, current_password: str, new_password: str) -> None:
        """Rotate the persisted administrator credential and revoke all sessions."""
        if not isinstance(current_password, str):
            raise PortalError("current administrator password is incorrect")
        if not isinstance(new_password, str):
            raise PortalError("new administrator password must contain 32-1024 UTF-8 bytes")
        try:
            current_bytes = current_password.encode("utf-8")
            new_bytes = new_password.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise PortalError("administrator passwords must contain valid UTF-8 text") from exc
        if not 32 <= len(new_bytes) <= 1024:
            raise PortalError("new administrator password must contain 32-1024 UTF-8 bytes")
        with self._lock:
            candidate = hashlib.scrypt(
                current_bytes, salt=self._salt, n=2**14, r=8, p=1, dklen=32,
            )
            if not hmac.compare_digest(candidate, self._password_digest):
                raise PortalError("current administrator password is incorrect")
            salt = secrets.token_bytes(16)
            digest = hashlib.scrypt(new_bytes, salt=salt, n=2**14, r=8, p=1, dklen=32)
            try:
                self.connection.execute(
                    "UPDATE web_admin_credentials SET salt=?,password_hash=?,updated_at=? WHERE credential_id=1",
                    (salt, digest, time.time()),
                )
                self.connection.execute("DELETE FROM web_sessions")
                self.connection.commit()
            except Exception:
                self.connection.rollback()
                raise
            self._salt = salt
            self._password_digest = digest

    @staticmethod
    def _digest(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def create(self) -> tuple[str, float]:
        token = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(32)
        now = time.time()
        expiry = now + SESSION_TTL_SECONDS
        with self._lock:
            self.connection.execute("DELETE FROM web_sessions WHERE expires_at<=?", (now,))
            self.connection.execute(
                "INSERT INTO web_sessions(session_sha256,csrf_sha256,created_at,expires_at) VALUES(?,?,?,?)",
                (self._digest(token), self._digest(csrf), now, expiry),
            )
            self.connection.commit()
        return token, expiry

    def rotate_csrf(self, token: str) -> str | None:
        if not isinstance(token, str) or len(token) > 128:
            return None
        session_digest = self._digest(token)
        csrf = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            row = self.connection.execute(
                "SELECT expires_at FROM web_sessions WHERE session_sha256=?", (session_digest,)
            ).fetchone()
            if row is None or row["expires_at"] <= now:
                self.connection.execute("DELETE FROM web_sessions WHERE session_sha256=?", (session_digest,))
                self.connection.commit()
                return None
            self.connection.execute(
                "UPDATE web_sessions SET csrf_sha256=? WHERE session_sha256=?",
                (self._digest(csrf), session_digest),
            )
            self.connection.commit()
        return csrf

    def validate(self, token: str) -> bool:
        if not isinstance(token, str) or len(token) > 128:
            return False
        now = time.time()
        with self._lock:
            row = self.connection.execute(
                "SELECT expires_at FROM web_sessions WHERE session_sha256=?", (self._digest(token),)
            ).fetchone()
            if row is None:
                return False
            if row["expires_at"] <= now:
                self.connection.execute("DELETE FROM web_sessions WHERE session_sha256=?", (self._digest(token),))
                self.connection.commit()
                return False
            return True

    def verify_csrf(self, token: str, supplied: str) -> bool:
        if not isinstance(token, str) or not isinstance(supplied, str) or len(token) > 128 or len(supplied) > 128:
            return False
        with self._lock:
            row = self.connection.execute(
                "SELECT csrf_sha256,expires_at FROM web_sessions WHERE session_sha256=?",
                (self._digest(token),),
            ).fetchone()
        return bool(row and row["expires_at"] > time.time()
                    and hmac.compare_digest(row["csrf_sha256"], self._digest(supplied)))

    def revoke(self, token: str) -> None:
        if not isinstance(token, str) or len(token) > 128:
            return
        with self._lock:
            self.connection.execute("DELETE FROM web_sessions WHERE session_sha256=?", (self._digest(token),))
            self.connection.commit()

    def close(self) -> None:
        with self._lock:
            self.connection.close()
