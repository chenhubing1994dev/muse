"""Delivery receipts, operator handoff, platform publish receipts & settlement reconciliation."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from muse.artifact_evidence import LocalArtifactEvidenceVerifier
from muse.muse_commander import MuseCommander
from muse.revenue_ledger import RevenueLedger

_PLATFORM_URL_DOMAINS: dict[str, tuple[str, ...]] = {
    "douyin": ("douyin.com", "iesdouyin.com"),
    "bilibili": ("bilibili.com", "b23.tv"),
    "xiaohongshu": ("xiaohongshu.com", "xhslink.com"),
    "youtube_shorts": ("youtube.com", "youtu.be"),
}


def _validate_platform_publish_url(platform: str, url: str) -> str:
    if platform not in _PLATFORM_URL_DOMAINS:
        raise ValueError(f"unsupported platform: {platform!r}")
    cleaned = str(url or "").strip()
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host or not parsed.path.strip("/"):
        raise ValueError("external_url must be an https:// URL with a non-empty post path")
    allowed = _PLATFORM_URL_DOMAINS[platform]
    if not any(host == dom or host.endswith("." + dom) for dom in allowed):
        raise ValueError(f"external_url host {host!r} does not match allowed domains for {platform}: {allowed}")
    return cleaned


def issue_delivery_receipt(
    workspace: str | Path,
    run_id: str,
    *,
    delivered_to: str = "local_operator_staging",
    channel: str = "local_verified_handoff",
) -> dict[str, Any]:
    """Verify exported package integrity and issue an auditable local delivery receipt."""
    from muse.commercial_workflows import (
        _run_dir,
        _sha256_json,
        _utc_now,
        _verify_workspace_artifact,
        _write_json_atomic,
        load_run_manifest,
        save_run_manifest,
    )

    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    exp = manifest.get("export_package")
    if not isinstance(exp, dict) or not exp.get("zip_artifact"):
        raise RuntimeError("delivery receipt blocked: run has not been exported yet")

    zip_meta = exp["zip_artifact"]
    verifier = LocalArtifactEvidenceVerifier(ws)
    verified = verifier.verify(
        zip_meta["relative_path"],
        zip_meta["sha256"],
        expected_bytes=zip_meta["bytes"],
    )
    receipt = {
        "receipt_id": "rcpt-" + uuid.uuid4().hex[:12],
        "run_id": run_id,
        "workflow_id": manifest["workflow_id"],
        "project_id": manifest["project_id"],
        "delivered_to": str(delivered_to or "local_operator_staging").strip()[:120],
        "delivery_channel": str(channel or "local_verified_handoff").strip()[:80],
        "package_relative_path": verified["relative_path"],
        "package_bytes": verified["bytes"],
        "package_sha256": verified["sha256"],
        "human_decision_event_id": exp["human_decision_event_id"],
        "external_publish_executed": False,
        "order_verified": False,
        "payment_settled": False,
        "settled_revenue_display": "US$0.00",
        "honesty_note": "本地交付回执仅证明产物包完整性与人工复核通过，不代表外部平台已发布、已成交或已收款。",
        "issued_at": _utc_now(),
    }
    receipt["receipt_sha256"] = _sha256_json(receipt)
    rdir = _run_dir(ws, run_id)
    rcpt_path = _write_json_atomic(rdir / "delivery_receipt.json", receipt)
    ev_rcpt = _verify_workspace_artifact(ws, rcpt_path)
    manifest["delivery_receipt"] = {**receipt, "artifact": ev_rcpt}
    manifest["status"] = "delivered_local_verified"
    save_run_manifest(ws, manifest)
    return manifest


def inspect_run_revenue(
    workspace: str | Path,
    run_id: str,
    *,
    currency: str = "USD",
    record_cost_minor: int | None = None,
    cost_kind: str = "compute_cost",
) -> dict[str, Any]:
    """Query RevenueLedger & unit economics for a run; never fabricates settled revenue."""
    from muse.commercial_workflows import _utc_now, load_run_manifest, save_run_manifest

    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    cur = str(currency or "USD").strip().upper()
    ledger_db = ws / "data" / "commerce" / "revenue-ledger.sqlite3"
    cost_recorded = None
    with RevenueLedger(ledger_db) as ledger:
        if record_cost_minor is not None and int(record_cost_minor) > 0:
            if cost_kind not in {"compute_cost", "tool_cost"}:
                raise ValueError("cost_kind must be compute_cost or tool_cost")
            cost_recorded = ledger.record_money(
                cost_kind,
                amount_minor=int(record_cost_minor),
                currency=cur,
                source="muse_commercial_workflow",
                external_id=f"{run_id}:{cost_kind}",
                product_ref=run_id,
                note=f"Measured local {cost_kind} for {manifest['workflow_id']}",
            )
        summary = ledger.summary(currency=cur)

    ue = manifest.get("unit_economics") or {}
    rev_view = {
        "run_id": run_id,
        "workflow_id": manifest["workflow_id"],
        "currency": cur,
        "revenue_ledger": summary,
        "cost_entry_recorded": cost_recorded,
        "unit_economics_simulation": {
            "label": ue.get("label", "simulation_not_forecast"),
            "price_hypothesis": ue.get("price_hypothesis"),
            "contribution_per_unit": ue.get("contribution_per_unit"),
            "upfront_cost": ue.get("upfront_cost"),
            "break_even_units": ue.get("break_even_units"),
            "verdict": ue.get("verdict"),
        },
        "settled_revenue_display": summary["settled_revenue_display"],
        "net_contribution_display": summary["net_contribution_display"],
        "honesty_boundary": (
            "settled_revenue_only_increases_from_verified_payment_receipts;"
            "zero_orders_always_displays_US$0.00"
        ),
        "checked_at": _utc_now(),
    }
    manifest["revenue_ledger"] = {
        "settled_revenue_minor": summary["settled_revenue_minor"],
        "settled_revenue_display": summary["settled_revenue_display"],
        "net_contribution_minor": summary["net_contribution_minor"],
        "net_contribution_display": summary["net_contribution_display"],
        "measured_compute_and_tool_costs_minor": summary["measured_compute_and_tool_costs_minor"],
        "verified_settlements": summary["verified_settlements"],
        "chain_intact": summary["chain_intact"],
        "status_label": summary["status_label"],
    }
    save_run_manifest(ws, manifest)
    return rev_view


def generate_operator_handoff(workspace: str | Path, run_id: str) -> dict[str, Any]:
    """Generate a human-ready publishing & delivery handoff pack (Markdown + JSON) for an exported run."""
    from muse.commercial_workflows import (
        _run_dir,
        _utc_now,
        _verify_workspace_artifact,
        _write_json_atomic,
        load_run_manifest,
        save_run_manifest,
    )

    ws = Path(workspace).resolve()
    manifest = load_run_manifest(ws, run_id)
    exp = manifest.get("export_package") or {}
    zip_meta = exp.get("zip_artifact")
    if not isinstance(zip_meta, dict) or not zip_meta.get("relative_path") or not zip_meta.get("sha256"):
        raise RuntimeError("run must complete export_commercial_run() before generating operator handoff")
    verifier = LocalArtifactEvidenceVerifier(ws)
    verified = verifier.verify(
        zip_meta["relative_path"],
        zip_meta["sha256"],
        expected_bytes=zip_meta["bytes"],
    )
    brief = manifest.get("brief") or {}
    platforms = list(exp.get("platforms") or brief.get("platforms") or list(_PLATFORM_URL_DOMAINS.keys()))
    title = str(brief.get("topic") or brief.get("product_name") or manifest["workflow_id"])
    audience = str(brief.get("target_audience") or "target audience")
    handoff = {
        "schema": "muse.operator_handoff.v1",
        "handoff_id": "ho-" + uuid.uuid4().hex[:12],
        "run_id": run_id,
        "workflow_id": manifest["workflow_id"],
        "project_id": manifest["project_id"],
        "publish_mode": "draft_only",
        "package": {
            "relative_path": verified["relative_path"],
            "bytes": verified["bytes"],
            "sha256": verified["sha256"],
        },
        "platforms": [
            {
                "platform": p,
                "publish_mode": "draft_only",
                "suggested_title": title[:90],
                "target_audience": audience[:120],
                "upload_action": "human_manual_upload_from_verified_zip",
                "record_receipt_command": (
                    f"python -m muse.cli business publish-receipt {run_id} "
                    f"--platform {p} --external-url <https://...> --external-id <post_id> --actor user:<you>"
                ),
            }
            for p in platforms
        ],
        "reconcile_settlement_command": (
            f"python -m muse.cli business reconcile-settlement {run_id} "
            f"--provider <provider> --external-id <order_id> --amount-minor <cents> --currency USD "
            f"--statement <statement_file> --statement-sha256 <sha256> --actor user:<you>"
        ),
        "honesty_boundary": "operator_handoff_is_not_published_and_not_settled_revenue",
        "generated_at": _utc_now(),
    }
    rdir = _run_dir(ws, run_id)
    json_path = _write_json_atomic(rdir / "operator_handoff.json", handoff)
    md_lines = [
        f"# Muse Operator Handoff — `{run_id}`",
        "",
        f"- **Workflow**: `{manifest['workflow_id']}`",
        f"- **Project**: `{manifest['project_id']}`",
        "- **Publish Mode**: `draft_only`（绝不自动外发）",
        f"- **Verified Package**: `{verified['relative_path']}` ({verified['bytes']} bytes, SHA-256 `{verified['sha256']}`)",
        "",
        "## 1. 人工发布核对清单",
        "",
    ]
    for item in handoff["platforms"]:
        md_lines.extend(
            [
                f"### {item['platform']}",
                f"- 建议标题：{item['suggested_title']}",
                f"- 目标受众：{item['target_audience']}",
                f"- 发布完成后录入回执：`{item['record_receipt_command']}`",
                "",
            ]
        )
    md_lines.extend(
        [
            "## 2. 真实收款结算对账（仅限持有官方对账单时执行）",
            "",
            f"- 核验入账命令：`{handoff['reconcile_settlement_command']}`",
            "- 诚实边界：未提供经 SHA-256 核验的官方结算对账单前，`RevenueLedger` 已结算收入保持 `US$0.00`。",
            "",
        ]
    )
    md_path = rdir / "operator_handoff.md"
    md_tmp = rdir / "operator_handoff.md.tmp"
    md_tmp.write_text("\n".join(md_lines), encoding="utf-8")
    md_tmp.replace(md_path)

    ev_json = _verify_workspace_artifact(ws, json_path)
    ev_md = _verify_workspace_artifact(ws, md_path)
    manifest["operator_handoff"] = {
        "handoff_id": handoff["handoff_id"],
        "generated_at": handoff["generated_at"],
        "json_artifact": ev_json,
        "markdown_artifact": ev_md,
        "platform_count": len(handoff["platforms"]),
    }
    save_run_manifest(ws, manifest)
    return {**handoff, "json_artifact": ev_json, "markdown_artifact": ev_md}


def record_platform_publish_receipt(
    workspace: str | Path,
    run_id: str,
    *,
    platform: str,
    external_url: str,
    external_id: str,
    actor: str,
    notes: str = "",
) -> dict[str, Any]:
    """Record a human-verified external platform publish receipt (never counts as settled revenue)."""
    from muse.commercial_workflows import (
        _run_dir,
        _sha256_json,
        _utc_now,
        load_run_manifest,
        save_run_manifest,
    )

    ws = Path(workspace).resolve()
    if not isinstance(actor, str) or not actor.startswith(("user:", "human:")):
        raise PermissionError("platform publish receipt requires a human actor (user: or human:)")
    ext_id = str(external_id or "").strip()
    if not ext_id or len(ext_id) > 120:
        raise ValueError("external_id must be non-empty text of at most 120 characters")
    manifest = load_run_manifest(ws, run_id)
    if not (manifest.get("export_package") or {}).get("zip_artifact"):
        raise RuntimeError("run must be exported before recording an external platform publish receipt")
    validated_url = _validate_platform_publish_url(str(platform or "").strip(), external_url)

    rdir = _run_dir(ws, run_id)
    chain_path = rdir / "publish_receipts.jsonl"
    prev_hash = ""
    if chain_path.is_file():
        lines = [ln for ln in chain_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if lines:
            prev_hash = str(json.loads(lines[-1]).get("receipt_sha256", ""))
    entry = {
        "publish_receipt_id": "pub-" + uuid.uuid4().hex[:12],
        "run_id": run_id,
        "workflow_id": manifest["workflow_id"],
        "platform": str(platform).strip(),
        "external_url": validated_url,
        "external_id": ext_id,
        "actor": actor.strip(),
        "notes": str(notes or "").strip()[:400],
        "counts_as_revenue": False,
        "settled_revenue_impact": "US$0.00",
        "prev_receipt_sha256": prev_hash,
        "recorded_at": _utc_now(),
    }
    entry["receipt_sha256"] = _sha256_json(entry)
    with chain_path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    receipts = list(manifest.get("publish_receipts") or [])
    receipts.append(entry)
    manifest["publish_receipts"] = receipts
    save_run_manifest(ws, manifest)

    task_id = (manifest.get("human_review") or {}).get("approval_task_id")
    if isinstance(task_id, str) and task_id.strip():
        cmd_root = ws / "data" / "commander"
        with MuseCommander(cmd_root) as commander:
            if commander.queue.get(task_id) is not None:
                commander.queue.record_event(
                    task_id,
                    "commercial.platform_publish_receipt",
                    actor=actor.strip(),
                    payload={
                        "publish_receipt_id": entry["publish_receipt_id"],
                        "platform": entry["platform"],
                        "external_id": ext_id,
                        "receipt_sha256": entry["receipt_sha256"],
                    },
                )
    return entry


def reconcile_verified_settlement(
    workspace: str | Path,
    run_id: str,
    *,
    provider: str,
    external_id: str,
    amount_minor: int,
    currency: str,
    statement_path: str | Path,
    statement_sha256: str,
    actor: str,
    note: str = "",
) -> dict[str, Any]:
    """Reconcile a real provider settlement statement via RevenueLedger.verify_provider_statement()."""
    from muse.commercial_workflows import _utc_now, load_run_manifest, save_run_manifest
    from muse.revenue_ledger import verify_provider_statement

    ws = Path(workspace).resolve()
    if not isinstance(actor, str) or not actor.startswith(("user:", "human:")):
        raise PermissionError("settlement reconciliation requires a human actor (user: or human:)")
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
        raise ValueError("amount_minor must be a positive integer (minor currency units)")
    manifest = load_run_manifest(ws, run_id)
    cur = str(currency or "USD").strip().upper()
    receipt = verify_provider_statement(
        statement_path,
        expected_sha256=str(statement_sha256 or "").strip(),
        provider=str(provider or "").strip(),
        external_id=str(external_id or "").strip(),
    )
    ledger_db = ws / "data" / "commerce" / "revenue-ledger.sqlite3"
    with RevenueLedger(ledger_db) as ledger:
        row = ledger.record_money(
            "settlement",
            amount_minor=amount_minor,
            currency=cur,
            source=receipt.provider,
            external_id=receipt.external_id,
            receipt=receipt,
            product_ref=run_id,
            note=str(note or f"Verified settlement reconciled by {actor.strip()}")[:500],
        )
        summary = ledger.summary(currency=cur)
    manifest["revenue_ledger"] = {
        "settled_revenue_minor": summary["settled_revenue_minor"],
        "settled_revenue_display": summary["settled_revenue_display"],
        "net_contribution_minor": summary["net_contribution_minor"],
        "net_contribution_display": summary["net_contribution_display"],
        "measured_compute_and_tool_costs_minor": summary["measured_compute_and_tool_costs_minor"],
        "verified_settlements": summary["verified_settlements"],
        "chain_intact": summary["chain_intact"],
        "status_label": summary["status_label"],
    }
    settlements = list(manifest.get("verified_settlements") or [])
    settlements.append(
        {
            "provider": receipt.provider,
            "external_id": receipt.external_id,
            "amount_minor": amount_minor,
            "currency": cur,
            "statement_sha256": receipt.sha256,
            "reconciled_by": actor.strip(),
            "reconciled_at": _utc_now(),
        }
    )
    manifest["verified_settlements"] = settlements
    save_run_manifest(ws, manifest)
    return {
        "run_id": run_id,
        "ledger_entry": row,
        "revenue_ledger": summary,
        "statement_sha256": receipt.sha256,
        "reconciled_by": actor.strip(),
    }
