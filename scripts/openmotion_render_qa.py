"""CLI entry point for Muse's OpenMotion Studio render QA handoff."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from muse.openmotion_render_qa import main


if __name__ == "__main__":
    raise SystemExit(main())
