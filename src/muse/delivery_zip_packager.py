"""Categorized delivery ZIP packager, START_HERE, 7-day execution CSV & compliance check.

Zero third-party dependencies. Takes the output directory of
``run_omni_create_and_monetize()`` and turns scattered multi-format outputs into
an immediately hand-off-ready package:
  - ``START_HERE.md`` (1-page action guide)
  - ``7-day-execution.csv`` (D1-D7 schedule importable into Feishu / Excel / Notion)
  - ``compliance-check.json`` (risk-word & unreplaced-placeholder scanner)
  - ``delivery-pack.zip`` (fixed 00..05 categorized archive)
"""
from __future__ import annotations

import csv
import json
import zipfile
from pathlib import Path
from typing import Any, Mapping

SCHEMA_VERSION = "muse.delivery_zip_packager.v1"

EXECUTION_HEADERS: list[str] = [
    "天次",
    "阶段",
    "平台/渠道",
    "执行动作",
    "对应文件",
    "核心目标",
    "完成状态",
]

RISK_TERMS: dict[str, str] = {
    "稳赚": "替换为「参考测算区间」或「可复用的执行步骤」",
    "暴利": "替换为「高毛利潜力」或删去收益夸大描述",
    "包过": "替换为「覆盖核心核验清单」",
    "躺赚": "替换为「减少重复人工操作」",
    "100%保证": "替换为「按清单执行可提升确定性（不保证结果）」",
    "绝对有效": "替换为「在多数常见场景下可作为参考」",
    "零风险": "替换为「风险相对可控，需结合自身情况评估」",
    "保本": "替换为「注意控制前期试错成本」",
}

PLACEHOLDER_PATTERNS: tuple[str, ...] = (
    "【待填",
    "placeholder_",
    "[待填真实数据]",
    "[待填",
    "example.com/replace-with-",
)

_SCANNABLE_SUFFIXES = {".txt", ".md", ".json", ".csv"}
_SCAN_SKIP_NAMES = {"compliance-check.json", "START_HERE.md", "omni-bundle.json", "7-day-execution.csv"}
_META_EXEMPTION_CUES: tuple[str, ...] = (
    "避免使用",
    "避免绝对化",
    "禁用",
    "不要出现",
    "替代",
    "替换为",
    "禁止使用",
)


def _is_meta_instruction_line(line: str) -> bool:
    return any(cue in line for cue in _META_EXEMPTION_CUES)


def run_compliance_check(output_dir: str | Path) -> dict[str, Any]:
    """Scan generated text/data files for high-risk claims and unreplaced placeholders."""
    base = Path(output_dir)
    risk_hits: list[dict[str, Any]] = []
    placeholder_hits: list[dict[str, Any]] = []
    scanned_count = 0

    for fp in sorted(base.rglob("*")):
        if not fp.is_file():
            continue
        if fp.suffix.lower() not in _SCANNABLE_SUFFIXES:
            continue
        if fp.name in _SCAN_SKIP_NAMES:
            continue
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned_count += 1
        rel = str(fp.relative_to(base))

        non_meta_text = "\n".join(
            ln for ln in text.splitlines() if not _is_meta_instruction_line(ln)
        )
        for term, suggestion in RISK_TERMS.items():
            cnt = non_meta_text.count(term)
            if cnt > 0:
                risk_hits.append(
                    {
                        "file": rel,
                        "term": term,
                        "count": cnt,
                        "suggestion": suggestion,
                    }
                )

        for pat in PLACEHOLDER_PATTERNS:
            cnt = text.count(pat)
            if cnt > 0:
                placeholder_hits.append(
                    {
                        "file": rel,
                        "pattern": pat,
                        "count": cnt,
                    }
                )

    risk_files = {h["file"] for h in risk_hits}
    placeholder_files = {h["file"] for h in placeholder_hits}
    safe_raw = len(risk_hits) == 0 and len(placeholder_hits) == 0

    return {
        "schema": "muse.compliance_check.v1",
        "scanned_file_count": scanned_count,
        "safe_to_publish_raw": safe_raw,
        "risk_term_hits": risk_hits,
        "placeholder_hits": placeholder_hits,
        "summary": {
            "risk_hit_count": len(risk_hits),
            "placeholder_hit_count": len(placeholder_hits),
            "risk_file_count": len(risk_files),
            "placeholder_file_count": len(placeholder_files),
            "status": "clean" if safe_raw else ("risk_alert" if risk_hits else "placeholders_pending"),
        },
    }


def _write_execution_csv(csv_path: Path, topic: str) -> int:
    rows = [
        ("D1", "冷启引流", "微信群 / 朋友圈", f"发出「{topic}」晨报简版与朋友圈短文案", "01_今天直接发/wechat-brief.txt", "收集首批评论与回复 1 的意向用户", "待执行"),
        ("D2", "内部同步", "飞书 / 钉钉", "核对 webhook 地址后推送交付速递卡片，确认负责人", "01_今天直接发/feishu-card.json", "团队对齐排期与本周交付目标", "待执行"),
        ("D3", "内容分发", "短视频 / 图文平台", "发布双封面与分发文案，记录发布日期", "03_视频与封面/publish-manifest.json", "拿到真实初始曝光与完播/互动", "待执行"),
        ("D4", "私信破冰", "微信私信", "用破冰与痛点确认话术跟进 D1-D3 互动用户", "04_私信成交/dm-closing-scripts.json", "筛出真实痛点与预算区间", "待执行"),
        ("D5", "报价与答疑", "微信私信 / 产品页", "按真实定价替换占位符后递出 L1/L2/L3 报价", "04_私信成交/offer-stack.json", "完成首轮需求确认与异议回应", "待执行"),
        ("D6", "客户交付", "飞书多维表格 / Excel", "导入交付台账与 SOP 清单，逐项核对进度", "02_客户交付/client-delivery-table.csv", "交齐可验收的过程资产", "待执行"),
        ("D7", "周报复盘", "客户群 / 邮箱", "填写真实曝光与线索数后发出周报并锁下周排期", "02_客户交付/client-weekly-report.md", "沉淀真实数据并推进续费", "待执行"),
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(EXECUTION_HEADERS)
        writer.writerows(rows)
    return len(rows)


def _render_start_here_md(
    topic: str,
    compliance: Mapping[str, Any],
    zip_counts: Mapping[str, int],
) -> str:
    s = compliance.get("summary") or {}
    status_label = (
        "体检通过，未发现风险词或未替换占位符"
        if compliance.get("safe_to_publish_raw")
        else f"待处理：风险词 {s.get('risk_hit_count', 0)} 处 / 占位符 {s.get('placeholder_hit_count', 0)} 处"
    )
    return "\n".join(
        [
            f"# {topic} · 一页纸极简行动卡（START HERE）",
            "",
            f"- **发前体检状态**：{status_label}",
            "- **原则**：先核对 `02_客户交付/compliance-check.json`，替换全部占位符后再正式对外发送或收款。",
            "",
            "## 今天先做哪 3 步",
            "",
            "1. 打开 `01_今天直接发/wechat-brief.txt`，粘出①晨报或②朋友圈先做首批触达。",
            "2. 打开 `01_今天直接发/7-day-execution.csv`，导入飞书/Excel/Notion，认领 D1–D7 负责人。",
            "3. 打开 `02_客户交付/compliance-check.json`，逐条清掉未替换的占位价格、链接与真实数据栏。",
            "",
            "## 文件夹怎么用",
            "",
            f"- `01_今天直接发/`（{zip_counts.get('01_今天直接发', 0)} 个文件）：微信文本、飞书/钉钉 JSON、分发文案、`7-day-execution.csv`。",
            f"- `02_客户交付/`（{zip_counts.get('02_客户交付', 0)} 个文件）：客户周报、交付台账 CSV、SOP 清单 MD/CSV、上架自检与合规报告。",
            f"- `03_视频与封面/`（{zip_counts.get('03_视频与封面', 0)} 个文件）：双封面、HyperFrames HTML 分镜、`publish-manifest.json`。",
            f"- `04_私信成交/`（{zip_counts.get('04_私信成交', 0)} 个文件）：私信成交/异议/续费话术库、`offer-stack.json`。",
            f"- `05_备选资产/`（{zip_counts.get('05_备选资产', 0)} 个文件）：图文卡片、播客脚本、EPUB、GEO 落地页、邮件漏斗、对比评测、深度简报等。",
            "",
            "## 合规与诚实边界提醒",
            "",
            "- 飞书/钉钉 JSON 默认**不会自动外发**，需确认 webhook 地址后手动发送。",
            "- 所有周报指标、台账数据与报价阶梯均默认留空或使用显式占位符，禁止虚构数字与链接。",
            "",
        ]
    )


def _classify_rel_path(rel: Path) -> str | None:
    name = rel.name
    top = rel.parts[0] if rel.parts else ""

    if name in {"delivery-pack.zip", "omni-bundle.json"}:
        return None
    if name == "START_HERE.md":
        return "00_START_HERE.md"
    if name in {"wechat-brief.txt", "feishu-card.json", "dingtalk-markdown.json", "distribution-pack.json", "7-day-execution.csv"}:
        return f"01_今天直接发/{name}"
    if name in {
        "client-weekly-report.md",
        "client-delivery-table.csv",
        "sop-checklist.md",
        "sop-checklist.csv",
        "launch-readiness-gate.json",
        "compliance-check.json",
    }:
        return f"02_客户交付/{name}"
    if name == "publish-manifest.json":
        return f"03_视频与封面/{name}"
    if top in {"covers", "hyperframes"}:
        return f"03_视频与封面/{rel.as_posix()}"
    if name in {"dm-closing-scripts.json", "offer-stack.json"}:
        return f"04_私信成交/{name}"
    return f"05_备选资产/{rel.as_posix()}"


def build_delivery_zip_package(
    output_dir: str | Path,
    bundle: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate START_HERE.md, 7-day-execution.csv, compliance-check.json and delivery-pack.zip."""
    base = Path(output_dir)
    base.mkdir(parents=True, exist_ok=True)
    topic = str((bundle or {}).get("topic") or "标准化交付总包").strip()

    exec_csv_path = base / "7-day-execution.csv"
    execution_days = _write_execution_csv(exec_csv_path, topic)

    compliance = run_compliance_check(base)
    compliance_path = base / "compliance-check.json"
    compliance_path.write_text(json.dumps(compliance, ensure_ascii=False, indent=2), encoding="utf-8")

    # Pre-count bucketed entries so START_HERE.md reflects the exact archive contents
    bucket_entries: list[tuple[Path, str]] = []
    bucket_counts: dict[str, int] = {}
    for fp in sorted(base.rglob("*")):
        if not fp.is_file():
            continue
        rel = fp.relative_to(base)
        arcname = _classify_rel_path(rel)
        if not arcname or arcname == "00_START_HERE.md":
            continue
        bucket_entries.append((fp, arcname))
        if "/" in arcname:
            b = arcname.split("/", 1)[0]
            bucket_counts[b] = bucket_counts.get(b, 0) + 1

    start_here_path = base / "START_HERE.md"
    start_here_path.write_text(_render_start_here_md(topic, compliance, bucket_counts), encoding="utf-8")

    zip_path = base / "delivery-pack.zip"
    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(start_here_path, arcname="00_START_HERE.md")
        for fp, arcname in bucket_entries:
            zf.write(fp, arcname=arcname)

    return {
        "schema": SCHEMA_VERSION,
        "zip_path": str(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "zip_file_count": 1 + len(bucket_entries),
        "bucket_counts": bucket_counts,
        "start_here_path": str(start_here_path),
        "execution_csv_path": str(exec_csv_path),
        "execution_days": execution_days,
        "compliance_check_path": str(compliance_path),
        "compliance_summary": compliance["summary"],
        "safe_to_publish_raw": compliance["safe_to_publish_raw"],
    }
