from __future__ import annotations

import unittest

from muse.dag_scheduler import (
    CostKind,
    GpuState,
    Plan,
    PlanError,
    PlanStep,
    ResourceKind,
    ResourceSnapshot,
    SkillSpec,
    next_batch,
    validate_plan,
)


def _registry() -> dict[str, SkillSpec]:
    return {
        "script": SkillSpec("script", ResourceKind.CPU, CostKind.LOCAL_FREE),
        "tts": SkillSpec("tts", ResourceKind.IO, CostKind.LOCAL_FREE),
        "fetch": SkillSpec("fetch", ResourceKind.NETWORK, CostKind.LOCAL_FREE),
        "wan_video": SkillSpec("wan_video", ResourceKind.GPU, CostKind.LOCAL_FREE),
        "wan_upscale": SkillSpec("wan_upscale", ResourceKind.GPU, CostKind.LOCAL_FREE),
        "paid_api": SkillSpec("paid_api", ResourceKind.NETWORK, CostKind.CLOUD_PAID),
        "broken": SkillSpec("broken", ResourceKind.CPU, CostKind.LOCAL_FREE, blocked_reason="disabled"),
    }


class DagSchedulerTests(unittest.TestCase):
    def test_validate_plan_returns_sorted_topological_waves(self) -> None:
        plan = Plan(
            plan_id="p1",
            steps=(
                PlanStep("render", "wan_video", depends_on=("tts", "script")),
                PlanStep("tts", "tts", depends_on=("script",)),
                PlanStep("fetch", "fetch"),
                PlanStep("script", "script"),
            ),
        )
        self.assertEqual(
            validate_plan(plan, _registry()),
            [["fetch", "script"], ["tts"], ["render"]],
        )

    def test_validate_plan_rejects_duplicate_key_missing_dep_unknown_and_blocked(self) -> None:
        reg = _registry()
        cases = [
            ("DuplicateKey", Plan("d", (PlanStep("a", "script"), PlanStep("a", "tts")))),
            ("MissingDependency", Plan("m", (PlanStep("a", "script", depends_on=("ghost",)),))),
            ("UnknownSkill", Plan("u", (PlanStep("a", "nope"),))),
            ("SkillBlocked", Plan("b", (PlanStep("a", "broken"),))),
        ]
        for expected_code, plan in cases:
            with self.subTest(expected_code=expected_code):
                with self.assertRaises(PlanError) as ctx:
                    validate_plan(plan, reg)
                self.assertEqual(ctx.exception.code, expected_code)

    def test_validate_plan_detects_cycle(self) -> None:
        plan = Plan(
            plan_id="c",
            steps=(
                PlanStep("a", "script", depends_on=("b",)),
                PlanStep("b", "tts", depends_on=("a",)),
            ),
        )
        with self.assertRaises(PlanError) as ctx:
            validate_plan(plan, _registry())
        self.assertEqual(ctx.exception.code, "Cycle")
        self.assertEqual(ctx.exception.details["nodes"], ["a", "b"])

    def test_next_batch_fails_closed_for_unknown_or_busy_gpu(self) -> None:
        reg = _registry()
        ready = [PlanStep("v1", "wan_video"), PlanStep("c1", "script")]
        self.assertEqual(
            next_batch(ready, reg, ResourceSnapshot(cpu_slots_free=2, gpu=GpuState.UNKNOWN), hard_cap=4),
            ["c1"],
        )
        self.assertEqual(
            next_batch(ready, reg, ResourceSnapshot(cpu_slots_free=2, gpu=GpuState.BUSY), hard_cap=4),
            ["c1"],
        )

    def test_next_batch_serializes_gpu_and_caps_cpu_and_excludes_paid(self) -> None:
        reg = _registry()
        ready = [
            PlanStep("v2", "wan_upscale"),
            PlanStep("v1", "wan_video"),
            PlanStep("p1", "paid_api"),
            PlanStep("c3", "fetch"),
            PlanStep("c2", "tts"),
            PlanStep("c1", "script"),
            PlanStep("x1", "broken"),
        ]
        selected = next_batch(
            ready,
            reg,
            ResourceSnapshot(cpu_slots_free=4, gpu=GpuState.FREE),
            hard_cap=2,
        )
        self.assertEqual(selected, ["c1", "c2", "v1"])

    def test_next_batch_respects_zero_cpu_slots_while_allowing_one_free_gpu(self) -> None:
        reg = _registry()
        ready = [PlanStep("c1", "script"), PlanStep("v1", "wan_video")]
        self.assertEqual(
            next_batch(ready, reg, ResourceSnapshot(cpu_slots_free=0, gpu=GpuState.FREE), hard_cap=4),
            ["v1"],
        )

    def test_commander_planner_fallback_enforces_gpu_serial_and_excludes_paid(self) -> None:
        from unittest import mock
        from muse.commander_planner import schedule_next_batch_with_rust

        ready = [
            {"key": "gpu_2", "skill": "wan_2", "resource": "gpu"},
            {"key": "gpu_1", "skill": "wan_1", "resource": "gpu"},
            {"key": "paid_1", "skill": "cloud", "resource": "network", "cost": "cloud_paid"},
            {"key": "cpu_b", "skill": "tts", "resource": "io"},
            {"key": "cpu_a", "skill": "script", "resource": "cpu"},
        ]
        with mock.patch(
            "muse.rust_skill_bridge.rust_next_batch",
            return_value={"available": False, "ok": False, "error": "rust_cli_unavailable"},
        ):
            unknown_res = schedule_next_batch_with_rust(ready, cpu_slots_free=2, gpu_state="unknown", hard_cap=1)
            free_res = schedule_next_batch_with_rust(ready, cpu_slots_free=2, gpu_state="free", hard_cap=1)

        self.assertEqual(unknown_res["backend"], "python_fallback")
        self.assertEqual(unknown_res["selected"], ["cpu_a"])
        self.assertEqual(free_res["selected"], ["cpu_a", "gpu_1"])

    def test_validate_skill_plan_fallback_rejects_blocked_and_matches_waves(self) -> None:
        from unittest import mock
        from muse.commander_planner import validate_skill_plan_with_rust

        valid = {
            "plan_id": "v1",
            "steps": [
                {"key": "timing", "skill": "skill.storyboard.timing", "depends_on": []},
                {"key": "subs", "skill": "skill.subtitle.timeline", "depends_on": ["timing"]},
            ],
        }
        blocked = {
            "plan_id": "b1",
            "steps": [
                {"key": "bad", "skill": "skill.broken", "depends_on": [], "blocked_reason": "disabled"},
            ],
        }
        with mock.patch("muse.rust_skill_bridge.resolve_rust_skill_cli", return_value=None):
            ok_res = validate_skill_plan_with_rust(valid)
            bad_res = validate_skill_plan_with_rust(blocked)

        self.assertTrue(ok_res["ok"])
        self.assertEqual(ok_res["backend"], "python_fallback")
        self.assertEqual(ok_res["waves"], [["timing"], ["subs"]])
        self.assertFalse(bad_res["ok"])
        self.assertIn("SkillBlocked", bad_res["error"])


if __name__ == "__main__":
    unittest.main()
