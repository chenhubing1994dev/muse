"""Muse-native adapter contracts for independently replaceable video tools."""
from __future__ import annotations

from typing import Any, Protocol


class VideoAdapter(Protocol):
    """Small capability contract; scheduling and approvals stay in Muse Commander."""

    adapter_id: str

    def detect_available(self, *, language: str = "cantonese") -> dict[str, Any]: ...
    def plan(self, input_video: str, *, job_dir: str, language: str = "cantonese") -> dict[str, Any]: ...
    def execute(self, plan: dict[str, Any], *, output_video: str, approval: dict[str, Any]) -> dict[str, Any]: ...
    def verify(self, input_video: str, output_video: str, *, plan: dict[str, Any]) -> dict[str, Any]: ...
