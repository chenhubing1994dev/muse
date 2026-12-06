"""Tests for read-only `src-tauri/` Windows packaging preflight audit."""
from __future__ import annotations

import importlib.util
from pathlib import Path


def _load_preflight():
    p = Path(__file__).resolve().parents[1] / "scripts" / "muse_tauri_preflight.py"
    spec = importlib.util.spec_from_file_location("muse_tauri_preflight", p)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tauri_packaging_preflight_reports_real_repo_assets() -> None:
    mod = _load_preflight()
    repo_root = Path(__file__).resolve().parents[1]
    report = mod.audit_tauri_packaging(repo_root)
    assert report["schema"] == "muse.tauri_packaging_preflight.v1"
    assert report["identifier"] == "com.muse.consciousness"
    assert report["checks"]["tauri_conf_ok"] is True
    assert report["checks"]["frontend_dist_ok"] is True
    assert report["checks"]["icons_ok"] is True
    assert report["checks"]["external_bin_ok"] is True
    assert report["checks"]["sidecar_runtime_ok"] is True
    assert report["checks"]["sidecar_runtime_file_count"] > 0
    assert report["bundle_assets_ready"] is True
    assert isinstance(report["missing_prerequisites"], list)
