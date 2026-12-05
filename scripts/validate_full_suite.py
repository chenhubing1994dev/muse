from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = PROJECT_ROOT / "tests"

sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(TEST_ROOT))
sys.path.insert(0, str(PROJECT_ROOT))

# Reuse the reviewed, isolated astronomy runtime for integration tests only.
# Muse's default Python environment remains free of optional engine dependencies.
POC_VENV = PROJECT_ROOT / "artifacts" / "ziwei-poc-venv"
OPTIONAL_SITE_PACKAGES = [
    POC_VENV / "Lib" / "site-packages",
    *POC_VENV.glob("lib/python*/site-packages"),
]
for site_packages in OPTIONAL_SITE_PACKAGES:
    if site_packages.is_dir() and str(site_packages) not in sys.path:
        sys.path.insert(0, str(site_packages))


def main() -> int:
    """Run the full suite and optionally mirror the text report to a UTF-8 log file.

    G5: PowerShell 5.1's `*>`/`>` redirection writes UTF-16LE and wraps stderr
    lines in NativeCommandError records, which makes `full-suite.log` painful
    to grep or diff. This writes the *same* unittest text output a second
    time, as plain UTF-8, to the path given by --log (default: unset, i.e.
    console-only — callers that still want the old redirection behavior can
    just not pass --log).
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--log",
        type=Path,
        default=None,
        help="Optional path to also write the UTF-8 text report to (e.g. outputs/full-suite.log).",
    )
    parser.add_argument("-v", "--verbosity", type=int, default=1)
    args = parser.parse_args()

    suite = unittest.defaultTestLoader.discover(
        start_dir=str(TEST_ROOT),
        pattern="test*.py",
        top_level_dir=str(TEST_ROOT),
    )

    if args.log is not None:
        args.log.parent.mkdir(parents=True, exist_ok=True)
        with args.log.open("w", encoding="utf-8", newline="\n") as log_fh:
            class _TeeStream:
                def write(self, text: str) -> int:
                    sys.stderr.write(text)
                    return log_fh.write(text)

                def flush(self) -> None:
                    sys.stderr.flush()
                    log_fh.flush()

            result = unittest.TextTestRunner(stream=_TeeStream(), verbosity=args.verbosity).run(suite)
    else:
        result = unittest.TextTestRunner(verbosity=args.verbosity).run(suite)

    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
