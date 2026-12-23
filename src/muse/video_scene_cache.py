"""Content-addressed SHA-256 disk cache for Muse One-Click Video acceleration.

Caches three deterministic, pure-function media layers without introducing any
external dependencies or bypassing MuseCommander:
1. ``tts_segments`` — per-segment narration WAVs (and full Cantonese narration WAVs)
   keyed by engine, model fingerprint, language, text, pause, and quality.
2. ``scene_clips`` — rendered per-scene MP4 clips (plus optional PIL plate PNG)
   keyed by resolution, fps, duration, camera move/easing, color grade, and visual content.
3. ``audio_mix`` — mastered EBU R128 mixed_audio.m4a keyed by narration WAV SHA-256,
   SRT SHA-256, BGM source fingerprint, and audio filter version.

All writes are atomic (per-thread temp file + ``os.replace``), all reads verify
stored SHA-256 digests, and cache growth is strictly bounded by LRU eviction.
Any I/O or corruption error degrades gracefully to a cache miss.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from muse.error_journal import record_suppressed_error

CACHE_SCHEMA_VERSION = "muse-video-cache-v1"
DEFAULT_MAX_CACHE_BYTES = 512 * 1024 * 1024  # 512 MiB hard ceiling
DEFAULT_MAX_CACHE_ENTRIES = 512


def _canonical_sha256(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


from muse.hashing import sha256_file


def file_stat_fingerprint(path: Path | None) -> str:
    """Fast, stable fingerprint for large static model/BGM files (name + size + mtime_ns)."""
    if path is None:
        return "none"
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return f"missing:{p.name}"
    return f"{p.name}:{st.st_size}:{st.st_mtime_ns}"


def build_tts_segment_cache_key(
    *,
    engine: str,
    model_fingerprint: str,
    language: str,
    text: str,
    pause_after_ms: int = 240,
    quality: str = "default",
) -> str:
    return _canonical_sha256({
        "schema": CACHE_SCHEMA_VERSION,
        "kind": "tts_segment",
        "engine": str(engine),
        "model_fingerprint": str(model_fingerprint),
        "language": str(language).strip().lower(),
        "text": str(text).strip(),
        "pause_after_ms": int(pause_after_ms),
        "quality": str(quality),
    })


def build_narration_cache_key(
    *,
    engine: str,
    model_fingerprint: str,
    language: str,
    segment_payload: Sequence[Mapping[str, Any]],
    quality: str = "duration_filter",
) -> str:
    return _canonical_sha256({
        "schema": CACHE_SCHEMA_VERSION,
        "kind": "narration_full",
        "engine": str(engine),
        "model_fingerprint": str(model_fingerprint),
        "language": str(language).strip().lower(),
        "segments": [
            {
                "text": str(item.get("text") or "").strip(),
                "pause_after_ms": int(item.get("pause_after_ms", 240)),
            }
            for item in segment_payload
        ],
        "quality": str(quality),
    })


def build_scene_clip_cache_key(
    *,
    source_kind: str,
    width: int,
    height: int,
    fps: int,
    duration_seconds: float,
    frames: int,
    camera_move: str,
    camera_easing: str,
    color_grade: str | None,
    compact_for_ass: bool,
    visual_payload: Mapping[str, Any],
    encoder_preset: str = "veryfast",
    crf: int = 20,
    render_version: str = "atelier_plate_v2_bt709",
) -> str:
    return _canonical_sha256({
        "schema": CACHE_SCHEMA_VERSION,
        "kind": "scene_clip",
        "render_version": str(render_version),
        "source_kind": str(source_kind),
        "width": int(width),
        "height": int(height),
        "fps": int(fps),
        "duration_seconds": round(float(duration_seconds), 3),
        "frames": int(frames),
        "camera_move": str(camera_move),
        "camera_easing": str(camera_easing),
        "color_grade": str(color_grade or "none").strip().lower(),
        "compact_for_ass": bool(compact_for_ass),
        "visual": dict(visual_payload),
        "encoder_preset": str(encoder_preset),
        "crf": int(crf),
    })


def build_audio_mix_cache_key(
    *,
    narration_wav_sha256: str,
    srt_sha256: str,
    bgm_source_kind: str,
    bgm_fingerprint: str,
    bgm_duration: float,
    bgm_style: str = "classic",
    filter_version: str = "hybrid_ducking_v5_2pass_loudnorm",
) -> str:
    return _canonical_sha256({
        "schema": CACHE_SCHEMA_VERSION,
        "kind": "audio_mix",
        "narration_wav_sha256": str(narration_wav_sha256),
        "srt_sha256": str(srt_sha256),
        "bgm_source_kind": str(bgm_source_kind),
        "bgm_fingerprint": str(bgm_fingerprint),
        "bgm_style": str(bgm_style or "classic").strip().lower(),
        "bgm_duration": round(float(bgm_duration), 3),
        "filter_version": str(filter_version),
    })


class ContentHashVideoCache:
    """Thread-safe, bounded, SHA-256 verified disk cache for One-Click Video."""

    def __init__(
        self,
        root_dir: str | Path,
        *,
        enabled: bool = True,
        max_bytes: int = DEFAULT_MAX_CACHE_BYTES,
        max_entries: int = DEFAULT_MAX_CACHE_ENTRIES,
    ) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.enabled = bool(enabled)
        self.max_bytes = max(1024 * 1024, int(max_bytes))
        self.max_entries = max(8, int(max_entries))
        self._lock = threading.Lock()
        self._prune_counter = 0
        self._hits = 0
        self._misses = 0
        self._writes = 0
        self._bytes_saved = 0

    def _entry_paths(self, namespace: str, key: str, primary_ext: str, companion_ext: str | None = None) -> tuple[Path, Path, Path | None]:
        safe_ns = "".join(c for c in namespace if c.isalnum() or c in {"_", "-"}) or "misc"
        shard = self.root_dir / safe_ns / key[:2]
        primary = shard / f"{key}{primary_ext}"
        meta = shard / f"{key}.meta.json"
        companion = (shard / f"{key}.companion{companion_ext}") if companion_ext else None
        return primary, meta, companion

    def get(
        self,
        namespace: str,
        key: str,
        dest_primary: Path,
        *,
        primary_ext: str,
        dest_companion: Path | None = None,
        companion_ext: str | None = None,
    ) -> dict[str, Any] | None:
        """Restore a verified cached artifact to ``dest_primary`` (and optional ``dest_companion``).

        Returns the stored metadata dict on verified hit, or ``None`` on miss/corruption.
        """
        if not self.enabled or not key:
            return None
        primary, meta_path, companion = self._entry_paths(namespace, key, primary_ext, companion_ext)
        if not primary.is_file() or not meta_path.is_file():
            with self._lock:
                self._misses += 1
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if not isinstance(meta, dict) or meta.get("schema") != CACHE_SCHEMA_VERSION:
                return None
            expected_sha = str(meta.get("primary_sha256") or "")
            if not expected_sha or primary.stat().st_size <= 0:
                return None
            if sha256_file(primary) != expected_sha:
                return None

            if dest_companion is not None and companion is not None:
                comp_sha = str(meta.get("companion_sha256") or "")
                if not comp_sha or not companion.is_file() or companion.stat().st_size <= 0:
                    return None
                if sha256_file(companion) != comp_sha:
                    return None

            dest_primary.parent.mkdir(parents=True, exist_ok=True)
            tmp_primary = dest_primary.parent / f".{dest_primary.name}.cachetmp.{os.getpid()}.{threading.get_ident()}"
            shutil.copy2(primary, tmp_primary)
            os.replace(tmp_primary, dest_primary)

            if dest_companion is not None and companion is not None:
                dest_companion.parent.mkdir(parents=True, exist_ok=True)
                tmp_comp = dest_companion.parent / f".{dest_companion.name}.cachetmp.{os.getpid()}.{threading.get_ident()}"
                shutil.copy2(companion, tmp_comp)
                os.replace(tmp_comp, dest_companion)

            now = time.time()
            try:
                os.utime(meta_path, (now, now))
                os.utime(primary, (now, now))
                if companion is not None and companion.is_file():
                    os.utime(companion, (now, now))
            except OSError:
                pass
            saved = int(meta.get("primary_bytes") or 0) + int(meta.get("companion_bytes") or 0)
            with self._lock:
                self._hits += 1
                self._bytes_saved += max(0, saved)
            return dict(meta.get("metadata") or {})
        except Exception as exc:
            record_suppressed_error("video_scene_cache.get", exc, namespace=namespace)
            return None

    def put(
        self,
        namespace: str,
        key: str,
        src_primary: Path,
        *,
        primary_ext: str,
        src_companion: Path | None = None,
        companion_ext: str | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> bool:
        """Atomically store ``src_primary`` (and optional ``src_companion``) under ``(namespace, key)``."""
        if not self.enabled or not key or not src_primary.is_file():
            return False
        try:
            if src_primary.stat().st_size <= 0:
                return False
            primary, meta_path, companion = self._entry_paths(namespace, key, primary_ext, companion_ext)
            primary.parent.mkdir(parents=True, exist_ok=True)
            tid = f"{os.getpid()}.{threading.get_ident()}"

            primary_sha = sha256_file(src_primary)
            tmp_primary = primary.parent / f".{primary.name}.tmp.{tid}"
            shutil.copy2(src_primary, tmp_primary)
            os.replace(tmp_primary, primary)

            companion_sha: str | None = None
            if src_companion is not None and companion is not None and src_companion.is_file() and src_companion.stat().st_size > 0:
                companion_sha = sha256_file(src_companion)
                tmp_comp = companion.parent / f".{companion.name}.tmp.{tid}"
                shutil.copy2(src_companion, tmp_comp)
                os.replace(tmp_comp, companion)

            record = {
                "schema": CACHE_SCHEMA_VERSION,
                "namespace": namespace,
                "key": key,
                "primary_ext": primary_ext,
                "primary_sha256": primary_sha,
                "primary_bytes": primary.stat().st_size,
                "companion_ext": companion_ext if companion_sha else None,
                "companion_sha256": companion_sha,
                "companion_bytes": companion.stat().st_size if (companion_sha and companion is not None and companion.is_file()) else 0,
                "metadata": dict(metadata or {}),
            }
            tmp_meta = meta_path.parent / f".{meta_path.name}.tmp.{tid}"
            tmp_meta.write_text(json.dumps(record, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
            os.replace(tmp_meta, meta_path)

            with self._lock:
                self._writes += 1
                self._prune_counter += 1
                if self._prune_counter % 8 == 0:
                    self._evict_if_needed_locked()
            return True
        except Exception as exc:
            record_suppressed_error("video_scene_cache.put", exc, namespace=namespace)
            return False

    def stats_snapshot(self) -> dict[str, Any]:
        """Return a thread-safe observability snapshot of cache hits/misses/bytes saved."""
        with self._lock:
            hits = self._hits
            misses = self._misses
            writes = self._writes
            bytes_saved = self._bytes_saved
        total = hits + misses
        return {
            "enabled": self.enabled,
            "hits": hits,
            "misses": misses,
            "writes": writes,
            "total_lookups": total,
            "hit_rate": round(hits / total, 4) if total > 0 else 0.0,
            "bytes_saved": bytes_saved,
        }

    def reset_stats(self) -> None:
        """Reset in-memory cache telemetry counters."""
        with self._lock:
            self._hits = 0
            self._misses = 0
            self._writes = 0
            self._bytes_saved = 0

    def _evict_if_needed_locked(self) -> None:
        if not self.root_dir.is_dir():
            return
        entries: list[tuple[float, int, list[Path]]] = []
        total_bytes = 0
        for meta_path in self.root_dir.rglob("*.meta.json"):
            try:
                st = meta_path.stat()
                rec = json.loads(meta_path.read_text(encoding="utf-8"))
                key = str(rec.get("key") or "")
                p_ext = str(rec.get("primary_ext") or "")
                c_ext = rec.get("companion_ext")
                files = [meta_path]
                size = st.st_size
                if key and p_ext:
                    p_file = meta_path.parent / f"{key}{p_ext}"
                    if p_file.is_file():
                        files.append(p_file)
                        size += p_file.stat().st_size
                if key and c_ext:
                    c_file = meta_path.parent / f"{key}.companion{c_ext}"
                    if c_file.is_file():
                        files.append(c_file)
                        size += c_file.stat().st_size
                entries.append((st.st_mtime, size, files))
                total_bytes += size
            except Exception as exc:
                record_suppressed_error("video_scene_cache.evict_scan", exc, meta_path=str(meta_path))
                continue

        if total_bytes <= self.max_bytes and len(entries) <= self.max_entries:
            return

        entries.sort(key=lambda item: item[0])  # oldest mtime first (LRU)
        remaining_count = len(entries)
        for _mtime, size, files in entries:
            if total_bytes <= self.max_bytes and remaining_count <= self.max_entries:
                break
            for path in files:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
            total_bytes = max(0, total_bytes - size)
            remaining_count -= 1
