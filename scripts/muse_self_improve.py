"""One-command governed CLI for Muse Genesis Evolution X self-improvement.

Runs read-only health radar, Meta Architect structural scanning, capability DNA
audits, and Dashboard Control Center snapshots against a Muse workspace without
ever bypassing human approval gates or modifying PROTECTED_SURFACES.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from muse.capabilities import CapabilityRegistry
from muse.fast_anything_adapter import register_fast_anything_capability
from muse.genesis_advanced_capabilities import MetaArchitectScanner
from muse.genesis_autonomous_planner import GenesisAutonomousPlanner
from muse.genesis_dashboard_service import GenesisDashboardService


def run_self_improve_cycle(
    *,
    workspace: str | Path,
    state_dir: str | Path,
    mode: str = "all",
    max_module_lines: int = 1200,
) -> dict[str, Any]:
    ws = Path(workspace).resolve(strict=True)
    st = Path(state_dir).resolve()
    st.mkdir(parents=True, exist_ok=True)

    # Refresh local capability readiness in isolated state
    with CapabilityRegistry(st / "capabilities.sqlite3") as reg:
        fast_cap = register_fast_anything_capability(reg, workspace=ws)

    result: dict[str, Any] = {
        "workspace": str(ws),
        "state_dir": str(st),
        "mode": mode,
        "fast_anything_status": fast_cap["status"],
    }

    if mode in {"radar", "all"}:
        planner = GenesisAutonomousPlanner(ws, state_root=st)
        result["health_radar"] = planner.observe_health_radar()

    if mode in {"architect", "all"}:
        pkg_dir = ws / "src" / "muse"
        if pkg_dir.is_dir():
            ma = MetaArchitectScanner(pkg_dir, max_module_lines=max_module_lines).scan()
            result["meta_architect"] = {
                "module_count": ma["module_count"],
                "finding_count": ma["finding_count"],
                "unwired_module_count": ma["unwired_module_count"],
                "top_largest_modules": ma["top_largest_modules"][:5],
                "read_only": ma["read_only"],
            }

    if mode in {"dashboard", "all"}:
        dash = GenesisDashboardService(st)
        snap = dash.build_control_center_snapshot()
        result["dashboard_overview"] = snap["overview"]
        result["control"] = snap["control"]

    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Muse governed self-improvement CLI")
    parser.add_argument("--workspace", default=".", help="Path to Muse repo root")
    parser.add_argument(
        "--state-dir",
        default="artifacts/genesis_x/main_self_improve_state",
        help="Isolated SQLite state directory",
    )
    parser.add_argument(
        "--mode",
        choices=("radar", "architect", "dashboard", "all"),
        default="all",
    )
    parser.add_argument("--max-module-lines", type=int, default=1200)
    parser.add_argument("--json", action="store_true", help="Print compact JSON output")
    args = parser.parse_args(argv)

    out = run_self_improve_cycle(
        workspace=args.workspace,
        state_dir=args.state_dir,
        mode=args.mode,
        max_module_lines=args.max_module_lines,
    )
    if args.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
