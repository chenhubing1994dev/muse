"""Static artifact validation and Craft Anything rebuild execution helpers for software_crafting."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any


def validate_static_artifacts_impl(
    app_directory: str | Path,
    *,
    child_env_fn: Any,
) -> dict[str, Any]:
    app = Path(app_directory).resolve()
    if not app.is_dir():
        raise ValueError("generated app directory does not exist")
    issues: list[str] = []
    checked: list[str] = []
    for path in sorted(app.rglob("*")):
        if path.is_symlink():
            issues.append("symbolic link is not allowed: " + str(path.relative_to(app)))
            continue
        if not path.is_file():
            continue
        relative = path.relative_to(app).as_posix()
        checked.append(relative)
        if path.suffix.lower() in {".html", ".htm"}:
            source = path.read_text(encoding="utf-8", errors="replace")
            if not re.search(r"<!doctype\s+html\s*>", source, re.IGNORECASE):
                issues.append(relative + ": missing HTML5 doctype or file may be Markdown mislabeled as HTML")
            if not re.search(r"<html[\s>].*</html\s*>", source, re.IGNORECASE | re.DOTALL):
                issues.append(relative + ": missing complete html root element")
        elif path.suffix.lower() == ".css":
            source = path.read_text(encoding="utf-8", errors="replace")
            if source.count("{") != source.count("}"):
                issues.append(relative + ": CSS brace counts do not balance")
    node = shutil.which("node")
    if node:
        for path in sorted(app.rglob("*.js")):
            if path.is_symlink():
                continue
            result = subprocess.run(
                [node, "--check", str(path)], capture_output=True, text=True,
                encoding="utf-8", errors="replace", timeout=60,
                cwd=str(app), env=child_env_fn(), shell=False, check=False,
            )
            if result.returncode != 0:
                issues.append(path.relative_to(app).as_posix() + ": JavaScript syntax check failed: " + result.stderr[-500:])
    return {
        "passed": not issues, "issues": issues, "files_checked": checked,
        "javascript_syntax": "checked" if node else "skipped_node_unavailable",
        "functional_tests": "not_run; requires app-specific browser interaction tests",
    }


def execute_rebuild_impl(
    adapter: Any,
    payload: dict[str, Any],
    *,
    task_id: str | None = None,
    approved: bool = False,
    record_evolution_cycle_event_fn: Any,
    error_cls: type[Exception],
) -> dict[str, Any]:
    """Run Craft Anything as an approved specialist under the existing Muse worker."""
    approval = payload.get("_approval") if isinstance(payload, dict) else None
    if (approved is not True or payload.get("_approved") is not True
            or not isinstance(approval, dict)
            or not isinstance(approval.get("approved_by"), str)
            or not approval["approved_by"].strip()):
        raise PermissionError("software reconstruction requires a recorded Muse TaskQueue approval")
    if payload.get("kind") != "software_reconstruction":
        raise ValueError("unsupported worker payload kind")
    if adapter.craft_cli is None or not adapter.craft_cli.is_file():
        raise error_cls("Craft Anything CLI is not installed")
    if not adapter.craft_project.is_dir():
        raise error_cls("Muse Craft project configuration is missing; run muse-software-craft setup first")
    mode = payload.get("mode")
    if mode not in {"create", "recreate"}:
        raise ValueError("invalid software reconstruction mode")
    request = payload.get("request")
    if not isinstance(request, str) or not request.strip() or len(request) > 4000:
        raise ValueError("invalid software reconstruction request")
    target = payload.get("target")
    if mode == "create":
        if target is not None:
            raise ValueError("create task must not have a target")
        target_arg = "-"
    else:
        if not isinstance(target, str) or not target.strip() or payload.get("authorization_confirmed") is not True:
            raise PermissionError("recreation task is missing target authorization")
        target_arg = target.strip()
    output = adapter._workspace_path(payload.get("output_directory", ""))
    if output.exists():
        raise FileExistsError("build output already exists; refusing to overwrite an earlier project")
    output.parent.mkdir(parents=True, exist_ok=True)
    evidence = None
    if mode == "recreate":
        evidence_value = payload.get("evidence_directory")
        if not evidence_value:
            raise ValueError("recreation task is missing study evidence")
        evidence = adapter._workspace_path(evidence_value)
        if not evidence.is_dir() or not any((evidence / name).is_file() for name in ("capture.json", "rea-evidence.json")):
            raise ValueError("recreation evidence directory is incomplete")
        output.mkdir(parents=True, exist_ok=False)
        evidence_copy = output / "evidence"
        evidence_copy.mkdir()
        total_bytes = 0
        for source in evidence.rglob("*"):
            if source.is_symlink():
                raise ValueError("study evidence must not contain symbolic links")
            resolved = source.resolve()
            if not resolved.is_relative_to(evidence.resolve()):
                raise ValueError("study evidence path escapes its source directory")
            relative = source.relative_to(evidence)
            destination = evidence_copy / relative
            if source.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            elif source.is_file():
                total_bytes += source.stat().st_size
                if total_bytes > 100 * 1024 * 1024:
                    raise ValueError("study evidence exceeds the 100 MiB copy limit")
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
    stack = adapter._normalize_stack(payload.get("stack"))
    rounds = payload.get("max_refine_rounds", 1)
    if isinstance(rounds, bool) or not isinstance(rounds, int) or not 1 <= rounds <= 5:
        raise ValueError("refinement rounds must be between 1 and 5")
    study_mode = payload.get("study_mode", "clean_room")
    if study_mode not in {"clean_room", "deep"}:
        raise ValueError("invalid study mode")
    backend = os.environ.get("MUSE_CRAFT_BACKEND", "Muse Local")
    backend_listing = adapter._run_cli(
        (str(adapter.craft_cli), "ai", "list", "--project", str(adapter.craft_project)),
        cwd=adapter.workspace, timeout=60,
    )
    try:
        backends = json.loads(backend_listing)
    except json.JSONDecodeError as exc:
        raise error_cls("Craft Anything returned an invalid backend list") from exc
    if not isinstance(backends, list) or not any(
        isinstance(item, dict) and item.get("name") == backend and item.get("enabled") is True
        for item in backends
    ):
        raise error_cls("the configured local Craft builder backend is unavailable")
    craft_request = request.strip()
    if mode == "recreate" and study_mode == "deep":
        scope = payload.get("authorization_scope")
        if not isinstance(scope, str) or not scope.strip():
            raise PermissionError("deep reconstruction requires a recorded authorization scope")
        plan = payload.get("recreation_plan")
        if not isinstance(plan, dict) or plan.get("authorization_confirmed") is not True:
            raise PermissionError("deep reconstruction is missing its approved recreation plan")
        craft_request += "\\n\\nAuthorized deep-analysis scope: " + scope.strip() + ". Do not exceed this scope."
    cycle_id = payload.get("evolution_cycle_id")
    if isinstance(cycle_id, str):
        record_evolution_cycle_event_fn(
            adapter.database, cycle_id, "progress",
            summary="Approved Craft Anything build started in a new project folder",
        )
    try:
        build_command = [
            str(adapter.craft_cli), "--project", str(adapter.craft_project), "rebuild",
            target_arg, craft_request, "--project-folder", str(output),
            "--rounds", "1", "--unattended", "--backend", backend,
        ]
        build_command.append("--deep" if study_mode == "deep" else "--clean-room")
        if stack:
            build_command.extend(["--build-with", stack])
        if evidence is not None:
            build_command.extend(["--existing", "start-from"])
        stdout = adapter._run_cli(build_command, cwd=adapter.workspace, timeout=3600)
        state_path = output / "craft.json"
        if not state_path.is_file():
            raise error_cls("Craft build ended without a project state file")
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("status") != "ready":
            raise error_cls("Craft build did not reach Ready status: " + str(state.get("status")))
        app_dir = output / "app"
        validation = adapter.validate_static_artifacts(app_dir)
        repair_round = 0
        while not validation["passed"] and repair_round < rounds - 1:
            repair_round += 1
            issue_text = "\\n".join("- " + item for item in validation["issues"])
            repair_request = (
                "Muse independent static verification found issues in this project. Fix only these issues "
                "inside app/ and keep the existing product behavior.\\n" + issue_text
            )
            follow_up = [
                str(adapter.craft_cli), "--project", str(adapter.craft_project), "rebuild", "-",
                repair_request, "--continue-in", str(output), "--rounds", "1",
                "--unattended", "--backend", backend,
            ]
            stdout += "\\n" + adapter._run_cli(follow_up, cwd=adapter.workspace, timeout=3600)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if state.get("status") != "ready":
                raise error_cls("Craft repair round did not return to Ready status")
            validation = adapter.validate_static_artifacts(app_dir)
        if not validation["passed"]:
            raise error_cls("independent static verification failed: " + "; ".join(validation["issues"][:8]))
        if not app_dir.is_dir():
            raise error_cls("Craft build has no app/ output directory")
        app_files = []
        for path in sorted(app_dir.rglob("*")):
            if path.is_symlink():
                raise error_cls("generated app contains an unexpected symbolic link")
            if path.is_file():
                app_files.append({
                    "path": path.relative_to(output).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                })
        if not app_files:
            raise error_cls("Craft build produced an empty app folder")
        manifest = {
            "schema_version": 1, "task_id": task_id, "evolution_cycle_id": cycle_id,
            "status": "ready_for_human_review", "craft_status": state.get("status"),
            "mode": mode, "target": target, "stack": stack, "backend": backend,
            "approved_by": approval["approved_by"], "clean_room": study_mode == "clean_room",
            "unattended": True, "allow_run": False, "published": False,
            "checks": state.get("checks", []), "static_validation": validation,
            "functional_tests_passed": False, "files": app_files,
        }
        manifest_path = output / "muse-build-manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        archive_path = output / "delivery-bundle.zip"
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for item in app_files:
                file_path = output / item["path"]
                archive.write(file_path, item["path"])
            archive.write(manifest_path, manifest_path.name)
        with zipfile.ZipFile(archive_path) as archive:
            if archive.testzip() is not None:
                raise error_cls("software delivery ZIP CRC verification failed")
        result = {
            "status": "ready_for_human_review", "artifact_validated": True,
            "functional_tests_passed": False, "static_validation": validation,
            "task_id": task_id, "project_directory": str(output),
            "app_file_count": len(app_files), "build_status": state.get("status"),
            "checks": state.get("checks", []), "manifest": str(manifest_path),
            "delivery_zip": str(archive_path),
            "delivery_zip_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
            "published": False, "stdout_tail": stdout[-2000:],
        }
        if isinstance(cycle_id, str):
            record_evolution_cycle_event_fn(
                adapter.database, cycle_id, "completed",
                summary="Craft build reached Ready; app files and delivery ZIP verified",
            )
        return result
    except Exception as exc:
        if isinstance(cycle_id, str):
            record_evolution_cycle_event_fn(
                adapter.database, cycle_id, "failed",
                summary="Craft software build or artifact verification failed: " + type(exc).__name__,
                error_code="software_craft.build_failed",
            )
        raise
