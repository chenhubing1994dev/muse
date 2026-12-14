"""Muse Phase 38 Studio — 72-Transformations Rare Vitality Spirit Material Soundscape Symphony Album (Multi-Track Stereo WAV Mastering + Offline Zero-CDN Audio-Visual Exhibition Hall HTML/ZIP) & Cultivation Realm Growth Checkpoint Delta SVG.

Adds three sovereign offline capabilities on top of Phases 13–37:
  1. 72-Transformations Rare Vitality Spirit Material Soundscape Symphony Album Mastering Suite
     (`master_spirit_soundscape_album`, `list_spirit_albums`, `read_spirit_album_exhibition_html`,
     `read_spirit_album_audio_data_url`, `render_album_waveform_cover_svg`):
     synthesizes a genuine 3–5 movement 22050Hz 16-bit stereo PCM WAV album from selected built-in
     (`M01`–`M16`) and user-forged (`M17+`) rare vitality spirit materials paired with cross-realm
     72-Transformations skills (`T01`–`T72`), producing individual movement WAVs + a crossfaded
     master compilation (`ALBUM_MASTER.wav`), real RMS/peak acoustic telemetry, a Zero-CDN SVG
     cover & multi-track waveform spectrum, a self-contained offline Audio-Visual Exhibition Hall
     HTML (`EXHIBITION_HALL.html`, with embedded `<audio controls>` + `@media print` sleeve notes),
     and an optional Phase 25 compatible SHA-256 Sovereign Archive ZIP (`albzip_...zip`, strictly
     `zero_cdn=True`, `secret_free=True`, `offline_export_only=True`, `+95` spirit_power,
     `+35 XP` on `T31`, Agent Track only).
  2. Cultivation Realm Growth Checkpoint & Before->After Delta SVG (`record_realm_growth_checkpoint`,
     `list_realm_growth_checkpoints`, `build_realm_checkpoint_hub`, `render_realm_delta_svg`):
     captures timestamped progression milestones (`spirit_power`, `awakened_skills`, `total_xp`,
     custom `M17+` materials, custom combos, templates, albums, health score) and renders a
     Zero-CDN progression delta bar chart SVG (`+55` spirit_power, `+20 XP` on `T55`, Agent Track only).
  3. Offline Zero-CDN Grimoire HTML Section 23 (`render_phase38_grimoire_section23_html`).
"""

from __future__ import annotations

import base64
import hashlib
import html as _html
import io
import json
import math
import re
import struct
import time
import uuid
import wave
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_SAMPLE_RATE = 22050
_VALID_ALBUM_STYLES: dict[str, tuple[str, tuple[float, ...]]] = {
    "vitality_symphony": ("生机交响·五声灵潮", (1.0, 1.125, 1.25, 1.5, 1.667, 2.0)),
    "astral_meditation": ("星穹观想·静谧空灵", (1.0, 1.25, 1.5, 1.875, 2.0)),
    "dawn_awakening": ("破晓启灵·昂扬跃迁", (1.0, 1.125, 1.333, 1.5, 1.778, 2.0)),
}
_URL_RE = re.compile(r"https?://[^\s\"'<>()]+", re.IGNORECASE)
_SVG_NS_PREFIXES: tuple[str, ...] = (
    "http://www.w3.org/2000/svg",
    "https://www.w3.org/2000/svg",
    "http://www.w3.org/1999/xlink",
    "https://www.w3.org/1999/xlink",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _albums_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "spirit_soundscape_albums.jsonl"


def _checkpoints_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "realm_growth_checkpoints.jsonl"


def _find_non_svg_urls(html_text: str) -> list[str]:
    bad: list[str] = []
    for m in _URL_RE.findall(html_text or ""):
        low = m.lower()
        if any(low.startswith(pref) for pref in _SVG_NS_PREFIXES):
            continue
        bad.append(m[:120])
    return bad


def _synthesize_movement_pcm(
    base_freq: float,
    ratios: tuple[float, ...],
    duration_s: float,
    phase_seed: int,
) -> tuple[Any, float, float, list[float]]:
    """Synthesize one stereo 22050Hz movement with vitality overtones and return (frames, rms_dbfs, peak, envelope_bins)."""
    n_samples = max(2205, int(_SAMPLE_RATE * duration_s))
    fade_n = max(1, int(_SAMPLE_RATE * 0.14))
    bins_count = 32
    bin_size = max(1, n_samples // bins_count)
    f0 = max(180.0, min(920.0, float(base_freq or 432.0)))
    r_len = len(ratios)
    seg_len = max(1, n_samples // r_len)
    twopi = 2.0 * math.pi

    try:
        from muse.fascon_core import synth_movement_pcm16_fascon

        native_mv = synth_movement_pcm16_fascon(
            n_samples, _SAMPLE_RATE, f0, ratios, phase_seed, fade_n
        )
        if native_mv is not None:
            return native_mv
    except Exception:
        pass

    try:
        import numpy as np  # type: ignore

        i_arr = np.arange(n_samples, dtype=np.int64)
        t = i_arr.astype(np.float64) / float(_SAMPLE_RATE)
        seg = np.minimum(r_len - 1, i_arr // seg_len)
        ratio_lut = np.asarray(ratios, dtype=np.float64)
        freq = f0 * ratio_lut[(seg + phase_seed) % r_len]

        env = np.ones(n_samples, dtype=np.float64)
        if fade_n > 0:
            fi = min(fade_n, n_samples)
            env[:fi] = i_arr[:fi] / float(fade_n)
            tail_mask = i_arr > (n_samples - fade_n)
            env[tail_mask] = np.maximum(0.0, (n_samples - i_arr[tail_mask]) / float(fade_n))

        breath = 0.84 + 0.16 * np.sin(twopi * 0.65 * t + phase_seed)
        mod = env * breath
        l_sig = (
            0.48 * np.sin(twopi * freq * t)
            + 0.24 * np.sin(twopi * (freq * 1.5) * t + 0.3)
            + 0.14 * np.sin(twopi * (f0 * 0.5) * t)
        ) * mod
        r_sig = (
            0.48 * np.sin(twopi * (freq * 1.0025) * t + 0.18)
            + 0.24 * np.sin(twopi * (freq * 1.5) * t + 0.65)
            + 0.14 * np.sin(twopi * (f0 * 0.5) * t + 0.12)
        ) * mod
        l_clamped = np.clip(l_sig, -0.92, 0.92)
        r_clamped = np.clip(r_sig, -0.92, 0.92)
        amp = np.maximum(np.abs(l_clamped), np.abs(r_clamped))
        peak_val = float(np.max(amp))
        sq_sum = float(np.sum(0.5 * (l_clamped * l_clamped + r_clamped * r_clamped)))

        b_idx = np.minimum(bins_count - 1, i_arr // bin_size)
        env_arr = np.zeros(bins_count, dtype=np.float64)
        np.maximum.at(env_arr, b_idx, amp)
        env_bins = [round(float(x), 3) for x in env_arr]

        stereo = np.empty((n_samples, 2), dtype="<i2")
        stereo[:, 0] = (l_clamped * 32767.0).astype("<i2")
        stereo[:, 1] = (r_clamped * 32767.0).astype("<i2")
        rms = math.sqrt(sq_sum / max(1, n_samples))
        rms_dbfs = round(20.0 * math.log10(max(1e-6, rms)), 2)
        return stereo, rms_dbfs, round(peak_val, 3), env_bins
    except Exception:
        pass

    frames: list[tuple[int, int]] = []
    sq_sum = 0.0
    peak_val = 0.0
    env_bins: list[float] = [0.0] * bins_count

    for i in range(n_samples):
        t = i / _SAMPLE_RATE
        seg = min(r_len - 1, i // seg_len)
        ratio = ratios[(seg + phase_seed) % r_len]
        freq = f0 * ratio
        env = 1.0
        if i < fade_n:
            env = i / fade_n
        elif i > n_samples - fade_n:
            env = max(0.0, (n_samples - i) / fade_n)
        # Gentle vitality breathing LFO + pentatonic shimmer overtone
        breath = 0.84 + 0.16 * math.sin(twopi * 0.65 * t + phase_seed)
        l_sig = (
            0.48 * math.sin(twopi * freq * t)
            + 0.24 * math.sin(twopi * (freq * 1.5) * t + 0.3)
            + 0.14 * math.sin(twopi * (f0 * 0.5) * t)
        ) * env * breath
        r_sig = (
            0.48 * math.sin(twopi * (freq * 1.0025) * t + 0.18)
            + 0.24 * math.sin(twopi * (freq * 1.5) * t + 0.65)
            + 0.14 * math.sin(twopi * (f0 * 0.5) * t + 0.12)
        ) * env * breath
        l_clamped = max(-0.92, min(0.92, l_sig))
        r_clamped = max(-0.92, min(0.92, r_sig))
        amp = max(abs(l_clamped), abs(r_clamped))
        if amp > peak_val:
            peak_val = amp
        sq_sum += 0.5 * (l_clamped * l_clamped + r_clamped * r_clamped)
        b_idx = min(bins_count - 1, i // bin_size)
        if amp > env_bins[b_idx]:
            env_bins[b_idx] = round(amp, 3)
        frames.append((int(l_clamped * 32767), int(r_clamped * 32767)))

    rms = math.sqrt(sq_sum / max(1, n_samples))
    rms_dbfs = round(20.0 * math.log10(max(1e-6, rms)), 2)
    return frames, rms_dbfs, round(peak_val, 3), env_bins


def _encode_stereo_wav(frames: Any) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(_SAMPLE_RATE)
        if hasattr(frames, "astype") and hasattr(frames, "tobytes"):
            wf.writeframes(frames.astype("<i2", copy=False).tobytes())
        else:
            try:
                import numpy as np  # type: ignore

                wf.writeframes(np.asarray(frames, dtype="<i2").tobytes())
            except Exception:
                packed = bytearray(len(frames) * 4)
                for idx, (lv, rv) in enumerate(frames):
                    struct.pack_into("<hh", packed, idx * 4, lv, rv)
                wf.writeframes(bytes(packed))
    return buf.getvalue()


def render_album_waveform_cover_svg(
    title: str,
    style_label: str,
    tracks: list[dict[str, Any]],
) -> str:
    """Render an offline Zero-CDN Multi-Track Album Cover & Waveform Spectrum SVG."""
    w = 640
    h = 228
    track_bars: list[str] = []
    colors = ("#38e8d4", "#f5c542", "#c084fc", "#60a5fa", "#ff6b8b")
    for idx, tr in enumerate(tracks[:5]):
        y_base = 76 + idx * 28
        col = colors[idx % len(colors)]
        label = f"0{idx + 1} {tr.get('material_code', '')} {tr.get('material_name', '')} × {tr.get('skill_code', '')}"
        bins = tr.get("envelope_bins") or [0.4] * 16
        bars: list[str] = []
        for bi, val in enumerate(bins[:24]):
            bx = 248 + bi * 14
            bh = max(3, int(float(val) * 18))
            by = y_base - bh // 2
            bars.append(f'<rect x="{bx}" y="{by}" width="9" height="{bh}" rx="3" fill="{col}" opacity="0.88" />')
        track_bars.append(
            f'<text x="20" y="{y_base + 4}" fill="#f3efe6" font-size="11.5" font-weight="600">{_html.escape(label[:26])}</text>'
            f'{"".join(bars)}'
            f'<text x="620" y="{y_base + 4}" text-anchor="end" fill="#9ca3af" font-size="10.5">{int(tr.get("base_freq_hz") or 432)}Hz</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="72变珍稀灵材声景交响专辑母带频谱封面">'
        '<defs><linearGradient id="albBg" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0%" stop-color="#0b101c" /><stop offset="100%" stop-color="#171326" />'
        "</linearGradient></defs>"
        f'<rect x="0" y="0" width="{w}" height="{h}" rx="14" fill="url(#albBg)" stroke="rgba(245,197,66,0.38)" stroke-width="1.2" />'
        f'<text x="20" y="28" fill="#f5c542" font-size="14" font-weight="700">{_html.escape(title[:42])}</text>'
        f'<text x="620" y="28" text-anchor="end" fill="#38e8d4" font-size="11">{_html.escape(style_label)} · 22050Hz 16-bit Stereo</text>'
        f'<text x="20" y="47" fill="#9ca3af" font-size="10.5">多轨珍稀生机灵材 × 72 变神通母带连播专辑（Zero-CDN 离线声景频谱）</text>'
        f'{"".join(track_bars)}'
        f'<text x="20" y="{h - 12}" fill="#9ca3af" font-size="10">Muse Sovereign Soundscape Mastering · zero_cdn=True · secret_free=True · SHA-256 Verified</text>'
        "</svg>"
    )


def list_spirit_albums(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent mastered spirit soundscape symphony albums (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_albums_log_path(ws), limit=max(1, min(40, int(limit or 12))))


def read_spirit_album_exhibition_html(workspace_root: str | Path, *, album_id: str = "") -> dict[str, Any]:
    """Read a mastered album's Zero-CDN interactive Audio-Visual Exhibition Hall HTML (read-only)."""
    ws = Path(workspace_root).resolve()
    albums = list_spirit_albums(ws, limit=30)
    target: dict[str, Any] | None = None
    aid = str(album_id or "").strip()
    if aid:
        for row in albums:
            if str(row.get("album_id") or "") == aid:
                target = row
                break
    elif albums:
        target = albums[0]

    if target is None:
        return {
            "ok": False,
            "error": "尚未灌录灵材声景交响专辑，请先一键合成多轨母带专辑。",
            "album": None,
            "html": "",
            "zero_cdn": True,
            "printable": True,
        }
    rel = str(target.get("exhibition_html_rel_path") or "")
    fpath = (ws / rel).resolve() if rel else Path("")
    if not rel or not fpath.is_file():
        return {
            "ok": False,
            "error": f"展映台 HTML 文件不存在：{rel or target.get('album_id')}",
            "album": target,
            "html": "",
            "zero_cdn": True,
            "printable": True,
        }
    html_text = fpath.read_text(encoding="utf-8")
    return {
        "ok": True,
        "album": target,
        "html": html_text,
        "zero_cdn": len(_find_non_svg_urls(html_text)) == 0,
        "printable": True,
    }


def read_spirit_album_audio_data_url(workspace_root: str | Path, *, album_id: str = "") -> dict[str, Any]:
    """Return a mastered album's stereo WAV as a base64 audio/wav data URL for in-app playback (read-only)."""
    ws = Path(workspace_root).resolve()
    albums = list_spirit_albums(ws, limit=30)
    target: dict[str, Any] | None = None
    aid = str(album_id or "").strip()
    if aid:
        for row in albums:
            if str(row.get("album_id") or "") == aid:
                target = row
                break
    elif albums:
        target = albums[0]

    if target is None:
        return {"ok": False, "error": "未找到可播放的灵材声景专辑母带 WAV。"}
    rel = str(target.get("master_wav_rel_path") or "")
    fpath = (ws / rel).resolve() if rel else Path("")
    if not rel or not fpath.is_file():
        return {"ok": False, "error": f"母带 WAV 文件不存在：{rel}"}
    raw = fpath.read_bytes()
    b64 = base64.b64encode(raw).decode("ascii")
    return {
        "ok": True,
        "album_id": target.get("album_id"),
        "title": target.get("title"),
        "duration_secs": target.get("total_duration_secs"),
        "sha256": _sha256_bytes(raw),
        "bytes": len(raw),
        "data_url": f"data:audio/wav;base64,{b64}",
    }


def master_spirit_soundscape_album(
    workspace_root: str | Path,
    *,
    title: str = "",
    tracks_count: int = 4,
    style: str = "vitality_symphony",
    pack_zip: bool = True,
) -> dict[str, Any]:
    """Synthesize a 3–5 movement stereo WAV spirit material soundscape symphony album + Zero-CDN Exhibition Hall HTML + SHA-256 ZIP."""
    from muse.soul_72_transformations import (
        SEVENTY_TWO_TRANSFORMATIONS,
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        _skills_root,
        compute_cultivation_realm_state,
    )

    t0 = time.perf_counter()
    ws = Path(workspace_root).resolve()
    n_tracks = max(3, min(5, int(tracks_count or 4)))
    style_key = str(style or "vitality_symphony").strip().lower()
    if style_key not in _VALID_ALBUM_STYLES:
        style_key = "vitality_symphony"
    style_label, ratios = _VALID_ALBUM_STYLES[style_key]

    realm_state = compute_cultivation_realm_state(ws)
    cur_realm = realm_state.get("current_realm") or {}
    active_tide = realm_state.get("active_tide") or {}
    tide_name = str(active_tide.get("name") or "春木生机灵潮")
    tide_element = str(active_tide.get("element") or "木")
    realm_name = str(cur_realm.get("name") or "凡尘启灵")

    all_mats = [m for m in (realm_state.get("materials") or []) if isinstance(m, dict)]
    custom_mats = [m for m in all_mats if m.get("custom")]
    builtin_mats = [m for m in all_mats if not m.get("custom")]
    picked_mats = (custom_mats + builtin_mats)[:n_tracks]

    album_id = f"album_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    album_title = str(title or "").strip()[:80] or f"灵境生机声景交响专辑 · {tide_name}"
    album_dir = (_skills_root(ws) / "spirit_albums" / album_id).resolve()
    album_dir.mkdir(parents=True, exist_ok=True)

    # Pair each selected material with a cross-realm 72-Transformations skill
    skill_stride = max(1, len(SEVENTY_TWO_TRANSFORMATIONS) // n_tracks)
    track_receipts: list[dict[str, Any]] = []
    master_frames: Any = None
    payload_zip_files: list[tuple[str, bytes]] = []
    per_track_dur = 1.6

    for idx, mat in enumerate(picked_mats):
        skill = SEVENTY_TWO_TRANSFORMATIONS[(idx * skill_stride + 4) % len(SEVENTY_TWO_TRANSFORMATIONS)]
        base_hz = float(mat.get("sound_freq_hz") or mat.get("base_freq_hz") or (396 + idx * 36))
        frames, rms_db, peak_v, env_bins = _synthesize_movement_pcm(base_hz, ratios, per_track_dur, idx + 1)
        wav_bytes = _encode_stereo_wav(frames)
        t_fname = f"track_{idx + 1:02d}_{str(mat.get('code') or f'M{idx+1:02d}').lower()}.wav"
        t_path = (album_dir / t_fname).resolve()
        t_path.write_bytes(wav_bytes)
        payload_zip_files.append((f"tracks/{t_fname}", wav_bytes))

        # Crossfade join into ALBUM_MASTER.wav (0.12s overlap)
        xfade = int(_SAMPLE_RATE * 0.12)
        if hasattr(frames, "shape"):
            import numpy as np  # type: ignore

            if master_frames is None:
                master_frames = frames.copy()
            else:
                overlap = min(xfade, int(master_frames.shape[0]), int(frames.shape[0]))
                if overlap > 0:
                    w_in = (np.arange(overlap, dtype=np.float64) / float(overlap))[:, None]
                    w_out = 1.0 - w_in
                    blended = np.clip(
                        master_frames[-overlap:].astype(np.float64) * w_out + frames[:overlap].astype(np.float64) * w_in,
                        -32767.0,
                        32767.0,
                    ).astype("<i2")
                    master_frames[-overlap:] = blended
                master_frames = np.concatenate([master_frames, frames[overlap:]], axis=0)
        else:
            if master_frames is None:
                master_frames = list(frames)
            else:
                overlap = min(xfade, len(master_frames), len(frames))
                for k in range(overlap):
                    w_out = 1.0 - (k / max(1, overlap))
                    w_in = k / max(1, overlap)
                    ol, orr = master_frames[-overlap + k]
                    nl, nr = frames[k]
                    ml = max(-32767, min(32767, int(ol * w_out + nl * w_in)))
                    mr = max(-32767, min(32767, int(orr * w_out + nr * w_in)))
                    master_frames[-overlap + k] = (ml, mr)
                master_frames.extend(frames[overlap:])

        palette = str(mat.get("palette") or mat.get("aura_color") or "#38e8d4")
        hex_m = re.search(r"#[0-9a-fA-F]{6}", palette)
        swatch = hex_m.group(0) if hex_m else "#38e8d4"
        track_receipts.append(
            {
                "track_no": idx + 1,
                "filename": t_fname,
                "rel_path": t_path.relative_to(ws).as_posix(),
                "material_code": str(mat.get("code") or f"M{idx+1:02d}"),
                "material_name": str(mat.get("name") or "珍稀生机灵材"),
                "material_element": str(mat.get("element") or tide_element),
                "custom_material": bool(mat.get("custom")),
                "swatch": swatch,
                "skill_code": str(skill["code"]),
                "skill_name": str(skill["name"]),
                "skill_realm": str(skill["realm"]),
                "base_freq_hz": round(base_hz, 1),
                "duration_secs": per_track_dur,
                "rms_dbfs": rms_db,
                "peak_amplitude": peak_v,
                "wav_bytes": len(wav_bytes),
                "wav_sha256": _sha256_bytes(wav_bytes),
                "envelope_bins": env_bins,
            }
        )

    if master_frames is None:
        master_frames = []
    master_wav_bytes = _encode_stereo_wav(master_frames)
    master_wav_path = (album_dir / "ALBUM_MASTER.wav").resolve()
    master_wav_path.write_bytes(master_wav_bytes)
    master_sha = _sha256_bytes(master_wav_bytes)
    total_dur = round(len(master_frames) / _SAMPLE_RATE, 2)
    payload_zip_files.append(("ALBUM_MASTER.wav", master_wav_bytes))

    cover_svg = render_album_waveform_cover_svg(album_title, style_label, track_receipts)
    cover_svg_bytes = cover_svg.encode("utf-8")
    cover_svg_path = (album_dir / "album_cover_wave.svg").resolve()
    cover_svg_path.write_bytes(cover_svg_bytes)
    payload_zip_files.append(("album_cover_wave.svg", cover_svg_bytes))

    # Build Zero-CDN Interactive Audio-Visual Exhibition Hall HTML with embedded master WAV data URI
    master_b64 = base64.b64encode(master_wav_bytes).decode("ascii")
    track_rows_html: list[str] = []
    for tr in track_receipts:
        badge = "自炼 M17+" if tr["custom_material"] else "典藏灵材"
        track_rows_html.append(
            "<tr>"
            f"<td><code>0{tr['track_no']}</code></td>"
            f"<td><span class='sw' style='background:{tr['swatch']};'></span><strong>{_html.escape(tr['material_code'])} · {_html.escape(tr['material_name'])}</strong> <small>({badge} · {_html.escape(tr['material_element'])}脉)</small></td>"
            f"<td><code>{_html.escape(tr['skill_code'])}</code> {_html.escape(tr['skill_name'])}</td>"
            f"<td>{tr['base_freq_hz']} Hz</td>"
            f"<td>{tr['rms_dbfs']} dBFS / Peak {tr['peak_amplitude']}</td>"
            f"<td><code>{tr['wav_sha256'][:12]}…</code></td>"
            "</tr>"
        )

    esc_title = _html.escape(album_title)
    exhibition_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{esc_title} · 离线灵境音画展映台</title>
<style>
  :root {{ --bg:#090d16; --card:#121826; --line:rgba(245,197,66,.28); --gold:#f5c542; --cyan:#38e8d4; --text:#f4f0e8; --dim:#9ca3af; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; padding:24px; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; background:var(--bg); color:var(--text); line-height:1.55; }}
  main {{ max-width:980px; margin:0 auto; }}
  .head {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:flex-end; gap:12px; border-bottom:2px solid var(--line); padding-bottom:14px; margin-bottom:16px; }}
  h1 {{ margin:0; font-size:22px; color:var(--gold); }}
  h2 {{ margin:18px 0 8px; font-size:15px; color:var(--cyan); border-left:3px solid var(--gold); padding-left:8px; }}
  .pills {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:8px; }}
  .pill {{ font-size:11.5px; padding:3px 9px; border-radius:999px; border:1px solid var(--line); background:rgba(245,197,66,.09); color:var(--gold); }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px; margin-bottom:14px; }}
  .svg-wrap svg {{ width:100%; height:auto; display:block; border-radius:10px; }}
  audio {{ width:100%; margin-top:6px; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th, td {{ text-align:left; padding:8px; border-bottom:1px solid rgba(255,255,255,.09); }}
  th {{ color:var(--gold); background:rgba(245,197,66,.06); }}
  code {{ font-family:ui-monospace,Consolas,monospace; color:var(--cyan); font-size:11.5px; }}
  .sw {{ display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:6px; vertical-align:middle; border:1px solid rgba(255,255,255,.4); }}
  .btn {{ padding:6px 13px; border-radius:8px; border:1px solid var(--gold); background:rgba(245,197,66,.16); color:var(--gold); cursor:pointer; font-weight:600; }}
  footer {{ margin-top:16px; padding-top:10px; border-top:1px solid var(--line); display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; font-size:11px; color:var(--dim); }}
  @media print {{
    body {{ background:#ffffff; color:#111827; padding:0; }}
    .card {{ background:#ffffff; border:1px solid #d1d5db; }}
    .btn, audio {{ display:none; }}
  }}
</style>
</head>
<body>
<main>
  <div class="head">
    <div>
      <h1>{esc_title}</h1>
      <div class="pills">
        <span class="pill">专辑编号 {album_id}</span>
        <span class="pill">{_html.escape(style_label)}</span>
        <span class="pill">{len(track_receipts)} 乐章连播 · {total_dur}s · 22050Hz Stereo</span>
        <span class="pill">灵境 {_html.escape(realm_name)} · 当令 {_html.escape(tide_name)}</span>
        <span class="pill">zero_cdn=True · secret_free=True</span>
      </div>
    </div>
    <button type="button" class="btn" onclick="window.print()">打印专辑内页 / PDF</button>
  </div>

  <h2>一、多轨母带连播试听（离线内嵌立体声 WAV）</h2>
  <div class="card">
    <div style="font-size:12px;color:#9ca3af;">母带 SHA-256：<code>{master_sha}</code>（{len(master_wav_bytes)} B）</div>
    <audio controls preload="metadata" src="data:audio/wav;base64,{master_b64}"></audio>
  </div>

  <h2>二、灵材声景频谱封面（零外链矢量 SVG）</h2>
  <div class="card svg-wrap">{cover_svg}</div>

  <h2>三、乐章曲目表 · 珍稀生机灵材 × 72 变神通配伍</h2>
  <div class="card">
    <table>
      <thead>
        <tr><th>轨</th><th>珍稀灵材</th><th>共振 72 变</th><th>基频</th><th>声学遥测</th><th>分轨 SHA-256</th></tr>
      </thead>
      <tbody>{"".join(track_rows_html)}</tbody>
    </table>
  </div>

  <footer>
    <span>Muse Sovereign Offline Spirit Album Exhibition · {album_id}</span>
    <span>zero_cdn=True · secret_free=True · offline_export_only=True</span>
  </footer>
</main>
</body>
</html>
"""
    if _find_non_svg_urls(exhibition_html):
        raise ValueError("exhibition html violated zero_cdn rule")

    ex_bytes = exhibition_html.encode("utf-8")
    ex_path = (album_dir / "EXHIBITION_HALL.html").resolve()
    ex_path.write_bytes(ex_bytes)
    latest_ex = (_skills_root(ws) / "spirit_albums" / "latest_exhibition.html").resolve()
    latest_ex.write_bytes(ex_bytes)
    payload_zip_files.append(("EXHIBITION_HALL.html", ex_bytes))

    md_lines = [
        f"# {album_title}",
        "",
        f"- **专辑编号**: `{album_id}`",
        f"- **风格**: `{style_label}`（`{style_key}`）",
        f"- **母带规格**: `22050Hz 16-bit Stereo PCM` · `{total_dur}s` · `{len(master_wav_bytes)}` B · SHA-256 `{master_sha}`",
        "",
        "| 轨 | 灵材 | 72 变神通 | 基频 | 响度 | 分轨 SHA-256 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for tr in track_receipts:
        md_lines.append(
            f"| 0{tr['track_no']} | {tr['material_code']} {tr['material_name']} | {tr['skill_code']} {tr['skill_name']} "
            f"| {tr['base_freq_hz']}Hz | {tr['rms_dbfs']} dBFS | `{tr['wav_sha256'][:16]}` |"
        )
    md_bytes = ("\n".join(md_lines) + "\n").encode("utf-8")
    md_path = (album_dir / "ALBUM_LINER_NOTES.md").resolve()
    md_path.write_bytes(md_bytes)
    payload_zip_files.append(("ALBUM_LINER_NOTES.md", md_bytes))

    zip_id = ""
    zip_rel_path = ""
    zip_sha = ""
    zip_size = 0
    zip_files_count = 0
    if pack_zip:
        zip_id = f"albzip_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        zdir = (_skills_root(ws) / "release_zips").resolve()
        zdir.mkdir(parents=True, exist_ok=True)
        zpath = (zdir / f"{zip_id}.zip").resolve()
        entries = [
            {"arcname": arc, "bytes": len(blob), "sha256": _sha256_bytes(blob)}
            for arc, blob in payload_zip_files
        ]
        rel_manifest = {
            "schema_version": "muse_spirit_album_zip_manifest_v1",
            "zip_id": zip_id,
            "source_kind": "spirit_soundscape_album",
            "source_id": album_id,
            "created_at": _now_iso(),
            "secret_free": True,
            "zero_cdn": True,
            "offline_export_only": True,
            "files_count": len(entries) + 1,
            "entries": entries,
        }
        rman_bytes = json.dumps(rel_manifest, ensure_ascii=False, indent=2).encode("utf-8")
        with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for arc, blob in payload_zip_files:
                zf.writestr(arc, blob)
            zf.writestr("RELEASE_MANIFEST.json", rman_bytes)
        zblob = zpath.read_bytes()
        zip_rel_path = zpath.relative_to(ws).as_posix()
        zip_sha = _sha256_bytes(zblob)
        zip_size = len(zblob)
        zip_files_count = len(payload_zip_files) + 1

    # Strip verbose envelope_bins before logging receipt
    compact_tracks = [{k: v for k, v in tr.items() if k != "envelope_bins"} for tr in track_receipts]
    receipt: dict[str, Any] = {
        "schema_version": "muse_72_spirit_album_v1",
        "album_id": album_id,
        "created_at": _now_iso(),
        "title": album_title,
        "style": style_key,
        "style_label": style_label,
        "tracks_count": len(compact_tracks),
        "tracks": compact_tracks,
        "total_duration_secs": total_dur,
        "master_wav_rel_path": master_wav_path.relative_to(ws).as_posix(),
        "master_wav_bytes": len(master_wav_bytes),
        "master_wav_sha256": master_sha,
        "exhibition_html_rel_path": ex_path.relative_to(ws).as_posix(),
        "exhibition_html_bytes": len(ex_bytes),
        "cover_svg_rel_path": cover_svg_path.relative_to(ws).as_posix(),
        "zip_id": zip_id,
        "zip_rel_path": zip_rel_path,
        "zip_sha256": zip_sha,
        "zip_size_bytes": zip_size,
        "zip_files_count": zip_files_count,
        "zero_cdn": True,
        "secret_free": True,
        "offline_export_only": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    _append_jsonl(_albums_log_path(ws), receipt)
    _bump_mastery(ws, "T31", xp_gain=35)
    _record_agent_episode(
        ws,
        f"Phase 38 灌录 72 变珍稀灵材声景交响专辑：{album_title}（{len(compact_tracks)} 乐章 · {total_dur}s 立体声 WAV · {album_id}）",
        source="soul_72_phase38_studio:master_spirit_soundscape_album",
    )

    return {
        "ok": True,
        "album": receipt,
        "cover_svg": cover_svg,
        "cultivation_realm": compute_cultivation_realm_state(ws),
    }


def list_realm_growth_checkpoints(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent cultivation realm growth checkpoints (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_checkpoints_log_path(ws), limit=max(1, min(40, int(limit or 12))))


def render_realm_delta_svg(checkpoints: list[dict[str, Any]]) -> str:
    """Render an offline Zero-CDN Cultivation Realm Growth Delta SVG comparing oldest vs latest checkpoint."""
    latest = checkpoints[0] if checkpoints else None
    prev = checkpoints[1] if len(checkpoints) >= 2 else latest
    if not latest:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 132" role="img" aria-label="灵境成长里程碑快照">'
            '<rect x="0" y="0" width="600" height="132" rx="12" fill="#0d121d" stroke="rgba(245,197,66,0.3)" />'
            '<text x="20" y="34" fill="#f5c542" font-size="13" font-weight="700">修仙灵境成长里程碑快照 &amp; 增幅对照仪（Zero-CDN）</text>'
            '<text x="20" y="72" fill="#9ca3af" font-size="12">尚未封存成长快照，点击一键封存即可记录灵力、觉醒 72 变、自炼灵材与专辑母带增幅曲线。</text>'
            "</svg>"
        )

    metrics = [
        ("总灵力值", int(latest.get("spirit_power") or 0), int((prev or {}).get("spirit_power") or 0), "#f5c542"),
        ("72 变觉醒", int(latest.get("awakened_skills") or 0), int((prev or {}).get("awakened_skills") or 0), "#38e8d4"),
        ("声景专辑数", int(latest.get("spirit_albums_count") or 0), int((prev or {}).get("spirit_albums_count") or 0), "#c084fc"),
        ("自炼灵材 M17+", int(latest.get("custom_materials_count") or 0), int((prev or {}).get("custom_materials_count") or 0), "#60a5fa"),
    ]
    rows: list[str] = []
    for idx, (lbl, cur_v, old_v, col) in enumerate(metrics):
        y = 54 + idx * 24
        delta = cur_v - old_v
        d_txt = f"+{delta}" if delta >= 0 else str(delta)
        bar_w = max(14, min(280, int(280 * min(1.0, cur_v / max(1, cur_v, 100 if idx == 0 else 10)))))
        rows.append(
            f'<text x="20" y="{y}" fill="#e5e7eb" font-size="11.5" font-weight="600">{_html.escape(lbl)}</text>'
            f'<rect x="132" y="{y - 10}" width="280" height="10" rx="5" fill="#1d2436" />'
            f'<rect x="132" y="{y - 10}" width="{bar_w}" height="10" rx="5" fill="{col}" />'
            f'<text x="580" y="{y}" text-anchor="end" fill="{col}" font-size="11.5" font-weight="700">{cur_v}（较上期 {d_txt}）</text>'
        )
    realm_label = str(latest.get("realm_name") or "凡尘启灵")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 156" role="img" aria-label="灵境成长里程碑快照对照">'
        '<rect x="0" y="0" width="600" height="156" rx="12" fill="#0d121d" stroke="rgba(56,232,212,0.34)" />'
        f'<text x="20" y="25" fill="#f5c542" font-size="13" font-weight="700">修仙灵境成长快照对照 · 当前【{_html.escape(realm_label)}】</text>'
        f'<text x="580" y="25" text-anchor="end" fill="#9ca3af" font-size="10.5">已封存 {len(checkpoints)} 枚快照 · Zero-CDN</text>'
        f'{"".join(rows)}'
        f'<text x="20" y="144" fill="#9ca3af" font-size="10">最新快照：{ _html.escape(str(latest.get("checkpoint_id") or "")) } · 备注：{_html.escape(str(latest.get("note") or "常态封存")[:38])}</text>'
        "</svg>"
    )


def record_realm_growth_checkpoint(
    workspace_root: str | Path,
    *,
    note: str = "",
) -> dict[str, Any]:
    """Capture an immutable Cultivation Realm growth checkpoint and compute delta SVG (Agent Track only)."""
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _record_agent_episode,
        compute_cultivation_realm_state,
    )

    ws = Path(workspace_root).resolve()
    prior = list_realm_growth_checkpoints(ws, limit=20)
    prev = prior[0] if prior else None
    realm_now = compute_cultivation_realm_state(ws)
    cur_realm = realm_now.get("current_realm") or {}
    ckpt_id = f"rckpt_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    clean_note = str(note or "").strip()[:100] or f"阶段封存 · {str(cur_realm.get('name') or '凡尘启灵')}"

    sp = int(realm_now.get("spirit_power") or 0)
    aw = int(realm_now.get("awakened_skills") or 0)
    xp = int(realm_now.get("total_xp") or 0)
    albums_cnt = len(list_spirit_albums(ws, limit=40))
    custom_mats_cnt = int(realm_now.get("custom_materials_count") or 0)

    receipt: dict[str, Any] = {
        "schema_version": "muse_72_realm_checkpoint_v1",
        "checkpoint_id": ckpt_id,
        "created_at": _now_iso(),
        "note": clean_note,
        "realm_name": str(cur_realm.get("name") or "凡尘启灵"),
        "realm_stage": int(cur_realm.get("stage") or 1),
        "spirit_power": sp,
        "spirit_power_delta": sp - int(prev.get("spirit_power") or 0) if prev else sp,
        "awakened_skills": aw,
        "awakened_delta": aw - int(prev.get("awakened_skills") or 0) if prev else aw,
        "total_xp": xp,
        "custom_materials_count": custom_mats_cnt,
        "spirit_albums_count": albums_cnt,
        "secret_free": True,
    }
    _append_jsonl(_checkpoints_log_path(ws), receipt)
    _bump_mastery(ws, "T55", xp_gain=20)
    _record_agent_episode(
        ws,
        f"Phase 38 封存修仙灵境成长里程碑快照：{receipt['realm_name']}（灵力 {sp} · 较上期 {receipt['spirit_power_delta']:+d} · {ckpt_id}）",
        source="soul_72_phase38_studio:record_realm_growth_checkpoint",
    )

    updated = [receipt, *prior][:12]
    svg_text = render_realm_delta_svg(updated)
    return {
        "ok": True,
        "checkpoint": receipt,
        "checkpoints": updated,
        "delta_svg": svg_text,
        "cultivation_realm": compute_cultivation_realm_state(ws),
    }


def build_realm_checkpoint_hub(workspace_root: str | Path, *, limit: int = 8) -> dict[str, Any]:
    """Return latest realm growth checkpoints + Zero-CDN delta SVG (read-only)."""
    ws = Path(workspace_root).resolve()
    ckpts = list_realm_growth_checkpoints(ws, limit=limit)
    return {
        "ok": True,
        "checkpoints_count": len(ckpts),
        "latest_checkpoint": ckpts[0] if ckpts else None,
        "checkpoints": ckpts,
        "delta_svg": render_realm_delta_svg(ckpts),
    }


def render_phase38_grimoire_section23_html(workspace_root: str | Path) -> str:
    """Render Offline Zero-CDN Grimoire HTML Section 23 (strictly escaped, zero external URLs)."""
    ws = Path(workspace_root).resolve()
    albums = list_spirit_albums(ws, limit=6)
    ckpt_hub = build_realm_checkpoint_hub(ws, limit=6)

    album_cards: list[str] = []
    for alb in albums:
        album_cards.append(
            "<div class='skill-card' style='padding:10px;'>"
            f"<div><b>{_html.escape(str(alb.get('title') or alb.get('album_id') or ''))}</b></div>"
            f"<div style='font-size:12px;color:#a8a296;margin-top:4px;'>"
            f"{_html.escape(str(alb.get('style_label') or ''))} · {int(alb.get('tracks_count') or 0)} 乐章 · "
            f"{alb.get('total_duration_secs', 0)}s 立体声 WAV · ZIP {_html.escape(str(alb.get('zip_id') or '无'))}"
            "</div></div>"
        )
    albums_block = (
        f"<div class='radar-grid'>{''.join(album_cards)}</div>"
        if album_cards
        else "<p style='color:#a8a296;font-size:13px;'>尚未灌录珍稀灵材声景交响专辑，可在前端或 CLI `muse soul-72 spirit-album` 一键合成多轨母带 WAV。</p>"
    )

    return (
        "<section style='margin-top:26px;'>"
        "<h2>二十三、72 变珍稀灵材声景交响专辑母带 WAV / 音画展映台 &amp; 灵境成长里程碑快照（Phase 38）</h2>"
        f"<div style='margin-bottom:14px;'>{ckpt_hub['delta_svg']}</div>"
        f"{albums_block}"
        "</section>"
    )
