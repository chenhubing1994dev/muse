"""Tests for canonical muse.hashing.sha256_file and backwards-compatible re-exports."""
from __future__ import annotations

import hashlib
from pathlib import Path

from muse import (
    herdr_core_release,
    inspiration_ref_repair,
    publish_gate,
    tts_hyperfusion,
    video_human_review,
    video_scene_cache,
)
from muse.hashing import sha256_file


def test_sha256_file_matches_hashlib_and_reexports(tmp_path: Path) -> None:
    payload = b"Muse Genesis Evolution X deterministic payload\n" * 1024
    sample = tmp_path / "sample.bin"
    sample.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()

    assert sha256_file(sample) == expected
    assert sha256_file(str(sample)) == expected

    for mod in (
        herdr_core_release,
        inspiration_ref_repair,
        publish_gate,
        tts_hyperfusion,
        video_human_review,
        video_scene_cache,
    ):
        assert mod.sha256_file is sha256_file
        assert mod.sha256_file(sample) == expected
