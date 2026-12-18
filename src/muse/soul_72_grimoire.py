"""HTML Grimoire renderer extracted from ``muse.soul_72_transformations``."""

from __future__ import annotations

import base64
import hashlib
import html as _html
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _core() -> Any:
    from muse import soul_72_transformations

    return soul_72_transformations


def read_latest_grimoire_html(workspace_root: str | Path) -> dict[str, Any]:
    """Read the latest offline 72-Transformation Grimoire HTML for in-app desktop exhibition viewing (read-only)."""
    ws = Path(workspace_root).resolve()
    latest_path = _core()._skills_root(ws) / "grimoire" / "latest.html"
    grimoires = _core()._read_jsonl(_core()._grimoires_log_path(ws), limit=1)
    receipt = grimoires[0] if grimoires else None
    if not latest_path.is_file():
        return {"ok": True, "exists": False, "html": "", "grimoire": receipt}
    html_text = latest_path.read_text(encoding="utf-8", errors="replace")
    return {
        "ok": True,
        "exists": True,
        "html": html_text,
        "html_bytes": len(html_text.encode("utf-8")),
        "grimoire": receipt,
    }


def generate_72_grimoire_html(
    workspace_root: str | Path,
    *,
    title: str = "",
) -> dict[str, Any]:
    """Generate a self-contained, zero-CDN, secret-free interactive offline HTML 72-Transformation Grimoire & Exhibition Hall."""
    ws = Path(workspace_root).resolve()
    snap = _core().build_72_skills_snapshot(ws, limit=20)
    radar = snap.get("evolution_radar") or _core().recommend_72_evolution(ws)
    cult = snap.get("cultivation_realm") or _core().compute_cultivation_realm_state(ws)
    clean_title = str(title or "").strip()[:60] or "Muse 七十二变总谱图鉴 × 灵境生机展厅"
    esc_title = _html.escape(clean_title)
    grimoire_id = f"grimoire_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    gdir = _core()._skills_root(ws) / "grimoire"
    gdir.mkdir(parents=True, exist_ok=True)

    # Render Phase 18 Cultivation Realm & 16 Rare Spirit Materials showcase cards
    cur_r = cult.get("current_realm") or {}
    act_t = cult.get("active_tide") or {}
    cur_r_name = _html.escape(str(cur_r.get("name") or "凡尘启灵"))
    cur_r_motto = _html.escape(str(cur_r.get("motto") or ""))
    act_t_name = _html.escape(str(act_t.get("name") or "扶桑曙光灵潮"))
    act_t_phrase = _html.escape(str(act_t.get("vitality_phrase") or ""))
    act_t_idx = int(act_t.get("spirit_tide_index") or 80)
    spirit_power_val = int(cult.get("spirit_power") or 0)
    realm_pct = float(cult.get("progress_pct") or 0.0)

    mat_cards_parts: list[str] = []
    for mat in cult.get("materials") or _core().SPIRIT_MATERIALS_CATALOG:
        m_code = _html.escape(str(mat.get("code") or ""))
        m_name = _html.escape(str(mat.get("name") or ""))
        m_grade = _html.escape(str(mat.get("grade") or ""))
        m_elem = _html.escape(str(mat.get("element") or ""))
        m_pal = _html.escape(str(mat.get("visual_palette") or ""))
        m_note = _html.escape(str(mat.get("vitality_note") or ""))
        m_aura = int(mat.get("aura_power") or 0)
        m_unlocked = bool(mat.get("unlocked", True))
        u_cls = " awakened" if m_unlocked else ""
        mat_cards_parts.append(
            f'<div class="ex-card{u_cls}"><div class="row"><b>{m_code} {m_name}</b><span class="pill">{m_grade} · {m_elem} · +{m_aura}灵力</span></div>'
            f'<p>{m_note}</p><small>色板：{m_pal}</small></div>'
        )
    series_rows = cult.get("recent_series") or []
    series_html_parts: list[str] = []
    for sr in series_rows[:8]:
        sr_t = _html.escape(str(sr.get("title") or ""))
        sr_ep = int(sr.get("episodes_count") or 0)
        sr_sha = _html.escape(str(sr.get("manifest_sha256") or "")[:14])
        ep_tags = " / ".join(_html.escape(str(e.get("material_name") or "")) for e in (sr.get("episodes") or [])[:4])
        series_html_parts.append(
            f'<div class="ex-card"><div class="row"><b>{sr_t}</b><span class="pill">共 {sr_ep} 集</span></div>'
            f'<p>注入灵材：{ep_tags or "标准灵脉"}</p><small>SHA-256 {sr_sha}…</small></div>'
        )
    series_section_html = "".join(series_html_parts) if series_html_parts else '<div class="empty">暂无跨集编排记录，可在 Muse 灵枢工作台或 CLI 一键编排多集系列正传。</div>'
    elixir_rows = cult.get("recent_elixirs") or []
    elixir_html_parts: list[str] = []
    for ex in elixir_rows[:10]:
        ex_name = _html.escape(str(ex.get("name") or ""))
        ex_grade = _html.escape(str(ex.get("grade") or ""))
        ex_mats = _html.escape(" + ".join(str(x) for x in (ex.get("material_names") or ex.get("material_codes") or [])))
        ex_pal = _html.escape(str(ex.get("blended_palette") or ""))
        ex_sha = _html.escape(str(ex.get("manifest_sha256") or "")[:14])
        elixir_html_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>{ex_name}</b><span class="pill">{ex_grade} · +{int(ex.get("elixir_power") or 0)}灵力</span></div>'
            f'<p>{ex_mats} · {ex_pal}</p><small>绑定 {_html.escape(str(ex.get("skill_code") or ""))} · SHA-256 {ex_sha}…</small></div>'
        )
    elixirs_section_html = "".join(elixir_html_parts) if elixir_html_parts else '<div class="empty">暂无炼丹融合配方，可在灵枢工作台或 CLI 融合 2–3 味珍稀灵材开炉炼丹。</div>'

    milestones_snap = snap.get("milestones") or _core().compute_spirit_milestones(ws)
    ms_html_parts: list[str] = []
    for ms in milestones_snap.get("items") or []:
        ms_cls = "ex-card awakened" if ms.get("unlocked") else "ex-card"
        ms_icon = _html.escape(str(ms.get("icon") or "✦"))
        ms_name = _html.escape(str(ms.get("name") or ""))
        ms_tier = _html.escape(str(ms.get("tier") or ""))
        ms_desc = _html.escape(str(ms.get("description") or ""))
        ms_cur = int(ms.get("current_value") or 0)
        ms_tgt = int(ms.get("target_value") or 1)
        ms_pct = float(ms.get("progress_pct") or 0.0)
        ms_badge = "已达成" if ms.get("unlocked") else f"{ms_cur}/{ms_tgt}"
        ms_html_parts.append(
            f'<div class="{ms_cls}"><div class="row"><b>{ms_icon} {ms_name}</b><span class="pill">{ms_tier} · {ms_badge}</span></div>'
            f'<p>{ms_desc}</p><div class="bar"><div class="fill" style="width:{max(4.0, ms_pct)}%"></div></div></div>'
        )
    milestones_section_html = "".join(ms_html_parts)
    wan21_rows = snap.get("recent_wan21_dispatches") or []
    wan21_html_parts: list[str] = []
    for wd in wan21_rows[:8]:
        wd_name = _html.escape(str(wd.get("elixir_name") or ""))
        wd_tier = _html.escape(str(wd.get("resolved_tier") or "S1"))
        wd_st = _html.escape(str(wd.get("comfyui_status") or ""))
        wd_wf = _html.escape(str(wd.get("workflow_file") or ""))
        wd_sha = _html.escape(str(wd.get("manifest_sha256") or "")[:14])
        wan21_html_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>{wd_name}</b><span class="pill">12GB {wd_tier} · {wd_st}</span></div>'
            f'<p>工作流：{wd_wf}</p><small>SHA-256 {wd_sha}…</small></div>'
        )
    wan21_section_html = "".join(wan21_html_parts) if wan21_html_parts else '<div class="empty">暂无灵丹直推 Wan 2.1 记录，可在灵材炼丹工坊一键生成 12GB 安全档位视频工作流。</div>'
    sym_rows = snap.get("recent_grand_symphonies") or []
    sym_html_parts: list[str] = []
    for sr in sym_rows[:6]:
        sr_topic = _html.escape(str(sr.get("topic") or ""))
        sr_grade = _html.escape(str(sr.get("elixir_grade") or ""))
        sr_tier = _html.escape(str(sr.get("wan21_tier") or "S1"))
        sr_pub = sr.get("publish_pack") if isinstance(sr.get("publish_pack"), dict) else {}
        sr_pub_id = _html.escape(str(sr_pub.get("pack_id") or "待生成"))
        sr_sha = _html.escape(str(sr.get("manifest_sha256") or "")[:14])
        sym_html_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>{sr_topic}</b><span class="pill">{sr_grade} · Wan 2.1 {sr_tier}</span></div>'
            f'<p>宣发包：{sr_pub_id}（人工签批待发 · 零自动外发）</p><small>{int(sr.get("elapsed_ms") or 0)}ms · SHA-256 {sr_sha}…</small></div>'
        )
    symphonies_section_html = "".join(sym_html_parts) if sym_html_parts else '<div class="empty">暂无九宫灵境交响大成作品，可在工作台一键贯通七阶全链路。</div>'

    # Phase 24: Grimoire Section 10 — Custom Forged Materials (M17+), Multi-Episode Series Bibles & Sovereign Release ZIP SHA-256 Vault
    custom_mat_rows = [m for m in (cult.get("materials") or []) if m.get("custom")]
    custom_mat_html_parts: list[str] = []
    for cm in custom_mat_rows[:12]:
        cm_code = _html.escape(str(cm.get("code") or ""))
        cm_name = _html.escape(str(cm.get("name") or ""))
        cm_grade = _html.escape(str(cm.get("grade") or ""))
        cm_elem = _html.escape(str(cm.get("element") or ""))
        cm_pal = _html.escape(str(cm.get("visual_palette") or ""))
        cm_note = _html.escape(str(cm.get("vitality_note") or ""))
        cm_sha = _html.escape(str(cm.get("material_sha256") or "")[:14])
        cm_aura = int(cm.get("aura_power") or 0)
        cm_hz = float(cm.get("sonic_freq_hz") or 528.0)
        custom_mat_html_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>自炼 · {cm_code} {cm_name}</b><span class="pill">{cm_grade} · {cm_elem} · +{cm_aura}灵力 · {cm_hz}Hz</span></div>'
            f'<p>{cm_note}</p><small>色板：{cm_pal} · SHA-256 {cm_sha}…</small></div>'
        )
    custom_mats_section_html = "".join(custom_mat_html_parts) if custom_mat_html_parts else '<div class="empty">暂无自炼珍稀灵材（M17+），可在 Muse 灵枢工作台 Section 9「自炼灵材锻造炉」打造专属灵材。</div>'

    series_sym_rows = cult.get("recent_series_symphonies") or []
    series_sym_html_parts: list[str] = []
    for sb in series_sym_rows[:6]:
        sb_title = _html.escape(str(sb.get("series_title") or ""))
        sb_eps = int(sb.get("episodes_count") or 0)
        sb_sha = _html.escape(str(sb.get("manifest_sha256") or "")[:14])
        sb_ms = int(sb.get("elapsed_ms") or 0)
        sb_zip = sb.get("release_zip") if isinstance(sb.get("release_zip"), dict) else {}
        sb_zip_name = _html.escape(str(sb_zip.get("filename") or "未打包"))
        series_sym_html_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>连载 · {sb_title}</b><span class="pill">{sb_eps} 集九宫批产 · 人工签批待发</span></div>'
            f'<p>成品包：{sb_zip_name} · 严守零自动外发</p><small>{sb_ms}ms · SHA-256 {sb_sha}…</small></div>'
        )
    series_sym_section_html = "".join(series_sym_html_parts) if series_sym_html_parts else '<div class="empty">暂无九宫多集连载批产记录，可在工作台实时 SSE 批产 2–6 集连载。</div>'

    rzip_rows = cult.get("recent_release_zips") or []
    rzip_html_parts: list[str] = []
    for rz in rzip_rows[:8]:
        rz_file = _html.escape(str(rz.get("filename") or ""))
        rz_label = _html.escape(str(rz.get("label") or ""))
        rz_cnt = int(rz.get("files_count") or 0)
        rz_kb = max(1, int(round(int(rz.get("size_bytes") or 0) / 1024)))
        rz_sha = _html.escape(str(rz.get("zip_sha256") or "")[:16])
        rz_sf = "无密文核验" if rz.get("secret_free", True) else "待核验"
        rzip_html_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>ZIP · {rz_file}</b><span class="pill">{rz_cnt} 文件 · {rz_kb} KB · {rz_sf}</span></div>'
            f'<p>{rz_label}</p><small>ZIP SHA-256 {rz_sha}…</small></div>'
        )
    release_zips_section_html = "".join(rzip_html_parts) if rzip_html_parts else '<div class="empty">暂无离线无密文主权成品 ZIP 记录，可在九宫大成卡一键打包下载。</div>'

    # Phase 26: Section 11 — Multi-Material Resonance Soundscapes (with inline SVG waveforms) & 4-Platform Sign-Off Ledger
    mix_rows = _core().list_spirit_mixes(ws, limit=8)
    mix_html_parts: list[str] = []
    for mx_idx, mx in enumerate(mix_rows[:8]):
        mx_title = _html.escape(str(mx.get("title") or ""))
        mx_codes = _html.escape(" + ".join(str(c) for c in (mx.get("material_codes") or [])))
        mx_style = _html.escape(str(mx.get("style") or "vitality_chord"))
        mx_syn = int(mx.get("synergy_score") or 88)
        mx_elems = _html.escape(" / ".join(f"{k}×{v}" for k, v in (mx.get("elements_balance") or {}).items()))
        mx_sha = _html.escape(str((mx.get("audio") or {}).get("sha256") or mx.get("mix_sha256") or "")[:14])
        mx_svg = str(mx.get("waveform_svg") or _core()._build_mix_waveform_svg(mx.get("frequencies_hz") or [432.0, 528.0], mx_style))
        inline_audio_html = ""
        if mx_idx == 0 and mx.get("wav_rel_path"):
            wav_p = (ws / str(mx["wav_rel_path"])).resolve()
            if wav_p.is_relative_to(ws) and wav_p.is_file() and wav_p.stat().st_size <= 650_000:
                wav_b64 = base64.b64encode(wav_p.read_bytes()).decode("ascii")
                inline_audio_html = f'<audio controls preload="none" style="width:100%;margin-top:6px;height:32px;" src="data:audio/wav;base64,{wav_b64}"></audio>'
        mix_html_parts.append(
            f'<div class="ex-card awakened"><div class="row"><b>{mx_title}</b><span class="pill">{mx_codes} · 契合 {mx_syn}/99</span></div>'
            f'<div style="margin:6px 0;">{mx_svg}</div>'
            f'{inline_audio_html}'
            f'<small>{mx_style} · 五行 {mx_elems} · WAV SHA-256 {mx_sha}…</small></div>'
        )
    mixes_section_html = "".join(mix_html_parts) if mix_html_parts else '<div class="empty">暂无多灵材共鸣混音音景，可在 Section 9 混音炼声工坊或 CLI 自由混合 2–5 味灵材。</div>'

    signoff_ledger_snap = _core().build_four_platform_signoff_ledger(ws, limit=12)
    ledger_rows = signoff_ledger_snap.get("entries") or []
    ledger_html_parts: list[str] = []
    for lg in ledger_rows[:10]:
        lg_id = _html.escape(str(lg.get("pack_id") or ""))
        lg_topic = _html.escape(str(lg.get("topic") or "")[:72])
        lg_ok = bool(lg.get("approved"))
        lg_badge = f"已签批 · {_html.escape(str(lg.get('approved_by') or 'user'))}" if lg_ok else "待人工签批"
        lg_when = _html.escape(str(lg.get("approved_at") or lg.get("created_at") or "")[:19])
        lg_sha = _html.escape(str(lg.get("checklist_sha256") or "")[:14])
        ledger_html_parts.append(
            f'<div class="ex-card{" awakened" if lg_ok else ""}"><div class="row"><b>{lg_id}</b><span class="pill">{lg_badge}</span></div>'
            f'<p>{lg_topic}</p><small>manual_by_human_only · {lg_when} · 清单 SHA-256 {lg_sha}…</small></div>'
        )
    signoff_section_html = "".join(ledger_html_parts) if ledger_html_parts else '<div class="empty">暂无四平台人工签发记录（所有宣发包严格遵循 manual_by_human_only 零自动外发）。</div>'

    # Render realm radar cards
    radar_html_parts: list[str] = []
    for rr in radar.get("realm_radar") or []:
        r_name = _html.escape(str(rr.get("name") or ""))
        r_acc = _html.escape(str(rr.get("accent") or "#f5c542"))
        r_cov = float(rr.get("coverage_pct") or 0.0)
        r_aw = int(rr.get("awakened") or 0)
        r_tot = int(rr.get("total") or 9)
        r_xp = int(rr.get("total_xp") or 0)
        radar_html_parts.append(
            f'<div class="radar-card" style="--accent:{r_acc}">'
            f'<div class="row"><b>{r_name}</b><span>{r_aw}/{r_tot} ({r_cov}%) · {r_xp} XP</span></div>'
            f'<div class="bar"><div class="fill" style="width:{max(4.0, r_cov)}%"></div></div>'
            f'</div>'
        )

    # Render realm filter buttons
    filter_btns = ['<button class="fbtn active" data-realm="all">全部 72 变</button>']
    for r in _core().REALMS:
        rk = _html.escape(r["key"])
        rn = _html.escape(r["name"])
        filter_btns.append(f'<button class="fbtn" data-realm="{rk}">{rn}</button>')

    # Render all 72 skill cards
    skill_cards_parts: list[str] = []
    for sk in snap.get("skills") or []:
        s_code = _html.escape(str(sk.get("code") or ""))
        s_name = _html.escape(str(sk.get("name") or ""))
        s_realm = _html.escape(str(sk.get("realm") or ""))
        s_rname = _html.escape(str(sk.get("realm_name") or ""))
        s_elem = _html.escape(str(sk.get("element") or ""))
        s_tag = _html.escape(str(sk.get("tagline") or ""))
        s_bind = _html.escape(str(sk.get("engine_binding") or ""))
        s_hz = int(float(sk.get("motif_hz") or 220.0))
        s_lv = int(sk.get("level") or 1)
        s_casts = int(sk.get("casts") or 0)
        search_key = _html.escape(f"{sk.get('code','')} {sk.get('name','')} {sk.get('realm_name','')} {sk.get('tagline','')} {sk.get('engine_binding','')}".lower())
        aw_cls = " awakened" if s_casts > 0 else ""
        skill_cards_parts.append(
            f'<article class="skill-card{aw_cls}" data-realm="{s_realm}" data-search="{search_key}">'
            f'<div class="row"><span class="code">{s_code} · {s_elem}</span><span class="lv">LV.{s_lv} ({s_casts}次)</span></div>'
            f'<h3>{s_name}</h3>'
            f'<p>{s_tag}</p>'
            f'<div class="meta">{s_rname} · {s_hz}Hz · <code>{s_bind}</code></div>'
            f'</article>'
        )

    # Render combos, templates, chains, arenas exhibition rows
    combos = snap.get("combos") or []
    templates = snap.get("chain_templates") or []
    chains = snap.get("recent_chains") or []
    arenas = snap.get("recent_arenas") or []
    swarms = snap.get("recent_swarms") or []

    def _render_list(items: list[dict[str, Any]], kind: str) -> str:
        if not items:
            return '<div class="empty">暂无记录，可在 Muse 灵枢工作台或 CLI 一键生成。</div>'
        out: list[str] = []
        for it in items[:12]:
            if kind == "combo":
                title_t = _html.escape(str(it.get("name") or ""))
                sub_t = _html.escape(" + ".join(str(x) for x in (it.get("source_codes") or [])))
                body_t = _html.escape(str(it.get("synergy_lens") or it.get("intent") or ""))
                foot_t = f"指纹 {_html.escape(str(it.get('fingerprint') or ''))}"
            elif kind == "template":
                title_t = _html.escape(str(it.get("name") or ""))
                sub_t = _html.escape(" → ".join(str(x) for x in (it.get("codes") or [])))
                body_t = _html.escape(str(it.get("default_goal") or ""))
                foot_t = f"已运行 {int(it.get('run_count') or 0)} 次 · 指纹 {_html.escape(str(it.get('fingerprint') or ''))}"
            elif kind == "arena":
                title_t = f"Arm {_html.escape(str(it.get('winner_arm') or 'A'))} 胜出（+Δ{it.get('score_delta', 0)}）"
                sub_t = _html.escape(" → ".join(str(x) for x in (it.get("winning_codes") or [])))
                body_t = _html.escape(str(it.get("goal") or ""))
                foot_t = f"SHA-256 {_html.escape(str(it.get('arena_sha256') or '')[:14])}…"
            else:
                title_t = _html.escape(str(it.get("chain_id") or it.get("swarm_id") or ""))
                sub_t = _html.escape(" → ".join(str(x) for x in (it.get("skill_codes") or [])))
                body_t = _html.escape(str(it.get("goal") or it.get("topic") or ""))
                sha_v = str(it.get("manifest_sha256") or "")[:14]
                foot_t = f"{int(it.get('elapsed_ms') or 0)}ms" + (f" · SHA-256 {_html.escape(sha_v)}…" if sha_v else "")
            out.append(
                f'<div class="ex-card"><div class="row"><b>{title_t}</b><span class="pill">{sub_t}</span></div>'
                f'<p>{body_t}</p><small>{foot_t}</small></div>'
            )
        return "".join(out)

    gen_at = _html.escape(_core()._now_iso())
    summary = snap.get("summary") or {}
    from muse.soul_72_phase27_studio import render_phase27_grimoire_section12_html
    from muse.soul_72_phase28_studio import render_phase28_grimoire_section13_html
    from muse.soul_72_phase29_studio import render_phase29_grimoire_section14_html
    from muse.soul_72_phase30_studio import render_phase30_grimoire_section15_html
    from muse.soul_72_phase31_studio import render_phase31_grimoire_section16_html
    from muse.soul_72_phase32_studio import render_phase32_grimoire_section17_html
    from muse.soul_72_phase33_studio import render_phase33_grimoire_section18_html
    from muse.soul_72_phase34_studio import render_phase34_grimoire_section19_html
    from muse.soul_72_phase35_studio import render_phase35_grimoire_section20_html
    from muse.soul_72_phase36_studio import render_phase36_grimoire_section21_html
    from muse.soul_72_phase37_studio import render_phase37_grimoire_section22_html
    from muse.soul_72_phase38_studio import render_phase38_grimoire_section23_html
    phase27_section12_html = render_phase27_grimoire_section12_html(ws)
    phase28_section13_html = render_phase28_grimoire_section13_html(ws)
    phase29_section14_html = render_phase29_grimoire_section14_html(ws)
    phase30_section15_html = render_phase30_grimoire_section15_html(ws)
    phase31_section16_html = render_phase31_grimoire_section16_html(ws)
    phase32_section17_html = render_phase32_grimoire_section17_html(ws)
    phase33_section18_html = render_phase33_grimoire_section18_html(ws)
    phase34_section19_html = render_phase34_grimoire_section19_html(ws)
    phase35_section20_html = render_phase35_grimoire_section20_html(ws)
    phase36_section21_html = render_phase36_grimoire_section21_html(ws)
    phase37_section22_html = render_phase37_grimoire_section22_html(ws)
    phase38_section23_html = render_phase38_grimoire_section23_html(ws)
    html_doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{esc_title}</title>
<style>
  :root {{ --bg:#0b0d12; --card:#141822; --line:rgba(245,197,66,.22); --gold:#f5c542; --cyan:#38e8d4; --text:#f3efe6; --dim:#a8a296; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; background:radial-gradient(circle at 15% 0%,rgba(245,197,66,.12),transparent 45%),var(--bg); color:var(--text); line-height:1.55; }}
  main {{ max-width:1240px; margin:0 auto; padding:28px 20px 60px; }}
  header {{ display:flex; flex-wrap:wrap; justify-content:space-between; gap:14px; align-items:flex-end; border-bottom:1px solid var(--line); padding-bottom:18px; margin-bottom:22px; }}
  h1 {{ margin:0; font-size:26px; letter-spacing:.5px; color:var(--gold); }}
  h2 {{ margin:26px 0 12px; font-size:17px; color:var(--gold); }}
  .stats {{ display:flex; flex-wrap:wrap; gap:8px; }}
  .pill {{ font-size:12px; padding:3px 9px; border-radius:999px; border:1px solid var(--line); background:rgba(245,197,66,.08); color:var(--gold); }}
  .radar-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:10px; }}
  .radar-card,.ex-card,.skill-card {{ background:var(--card); border:1px solid rgba(255,255,255,.09); border-radius:12px; padding:12px 14px; }}
  .skill-card.awakened {{ border-color:rgba(245,197,66,.55); }}
  .row {{ display:flex; justify-content:space-between; align-items:center; gap:8px; font-size:12.5px; }}
  .bar {{ height:6px; border-radius:99px; background:rgba(255,255,255,.08); margin-top:8px; overflow:hidden; }}
  .fill {{ height:100%; border-radius:99px; background:var(--accent,var(--gold)); }}
  .controls {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:16px 0; }}
  .fbtn {{ background:rgba(255,255,255,.05); color:var(--text); border:1px solid rgba(255,255,255,.14); padding:6px 12px; border-radius:8px; cursor:pointer; font-size:12.5px; }}
  .fbtn.active {{ border-color:var(--gold); background:rgba(245,197,66,.16); color:var(--gold); font-weight:600; }}
  #q {{ flex:1; min-width:220px; padding:8px 12px; border-radius:8px; border:1px solid rgba(255,255,255,.18); background:#0f131b; color:var(--text); }}
  .skills-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(240px,1fr)); gap:10px; }}
  .skill-card h3 {{ margin:6px 0 4px; font-size:15px; }}
  .skill-card p,.ex-card p {{ margin:4px 0 8px; font-size:12.5px; color:var(--dim); }}
  .code {{ color:var(--cyan); font-weight:700; font-size:11.5px; }}
  .lv {{ color:var(--gold); font-weight:700; font-size:11.5px; }}
  .meta,small {{ font-size:11px; color:var(--dim); }}
  code {{ background:rgba(255,255,255,.07); padding:1px 5px; border-radius:4px; color:var(--cyan); }}
  .ex-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:10px; }}
  .empty {{ padding:14px; border-radius:10px; border:1px dashed rgba(255,255,255,.16); color:var(--dim); font-size:12.5px; }}
  footer {{ margin-top:34px; padding-top:14px; border-top:1px solid rgba(255,255,255,.08); font-size:12px; color:var(--dim); display:flex; justify-content:space-between; flex-wrap:wrap; gap:8px; }}
</style>
</head>
<body>
<main>
  <header>
    <div>
      <h1>{esc_title}</h1>
      <small>零外网离线交互式总谱 · 严格排除密钥与 User Track · 生成时间 {gen_at}</small>
    </div>
    <div class="stats">
      <span class="pill">72 变全集：{summary.get('total_skills', 72)}</span>
      <span class="pill">已觉醒：{summary.get('awakened_skills', 0)}/{summary.get('total_skills', 72)}</span>
      <span class="pill">总修为：{summary.get('total_xp', 0)} XP</span>
      <span class="pill">合体变：{len(combos)}</span>
      <span class="pill">模板：{len(templates)}</span>
      <span class="pill">技能链：{len(chains)}</span>
      <span class="pill">赛马：{len(arenas)}</span>
    </div>
  </header>

  <h2>零、修仙幻境境界 × 当前灵潮与珍稀灵材典藏（16 味）</h2>
  <section class="radar-grid">
    <div class="radar-card" style="--accent:#34d399">
      <div class="row"><b>当前幻境：{cur_r_name}</b><span>总灵力 {spirit_power_val} · 进阶 {realm_pct}%</span></div>
      <div class="bar"><div class="fill" style="width:{max(6.0, realm_pct)}%"></div></div>
      <small>{cur_r_motto}</small>
    </div>
    <div class="radar-card" style="--accent:#38e8d4">
      <div class="row"><b>活跃灵潮：{act_t_name}</b><span>灵潮指数 {act_t_idx}/99</span></div>
      <div class="bar"><div class="fill" style="width:{act_t_idx}%"></div></div>
      <small>{act_t_phrase}</small>
    </div>
  </section>
  <section class="ex-grid" style="margin-top:10px;">{"".join(mat_cards_parts)}</section>

  <h2>一、八大流派修为雷达</h2>
  <section class="radar-grid">{"".join(radar_html_parts)}</section>

  <h2>二、神通广大·七十二变交互总谱（T01–T72）</h2>
  <div class="controls">
    {"".join(filter_btns)}
    <input id="q" type="search" placeholder="搜索编号、中文名、流派或底层引擎…" />
  </div>
  <section class="skills-grid" id="grid">{"".join(skill_cards_parts)}</section>

  <h2>三、合体神通进化录（{len(combos)}）</h2>
  <section class="ex-grid">{_render_list(combos, "combo")}</section>

  <h2>四、自定义技能链模板库（{len(templates)}）</h2>
  <section class="ex-grid">{_render_list(templates, "template")}</section>

  <h2>五、A/B 技能链赛马裁决展厅（{len(arenas)}）</h2>
  <section class="ex-grid">{_render_list(arenas, "arena")}</section>

  <h2>六、灵材炼丹融合典藏（{len(elixir_rows)}）</h2>
  <section class="ex-grid">{elixirs_section_html}</section>

  <h2>七、多集连贯 72 变跨集编排时间轴（{len(series_rows)}）</h2>
  <section class="ex-grid">{series_section_html}</section>

  <h2>八、近期技能链与蜂群作品档案（{len(chains) + len(swarms)}）</h2>
  <section class="ex-grid">{_render_list([*chains[:6], *swarms[:6]], "chain")}</section>

  <h2>九、灵境十重里程碑成就殿堂（{int(milestones_snap.get("unlocked_count") or 0)}/{int(milestones_snap.get("total_count") or 10)}）&amp; 12GB Wan 2.1 与九宫大成展廊（{len(wan21_rows)} / {len(sym_rows)}）</h2>
  <section class="ex-grid">{milestones_section_html}</section>
  <section class="ex-grid" style="margin-top:10px;">{wan21_section_html}</section>
  <section class="ex-grid" style="margin-top:10px;">{symphonies_section_html}</section>

  <h2>十、自炼珍稀灵材阁 M17+（{len(custom_mat_rows)}）&amp; 九宫连载圣经与主权 ZIP 核验厅（{len(series_sym_rows)} / {len(rzip_rows)}）</h2>
  <section class="ex-grid">{custom_mats_section_html}</section>
  <section class="ex-grid" style="margin-top:10px;">{series_sym_section_html}</section>
  <section class="ex-grid" style="margin-top:10px;">{release_zips_section_html}</section>

  <h2>十一、多灵材共鸣混音音景工坊（{len(mix_rows)}）&amp; 四平台人工签发历史台账（已签 {int(signoff_ledger_snap.get("approved_count") or 0)} / 待签 {int(signoff_ledger_snap.get("awaiting_count") or 0)}）</h2>
  <section class="ex-grid">{mixes_section_html}</section>
  <section class="ex-grid" style="margin-top:10px;">{signoff_section_html}</section>
{phase27_section12_html}
{phase28_section13_html}
{phase29_section14_html}
{phase30_section15_html}
{phase31_section16_html}
{phase32_section17_html}
{phase33_section18_html}
{phase34_section19_html}
{phase35_section20_html}
{phase36_section21_html}
{phase37_section22_html}
{phase38_section23_html}

  <footer>
    <span>Muse Sovereign Offline Grimoire · {grimoire_id}</span>
    <span>protected_surfaces_locked=True · user_track_mutated=False · secrets_excluded=True</span>
  </footer>
</main>
<script>
(() => {{
  let realm = "all";
  const q = document.getElementById("q");
  const cards = Array.from(document.querySelectorAll(".skill-card"));
  const btns = Array.from(document.querySelectorAll(".fbtn"));
  function apply() {{
    const kw = (q.value || "").trim().toLowerCase();
    for (const c of cards) {{
      const okR = realm === "all" || c.dataset.realm === realm;
      const okQ = !kw || (c.dataset.search || "").includes(kw);
      c.style.display = okR && okQ ? "" : "none";
    }}
  }}
  for (const b of btns) {{
    b.addEventListener("click", () => {{
      realm = b.dataset.realm || "all";
      for (const x of btns) x.classList.toggle("active", x === b);
      apply();
    }});
  }}
  q.addEventListener("input", apply);
}})();
</script>
</body>
</html>"""

    html_bytes = html_doc.encode("utf-8")
    html_sha256 = hashlib.sha256(html_bytes).hexdigest()
    html_path = gdir / f"MUSE_72_GRIMOIRE_{grimoire_id}.html"
    latest_path = gdir / "latest.html"
    html_path.write_bytes(html_bytes)
    latest_path.write_bytes(html_bytes)

    receipt = {
        "schema_version": "muse_72_grimoire_v1",
        "grimoire_id": grimoire_id,
        "title": clean_title,
        "created_at": _core()._now_iso(),
        "html_rel_path": str(html_path.relative_to(ws)).replace("\\", "/"),
        "latest_rel_path": str(latest_path.relative_to(ws)).replace("\\", "/"),
        "html_bytes": len(html_bytes),
        "html_sha256": html_sha256,
        "skills_count": len(snap.get("skills") or []),
        "combos_count": len(combos),
        "templates_count": len(templates),
        "arenas_count": len(arenas),
        "chains_count": len(chains),
        "offline_zero_cdn": True,
        "secrets_excluded": True,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
    manifest_path = gdir / "grimoire_manifest.json"
    manifest_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding="utf-8")
    _core()._append_jsonl(_core()._grimoires_log_path(ws), receipt)
    mem = _core()._record_agent_episode(
        ws,
        f"生成离线交互式 72 变总谱图鉴展厅《{clean_title}》（{len(html_bytes)} bytes · SHA-256={html_sha256[:12]}）。",
        source="soul_72_transformations:generate_72_grimoire_html",
    )
    return {
        "ok": True,
        "grimoire": receipt,
        "agent_memory": mem,
        "protected_surfaces_locked": True,
        "user_track_mutated": False,
    }
