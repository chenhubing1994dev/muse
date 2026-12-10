#!/usr/bin/env python3
"""Automated change-evidence generator for Muse Genesis Evolution X.

Computes exact pre-change (git base) and post-change SHA-256 digests, unified
diff SHA-256, rollback instructions, and structured test/review evidence
records without manual transcription.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        check=False,
    )


def _git_text(repo: Path, *args: str) -> str:
    proc = _git(repo, *args)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git {' '.join(args)} failed (exit {proc.returncode}): {err}")
    return proc.stdout.decode("utf-8", errors="replace").strip()


def _detect_changed_files(repo: Path) -> list[str]:
    proc = _git(repo, "status", "--porcelain", "-uall")
    if proc.returncode != 0:
        raise RuntimeError("git status failed")
    paths: list[str] = []
    for raw_line in proc.stdout.decode("utf-8", errors="replace").splitlines():
        if not raw_line.strip():
            continue
        entry = raw_line[3:].strip()
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1].strip()
        entry = entry.strip('"')
        if entry:
            paths.append(entry.replace("\\", "/"))
    return sorted(set(paths))


def _file_record(repo: Path, rel_path: str, base_ref: str) -> dict[str, Any]:
    norm = rel_path.replace("\\", "/").lstrip("./")
    abs_path = (repo / norm).resolve()
    if repo.resolve() not in abs_path.parents and abs_path != repo.resolve():
        raise ValueError(f"path escapes repository root: {rel_path}")

    base_proc = _git(repo, "show", f"{base_ref}:{norm}")
    if base_proc.returncode == 0:
        original_sha256: str | None = _sha256_bytes(base_proc.stdout)
        tracked_in_base = True
        backup_reference = f"git:{base_ref}:{norm}"
        recovery_command = f'git -C "{repo}" checkout {base_ref} -- "{norm}"'
    else:
        original_sha256 = None
        tracked_in_base = False
        backup_reference = "new_file_not_in_base"
        recovery_command = f'Remove-Item -LiteralPath "{abs_path}"  # new file created in this ticket'

    if abs_path.is_file():
        candidate_sha256: str | None = _sha256_file(abs_path)
        size_bytes = abs_path.stat().st_size
        exists_after = True
    else:
        candidate_sha256 = None
        size_bytes = 0
        exists_after = False

    return {
        "path": norm,
        "tracked_in_base": tracked_in_base,
        "original_sha256": original_sha256,
        "backup_reference": backup_reference,
        "exists_after": exists_after,
        "candidate_sha256": candidate_sha256,
        "size_bytes": size_bytes,
        "recovery_command": recovery_command,
    }


def generate_evidence(
    repo: Path,
    *,
    ticket_id: str,
    reason: str,
    base_ref: str = "HEAD",
    files: Sequence[str] | None = None,
    test_evidence: str = "未运行",
    review_evidence: str = "独立审查未完成",
) -> dict[str, Any]:
    repo = repo.resolve()
    head_commit = _git_text(repo, "rev-parse", "HEAD")
    branch = _git_text(repo, "rev-parse", "--abbrev-ref", "HEAD")
    base_commit = _git_text(repo, "rev-parse", base_ref)
    target_files = sorted(set(f.replace("\\", "/") for f in files)) if files else _detect_changed_files(repo)

    file_records = [_file_record(repo, rel, base_commit) for rel in target_files]

    diff_chunks: list[bytes] = []
    for rec in file_records:
        if rec["tracked_in_base"]:
            proc = _git(repo, "diff", base_commit, "--", rec["path"])
            diff_chunks.append(proc.stdout)
        elif rec["exists_after"]:
            diff_chunks.append(f"+++ new:{rec['path']}\n".encode("utf-8"))
            diff_chunks.append((repo / rec["path"]).read_bytes())
    diff_sha256 = _sha256_bytes(b"\n".join(diff_chunks))

    canonical_candidate = json.dumps(
        {rec["path"]: rec["candidate_sha256"] for rec in file_records},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    candidate_fingerprint = _sha256_bytes(canonical_candidate)

    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ticket_id": ticket_id,
        "reason": reason,
        "repository": str(repo),
        "branch": branch,
        "head_commit": head_commit,
        "base_ref": base_ref,
        "base_commit": base_commit,
        "diff_sha256": diff_sha256,
        "candidate_fingerprint": candidate_fingerprint,
        "files_count": len(file_records),
        "files": file_records,
        "test_evidence": test_evidence,
        "review_evidence": review_evidence,
    }


def verify_evidence(evidence_path: Path) -> tuple[bool, list[dict[str, Any]]]:
    doc = json.loads(evidence_path.read_text(encoding="utf-8"))
    repo = Path(doc["repository"]).resolve()
    mismatches: list[dict[str, Any]] = []
    for rec in doc.get("files", []):
        abs_path = (repo / rec["path"]).resolve()
        actual = _sha256_file(abs_path) if abs_path.is_file() else None
        if actual != rec.get("candidate_sha256"):
            mismatches.append(
                {
                    "path": rec["path"],
                    "expected_sha256": rec.get("candidate_sha256"),
                    "actual_sha256": actual,
                }
            )
    return (len(mismatches) == 0, mismatches)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Muse Genesis Evolution X evidence generator/verifier")
    parser.add_argument("--repo", default=".", help="Repository or worktree root (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Generate structured SHA-256 change evidence JSON")
    gen.add_argument("--ticket", required=True, help="Ticket ID (e.g. GX-P0-01)")
    gen.add_argument("--reason", required=True, help="Short reason for the change")
    gen.add_argument("--base-ref", default="HEAD", help="Git ref for original file SHA-256 (default: HEAD)")
    gen.add_argument("--files", nargs="*", help="Explicit repo-relative file paths (default: git status)")
    gen.add_argument("--test-evidence", default="未运行", help="Observed test command and result summary")
    gen.add_argument("--review-evidence", default="独立审查未完成", help="Independent review status/reference")
    gen.add_argument("--output", help="Optional path to write JSON output")

    ver = sub.add_parser("verify", help="Verify on-disk files against a generated evidence JSON")
    ver.add_argument("evidence_json", help="Path to evidence JSON file")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "verify":
        ok, mismatches = verify_evidence(Path(args.evidence_json))
        print(json.dumps({"ok": ok, "mismatches": mismatches}, ensure_ascii=False, indent=2))
        return 0 if ok else 1

    doc = generate_evidence(
        Path(args.repo),
        ticket_id=args.ticket,
        reason=args.reason,
        base_ref=args.base_ref,
        files=args.files,
        test_evidence=args.test_evidence,
        review_evidence=args.review_evidence,
    )
    rendered = json.dumps(doc, ensure_ascii=False, indent=2)
    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
