"""Client / lead overdue follow-up radar for Muse.

Zero third-party dependencies. Parses ``client-delivery-table.csv`` or a JSON
list of follow-up entries, flags ``overdue`` / ``due_soon`` / ``on_track`` items
against an SLA threshold, and drafts gentle review-only follow-up messages.
Never auto-sends and never fabricates missing dates or client details.
"""
from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

SCHEMA_VERSION = "muse.followup_radar.v1"

_CLIENT_KEYS = ("client", "client_name", "name", "客户", "客户名", "联系人", "项目", "模块")
_DATE_KEYS = ("last_contact_date", "last_contact", "updated_at", "最近联系", "最近跟进", "更新日期", "日期")
_STAGE_KEYS = ("stage", "status", "状态", "阶段", "当前阶段", "交付状态")
_NOTE_KEYS = ("note", "notes", "next_action", "备注", "下一步", "交付物")


def _parse_date(val: Any) -> date | None:
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    text = str(val or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _pick_field(row: Mapping[str, Any], keys: tuple[str, ...]) -> str:
    for k in keys:
        if k in row and str(row[k] or "").strip():
            return str(row[k]).strip()
    lower_map = {str(k).strip().lower(): v for k, v in row.items()}
    for k in keys:
        val = lower_map.get(k.lower())
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _load_records(source: str | Path | Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    if isinstance(source, (str, Path)):
        p = Path(source)
        if not p.is_file():
            raise FileNotFoundError(f"follow-up source not found: {p}")
        suffix = p.suffix.lower()
        if suffix == ".json":
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                loaded = loaded.get("items") or loaded.get("records") or loaded.get("clients") or []
            return [dict(x) for x in loaded if isinstance(x, Mapping)]
        with p.open("r", encoding="utf-8-sig", newline="") as fh:
            return [dict(row) for row in csv.DictReader(fh)]
    return [dict(x) for x in source if isinstance(x, Mapping)]


def _build_gentle_draft(client: str, stage: str, days_since: int, status: str) -> str:
    who = client or "这边"
    stage_part = f"关于「{stage}」" if stage else "关于上次聊到的进度"
    if status == "overdue":
        return (
            f"嗨，{who}，{stage_part}已经过了 {days_since} 天，怕打扰你先轻声确认一下："
            "目前是在推进中、需要补充材料，还是暂时先搁置呢？你方便回个数字 1/2/3 就行，不急。"
        )
    if status == "due_soon":
        return (
            f"嗨，{who}，跟进一下{stage_part}，如果你这边有任何想调整的地方随时告诉我，"
            "按你的节奏来就好。"
        )
    return ""


def scan_followup_radar(
    source: str | Path | Sequence[Mapping[str, Any]],
    *,
    reference_date: str | date | datetime | None = None,
    sla_days: int = 3,
    due_soon_days: int = 1,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Scan client/lead records and flag overdue / due_soon / on_track entries."""
    ref = _parse_date(reference_date) or date.today()
    sla = max(1, int(sla_days))
    soon_window = max(0, min(sla, int(due_soon_days)))
    records = _load_records(source)

    items: list[dict[str, Any]] = []
    counts = {"overdue": 0, "due_soon": 0, "on_track": 0, "missing_date": 0}

    for idx, row in enumerate(records, start=1):
        client = _pick_field(row, _CLIENT_KEYS) or f"记录 #{idx}"
        stage = _pick_field(row, _STAGE_KEYS)
        note = _pick_field(row, _NOTE_KEYS)
        raw_dt = _pick_field(row, _DATE_KEYS)
        last_dt = _parse_date(raw_dt)

        if last_dt is None:
            status = "missing_date"
            days_since = None
            draft = ""
        else:
            days_since = (ref - last_dt).days
            if days_since > sla:
                status = "overdue"
            elif days_since >= sla - soon_window:
                status = "due_soon"
            else:
                status = "on_track"
            draft = _build_gentle_draft(client, stage, days_since, status)

        counts[status] += 1
        items.append(
            {
                "client": client,
                "stage": stage,
                "last_contact_date": last_dt.isoformat() if last_dt else None,
                "days_since_contact": days_since,
                "status": status,
                "note": note,
                "followup_draft": draft,
                "auto_sent": False,
            }
        )

    order = {"overdue": 0, "due_soon": 1, "missing_date": 2, "on_track": 3}
    items.sort(key=lambda x: (order.get(x["status"], 9), -(x["days_since_contact"] or -1)))

    result = {
        "schema": SCHEMA_VERSION,
        "reference_date": ref.isoformat(),
        "sla_days": sla,
        "due_soon_days": soon_window,
        "total": len(items),
        "counts": counts,
        "auto_sent": False,
        "honesty_note": "仅基于传入台账计算跟进状态与温柔草稿，绝不自动外发，也不编造缺失日期。",
        "items": items,
    }
    if output_path is not None:
        out_p = Path(output_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        result["output_path"] = str(out_p)
    return result
