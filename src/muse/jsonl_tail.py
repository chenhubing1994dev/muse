"""Bounded O(limit) reverse-chunk reader for append-only JSONL logs."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def read_jsonl_tail_dicts(
    path: Path,
    limit: int,
    *,
    newest_first: bool = True,
    chunk_size: int = 65536,
) -> list[dict[str, Any]]:
    """Read up to `limit` valid JSON object lines from the tail of `path`.

    Reads backwards in fixed-size chunks so memory and parse cost stay O(limit)
    regardless of total log length.
    """
    cap = max(1, int(limit))
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("rb") as fh:
            fh.seek(0, 2)
            pos = fh.tell()
            leftover = b""
            while pos > 0 and len(rows) < cap:
                read_len = min(chunk_size, pos)
                pos -= read_len
                fh.seek(pos)
                data = fh.read(read_len) + leftover
                lines = data.splitlines()
                if pos > 0:
                    leftover = lines[0]
                    lines = lines[1:]
                else:
                    leftover = b""
                for raw_bytes in reversed(lines):
                    raw = raw_bytes.decode("utf-8", errors="replace").strip()
                    if not raw:
                        continue
                    try:
                        obj = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(obj, dict):
                        rows.append(obj)
                        if len(rows) >= cap:
                            break
    except OSError:
        return []
    if not newest_first:
        rows.reverse()
    return rows
