"""Phase 27 modular engines for Muse 72 Transformations:
- Multi-Material Resonance Mix -> Direct 9:16 Local Film Bridge (`bridge_mix_to_local_film`)
- Nine-Palace Multi-Episode Series Parallel Branch & Continuation Studio (`branch_series_nine_palace`)
- Offline Zero-CDN Grimoire Section 12 Renderer (`render_phase27_grimoire_section12_html`)
"""

from __future__ import annotations

import hashlib
import html as _html
import json
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _mix_films_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root
    return _skills_root(ws) / "mix_films.jsonl"


def _series_branches_log_path(ws: Path) -> Path:
    from muse.soul_72_transformations import _skills_root
    return _skills_root(ws) / "series_branches.jsonl"


def list_mix_films(workspace_root: str | Path, *, limit: int = 20) -> list[dict[str, Any]]:
    """Return recent Multi-Material Mix -> 9:16 Local Film bridge receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl
    ws = Path(workspace_root).resolve()
    return _read_jsonl(_mix_films_log_path(ws), limit=max(1, min(100, int(limit or 20))))


def list_series_branches(workspace_root: str | Path, *, limit: int = 20) -> list[dict[str, Any]]:
    """Return recent Nine-Palace Series parallel branch / season continuation receipts (read-only)."""
    from muse.soul_72_transformations import _read_jsonl
    ws = Path(workspace_root).resolve()
    return _read_jsonl(_series_branches_log_path(ws), limit=max(1, min(100, int(limit or 20))))


def bridge_mix_to_local_film(
    workspace_root: str | Path,
    *,
    mix_id: str = "",
    title: str = "",
    skill_code: str = "T20",
    language: str = "zh-HK",
) -> dict[str, Any]:
    """Bridge a multi-material resonance soundscape mix directly into a 9:16 local film package (Phase 27)."""
    from muse.soul_72_transformations import (
        SEVENTY_TWO_TRANSFORMATIONS,
        _BY_CODE,
        _append_jsonl,
        _bump_mastery,
        _read_jsonl,
        _record_agent_episode,
        _skills_root,
        _spirit_mixes_log_path,
        compute_cultivation_realm_state,
        synthesize_multi_material_mix_wav,
    )
    from muse.soul_dream_incubator import render_soul_film_direct

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    mixes = _read_jsonl(_spirit_mixes_log_path(ws), limit=50)
    target_id = str(mix_id or "").strip()
    picked_mix = next((m for m in mixes if str(m.get("mix_id") or "") == target_id), None) if target_id else (mixes[0] if mixes else None)
    if picked_mix is None:
        fresh = synthesize_multi_material_mix_wav(ws, material_codes=["M01", "M05", "M12"], duration_sec=4.5)
        picked_mix = fresh["mix"]

    sk_code = str(skill_code or "T20").strip().upper()
    skill_obj = _BY_CODE.get(sk_code) or SEVENTY_TWO_TRANSFORMATIONS[0]
    sk_code = str(skill_obj["code"])

    mix_title = str(picked_mix.get("title") or "灵材共鸣音景")
    clean_title = str(title or "").strip()[:48] or f"{mix_title} · 9:16 灵境直出"
    mat_codes = [str(c) for c in (picked_mix.get("material_codes") or [])]
    mat_names = [str(n) for n in (picked_mix.get("material_names") or mat_codes)]
    elems_str = " / ".join(f"{k}×{v}" for k, v in (picked_mix.get("elements_balance") or {}).items())
    syn_score = int(picked_mix.get("synergy_score") or 90)
    hook_text = f"以{'+'.join(mat_names[:3])}多声部共鸣（契合度 {syn_score}/99）驱动 {sk_code}「{skill_obj['name']}」东方生机实片"
    thesis_text = f"【多灵材混音直连·{'+'.join(mat_codes)}】五行平衡 {elems_str} · 风格 {picked_mix.get('style')} · {skill_obj['tagline']}"

    f_res = render_soul_film_direct(
        ws,
        title=clean_title,
        hook=hook_text[:110],
        thesis=thesis_text[:220],
        language=str(language or "zh-HK"),
        tier="S1",
        shot_count=2,
    )
    fl = f_res.get("film") or f_res
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    bridge_id = f"mfilm_{stamp}_{uuid.uuid4().hex[:6]}"
    bdir = _skills_root(ws) / "mix_films" / bridge_id
    bdir.mkdir(parents=True, exist_ok=True)
    brief_path = bdir / "MIX_FILM_BRIDGE.md"
    brief_lines = [
        f"# 多灵材混音直出 9:16 灵境实片桥 · 《{clean_title}》",
        "",
        f"- **桥接编号**：`{bridge_id}` · **源混音**：`{picked_mix.get('mix_id')}`",
        f"- **灵材组合**：`{' + '.join(mat_codes)}`（{' + '.join(mat_names)}）",
        f"- **契合度与五行**：`{syn_score}/99` · `{elems_str}`",
        f"- **共振 72 变**：`{sk_code} {skill_obj['name']}`",
        f"- **源共鸣 WAV**：`{picked_mix.get('wav_rel_path')}`",
        f"- **本地 9:16 实片目录**：`{fl.get('rel_dir')}`（MP4=`{bool(fl.get('teaser_mp4'))}` · 分镜图 `{len(fl.get('storyboard_pngs') or [])}` 张）",
    ]
    brief_path.write_text("\n".join(brief_lines) + "\n", encoding="utf-8")

    rec: dict[str, Any] = {
        "schema_version": "muse_mix_film_bridge_v1",
        "bridge_id": bridge_id,
        "created_at": _now_iso(),
        "title": clean_title,
        "mix_id": str(picked_mix.get("mix_id") or ""),
        "mix_title": mix_title,
        "material_codes": mat_codes,
        "material_names": mat_names,
        "synergy_score": syn_score,
        "skill_code": sk_code,
        "skill_name": str(skill_obj["name"]),
        "source_wav_rel_path": str(picked_mix.get("wav_rel_path") or ""),
        "film": {
            "film_id": fl.get("film_id"),
            "title": fl.get("title"),
            "rel_dir": fl.get("rel_dir"),
            "resolved_vram_tier": fl.get("resolved_vram_tier"),
            "storyboard_count": len(fl.get("storyboard_pngs") or []),
            "has_mp4": bool(fl.get("teaser_mp4")),
        },
        "brief_rel_path": brief_path.relative_to(ws).as_posix(),
    }
    rec["bridge_sha256"] = hashlib.sha256(
        json.dumps(rec, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    (bdir / "mix_film_manifest.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    _append_jsonl(_mix_films_log_path(ws), rec)
    _bump_mastery(ws, sk_code, xp_gain=30)
    _record_agent_episode(
        ws,
        f"多灵材混音直出 9:16 灵境实片《{clean_title}》（源混音 {picked_mix.get('mix_id')} · {'+'.join(mat_codes)} · MP4={bool(fl.get('teaser_mp4'))} · SHA-256={rec['bridge_sha256'][:12]}）。",
        source="soul_72_phase27_studio:bridge_mix_to_local_film",
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "ok": True,
        "mix_film": rec,
        "elapsed_ms": elapsed_ms,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def branch_series_nine_palace(
    workspace_root: str | Path,
    *,
    parent_batch_id: str = "",
    branch_title: str = "",
    branch_twist: str = "",
    episodes: int = 2,
    auto_package_zip: bool = True,
    language: str = "zh-HK",
) -> dict[str, Any]:
    """Fork or continue a Nine-Palace Multi-Episode Series with fresh materials, 72-skills & manual-only 4-platform packs (Phase 27)."""
    from muse.publish_distribution_hub import build_four_platform_publish_pack
    from muse.soul_72_transformations import (
        SEVENTY_TWO_TRANSFORMATIONS,
        _add_path_to_release_zip,
        _all_spirit_materials,
        _append_jsonl,
        _bump_mastery,
        _material_lookup,
        _read_jsonl,
        _record_agent_episode,
        _release_zips_log_path,
        _series_symphony_log_path,
        _skills_root,
        compute_cultivation_realm_state,
        fuse_combo_transformation,
        synthesize_multi_material_mix_wav,
    )

    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    existing_batches = _read_jsonl(_series_symphony_log_path(ws), limit=30)
    req_parent = str(parent_batch_id or "").strip()
    parent = next((b for b in existing_batches if str(b.get("batch_id") or "") == req_parent), None) if req_parent else (existing_batches[0] if existing_batches else None)

    parent_id = str(parent.get("batch_id") or "origin_genesis") if isinstance(parent, dict) else "origin_genesis"
    parent_title = str(parent.get("series_title") or "扶桑青莲·九宫灵境正传") if isinstance(parent, dict) else "扶桑青莲·九宫灵境正传"
    parent_eps = (parent.get("episodes") or []) if isinstance(parent, dict) else []
    inherited_hook = (
        str(parent_eps[-1].get("cliffhanger_hook") or parent_eps[-1].get("topic") or "灵潮裂隙再启")
        if parent_eps and isinstance(parent_eps[-1], dict)
        else "灵潮裂隙初现 · 平行灵境分岔"
    )
    ep_offset = len(parent_eps)

    ep_count = max(2, min(4, int(episodes or 2)))
    clean_twist = str(branch_twist or "").strip()[:100] or "在旧世灵潮分岔点开启生机逆转支线，融合自炼珍稀灵材重构结局"
    clean_title = str(branch_title or "").strip()[:48] or f"{parent_title[:24]}·平行续章"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    branch_id = f"sbr9_{stamp}_{uuid.uuid4().hex[:6]}"
    bdir = _skills_root(ws) / "series_branches" / branch_id
    bdir.mkdir(parents=True, exist_ok=True)

    all_mats = _all_spirit_materials(ws)
    mat_lookup = _material_lookup(ws)
    mat_total = len(all_mats)
    sk_total = len(SEVENTY_TWO_TRANSFORMATIONS)
    branch_eps: list[dict[str, Any]] = []
    prev_hook = f"承接《{parent_title[:18]}》终章：{inherited_hook[:48]}｜转折：{clean_twist[:40]}"

    for idx in range(1, ep_count + 1):
        abs_ep = ep_offset + idx
        base_m = ((abs_ep + 5) * 3) % mat_total
        ep_mats = [all_mats[(base_m + off) % mat_total]["code"] for off in range(3)]
        mat_names = [mat_lookup[c]["name"] for c in ep_mats]
        s1 = SEVENTY_TWO_TRANSFORMATIONS[((abs_ep * 7) + 5) % sk_total]
        s2 = SEVENTY_TWO_TRANSFORMATIONS[((abs_ep * 7) + 29) % sk_total]
        ep_topic = f"{clean_title} · 支线第{abs_ep}集《{mat_names[0]}×{s1['name']}》"

        combo_res = fuse_combo_transformation(
            ws,
            codes=[s1["code"], s2["code"]],
            combo_name=f"分支E{abs_ep}·{s1['name'][:2]}{s2['name'][:2]}",
            intent=f"{ep_topic}（{prev_hook[:60]}）",
        )
        mix_res = synthesize_multi_material_mix_wav(
            ws,
            material_codes=ep_mats,
            title=f"支线E{abs_ep}·{mat_names[0]}共鸣",
            duration_sec=3.6,
            style="astral_drone" if idx % 2 == 0 else "vitality_chord",
        )
        pub_res = build_four_platform_publish_pack(
            ws,
            topic=ep_topic,
            cantonese_hook=f"平行续章第{abs_ep}集：{clean_twist[:36]}",
            language=str(language or "zh-HK"),
        )
        next_hook = f"第{abs_ep}集余韵：{mat_names[-1]}激活 {s2['name']}，引向下一重灵境跃迁"
        branch_eps.append({
            "episode": abs_ep,
            "branch_episode": idx,
            "absolute_episode": abs_ep,
            "topic": ep_topic,
            "material_codes": ep_mats,
            "material_names": mat_names,
            "skill_codes": [s1["code"], s2["code"]],
            "combo_name": combo_res["combo"]["name"],
            "mix_id": mix_res["mix"]["mix_id"],
            "mix_audio_id": mix_res["mix"].get("audio_id") or mix_res["mix"]["mix_id"],
            "wav_rel_path": mix_res["mix"]["wav_rel_path"],
            "synergy_score": mix_res["mix"]["synergy_score"],
            "mix_synergy": mix_res["mix"]["synergy_score"],
            "publish_pack": {
                "pack_id": pub_res["pack_id"],
                "status": pub_res["status"],
                "publish_mode": "manual_by_human_only",
                "auto_published": False,
                "rel_dir": pub_res["rel_dir"],
                "platforms_count": len(pub_res.get("platforms") or []),
            },
            "continuity_from": prev_hook,
            "cliffhanger_hook": next_hook,
        })
        prev_hook = next_hook

    bible_path = bdir / "SERIES_BRANCH_BIBLE.md"
    lines = [
        f"# 九宫连载平行分支圣经 · 《{clean_title}》",
        "",
        f"- **分支编号**：`{branch_id}` · **继承母系**：`{parent_id}`（《{parent_title}》）",
        f"- **继承伏笔**：{inherited_hook}",
        f"- **分支转折**：{clean_twist}",
        f"- **四平台策略**：全集严格 `awaiting_human_publish_approval` / `manual_by_human_only`（零自动外发）",
        "",
    ]
    for bep in branch_eps:
        lines.extend([
            f"## 支线第 {bep['absolute_episode']} 集 · {bep['topic']}",
            f"- **灵材共鸣**：`{' + '.join(bep['material_codes'])}`（契合度 `{bep['synergy_score']}/99` · 音景 `{bep['wav_rel_path']}`）",
            f"- **72 变合体**：`{' + '.join(bep['skill_codes'])}`（{bep['combo_name']}）",
            f"- **四平台待签批宣发包**：`{bep['publish_pack']['pack_id']}`（人工签批待发）",
            f"- **下集伏笔**：{bep['cliffhanger_hook']}",
            "",
        ])
    bible_path.write_text("\n".join(lines), encoding="utf-8")

    release_zip_receipt: dict[str, Any] | None = None
    if auto_package_zip:
        zroot = _skills_root(ws) / "release_zips"
        zroot.mkdir(parents=True, exist_ok=True)
        zip_id = f"brzip_{stamp}_{uuid.uuid4().hex[:6]}"
        zip_path = zroot / f"{zip_id}.zip"
        manifest_entries: list[dict[str, Any]] = []
        seen_arcs: set[str] = set()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            _add_path_to_release_zip(ws, zf, bible_path, "00_branch_bible", manifest_entries, seen_arcs)
            for bep in branch_eps:
                ep_prefix = f"ep{bep['absolute_episode']:02d}"
                if bep.get("wav_rel_path"):
                    _add_path_to_release_zip(ws, zf, ws / str(bep["wav_rel_path"]), f"{ep_prefix}/soundscape", manifest_entries, seen_arcs)
                ep_pub = bep.get("publish_pack")
                if isinstance(ep_pub, dict) and ep_pub.get("rel_dir"):
                    _add_path_to_release_zip(ws, zf, ws / str(ep_pub["rel_dir"]), f"{ep_prefix}/publish_4platforms", manifest_entries, seen_arcs)
            rel_man = {
                "schema_version": "muse_sovereign_release_zip_v1",
                "zip_id": zip_id,
                "created_at": _now_iso(),
                "source_kind": "series_nine_palace_branch",
                "source_id": branch_id,
                "parent_batch_id": parent_id,
                "label": clean_title[:64],
                "episodes_count": ep_count,
                "files_count": len(manifest_entries),
                "secret_free": True,
                "user_track_excluded": True,
                "publish_mode": "manual_by_human_only",
                "entries": manifest_entries,
            }
            zf.writestr("RELEASE_MANIFEST.json", json.dumps(rel_man, ensure_ascii=False, indent=2) + "\n")
        zbytes = zip_path.read_bytes()
        zsha = hashlib.sha256(zbytes).hexdigest()
        release_zip_receipt = {
            "schema_version": "muse_sovereign_release_zip_v1",
            "zip_id": zip_id,
            "created_at": _now_iso(),
            "source_kind": "series_nine_palace_branch",
            "source_id": branch_id,
            "label": f"分支·{clean_title[:42]} ({ep_count}集)",
            "filename": zip_path.name,
            "rel_path": zip_path.relative_to(ws).as_posix(),
            "size_bytes": len(zbytes),
            "files_count": len(manifest_entries) + 1,
            "zip_sha256": zsha,
            "secret_free": True,
            "user_track_excluded": True,
        }
        _append_jsonl(_release_zips_log_path(ws), release_zip_receipt)

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    branch_obj: dict[str, Any] = {
        "schema_version": "muse_series_nine_palace_branch_v1",
        "branch_id": branch_id,
        "parent_batch_id": parent_id,
        "parent_title": parent_title,
        "created_at": _now_iso(),
        "branch_title": clean_title,
        "branch_twist": clean_twist,
        "inherited_hook": inherited_hook,
        "episodes_count": ep_count,
        "episodes": branch_eps,
        "bible_rel_path": bible_path.relative_to(ws).as_posix(),
        "release_zip": release_zip_receipt,
        "all_publish_packs_manual_only": True,
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    branch_obj["branch_sha256"] = hashlib.sha256(
        json.dumps(branch_obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    (bdir / "branch_manifest.json").write_text(json.dumps(branch_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    _append_jsonl(_series_branches_log_path(ws), branch_obj)
    _bump_mastery(ws, branch_eps[0]["skill_codes"][0], xp_gain=35)
    _record_agent_episode(
        ws,
        f"开启九宫连载平行分支续写《{clean_title[:24]}》（继承母系 {parent_id} · 新增 {ep_count} 集 · 四平台均锁定人工签批 · SHA-256={branch_obj['branch_sha256'][:12]}）。",
        source="soul_72_phase27_studio:branch_series_nine_palace",
    )
    return {
        "ok": True,
        "series_branch": branch_obj,
        "release_zip": release_zip_receipt,
        "cultivation_realm": compute_cultivation_realm_state(ws),
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def render_phase27_grimoire_section12_html(ws: Path) -> str:
    """Render offline zero-CDN Grimoire Section 12 HTML fragment (Mix-to-9:16 Films & Series Branch Genealogy)."""
    mfilm_rows = list_mix_films(ws, limit=8)
    mfilm_parts: list[str] = []
    for mf in mfilm_rows:
        mf_title = _html.escape(str(mf.get("title") or ""))
        mf_mats = _html.escape(" + ".join(str(c) for c in (mf.get("material_codes") or [])))
        mf_dir = _html.escape(str((mf.get("film") or {}).get("rel_dir") or ""))
        mf_mp4 = "含 MP4" if (mf.get("film") or {}).get("has_mp4") else "分镜包"
        mf_sha = _html.escape(str(mf.get("bridge_sha256") or "")[:14])
        mfilm_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>实片 · {mf_title}</b><span class="pill">{mf_mats} · {mf_mp4}</span></div>'
            f'<p>目录：<code>{mf_dir}</code></p><small>桥接 SHA-256 {mf_sha}…</small></div>'
        )
    mix_films_html = "".join(mfilm_parts) if mfilm_parts else '<div class="empty">暂无多灵材混音直出 9:16 实片记录，可在混音工坊一键直出。</div>'

    sbr_rows = list_series_branches(ws, limit=8)
    sbr_parts: list[str] = []
    for sb in sbr_rows:
        sb_title = _html.escape(str(sb.get("branch_title") or ""))
        sb_parent = _html.escape(str(sb.get("parent_batch_id") or ""))
        sb_twist = _html.escape(str(sb.get("branch_twist") or ""))
        sb_eps = int(sb.get("episodes_count") or 0)
        sb_sha = _html.escape(str(sb.get("branch_sha256") or "")[:14])
        sbr_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>分支 · {sb_title}</b><span class="pill">母系 {sb_parent} · +{sb_eps}集</span></div>'
            f'<p>{sb_twist}</p><small>manual_by_human_only · 分支 SHA-256 {sb_sha}…</small></div>'
        )
    branches_html = "".join(sbr_parts) if sbr_parts else '<div class="empty">暂无九宫连载平行分支续写记录，可在 Section 9 分支续写工坊一键分叉新季。</div>'

    return (
        f'\n  <h2>十二、混音直出 9:16 灵境实片展映（{len(mfilm_rows)}）&amp; 九宫连载平行分支谱系（{len(sbr_rows)}）</h2>\n'
        f'  <section class="ex-grid">{mix_films_html}</section>\n'
        f'  <section class="ex-grid" style="margin-top:10px;">{branches_html}</section>'
    )
