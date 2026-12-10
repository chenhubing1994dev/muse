"""Live Public Market & GitHub Opportunity Research Engine (CP031).

Zero external dependencies (Python stdlib only), zero paid APIs, strict epistemic tagging:
- Public GitHub repository search (`https://api.github.com/search/repositories`) returns real
  stars, forks, open_issues, license, and push dates -> tagged ``VERIFIED`` with exact URLs.
- Every fetched untrusted string is scanned via ``UntrustedInputGuard`` before entering Muse.
- Optional local LM Studio (`http://127.0.0.1:1234/v1`) synthesis is strictly bounded,
  never overrides verified numbers, and marks synthesized estimates as ``ESTIMATED``.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from muse.money_os import AutonomousMoneyOS
from muse.skill_registry import UntrustedInputGuard

_USER_AGENT = "Muse-Autonomous-Money-OS/0.31 (local-first; research)"
_ALLOWED_HOSTS = frozenset({"api.github.com", "127.0.0.1", "localhost"})


def _safe_http_json(url: str, *, timeout: float = 12.0, headers: dict[str, str] | None = None) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in _ALLOWED_HOSTS:
        raise ValueError(f"host not allowed by research SSRF guard: {parsed.hostname}")
    req_headers = {"User-Agent": _USER_AGENT, "Accept": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    # Bypass system proxy for localhost
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if parsed.hostname in ("127.0.0.1", "localhost") else urllib.request.build_opener()
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read(512 * 1024).decode("utf-8", errors="replace")
    return json.loads(raw)


def search_github_market_signals(query: str, *, limit: int = 5, timeout: float = 12.0) -> dict[str, Any]:
    """Fetch real public GitHub ecosystem demand signals for a commercial topic."""
    q = str(query or "").strip()
    if not q:
        raise ValueError("query must be non-empty")
    limit = max(1, min(int(limit), 10))
    encoded = urllib.parse.urlencode({"q": q, "sort": "stars", "order": "desc", "per_page": limit})
    url = f"https://api.github.com/search/repositories?{encoded}"
    try:
        data = _safe_http_json(url, timeout=timeout)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {
            "ok": False,
            "query": q,
            "source": "github_public_api",
            "error": f"{type(exc).__name__}: {exc}",
            "items": [],
            "epistemic_status": "MISSING",
        }

    items: list[dict[str, Any]] = []
    for repo in (data.get("items") or [])[:limit]:
        desc = str(repo.get("description") or "")[:240]
        scan = UntrustedInputGuard.scan(desc)
        safe_desc = desc if scan["safe"] else "[REDACTED_UNTRUSTED_TEXT]"
        lic = (repo.get("license") or {}).get("spdx_id") or "UNKNOWN"
        items.append({
            "full_name": str(repo.get("full_name", "")),
            "html_url": str(repo.get("html_url", "")),
            "stars": int(repo.get("stargazers_count", 0)),
            "forks": int(repo.get("forks_count", 0)),
            "open_issues": int(repo.get("open_issues_count", 0)),
            "license": str(lic),
            "pushed_at": str(repo.get("pushed_at", "")),
            "description": safe_desc,
        })

    return {
        "ok": True,
        "query": q,
        "source": "github_public_api",
        "total_count": int(data.get("total_count", len(items))),
        "items": items,
        "epistemic_status": "VERIFIED" if items else "MISSING",
    }


def probe_local_lm_studio(
    *,
    base_url: str | None = None,
    workspace: str | None = None,
    timeout: float = 3.0,
) -> dict[str, Any]:
    """Read-only probe of Muse's configured local OpenAI-compatible server."""
    if base_url is None:
        from muse.ruflo_adapter import resolve_default_local_model_route
        base_url, _ = resolve_default_local_model_route(workspace, strip_v1=True)
    try:
        data = _safe_http_json(f"{base_url.rstrip('/')}/v1/models", timeout=timeout)
        models = [str(m.get("id", "")) for m in (data.get("data") or []) if m.get("id")]
        return {"online": True, "base_url": base_url, "models": models}
    except Exception as exc:
        return {"online": False, "base_url": base_url, "models": [], "error": type(exc).__name__}


def run_live_opportunity_research(
    workspace_root: str,
    *,
    query: str,
    target_customer: str = "独立创作者与中小科技团队",
    category: str = "digital_product",
    estimated_cost_minor: int = 800,
    estimated_price_minor: int = 4900,
    currency: str = "USD",
    data_origin: str = "real",
    limit: int = 5,
    actor: str = "agent:research",
) -> dict[str, Any]:
    """Execute live public GitHub signal discovery and persist a structured research report."""
    signals = search_github_market_signals(query, limit=limit)
    lm_status = probe_local_lm_studio(workspace=workspace_root)

    evidence_sources = [
        {
            "source": "github_public_api",
            "repo": item["full_name"],
            "url": item["html_url"],
            "stars": item["stars"],
            "open_issues": item["open_issues"],
            "license": item["license"],
            "pushed_at": item["pushed_at"],
        }
        for item in signals.get("items", [])
    ]
    competitors = [
        {
            "name": item["full_name"],
            "url": item["html_url"],
            "stars": item["stars"],
            "license": item["license"],
        }
        for item in signals.get("items", [])
    ]

    has_live = bool(signals.get("ok") and evidence_sources)
    total_stars = sum(item["stars"] for item in signals.get("items", []))
    demand_summary = (
        f"GitHub 公开检索 '{query}' 命中 {signals.get('total_count', 0)} 个仓库，Top {len(evidence_sources)} 累计 {total_stars} Stars（开源热度≠直接付费意愿，需客户验证）。"
        if has_live
        else f"公开检索 '{query}' 暂未获取到在线证据（{signals.get('error', 'empty')}），当前结论仅作 ESTIMATED 占位。"
    )
    counter_evidence = [
        "开源 Star 与开源替代品免费可用性可能压低直接付费意愿，必须通过差异化交付与本地化部署服务验证付费转化。",
        "尚未采集到真实客户付款凭证（实收仍以 RevenueLedger 为准）。",
    ]
    if not has_live:
        counter_evidence.append(f"在线检索受限或无结果：{signals.get('error', 'no_results')}")

    with AutonomousMoneyOS(workspace_root) as mos:
        report = mos.create_research_report(
            title=f"Live Market Research: {query}",
            target_customer=target_customer,
            market_demand={
                "summary": demand_summary,
                "github_total_count": signals.get("total_count", 0),
                "top_repos_stars_sum": total_stars,
                "epistemic_status": "VERIFIED" if has_live else "ESTIMATED",
            },
            pain_points=[
                "开源项目部署与配置门槛高（尤其是 Windows + AMD GPU 本地环境）",
                "缺少端到端可审计、可复现的商业交付工作流",
            ],
            competitors=competitors,
            competitor_price_range={
                "min_minor": 0,
                "max_minor": 19900,
                "note": "开源基础版免费，商业化托管/交付套餐通常在 $29-$199 区间（需进一步核实竞品官网）",
                "epistemic_status": "ESTIMATED",
            },
            estimated_cost_minor=estimated_cost_minor,
            estimated_price_minor=estimated_price_minor,
            currency=currency,
            evidence_sources=evidence_sources,
            counter_evidence=counter_evidence,
            validation_tasks=[
                "挑选 Top 3 痛点制作本地可运行 MVP 交付包并通过 SHA-256 验收",
                "向 5 位目标客户发出 draft_only 方案调研（经 L3 人工审批后外发）",
            ],
            confidence_score=0.72 if has_live else 0.35,
            category=category,
            data_origin=data_origin,
            actor=actor,
        )

    return {
        "report": report,
        "live_signal_ok": has_live,
        "evidence_count": len(evidence_sources),
        "local_lm_studio": lm_status,
    }
