"""Allow `python -m muse` invocation."""
from __future__ import annotations

from muse.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
