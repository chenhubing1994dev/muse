"""Read-only Windows packaging preflight audit for `src-tauri/` (Muse desktop release shell)."""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def audit_tauri_packaging(repo_root: str | Path = ".") -> dict[str, Any]:
    root = Path(repo_root).resolve()
    tauri_dir = root / "src-tauri"
    conf_path = tauri_dir / "tauri.conf.json"

    conf: dict[str, Any] = {}
    conf_ok = False
    if conf_path.is_file():
        conf = json.loads(conf_path.read_text(encoding="utf-8"))
        conf_ok = True

    frontend_rel = str(((conf.get("build") or {}).get("frontendDist")) or "")
    frontend_path = (tauri_dir / frontend_rel).resolve() if frontend_rel else None
    frontend_ok = bool(frontend_path and frontend_path.is_dir())

    icons = list((conf.get("bundle") or {}).get("icon") or [])
    icon_checks = {rel: (tauri_dir / rel).is_file() for rel in icons}
    icons_ok = bool(icons) and all(icon_checks.values())

    binaries_dir = tauri_dir / "binaries"
    binary_files = sorted(
        p.name for p in binaries_dir.iterdir() if p.is_file() and p.name != ".gitkeep"
    ) if binaries_dir.is_dir() else []
    external_bin_ok = any(name.startswith("muse-engine") and name.endswith(".exe") for name in binary_files)

    sidecar_dir = tauri_dir / "sidecar-runtime"
    sidecar_file_count = sum(1 for p in sidecar_dir.rglob("*") if p.is_file()) if sidecar_dir.is_dir() else 0
    sidecar_ok = sidecar_file_count > 0

    tools = {
        name: shutil.which(name)
        for name in ("cargo", "rustc", "cargo-tauri", "tauri", "makensis", "wix", "candle", "light")
    }
    cargo_ok = bool(tools["cargo"] and tools["rustc"])
    tauri_cli_ok = bool(tools["cargo-tauri"] or tools["tauri"])
    installer_ok = bool(tools["makensis"] or tools["wix"] or (tools["candle"] and tools["light"]))

    missing_prerequisites: list[str] = []
    if not conf_ok:
        missing_prerequisites.append("src-tauri/tauri.conf.json")
    if not frontend_ok:
        missing_prerequisites.append(f"frontendDist:{frontend_rel or 'unset'}")
    if not icons_ok:
        missing_prerequisites.append("bundle.icon")
    if not external_bin_ok:
        missing_prerequisites.append("src-tauri/binaries/muse-engine*.exe")
    if not sidecar_ok:
        missing_prerequisites.append("src-tauri/sidecar-runtime/*")
    if not cargo_ok:
        missing_prerequisites.append("cargo/rustc")
    if not tauri_cli_ok:
        missing_prerequisites.append("cargo-tauri or tauri CLI")
    if not installer_ok:
        missing_prerequisites.append("NSIS (makensis) or WiX (wix/candle+light)")

    return {
        "schema": "muse.tauri_packaging_preflight.v1",
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "product_name": conf.get("productName"),
        "version": conf.get("version"),
        "identifier": conf.get("identifier"),
        "release_binary_buildable": bool(conf_ok and cargo_ok and frontend_ok),
        "bundle_assets_ready": bool(conf_ok and frontend_ok and icons_ok and external_bin_ok and sidecar_ok),
        "installer_bundle_ready": len(missing_prerequisites) == 0,
        "checks": {
            "tauri_conf_ok": conf_ok,
            "frontend_dist_ok": frontend_ok,
            "icons_ok": icons_ok,
            "icon_files": icon_checks,
            "external_bin_ok": external_bin_ok,
            "binary_files": binary_files,
            "sidecar_runtime_ok": sidecar_ok,
            "sidecar_runtime_file_count": sidecar_file_count,
        },
        "tools": tools,
        "missing_prerequisites": missing_prerequisites,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only Windows packaging preflight audit for src-tauri/")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args(argv)
    report = audit_tauri_packaging(args.repo_root)
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload, encoding="utf-8")
    print(payload)
    return 0 if report["bundle_assets_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
