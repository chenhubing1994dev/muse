"""Muse Phase 36 Studio — Four-Platform Sovereign Multi-Wave Publish Calendar & 72-Transformations Unified Custom Spirit Material + Combo Cross-Device Sovereign Migration Vault.

Adds three sovereign offline capabilities on top of Phases 13–35:
  1. Four-Platform Sovereign Multi-Wave Publish Calendar & Zero-CDN Timeline SVG
     (`build_publish_wave_calendar`, `schedule_publish_wave`, `update_publish_wave_slot`,
     `list_publish_waves`, `render_publish_wave_svg`):
     aggregates existing four-platform human-signoff publish packs and Phase 35 QC promotions
     into a structured multi-wave release plan across 4 platforms (Xiaohongshu / Douyin /
     Bilibili / YouTube Shorts) with staggered cadence, vitality motif tags, and strict
     human-signoff gates (`pending_human_approval` / `manual_by_human_only`, zero auto-posting).
     Renders an offline Zero-CDN Timeline SVG, writes `WAVE_CALENDAR.md`, and optionally seals
     a secret-free SHA-256 Sovereign Archive ZIP (`wavzip_...zip`, 100% compatible with Phase 25
     Manifest Inspector & Bearer download; `+85` spirit_power, `+35 XP` on `T72`, Agent Track only).
  2. 72-Transformations Unified Custom Spirit Material (M17+) + Combo Cross-Device Sovereign
     Migration Vault (`export_unified_72_migration_bundle`, `diff_unified_72_migration_bundle`,
     `apply_unified_72_migration_bundle`, `list_unified_migration_bundles`):
     exports all user-forged custom rare vitality spirit materials (`M17+`), custom 72-Transformations
     combo recipes, custom chain templates, and realm/mastery summary into a single secret-free
     SHA-256 verified portable JSON bundle (`migpack_...json`) + optional `migzip_...zip`.
     Supports read-only pre-import Diff preview and idempotent atomic cross-device restore by
     fingerprint with strict secret-token rejection (`+75` spirit_power, `+30 XP` on `T66`, Agent Track only).
  3. Offline Zero-CDN Grimoire HTML Section 21 (`render_phase36_grimoire_section21_html`).
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import time
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


_MAX_MIGRATION_BYTES = 4 * 1024 * 1024  # 4 MiB safety ceiling
_FORBIDDEN_SECRET_TOKENS: tuple[str, ...] = (
    "sk-",
    "ghp_",
    "xoxb-",
    "-----begin ",
    "openai_api_key",
    "anthropic_api_key",
    "bearer ",
    "aws_secret_access_key",
)
_FOUR_PLATFORMS: tuple[tuple[str, str, str], ...] = (
    ("xiaohongshu", "小红书", "#ff4d6d"),
    ("douyin", "抖音", "#38e8d4"),
    ("bilibili", "B站", "#60a5fa"),
    ("youtube_shorts", "YouTube Shorts", "#f5c542"),
)
_VALID_SLOT_STATUSES: tuple[str, ...] = (
    "pending_human_approval",
    "human_signed_ready",
    "manual_published_logged",
    "deferred",
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _publish_waves_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "publish_waves.jsonl"


def _publish_wave_overrides_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "publish_wave_slot_overrides.json"


def _migration_bundles_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root

    return _skills_root(ws) / "unified_migration_bundles.jsonl"


def _load_slot_overrides(ws: Path) -> dict[str, dict[str, Any]]:
    path = _publish_wave_overrides_path(ws)
    if not path.is_file():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_slot_overrides(ws: Path, overrides: dict[str, dict[str, Any]]) -> None:
    path = _publish_wave_overrides_path(ws)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(overrides, ensure_ascii=False, indent=2), encoding="utf-8")


def _assert_secret_free_text(raw_text: str, *, context: str = "bundle") -> None:
    low = raw_text.lower()
    for tok in _FORBIDDEN_SECRET_TOKENS:
        if tok in low:
            raise ValueError(f"forbidden secret-like token detected in {context}: {tok.strip()}")


def list_publish_waves(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent four-platform multi-wave publish calendar plans (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    overrides = _load_slot_overrides(ws)
    waves = _read_jsonl(_publish_waves_log_path(ws), limit=max(1, min(40, int(limit or 12))))
    hydrated: list[dict[str, Any]] = []
    for w in waves:
        item = dict(w)
        wid = str(item.get("wave_id") or "")
        slots_out: list[dict[str, Any]] = []
        for s in item.get("slots") or []:
            if not isinstance(s, dict):
                continue
            slot_copy = dict(s)
            key = f"{wid}:{slot_copy.get('slot_id', '')}"
            ov = overrides.get(key)
            if isinstance(ov, dict):
                slot_copy["status"] = str(ov.get("status") or slot_copy.get("status") or "pending_human_approval")
                slot_copy["human_reviewer"] = str(ov.get("human_reviewer") or slot_copy.get("human_reviewer") or "")
                slot_copy["updated_at"] = str(ov.get("updated_at") or "")
            slots_out.append(slot_copy)
        item["slots"] = slots_out
        item["signed_ready_count"] = sum(
            1 for s in slots_out if s.get("status") in {"human_signed_ready", "manual_published_logged"}
        )
        item["pending_count"] = sum(1 for s in slots_out if s.get("status") == "pending_human_approval")
        hydrated.append(item)
    return hydrated


def list_unified_migration_bundles(workspace_root: str | Path, *, limit: int = 12) -> list[dict[str, Any]]:
    """Return recent unified custom spirit material + combo migration export/apply receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl

    ws = Path(workspace_root).resolve()
    return _read_jsonl(_migration_bundles_log_path(ws), limit=max(1, min(40, int(limit or 12))))


def render_publish_wave_svg(wave: dict[str, Any] | None) -> str:
    """Render an offline Zero-CDN SVG multi-wave release timeline for a publish wave plan."""
    w = 760
    h = 250
    if not wave or not (wave.get("slots") or []):
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            'style="width:100%;height:auto;background:#0d111a;border-radius:10px;">'
            '<text x="380" y="116" text-anchor="middle" fill="#f5c542" font-size="15" font-weight="700">'
            "四平台主权宣发多波次排期星历（尚无排期波次）"
            "</text>"
            '<text x="380" y="142" text-anchor="middle" fill="#a8a296" font-size="12">'
            "点击『生成多波次排期』自动聚合质检宣发包与人工待签档位（零自动外发）"
            "</text>"
            "</svg>"
        )

    title = _html.escape(str(wave.get("title") or "四平台主权宣发多波次排期"))
    slots = [s for s in (wave.get("slots") or []) if isinstance(s, dict)][:12]
    platform_y = {
        "xiaohongshu": 76,
        "douyin": 116,
        "bilibili": 156,
        "youtube_shorts": 196,
    }
    platform_color = {k: col for k, _, col in _FOUR_PLATFORMS}
    platform_label = {k: lbl for k, lbl, _ in _FOUR_PLATFORMS}

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
        'style="width:100%;height:auto;background:#0d111a;border-radius:10px;border:1px solid rgba(245,197,66,0.25);">',
        f'<text x="20" y="28" fill="#f5c542" font-size="14" font-weight="700">{title}</text>',
        '<text x="740" y="28" text-anchor="end" fill="#38e8d4" font-size="11">'
        "manual_by_human_only · 零自动外发 · Zero-CDN"
        "</text>",
    ]

    for pkey, plabel, pcol in _FOUR_PLATFORMS:
        py = platform_y[pkey]
        parts.append(
            f'<line x1="125" y1="{py}" x2="736" y2="{py}" stroke="rgba(255,255,255,0.12)" stroke-dasharray="4 4" />'
        )
        parts.append(
            f'<text x="20" y="{py + 4}" fill="{pcol}" font-size="11.5" font-weight="600">{_html.escape(plabel)}</text>'
        )

    max_day = max([int(s.get("day_offset") or 0) for s in slots] + [1])
    for idx, sl in enumerate(slots):
        pkey = str(sl.get("platform") or "xiaohongshu")
        py = platform_y.get(pkey, 76)
        pcol = platform_color.get(pkey, "#f5c542")
        day_off = int(sl.get("day_offset") or idx)
        cx = 155 + int((550 * day_off) / max(1, max_day))
        st = str(sl.get("status") or "pending_human_approval")
        ring = "#38e8d4" if st in {"human_signed_ready", "manual_published_logged"} else "#f5c542"
        day_txt = _html.escape(str(sl.get("target_date") or f"D+{day_off}")[5:])
        tag_txt = _html.escape(str(sl.get("wave_label") or f"W{idx + 1}"))
        parts.append(
            f'<g data-slot-id="{_html.escape(str(sl.get("slot_id") or ""))}">'
            f'<circle cx="{cx}" cy="{py}" r="11" fill="#141926" stroke="{ring}" stroke-width="2.4" />'
            f'<circle cx="{cx}" cy="{py}" r="4.5" fill="{pcol}" />'
            f'<text x="{cx}" y="{py - 15}" text-anchor="middle" fill="#f3efe6" font-size="10">{tag_txt}</text>'
            f'<text x="{cx}" y="{py + 22}" text-anchor="middle" fill="#a8a296" font-size="9.5">{day_txt}</text>'
            "</g>"
        )

    parts.append(
        f'<text x="20" y="236" fill="#a8a296" font-size="10.5">'
        f"共 {len(slots)} 个跨平台人工签发档位 · "
        f"已核准就绪 {int(wave.get('signed_ready_count') or 0)} · 待人工签核 {int(wave.get('pending_count') or 0)}"
        "</text>"
    )
    parts.append("</svg>")
    return "".join(parts)


def build_publish_wave_calendar(workspace_root: str | Path, *, limit: int = 8) -> dict[str, Any]:
    """Read-only view of all four-platform multi-wave publish calendars + latest Zero-CDN Timeline SVG."""
    ws = Path(workspace_root).resolve()
    waves = list_publish_waves(ws, limit=limit)
    latest = waves[0] if waves else None
    return {
        "ok": True,
        "waves_count": len(waves),
        "latest_wave": latest,
        "waves": waves,
        "timeline_svg": render_publish_wave_svg(latest),
        "publish_mode": "manual_by_human_only",
        "auto_post_enabled": False,
    }


def schedule_publish_wave(
    workspace_root: str | Path,
    *,
    title: str = "",
    cadence_days: int = 2,
    start_date: str = "",
    pack_zip: bool = True,
) -> dict[str, Any]:
    """Compile recent four-platform publish packs & QC promotions into a staggered multi-wave release plan."""
    from muse.soul_72_phase35_studio import list_qc_publish_promotions
    from muse.soul_72_transformations import (
        _append_jsonl,
        _bump_mastery,
        _skills_root,
        build_four_platform_signoff_ledger,
        compute_cultivation_realm_state,
        _record_agent_episode,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    cadence = max(1, min(7, int(cadence_days or 2)))

    if str(start_date or "").strip():
        try:
            base_dt = datetime.fromisoformat(str(start_date).strip()[:10]).replace(tzinfo=timezone.utc)
        except ValueError:
            base_dt = datetime.now(timezone.utc)
    else:
        base_dt = datetime.now(timezone.utc)

    realm_state = compute_cultivation_realm_state(ws)
    active_tide = realm_state.get("active_tide") or {}
    tide_element = str(active_tide.get("element") or "光")
    tide_name = str(active_tide.get("name") or "扶桑朝阳灵潮")

    ledger = build_four_platform_signoff_ledger(ws, limit=12)
    ledger_rows = [r for r in (ledger.get("rows") or []) if isinstance(r, dict)]
    promos = list_qc_publish_promotions(ws, limit=8)

    # Build source pool: prefer Phase 35 QC promotions, then ledger publish packs, else synthesize sovereign placeholder draft slots
    sources: list[dict[str, str]] = []
    seen_pack_ids: set[str] = set()
    for pr in promos:
        pid = str(pr.get("publish_pack_id") or "")
        if pid and pid not in seen_pack_ids:
            seen_pack_ids.add(pid)
            sources.append(
                {
                    "pack_id": pid,
                    "topic": str(pr.get("title") or "质检达标 Wan 2.1 主权作品"),
                    "origin": f"qc_promotion:{pr.get('promotion_id', '')}",
                    "qc_badge": f"QC {float(pr.get('qc_score') or 0):.1f}",
                }
            )
    for row in ledger_rows:
        pid = str(row.get("pack_id") or "")
        if pid and pid not in seen_pack_ids:
            seen_pack_ids.add(pid)
            sources.append(
                {
                    "pack_id": pid,
                    "topic": str(row.get("topic") or "四平台灵境宣发包"),
                    "origin": "signoff_ledger",
                    "qc_badge": str(row.get("status") or "pending_human_approval"),
                }
            )
    if not sources:
        sources.append(
            {
                "pack_id": "draft_sovereign_seed",
                "topic": str(title or "").strip() or f"{tide_name} · 72 变灵境首发波次",
                "origin": "sovereign_wave_seed",
                "qc_badge": "pending_human_approval",
            }
        )

    wave_title = str(title or "").strip()[:80] or f"四平台主权宣发多波次排期 · {tide_name}"
    wave_id = f"wave_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"

    slots: list[dict[str, Any]] = []
    # Stagger up to 2 source packs across all 4 platforms (4..8 slots)
    selected_sources = sources[:2]
    slot_idx = 0
    for s_i, src in enumerate(selected_sources):
        for p_i, (pkey, plabel, _pcol) in enumerate(_FOUR_PLATFORMS):
            day_off = s_i * (cadence * 2) + p_i * cadence
            target_dt = base_dt + timedelta(days=day_off)
            slot_idx += 1
            slots.append(
                {
                    "slot_id": f"S{slot_idx:02d}",
                    "wave_label": f"W{s_i + 1}-{plabel[:2]}",
                    "platform": pkey,
                    "platform_label": plabel,
                    "pack_id": src["pack_id"],
                    "topic": src["topic"],
                    "origin": src["origin"],
                    "qc_badge": src["qc_badge"],
                    "day_offset": day_off,
                    "target_date": target_dt.strftime("%Y-%m-%d"),
                    "recommended_window": ["19:30", "20:00", "18:30", "21:00"][p_i],
                    "vitality_motif": f"{tide_element}脉·{tide_name}",
                    "status": "pending_human_approval",
                    "publish_mode": "manual_by_human_only",
                }
            )

    wave_dir = (_skills_root(ws) / "publish_waves" / wave_id).resolve()
    wave_dir.mkdir(parents=True, exist_ok=True)

    provisional_wave = {
        "wave_id": wave_id,
        "title": wave_title,
        "slots": slots,
        "signed_ready_count": 0,
        "pending_count": len(slots),
    }
    svg_text = render_publish_wave_svg(provisional_wave)
    svg_bytes = svg_text.encode("utf-8")
    svg_path = (wave_dir / "publish_wave_timeline.svg").resolve()
    svg_path.write_bytes(svg_bytes)

    md_lines = [
        f"# {wave_title}",
        "",
        f"- **波次编号**: `{wave_id}`",
        f"- **当令灵潮**: `{tide_name}`（`{tide_element}`脉）",
        f"- **跨平台错峰间隔**: 每 `{cadence}` 天一档（共 `{len(slots)}` 档）",
        "- **安全与发布边界**: `publish_mode=manual_by_human_only` · `auto_post_enabled=False` · `secret_free=True` · 仅人工审定后手动发布",
        "",
        "| 档位 | 平台 | 目标日期 | 建议时段 | 关联宣发包 | 主题 | 当前门禁状态 |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for sl in slots:
        md_lines.append(
            f"| {sl['slot_id']} | {sl['platform_label']} | {sl['target_date']} | {sl['recommended_window']} "
            f"| `{sl['pack_id']}` | {sl['topic']} | `{sl['status']}` |"
        )
    md_bytes = ("\n".join(md_lines) + "\n").encode("utf-8")
    md_path = (wave_dir / "WAVE_CALENDAR.md").resolve()
    md_path.write_bytes(md_bytes)

    zip_id = ""
    zip_rel_path = ""
    zip_sha = ""
    zip_size = 0
    zip_files_count = 0
    if pack_zip:
        zip_id = f"wavzip_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        zdir = (_skills_root(ws) / "release_zips").resolve()
        zdir.mkdir(parents=True, exist_ok=True)
        zpath = (zdir / f"{zip_id}.zip").resolve()

        wave_json_bytes = json.dumps(
            {
                "wave_id": wave_id,
                "title": wave_title,
                "created_at": _now_iso(),
                "cadence_days": cadence,
                "active_tide": tide_name,
                "publish_mode": "manual_by_human_only",
                "auto_post_enabled": False,
                "slots": slots,
            },
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8")
        payload_files: list[tuple[str, bytes]] = [
            ("WAVE_CALENDAR.md", md_bytes),
            ("publish_wave_plan.json", wave_json_bytes),
            ("publish_wave_timeline.svg", svg_bytes),
        ]
        entries = [
            {"arcname": arc, "bytes": len(blob), "sha256": _sha256_bytes(blob)}
            for arc, blob in payload_files
        ]
        rel_manifest = {
            "schema_version": "muse_publish_wave_zip_manifest_v1",
            "zip_id": zip_id,
            "source_kind": "four_platform_publish_wave",
            "source_id": wave_id,
            "created_at": _now_iso(),
            "secret_free": True,
            "offline_export_only": True,
            "publish_mode": "manual_by_human_only",
            "files_count": len(entries) + 1,
            "entries": entries,
        }
        rman_bytes = json.dumps(rel_manifest, ensure_ascii=False, indent=2).encode("utf-8")
        with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for arc, blob in payload_files:
                zf.writestr(arc, blob)
            zf.writestr("RELEASE_MANIFEST.json", rman_bytes)
        zblob = zpath.read_bytes()
        zip_rel_path = zpath.relative_to(ws).as_posix()
        zip_sha = _sha256_bytes(zblob)
        zip_size = len(zblob)
        zip_files_count = len(payload_files) + 1

    receipt: dict[str, Any] = {
        "schema_version": "muse_72_publish_wave_v1",
        "wave_id": wave_id,
        "created_at": _now_iso(),
        "title": wave_title,
        "cadence_days": cadence,
        "active_tide_name": tide_name,
        "active_tide_element": tide_element,
        "sources_count": len(selected_sources),
        "slots_count": len(slots),
        "signed_ready_count": 0,
        "pending_count": len(slots),
        "slots": slots,
        "calendar_md_rel_path": md_path.relative_to(ws).as_posix(),
        "calendar_md_sha256": _sha256_bytes(md_bytes),
        "timeline_svg_rel_path": svg_path.relative_to(ws).as_posix(),
        "zip_id": zip_id,
        "zip_rel_path": zip_rel_path,
        "zip_sha256": zip_sha,
        "zip_size_bytes": zip_size,
        "zip_files_count": zip_files_count,
        "publish_mode": "manual_by_human_only",
        "auto_post_enabled": False,
        "secret_free": True,
        "offline_export_only": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    _append_jsonl(_publish_waves_log_path(ws), receipt)
    _bump_mastery(ws, "T72", xp_gain=35)
    _record_agent_episode(
        ws,
        f"Phase 36 生成四平台主权宣发多波次排期：{wave_title}（{len(slots)} 档 · 仅人工签发 · {wave_id}）",
        source="soul_72_phase36_studio:schedule_publish_wave",
    )

    return {
        "ok": True,
        "wave": receipt,
        "timeline_svg": svg_text,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def update_publish_wave_slot(
    workspace_root: str | Path,
    *,
    wave_id: str,
    slot_id: str,
    status: str = "human_signed_ready",
    human_reviewer: str = "creator",
) -> dict[str, Any]:
    """Update human sign-off readiness status for a specific wave slot (strictly manual_by_human_only)."""
    from muse.soul_72_transformations import _record_agent_episode, compute_cultivation_realm_state

    ws = Path(workspace_root).resolve()
    clean_wid = str(wave_id or "").strip()
    clean_sid = str(slot_id or "").strip().upper()
    clean_status = str(status or "human_signed_ready").strip()
    if clean_status not in _VALID_SLOT_STATUSES:
        raise ValueError(f"unsupported slot status: {clean_status}")
    if not clean_wid or not clean_sid:
        raise ValueError("wave_id and slot_id are required")

    waves = list_publish_waves(ws, limit=30)
    target = next((w for w in waves if str(w.get("wave_id") or "") == clean_wid), None)
    if target is None:
        raise ValueError(f"publish wave not found: {clean_wid}")
    if not any(str(s.get("slot_id") or "").upper() == clean_sid for s in (target.get("slots") or [])):
        raise ValueError(f"slot {clean_sid} not found in wave {clean_wid}")

    overrides = _load_slot_overrides(ws)
    overrides[f"{clean_wid}:{clean_sid}"] = {
        "status": clean_status,
        "human_reviewer": str(human_reviewer or "creator").strip()[:48],
        "updated_at": _now_iso(),
    }
    _save_slot_overrides(ws, overrides)
    _record_agent_episode(
        ws,
        f"Phase 36 更新四平台排期档位人工签核状态：{clean_wid}/{clean_sid} -> {clean_status}",
        source="soul_72_phase36_studio:update_publish_wave_slot",
    )

    refreshed = build_publish_wave_calendar(ws, limit=8)
    updated_wave = next((w for w in refreshed["waves"] if w.get("wave_id") == clean_wid), refreshed["latest_wave"])
    return {
        "ok": True,
        "wave_id": clean_wid,
        "slot_id": clean_sid,
        "status": clean_status,
        "wave": updated_wave,
        "timeline_svg": render_publish_wave_svg(updated_wave),
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


# ---------------------------------------------------------------------------
# 2. 72-Transformations Unified Custom Spirit Material + Combo Migration Vault
# ---------------------------------------------------------------------------

def _material_fingerprint(mat: dict[str, Any]) -> str:
    raw = "|".join(
        [
            str(mat.get("name") or "").strip(),
            str(mat.get("element") or "").strip(),
            str(mat.get("grade") or "").strip(),
            str(mat.get("realm_key") or "").strip(),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _combo_fingerprint(combo: dict[str, Any]) -> str:
    fp = str(combo.get("fingerprint") or "").strip()
    if fp:
        return fp
    codes = [str(c).upper() for c in (combo.get("source_codes") or [])]
    name = str(combo.get("name") or "").strip()
    return hashlib.sha256(("|".join(codes) + "|" + name).encode("utf-8")).hexdigest()[:16]


def _parse_and_verify_migration_bundle(
    ws: Path,
    *,
    bundle_json: str = "",
    bundle_path: str = "",
    bundle_payload: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool]:
    raw_text = ""
    if isinstance(bundle_payload, dict):
        parsed = dict(bundle_payload)
        raw_text = json.dumps(parsed, ensure_ascii=False)
    elif str(bundle_json or "").strip():
        raw_text = str(bundle_json)
        if len(raw_text.encode("utf-8")) > _MAX_MIGRATION_BYTES:
            raise ValueError("migration bundle exceeds 4 MiB safety limit")
        parsed = json.loads(raw_text)
    elif str(bundle_path or "").strip():
        cand = Path(str(bundle_path).strip())
        if not cand.is_absolute():
            cand = (ws / cand).resolve()
        else:
            cand = cand.resolve()
        if not cand.is_file():
            raise ValueError(f"migration bundle file not found: {bundle_path}")
        if cand.stat().st_size > _MAX_MIGRATION_BYTES:
            raise ValueError("migration bundle file exceeds 4 MiB safety limit")
        raw_text = cand.read_text(encoding="utf-8")
        parsed = json.loads(raw_text)
    else:
        raise ValueError("must provide bundle_json, bundle_path, or bundle_payload")

    if not isinstance(parsed, dict):
        raise ValueError("migration bundle root must be a JSON object")
    _assert_secret_free_text(raw_text, context="unified_migration_bundle")

    expected_sha = str(parsed.get("bundle_sha256") or "").strip().lower()
    sha_verified = False
    if expected_sha:
        check_obj = {k: v for k, v in parsed.items() if k != "bundle_sha256"}
        computed = _sha256_bytes(json.dumps(check_obj, ensure_ascii=False, sort_keys=True).encode("utf-8"))
        if computed != expected_sha:
            raise ValueError("migration bundle SHA-256 verification failed")
        sha_verified = True
    return parsed, sha_verified


def export_unified_72_migration_bundle(
    workspace_root: str | Path,
    *,
    label: str = "",
    pack_zip: bool = True,
) -> dict[str, Any]:
    """Export custom vitality spirit materials (M17+), custom 72-combos, and templates into a single SHA-256 bundle."""
    from muse.soul_72_transformations import (
        _all_spirit_materials,
        _append_jsonl,
        _bump_mastery,
        _combos_path,
        _read_jsonl,
        _skills_root,
        compute_cultivation_realm_state,
        list_chain_templates,
        _record_agent_episode,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()

    all_mats = _all_spirit_materials(ws)
    custom_mats = [
        {
            "code": str(m.get("code") or ""),
            "name": str(m.get("name") or ""),
            "grade": str(m.get("grade") or "仙品"),
            "element": str(m.get("element") or "木"),
            "realm_key": str(m.get("realm_key") or "visual"),
            "aura_power": int(m.get("aura_power") or 180),
            "sonic_freq_hz": float(m.get("sonic_freq_hz") or 528.0),
            "visual_palette": str(m.get("visual_palette") or ""),
            "vitality_note": str(m.get("vitality_note") or ""),
            "creative_hook": str(m.get("creative_hook") or ""),
            "fingerprint": _material_fingerprint(m),
        }
        for m in all_mats
        if bool(m.get("custom"))
    ]
    raw_combos = _read_jsonl(_combos_path(ws), limit=200)
    combos_clean = [
        {
            "combo_id": str(c.get("combo_id") or ""),
            "name": str(c.get("name") or ""),
            "source_codes": list(c.get("source_codes") or []),
            "intent": str(c.get("intent") or ""),
            "synergy_lens": str(c.get("synergy_lens") or ""),
            "fingerprint": _combo_fingerprint(c),
        }
        for c in raw_combos
        if isinstance(c, dict) and len(c.get("source_codes") or []) >= 2
    ]
    raw_templates = list_chain_templates(ws, limit=80)
    templates_clean = [
        {
            "template_id": str(t.get("template_id") or ""),
            "name": str(t.get("name") or ""),
            "codes": list(t.get("codes") or []),
            "goal": str(t.get("goal") or t.get("default_goal") or ""),
            "auto_wan21_stage": bool(t.get("auto_wan21_stage", False)),
            "fingerprint": str(t.get("fingerprint") or ""),
        }
        for t in raw_templates
        if isinstance(t, dict) and len(t.get("codes") or []) >= 2
    ]

    realm_state = compute_cultivation_realm_state(ws)
    bundle_id = f"migpack_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    clean_label = str(label or "").strip()[:64] or f"72变灵材合体统一迁移金库 · {datetime.now(timezone.utc).strftime('%m%d-%H%M')}"

    body_without_sha: dict[str, Any] = {
        "schema_version": "muse_72_unified_migration_bundle_v1",
        "bundle_id": bundle_id,
        "created_at": _now_iso(),
        "label": clean_label,
        "secret_free": True,
        "offline_export_only": True,
        "realm_snapshot": {
            "spirit_power": int(realm_state.get("spirit_power") or 0),
            "realm_name": str((realm_state.get("current_realm") or {}).get("name") or "凡尘启灵"),
            "awakened_skills": int(realm_state.get("awakened_skills") or 0),
        },
        "custom_materials": custom_mats,
        "custom_combos": combos_clean,
        "chain_templates": templates_clean,
    }
    canonical_bytes = json.dumps(body_without_sha, ensure_ascii=False, sort_keys=True).encode("utf-8")
    _assert_secret_free_text(canonical_bytes.decode("utf-8"), context="export_unified_72_migration_bundle")
    bundle_sha = _sha256_bytes(canonical_bytes)
    bundle_payload = {**body_without_sha, "bundle_sha256": bundle_sha}

    out_dir = (_skills_root(ws) / "migration_bundles").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = (out_dir / f"{bundle_id}.json").resolve()
    json_bytes = json.dumps(bundle_payload, ensure_ascii=False, indent=2).encode("utf-8")
    json_path.write_bytes(json_bytes)

    zip_id = ""
    zip_rel_path = ""
    zip_sha = ""
    zip_files_count = 0
    if pack_zip:
        zip_id = f"migzip_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
        zdir = (_skills_root(ws) / "release_zips").resolve()
        zdir.mkdir(parents=True, exist_ok=True)
        zpath = (zdir / f"{zip_id}.zip").resolve()
        readme_bytes = (
            f"# {clean_label}\n\n"
            f"- Bundle ID: `{bundle_id}`\n"
            f"- SHA-256: `{bundle_sha}`\n"
            f"- Custom Materials (M17+): `{len(custom_mats)}`\n"
            f"- Custom 72-Combos: `{len(combos_clean)}`\n"
            f"- Chain Templates: `{len(templates_clean)}`\n"
            "- Security: `secret_free=True`, `offline_export_only=True`, `user_track_mutated=False`\n"
        ).encode("utf-8")
        payload_files: list[tuple[str, bytes]] = [
            ("MIGRATION_VAULT_README.md", readme_bytes),
            (f"{bundle_id}.json", json_bytes),
        ]
        entries = [
            {"arcname": arc, "bytes": len(blob), "sha256": _sha256_bytes(blob)}
            for arc, blob in payload_files
        ]
        rel_manifest = {
            "schema_version": "muse_72_unified_migration_zip_manifest_v1",
            "zip_id": zip_id,
            "source_kind": "unified_72_migration_vault",
            "source_id": bundle_id,
            "created_at": _now_iso(),
            "secret_free": True,
            "offline_export_only": True,
            "files_count": len(entries) + 1,
            "entries": entries,
        }
        rman_bytes = json.dumps(rel_manifest, ensure_ascii=False, indent=2).encode("utf-8")
        with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for arc, blob in payload_files:
                zf.writestr(arc, blob)
            zf.writestr("RELEASE_MANIFEST.json", rman_bytes)
        zip_rel_path = zpath.relative_to(ws).as_posix()
        zip_sha = _sha256_bytes(zpath.read_bytes())
        zip_files_count = len(payload_files) + 1

    receipt = {
        "schema_version": "muse_72_unified_migration_receipt_v1",
        "bundle_id": bundle_id,
        "direction": "export",
        "created_at": _now_iso(),
        "label": clean_label,
        "custom_materials_count": len(custom_mats),
        "custom_combos_count": len(combos_clean),
        "chain_templates_count": len(templates_clean),
        "bundle_rel_path": json_path.relative_to(ws).as_posix(),
        "bundle_sha256": bundle_sha,
        "zip_id": zip_id,
        "zip_rel_path": zip_rel_path,
        "zip_sha256": zip_sha,
        "zip_files_count": zip_files_count,
        "secret_free": True,
        "offline_export_only": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    _append_jsonl(_migration_bundles_log_path(ws), receipt)
    _bump_mastery(ws, "T66", xp_gain=20)
    _record_agent_episode(
        ws,
        f"Phase 36 导出 72 变灵材+合体+模板统一迁移金库：{clean_label}（灵材 {len(custom_mats)} / 合体 {len(combos_clean)} / 模板 {len(templates_clean)}）",
        source="soul_72_phase36_studio:export_unified_72_migration_bundle",
    )

    return {
        "ok": True,
        "bundle_receipt": receipt,
        "bundle_payload": bundle_payload,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def diff_unified_72_migration_bundle(
    workspace_root: str | Path,
    *,
    bundle_json: str = "",
    bundle_path: str = "",
    bundle_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Read-only pre-import diff audit of a unified custom material + combo + template migration bundle."""
    from muse.soul_72_transformations import (
        _BY_CODE,
        _all_spirit_materials,
        _combos_path,
        _read_jsonl,
        list_chain_templates,
    )

    ws = Path(workspace_root).resolve()
    parsed, sha_verified = _parse_and_verify_migration_bundle(
        ws,
        bundle_json=bundle_json,
        bundle_path=bundle_path,
        bundle_payload=bundle_payload,
    )

    existing_mat_fps = {_material_fingerprint(m) for m in _all_spirit_materials(ws) if m.get("custom")}
    existing_combo_fps = {_combo_fingerprint(c) for c in _read_jsonl(_combos_path(ws), limit=300) if isinstance(c, dict)}
    existing_tpl_fps = {str(t.get("fingerprint") or "") for t in list_chain_templates(ws, limit=150) if isinstance(t, dict)}

    new_mats: list[str] = []
    dup_mats: list[str] = []
    for m in (parsed.get("custom_materials") or [])[:80]:
        if not isinstance(m, dict) or not str(m.get("name") or "").strip():
            continue
        fp = _material_fingerprint(m)
        if fp in existing_mat_fps:
            dup_mats.append(str(m.get("name")))
        else:
            new_mats.append(str(m.get("name")))

    new_combos: list[str] = []
    dup_combos: list[str] = []
    for c in (parsed.get("custom_combos") or [])[:80]:
        if not isinstance(c, dict):
            continue
        codes = [str(x).upper() for x in (c.get("source_codes") or []) if str(x).upper() in _BY_CODE][:3]
        if len(codes) < 2:
            continue
        fp = _combo_fingerprint(c)
        cname = str(c.get("name") or "合体变").strip()
        if fp in existing_combo_fps:
            dup_combos.append(cname)
        else:
            new_combos.append(cname)

    new_tpls: list[str] = []
    dup_tpls: list[str] = []
    for t in (parsed.get("chain_templates") or [])[:80]:
        if not isinstance(t, dict):
            continue
        codes = [str(x).upper() for x in (t.get("codes") or []) if str(x).upper() in _BY_CODE][:6]
        if len(codes) < 2:
            continue
        tname = str(t.get("name") or "自定义链路").strip()
        fp = str(t.get("fingerprint") or "").strip() or hashlib.sha256(
            ("|".join(codes) + "|" + tname).encode("utf-8")
        ).hexdigest()[:16]
        if fp in existing_tpl_fps:
            dup_tpls.append(tname)
        else:
            new_tpls.append(tname)

    return {
        "ok": True,
        "read_only": True,
        "source_bundle_id": str(parsed.get("bundle_id") or "external_bundle"),
        "label": str(parsed.get("label") or "外部迁移金库"),
        "sha256_verified": sha_verified,
        "secret_free": True,
        "new_materials": new_mats,
        "duplicate_materials": dup_mats,
        "new_combos": new_combos,
        "duplicate_combos": dup_combos,
        "new_templates": new_tpls,
        "duplicate_templates": dup_tpls,
        "total_will_add": len(new_mats) + len(new_combos) + len(new_tpls),
        "total_will_skip": len(dup_mats) + len(dup_combos) + len(dup_tpls),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def apply_unified_72_migration_bundle(
    workspace_root: str | Path,
    *,
    bundle_json: str = "",
    bundle_path: str = "",
    bundle_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Idempotently restore custom spirit materials (M17+), custom 72-combos, and chain templates across devices."""
    from muse.soul_72_transformations import (
        SCHEMA_VERSION,
        _BY_CODE,
        _all_spirit_materials,
        _append_jsonl,
        _bump_mastery,
        _combos_path,
        _read_jsonl,
        compute_cultivation_realm_state,
        forge_custom_spirit_material,
        list_chain_templates,
        save_chain_template,
        _record_agent_episode,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    parsed, sha_verified = _parse_and_verify_migration_bundle(
        ws,
        bundle_json=bundle_json,
        bundle_path=bundle_path,
        bundle_payload=bundle_payload,
    )

    existing_mat_fps = {_material_fingerprint(m) for m in _all_spirit_materials(ws) if m.get("custom")}
    added_mats = 0
    skipped_mats = 0
    for m in (parsed.get("custom_materials") or [])[:80]:
        if not isinstance(m, dict) or not str(m.get("name") or "").strip():
            continue
        fp = _material_fingerprint(m)
        if fp in existing_mat_fps:
            skipped_mats += 1
            continue
        forge_custom_spirit_material(
            ws,
            name=str(m.get("name") or ""),
            grade=str(m.get("grade") or "仙品"),
            element=str(m.get("element") or "木"),
            realm_key=str(m.get("realm_key") or "visual"),
            aura_power=int(m.get("aura_power") or 180),
            sonic_freq_hz=float(m.get("sonic_freq_hz") or 528.0),
            visual_palette=str(m.get("visual_palette") or ""),
            vitality_note=str(m.get("vitality_note") or ""),
            creative_hook=str(m.get("creative_hook") or ""),
        )
        existing_mat_fps.add(fp)
        added_mats += 1

    existing_combo_fps = {_combo_fingerprint(c) for c in _read_jsonl(_combos_path(ws), limit=300) if isinstance(c, dict)}
    added_combos = 0
    skipped_combos = 0
    for c in (parsed.get("custom_combos") or [])[:80]:
        if not isinstance(c, dict):
            continue
        codes = [str(x).upper() for x in (c.get("source_codes") or []) if str(x).upper() in _BY_CODE][:3]
        if len(codes) < 2:
            continue
        fp = _combo_fingerprint(c)
        if fp in existing_combo_fps:
            skipped_combos += 1
            continue
        cname = str(c.get("name") or "").strip()[:40] or ("×".join(_BY_CODE[x]["name"][:2] for x in codes) + "·合体变")
        resolved = [_BY_CODE[x] for x in codes]
        _append_jsonl(
            _combos_path(ws),
            {
                "schema_version": SCHEMA_VERSION,
                "combo_id": f"combo_mig_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}",
                "created_at": _now_iso(),
                "name": cname,
                "source_codes": codes,
                "source_names": [s["name"] for s in resolved],
                "realms": [s["realm_name"] for s in resolved],
                "elements": [s["element"] for s in resolved],
                "motif_hz_chord": [float(s["motif_hz"]) for s in resolved],
                "intent": str(c.get("intent") or "").strip()[:160] or f"统一金库迁移合体变：{cname}",
                "synergy_lens": str(c.get("synergy_lens") or "").strip()[:240]
                or " → ".join(s["prompt_lens"] for s in resolved),
                "fingerprint": fp,
                "imported_from_bundle": str(parsed.get("bundle_id") or "external_bundle"),
                "protected_surfaces_locked": True,
                "user_track_mutated": False,
            },
        )
        existing_combo_fps.add(fp)
        added_combos += 1

    existing_tpl_fps = {str(t.get("fingerprint") or "") for t in list_chain_templates(ws, limit=150) if isinstance(t, dict)}
    added_tpls = 0
    skipped_tpls = 0
    for t in (parsed.get("chain_templates") or [])[:80]:
        if not isinstance(t, dict):
            continue
        codes = [str(x).upper() for x in (t.get("codes") or []) if str(x).upper() in _BY_CODE][:6]
        if len(codes) < 2:
            continue
        tname = str(t.get("name") or "迁移自定义链路").strip()[:48]
        fp = str(t.get("fingerprint") or "").strip() or hashlib.sha256(
            ("|".join(codes) + "|" + tname).encode("utf-8")
        ).hexdigest()[:16]
        if fp in existing_tpl_fps:
            skipped_tpls += 1
            continue
        save_chain_template(
            ws,
            name=tname,
            codes=codes,
            goal=str(t.get("goal") or t.get("default_goal") or ""),
            auto_wan21_stage=bool(t.get("auto_wan21_stage", False)),
        )
        existing_tpl_fps.add(fp)
        added_tpls += 1

    apply_id = f"migimp_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    receipt = {
        "schema_version": "muse_72_unified_migration_apply_v1",
        "bundle_id": apply_id,
        "source_bundle_id": str(parsed.get("bundle_id") or "external_bundle"),
        "direction": "import",
        "created_at": _now_iso(),
        "label": str(parsed.get("label") or "外部迁移金库"),
        "added_materials": added_mats,
        "skipped_materials": skipped_mats,
        "added_combos": added_combos,
        "skipped_combos": skipped_combos,
        "added_templates": added_tpls,
        "skipped_templates": skipped_tpls,
        "total_added": added_mats + added_combos + added_tpls,
        "total_skipped": skipped_mats + skipped_combos + skipped_tpls,
        "sha256_verified": sha_verified,
        "secret_free": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    _append_jsonl(_migration_bundles_log_path(ws), receipt)
    _bump_mastery(ws, "T66", xp_gain=30)
    _record_agent_episode(
        ws,
        f"Phase 36 幂等还原统一迁移金库：新增 灵材 {added_mats} / 合体 {added_combos} / 模板 {added_tpls}，跳过重复 {skipped_mats + skipped_combos + skipped_tpls}（{apply_id}）",
        source="soul_72_phase36_studio:apply_unified_72_migration_bundle",
    )

    return {
        "ok": True,
        "apply_receipt": receipt,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


# ---------------------------------------------------------------------------
# 3. Offline Zero-CDN Grimoire HTML Section 21
# ---------------------------------------------------------------------------

def render_phase36_grimoire_section21_html(workspace_root: str | Path) -> str:
    """Render Zero-CDN Section 21 HTML for `generate_72_grimoire_html`."""
    ws = Path(workspace_root).resolve()
    cal = build_publish_wave_calendar(ws, limit=6)
    waves = cal.get("waves") or []
    bundles = list_unified_migration_bundles(ws, limit=8)

    wave_cards: list[str] = []
    for w in waves:
        wave_cards.append(
            '<div class="ex-card">'
            f'<div class="row"><b>{_html.escape(str(w.get("title") or ""))}</b>'
            f'<span class="pill">{int(w.get("slots_count") or 0)} 档 · 已核准 {int(w.get("signed_ready_count") or 0)}</span></div>'
            f'<p>波次 {_html.escape(str(w.get("wave_id") or ""))} · 间隔 {int(w.get("cadence_days") or 2)} 天 · ZIP: {_html.escape(str(w.get("zip_id") or "仅日历"))}</p>'
            "<small>manual_by_human_only · auto_post_enabled=False · secret_free=True</small>"
            "</div>"
        )
    if not wave_cards:
        wave_cards.append('<div class="ex-card"><p>尚无四平台主权宣发多波次排期记录。</p></div>')

    mig_cards: list[str] = []
    for b in bundles:
        direction = "导出" if b.get("direction") == "export" else "跨机还原"
        detail = (
            f"灵材 {int(b.get('custom_materials_count') or 0)} / 合体 {int(b.get('custom_combos_count') or 0)} / 模板 {int(b.get('chain_templates_count') or 0)}"
            if b.get("direction") == "export"
            else f"新增 {int(b.get('total_added') or 0)} / 幂等跳过 {int(b.get('total_skipped') or 0)}"
        )
        mig_cards.append(
            '<div class="ex-card">'
            f'<div class="row"><b>[{direction}] {_html.escape(str(b.get("label") or ""))}</b>'
            f'<span class="pill">{_html.escape(detail)}</span></div>'
            f'<p>编号 {_html.escape(str(b.get("bundle_id") or ""))} · ZIP: {_html.escape(str(b.get("zip_id") or "JSON"))}</p>'
            "<small>secret_free=True · SHA-256 验签 · 仅写 Agent Track</small>"
            "</div>"
        )
    if not mig_cards:
        mig_cards.append('<div class="ex-card"><p>尚无 72 变灵材合体统一迁移金库流转记录。</p></div>')

    return (
        f'\n  <h2>二十一、四平台主权宣发多波次排期日历 &amp; 72 变灵材合体统一跨设备迁移金库'
        f'（宣发波次 {len(waves)} / 迁移流转 {len(bundles)}）</h2>\n'
        f'  <div style="margin-bottom:10px;">{cal.get("timeline_svg") or ""}</div>\n'
        f'  <section class="ex-grid">{"".join(wave_cards)}</section>\n'
        f'  <section class="ex-grid" style="margin-top:10px;">{"".join(mig_cards)}</section>\n'
    )
