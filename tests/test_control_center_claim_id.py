"""Regression tests for the unified claim_id validation in control_center_api.py
(2026-12-01, AWS Quick batch 20261201-03).

Pins the fix for the inconsistency between the router's own claim-id pattern
(_CLAIM_ROUTE_ID, used at /api/v1/control/knowledge/claims/<id>/tested-by) and the
looser `_text(payload, "claim_id", 128)` check previously used by xuanshu_dispatch()
and _creation_feedback() -- any 1-128 character non-empty string was accepted there,
strictly wider than the router's own allowlist. Harmless in practice (every lookup is
parameterized), but flagged as an audit-surface inconsistency and now closed via a
single shared `_claim_id()` helper used by both call sites.

Evidence level note: _claim_id() calls no subprocess, so this test runs for real in
any Python 3.11+ interpreter, including this sandbox -- verified directly against the
actual edited file's source before this test file was added.
"""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "src" / "muse" / "control_center_api.py"


def _load_claim_id_validator():
    """Load just _CLAIM_ROUTE_ID, _text() and _claim_id() from control_center_api.py
    by slicing its source text, so this test needs no sandbox/subprocess machinery
    and no other muse.* module (control_center_api.py itself imports several that
    are not needed to exercise this one pure-validation helper)."""
    import re
    from typing import Any  # noqa: F401  (referenced by the sliced _claim_id signature)

    source = SCRIPT_PATH.read_text(encoding="utf-8")
    route_start = source.index('_CLAIM_ROUTE_ID = r"')
    route_end = source.index("\n", route_start)
    text_start = source.index("def _text(")
    text_end = source.index("\ndef _only(")
    claim_start = source.index("def _claim_id(")
    claim_end = source.index("\n\n\ndef _public_task")

    namespace: dict = {"re": re, "Any": Any}
    exec(compile(source[route_start:route_end], str(SCRIPT_PATH), "exec"), namespace)  # noqa: S102
    exec(compile(source[text_start:text_end], str(SCRIPT_PATH), "exec"), namespace)  # noqa: S102
    exec(compile(source[claim_start:claim_end], str(SCRIPT_PATH), "exec"), namespace)  # noqa: S102
    return namespace["_claim_id"]


class ClaimIdValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.claim_id = _load_claim_id_validator()

    def test_characters_outside_the_router_pattern_are_now_rejected(self) -> None:
        """These were silently ACCEPTED by the old _text()-only check."""
        for bad in ("has space", "colon:here", "slash/here", "a" * 200, ""):
            with self.subTest(value=bad):
                with self.assertRaises(ValueError):
                    self.claim_id({"claim_id": bad})

    def test_values_matching_the_router_pattern_are_still_accepted(self) -> None:
        for good in ("abc123_-XYZ", "a" * 128, "node-0123456789abcdef", "1"):
            with self.subTest(value=good):
                self.assertEqual(self.claim_id({"claim_id": good}), good)


if __name__ == "__main__":
    unittest.main()
