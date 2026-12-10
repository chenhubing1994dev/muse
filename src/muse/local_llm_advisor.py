"""Local LM Studio Commercial Synthesis Advisor (CP032).

Zero external dependencies (Python stdlib only), zero paid APIs, strict local-only SSRF guard:
- Connects ONLY to localhost / 127.0.0.1 OpenAI-compatible endpoints (e.g. LM Studio `:1234`).
- Synthesizes structured commercial positioning, MVP product blueprints, differentiation points,
  and risk counterpoints from VERIFIED live market signals.
- Strictly marks every LLM-synthesized conclusion as ``ESTIMATED`` (never overrides ``VERIFIED``
  or ``MEASURED`` evidence) and scans outputs via ``UntrustedInputGuard``.
- Falls back deterministically when LM Studio is offline or returns non-JSON output.
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from muse.live_market_research import probe_local_lm_studio, search_github_market_signals
from muse.money_os import AutonomousMoneyOS
from muse.skill_registry import UntrustedInputGuard

_LOCAL_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost"})
_USER_AGENT = "Muse-Autonomous-Money-OS/0.32 (local-first; lm-studio-advisor)"
_NON_CHAT_TOKENS = ("embed", "voxcpm", "whisper", "rerank", "tts")


def _safe_local_post_json(
    url: str,
    payload: dict[str, Any],
    *,
    timeout: float = 35.0,
) -> dict[str, Any]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in _LOCAL_ALLOWED_HOSTS:
        raise ValueError(f"host not allowed by local LLM SSRF guard: {parsed.hostname}")
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": _USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        raw = resp.read(512 * 1024).decode("utf-8", errors="replace")
    return json.loads(raw)


def select_chat_model(models: list[str], *, preferred: str = "") -> str:
    """Pick the best available local chat model, skipping embedding/audio-only models."""
    clean = [str(m).strip() for m in models if str(m).strip()]
    if preferred and preferred in clean:
        return preferred
    chat_candidates = [m for m in clean if not any(tok in m.lower() for tok in _NON_CHAT_TOKENS)]
    if not chat_candidates:
        return clean[0] if clean else ""
    for kw in ("qwen", "gemma", "llama", "mistral", "deep"):
        for cand in chat_candidates:
            if kw in cand.lower():
                return cand
    return chat_candidates[0]


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Extract a JSON object from raw LLM text (stripping <think> blocks and code fences)."""
    cleaned = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S | re.I).strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.S | re.I)
    candidates = [fence.group(1)] if fence else []
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])
    for cand in candidates:
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            continue
    return None


def _sanitize_text(val: Any, *, max_len: int = 240) -> str:
    text = str(val or "").strip()[:max_len]
    if not text:
        return ""
    scan = UntrustedInputGuard.scan(text)
    return text if scan["safe"] else "[REDACTED_UNTRUSTED_TEXT]"


def _sanitize_str_list(val: Any, *, max_items: int = 5, max_len: int = 200) -> list[str]:
    if not isinstance(val, list):
        return []
    out: list[str] = []
    for item in val[:max_items]:
        s = _sanitize_text(item, max_len=max_len)
        if s:
            out.append(s)
    return out


def _deterministic_fallback(query: str, signals: dict[str, Any], *, reason: str) -> dict[str, Any]:
    items = signals.get("items") or []
    top_names = ", ".join(item.get("full_name", "") for item in items[:3] if item.get("full_name")) or query
    return {
        "ok": True,
        "source": "deterministic_fallback",
        "fallback_reason": reason,
        "local_only": True,
        "cost_minor": 0,
        "model_id": "",
        "latency_ms": 0,
        "epistemic_status": "ESTIMATED",
        "mvp_product_name": f"Muse 本地化商业交付包：{query}",
        "positioning": f"围绕 {top_names} 生态，提供开箱即用的 Windows 本地部署、自动化工作流与可审计交付服务。",
        "differentiation_points": [
            "零云端数据外传与零按次 API 费用，适配本地消费级 GPU",
            "内置 SHA-256 交付物校验与防篡改商业账本",
        ],
        "target_personas": ["中小科技团队", "独立内容创作者", "本地私有化部署客户"],
        "pricing_rationale": "以一次性交付包 + 可选维护订阅切入，锚定开源免费替代品与高价 SaaS 之间的空白带。",
        "risk_counterpoints": [
            "开源项目免费可用可能压低纯工具付费率，必须通过省时交付与行业模板体现溢价。",
            "本地硬件差异（如 AMD/NVIDIA 驱动）可能推高售后支持成本。",
        ],
        "next_validation_steps": [
            "用本地沙箱跑通 1 份真实 MVP 交付包并通过 SHA-256 验收",
            "向 5 位种子客户发送 draft_only 方案调研（经 L3 人工审批后外发）",
        ],
    }


def synthesize_commercial_blueprint(
    query: str,
    signals: dict[str, Any],
    *,
    base_url: str | None = None,
    model: str = "",
    workspace: str | None = None,
    timeout: float = 60.0,
    max_tokens: int = 900,
) -> dict[str, Any]:
    """Use Muse's configured local OpenAI-compatible server to synthesize an ESTIMATED commercial blueprint."""
    q = str(query or "").strip()
    if not q:
        raise ValueError("query must be non-empty")

    if base_url is None:
        from muse.ruflo_adapter import resolve_default_local_model_route
        base_url, default_model = resolve_default_local_model_route(workspace, strip_v1=True)
        if not model and default_model:
            model = default_model

    lm_probe = probe_local_lm_studio(base_url=base_url, timeout=min(3.0, timeout))
    if not lm_probe.get("online"):
        return _deterministic_fallback(q, signals, reason=f"lm_studio_offline:{lm_probe.get('error', 'unreachable')}")

    chosen_model = select_chat_model(lm_probe.get("models") or [], preferred=model)
    if not chosen_model:
        return _deterministic_fallback(q, signals, reason="no_local_models_loaded")

    compact_repos = [
        {
            "repo": it.get("full_name", ""),
            "stars": it.get("stars", 0),
            "license": it.get("license", "UNKNOWN"),
            "description": it.get("description", "")[:120],
        }
        for it in (signals.get("items") or [])[:5]
    ]

    system_prompt = (
        "You are Muse's local-first commercial strategist. Respond ONLY with a compact valid JSON object "
        "(no markdown, no explanation) with keys: mvp_product_name (string), positioning (string), "
        "differentiation_points (array of 2-3 strings), target_personas (array of 2-3 strings), "
        "pricing_rationale (string), risk_counterpoints (array of 2 strings), "
        "next_validation_steps (array of 2 strings). Use concise Chinese. Never fabricate revenue."
    )
    user_prompt = json.dumps(
        {
            "topic": q,
            "verified_github_signals": compact_repos,
            "constraints": "Windows local-first, 12GB VRAM, zero paid cloud API, honest ESTIMATED output.",
        },
        ensure_ascii=False,
    )

    t0 = time.monotonic()
    try:
        resp = _safe_local_post_json(
            f"{base_url.rstrip('/')}/v1/chat/completions",
            {
                "model": chosen_model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.2,
                "max_tokens": max(128, min(int(max_tokens), 1536)),
                "response_format": {"type": "json_object"},
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=timeout,
        )
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError) as exc:
        return _deterministic_fallback(q, signals, reason=f"lm_studio_call_failed:{type(exc).__name__}")

    latency_ms = int((time.monotonic() - t0) * 1000)
    choices = resp.get("choices") or []
    content = ""
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        content = str(msg.get("content") or "")

    parsed = _extract_json_object(content)
    if not parsed:
        return _deterministic_fallback(q, signals, reason="lm_studio_non_json_output")

    fb = _deterministic_fallback(q, signals, reason="partial_field_fill")
    return {
        "ok": True,
        "source": "local_lm_studio",
        "local_only": True,
        "cost_minor": 0,
        "model_id": chosen_model,
        "latency_ms": latency_ms,
        "epistemic_status": "ESTIMATED",
        "mvp_product_name": _sanitize_text(parsed.get("mvp_product_name"), max_len=120) or fb["mvp_product_name"],
        "positioning": _sanitize_text(parsed.get("positioning"), max_len=240) or fb["positioning"],
        "differentiation_points": _sanitize_str_list(parsed.get("differentiation_points")) or fb["differentiation_points"],
        "target_personas": _sanitize_str_list(parsed.get("target_personas")) or fb["target_personas"],
        "pricing_rationale": _sanitize_text(parsed.get("pricing_rationale"), max_len=240) or fb["pricing_rationale"],
        "risk_counterpoints": _sanitize_str_list(parsed.get("risk_counterpoints")) or fb["risk_counterpoints"],
        "next_validation_steps": _sanitize_str_list(parsed.get("next_validation_steps")) or fb["next_validation_steps"],
    }


def run_live_research_with_local_synthesis(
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
    model: str = "",
    base_url: str | None = None,
    timeout: float = 35.0,
    actor: str = "agent:research",
) -> dict[str, Any]:
    """Fetch VERIFIED public GitHub signals, synthesize ESTIMATED blueprint via local LLM, and persist."""
    signals = search_github_market_signals(query, limit=limit)
    synthesis = synthesize_commercial_blueprint(
        query,
        signals,
        base_url=base_url,
        model=model,
        workspace=workspace_root,
        timeout=timeout,
    )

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
    synth_tag = f"[ESTIMATED · {synthesis['source']}:{synthesis['model_id'] or 'fallback'}]"

    demand_summary = (
        f"GitHub 公开检索 '{query}' 命中 {signals.get('total_count', 0)} 个仓库，Top {len(evidence_sources)} 累计 {total_stars} Stars；"
        f"{synth_tag} 定位建议：{synthesis['positioning']}"
        if has_live
        else f"公开检索 '{query}' 暂未获取到在线证据（{signals.get('error', 'empty')}）；{synth_tag} 定位建议：{synthesis['positioning']}"
    )

    counter_evidence = [
        "尚未采集到真实客户付款凭证（实收仍以 RevenueLedger 为准）。",
        *[f"{synth_tag} {c}" for c in synthesis["risk_counterpoints"]],
    ]

    with AutonomousMoneyOS(workspace_root) as mos:
        report = mos.create_research_report(
            title=f"AI Synthesized Research: {synthesis['mvp_product_name']}",
            target_customer=target_customer or " / ".join(synthesis["target_personas"]),
            market_demand={
                "summary": demand_summary,
                "github_total_count": signals.get("total_count", 0),
                "top_repos_stars_sum": total_stars,
                "epistemic_status": "VERIFIED" if has_live else "ESTIMATED",
                "synthesis_epistemic_status": "ESTIMATED",
                "synthesis_source": synthesis["source"],
                "synthesis_model": synthesis["model_id"],
            },
            pain_points=[f"{synth_tag} {p}" for p in synthesis["differentiation_points"]],
            competitors=competitors,
            competitor_price_range={
                "min_minor": 0,
                "max_minor": 19900,
                "note": f"{synth_tag} {synthesis['pricing_rationale']}",
                "epistemic_status": "ESTIMATED",
            },
            estimated_cost_minor=estimated_cost_minor,
            estimated_price_minor=estimated_price_minor,
            currency=currency,
            evidence_sources=evidence_sources,
            counter_evidence=counter_evidence,
            validation_tasks=[f"{synth_tag} {t}" for t in synthesis["next_validation_steps"]],
            confidence_score=0.74 if has_live else 0.35,
            category=category,
            data_origin=data_origin,
            actor=actor,
        )

    return {
        "report": report,
        "live_signal_ok": has_live,
        "evidence_count": len(evidence_sources),
        "synthesis": synthesis,
    }
