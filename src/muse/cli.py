"""Unified Muse CLI entrypoint (`muse` / `python -m muse`)."""
from __future__ import annotations

import importlib
import sys
from typing import Sequence

__version__ = "0.1.0"

# Curated subcommand registry mapping friendly CLI verbs -> (module_path, category, summary)
SUBCOMMANDS: dict[str, tuple[str, str, str]] = {
    # Core & Super Agent
    "chat": ("muse.chat_cli", "日常与总控", "命令行交互对话与助手调用"),
    "task": ("muse.task_cli", "日常与总控", "TaskQueue 任务创建、查询与生命周期管理"),
    "memory": ("muse.memory_cli", "日常与总控", "长期记忆写入、检索与归档"),
    "status": ("muse.status_api", "日常与总控", "启动本地 Status/Commander HTTP API 与 Dashboard 服务"),
    "mind": ("muse.consciousness_loop", "日常与总控", "自省与好奇心巡检（MindLoop）"),
    "soul": ("muse.soul_spark_engine", "日常与总控", "灵枢灵魂脉搏、灵机妙想火花合成与自主进化提案"),
    "soul-talk": ("muse.soul_dialogue_engine", "日常与总控", "直连 Muse 灵枢意识体对话（四大人格模式 + 本地语音发声）"),
    "soul-distill": ("muse.soul_memory_distiller", "日常与总控", "活体记忆蒸馏 → 哲学公理演化、知识星图融合与灵魂星图"),
    "soul-dream": ("muse.soul_dream_incubator", "日常与总控", "自主清醒梦孵化器、星图双星碰撞与本地实片一键直出管线"),
    "soul-evolve": ("muse.soul_evolution_studio", "日常与总控", "自主进化审批工坊、哲学公理激活、Wan 2.1 直推与旧代码替换雷达"),
    "soul-parliament": ("muse.soul_inner_parliament", "日常与总控", "四维思维议会实时辩论与自主创造力三连巡航（梦境×议会×蒸馏）"),
    "soul-chronicle": ("muse.soul_chronicle_worldview", "日常与总控", "灵魂长期人格演化年鉴（5维指纹）与多作品系列世界观连贯引擎"),
    "soul-theater": ("muse.soul_autonomous_theater", "日常与总控", "灵魂自治全链路超级剧场（6幕交响一键成片封存）与实时创作遥测"),
    "soul-podcast": ("muse.soul_aesthetic_podcast", "日常与总控", "多模态自主审美自评（真图/真音分析）与双人格灵魂圆桌播客 WAV 直出"),
    "soul-dna": ("muse.soul_dna_director", "日常与总控", "跨作品美学 DNA 遗传、自主审美驱动导演重剪 v2 与无密钥主权灵魂冷备"),
    "soul-72": ("muse.soul_72_transformations", "日常与总控", "神通广大·七十二变技能矩阵 × 自由合体进化 × 四维创作蜂群导演台"),
    "vram-pipeline": ("muse.vram_pipeline_orchestrator", "视频工厂", "12GB 显存零人工干预四阶段接力编排与自适应 Wan 2.1 档位"),
    "publish-hub": ("muse.publish_distribution_hub", "视频工厂", "统一四平台发布分发中心（YouTube/B站/小红书/抖音 · 人工主权签批）"),
    "agents": ("muse.agent_discovery", "日常与总控", "Agent 能力注册表发现与状态检查"),
    "radar": ("muse.capability_radar", "日常与总控", "系统能力雷达与短板评估"),
    "feedback": ("muse.feedback_cli", "日常与总控", "结构化反馈录入与回流"),
    "progress": ("muse.progress_cli", "日常与总控", "项目进度与里程碑查询"),
    "plan-hour": ("muse.workload_cli", "日常与总控", "按小时规划与工作负载拆解"),
    "plan-preview": ("muse.dag_scheduler", "日常与总控", "只读 DAG 拓扑波次、GPU 串行模拟与瓶颈诊断"),
    "plan-draft": ("muse.dag_scheduler", "日常与总控", "自然语言一键编排 DAG（可选本地 Qwen4 / 精简 / Mermaid）"),
    "pulse": ("muse.cli", "日常与总控", "一屏健康脉搏（环境探针/磁盘/任务队列/记忆库与行动建议）"),
    "intent": ("muse.intent_cli", "日常与总控", "用户意图解析与路由诊断"),
    "capabilities": ("muse.capability_cli", "日常与总控", "模块能力清单与权限核验"),
    "runtime": ("muse.unified_runtime", "日常与总控", "统一运行时控制入口"),
    "watchdog": ("muse.watchdog", "日常与总控", "服务健康守望与异常恢复"),
    # Video Factory
    "one-click-video": ("muse.one_click_video", "视频工厂", "一键出片主流程（选题→粤语配音→渲染→QA→MP4/ZIP）与环境自检"),
    "canto-video": ("muse.cantonese_wan21_composer", "视频工厂", "粤语离线配音 + Whisper ASR 词级硬字幕 + Wan 2.1 多镜头合流成片"),
    "video": ("muse.video_factory", "视频工厂", "视频工坊主入口（脚本/分镜/合成）"),
    "film": ("muse.cinematic_factory", "视频工厂", "电影级分镜与多镜头生产"),
    "video-studio": ("muse.video_studio", "视频工厂", "视频工作室批量编排"),
    "video-product": ("muse.video_product_builder", "视频工厂", "构建可交付视频产品与目录"),
    "video-qa": ("muse.video_qa", "视频工厂", "音视频质量门禁检测（FFprobe/响度/黑帧）"),
    "video-pack": ("muse.video_publish_package", "视频工厂", "生成多平台发布草稿包与元信息"),
    "clips": ("muse.video_highlights", "视频工厂", "高光切片与短视频二创提取"),
    "tts": ("muse.piper_tts", "视频工厂", "本地离线语音合成（Piper TTS）"),
    "ffmpeg": ("muse.ffmpeg_skill", "视频工厂", "FFmpeg 音视频处理技能直调"),
    "media": ("muse.media", "视频工厂", "媒体资产管理与探测"),
    # Research & Knowledge
    "research": ("muse.research", "深度研究与知识", "主题深度调研与来源采集"),
    "research-read": ("muse.research_fetch", "深度研究与知识", "网页/文献抓取与正文提炼"),
    "research-pipeline": ("muse.research_pipeline", "深度研究与知识", "端到端研究流水线（采集→综述→引用）"),
    "wiki-audit": ("muse.research_wiki_audit", "深度研究与知识", "ResearchWiki 证据链与引用一致性审计"),
    "wiki-review": ("muse.research_wiki_review", "深度研究与知识", "研究结论独立审查"),
    "autoresearch": ("muse.autoresearch_runner", "深度研究与知识", "自动化假设实验与 keep/discard 评测"),
    "quotes": ("muse.quote_intelligence", "深度研究与知识", "金句/观点情报提取与结构化入库"),
    "inspire": ("muse.inspiration", "深度研究与知识", "灵感库采集、聚类与创意孵化"),
    # Monetization & Delivery
    "money": ("muse.money_cli", "商业变现与交付", "Muse Autonomous Money OS 命令行入口（status/research/products/costs/quote/orders/finance/optimize）"),
    "business": ("muse.commercial_workflows", "商业变现与交付", "商业变现工作流统一入口（list/inspect/run/status/review/export/receipt/revenue）"),
    "opportunities": ("muse.business_opportunities", "商业变现与交付", "商业机会扫描、痛点评估与变现方案账本"),
    "value": ("muse.value_forge", "商业变现与交付", "高价值产品定位、定价与卖点锻造"),
    "revenue": ("muse.revenue_ledger", "商业变现与交付", "收入账本记录、对账与单位经济效益核算"),
    "studio-bridge": ("muse.creative_commander_bridge", "商业变现与交付", "创意工坊与 MuseCommander/RevenueLedger 双宇宙收敛桥接（snapshot/revenue/runs/sync-ledger）"),
    "product": ("muse.product_builder", "商业变现与交付", "数字化产品/服务交付包构建"),
    "prototype": ("muse.prototype_builder", "商业变现与交付", "快速可演示原型生成"),
    "portal": ("muse.web_portal", "商业变现与交付", "本地/展示门户与线索收集服务"),
    "prompt": ("muse.prompt_engine", "商业变现与交付", "高转化提示词模板工程化管理"),
    # Governance & Security
    "signed-review": ("muse.signed_review", "治理与安全", "Ed25519 独立签名审查工具"),
    "reviewer-attest": ("muse.reviewer_attestation", "治理与安全", "审查员身份证明与验签"),
    "evolution": ("muse.evolution_guard", "治理与安全", "系统演进守卫与回滚控制"),
    "test": ("muse.test_runner", "治理与安全", "内建测试运行器"),
}


def _print_help() -> None:
    print(f"Muse CLI v{__version__} — 本地优先的 AI 创作者、视频工厂与商业变现命令行工具\n")
    print("用法:")
    print("  muse <子命令> [参数...]")
    print("  muse run <muse模块名> [参数...]   # 直接调用任意 src/muse/<模块>.py 的 main()")
    print("  muse commands                     # 列出全部可用子命令")
    print("  muse version                      # 查看版本与运行环境\n")
    by_cat: dict[str, list[tuple[str, str]]] = {}
    for cmd, (_, cat, desc) in SUBCOMMANDS.items():
        by_cat.setdefault(cat, []).append((cmd, desc))
    for cat, items in by_cat.items():
        print(f"[{cat}]")
        for cmd, desc in items:
            print(f"  {cmd:<18} {desc}")
        print()
    print("提示: 执行 `muse <子命令> --help` 查看该子命令的完整参数说明。")


def _invoke_module(module_name: str, argv: list[str]) -> int:
    mod = importlib.import_module(module_name)
    fn = getattr(mod, "main", None)
    if not callable(fn):
        print(f"错误: 模块 {module_name} 未定义可调用的 main()", file=sys.stderr)
        return 2
    old_argv = sys.argv
    sys.argv = [module_name, *argv]
    try:
        try:
            res = fn(argv)
        except TypeError:
            res = fn()
        return int(res) if isinstance(res, int) else 0
    except SystemExit as exc:
        if exc.code is None:
            return 0
        if isinstance(exc.code, int):
            return exc.code
        print(str(exc.code), file=sys.stderr)
        return 1
    finally:
        sys.argv = old_argv


def collect_probe() -> dict[str, object]:
    """Return a lightweight cross-platform toolchain and local-service snapshot."""
    import platform
    import shutil
    import socket

    def _port_open(port: int) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.25):
                return True
        except OSError:
            return False

    qwen_8081 = _port_open(8081)
    qwen_8080 = _port_open(8080)
    return {
        "platform": platform.system(),
        "arch": platform.machine(),
        "python": sys.version.split()[0],
        "tools": {name: bool(shutil.which(name)) for name in ("ffmpeg", "node", "cargo", "git")},
        "services": {
            "qwen4_8081": qwen_8081,
            "qwen4_8080": qwen_8080,
            "qwen4_online": qwen_8081 or qwen_8080,
            "comfyui_8188": _port_open(8188),
        },
    }


def collect_pulse(
    *,
    task_db: str = "data/tasks.db",
    memory_db: str = "data/memory.db",
) -> dict[str, object]:
    """Return a single read-only health & workload snapshot for CLI and dashboard."""
    import shutil
    from pathlib import Path

    probe = collect_probe()
    disk = shutil.disk_usage(".")
    disk_free_gb = round(disk.free / (1024**3), 1)
    disk_total_gb = round(disk.total / (1024**3), 1)

    tasks: dict[str, object] = {"available": False, "total": 0, "waiting_approval": 0, "counts": {}}
    if Path(task_db).is_file():
        try:
            from muse.task_queue import TaskQueue

            with TaskQueue(task_db) as queue:
                snap = queue.snapshot(limit=50)
            counts = snap.get("counts") or {}
            tasks = {
                "available": True,
                "total": sum(int(v) for v in counts.values()),
                "waiting_approval": int(counts.get("waiting_approval", 0)),
                "counts": counts,
            }
        except Exception as exc:
            tasks = {"available": False, "error": str(exc)}

    memory: dict[str, object] = {"available": False, "active_count": 0, "pending_count": 0}
    if Path(memory_db).is_file():
        try:
            from muse.memory import MemoryStore

            with MemoryStore(memory_db) as store:
                active = store.list_memories(limit=200)
                pending = store.list_pending(limit=200)
            memory = {
                "available": True,
                "active_count": len(active),
                "pending_count": len(pending),
            }
        except Exception as exc:
            memory = {"available": False, "error": str(exc)}

    tips: list[str] = []
    services = probe["services"]
    if not services["qwen4_online"]:  # type: ignore[index]
        tips.append("本地 Qwen4(:8081) 未监听，规划草拟将自动回退离线规则模式")
    elif not services["qwen4_8081"] and services["qwen4_8080"]:  # type: ignore[index]
        tips.append("检测到旧端口 :8080 在线但规范端口 :8081 未监听，建议对齐本地 LLM 配置")
    if not services["comfyui_8188"]:  # type: ignore[index]
        tips.append("ComfyUI(:8188) 离线，GPU 视频渲染将保持保守阻断")
    if disk_free_gb < 10.0:
        tips.append(f"当前磁盘可用空间偏低（{disk_free_gb} GB），建议清理旧渲染缓存")
    if int(tasks.get("waiting_approval", 0) or 0) > 0:
        tips.append(f"有 {tasks['waiting_approval']} 个任务等待人工审批")
    if int(memory.get("pending_count", 0) or 0) > 0:
        tips.append(f"有 {memory['pending_count']} 条待审记忆候选可归档")

    grade = "healthy" if not tips else ("attention" if disk_free_gb >= 5.0 else "warning")
    return {
        "grade": grade,
        "probe": probe,
        "disk": {"free_gb": disk_free_gb, "total_gb": disk_total_gb},
        "tasks": tasks,
        "memory": memory,
        "tips": tips,
    }


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        _print_help()
        return 0
    cmd = args[0].strip().lower()
    rest = args[1:]
    if cmd in ("-v", "--version", "version"):
        print(f"muse-cli {__version__} (Python {sys.version.split()[0]})")
        return 0
    if cmd == "commands":
        for name, (mod, cat, desc) in sorted(SUBCOMMANDS.items()):
            print(f"{name:<18} [{cat}] {desc} ({mod})")
        return 0
    if cmd == "probe":
        import json
        info = collect_probe()
        if "--json" in rest:
            print(json.dumps(info, ensure_ascii=False, indent=2))
            return 0
        print(f"Muse Probe — {info['platform']} {info['arch']} | Python {info['python']}")
        print("工具链: " + " | ".join(f"{k}={'OK' if v else '缺失'}" for k, v in info["tools"].items()))
        svcs = info["services"]
        qwen_label = "在线(:8081)" if svcs["qwen4_8081"] else ("在线(旧:8080)" if svcs["qwen4_8080"] else "离线(:8081)")
        print(f"本地服务: Qwen4={qwen_label} | ComfyUI(:8188)={'在线' if svcs['comfyui_8188'] else '离线'}")
        return 0
    if cmd == "pulse":
        import json
        snap = collect_pulse()
        if "--json" in rest:
            print(json.dumps(snap, ensure_ascii=False, indent=2))
            return 0
        p = snap["probe"]
        svcs = p["services"]
        qwen_label = "在线(:8081)" if svcs["qwen4_8081"] else ("在线(旧:8080)" if svcs["qwen4_8080"] else "离线")
        t = snap["tasks"]
        m = snap["memory"]
        print(f"Muse Pulse [{snap['grade']}] — {p['platform']} {p['arch']} | Py {p['python']} | 磁盘可用 {snap['disk']['free_gb']}/{snap['disk']['total_gb']} GB")
        print(f"服务: Qwen4={qwen_label} | ComfyUI(:8188)={'在线' if svcs['comfyui_8188'] else '离线'}")
        print(f"队列: {'总数 ' + str(t.get('total', 0)) + ' / 待审批 ' + str(t.get('waiting_approval', 0)) if t.get('available') else '未初始化/不可读'}")
        print(f"记忆: {'活跃 ' + str(m.get('active_count', 0)) + ' / 待审 ' + str(m.get('pending_count', 0)) if m.get('available') else '未初始化/不可读'}")
        if snap["tips"]:
            print("建议:")
            for tip in snap["tips"]:
                print(f"  - {tip}")
        else:
            print("建议: 当前系统状态良好，可随时启动工作流。")
        return 0
    if cmd == "plan-preview":
        return _invoke_module("muse.dag_scheduler", rest)
    if cmd == "plan-draft":
        if not rest:
            print("用法: muse plan-draft <目标描述> [--use-llm] [--prune] [--mermaid] [--gpu-state free] [--json]", file=sys.stderr)
            return 2
        forwarded = rest if rest[0].startswith("-") else ["--goal", rest[0], *rest[1:]]
        return _invoke_module("muse.dag_scheduler", forwarded)
    if cmd == "run":
        if not rest:
            print("用法: muse run <模块名，例如 one_click_video 或 muse.one_click_video> [参数...]", file=sys.stderr)
            return 2
        target = rest[0]
        mod_name = target if target.startswith("muse.") else f"muse.{target}"
        return _invoke_module(mod_name, rest[1:])
    if cmd == "business":
        _wf_verbs = {"list", "inspect", "run", "status", "review", "export", "receipt", "revenue", "autonomous", "optimize", "trace", "feedback", "-h", "--help"}
        first_token = rest[0].strip().lower() if rest else "--help"
        if first_token in _wf_verbs or first_token == "--workspace":
            return _invoke_module("muse.commercial_workflows", rest)
        return _invoke_module("muse.business_opportunities", rest)
    if cmd in SUBCOMMANDS:
        mod_name = SUBCOMMANDS[cmd][0]
        return _invoke_module(mod_name, rest)
    print(f"未知子命令: {cmd!r}。运行 `muse --help` 查看全部可用命令。", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
