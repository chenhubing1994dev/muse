"""Autonomous Deep Cognition, First-Principles Decomposition, Dialectical Red-Team Tribunal,
and Rust-Accelerated Bayesian Belief Updating for Muse.

Strictly honors Muse's Product Charter (`docs/VISION.md`):
- Separates empirical source evidence (`[S#]` + SHA-256) from structural analogies and symbolic inspiration.
- Any Oriental symbolic lens (`xuanshu_fusion`) is explicitly stamped with
  `epistemic_labels=("symbolic_inspiration", "unverified_hypothesis")`, `is_evidence=False`, `is_prediction=False`.
- Uses compiled Rust `SimHash64 + POPCNT` (`muse.native_dsp.cluster_texts_simhash_fast`) to discount
  near-duplicate/syndicated sources before computing log-odds Bayesian posteriors.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any, Sequence
from urllib.parse import urlsplit


_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,}|[\u4e00-\u9fff]{2,4}")
_QUANT_EVIDENCE_RE = re.compile(
    r"(?:\b\d+(?:\.\d+)?\s*(?:%|ms|s|x|GB|MB|dB|p\s*[<=>]\s*0\.\d+|n\s*=\s*\d+)\b|"
    r"\d+(?:\.\d+)?(?:%|倍|毫秒|秒|样本|对照组|实验))",
    re.IGNORECASE,
)
_REFUTE_MARKERS = (
    "limitation", "failed", "refute", "no significant", "overhead", "regression",
    "bias", "confound", "caveat", "risk", "局限", "失败", "反证", "未显著", "偏差", "风险", "瓶颈",
)
_SUPPORT_MARKERS = (
    "improve", "outperform", "validated", "benchmark", "significant", "verified", "speedup",
    "proven", "effective", "提升", "显著", "验证", "基准", "有效", "加速", "优于",
)


def extract_salient_evidence_excerpt(
    text: str,
    claim_or_question: str,
    *,
    max_chars: int = 2800,
) -> str:
    """Extract the most claim-relevant and empirically dense paragraphs instead of blind `[:900]` truncation."""
    raw = str(text or "").strip()
    if len(raw) <= max_chars:
        return raw

    q_tokens = {tok.lower() for tok in _TOKEN_RE.findall(str(claim_or_question or ""))}
    # Split into paragraphs or ~320-char windows
    raw_paras = [p.strip() for p in re.split(r"\n\s*\n|\r\n\s*\r\n", raw) if p.strip()]
    chunks: list[str] = []
    for p in raw_paras:
        if len(p) <= 520:
            chunks.append(p)
        else:
            for start in range(0, len(p), 420):
                chunks.append(p[start : start + 460].strip())
    if not chunks:
        return raw[:max_chars]

    scored: list[tuple[float, int, str]] = []
    for idx, ch in enumerate(chunks):
        c_tokens = {tok.lower() for tok in _TOKEN_RE.findall(ch)}
        overlap = len(q_tokens & c_tokens) / max(1.0, math.sqrt(len(q_tokens) or 1))
        quant_hits = min(4, len(_QUANT_EVIDENCE_RE.findall(ch)))
        lead_bonus = 0.65 if idx == 0 else (0.25 if idx == 1 else 0.0)
        score = overlap * 2.4 + quant_hits * 0.85 + lead_bonus
        scored.append((score, idx, ch))

    # Pick top chunks by salience, then restore original document reading order
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen: list[tuple[int, str]] = []
    used_chars = 0
    for _sc, idx, ch in scored:
        if used_chars + len(ch) + 4 > max_chars:
            if not chosen:
                chosen.append((idx, ch[:max_chars]))
            break
        chosen.append((idx, ch))
        used_chars += len(ch) + 2

    chosen.sort(key=lambda item: item[0])
    return "\n\n".join(c for _, c in chosen)[:max_chars]


def decompose_first_principles(question: str, *, context: str = "") -> dict[str, Any]:
    """Decompose any research/engineering/business question into irreducible axioms, causal bottlenecks, and counterfactuals."""
    q_clean = " ".join(str(question or "").split()).strip() or "如何构建可持续复利的智能体系统"
    q_low = f"{q_clean} {context}".lower()

    if any(k in q_low for k in ("赚钱", "商业", "变现", "报价", "客户", "revenue", "monetiz", "saas", "pricing")):
        domain = "value_economics"
        axioms = [
            "公理 1（价值捕获守恒）：可持续收入 = 客户感知的确定性收益 × 信任折现因子 − 切换摩擦成本。",
            "公理 2（边际交付杠杆）：单人/小团队复利上限取决于将非标人力服务压缩为可复用软件/模板资产的比例。",
            "公理 3（获客反脆弱）：高留存内容与可交互免费诊断工具能将冷流量 CAC 趋近于零。",
        ]
        bottlenecks = ["真实付费意愿（WTP）尚未经最小预售验证", "交付链路中人工返工占比过高", "从内容曝光到私域线索缺乏低摩擦承接物"]
        causal_chain = "高频刚需痛点识别 -> 免费可交互诊断铅磁铁 -> 建立专业信任 -> 三档阶梯报价转化 -> 标准化资产复利"
        counterfactual = "反事实检验：若移除免费可交互诊断工具、仅保留纯文字推销，精准线索转化率预计下降 ≥45%。"
    elif any(k in q_low for k in ("视频", "短片", "完播", "剪辑", "渲染", "字幕", "video", "wan", "ffmpeg", "tts")):
        domain = "audiovisual_attention"
        axioms = [
            "公理 1（注意力衰减律）：前 2.5 秒认知反差强度决定初始留存斜率，每 3–5 秒需要一次视觉/听觉模式打断。",
            "公理 2（视听负荷正交）：画面信息图应承载结构与锚点，旁白承载因果叙事，避免全屏文字墙与字幕互相抢占视觉通道。",
            "公理 3（声学信噪优先）：人声清晰度（2–4 kHz 存在感与 -16 LUFS 稳态响度）对完播率的贡献高于单纯堆砌花哨转场。",
        ]
        bottlenecks = ["开篇平铺直叙缺乏悬念缺口", "静态单调版式引发视觉疲劳", "背景乐掩蔽人声或动态压缩引发呼吸效应"]
        causal_chain = "3秒反常识钩子 -> 语义驱动多原型动态版式 -> 侧链闪避广播级混音 -> 完播率与互动转化跃升"
        counterfactual = "反事实检验：若固定相同配音但退回单一文字卡与线性匀速缩放，10 秒完播率预计回落 ≥25%。"
    else:
        domain = "systems_epistemology"
        axioms = [
            "公理 1（阿什比必要多样性定律）：控制系统的调度状态空间必须覆盖环境故障与资源波动的真实维度。",
            "公理 2（证伪优先认识论）：未经独立反证检索与预注册停止条件检验的假设，置信度不得超越先验基准。",
            "公理 3（Amdahl 局部加速律）：系统端到端吞吐受限于串行热点与 I/O 往返，底层零拷贝原生化应优先命中高频热路径。",
        ]
        bottlenecks = ["同源转载信息造成虚假多源共识", "缺乏正反双盲对照基准与回滚门禁", "跨进程/重复序列化开销吞噬算力预算"]
        causal_chain = "第一性拆解 -> 正反独立证据聚类 -> 贝叶斯似然更新 -> 受控沙盒对照实验 -> 经验沉淀"
        counterfactual = "反事实检验：若关闭反面检索与 SimHash 去重，模型对错误共识的误判率将在同源回声室下翻倍。"

    return {
        "question": q_clean[:240],
        "domain_archetype": domain,
        "core_axioms": axioms,
        "bottleneck_variables": bottlenecks,
        "causal_chain": causal_chain,
        "counterfactual_probe": counterfactual,
        "orthogonal_queries": {
            "mechanism_support": f"{q_clean[:80]} empirical benchmark mechanism architecture",
            "adversarial_falsifier": f"{q_clean[:80]} failure modes limitations selection bias",
            "boundary_transfer": f"{q_clean[:80]} cost tradeoff real world constraint",
        },
    }


def compute_bayesian_evidence_posterior(
    sources: Sequence[dict[str, Any]],
    claim_text: str,
    *,
    prior: float = 0.50,
    counter_query: str = "",
) -> dict[str, Any]:
    """Compute a source-deduplicated Bayesian log-odds belief update over empirical sources.

    Uses Rust `SimHash64 + POPCNT` to discount syndicated/near-duplicate texts so echoed copies
    cannot artificially inflate posterior confidence.
    """
    from muse.native_dsp import cluster_texts_simhash_fast

    p0 = max(0.05, min(0.95, float(prior)))
    if not sources:
        return {
            "epistemic_model": "bayesian_log_odds_simhash_discounted_v1",
            "prior_probability": round(p0, 4),
            "posterior_probability": round(p0, 4),
            "credible_interval_90": [round(max(0.02, p0 - 0.28), 4), round(min(0.98, p0 + 0.28), 4)],
            "information_gain_bits": 0.0,
            "raw_source_count": 0,
            "independent_cluster_count": 0,
            "unique_domain_count": 0,
            "cluster_backend": "empty",
            "epistemic_verdict": "insufficient_evidence",
            "evidence_trace": [],
            "next_highest_voi_action": "补充至少 2 个独立发布域的正向实证基准与 1 个反面边界来源。",
        }

    texts = [str(s.get("text") or s.get("search_snippet") or s.get("snippet") or s.get("title") or "")[:4000] for s in sources]
    cluster_ids, simhashes, cluster_backend = cluster_texts_simhash_fast(texts, max_hamming_distance=10)
    cluster_seen_counts: dict[int, int] = {}
    domains_seen: set[str] = set()

    log_odds = math.log(p0 / (1.0 - p0))
    trace: list[dict[str, Any]] = []
    support_mass = 0.0
    refute_mass = 0.0

    for idx, (src, cid, shash, body) in enumerate(zip(sources, cluster_ids, simhashes, texts), start=1):
        occ = cluster_seen_counts.get(cid, 0) + 1
        cluster_seen_counts[cid] = occ
        # Diminishing weight for near-duplicate syndicated cluster members (1, 1/3, 1/5, ...)
        independence_discount = 1.0 / (1.0 + 2.0 * (occ - 1))

        url = str(src.get("url") or "")
        host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
        domain_novelty = 1.0 if (host and host not in domains_seen) else 0.55
        if host:
            domains_seen.add(host)

        body_low = body.lower()
        quant_count = min(6, len(_QUANT_EVIDENCE_RE.findall(body)))
        has_sha = isinstance(src.get("sha256"), str) and len(str(src.get("sha256"))) == 64
        rigor = min(1.0, 0.35 + 0.09 * quant_count + (0.15 if has_sha else 0.0) + (0.12 if len(body) >= 400 else 0.0))

        is_counter_channel = bool(counter_query and str(src.get("query") or "") == counter_query)
        sup_hits = sum(1 for m in _SUPPORT_MARKERS if m in body_low)
        ref_hits = sum(1 for m in _REFUTE_MARKERS if m in body_low)

        if is_counter_channel or ref_hits > sup_hits + 1:
            direction = "counter_or_boundary"
            raw_log_lr = -(0.28 + 0.08 * min(4, ref_hits))
        elif sup_hits >= ref_hits and len(body.strip()) >= 120:
            direction = "supporting"
            raw_log_lr = +(0.32 + 0.07 * min(4, sup_hits))
        else:
            direction = "neutral_context"
            raw_log_lr = 0.0

        weight = round(independence_discount * domain_novelty * rigor, 4)
        delta_lo = raw_log_lr * weight
        log_odds = max(-4.2, min(4.2, log_odds + delta_lo))
        if delta_lo > 0:
            support_mass += abs(delta_lo)
        elif delta_lo < 0:
            refute_mass += abs(delta_lo)

        trace.append({
            "source_ref": f"S{idx}",
            "domain": host or "local",
            "simhash64": f"{shash:016x}",
            "cluster_id": int(cid),
            "direction": direction,
            "effective_weight": weight,
            "log_lr_delta": round(delta_lo, 4),
        })

    post = 1.0 / (1.0 + math.exp(-log_odds))
    indep_clusters = len(set(cluster_ids))
    # Credible band narrows as independent evidence mass grows
    effective_n = max(0.5, support_mass + refute_mass)
    half_band = max(0.06, min(0.28, 0.30 / math.sqrt(1.0 + 1.8 * effective_n)))
    ci_low = max(0.01, post - half_band)
    ci_high = min(0.99, post + half_band)

    # KL divergence D_KL(Bernoulli(post) || Bernoulli(p0)) in bits
    eps = 1e-9
    p_c = max(eps, min(1.0 - eps, post))
    kl_nats = p_c * math.log(p_c / p0) + (1.0 - p_c) * math.log((1.0 - p_c) / (1.0 - p0))
    kl_bits = max(0.0, kl_nats / math.log(2.0))

    if indep_clusters < 2 or (support_mass + refute_mass) < 0.18:
        verdict = "insufficient_evidence"
    elif support_mass >= 0.25 and refute_mass >= 0.22 and 0.35 <= post <= 0.72:
        verdict = "contested"
    elif post >= 0.64:
        verdict = "supported"
    elif post <= 0.36:
        verdict = "refuted"
    else:
        verdict = "contested"

    if indep_clusters < 2:
        voi_action = "当前独立信息簇不足（同源回声风险高），优先抓取跨学科/异构发布域的一手基准数据。"
    elif refute_mass < 0.08:
        voi_action = "缺少强力反证样本，下一步信息增益最高动作：专门检索失败案例、成本上限与反例边界。"
    elif verdict == "contested":
        voi_action = "正反证据势均力敌，建议将分歧变量编译为本地 A/B 对照沙盒实验以裁决冲突。"
    else:
        voi_action = "证据方向较清晰，建议在预注册停止阈值下启动小规模受控实验验证迁移收益。"

    return {
        "epistemic_model": "bayesian_log_odds_simhash_discounted_v1",
        "prior_probability": round(p0, 4),
        "posterior_probability": round(post, 4),
        "credible_interval_90": [round(ci_low, 4), round(ci_high, 4)],
        "information_gain_bits": round(kl_bits, 4),
        "raw_source_count": len(sources),
        "independent_cluster_count": indep_clusters,
        "unique_domain_count": len(domains_seen),
        "cluster_backend": cluster_backend,
        "epistemic_verdict": verdict,
        "evidence_trace": trace,
        "next_highest_voi_action": voi_action,
    }


def run_dialectical_tribunal(
    topic_or_question: str,
    *,
    sources: Sequence[dict[str, Any]] = (),
    context: str = "",
    prior: float = 0.50,
    counter_query: str = "",
    include_symbolic_lens: bool = True,
    use_local_llm: bool = True,
    workspace: Any = None,
) -> dict[str, Any]:
    """Execute a 4-seat adversarial Dialectical Tribunal + Bayesian belief update + runnable experiment spec.

    Works seamlessly both when a local loopback LLM is online (enriching the debate) AND completely
    offline via deterministic structural reasoning.
    """
    clean_q = " ".join(str(topic_or_question or "").split()).strip() or "如何提升自主研究与高价值创造闭环"
    fp = decompose_first_principles(clean_q, context=context)
    bayes = compute_bayesian_evidence_posterior(
        sources,
        clean_q,
        prior=prior,
        counter_query=counter_query,
    )

    symbolic_seat: dict[str, Any] | None = None
    if include_symbolic_lens:
        try:
            from muse.xuanshu_fusion import fuse_symbolic_lenses

            seed = int(hashlib.sha256(clean_q.encode("utf-8")).hexdigest()[:8], 16)
            fused = fuse_symbolic_lenses(clean_q, seed=seed)
            top_prompt = (fused.get("prompts") or [{}])[0]
            symbolic_seat = {
                "lens_summary": str(top_prompt.get("prompt") or "以动静相生视角审视系统张力")[:240],
                "counterfactual_spark": str(
                    ((fused.get("lenses") or {}).get("iching") or {}).get("changing_hint")
                    or "物极必反：高吞吐扩张期须预留安全制动余量"
                )[:200],
                "epistemic_labels": ["symbolic_inspiration", "unverified_hypothesis"],
                "is_evidence": False,
                "is_prediction": False,
            }
        except Exception:
            symbolic_seat = {
                "lens_summary": "象征启发（待验证假设）：在快速激进探索与稳态质量护栏之间保持动态张力。",
                "counterfactual_spark": "若只追求表面扩张而忽视底层校验，系统脆弱性将非线性累积。",
                "epistemic_labels": ["symbolic_inspiration", "unverified_hypothesis"],
                "is_evidence": False,
                "is_prediction": False,
            }

    seats = [
        {
            "seat_id": "thesis_architect",
            "role_zh": "第一性原理架构师（正方立论）",
            "stance": "construct_mechanism",
            "argument": (
                f"围绕「{clean_q[:60]}」，核心突破口在于：{fp['causal_chain']}。"
                f"遵循 {fp['core_axioms'][0]}"
            ),
        },
        {
            "seat_id": "red_team_skeptic",
            "role_zh": "红队方法论审讯官（反方证伪）",
            "stance": "adversarial_critique",
            "argument": (
                f"警惕三大失效陷阱：（1）{fp['bottleneck_variables'][0]}；（2）{fp['bottleneck_variables'][1]}；"
                f"（3）古德哈特定律风险——若只优化表面指标而忽略真实留存/净收益，会导致空转伪进化。"
                f"{fp['counterfactual_probe']}"
            ),
        },
        {
            "seat_id": "isomorphism_weaver",
            "role_zh": "跨域结构同构师（控制论×博弈论迁移）",
            "stance": "cross_domain_transfer",
            "argument": (
                "跨域结构映射：借鉴控制论 PID 闭环（以真实转化/质检误差驱动负反馈修正，而非开环盲目生成）"
                "与演化博弈中的 Multi-Armed Bandit（80% 算力投入已验证高产出模板，20% 探索新变体），"
                "同时声明负类比边界：人类审美与商业信任存在阈值效应，不能简化为纯线性梯度。"
            ),
        },
        {
            "seat_id": "commander_arbiter",
            "role_zh": "统帅贝叶斯裁决官（综合与实验编译）",
            "stance": "synthesis_and_experiment",
            "argument": (
                f"综合正反交锋与 {bayes['independent_cluster_count']} 个独立证据簇："
                f"后验置信度 {bayes['posterior_probability']:.1%}（90% 置信带 "
                f"{bayes['credible_interval_90'][0]:.0%}–{bayes['credible_interval_90'][1]:.0%}，"
                f"裁决：{bayes['epistemic_verdict']}）。下一步最高信息价值动作：{bayes['next_highest_voi_action']}"
            ),
        },
    ]

    llm_refinement: str | None = None
    reasoning_mode = "deterministic_structured_tribunal"
    if use_local_llm and workspace is not None:
        try:
            from muse.autonomous_research_llm_ops import _build_local_llm_client

            client, err = _build_local_llm_client(workspace)
            if client is not None and err is None:
                resp = client.chat(
                    [
                        {
                            "role": "system",
                            "content": "你是 Muse 深度辩证思考中枢。请用精炼中文给出 120 字以内的破局洞见与最关键的 1 个可证伪预测，不虚构外部引用。",
                        },
                        {
                            "role": "user",
                            "content": f"议题：{clean_q}\n第一性因果链：{fp['causal_chain']}\n红队瓶颈：{'; '.join(fp['bottleneck_variables'])}",
                        },
                    ],
                    temperature=0.2,
                    max_tokens=260,
                )
                if isinstance(resp, str) and resp.strip():
                    llm_refinement = resp.strip()[:480]
                    reasoning_mode = "hybrid_local_llm_plus_bayesian"
        except Exception:
            llm_refinement = None

    experiment_spec = {
        "schema": "muse-autoresearch-spec-v1",
        "title": f"可证伪对照实验：{clean_q[:48]}",
        "hypothesis": f"在固定算力预算下，执行「{fp['causal_chain'][:72]}」能显著优于单通道基线。",
        "primary_metric": (
            "net_contribution_per_hour"
            if fp["domain_archetype"] == "value_economics"
            else ("retention_and_qa_pass_score" if fp["domain_archetype"] == "audiovisual_attention" else "verified_evidence_precision")
        ),
        "target_improvement": ">= +15% vs baseline without violating 50% CPU/RAM guardrail",
        "kill_criteria": "若连续 3 次对照运行未达 +5% 提升或触发任何质量回退，立即终止并归档反例经验。",
        "approval_required": True,
        "commander_gate": "waiting_approval",
    }

    return {
        "schema": "muse-deep-cognition-v1",
        "epistemic_status": "STRUCTURED_REASONING_AND_BAYESIAN_ESTIMATE",
        "reasoning_mode": reasoning_mode,
        "first_principles": fp,
        "bayesian_posterior": bayes,
        "dialectical_seats": seats,
        "symbolic_inspiration_lens": symbolic_seat,
        "llm_executive_insight": llm_refinement,
        "compiled_experiment_spec": experiment_spec,
    }
