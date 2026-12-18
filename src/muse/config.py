"""Configuration loading with Python's standard-library TOML parser."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any


def load_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path)
    with config_path.open("rb") as stream:
        data = tomllib.load(stream)

    required_sections = ("app", "memory", "scheduler", "notifications", "tools", "models")
    missing = [section for section in required_sections if section not in data]
    if missing:
        raise ValueError(f"Missing configuration sections: {', '.join(missing)}")
    not_tables = [section for section in required_sections if not isinstance(data[section], dict)]
    if not_tables:
        raise ValueError(f"Configuration sections must be tables: {', '.join(not_tables)}")
    for section, key in (("app", "name"), ("scheduler", "enabled")):
        if key not in data[section]:
            raise ValueError(f"Missing configuration key: [{section}].{key}")
    if not isinstance(data["scheduler"]["enabled"], bool):
        raise ValueError("[scheduler].enabled must be true or false")

    if data["memory"].get("backend") != "sqlite":
        raise ValueError("Only the sqlite memory backend is supported by this scaffold")

    return data


def _platform_profile_suffix(platform_name: str | None = None) -> str | None:
    import sys

    raw = (sys.platform if platform_name is None else platform_name).casefold()
    if raw.startswith("linux"):
        return "linux"
    if raw == "darwin":
        return "darwin"
    if raw.startswith("win"):
        return "windows"
    return None


def resolve_config_profile_path(
    workspace: str | Path,
    base_filename: str,
    *,
    env_var: str | None = None,
    environ: dict[str, str] | None = None,
    platform_name: str | None = None,
) -> Path:
    """Resolve a workspace config file with env override and platform profile fallback.

    Precedence:
      1. Explicit environment variable (`env_var`), resolved relative to workspace when not absolute.
      2. Platform-specific sibling (`config/<stem>.<platform><suffix>`) if it exists.
      3. Default `config/<base_filename>`.
    """
    import os
    from collections.abc import Mapping

    root = Path(workspace)
    env: Mapping[str, str] = os.environ if environ is None else environ
    if env_var:
        override = str(env.get(env_var) or "").strip()
        if override:
            candidate = Path(override)
            return candidate if candidate.is_absolute() else root / candidate

    config_dir = root / "config"
    base_path = Path(base_filename)
    profile = _platform_profile_suffix(platform_name)
    if profile:
        profile_path = config_dir / f"{base_path.stem}.{profile}{base_path.suffix}"
        if profile_path.is_file():
            return profile_path
    return config_dir / base_filename


def resolve_muse_config_path(
    workspace: str | Path,
    *,
    environ: dict[str, str] | None = None,
    platform_name: str | None = None,
) -> Path:
    """Resolve `config/muse.toml` (honors `MUSE_CONFIG_PATH` and `muse.<platform>.toml`)."""
    return resolve_config_profile_path(
        workspace,
        "muse.toml",
        env_var="MUSE_CONFIG_PATH",
        environ=environ,
        platform_name=platform_name,
    )


def resolve_model_runtime_config_path(
    workspace: str | Path,
    *,
    environ: dict[str, str] | None = None,
    platform_name: str | None = None,
) -> Path:
    """Resolve `config/model-runtime.json` (honors `MUSE_MODEL_RUNTIME_CONFIG` and platform profile)."""
    return resolve_config_profile_path(
        workspace,
        "model-runtime.json",
        env_var="MUSE_MODEL_RUNTIME_CONFIG",
        environ=environ,
        platform_name=platform_name,
    )
