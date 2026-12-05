from __future__ import annotations

import functools
import subprocess
import tempfile
from pathlib import Path

from muse.media import discover_media_tools


@functools.lru_cache(maxsize=32)
def minimal_mp4_bytes(
    *,
    width: int = 832,
    height: int = 480,
    fps: int = 24,
    duration: float = 5.0,
    audio: bool = False,
    hue: int = 0,
) -> bytes:
    """Return a real FFmpeg-generated MP4 fixture, cached by its media parameters."""
    inventory = discover_media_tools()
    tools = {item.tool_id: item.executable for item in inventory.tools}
    ffmpeg = tools.get("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required to generate valid MP4 test fixtures")

    key = f"{width}x{height}_{fps}fps_{duration:.3f}s_{'av' if audio else 'v'}_h{hue}"
    fixture_dir = Path(tempfile.gettempdir()) / "muse-ffmpeg-test-fixtures"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    path = fixture_dir / f"{key.replace('.', 'p')}.mp4"
    if not path.is_file() or path.stat().st_size < 2048:
        video_input = f"testsrc2=size={width}x{height}:rate={fps}:duration={duration:.3f}"
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", video_input,
        ]
        if audio:
            command.extend([
                "-f", "lavfi", "-i",
                f"sine=frequency={440 + (hue % 5) * 55}:sample_rate=48000:duration={duration:.3f}",
                "-map", "0:v:0", "-map", "1:a:0",
            ])
        else:
            command.extend(["-map", "0:v:0", "-an"])
        if hue:
            command.extend(["-vf", f"hue=h={hue}"])
        command.extend([
            "-t", f"{duration:.3f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "30",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        ])
        if audio:
            command.extend(["-c:a", "aac", "-b:a", "48k", "-shortest"])
        command.append(str(path))
        subprocess.run(
            command, check=True, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=240,
        )

    # A successful full decode is part of fixture creation, not inferred from the MP4 header.
    subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path), "-f", "null", "-"],
        check=True, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=240,
    )
    return path.read_bytes()


def write_minimal_mp4(path: str | Path, **kwargs) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(minimal_mp4_bytes(**kwargs))
    return destination
