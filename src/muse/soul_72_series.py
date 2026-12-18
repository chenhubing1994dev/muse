"""Soul-72 series batch and schedule runners (lazy-bound to core for circular-import safety)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import hashlib
import json
import time
import uuid


def _deps():
    from muse import soul_72_transformations as s72
    return s72


def run_series_nine_palace_batch(
    workspace_root: str | Path,
    *,
    series_title: str = "",
    episodes: int = 3,
    auto_render_film: bool = False,
    auto_package_zip: bool = True,
    language: str = "zh-HK",
) -> dict[str, Any]:
    """Orchestrate a coordinated 2–6 episode Nine-Palace Spirit Series with per-episode elixir, WAV, Wan 2.1 & 4-platform human-approval publish packs plus optional sovereign ZIP."""
    s72 = _deps()
    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    ep_count = max(2, min(6, int(episodes or 3)))
    clean_title = str(series_title or "").strip() or "扶桑青莲·九宫灵境跨集正传"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    batch_id = f"ser9_{stamp}_{uuid.uuid4().hex[:6]}"
    bdir = ws / "artifacts" / "soul_72_skills" / "series_symphonies" / batch_id
    bdir.mkdir(parents=True, exist_ok=True)

    from muse.publish_distribution_hub import build_four_platform_publish_pack

    all_mats = s72._all_spirit_materials(ws)
    mat_lookup = s72._material_lookup(ws)
    mat_total = len(all_mats)
    sk_total = len(s72.SEVENTY_TWO_TRANSFORMATIONS)
    episode_receipts: list[dict[str, Any]] = []
    prev_hook = "破晓初启 · 万象生机"

    for ep_idx in range(1, ep_count + 1):
        base_m = ((ep_idx - 1) * 3) % mat_total
        ep_mats = [
            all_mats[(base_m + offset) % mat_total]["code"]
            for offset in range(3)
        ]
        mat_names = [mat_lookup[c]["name"] for c in ep_mats]
        s1 = s72.SEVENTY_TWO_TRANSFORMATIONS[((ep_idx - 1) * 11) % sk_total]
        s2 = s72.SEVENTY_TWO_TRANSFORMATIONS[((ep_idx - 1) * 11 + 19) % sk_total]
        ep_skills = [s1["code"], s2["code"]]
        ep_topic = f"{clean_title} · 第{ep_idx}集《{mat_names[0]}×{s1['name']}》"

        combo_res = s72.fuse_combo_transformation(
            ws,
            codes=ep_skills,
            combo_name=f"第{ep_idx}集·{s1['name'][:2]}{s2['name'][:2]}",
            intent=f"{ep_topic}（承接：{prev_hook}）",
        )
        combo_obj = combo_res["combo"]

        tide_res = s72.harvest_spirit_tide(
            ws,
            material_code=ep_mats[0],
            focus=ep_topic,
            language=language,
        )
        tide_obj = tide_res["tide"]

        elixir_res = s72.refine_spirit_elixir(
            ws,
            material_codes=ep_mats,
            elixir_name=f"{mat_names[0][:2]}{mat_names[1][:2]}第{ep_idx}丹",
            skill_code=ep_skills[0],
            intent=ep_topic,
            auto_render_film=bool(auto_render_film),
            language=language,
        )
        elixir_obj = elixir_res["elixir"]

        wan21_res = s72.dispatch_elixir_to_wan21(
            ws,
            elixir_id=str(elixir_obj["elixir_id"]),
            execute_live=False,
            extra_prompt=f"Ep{ep_idx}/{ep_count}: {ep_topic}",
        )
        wan21_obj = wan21_res["dispatch"]

        pub_res = build_four_platform_publish_pack(
            ws,
            topic=ep_topic,
            cantonese_hook=f"第{ep_idx}集承接「{prev_hook[:18]}」：{mat_names[0]}唤醒{s1['name']}！",
            contrarian_thesis=f"以「{' + '.join(mat_names)}」构筑跨集连贯东方生机视觉文法，拒绝单集消耗品。",
            visual_motif=str(elixir_obj.get("blended_palette") or ""),
            language=language,
            source_run_dir=str((elixir_obj.get("film") or {}).get("rel_dir") or ""),
        )
        pub_pack = pub_res.get("pack") if isinstance(pub_res.get("pack"), dict) else (pub_res if isinstance(pub_res, dict) else {})
        pub_summary = {
            "pack_id": str(pub_pack.get("pack_id") or ""),
            "status": str(pub_pack.get("status") or "awaiting_human_publish_approval"),
            "platforms_count": len(pub_pack.get("platforms") or {}),
            "rel_dir": str(pub_pack.get("rel_dir") or ""),
            "manifest_sha256": str(
                pub_pack.get("bundle_sha256")
                or pub_pack.get("manifest_sha256")
                or pub_pack.get("checklist_sha256")
                or ""
            ),
            "auto_published": False,
        }
        next_hook = f"{mat_names[2]}伏笔直指第{ep_idx + 1}集" if ep_idx < ep_count else "九宫合璧 · 圆满收官"
        episode_receipts.append({
            "episode": ep_idx,
            "topic": ep_topic,
            "material_codes": ep_mats,
            "material_names": mat_names,
            "skill_codes": ep_skills,
            "combo_name": combo_obj.get("name"),
            "tide_audio_id": tide_obj.get("audio_id"),
            "elixir_id": elixir_obj.get("elixir_id"),
            "elixir_name": elixir_obj.get("name"),
            "elixir_grade": elixir_obj.get("grade"),
            "elixir_audio_id": elixir_obj.get("audio_id"),
            "film": elixir_obj.get("film"),
            "wan21_tier": wan21_obj.get("resolved_tier"),
            "wan21_workflow_file": wan21_obj.get("workflow_file"),
            "publish_pack": pub_summary,
            "continuity_from": prev_hook,
            "continuity_to": next_hook,
        })
        prev_hook = next_hook

    grim_res = s72.generate_72_grimoire_html(ws, title=f"Muse 九宫连载总谱 · {clean_title[:24]}")
    grim_obj = grim_res["grimoire"]

    bible_lines = [
        f"# Muse 九宫灵境多集连载批产圣经 ({batch_id})",
        "",
        f"- **连载名称**：{clean_title}",
        f"- **总集数**：`{ep_count}` 集",
        f"- **四平台宣发策略**：全部 `awaiting_human_publish_approval`（严禁自动外发，等待人工签批）",
        "",
        "## 分集灵材 × 72 变 × 灵丹 × Wan 2.1 × 宣发包清单",
    ]
    for ep in episode_receipts:
        bible_lines.extend([
            f"### 第 {ep['episode']} 集 · {ep['topic']}",
            f"- **珍稀灵材**：`{' + '.join(ep['material_names'])}` (`{'/'.join(ep['material_codes'])}`)",
            f"- **72 变共振**：`{' × '.join(ep['skill_codes'])}`（合体《{ep['combo_name']}》）",
            f"- **生机灵丹**：《{ep['elixir_name']}》（{ep['elixir_grade']}） · Wan 2.1 `{ep['wan21_tier']}`",
            f"- **四平台宣发包**：`{ep['publish_pack']['pack_id']}`（{ep['publish_pack']['platforms_count']} 平台草稿 · 人工签批待发）",
            f"- **剧情伏笔**：承接「{ep['continuity_from']}」 → 引出「{ep['continuity_to']}」",
            "",
        ])
    bible_path = bdir / "SERIES_NINE_PALACE_BIBLE.md"
    bible_path.write_text("\n".join(bible_lines), encoding="utf-8")

    release_zip_receipt: dict[str, Any] | None = None
    if auto_package_zip:
        zip_id = f"serzip_{stamp}_{uuid.uuid4().hex[:6]}"
        out_root = ws / "artifacts" / "soul_72_skills" / "release_zips"
        out_root.mkdir(parents=True, exist_ok=True)
        zip_path = out_root / f"{zip_id}.zip"
        manifest_entries: list[dict[str, Any]] = []
        seen_arcs: set[str] = set()
        soundscapes_dir = s72._skills_root(ws) / "soundscapes"
        with s72.zipfile.ZipFile(zip_path, "w", compression=s72.zipfile.ZIP_DEFLATED) as zf:
            s72._add_path_to_release_zip(ws, zf, bible_path, "00_series_bible", manifest_entries, seen_arcs)
            for ep in episode_receipts:
                ep_prefix = f"ep{ep['episode']:02d}"
                for akey in ("tide_audio_id", "elixir_audio_id"):
                    aid = str(ep.get(akey) or "").strip()
                    if aid and (soundscapes_dir / f"{aid}.wav").is_file():
                        s72._add_path_to_release_zip(ws, zf, soundscapes_dir / f"{aid}.wav", f"{ep_prefix}/audio_wav", manifest_entries, seen_arcs)
                wf_rel = str(ep.get("wan21_workflow_file") or "")
                if wf_rel:
                    s72._add_path_to_release_zip(ws, zf, ws / wf_rel, f"{ep_prefix}/wan21_12gb", manifest_entries, seen_arcs)
                ep_pub = ep.get("publish_pack")
                if isinstance(ep_pub, dict) and ep_pub.get("rel_dir"):
                    s72._add_path_to_release_zip(ws, zf, ws / str(ep_pub["rel_dir"]), f"{ep_prefix}/publish_4platforms", manifest_entries, seen_arcs)
                ep_film = ep.get("film")
                if isinstance(ep_film, dict) and ep_film.get("rel_dir"):
                    s72._add_path_to_release_zip(ws, zf, ws / str(ep_film["rel_dir"]), f"{ep_prefix}/film_9x16", manifest_entries, seen_arcs)
            if grim_obj.get("latest_rel_path"):
                s72._add_path_to_release_zip(ws, zf, ws / str(grim_obj["latest_rel_path"]), "99_grimoire_offline", manifest_entries, seen_arcs)
            rel_man = {
                "schema_version": "muse_sovereign_release_zip_v1",
                "zip_id": zip_id,
                "created_at": s72._now_iso(),
                "source_kind": "series_nine_palace_batch",
                "source_id": batch_id,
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
            "created_at": s72._now_iso(),
            "source_kind": "series_nine_palace_batch",
            "source_id": batch_id,
            "label": f"{clean_title[:48]} ({ep_count}集全套)",
            "filename": zip_path.name,
            "rel_path": zip_path.relative_to(ws).as_posix(),
            "size_bytes": len(zbytes),
            "files_count": len(manifest_entries) + 1,
            "zip_sha256": zsha,
            "secret_free": True,
            "user_track_excluded": True,
        }
        s72._append_jsonl(s72._release_zips_log_path(ws), release_zip_receipt)

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    batch_obj: dict[str, Any] = {
        "schema_version": "muse_series_nine_palace_batch_v1",
        "batch_id": batch_id,
        "created_at": s72._now_iso(),
        "series_title": clean_title,
        "episodes_count": ep_count,
        "episodes": episode_receipts,
        "bible_rel_path": bible_path.relative_to(ws).as_posix(),
        "grimoire_rel_path": grim_obj.get("latest_rel_path"),
        "release_zip": release_zip_receipt,
        "all_publish_packs_manual_only": True,
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    batch_sha256 = hashlib.sha256(
        json.dumps(batch_obj, ensure_ascii=False, indent=2).encode("utf-8")
    ).hexdigest()
    batch_obj["manifest_sha256"] = batch_sha256
    (bdir / "series_symphony_manifest.json").write_text(
        json.dumps(batch_obj, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    s72._append_jsonl(s72._series_symphony_log_path(ws), batch_obj)
    state_after = s72.compute_cultivation_realm_state(ws)
    milestones_after = s72.compute_spirit_milestones(ws)
    mem = s72._record_agent_episode(
        ws,
        f"九宫灵境多集连载批产完成《{clean_title[:24]}》（{ep_count} 集全套 · 每集含四平台待签批宣发包 · SHA-256={batch_sha256[:12]}）。",
        source="soul_72_transformations:run_series_nine_palace_batch",
    )
    return {
        "ok": True,
        "series_batch": batch_obj,
        "release_zip": release_zip_receipt,
        "grimoire": grim_obj,
        "cultivation_realm": state_after,
        "milestones": milestones_after,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }


def run_series_72_schedule(
    workspace_root: str | Path,
    *,
    series_title: str = "",
    episodes: int = 3,
    material_code: str = "",
    language: str = "zh-HK",
) -> dict[str, Any]:
    """Orchestrate a multi-episode (2..6) continuous 72-Transformation creative series infused with rare vitality materials."""
    s72 = _deps()
    ws = Path(workspace_root).resolve()
    t0 = time.perf_counter()
    clean_title = str(series_title or "").strip()[:80] or "扶桑灵潮纪：东方生机赛博修仙系列正传"
    ep_count = max(2, min(6, int(episodes or 3)))
    all_mats = s72._all_spirit_materials(ws)
    mat_lookup = s72._material_lookup(ws)
    req_mat = mat_lookup.get(str(material_code or "").strip().upper())

    series_id = f"series_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    sdir = s72._skills_root(ws) / "series" / series_id
    sdir.mkdir(parents=True, exist_ok=True)

    # Distinct high-synergy 2-skill micro-chains per episode
    ep_skill_pairs: tuple[tuple[str, str, str], ...] = (
        ("T37", "T02", "启灵序幕：梦境母题与反常识灵火"),
        ("T22", "T31", "灵韵塑形：视觉基因杂交与五声生机配乐"),
        ("T05", "T52", "破局升华：四维思辨复盘与出海钩子"),
        ("T40", "T33", "世界延展：跨集伏笔体系与钟磬转场"),
        ("T13", "T24", "去伪存真：套话扫描与电影高反差调色"),
        ("T18", "T65", "归元收官：全局遥测复盘与主权证据封存"),
    )

    episode_receipts: list[dict[str, Any]] = []
    carry_hook = f"系列总纲《{clean_title}》：以珍稀灵材与生机希望重构东方赛博修仙幻境"
    md_lines = [
        f"# 多集连贯 72 变跨集编排圣经 · 《{clean_title}》",
        "",
        f"- **系列编号**：`{series_id}` · **总集数**：`{ep_count}` 集 · **语种**：`{language}`",
        "",
    ]

    for idx in range(ep_count):
        ep_num = idx + 1
        c1, c2, arc_label = ep_skill_pairs[idx % len(ep_skill_pairs)]
        mat = req_mat if (idx == 0 and req_mat) else all_mats[(idx * 3 + len(clean_title)) % len(all_mats)]
        ep_intent = f"《{clean_title}》第 {ep_num}/{ep_count} 集（{arc_label}）｜注入灵材「{mat['name']}({mat['grade']})」：{mat['creative_hook']}｜承接前序：{carry_hook[:90]}"

        step_outputs: list[dict[str, Any]] = []
        for code in (c1, c2):
            c_res = s72.cast_transformation(ws, code_or_name=code, intent=ep_intent, language=language, use_local_llm=False)
            cast_obj = c_res.get("cast") or c_res
            out_obj = cast_obj.get("output") or {}
            step_outputs.append({
                "code": code,
                "name": s72._BY_CODE[code]["name"],
                "summary": str(out_obj.get("summary") or cast_obj.get("summary") or f"已施展 {code}")[:180],
            })

        carry_hook = f"第{ep_num}集以「{mat['name']}」收束，留白引出下一集灵潮跃迁"
        ep_rec = {
            "episode": ep_num,
            "arc_label": arc_label,
            "material_code": mat["code"],
            "material_name": mat["name"],
            "material_grade": mat["grade"],
            "visual_palette": mat["visual_palette"],
            "vitality_note": mat["vitality_note"],
            "skill_codes": [c1, c2],
            "steps": step_outputs,
            "continuity_bridge": carry_hook,
        }
        episode_receipts.append(ep_rec)
        md_lines.extend([
            f"## 第 {ep_num} 集 · {arc_label}",
            f"- **绑定灵材**：`{mat['code']}` {mat['name']}（{mat['grade']} · {mat['visual_palette']}）",
            f"- **生机母题**：{mat['vitality_note']}",
            f"- **72 变编排**：`{c1}`（{s72._BY_CODE[c1]['name']}）→ `{c2}`（{s72._BY_CODE[c2]['name']}）",
            f"- **产出摘要**：{' / '.join(s['summary'] for s in step_outputs)}",
            f"- **下集伏笔**：{carry_hook}",
            "",
        ])

    bible_path = sdir / "SERIES_BIBLE_AND_SCHEDULE.md"
    bible_path.write_text("\n".join(md_lines), encoding="utf-8")

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    series_obj = {
        "schema_version": "muse_72_series_schedule_v1",
        "series_id": series_id,
        "title": clean_title,
        "created_at": s72._now_iso(),
        "language": language,
        "episodes_count": ep_count,
        "total_skill_casts": ep_count * 2,
        "bible_rel_path": str(bible_path.relative_to(ws)).replace("\\", "/"),
        "episodes": episode_receipts,
        "elapsed_ms": elapsed_ms,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    manifest_sha256 = hashlib.sha256(json.dumps(series_obj, ensure_ascii=False, indent=2).encode("utf-8")).hexdigest()
    series_obj["manifest_sha256"] = manifest_sha256
    (sdir / "series_manifest.json").write_text(json.dumps(series_obj, ensure_ascii=False, indent=2), encoding="utf-8")

    s72._append_jsonl(s72._series_log_path(ws), series_obj)
    state_after = s72.compute_cultivation_realm_state(ws)
    mem = s72._record_agent_episode(
        ws,
        f"完成多集连贯 72 变跨集编排《{clean_title}》（共 {ep_count} 集 · {ep_count * 2} 步施法 · {elapsed_ms}ms · SHA-256={manifest_sha256[:12]}）。",
        source="soul_72_transformations:run_series_72_schedule",
    )
    return {
        "ok": True,
        "series": series_obj,
        "cultivation_realm": state_after,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }

