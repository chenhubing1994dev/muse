"""faster-whisper / WhisperX word-level timestamp bridge & karaoke ASS emitter.

Supports parsing real Whisper JSON output or deterministic energy-weighted fallback
when Whisper model weights are not installed locally.
"""
from __future__ import annotations

import re
from typing import Any, Mapping, Sequence

_TOKEN_SPLIT_RE = re.compile(r"[A-Za-z0-9]+|[^\sA-Za-z0-9]")


def parse_whisper_word_json(
    payload: Mapping[str, Any],
    *,
    emphasis_tokens: Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    """Normalize faster-whisper / WhisperX JSON segments into unified word tokens."""
    em_set = {str(t).strip() for t in (emphasis_tokens or ()) if str(t).strip()}
    words: list[dict[str, Any]] = []
    raw_words: list[Mapping[str, Any]] = []
    if isinstance(payload.get("word_segments"), list):
        raw_words.extend(w for w in payload["word_segments"] if isinstance(w, Mapping))
    elif isinstance(payload.get("segments"), list):
        for seg in payload["segments"]:
            if isinstance(seg, Mapping) and isinstance(seg.get("words"), list):
                raw_words.extend(w for w in seg["words"] if isinstance(w, Mapping))
    elif isinstance(payload.get("words"), list):
        raw_words.extend(w for w in payload["words"] if isinstance(w, Mapping))

    for w in raw_words:
        txt = str(w.get("word") or w.get("text") or "").strip()
        if not txt:
            continue
        st = float(w.get("start") or 0.0)
        en = max(st + 0.04, float(w.get("end") or (st + 0.12)))
        conf = float(w.get("score") if w.get("score") is not None else w.get("probability", 1.0))
        words.append({
            "word": txt,
            "start": round(st, 3),
            "end": round(en, 3),
            "confidence": round(max(0.0, min(1.0, conf)), 3),
            "emphasis": any(tok in txt or txt in tok for tok in em_set) if em_set else False,
        })
    return words


def align_words_energy_fallback(
    text: str,
    start_sec: float,
    end_sec: float,
    *,
    emphasis_tokens: Sequence[str] | None = None,
    rms_dbfs: Sequence[float] | None = None,
    window_seconds: float = 0.1,
) -> list[dict[str, Any]]:
    """Deterministically allocate word timings using optional energy envelope weighting."""
    clean = str(text or "").strip()
    if not clean:
        return []
    tokens = [t for t in _TOKEN_SPLIT_RE.findall(clean) if t.strip()]
    if not tokens:
        return []
    s0 = max(0.0, float(start_sec))
    total_dur = max(0.2, float(end_sec) - s0)
    em_set = {str(t).strip() for t in (emphasis_tokens or ()) if str(t).strip()}

    weights: list[float] = []
    for idx, tok in enumerate(tokens):
        w = max(0.6, len(tok) * 0.65)
        if rms_dbfs and window_seconds > 0:
            t_mid = s0 + total_dur * ((idx + 0.5) / len(tokens))
            win_i = min(len(rms_dbfs) - 1, max(0, int(t_mid / window_seconds)))
            norm = (max(-90.0, min(0.0, float(rms_dbfs[win_i]))) + 90.0) / 90.0
            w *= 0.75 + 0.5 * norm
        weights.append(w)

    w_sum = sum(weights) or 1.0
    cursor = s0
    out: list[dict[str, Any]] = []
    for tok, w in zip(tokens, weights):
        dur = total_dur * (w / w_sum)
        t_end = cursor + dur
        out.append({
            "word": tok,
            "start": round(cursor, 3),
            "end": round(t_end, 3),
            "confidence": 0.5,
            "emphasis": any(em in tok or tok in em for em in em_set) if em_set else False,
        })
        cursor = t_end
    return out


def _fmt_ass_ts(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, c = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def build_karaoke_ass_events(
    words: Sequence[Mapping[str, Any]],
    *,
    style: str = "MuseMain",
    accent_ass_bgr: str = "&H005FB9F5&",
) -> str:
    r"""Emit a karaoke ``\kf`` ASS Dialogue line highlighting emphasis words cleanly."""
    if not words:
        return ""
    from muse.video_hyperfusion_engine import apply_emphasis_tokens_ass

    start_s = float(words[0].get("start") or 0.0)
    end_s = max(start_s + 0.1, float(words[-1].get("end") or (start_s + 0.5)))
    parts: list[str] = []
    for w in words:
        txt = str(w.get("word") or "")
        st = float(w.get("start") or start_s)
        en = max(st + 0.04, float(w.get("end") or (st + 0.12)))
        dur_cs = max(4, int(round((en - st) * 100)))
        if w.get("emphasis"):
            rendered = apply_emphasis_tokens_ass(txt, [txt], accent_ass_bgr, reset_style=style)
        else:
            rendered = txt.replace("{", r"\{").replace("}", r"\}")
        parts.append(f"{{\\kf{dur_cs}}}{rendered}")
    return f"Dialogue: 0,{_fmt_ass_ts(start_s)},{_fmt_ass_ts(end_s)},{style},,0,0,0,,{''.join(parts)}"
