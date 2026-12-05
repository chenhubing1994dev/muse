from __future__ import annotations

import unittest

from muse.video_capability_registry import VideoCapabilityRegistry
from muse.video_contracts import Episode, Project, QualityReport, Scene, Shot, Timeline, to_payload


class FakeAdapter:
    adapter_id = "isolated-demo"
    version = "1.2.3"
    capabilities = ("timeline", "render")

    def detect(self):
        return {"available": True, "runtime": "subprocess"}

    def plan(self, request):
        return {"request": request}

    def run(self, plan, *, approval):
        return {"plan": plan, "approval": approval}

    def validate(self, result):
        return {"valid": bool(result)}

    def cleanup(self, run_id):
        return None


class BrokenAdapter(FakeAdapter):
    adapter_id = "broken-demo"

    def detect(self):
        raise RuntimeError("worker unavailable")


class VideoContractsTests(unittest.TestCase):
    def test_shared_contracts_serialize_without_creating_storage(self):
        self.assertEqual(to_payload(Project("p1", "Pilot"))["project_id"], "p1")
        self.assertEqual(to_payload(Episode("e1", "p1", "One", 1))["sequence"], 1)
        self.assertEqual(to_payload(Scene("s1", "e1", 1))["scene_id"], "s1")
        self.assertEqual(to_payload(Shot("sh1", "s1", 1))["shot_id"], "sh1")
        self.assertEqual(to_payload(Timeline("t1", "24/1"))["tracks"], ())
        self.assertEqual(to_payload(QualityReport("q1", True, 92.5))["score"], 92.5)

    def test_invalid_contracts_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "episode sequence"):
            Episode("e1", "p1", "One", 0)
        with self.assertRaisesRegex(ValueError, "quality score"):
            QualityReport("q1", False, 101)

    def test_registry_requires_complete_adapter_and_rejects_duplicate(self):
        registry = VideoCapabilityRegistry()
        descriptor = registry.register(FakeAdapter())
        self.assertEqual(descriptor.fallback_adapter_id, "muse-ffmpeg")
        with self.assertRaisesRegex(ValueError, "already registered"):
            registry.register(FakeAdapter())
        with self.assertRaisesRegex(TypeError, "detect/plan/run/validate/cleanup"):
            registry.register(type("Incomplete", (), {"adapter_id": "bad", "version": "1", "capabilities": ("x",)})())

    def test_health_reports_healthy_and_unavailable_with_fallback(self):
        registry = VideoCapabilityRegistry()
        registry.register(FakeAdapter())
        registry.register(BrokenAdapter())
        health = registry.health()
        self.assertEqual(health["isolated-demo"]["status"], "healthy")
        self.assertEqual(health["broken-demo"]["status"], "unavailable")
        self.assertEqual(health["broken-demo"]["fallback_adapter_id"], "muse-ffmpeg")
        self.assertEqual(registry.fallback_for("broken-demo"), "muse-ffmpeg")


if __name__ == "__main__":
    unittest.main()
