"""Explicit registry for isolated Muse video capability adapters.

Registration is inert: it never discovers executables, imports plugins, schedules
work, grants approval, or invokes an adapter. Commander owns all dispatch.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class VideoCapabilityAdapter(Protocol):
    adapter_id: str
    version: str
    capabilities: tuple[str, ...]

    def detect(self) -> dict[str, Any]: ...
    def plan(self, request: dict[str, Any]) -> dict[str, Any]: ...
    def run(self, plan: dict[str, Any], *, approval: dict[str, Any], cancel_event: Any = None) -> dict[str, Any]: ...
    def validate(self, result: dict[str, Any]) -> dict[str, Any]: ...
    def cleanup(self, run_id: str) -> None: ...


@dataclass(frozen=True)
class CapabilityDescriptor:
    adapter_id: str
    version: str
    capabilities: tuple[str, ...]
    isolation: str = "external_process"
    fallback_adapter_id: str = "muse-ffmpeg"


class VideoCapabilityRegistry:
    """In-memory registry; persistence remains in existing Muse stores."""

    def __init__(self, *, fallback_adapter_id: str = "muse-ffmpeg") -> None:
        if not fallback_adapter_id.strip():
            raise ValueError("fallback adapter id is required")
        self.fallback_adapter_id = fallback_adapter_id
        self._adapters: dict[str, VideoCapabilityAdapter] = {}

    def register(self, adapter: VideoCapabilityAdapter) -> CapabilityDescriptor:
        adapter_id = getattr(adapter, "adapter_id", None)
        version = getattr(adapter, "version", None)
        capabilities = getattr(adapter, "capabilities", None)
        if not isinstance(adapter_id, str) or not adapter_id.strip():
            raise ValueError("adapter_id is required")
        if not isinstance(version, str) or not version.strip():
            raise ValueError("adapter version is required")
        if not isinstance(capabilities, tuple) or not capabilities or any(
            not isinstance(item, str) or not item.strip() for item in capabilities
        ):
            raise ValueError("adapter capabilities must be a non-empty tuple of names")
        required = ("detect", "plan", "run", "validate", "cleanup")
        if any(not callable(getattr(adapter, name, None)) for name in required):
            raise TypeError("adapter must implement detect/plan/run/validate/cleanup")
        if adapter_id in self._adapters:
            raise ValueError(f"adapter already registered: {adapter_id}")
        self._adapters[adapter_id] = adapter
        return CapabilityDescriptor(adapter_id, version, capabilities,
                                    fallback_adapter_id=self.fallback_adapter_id)

    def get(self, adapter_id: str) -> VideoCapabilityAdapter:
        try:
            return self._adapters[adapter_id]
        except KeyError as exc:
            raise KeyError(f"unknown video adapter: {adapter_id}") from exc

    def health(self) -> dict[str, dict[str, Any]]:
        """Probe only explicitly registered adapters; report errors as degraded."""
        results: dict[str, dict[str, Any]] = {}
        for adapter_id, adapter in self._adapters.items():
            try:
                probe = adapter.detect()
                if not isinstance(probe, dict):
                    raise TypeError("detect() must return a dict")
                results[adapter_id] = {
                    "status": "healthy" if probe.get("available") is True else "degraded",
                    "version": adapter.version,
                    "capabilities": list(adapter.capabilities),
                    "fallback_adapter_id": self.fallback_adapter_id,
                    "probe": probe,
                }
            except Exception as exc:  # health must remain observable when an adapter is down
                results[adapter_id] = {
                    "status": "unavailable", "version": adapter.version,
                    "capabilities": list(adapter.capabilities),
                    "fallback_adapter_id": self.fallback_adapter_id,
                    "error": f"{type(exc).__name__}: {str(exc)[:240]}",
                }
        return results

    def fallback_for(self, adapter_id: str) -> str:
        if adapter_id not in self._adapters:
            raise KeyError(f"unknown video adapter: {adapter_id}")
        return self.fallback_adapter_id
