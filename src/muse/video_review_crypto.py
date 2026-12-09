"""Human review cryptographic binding (scrypt + HMAC-SHA256) and review package builder."""
from __future__ import annotations

import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from muse.video_product_builder import VideoProductBuilder

HUMAN_REVIEW_CONFIRMATION_PHRASE = "APPROVE-HUMAN-REVIEW"
HUMAN_REVIEW_DECISIONS = ("approved", "rejected", "changes_requested")
HUMAN_REVIEW_HEADER_NAME = "X-Muse-Human-Review"
HUMAN_REVIEW_PASSPHRASE_MIN_LEN = 12
HUMAN_REVIEW_SCRYPT_N = 131072  # 2^17 (~0.3s, 128 MiB working memory)
HUMAN_REVIEW_SCRYPT_MIN_N = 131072
HUMAN_REVIEW_SCRYPT_R = 8
HUMAN_REVIEW_SCRYPT_P = 1
HUMAN_REVIEW_SCRYPT_DKLEN = 32
HUMAN_REVIEW_SCRYPT_MAXMEM = 256 * 1024 * 1024
HUMAN_REVIEW_HMAC_ALGORITHM = "hmac-sha256-scrypt"
HUMAN_REVIEW_HMAC_DOMAIN = b"|muse-human-review-hmac-v1"
HUMAN_REVIEW_FINGERPRINT_ENV = "MUSE_REVIEW_PASSPHRASE_FINGERPRINT"
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
HUMAN_REVIEW_CHECKLIST_ITEMS: tuple[dict[str, str], ...] = (
    {"id": "visual_composition_and_aesthetics", "label": "画面构图、清晰度与分镜节奏人工复核"},
    {"id": "cantonese_pronunciation_naturalness", "label": "配音发音自然度、停顿与语义准确度人工复核"},
    {"id": "subtitle_timing_and_accuracy", "label": "字幕断句、错别字与音画时间轴对齐复核"},
    {"id": "audio_mix_and_loudness", "label": "人声与背景音比例、听感舒适度复核"},
    {"id": "editorial_accuracy_and_platform_compliance", "label": "事实准确性、版权合规与平台发布规范复核"},
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_human_review_package(
    product_dir: Path,
    *,
    initiative_id: str,
    version_id: str,
    topic: str,
    platform: str,
    language: str,
    video_path: Path,
    subtitles_path: Path,
    voiceover_bytes: bytes,
    qa_report: dict[str, Any],
) -> dict[str, Any]:
    """Generate a self-contained human review package (video/subtitles/voiceover/checklist) without approving publish."""
    review_dir = product_dir / "review_package"
    review_dir.mkdir(parents=True, exist_ok=True)

    voiceover_dst = review_dir / "voiceover.wav"
    voiceover_dst.write_bytes(voiceover_bytes)

    video_sha = _sha256_file(video_path)
    subtitles_sha = _sha256_file(subtitles_path)
    voiceover_sha = _sha256_file(voiceover_dst)
    now = datetime.now(timezone.utc).isoformat()

    audio_q = qa_report.get("audio_quality", {}) if isinstance(qa_report, dict) else {}
    checklist = [
        {"id": item["id"], "label": item["label"], "status": "pending"}
        for item in HUMAN_REVIEW_CHECKLIST_ITEMS
    ]
    package_doc: dict[str, Any] = {
        "schema_version": 1,
        "initiative_id": initiative_id,
        "version_id": version_id,
        "topic": topic,
        "platform": platform,
        "language": language,
        "created_at": now,
        "artifacts": {
            "video": {"relative_path": "video.mp4", "bytes": video_path.stat().st_size, "sha256": video_sha},
            "subtitles": {"relative_path": "subtitles.srt", "bytes": subtitles_path.stat().st_size, "sha256": subtitles_sha},
            "voiceover": {"relative_path": "review_package/voiceover.wav", "bytes": voiceover_dst.stat().st_size, "sha256": voiceover_sha},
            "checklist": {"relative_path": "review_package/REVIEW_CHECKLIST.md"},
        },
        "technical_qa": {
            "status": qa_report.get("status", "unknown") if isinstance(qa_report, dict) else "unknown",
            "integrated_lufs": audio_q.get("integrated_lufs"),
            "true_peak_dbfs": audio_q.get("true_peak_dbfs"),
            "warnings_count": len(qa_report.get("warnings", [])) if isinstance(qa_report, dict) and isinstance(qa_report.get("warnings"), list) else 0,
            "note": "自动技术质检不代替人工复核；必须由人工批准后才可将 ready_to_publish 置为 true。",
        },
        "checklist": checklist,
        "human_review": {
            "status": "pending",
            "approved": False,
            "decision": "pending",
            "reviewer": None,
            "reviewed_at": None,
            "notes": "",
            "bound_video_sha256": video_sha,
            "bound_subtitles_sha256": subtitles_sha,
            "bound_voiceover_sha256": voiceover_sha,
        },
    }

    checklist_md = review_dir / "REVIEW_CHECKLIST.md"
    checklist_lines = [
        f"# 人工复核检查清单 — {topic}",
        "",
        f"- 产品标识：`{initiative_id}/{version_id}`",
        f"- 平台 / 语言：`{platform}` / `{language}`",
        f"- 成片 `video.mp4` SHA-256：`{video_sha}`（{video_path.stat().st_size} bytes）",
        f"- 字幕 `subtitles.srt` SHA-256：`{subtitles_sha}`（{subtitles_path.stat().st_size} bytes）",
        f"- 配音 `review_package/voiceover.wav` SHA-256：`{voiceover_sha}`（{voiceover_dst.stat().st_size} bytes）",
        f"- 自动技术质检：`{package_doc['technical_qa']['status']}`（LUFS={audio_q.get('integrated_lufs')}, TP={audio_q.get('true_peak_dbfs')} dBFS）",
        "",
        "## 复核项（全部人工确认后方可执行「人工批准」）",
        *[f"- [ ] `{item['id']}`：{item['label']}" for item in HUMAN_REVIEW_CHECKLIST_ITEMS],
        "",
        "## 批准规则",
        f"- 复核人必须为人类身份（`user:<name>` 或 `human:<name>`），拒绝 `agent:` 自动批准。",
        f"- 批准需明确提交确认短语 `{HUMAN_REVIEW_CONFIRMATION_PHRASE}`。",
        "- 批准仅将 `ready_to_publish` 置为 `true`；对外发布仍受发布闸门控制。",
        "",
    ]
    checklist_md.write_text("\n".join(checklist_lines), encoding="utf-8")

    pkg_json_path = review_dir / "review-package.json"
    pkg_tmp = review_dir / ".review-package.json.tmp"
    pkg_tmp.write_text(json.dumps(package_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    pkg_tmp.replace(pkg_json_path)

    return {
        "review_package_dir": str(review_dir),
        "review_package_json": str(pkg_json_path),
        "checklist_md": str(checklist_md),
        "voiceover_wav": str(voiceover_dst),
        "review_package_sha256": _sha256_file(pkg_json_path),
        "bound_video_sha256": video_sha,
        "bound_subtitles_sha256": subtitles_sha,
        "bound_voiceover_sha256": voiceover_sha,
    }



def build_human_review_cli_command(
    initiative_id: str,
    version_id: str,
    *,
    action: str = "approve-review",
) -> str:
    """Return the canonical human-facing interactive CLI command for a video product."""
    return (
        f"python -m muse.one_click_video {action} "
        f"--initiative-id {initiative_id} --version-id {version_id}"
    )



def default_human_review_passphrase_path(products_root: str | Path) -> Path:
    """Default local salted scrypt hash file path for human review passphrase verification."""
    return Path(products_root).resolve().parent / "security" / "human_review_passphrase.json"



def _validate_scrypt_params(n: int, r: int, p: int, dklen: int) -> int:
    if (
        isinstance(n, bool) or isinstance(r, bool) or isinstance(p, bool) or isinstance(dklen, bool)
        or n < HUMAN_REVIEW_SCRYPT_MIN_N or (n & (n - 1)) != 0
        or r < 1 or p < 1 or dklen < 16
    ):
        raise ValueError(
            f"invalid scrypt parameters (require power-of-2 n >= {HUMAN_REVIEW_SCRYPT_MIN_N}, r >= 1, p >= 1, dklen >= 16)"
        )
    return max(HUMAN_REVIEW_SCRYPT_MAXMEM, 256 * r * n)



def hash_human_review_passphrase(
    passphrase: str,
    *,
    salt: bytes | None = None,
    hmac_salt: bytes | None = None,
    n: int | None = None,
    r: int | None = None,
    p: int | None = None,
    dklen: int | None = None,
) -> dict[str, Any]:
    """Derive a salted hashlib.scrypt record (n >= 2^17) for a human-owned review passphrase (never stores plaintext)."""
    if not isinstance(passphrase, str) or len(passphrase) < HUMAN_REVIEW_PASSPHRASE_MIN_LEN:
        raise ValueError(f"human review passphrase must be at least {HUMAN_REVIEW_PASSPHRASE_MIN_LEN} characters")
    scrypt_n = HUMAN_REVIEW_SCRYPT_N if n is None else int(n)
    scrypt_r = HUMAN_REVIEW_SCRYPT_R if r is None else int(r)
    scrypt_p = HUMAN_REVIEW_SCRYPT_P if p is None else int(p)
    scrypt_dklen = HUMAN_REVIEW_SCRYPT_DKLEN if dklen is None else int(dklen)
    maxmem = _validate_scrypt_params(scrypt_n, scrypt_r, scrypt_p, scrypt_dklen)
    raw_salt = salt if salt is not None else secrets.token_bytes(16)
    raw_hmac_salt = hmac_salt if hmac_salt is not None else secrets.token_bytes(16)
    if len(raw_salt) < 16 or len(raw_hmac_salt) < 16:
        raise ValueError("salt and hmac_salt must be at least 16 bytes")
    derived = hashlib.scrypt(
        passphrase.encode("utf-8"),
        salt=raw_salt,
        n=scrypt_n,
        r=scrypt_r,
        p=scrypt_p,
        maxmem=maxmem,
        dklen=scrypt_dklen,
    )
    return {
        "schema_version": 2,
        "algorithm": "scrypt",
        "n": scrypt_n,
        "r": scrypt_r,
        "p": scrypt_p,
        "dklen": scrypt_dklen,
        "maxmem": maxmem,
        "salt_hex": raw_salt.hex(),
        "hmac_salt_hex": raw_hmac_salt.hex(),
        "hash_hex": derived.hex(),
        "set_at": datetime.now(timezone.utc).isoformat(),
    }



def get_passphrase_file_fingerprint(store_path: str | Path) -> str:
    """Compute the live SHA-256 fingerprint of the local passphrase hash file (fail-closed)."""
    target = Path(store_path).resolve()
    if not target.is_file() or target.is_symlink():
        raise FileNotFoundError(f"passphrase file missing or symlink: {target}")
    raw = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("algorithm") != "scrypt":
        raise ValueError("invalid passphrase store record")
    return _sha256_file(target)



def _load_passphrase_record(store_path: str | Path) -> tuple[Path, dict[str, Any], str]:
    target = Path(store_path).resolve()
    if not target.is_file() or target.is_symlink():
        raise FileNotFoundError(f"passphrase file missing or symlink: {target}")
    record = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or record.get("algorithm") != "scrypt":
        raise ValueError("invalid passphrase store record")
    return target, record, _sha256_file(target)



def _derive_human_review_hmac_key(passphrase: str, record: dict[str, Any]) -> bytes:
    hmac_salt_hex = record.get("hmac_salt_hex")
    if not isinstance(hmac_salt_hex, str) or len(hmac_salt_hex) < 32:
        raise ValueError("passphrase record missing hmac_salt_hex")
    hmac_salt = bytes.fromhex(hmac_salt_hex)
    if len(hmac_salt) < 16:
        raise ValueError("hmac_salt must be at least 16 bytes")
    n = int(record["n"])
    r = int(record["r"])
    p = int(record["p"])
    dklen = int(record["dklen"])
    maxmem = max(_validate_scrypt_params(n, r, p, dklen), int(record.get("maxmem", HUMAN_REVIEW_SCRYPT_MAXMEM)))
    return hashlib.scrypt(
        passphrase.encode("utf-8"),
        salt=hmac_salt + HUMAN_REVIEW_HMAC_DOMAIN,
        n=n,
        r=r,
        p=p,
        maxmem=maxmem,
        dklen=32,
    )



def _canonical_human_review_mac_payload(
    *,
    initiative_id: str,
    version_id: str,
    review_record: dict[str, Any],
) -> bytes:
    payload = {
        "schema_version": 2,
        "initiative_id": str(initiative_id),
        "version_id": str(version_id),
        "decision": review_record.get("decision"),
        "approved": bool(review_record.get("approved")),
        "real_human_approved": bool(review_record.get("real_human_approved")),
        "test_fixture": bool(review_record.get("test_fixture")),
        "passphrase_verified": bool(review_record.get("passphrase_verified")),
        "reviewer": review_record.get("reviewer"),
        "reviewed_at": review_record.get("reviewed_at"),
        "notes": review_record.get("notes", ""),
        "checklist_checked": list(review_record.get("checklist_checked") or []),
        "bound_video_sha256": review_record.get("bound_video_sha256"),
        "bound_subtitles_sha256": review_record.get("bound_subtitles_sha256"),
        "bound_voiceover_sha256": review_record.get("bound_voiceover_sha256"),
        "passphrase_file_fingerprint": review_record.get("passphrase_file_fingerprint"),
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")



def compute_human_review_hmac(
    passphrase: str,
    store_path: str | Path,
    *,
    initiative_id: str,
    version_id: str,
    review_record: dict[str, Any],
) -> str:
    """Compute HMAC-SHA256 authentication tag over a human_review record using a scrypt-derived key."""
    if not verify_human_review_passphrase(passphrase, store_path):
        raise PermissionError("invalid human review passphrase")
    _, record, _ = _load_passphrase_record(store_path)
    hmac_key = _derive_human_review_hmac_key(passphrase, record)
    canonical = _canonical_human_review_mac_payload(
        initiative_id=initiative_id,
        version_id=version_id,
        review_record=review_record,
    )
    return hmac.new(hmac_key, canonical, hashlib.sha256).hexdigest()



def save_human_review_passphrase_hash(
    store_path: str | Path,
    passphrase: str,
    *,
    old_passphrase: str | None = None,
) -> Path:
    """Persist only the salted scrypt hash record to local storage (atomic write).

    Changing an existing passphrase file requires verifying `old_passphrase` first (fail-closed).
    """
    target = Path(store_path).resolve()
    if target.exists() or target.is_symlink():
        if not verify_human_review_passphrase(old_passphrase, target):
            raise PermissionError("existing passphrase file requires valid old_passphrase to change")
    target.parent.mkdir(parents=True, exist_ok=True)
    record = hash_human_review_passphrase(passphrase)
    tmp = target.parent / f".{target.name}.tmp"
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(target)
    return target



def verify_human_review_passphrase(
    passphrase: str | None,
    store_path: str | Path,
    *,
    expected_fingerprint: str | None = None,
) -> bool:
    """Verify a human review passphrase against the local salted scrypt hash and optional fingerprint (fail-closed)."""
    if not isinstance(passphrase, str) or not passphrase:
        return False
    try:
        _, record, live_fp = _load_passphrase_record(store_path)
        if expected_fingerprint is not None:
            clean_exp = expected_fingerprint.strip().lower()
            if not _HEX64_RE.fullmatch(clean_exp) or not hmac.compare_digest(live_fp, clean_exp):
                return False
        salt = bytes.fromhex(str(record["salt_hex"]))
        expected = bytes.fromhex(str(record["hash_hex"]))
        n = int(record["n"])
        r = int(record["r"])
        p = int(record["p"])
        dklen = int(record["dklen"])
        maxmem = max(_validate_scrypt_params(n, r, p, dklen), int(record.get("maxmem", HUMAN_REVIEW_SCRYPT_MAXMEM)))
        if len(salt) < 16 or len(expected) < 16:
            return False
        actual = hashlib.scrypt(
            passphrase.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            maxmem=maxmem,
            dklen=dklen,
        )
        return hmac.compare_digest(actual, expected)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError, FileNotFoundError):
        return False



def set_human_review_passphrase_interactive(store_path: str | Path) -> dict[str, Any]:
    """Interactive terminal-only passphrase setup/rotation for the human owner (rejects non-TTY stdin)."""
    if not sys.stdin.isatty():
        raise PermissionError("interactive terminal (TTY) is required; agents must not set the owner passphrase")
    target = Path(store_path).resolve()
    old_pass: str | None = None
    if target.exists() or target.is_symlink():
        old_pass = getpass.getpass("检测到已有口令文件，请先输入旧口令（不回显）: ")
        if not verify_human_review_passphrase(old_pass, target):
            raise PermissionError("old passphrase verification failed; refusing to overwrite passphrase file")
    first = getpass.getpass(f"设置 Muse 人工批准口令（至少 {HUMAN_REVIEW_PASSPHRASE_MIN_LEN} 位，不回显）: ")
    second = getpass.getpass("再次输入以确认口令: ")
    if first != second:
        raise ValueError("passphrases do not match")
    saved = save_human_review_passphrase_hash(target, first, old_passphrase=old_pass)
    fingerprint = get_passphrase_file_fingerprint(saved)
    return {
        "path": str(saved),
        "fingerprint_sha256": fingerprint,
        "scrypt": {
            "n": HUMAN_REVIEW_SCRYPT_N,
            "r": HUMAN_REVIEW_SCRYPT_R,
            "p": HUMAN_REVIEW_SCRYPT_P,
            "dklen": HUMAN_REVIEW_SCRYPT_DKLEN,
            "maxmem": HUMAN_REVIEW_SCRYPT_MAXMEM,
        },
    }



def verify_human_review_binding(
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    allow_test_fixture: bool = False,
    passphrase: str | None = None,
    passphrase_store_path: str | Path | None = None,
    expected_passphrase_fingerprint: str | None = None,
    require_hmac: bool = False,
) -> dict[str, Any]:
    """Re-verify human approval + passphrase file fingerprint + live 3-file SHA-256 + scrypt HMAC tag (fail-closed)."""
    root = Path(products_root).resolve()
    product_dir = root / initiative_id / version_id
    manifest_path = product_dir / "manifest.json"
    if not manifest_path.is_file():
        return {"valid": False, "reason": "manifest_missing", "is_test_fixture": False, "hmac_verified": False, "mismatches": ["manifest.json"]}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"valid": False, "reason": "manifest_unreadable", "is_test_fixture": False, "hmac_verified": False, "mismatches": ["manifest.json"]}

    hr = manifest.get("human_review")
    if not isinstance(hr, dict):
        return {"valid": False, "reason": "human_review_missing", "is_test_fixture": False, "hmac_verified": False, "mismatches": []}

    is_fixture = hr.get("test_fixture") is True
    reviewer = hr.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.startswith(("user:", "human:")):
        return {"valid": False, "reason": "invalid_human_reviewer", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}
    if hr.get("decision") != "approved":
        return {"valid": False, "reason": f"human_review_not_approved:{hr.get('decision')}", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}
    if hr.get("passphrase_verified") is not True:
        return {"valid": False, "reason": "passphrase_not_verified", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}
    if is_fixture and not allow_test_fixture:
        return {"valid": False, "reason": "test_fixture_not_real_approval", "is_test_fixture": True, "hmac_verified": False, "mismatches": []}
    if not is_fixture and hr.get("approved") is not True:
        return {"valid": False, "reason": "human_review_not_approved", "is_test_fixture": False, "hmac_verified": False, "mismatches": []}

    hmac_algo = hr.get("hmac_algorithm")
    bound_tag = hr.get("hmac_tag")
    bound_fp = hr.get("passphrase_file_fingerprint")
    if hmac_algo != HUMAN_REVIEW_HMAC_ALGORITHM or not isinstance(bound_tag, str) or not _HEX64_RE.fullmatch(bound_tag):
        return {"valid": False, "reason": "hmac_tag_missing_or_invalid", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}
    if not isinstance(bound_fp, str) or not _HEX64_RE.fullmatch(bound_fp):
        return {"valid": False, "reason": "passphrase_fingerprint_missing", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}

    store_path = (
        Path(passphrase_store_path).resolve()
        if passphrase_store_path is not None
        else default_human_review_passphrase_path(root)
    )
    try:
        live_fp = get_passphrase_file_fingerprint(store_path)
    except (OSError, ValueError, FileNotFoundError, json.JSONDecodeError):
        return {"valid": False, "reason": "passphrase_store_missing", "is_test_fixture": is_fixture, "hmac_verified": False, "mismatches": []}

    if not hmac.compare_digest(live_fp, bound_fp):
        return {
            "valid": False,
            "reason": "passphrase_fingerprint_mismatch",
            "is_test_fixture": is_fixture,
            "hmac_verified": False,
            "mismatches": ["passphrase_file_fingerprint"],
            "live_passphrase_fingerprint": live_fp,
            "bound_passphrase_fingerprint": bound_fp,
        }

    exp_fp = (
        expected_passphrase_fingerprint.strip().lower()
        if isinstance(expected_passphrase_fingerprint, str) and expected_passphrase_fingerprint.strip()
        else os.environ.get(HUMAN_REVIEW_FINGERPRINT_ENV, "").strip().lower() or None
    )
    if exp_fp is not None:
        if not _HEX64_RE.fullmatch(exp_fp) or not hmac.compare_digest(live_fp, exp_fp):
            return {
                "valid": False,
                "reason": "expected_passphrase_fingerprint_mismatch",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["expected_passphrase_fingerprint"],
                "live_passphrase_fingerprint": live_fp,
                "bound_passphrase_fingerprint": bound_fp,
            }

    artifact_paths = {
        "video": product_dir / "video.mp4",
        "subtitles": product_dir / "subtitles.srt",
        "voiceover": product_dir / "review_package" / "voiceover.wav",
    }
    bound_keys = {
        "video": "bound_video_sha256",
        "subtitles": "bound_subtitles_sha256",
        "voiceover": "bound_voiceover_sha256",
    }
    live_hashes: dict[str, str | None] = {}
    bound_hashes: dict[str, Any] = {}
    mismatches: list[str] = []
    for name, path in artifact_paths.items():
        bound = hr.get(bound_keys[name])
        bound_hashes[name] = bound
        if not path.is_file() or path.is_symlink():
            live_hashes[name] = None
            mismatches.append(f"{name}:missing")
            continue
        live = _sha256_file(path)
        live_hashes[name] = live
        if not isinstance(bound, str) or not hmac.compare_digest(live, bound):
            mismatches.append(f"{name}:sha256_mismatch")

    if mismatches:
        return {
            "valid": False,
            "reason": "artifact_hash_mismatch",
            "is_test_fixture": is_fixture,
            "hmac_verified": False,
            "mismatches": mismatches,
            "live_hashes": live_hashes,
            "bound_hashes": bound_hashes,
            "passphrase_file_fingerprint": live_fp,
        }

    hmac_verified = False
    if require_hmac or passphrase is not None:
        if not isinstance(passphrase, str) or not passphrase:
            return {
                "valid": False,
                "reason": "passphrase_required_for_hmac_verification",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["hmac_tag"],
                "live_hashes": live_hashes,
                "bound_hashes": bound_hashes,
                "passphrase_file_fingerprint": live_fp,
            }
        if not verify_human_review_passphrase(passphrase, store_path, expected_fingerprint=exp_fp):
            return {
                "valid": False,
                "reason": "invalid_passphrase",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["passphrase"],
                "live_hashes": live_hashes,
                "bound_hashes": bound_hashes,
                "passphrase_file_fingerprint": live_fp,
            }
        try:
            expected_tag = compute_human_review_hmac(
                passphrase,
                store_path,
                initiative_id=initiative_id,
                version_id=version_id,
                review_record=hr,
            )
        except (OSError, ValueError, PermissionError, FileNotFoundError):
            return {
                "valid": False,
                "reason": "hmac_computation_failed",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["hmac_tag"],
                "live_hashes": live_hashes,
                "bound_hashes": bound_hashes,
                "passphrase_file_fingerprint": live_fp,
            }
        if not hmac.compare_digest(expected_tag, bound_tag):
            return {
                "valid": False,
                "reason": "hmac_tag_mismatch",
                "is_test_fixture": is_fixture,
                "hmac_verified": False,
                "mismatches": ["hmac_tag"],
                "live_hashes": live_hashes,
                "bound_hashes": bound_hashes,
                "passphrase_file_fingerprint": live_fp,
            }
        hmac_verified = True

    return {
        "valid": True,
        "reason": None,
        "is_test_fixture": is_fixture,
        "hmac_verified": hmac_verified,
        "mismatches": [],
        "live_hashes": live_hashes,
        "bound_hashes": bound_hashes,
        "passphrase_file_fingerprint": live_fp,
    }



def submit_human_review(
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    reviewer: str,
    decision: str,
    notes: str = "",
    confirmation: str = "",
    passphrase: str | None = None,
    passphrase_store_path: str | Path | None = None,
    expected_passphrase_fingerprint: str | None = None,
    test_fixture: bool = False,
    checklist_checked: Sequence[str] | None = None,
) -> dict[str, Any]:
    """Record an explicit human review decision and unlock ready_to_publish ONLY when approved by a real human.

    Fail-closed rules:
    1. Product must pass VideoProductBuilder.verify_path before and after update.
    2. Reviewer must be a human actor ('user:<name>' or 'human:<name>'); agent actors are rejected.
    3. decision='approved' requires confirmation == 'APPROVE-HUMAN-REVIEW', passed technical QA,
       passphrase file fingerprint check, and a valid human-owned passphrase verified against the local scrypt file.
    4. Approval binds live disk SHA-256 digests of video.mp4, subtitles.srt, and voiceover.wav,
       plus an HMAC-SHA256 tag derived from the passphrase via scrypt and the passphrase file fingerprint.
    5. test_fixture=True marks the record as a test fixture and NEVER unlocks real ready_to_publish.
    """
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise PermissionError("reviewer must be a non-empty human identity (user:<name> or human:<name>)")
    clean_reviewer = reviewer.strip()
    if not (clean_reviewer.startswith("user:") or clean_reviewer.startswith("human:")) or len(clean_reviewer) > 120:
        raise PermissionError("only human reviewers (user:<name> or human:<name>) may submit human review decisions")
    if decision not in HUMAN_REVIEW_DECISIONS:
        raise ValueError(f"decision must be one of {HUMAN_REVIEW_DECISIONS}")
    if not isinstance(notes, str) or len(notes) > 1000:
        raise ValueError("notes must be a string up to 1000 characters")
    if not isinstance(test_fixture, bool):
        raise ValueError("test_fixture must be a boolean")

    root = Path(products_root).resolve()
    store_path: Path | None = None
    live_fp: str | None = None
    exp_fp: str | None = None
    if decision == "approved":
        if confirmation != HUMAN_REVIEW_CONFIRMATION_PHRASE:
            raise ValueError(f"explicit confirmation '{HUMAN_REVIEW_CONFIRMATION_PHRASE}' is required to approve")
        store_path = (
            Path(passphrase_store_path).resolve()
            if passphrase_store_path is not None
            else default_human_review_passphrase_path(root)
        )
        if not store_path.is_file() or store_path.is_symlink():
            raise PermissionError(
                "local human review passphrase is not configured; owner must set it in an interactive terminal"
            )
        live_fp = get_passphrase_file_fingerprint(store_path)
        exp_fp = (
            expected_passphrase_fingerprint.strip().lower()
            if isinstance(expected_passphrase_fingerprint, str) and expected_passphrase_fingerprint.strip()
            else os.environ.get(HUMAN_REVIEW_FINGERPRINT_ENV, "").strip().lower() or None
        )
        if exp_fp is not None and (not _HEX64_RE.fullmatch(exp_fp) or not hmac.compare_digest(live_fp, exp_fp)):
            raise PermissionError(
                "passphrase file fingerprint mismatch; possible passphrase file replacement (fail-closed)"
            )
        if not verify_human_review_passphrase(passphrase, store_path, expected_fingerprint=exp_fp):
            raise PermissionError("invalid or missing human review passphrase")

    VideoProductBuilder.verify_path(root, initiative_id, version_id)
    product_dir = root / initiative_id / version_id
    manifest_path = product_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    quality_gate = dict(manifest.get("quality_gate") or {})
    passphrase_verified = False
    if decision == "approved":
        if quality_gate.get("status") != "passed":
            raise ValueError("cannot approve product whose technical quality_gate has not passed")
        passphrase_verified = True

    video_path = product_dir / "video.mp4"
    subtitles_path = product_dir / "subtitles.srt"
    voiceover_path = product_dir / "review_package" / "voiceover.wav"
    if decision == "approved":
        for req_name, req_path in (
            ("video.mp4", video_path),
            ("subtitles.srt", subtitles_path),
            ("review_package/voiceover.wav", voiceover_path),
        ):
            if not req_path.is_file() or req_path.is_symlink():
                raise ValueError(f"cannot bind human approval: required artifact missing ({req_name})")
    video_sha = _sha256_file(video_path) if video_path.is_file() else (manifest.get("files") or {}).get("video.mp4")
    subtitles_sha = _sha256_file(subtitles_path) if subtitles_path.is_file() else (manifest.get("files") or {}).get("subtitles.srt")
    voiceover_sha = _sha256_file(voiceover_path) if voiceover_path.is_file() else (manifest.get("audio_asset") or {}).get("sha256")
    reviewed_at = datetime.now(timezone.utc).isoformat()
    real_approved = decision == "approved" and not test_fixture
    fixture_approved = decision == "approved" and test_fixture
    checked_ids = [str(item) for item in (checklist_checked or []) if isinstance(item, str)][:20]

    quality_gate["ready_to_publish"] = real_approved
    if real_approved:
        quality_gate["publication_status"] = "ready"
        quality_gate["publication_blocking_reason"] = None
    elif fixture_approved:
        quality_gate["publication_status"] = "test_fixture_only"
        quality_gate["publication_blocking_reason"] = "test_fixture_not_real_human_review"
    else:
        quality_gate["publication_status"] = "not_ready"
        quality_gate["publication_blocking_reason"] = f"human_review_{decision}"
    manifest["quality_gate"] = quality_gate

    review_pkg_path = product_dir / "review_package" / "review-package.json"
    review_record: dict[str, Any] = {
        "status": "approved_test_fixture" if fixture_approved else decision,
        "approved": real_approved,
        "real_human_approved": real_approved,
        "test_fixture": test_fixture,
        "fixture_approved": fixture_approved,
        "passphrase_verified": passphrase_verified,
        "decision": decision,
        "reviewer": clean_reviewer,
        "reviewed_at": reviewed_at,
        "notes": notes.strip()[:300],
        "checklist_checked": checked_ids,
        "review_package_ready": review_pkg_path.is_file(),
        "bound_video_sha256": video_sha,
        "bound_subtitles_sha256": subtitles_sha,
        "bound_voiceover_sha256": voiceover_sha,
        "passphrase_file_fingerprint": live_fp,
        "hmac_algorithm": HUMAN_REVIEW_HMAC_ALGORITHM if passphrase_verified else None,
        "hmac_tag": None,
    }
    if passphrase_verified and store_path is not None and isinstance(passphrase, str):
        review_record["hmac_tag"] = compute_human_review_hmac(
            passphrase,
            store_path,
            initiative_id=initiative_id,
            version_id=version_id,
            review_record=review_record,
        )
    manifest["human_review"] = review_record
    if real_approved:
        manifest["status"] = "reviewed_ready"
    else:
        manifest["status"] = "testing"

    tmp_manifest = product_dir / ".manifest.json.tmp"
    tmp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_manifest.replace(manifest_path)

    if review_pkg_path.is_file():
        pkg_doc = json.loads(review_pkg_path.read_text(encoding="utf-8"))
        pkg_doc["human_review"] = review_record
        if isinstance(pkg_doc.get("checklist"), list) and checked_ids:
            checked_set = set(checked_ids)
            for item in pkg_doc["checklist"]:
                if isinstance(item, dict) and item.get("id") in checked_set:
                    item["status"] = "checked"
        tmp_pkg = review_pkg_path.parent / ".review-package.json.tmp"
        tmp_pkg.write_text(json.dumps(pkg_doc, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_pkg.replace(review_pkg_path)

        audit_log = review_pkg_path.parent / "review-audit.jsonl"
        with audit_log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(review_record, ensure_ascii=False) + "\n")

    VideoProductBuilder.verify_path(root, initiative_id, version_id)
    return {
        "initiative_id": initiative_id,
        "version_id": version_id,
        "human_review": review_record,
        "quality_gate": quality_gate,
        "ready_to_publish": real_approved,
        "test_fixture": test_fixture,
    }



def approve_human_review_interactive(
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    reviewer: str,
    expected_passphrase_fingerprint: str | None = None,
    passphrase_store_path: str | Path | None = None,
) -> dict[str, Any]:
    """Interactive TTY-only human approval workflow: shows 3 hashes + checklist, requires confirmation phrase + passphrase."""
    if not sys.stdin.isatty():
        raise PermissionError("interactive terminal (TTY) is required for human review approval")
    root = Path(products_root).resolve()
    product_dir = root / initiative_id / version_id
    VideoProductBuilder.verify_path(root, initiative_id, version_id)
    store_path = (
        Path(passphrase_store_path).resolve()
        if passphrase_store_path is not None
        else default_human_review_passphrase_path(root)
    )
    live_fp = get_passphrase_file_fingerprint(store_path)
    exp_fp = (
        expected_passphrase_fingerprint.strip().lower()
        if isinstance(expected_passphrase_fingerprint, str) and expected_passphrase_fingerprint.strip()
        else os.environ.get(HUMAN_REVIEW_FINGERPRINT_ENV, "").strip().lower() or None
    )
    if exp_fp is not None and (not _HEX64_RE.fullmatch(exp_fp) or not hmac.compare_digest(live_fp, exp_fp)):
        raise PermissionError("passphrase file fingerprint mismatch; aborting interactive approval (fail-closed)")

    video_sha = _sha256_file(product_dir / "video.mp4")
    srt_sha = _sha256_file(product_dir / "subtitles.srt")
    wav_sha = _sha256_file(product_dir / "review_package" / "voiceover.wav")

    print("=== Muse 人工复核批准（仅限真实人类交互终端）===")
    print(f"产物 ID: {initiative_id}/{version_id}")
    print(f"复核人: {reviewer}")
    print(f"口令文件指纹 (SHA-256): {live_fp}")
    print("三项核心工件实时 SHA-256:")
    print(f"  1. video.mp4                 : {video_sha}")
    print(f"  2. subtitles.srt             : {srt_sha}")
    print(f"  3. review_package/voiceover.wav: {wav_sha}")
    print("人工复核检查清单:")
    for idx, item in enumerate(HUMAN_REVIEW_CHECKLIST_ITEMS, start=1):
        print(f"  [{idx}] {item['id']} — {item['label']}")

    typed_confirm = input(f"如已亲自试看并确认通过全部检查项，请键入确认短语 '{HUMAN_REVIEW_CONFIRMATION_PHRASE}': ").strip()
    if typed_confirm != HUMAN_REVIEW_CONFIRMATION_PHRASE:
        raise ValueError(f"confirmation phrase mismatch; expected '{HUMAN_REVIEW_CONFIRMATION_PHRASE}'")
    notes = input("复核备注（可选，直接回车跳过）: ").strip()
    passphrase = getpass.getpass("请输入您的人工批准口令（不回显）: ")
    return submit_human_review(
        root,
        initiative_id,
        version_id,
        reviewer=reviewer,
        decision="approved",
        notes=notes,
        confirmation=typed_confirm,
        passphrase=passphrase,
        passphrase_store_path=store_path,
        expected_passphrase_fingerprint=exp_fp or live_fp,
        test_fixture=False,
        checklist_checked=[item["id"] for item in HUMAN_REVIEW_CHECKLIST_ITEMS],
    )



def verify_publish_authorization_interactive(
    products_root: str | Path,
    initiative_id: str,
    version_id: str,
    *,
    expected_passphrase_fingerprint: str | None = None,
    passphrase_store_path: str | Path | None = None,
) -> dict[str, Any]:
    """Interactive TTY-only publish authorization re-verification: re-prompts passphrase and verifies HMAC + fingerprint."""
    if not sys.stdin.isatty():
        raise PermissionError("interactive terminal (TTY) is required for publish authorization re-verification")
    root = Path(products_root).resolve()
    store_path = (
        Path(passphrase_store_path).resolve()
        if passphrase_store_path is not None
        else default_human_review_passphrase_path(root)
    )
    live_fp = get_passphrase_file_fingerprint(store_path)
    print("=== Muse 发布授权口令与 HMAC 复验（仅限真实人类交互终端）===")
    print(f"产物 ID: {initiative_id}/{version_id}")
    print(f"当前口令文件指纹 (SHA-256): {live_fp}")
    passphrase = getpass.getpass("请再次输入您的人工批准口令以复验 HMAC 标签（不回显）: ")
    return verify_human_review_binding(
        root,
        initiative_id,
        version_id,
        allow_test_fixture=False,
        passphrase=passphrase,
        passphrase_store_path=store_path,
        expected_passphrase_fingerprint=expected_passphrase_fingerprint,
        require_hmac=True,
    )

