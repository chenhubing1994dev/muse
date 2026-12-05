"""Shared, serialization-friendly contracts for Muse video production.

These records describe work; they do not schedule, approve, or execute it.
Muse Commander and the existing TaskQueue remain authoritative.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


def _required(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")


@dataclass(frozen=True)
class Project:
    project_id: str
    title: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _required(self.project_id, "project_id")
        _required(self.title, "title")


@dataclass(frozen=True)
class Episode:
    episode_id: str
    project_id: str
    title: str
    sequence: int
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for key in ("episode_id", "project_id", "title"):
            _required(getattr(self, key), key)
        if self.sequence < 1:
            raise ValueError("episode sequence must be >= 1")


@dataclass(frozen=True)
class Scene:
    scene_id: str
    episode_id: str
    sequence: int
    content: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for key in ("scene_id", "episode_id"):
            _required(getattr(self, key), key)
        if self.sequence < 1:
            raise ValueError("scene sequence must be >= 1")


@dataclass(frozen=True)
class Shot:
    shot_id: str
    scene_id: str
    sequence: int
    recipe: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for key in ("shot_id", "scene_id"):
            _required(getattr(self, key), key)
        if self.sequence < 1:
            raise ValueError("shot sequence must be >= 1")


@dataclass(frozen=True)
class Asset:
    asset_id: str
    kind: str
    path: str
    sha256: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for key in ("asset_id", "kind", "path"):
            _required(getattr(self, key), key)


@dataclass(frozen=True)
class Timeline:
    """Normalized EDL envelope; tracks and events retain editor-specific data."""
    timeline_id: str
    timebase: str
    tracks: tuple[dict[str, Any], ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _required(self.timeline_id, "timeline_id")
        _required(self.timebase, "timebase")


@dataclass(frozen=True)
class QualityReport:
    report_id: str
    passed: bool
    score: float | None = None
    findings: tuple[dict[str, Any], ...] = ()
    measurements: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        _required(self.report_id, "report_id")
        if self.score is not None and not 0 <= self.score <= 100:
            raise ValueError("quality score must be between 0 and 100")


@dataclass(frozen=True)
class ProductRecord:
    product_id: str
    initiative_id: str
    version_id: str
    status: str
    files: dict[str, str] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for key in ("product_id", "initiative_id", "version_id", "status"):
            _required(getattr(self, key), key)


def to_payload(record: Any) -> dict[str, Any]:
    """Convert a contract record into a detached JSON-compatible mapping."""
    if not hasattr(record, "__dataclass_fields__"):
        raise TypeError("record must be a Muse video contract dataclass")
    return asdict(record)
