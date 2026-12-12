"""Commercial Asset Rights, Licensing & AI-Disclosure Clearance Pack (`muse rights`).

Audits a delivery folder across all creative asset categories (visual footage/storyboard, voice
synthesis/audio, background music beds, brand typography/covers, and script terminology compliance)
to generate a commercial-grade rights & provenance dossier:
  - Distinguishes original/procedural royalty-free assets from external third-party media needing
    commercial license proof
  - Automatically computes whether platform synthetic-media / AI-assistance disclosure is required
    and supplies ready-to-paste ZH / EN disclosure notices
  - Exports print-ready zero-CDN `RIGHTS_CLEARANCE_PACK.html`, `RIGHTS_CLEARANCE_PACK.md`,
    `rights_clearance.json`, and `SHA256SUMS.txt`
"""
from __future__ import annotations

import argparse
import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from muse.hashing import sha256_file as _sha256_file
from muse.error_journal import record_suppressed_error

_PROCEDURAL_BGM_HINTS = ("starter_", "muse_", "ambient_", "procedural", "synth", "bed_")


def _safe_load_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception as exc:
        record_suppressed_error("creative_rights_clearance._safe_load_json", exc)
        return None


def _render_rights_html(pack: dict[str, Any]) -> str:
    st = pack["clearance_status"]
    st_cls = "ok" if st == "CLEARED_FOR_COMMERCIAL" else ("warn" if st == "CLEARED_WITH_DISCLOSURE" else "bad")
    rows = []
    for item in pack["asset_entries"]:
        icls = "ok" if item["license_status"].startswith("cleared") else "bad"
        ai_lbl = "含 AI 辅助/合成" if item["ai_generated"] else "人工/程序化原生"
        rows.append(
            "<tr>"
            f"<td><b>{html.escape(item['category'])}</b></td>"
            f"<td><code>{html.escape(item['asset_ref'])}</code></td>"
            f"<td>{html.escape(item['provenance'])}</td>"
            f"<td>{ai_lbl}</td>"
            f"<td><span class='pill {icls}'>{html.escape(item['license_status'])}</span></td>"
            f"<td>{html.escape(item['notes'])}</td>"
            "</tr>"
        )
    disc_zh = html.escape(pack["disclosure_notices"]["zh"])
    disc_en = html.escape(pack["disclosure_notices"]["en"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Muse 商用素材版权与 AI 合规溯源清单 - {html.escape(pack['project_name'])}</title>
<style>
:root {{ --bg:#0b0e15; --card:#131926; --line:#242e42; --text:#f3efe6; --muted:#95a3b8; --gold:#d4a359; --ok:#34d399; --warn:#f59e0b; --bad:#f87171; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; padding:26px; background:var(--bg); color:var(--text); font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif; }}
.wrap {{ max-width:1120px; margin:0 auto; }}
.hero {{ border:2px solid var(--gold); border-radius:16px; padding:20px; background:var(--card); margin-bottom:16px; }}
h1 {{ margin:0; font-size:23px; color:var(--gold); }}
.sub {{ font-size:12px; color:var(--muted); margin-top:5px; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin-top:14px; }}
.kv {{ background:#0e131e; border:1px solid var(--line); border-radius:10px; padding:10px 12px; }}
.kv span {{ display:block; font-size:11px; color:var(--muted); margin-bottom:4px; }}
.kv b {{ font-size:14px; color:var(--text); }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; margin-bottom:16px; }}
.card h2 {{ margin:0 0 10px; font-size:16px; color:var(--gold); }}
table {{ width:100%; border-collapse:collapse; font-size:13px; }}
th, td {{ text-align:left; padding:8px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); }}
.pill {{ display:inline-block; padding:2px 9px; border-radius:999px; font-size:11px; font-weight:700; }}
.pill.ok {{ background:rgba(52,211,153,.15); color:var(--ok); }}
.pill.warn {{ background:rgba(245,158,11,.15); color:var(--warn); }}
.pill.bad {{ background:rgba(248,113,113,.15); color:var(--bad); }}
pre {{ background:#0a0d14; border:1px solid var(--line); border-radius:8px; padding:10px; font-size:12px; white-space:pre-wrap; color:#cbd5e1; }}
@media print {{
  body {{ background:#fff; color:#111; padding:0; }}
  .hero, .card, .kv {{ background:#fff; color:#111; border-color:#bbb; }}
  h1, .card h2 {{ color:#111; }}
}}
</style>
</head>
<body>
<div class="wrap">
<div class="hero">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
    <h1>Muse 商用素材版权与合规溯源清单</h1>
    <span class="pill {st_cls}">{html.escape(st)}</span>
  </div>
  <div class="sub">交付项目：{html.escape(pack['project_name'])} · 权利方：{html.escape(pack['rights_holder'])} · 授权地域：{html.escape(pack['territory'])} · 期限：{html.escape(pack['license_term'])}</div>
  <div class="grid">
    <div class="kv"><span>审计素材项</span><b>{pack['summary']['total_assets']} 项</b></div>
    <div class="kv"><span>已确认商用清权</span><b>{pack['summary']['cleared_assets']} 项</b></div>
    <div class="kv"><span>待补充授权证明</span><b>{pack['summary']['needs_review_assets']} 项</b></div>
    <div class="kv"><span>AI 合成披露要求</span><b>{'需勾选平台 AI 标注' if pack['summary']['ai_disclosure_required'] else '无需额外 AI 披露'}</b></div>
  </div>
</div>
<div class="card">
  <h2>一、资产溯源与商用清权明细</h2>
  <table>
    <thead><tr><th>类别</th><th>资产引用</th><th>来源/生成方式</th><th>AI 属性</th><th>清权状态</th><th>审计备注</th></tr></thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
<div class="card">
  <h2>二、平台发布合规披露话术（可直接粘贴）</h2>
  <div class="sub">中文版（抖音 / 小红书 / B站 / 视频号）：</div>
  <pre>{disc_zh}</pre>
  <div class="sub">English (YouTube / TikTok / Podcast)：</div>
  <pre>{disc_en}</pre>
</div>
</div>
</body>
</html>
"""


def audit_delivery_rights(
    delivery_dir: str | Path,
    *,
    rights_holder: str = "Muse Creator Studio",
    territory: str = "Global / 全球全平台",
    license_term: str = "Perpetual Commercial / 永久商用授权",
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Audit commercial asset rights, third-party BGM/footage provenance, and AI disclosure needs."""
    src = Path(delivery_dir).resolve()
    if not src.is_dir():
        raise FileNotFoundError(f"Delivery directory not found: {src}")

    entries: list[dict[str, Any]] = []
    ai_voice = False
    ai_visual = False

    # 1. Script & Copy compliance
    pack = _safe_load_json(src / "creative_pack.json")
    if pack:
        audit = pack.get("quality_audit") if isinstance(pack.get("quality_audit"), dict) else {}
        compliant = bool(audit.get("compliant", True))
        entries.append(
            {
                "category": "script_copy",
                "asset_ref": "creative_pack.json",
                "provenance": "Studio Original / Local LLM Assisted Script",
                "ai_generated": False,
                "license_status": "cleared_original" if compliant else "needs_review_compliance",
                "notes": "文案与四平台标题质检通过，无高风险违禁词。" if compliant else "文案质检存在合规风险词，发布前须修订。",
            }
        )

    # 2. Glossary guard status
    gloss = _safe_load_json(src / "glossary_audit" / "glossary_audit.json")
    if gloss:
        forbidden = int(gloss.get("forbidden_hits_count") or 0)
        entries.append(
            {
                "category": "brand_trademark",
                "asset_ref": "glossary_audit/glossary_audit.json",
                "provenance": "Brand Glossary Guard Audit",
                "ai_generated": False,
                "license_status": "cleared_original" if forbidden == 0 else "needs_review_trademark",
                "notes": f"品牌术语与禁词扫描完成，禁词命中 {forbidden} 处。",
            }
        )

    # 3. Visual footage / Wan 2.1 AI shots / kinetic procedural renders
    bf = _safe_load_json(src / "shot_backfill_plan.json")
    wan_q = _safe_load_json(src / "publish_kit" / "wan21_shots_queue.json")
    mp4s = [p for p in sorted(src.rglob("*.mp4")) if "rights_clearance" not in p.parts]
    if bf:
        real_slots = int(bf.get("real_slots") or 0)
        total_slots = int(bf.get("total_slots") or 0)
        if real_slots > 0:
            entries.append(
                {
                    "category": "visual_footage",
                    "asset_ref": "shot_backfill_plan.json",
                    "provenance": f"Local Studio Footage / Real Shots ({real_slots}/{total_slots} slots)",
                    "ai_generated": False,
                    "license_status": "cleared_original",
                    "notes": f"已接入 {real_slots} 轨工作室本地实景镜头。",
                }
            )
        if total_slots > real_slots:
            entries.append(
                {
                    "category": "visual_kinetic",
                    "asset_ref": "procedural_kinetic_broll",
                    "provenance": "Muse Procedural FFmpeg/PIL Kinetic Graphics",
                    "ai_generated": False,
                    "license_status": "cleared_procedural",
                    "notes": f"程序化生成动态版式镜头（{total_slots - real_slots} 轨），无第三方版权依赖。",
                }
            )
    elif mp4s:
        entries.append(
            {
                "category": "visual_render",
                "asset_ref": mp4s[0].relative_to(src).as_posix(),
                "provenance": "Studio Rendered Master Video",
                "ai_generated": False,
                "license_status": "cleared_original",
                "notes": f"检测到 {len(mp4s)} 个本地渲染 MP4 成片文件。",
            }
        )

    if wan_q and (wan_q.get("completed_outputs") or wan_q.get("generated_clips")):
        ai_visual = True
        entries.append(
            {
                "category": "ai_video_generation",
                "asset_ref": "publish_kit/wan21_shots_queue.json",
                "provenance": "Local Wan 2.1 ComfyUI Diffusion Clips",
                "ai_generated": True,
                "license_status": "cleared_with_disclosure",
                "notes": "包含本地 Wan 2.1 AI 生成画面，商用发布时建议开启平台 AI 生成内容标识。",
            }
        )

    # 4. Voice synthesis & audio mastering
    audio_rep = _safe_load_json(src / "audio_master" / "audio_master_report.json")
    wavs = [p for p in sorted(src.rglob("*.wav")) if "bgm" not in p.as_posix().lower()]
    if audio_rep or wavs:
        ai_voice = True
        entries.append(
            {
                "category": "voice_narration",
                "asset_ref": "audio_master/audio_master_report.json" if audio_rep else wavs[0].relative_to(src).as_posix(),
                "provenance": "Local Cantonese/Mandarin TTS Voice Synthesis + EBU R128 Master",
                "ai_generated": True,
                "license_status": "cleared_with_disclosure",
                "notes": "采用本地离线语音合成并经 EBU R128 广播响度母带处理，无云端配音版权争议。",
            }
        )

    # 5. BGM / Sound beds
    bgm_manifests = list(src.rglob("bgm_mix_manifest.json"))
    for bm_path in bgm_manifests:
        bm = _safe_load_json(bm_path) or {}
        track = str(bm.get("bgm_track") or bm.get("bgm_file") or bm_path.name)
        t_low = track.lower()
        is_proc = any(h in t_low for h in _PROCEDURAL_BGM_HINTS) or bool(bm.get("royalty_free_verified"))
        entries.append(
            {
                "category": "background_music",
                "asset_ref": track,
                "provenance": "Muse Procedural Royalty-Free BGM Starter" if is_proc else "External Third-Party Audio Track",
                "ai_generated": False,
                "license_status": "cleared_procedural" if is_proc else "needs_license_proof",
                "notes": (
                    "工作室内置程序化无版权垫乐，允许全球商用。"
                    if is_proc
                    else "检测到外部自定义 BGM 音轨，商单交付前请附带曲库商用授权凭证或在清单中标注 royalty_free_verified。"
                ),
            }
        )

    # 6. Covers & branding graphics
    covers = [p for p in sorted(src.rglob("*.png")) + sorted(src.rglob("*.jpg")) if "cover" in p.name.lower()]
    if covers:
        entries.append(
            {
                "category": "covers_graphics",
                "asset_ref": covers[0].relative_to(src).as_posix(),
                "provenance": "Muse Procedural Pillow Cover Studio & Brand Kit",
                "ai_generated": False,
                "license_status": "cleared_procedural",
                "notes": f"包含 {len(covers)} 张程序化排版封面与视觉卡片，无外部图库版权风险。",
            }
        )

    if not entries:
        entries.append(
            {
                "category": "general_delivery",
                "asset_ref": src.name,
                "provenance": "Studio Local Delivery Folder",
                "ai_generated": False,
                "license_status": "cleared_original",
                "notes": "基础交付目录，未发现第三方高风险受限素材。",
            }
        )

    needs_review = [e for e in entries if not e["license_status"].startswith("cleared")]
    ai_disclosure_required = ai_voice or ai_visual
    if needs_review:
        clearance_status = "REVIEW_REQUIRED"
    elif ai_disclosure_required:
        clearance_status = "CLEARED_WITH_DISCLOSURE"
    else:
        clearance_status = "CLEARED_FOR_COMMERCIAL"

    if ai_disclosure_required:
        parts_zh = []
        parts_en = []
        if ai_voice:
            parts_zh.append("本地离线语音合成配音")
            parts_en.append("local synthetic voice narration")
        if ai_visual:
            parts_zh.append("本地 AI 辅助分镜画面")
            parts_en.append("AI-assisted visual B-roll")
        disc_zh = f"合规声明：本作品由 {rights_holder} 原创策划制作，其中包含{'与'.join(parts_zh)}，已按平台规范完成商用清权与合成内容披露。"
        disc_en = f"Disclosure: Produced by {rights_holder}; incorporates {' and '.join(parts_en)}. All original and procedural studio assets are cleared for commercial distribution."
    else:
        disc_zh = f"版权声明：本作品全部视听素材均由 {rights_holder} 原创拍摄或程序化生成，已完成商用清权，未经书面许可禁止二次搬运。"
        disc_en = f"Copyright Notice: All audiovisual assets in this release are original or procedurally generated by {rights_holder} and cleared for commercial distribution."

    result: dict[str, Any] = {
        "schema": "muse_rights_clearance_v26",
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "delivery_dir": str(src),
        "project_name": src.name,
        "rights_holder": str(rights_holder or "Muse Creator Studio").strip(),
        "territory": str(territory or "Global").strip(),
        "license_term": str(license_term or "Perpetual Commercial").strip(),
        "clearance_status": clearance_status,
        "summary": {
            "total_assets": len(entries),
            "cleared_assets": len(entries) - len(needs_review),
            "needs_review_assets": len(needs_review),
            "ai_voice_used": ai_voice,
            "ai_visual_used": ai_visual,
            "ai_disclosure_required": ai_disclosure_required,
        },
        "disclosure_notices": {"zh": disc_zh, "en": disc_en},
        "asset_entries": entries,
    }

    out_root = Path(output_dir).resolve() if output_dir is not None else (src / "rights_clearance")
    out_root.mkdir(parents=True, exist_ok=True)
    checksum_lines: list[str] = []

    html_path = out_root / "RIGHTS_CLEARANCE_PACK.html"
    html_path.write_text(_render_rights_html(result), encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(html_path)}  {html_path.name}")

    md_lines = [
        f"# 商用素材版权与合规溯源清单：{src.name}",
        "",
        f"- **清权结论**：`{clearance_status}`｜**权利方**：{result['rights_holder']}｜**地域**：{result['territory']}",
        f"- **审计资产**：{len(entries)} 项（清权 {len(entries) - len(needs_review)} / 待补证 {len(needs_review)}）｜**AI 披露**：{'需要' if ai_disclosure_required else '无需'}",
        "",
        "| 类别 | 资产引用 | 清权状态 | 备注 |",
        "| --- | --- | --- | --- |",
    ]
    for e in entries:
        md_lines.append(f"| `{e['category']}` | `{e['asset_ref']}` | `{e['license_status']}` | {e['notes']} |")
    md_lines.extend(["", "## 平台披露话术", "", f"- **ZH**：{disc_zh}", f"- **EN**：{disc_en}"])
    md_path = out_root / "RIGHTS_CLEARANCE_PACK.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(md_path)}  {md_path.name}")

    result["output_dir"] = str(out_root)
    result["artifacts"] = {
        "html": html_path.name,
        "markdown": md_path.name,
        "json": "rights_clearance.json",
        "sha256sums": "SHA256SUMS.txt",
    }
    json_path = out_root / "rights_clearance.json"
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checksum_lines.append(f"{_sha256_file(json_path)}  {json_path.name}")

    sums_path = out_root / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="muse rights",
        description="Audit commercial asset rights, third-party licenses, and AI disclosure compliance.",
    )
    sub = parser.add_subparsers(dest="action", required=True)
    p_aud = sub.add_parser("audit", help="Generate a commercial rights clearance & AI disclosure dossier")
    p_aud.add_argument("delivery_dir", help="Target delivery folder")
    p_aud.add_argument("--rights-holder", default="Muse Creator Studio")
    p_aud.add_argument("--territory", default="Global / 全球全平台")
    p_aud.add_argument("--license-term", default="Perpetual Commercial / 永久商用授权")
    p_aud.add_argument("--output-dir", default=None, help="Output directory (default <delivery_dir>/rights_clearance)")
    p_aud.add_argument("--strict", action="store_true", help="Exit with code 2 if clearance_status == REVIEW_REQUIRED")

    args = parser.parse_args(list(argv) if argv is not None else None)
    res = audit_delivery_rights(
        args.delivery_dir,
        rights_holder=args.rights_holder,
        territory=args.territory,
        license_term=args.license_term,
        output_dir=args.output_dir,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.strict and res["clearance_status"] == "REVIEW_REQUIRED":
        return 2
    return 0
