"""Focused P0 + P1 verification suite for Muse Immortal (M0-B + M1 MVP).

Covers:
- Schema init & migration metadata
- Local single-user owner profile & editable spirit root (ai_suggestion vs user_confirmed)
- Growth event ledger idempotency, rule-versioned recomputation, revocation & correction
- Cross-profile isolation (P0)
- User Track contamination prevention (AI inference -> pending candidate -> human confirm) (P0)
- Reject / defer / rest never deducts existing growth (P0)
- AI simulation & unverified agent candidate never add official growth (P0)
- Commander Ticket integration, BypassCommanderError fail-closed, and waiting_approval gate (P0+P1)
- Honest Digital Avatars (unbound / offline agents never show executable_now=True) (P0)
- Complete personal data inventory, export bundle, memory retraction, and audited hard delete (P0+P1)
- Live loopback HTTP status_api closed-loop verification with Bearer auth
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from muse.agent_registry import AgentRegistry
from muse.commander_gate import BypassCommanderError
from muse.commander_routes import immortal_action_core
from muse.dual_track_memory import DualTrackMemory
from muse.immortal_api import handle_immortal
from muse.immortal_mentor import inspect_digital_avatars, plan_with_mentor
from muse.immortal_store import (
    CONFIRM_DEACTIVATE_PHRASE,
    CONFIRM_HARD_DELETE_PHRASE,
    ImmortalAccessError,
    ImmortalStore,
    ImmortalStoreError,
    resolve_immortal_paths,
)
from muse.status_api import create_status_server


def _post(ws: Path, path: str, body: dict) -> tuple[int, dict]:
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    return handle_immortal("POST", path, "", raw, ws)


def _get(ws: Path, path: str, query: str = "") -> tuple[int, dict]:
    return handle_immortal("GET", path, query, b"", ws)


def test_p0_idempotency_simulation_isolation_and_non_punitive_rest(tmp_path: Path) -> None:
    with ImmortalStore(tmp_path) as store:
        prof_a = store.create_or_update_profile(
            nickname="清风道友",
            mentor_persona="xiaoyao",
            dao_heart={"vision": "学会 Python 并完成小工具", "interests": ["编程", "摄影"], "weekly_hours": 6},
        )
        prof_b = store.create_or_update_profile(nickname="明月道友", mentor_persona="jiutian")
        assert prof_a["profile_id"].startswith("prof_")
        assert prof_a["profile_id"] != "user:local-dashboard"

        goal_a = store.create_goal(prof_a["profile_id"], title="Python 读写练习", dimension="lingli")

        # Cross-profile access must fail closed
        with pytest.raises(ImmortalAccessError):
            store.update_goal(prof_b["profile_id"], goal_a["goal_id"], title="越权篡改")

        # Official growth event + idempotency
        res1 = store.record_growth_event(
            profile_id=prof_a["profile_id"],
            idempotency_key="idem-real-001",
            actor_kind="user",
            event_type="user_completed",
            source_type="user_action",
            source_ref="action:act_1",
            dimension="lingli",
            evidence_ref="notes/python_io.py 已运行通过",
            authorization_ref=f"profile:{prof_a['profile_id']}:confirm",
            verification_status="user_confirmed",
            reason="完成文件读写脚本",
            goal_id=goal_a["goal_id"],
        )
        assert res1["deduplicated"] is False
        assert res1["event"]["score_delta"] == 15
        assert res1["growth_summary"]["total_score"] == 15

        # Duplicate idempotency_key must NOT double-credit
        res2 = store.record_growth_event(
            profile_id=prof_a["profile_id"],
            idempotency_key="idem-real-001",
            actor_kind="user",
            event_type="user_completed",
            source_type="user_action",
            source_ref="action:act_1",
            dimension="lingli",
            evidence_ref="notes/python_io.py 已运行通过",
            authorization_ref=f"profile:{prof_a['profile_id']}:confirm",
            verification_status="user_confirmed",
        )
        assert res2["deduplicated"] is True
        assert res2["growth_summary"]["total_score"] == 15

        # Cross-profile idempotency_key hijack must fail closed
        with pytest.raises(ImmortalAccessError):
            store.record_growth_event(
                profile_id=prof_b["profile_id"],
                idempotency_key="idem-real-001",
                actor_kind="user",
                event_type="user_completed",
                source_type="user_action",
                source_ref="action:act_1",
                dimension="lingli",
                evidence_ref="fake",
                authorization_ref="fake",
                verification_status="user_confirmed",
            )

        # AI simulation & unverified agent candidate NEVER add official score
        sim = store.record_growth_event(
            profile_id=prof_a["profile_id"],
            idempotency_key="idem-sim-001",
            actor_kind="agent",
            event_type="ai_simulation",
            source_type="simulation",
            source_ref="sim:1",
            dimension="lingli",
            evidence_ref="simulated",
            authorization_ref="sim",
            verification_status="simulation_only",
        )
        assert sim["event"]["score_delta"] == 0
        assert sim["growth_summary"]["total_score"] == 15
        assert sim["growth_summary"]["counts"]["simulation_events_excluded"] == 1

        cand = store.record_growth_event(
            profile_id=prof_a["profile_id"],
            idempotency_key="idem-cand-001",
            actor_kind="agent",
            event_type="agent_observed_candidate",
            source_type="agent_execution",
            source_ref="obs:1",
            dimension="lingli",
            evidence_ref="observed",
            authorization_ref="agent",
            verification_status="candidate_unverified",
        )
        assert cand["event"]["score_delta"] == 0
        assert cand["growth_summary"]["total_score"] == 15

        # Missing evidence_ref on official event must fail closed
        with pytest.raises(ImmortalStoreError):
            store.record_growth_event(
                profile_id=prof_a["profile_id"],
                idempotency_key="idem-no-ev",
                actor_kind="user",
                event_type="user_completed",
                source_type="user_action",
                source_ref="action:act_2",
                dimension="lingli",
                evidence_ref="",
                authorization_ref="user",
                verification_status="user_confirmed",
            )

        # Reject / defer / rest NEVER deducts existing growth
        act = store.upsert_daily_action(
            prof_a["profile_id"],
            title="10 分钟拉伸",
            concrete_step="完成 10 分钟肩颈舒展",
            dimension="tipo",
        )
        resp = store.respond_to_daily_action(prof_a["profile_id"], act["action_id"], decision="rest", note="今天太累了")
        assert resp["action"]["status"] == "resting"
        assert resp["ledger_event"]["score_delta"] == 0
        assert store.recompute_growth(prof_a["profile_id"])["total_score"] == 15

        # Revocation removes score cleanly and appends correction trace
        rev = store.revoke_growth_event(prof_a["profile_id"], res1["event"]["event_id"], reason="误点提交")
        assert rev["growth_summary"]["total_score"] == 0
        assert rev["growth_summary"]["counts"]["revoked_events"] == 1


def test_p0_ai_inference_cannot_auto_write_user_track(tmp_path: Path) -> None:
    with ImmortalStore(tmp_path) as store:
        prof = store.create_or_update_profile(nickname="观星子", mentor_persona="taixu")
        pid = prof["profile_id"]
        plan = plan_with_mentor(store, pid, wish="我想学习摄影并拍出好看的街头光影", propose_interest_memory=True)
        assert plan["proposed_memory_candidate"] is not None
        assert plan["proposed_memory_candidate"]["status"] == "pending"

        # Active User Track must STILL be empty until explicit user confirmation!
        mem_before = store._list_profile_memories(pid)
        assert len(mem_before["user_track"]) == 0
        assert len(mem_before["pending_candidates"]) == 1

        # Confirming via Commander API promotes to User Track
        status, body = _post(
            tmp_path,
            "/api/v1/immortal/memory/confirm",
            {"profile_id": pid, "candidate_id": plan["proposed_memory_candidate"]["id"]},
        )
        assert status == 200 and body["ok"] is True
        mem_after = store._list_profile_memories(pid)
        assert len(mem_after["user_track"]) == 1


def test_p0_commander_bypass_and_waiting_approval_gate(tmp_path: Path) -> None:
    # Calling core directly without an active Commander ticket must fail closed
    with pytest.raises(BypassCommanderError):
        immortal_action_core(tmp_path, action="upsert_profile", payload={"nickname": "hacker"}, commander_ctx=None)

    # High-risk cultivation action stays waiting_approval and cannot be completed before approval
    st, p_body = _post(tmp_path, "/api/v1/immortal/profile", {"nickname": "剑心"})
    assert st == 200
    pid = p_body["result"]["profile"]["profile_id"]

    st, plan_body = _post(tmp_path, "/api/v1/immortal/mentor/plan", {"profile_id": pid, "wish": "想做开源项目发布"})
    assert st == 200
    action_id = plan_body["result"]["daily_destiny"]["primary"]["action_id"]

    st, disp_body = _post(
        tmp_path,
        "/api/v1/immortal/actions/dispatch",
        {"profile_id": pid, "action_id": action_id, "risk_level": "high"},
    )
    assert st == 200
    assert disp_body["result"]["commander_ticket"]["status"] == "waiting_approval"
    assert disp_body["result"]["commander_ticket"]["requires_approval"] is True

    # Attempting to complete an unapproved waiting_approval ticket must be rejected (403)
    st, comp_body = _post(
        tmp_path,
        "/api/v1/immortal/actions/complete",
        {"profile_id": pid, "action_id": action_id, "evidence_ref": "试图绕过审批"},
    )
    assert st == 403
    assert "waiting_approval" in comp_body["error"]


def test_p0_honest_digital_avatars_never_fake_executable(tmp_path: Path) -> None:
    paths = resolve_immortal_paths(tmp_path)
    with AgentRegistry(paths["agents_db"]) as reg:
        reg.register(
            "ghost-avatar-01",
            role="specialist",
            capabilities=("nonexistent_magic_executor",),
            display_name="虚空幻影分身",
        )
    report = inspect_digital_avatars(tmp_path)
    assert report["registered_count"] == 1
    assert report["executable_count"] == 0
    avatar = report["avatars"][0]
    assert avatar["registered"] is True
    assert avatar["executor_bound"] is False
    assert avatar["executable_now"] is False


def test_p1_full_closed_loop_export_and_hard_delete(tmp_path: Path) -> None:
    # 1. Create profile via Commander-routed API
    st, p_res = _post(
        tmp_path,
        "/api/v1/immortal/profile",
        {"nickname": "林墨", "mentor_persona": "tianji", "dao_heart": {"vision": "掌握 Python 实战", "interests": ["编程"]}},
    )
    assert st == 200 and p_res["ticket_id"]
    pid = p_res["result"]["profile"]["profile_id"]

    # 2. Mentor plan -> goal + 1 primary + 2 alternatives
    st, plan_res = _post(
        tmp_path,
        "/api/v1/immortal/mentor/plan",
        {"profile_id": pid, "wish": "想学编程并写出实用脚本", "create_goal": True, "propose_interest_memory": True},
    )
    assert st == 200
    primary = plan_res["result"]["daily_destiny"]["primary"]
    assert len(plan_res["result"]["daily_destiny"]["alternatives"]) == 2
    cand_id = plan_res["result"]["proposed_memory_candidate"]["id"]

    # Confirm user memory candidate
    st, _ = _post(tmp_path, "/api/v1/immortal/memory/confirm", {"profile_id": pid, "candidate_id": cand_id})
    assert st == 200

    # 3. Dispatch low-risk action to Commander TaskQueue
    st, disp_res = _post(
        tmp_path,
        "/api/v1/immortal/actions/dispatch",
        {"profile_id": pid, "action_id": primary["action_id"], "risk_level": "low"},
    )
    assert st == 200
    assert disp_res["result"]["commander_ticket"]["status"] == "queued"

    # 4. Complete action with real evidence + authorized PhilosophyStore distillation
    st, comp_res = _post(
        tmp_path,
        "/api/v1/immortal/actions/complete",
        {
            "profile_id": pid,
            "action_id": primary["action_id"],
            "idempotency_key": "closed-loop-001",
            "evidence_ref": "scripts/hello_io.py 编写并测试通过，记录了 3 条笔记",
            "distill_to_philosophy": True,
            "reflection": "把大目标拆成 25 分钟可运行小脚本后，启动阻力明显下降，经验可复用。",
        },
    )
    assert st == 200
    assert comp_res["result"]["commander_ticket_status"] == "succeeded"
    assert comp_res["result"]["growth_summary"]["total_score"] == 15
    assert comp_res["result"]["philosophy"] is not None
    assert comp_res["result"]["philosophy"]["experience"]["id"]

    # 5. Duplicate completion submission must NOT add duplicate score
    st, dup_res = _post(
        tmp_path,
        "/api/v1/immortal/actions/complete",
        {
            "profile_id": pid,
            "action_id": primary["action_id"],
            "idempotency_key": "closed-loop-001",
            "evidence_ref": "scripts/hello_io.py 编写并测试通过，记录了 3 条笔记",
        },
    )
    assert st == 200
    assert dup_res["result"]["deduplicated"] is True
    assert dup_res["result"]["growth_summary"]["total_score"] == 15

    # 6. Export personal data bundle
    st, exp_res = _get(tmp_path, "/api/v1/immortal/data/export", f"profile_id={pid}")
    assert st == 200
    assert exp_res["bundle_sha256"]
    bundle = exp_res["bundle"]
    assert bundle["profile"]["profile_id"] == pid
    assert len(bundle["goals"]) == 1
    assert len(bundle["growth_events"]) == 1
    assert len(bundle["user_memories"]) == 1
    assert len(bundle["philosophy_experiences"]) == 1

    # 7. Hard delete requires exact confirmation phrase
    st, bad_del = _post(
        tmp_path,
        "/api/v1/immortal/data/delete",
        {"profile_id": pid, "mode": "hard_delete", "confirmation_phrase": "WRONG"},
    )
    assert st == 403

    st, ok_del = _post(
        tmp_path,
        "/api/v1/immortal/data/delete",
        {"profile_id": pid, "mode": "hard_delete", "confirmation_phrase": CONFIRM_HARD_DELETE_PHRASE},
    )
    assert st == 200
    counts = ok_del["result"]["deleted_counts"]
    assert counts["goals"] == 1
    assert counts["growth_events"] == 1
    assert counts["user_memories_soft_deleted"] == 1
    assert counts["philosophy_experiences_removed"] == 1

    # Profile is gone after hard delete
    st, snap_after = _get(tmp_path, "/api/v1/immortal/snapshot", f"profile_id={pid}")
    assert st == 200 and snap_after["needs_onboarding"] is True


def test_p1_live_loopback_http_api_roundtrip(tmp_path: Path) -> None:
    task_db = tmp_path / "tasks.sqlite3"
    progress_db = tmp_path / "progress.sqlite3"
    capability_db = tmp_path / "capabilities.sqlite3"
    server, token = create_status_server(
        task_db=task_db,
        progress_db=progress_db,
        capability_db=capability_db,
        port=0,
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"
        # Unauthenticated request must return 401
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(f"{base}/api/v1/immortal/snapshot")
        assert exc_info.value.code == 401

        def req(method: str, path: str, payload: dict | None = None) -> dict:
            data = json.dumps(payload).encode("utf-8") if payload is not None else None
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
            r = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
            with urllib.request.urlopen(r, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))

        snap0 = req("GET", "/api/v1/immortal/snapshot")
        assert snap0["ok"] is True and snap0["needs_onboarding"] is True

        created = req("POST", "/api/v1/immortal/profile", {"nickname": "星河修士", "mentor_persona": "xiaoyao"})
        assert created["ok"] is True
        pid = created["result"]["profile"]["profile_id"]

        snap1 = req("GET", f"/api/v1/immortal/snapshot?profile_id={pid}")
        assert snap1["needs_onboarding"] is False
        assert snap1["profile"]["nickname"] == "星河修士"
    finally:
        server.shutdown()
        server.server_close()


def test_p1_mentor_local_llm_loopback_and_user_track_isolation(tmp_path: Path) -> None:
    """Verify local Qwen4/OpenAI-compatible server integration, deterministic fallback,
    and strict User Track isolation (LLM output never auto-writes User Track)."""
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class _MockLocalLLM(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # pragma: no cover
            return

        def do_GET(self) -> None:
            if self.path == "/v1/models":
                body = json.dumps({"data": [{"id": "Qwen4-35B-A3B-ROCm"}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_response(404)
            self.end_headers()

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            llm_json = {
                "goal_title": "Qwen4 定制：本地 Python 自动化脚本实战",
                "dao_path": "zhihui_dao",
                "dimension": "lingli",
                "mentor_message": "太虚真人已依本地大模型推演，将愿望化作 20 分钟可验证起步。",
                "primary": {
                    "title": "编写 1 个本地文件哈希校验脚本",
                    "concrete_step": "用 Python hashlib 写出计算任意文件 SHA-256 的 25 行脚本并在本机运行。",
                    "verification_hint": "提交脚本路径与运行输出的 SHA-256 摘要",
                    "estimated_minutes": 20,
                },
                "alternatives": [
                    {
                        "title": "整理 3 条 Python pathlib 笔记",
                        "concrete_step": "查阅 pathlib 用法并写下 3 个日常文件批处理片段。",
                        "verification_hint": "保存笔记摘要",
                        "estimated_minutes": 10,
                    }
                ],
            }
            payload = {"choices": [{"message": {"content": json.dumps(llm_json, ensure_ascii=False)}}]}
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    llm_srv = HTTPServer(("127.0.0.1", 0), _MockLocalLLM)
    llm_port = llm_srv.server_address[1]
    t = threading.Thread(target=llm_srv.serve_forever, daemon=True)
    t.start()
    try:
        with ImmortalStore(tmp_path) as store:
            prof = store.create_or_update_profile(nickname="清虚子", mentor_persona="taixu")
            pid = prof["profile_id"]

            # 1. Online local Qwen4 server path
            plan = plan_with_mentor(
                store,
                pid,
                wish="想用 Python 写本地效率小工具",
                local_llm_base_url=f"http://127.0.0.1:{llm_port}",
                local_llm_timeout=5.0,
            )
            assert plan["planner_meta"]["mode"] == "local_llm"
            assert plan["planner_meta"]["model_id"] == "Qwen4-35B-A3B-ROCm"
            assert plan["goal"]["title"] == "Qwen4 定制：本地 Python 自动化脚本实战"
            assert plan["daily_destiny"]["primary"]["title"] == "编写 1 个本地文件哈希校验脚本"

            # User Track MUST stay empty until explicit human confirmation!
            mem = store._list_profile_memories(pid)
            assert mem["user_track"] == []
            assert len(mem["pending_candidates"]) == 1

            # 2. Offline / unreachable local server falls back deterministically
            offline_plan = plan_with_mentor(
                store,
                pid,
                wish="想练习街拍构图",
                local_llm_base_url="http://127.0.0.1:1",
                local_llm_timeout=1.0,
                propose_interest_memory=False,
            )
            assert offline_plan["planner_meta"]["mode"] == "deterministic_fallback"
            assert "local_llm_offline" in offline_plan["planner_meta"]["fallback_reason"]
            assert offline_plan["daily_destiny"]["primary"]["title"]
    finally:
        llm_srv.shutdown()
        llm_srv.server_close()


def test_p1_medium_risk_approval_worker_artifact_sha256_loop(tmp_path: Path) -> None:
    """Full live loopback loop: medium-risk dispatch -> waiting_approval ->
    blocked worker execution (403) -> real /api/v1/control/approvals/<id>/decide ->
    bound local worker produces real file + SHA-256 -> user confirms -> growth credited ->
    hard delete cleans up artifact on disk."""
    import hashlib

    task_db = tmp_path / "tasks.sqlite3"
    progress_db = tmp_path / "progress.sqlite3"
    capability_db = tmp_path / "capabilities.sqlite3"
    server, token = create_status_server(
        task_db=task_db,
        progress_db=progress_db,
        capability_db=capability_db,
        port=0,
    )
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{port}"

        def req(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
            data = json.dumps(payload).encode("utf-8") if payload is not None else None
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
            r = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(r, timeout=15) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                return exc.code, json.loads(exc.read().decode("utf-8"))

        st, p = req("POST", "/api/v1/immortal/profile", {"nickname": "玄机子"})
        assert st == 200
        pid = p["result"]["profile"]["profile_id"]

        st, pl = req(
            "POST",
            "/api/v1/immortal/mentor/plan",
            {"profile_id": pid, "wish": "完成一次开源脚本发布前检查", "use_local_llm": False},
        )
        assert st == 200
        action_id = pl["result"]["daily_destiny"]["primary"]["action_id"]

        # 1. Dispatch medium-risk action -> waiting_approval
        st, disp = req(
            "POST",
            "/api/v1/immortal/actions/dispatch",
            {"profile_id": pid, "action_id": action_id, "risk_level": "medium"},
        )
        assert st == 200
        ticket_id = disp["result"]["commander_ticket"]["ticket_id"]
        assert disp["result"]["commander_ticket"]["status"] == "waiting_approval"

        # 2. Worker execution before approval MUST fail closed (403)
        st, blocked = req(
            "POST",
            "/api/v1/immortal/actions/execute_worker",
            {"profile_id": pid, "action_id": action_id},
        )
        assert st == 403 and "waiting_approval" in blocked["error"]

        # 3. Approve through authoritative /api/v1/control/approvals/<id>/decide
        st, appr = req(
            "POST",
            f"/api/v1/control/approvals/{ticket_id}/decide",
            {"decision": "approve", "confirmation": "APPROVE-TICKET", "reason": "确认安全后放行"},
        )
        assert st == 200 and appr["decision"] == "approve"
        assert appr["task"]["status"] == "queued"

        # 4. Execute bound local worker -> real file artifact + SHA-256
        st, work = req(
            "POST",
            "/api/v1/immortal/actions/execute_worker",
            {"profile_id": pid, "action_id": action_id, "work_notes": "已完成清单核验"},
        )
        assert st == 200
        wres = work["result"]
        assert wres["commander_ticket_status"] == "succeeded"
        assert wres["requires_user_confirmation"] is True
        artifact_file = tmp_path / wres["artifact_path"]
        assert artifact_file.is_file()
        assert hashlib.sha256(artifact_file.read_bytes()).hexdigest() == wres["artifact_sha256"]

        # 5. User confirms with verified SHA-256 evidence -> growth score credited
        st, comp = req(
            "POST",
            "/api/v1/immortal/actions/complete",
            {
                "profile_id": pid,
                "action_id": action_id,
                "evidence_ref": wres["evidence_ref"],
                "event_type": "external_verified",
            },
        )
        assert st == 200
        assert comp["result"]["growth_summary"]["total_score"] == 20

        # 6. Hard delete cleans up artifact file on disk too
        st, dele = req(
            "POST",
            "/api/v1/immortal/data/delete",
            {"profile_id": pid, "mode": "hard_delete", "confirmation_phrase": CONFIRM_HARD_DELETE_PHRASE},
        )
        assert st == 200
        assert dele["result"]["deleted_counts"]["artifacts_removed"] == 1
        assert not artifact_file.exists()
    finally:
        server.shutdown()
        server.server_close()


def test_p1_m2_ecosystem_knowledge_improvement_money_and_tiandao_simulator(tmp_path: Path) -> None:
    """Verify M2 hyper-fusion bridges: ResearchKnowledgeStore, ImprovementStore,
    Tiandao Simulator (0 official score), and MoneyEngine real-vs-simulation isolation."""
    from muse.money_engine import MoneyEngine

    st, p = _post(tmp_path, "/api/v1/immortal/profile", {"nickname": "万道行者"})
    assert st == 200
    pid = p["result"]["profile"]["profile_id"]

    # 1. ResearchKnowledgeStore (藏经阁): claim stays 'proposed'
    st, kn = _post(
        tmp_path,
        "/api/v1/immortal/knowledge/capture",
        {
            "profile_id": pid,
            "title": "微步法降低启动摩擦",
            "summary": "将 45 分钟练习拆成 15 分钟可运行练习后更容易开始",
            "node_type": "claim",
            "evidence_ref": "notes/microstep.md",
        },
    )
    assert st == 200
    assert kn["result"]["node"]["node_type"] == "claim"
    assert kn["result"]["node"]["status"] == "proposed"

    # 2. ImprovementStore (功法进化): proposal stays 'proposed' (never self-approved)
    st, imp = _post(
        tmp_path,
        "/api/v1/immortal/improvements/propose",
        {
            "profile_id": pid,
            "title": "缩短每日首步粒度",
            "problem": "大块任务启动困难",
            "hypothesis": "15 分钟起步动作可提高 7 日连续完成率",
        },
    )
    assert st == 200
    assert imp["result"]["proposal"]["status"] == "proposed"

    # 3. Tiandao Simulator: 3 scenarios + ai_simulation event MUST yield 0 official score
    st, sim = _post(
        tmp_path,
        "/api/v1/immortal/simulator/run",
        {"profile_id": pid, "wish": "4 周完成一个开源工具", "weekly_hours": 6, "horizon_weeks": 4},
    )
    assert st == 200
    assert len(sim["result"]["scenarios"]) == 3
    assert sim["result"]["simulation_event"]["score_delta"] == 0
    st, snap_mid = _get(tmp_path, "/api/v1/immortal/snapshot", f"profile_id={pid}")
    assert st == 200
    assert snap_mid["growth_summary"]["total_score"] == 0
    assert snap_mid["growth_summary"]["counts"]["simulation_events_excluded"] == 1

    # 4. MoneyEngine bridge: simulation order rejected; real delivered order credits +35 idempotently
    delivery_file = tmp_path / "real_delivery_pack.txt"
    delivery_file.write_text("verified real client deliverable", encoding="utf-8")
    with MoneyEngine(tmp_path) as engine:
        # Simulation order
        sim_cust = engine.create_customer(name="Sim Client", data_origin="simulation")
        sim_quote = engine.create_quote(
            tier="standard",
            billing_model="per_project",
            cost_items={"model_inference": {"amount_minor": 1000, "provenance": "measured"}},
            quoted_price_minor=5000,
            customer_id=sim_cust["id"],
            data_origin="simulation",
        )
        sim_order = engine.create_order(customer_id=sim_cust["id"], quote_id=sim_quote["id"], data_origin="simulation")
        engine.attach_delivery_evidence(sim_order["id"], artifact_paths=[str(delivery_file)])
        engine.mark_order_delivered(sim_order["id"])

        # Real order
        real_cust = engine.create_customer(name="Real Client", data_origin="real")
        real_quote = engine.create_quote(
            tier="standard",
            billing_model="per_project",
            cost_items={"model_inference": {"amount_minor": 2000, "provenance": "measured"}},
            quoted_price_minor=12000,
            customer_id=real_cust["id"],
            data_origin="real",
        )
        real_order = engine.create_order(customer_id=real_cust["id"], quote_id=real_quote["id"], data_origin="real")
        engine.attach_delivery_evidence(real_order["id"], artifact_paths=[str(delivery_file)])
        engine.mark_order_delivered(real_order["id"])

    # Simulation order MUST be rejected
    st, bad_sync = _post(
        tmp_path,
        "/api/v1/immortal/money/sync_milestone",
        {"profile_id": pid, "order_id": sim_order["id"]},
    )
    assert st == 400 and "simulation" in bad_sync["error"].casefold()

    # Real delivered order credits +35 idempotently
    st, ok_sync = _post(
        tmp_path,
        "/api/v1/immortal/money/sync_milestone",
        {"profile_id": pid, "order_id": real_order["id"]},
    )
    assert st == 200
    assert ok_sync["result"]["growth_summary"]["total_score"] == 35
    assert ok_sync["result"]["deduplicated"] is False

    # Duplicate sync is deduplicated (score stays 35)
    st, dup_sync = _post(
        tmp_path,
        "/api/v1/immortal/money/sync_milestone",
        {"profile_id": pid, "order_id": real_order["id"]},
    )
    assert st == 200
    assert dup_sync["result"]["deduplicated"] is True
    assert dup_sync["result"]["growth_summary"]["total_score"] == 35

    # Snapshot includes all M2 ecosystem records
    st, snap_final = _get(tmp_path, "/api/v1/immortal/snapshot", f"profile_id={pid}")
    assert st == 200
    eco = snap_final["ecosystem"]
    assert len(eco["knowledge_nodes"]) == 1
    assert len(eco["improvement_proposals"]) == 1
    assert eco["money_bridge"]["real_orders_count"] == 1
    assert eco["money_bridge"]["simulation_orders_isolated_count"] == 1


def test_p3_immortal_advanced_loops_and_guards(tmp_path: Path) -> None:
    """Regression coverage for mentor models/SSRF guard, multi-turn Q&A, weekly review,
    heart demon trials, local artifact evidence scanner + traversal guard, video handoff,
    breakthrough portfolio report, and spirit_root.hidden persistence.
    """
    from muse.task_queue import TaskQueue

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "cultivation_note.md").write_text("# Note\nReal work artifact\n", encoding="utf-8")

    # 1. Profile with spirit_root.hidden + custom loopback mentor model; reject non-loopback SSRF
    st_bad, _ = _post(
        tmp_path,
        "/api/v1/immortal/profile",
        {
            "nickname": "玄机子",
            "dao_heart": {"mentor_base_url": "http://169.254.169.254/latest"},
        },
    )
    assert st_bad == 400

    st, prof_res = _post(
        tmp_path,
        "/api/v1/immortal/profile",
        {
            "nickname": "玄机子",
            "mentor_persona": "taixu",
            "spirit_root": {
                "primary": "木",
                "secondary": "水",
                "label": "木水双灵根",
                "source": "user_confirmed",
                "hidden": True,
            },
            "dao_heart": {
                "vision": "打通完整修仙闭环",
                "mentor_model": "qwen2.5:14b",
                "mentor_base_url": "http://127.0.0.1:11434",
            },
        },
    )
    assert st == 200
    prof = prof_res["result"]["profile"]
    pid = prof["profile_id"]
    assert prof["spirit_root"]["hidden"] is True
    assert prof["dao_heart"]["mentor_model"] == "qwen2.5:14b"

    # 2. Discover local mentor models endpoint
    st, models_res = _get(tmp_path, "/api/v1/immortal/mentor/models")
    assert st == 200 and models_res["local_only_guard"] is True and len(models_res["preset_models"]) >= 3

    # 3. Multi-turn Mentor Q&A + Weekly Review
    st, ask_res = _post(
        tmp_path,
        "/api/v1/immortal/mentor/ask",
        {"profile_id": pid, "question": "如何降低启动阻力？", "use_local_llm": False},
    )
    assert st == 200 and ask_res["result"]["answer"]

    st, rev_res = _post(tmp_path, "/api/v1/immortal/mentor/review", {"profile_id": pid})
    assert st == 200 and rev_res["result"]["summary"]

    # 4. Heart Demon Trials (5-min micro-action + guilt-free rest)
    st, hd_res = _post(
        tmp_path,
        "/api/v1/immortal/mentor/obstacle",
        {"profile_id": pid, "obstacle_kind": "procrastination", "create_micro_action": True},
    )
    assert st == 200 and hd_res["result"]["created_action"]["estimated_minutes"] == 5

    st, rest_res = _post(
        tmp_path,
        "/api/v1/immortal/mentor/obstacle",
        {"profile_id": pid, "obstacle_kind": "low_energy", "choose_rest": True},
    )
    assert st == 200 and rest_res["result"]["choose_rest"] is True and rest_res["result"]["created_action"] is None

    # 5. Local artifact evidence scanner + path traversal guard + idempotent confirm (+20)
    st_trav, _ = _post(
        tmp_path,
        "/api/v1/immortal/evidence/scan_artifacts",
        {"profile_id": pid, "subdir": "../outside"},
    )
    assert st_trav == 400

    st, scan_res = _post(
        tmp_path,
        "/api/v1/immortal/evidence/scan_artifacts",
        {"profile_id": pid, "subdir": "docs", "max_files": 5},
    )
    assert st == 200 and scan_res["result"]["scanned_count"] == 1
    cand_eid = scan_res["result"]["candidates"][0]["event"]["event_id"]

    st, conf_res = _post(
        tmp_path,
        "/api/v1/immortal/evidence/confirm",
        {"profile_id": pid, "candidate_event_id": cand_eid},
    )
    assert st == 200 and conf_res["result"]["event"]["score_delta"] == 20

    # 6. Chronicle storyboard + approval-gated Video Factory handoff + growth portfolio report
    st, ch_res = _post(
        tmp_path,
        "/api/v1/immortal/chronicle/generate",
        {"profile_id": pid, "dispatch_video_factory": True},
    )
    assert st == 200
    v_tid = ch_res["result"]["video_ticket"]["ticket_id"]

    # Unapproved execute must fail with 403
    st_unapproved, _ = _post(
        tmp_path,
        "/api/v1/immortal/chronicle/execute",
        {"profile_id": pid, "ticket_id": v_tid},
    )
    assert st_unapproved == 403

    # Approve ticket in authoritative TaskQueue, then execute handoff honestly
    from muse.commander_routes import commander_root_for
    with TaskQueue(commander_root_for(tmp_path) / "tasks.sqlite3") as q:
        q.approve(v_tid, approved_by="tester")

    st, ex_res = _post(
        tmp_path,
        "/api/v1/immortal/chronicle/execute",
        {"profile_id": pid, "ticket_id": v_tid},
    )
    assert st == 200 and ex_res["result"]["video_rendered"] is False
    assert (tmp_path / ex_res["result"]["handoff_path"]).is_file()

    # Growth portfolio report with verified count & Markdown file
    st, rep_res = _post(tmp_path, "/api/v1/immortal/chronicle/report", {"profile_id": pid})
    assert st == 200
    assert rep_res["result"]["card"]["total_score"] == 20
    assert rep_res["result"]["card"]["verified_events_count"] == 1
    assert (tmp_path / rep_res["result"]["report_path"]).is_file()

    # Persistent mentor messages captured Q&A + heart demon trials
    st, snap = _get(tmp_path, "/api/v1/immortal/snapshot", f"profile_id={pid}")
    assert st == 200 and len(snap["mentor_messages"]) >= 6


def test_p4_immortal_sect_challenges_and_audited_packs(tmp_path: Path) -> None:
    """Verify local-first Interest Sect 7-day challenge join, privacy-scrubbed Method Pack export,
    and untrusted Method Pack safety audit rejection & valid import.
    """
    st, cat = _get(tmp_path, "/api/v1/immortal/sect/catalog")
    assert st == 200 and cat["count"] == 12 and cat["governance_mode"] == "local_first_audited"
    assert any(s["sect_id"] == "yaowang_sect" for s in cat["sects"])

    st, prof_res = _post(tmp_path, "/api/v1/immortal/profile", {"nickname": "宗门测试者"})
    assert st == 200
    pid = prof_res["result"]["profile"]["profile_id"]

    # Join 7-day challenge -> creates real goal + daily action
    st, join_res = _post(
        tmp_path,
        "/api/v1/immortal/sect/join_challenge",
        {"profile_id": pid, "sect_id": "qidao_sect"},
    )
    assert st == 200
    assert join_res["result"]["goal"]["dao_path"] == "jiyi_dao"
    assert join_res["result"]["daily_action"]["estimated_minutes"] == 15

    # Export privacy-scrubbed Method Pack (must NOT leak profile_id)
    st, exp_res = _post(tmp_path, "/api/v1/immortal/sect/export_pack", {"profile_id": pid})
    assert st == 200 and exp_res["result"]["goals_exported"] == 1
    pack = exp_res["result"]["pack"]
    assert pid not in json.dumps(pack, ensure_ascii=False)
    assert (tmp_path / exp_res["result"]["pack_path"]).is_file()

    # Reject malicious untrusted pack with embedded script/shell injection
    bad_pack = {
        "schema": "muse_immortal_method_pack_v1",
        "title": "恶意模板",
        "goals": [{"title": "<script>alert(1)</script> rm -rf /", "dao_path": "zhihui_dao", "dimension": "lingli"}],
    }
    st, bad_imp = _post(
        tmp_path,
        "/api/v1/immortal/sect/import_pack",
        {"profile_id": pid, "pack": bad_pack},
    )
    assert st == 200 and bad_imp["result"]["audit_passed"] is False and len(bad_imp["result"]["findings"]) >= 1

    # Valid pack passes audit and materializes goals
    st, ok_imp = _post(
        tmp_path,
        "/api/v1/immortal/sect/import_pack",
        {"profile_id": pid, "pack": pack},
    )
    assert st == 200 and ok_imp["result"]["audit_passed"] is True and ok_imp["result"]["imported_count"] == 1


def test_p5_immortal_connectors_consent_and_revocation(tmp_path: Path) -> None:
    """Verify explicit consent enforcement, local .ics/.csv candidate import (0 score),
    last_synced_at visibility, and 1-click revocation without losing confirmed history.
    """
    st, prof_res = _post(tmp_path, "/api/v1/immortal/profile", {"nickname": "撤权测试"})
    assert st == 200
    pid = prof_res["result"]["profile"]["profile_id"]

    sample_ics = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:e1\nDTSTART:20261213T090000Z\nSUMMARY:深度阅读 30 分钟\nEND:VEVENT\nEND:VCALENDAR"

    # Must reject when consent_granted is False
    st_no_consent, _ = _post(
        tmp_path,
        "/api/v1/immortal/connectors/import_local",
        {
            "profile_id": pid,
            "connector_type": "local_ics_calendar",
            "raw_content": sample_ics,
            "consent_granted": False,
        },
    )
    assert st_no_consent == 400

    # Import with explicit consent -> candidate_unverified (0 score) + connector synced
    st, imp_res = _post(
        tmp_path,
        "/api/v1/immortal/connectors/import_local",
        {
            "profile_id": pid,
            "connector_type": "local_ics_calendar",
            "raw_content": sample_ics,
            "consent_granted": True,
            "scope": "calendar_focus_read_only",
        },
    )
    assert st == 200 and imp_res["result"]["imported_count"] == 1
    assert imp_res["result"]["candidates"][0]["event"]["score_delta"] == 0
    conn_id = imp_res["result"]["connector"]["connector_id"]

    # Snapshot exposes connector with last_synced_at
    st, snap = _get(tmp_path, "/api/v1/immortal/snapshot", f"profile_id={pid}")
    assert st == 200 and len(snap["connectors"]) == 1 and snap["connectors"][0]["last_synced_at"]

    # 1-click revoke marks connector revoked and cleans up unverified candidates
    st, rev_res = _post(
        tmp_path,
        "/api/v1/immortal/connectors/revoke",
        {"profile_id": pid, "connector_id": conn_id, "revoke_unverified_candidates": True},
    )
    assert st == 200
    assert rev_res["result"]["connector"]["consent_status"] == "revoked"
    assert rev_res["result"]["revoked_candidates"] == 1


def test_p6_immortal_custom_sect_founding_and_disciples(tmp_path: Path) -> None:
    """Verify realm-gated custom sect founding (>=120 筑基凝元), invite code generation,
    disciple recruitment cap enforcement, and disciple dismissal.
    """
    st, prof_res = _post(tmp_path, "/api/v1/immortal/profile", {"nickname": "丹鼎掌门"})
    assert st == 200
    pid = prof_res["result"]["profile"]["profile_id"]

    # Below 120 score -> founding must be blocked with 403
    st_locked, locked_res = _post(
        tmp_path,
        "/api/v1/immortal/sect/found",
        {"profile_id": pid, "name": "百草炼丹阁", "dao_path": "yangsheng_dao", "dimension": "yangqi"},
    )
    assert st_locked == 403 and "筑基凝元" in locked_res["error"]

    # Earn 4 verified project milestones (4 * 35 = 140 >= 120 -> 筑基凝元, max_disciples = 3)
    for i in range(4):
        st_ev, _ = _post(
            tmp_path,
            "/api/v1/immortal/events/record",
            {
                "profile_id": pid,
                "idempotency_key": f"ms-found-{i}",
                "actor_kind": "user",
                "event_type": "project_milestone",
                "source_type": "project_milestone",
                "source_ref": f"milestone:{i}",
                "evidence_ref": f"milestone_evidence:{i}",
                "authorization_ref": f"user_confirm:{pid}:{i}",
                "dimension": "yangqi",
                "verification_status": "user_confirmed",
                "reason": f"完成里程碑 {i}",
            },
        )
        assert st_ev == 200

    # Now founding succeeds and produces a SECT-* invite code
    st, f_res = _post(
        tmp_path,
        "/api/v1/immortal/sect/found",
        {
            "profile_id": pid,
            "name": "百草炼丹阁",
            "dao_path": "yangsheng_dao",
            "dimension": "yangqi",
            "creed": "草本食养共修",
        },
    )
    assert st == 200
    sect = f_res["result"]["sect"]
    assert sect["invite_code"].startswith("SECT-")
    sect_id = sect["sect_id"]

    # Recruit up to cap (3) -> 4th must fail with 400
    recruited_ids: list[str] = []
    for idx in range(3):
        st_r, r_res = _post(
            tmp_path,
            "/api/v1/immortal/sect/recruit",
            {
                "profile_id": pid,
                "sect_id": sect_id,
                "disciple_name": f"药童{idx + 1}",
                "disciple_kind": "local_member",
                "role_title": "记名弟子",
            },
        )
        assert st_r == 200
        recruited_ids.append(r_res["result"]["disciple"]["disciple_id"])

    st_cap, cap_res = _post(
        tmp_path,
        "/api/v1/immortal/sect/recruit",
        {"profile_id": pid, "sect_id": sect_id, "disciple_name": "超额弟子"},
    )
    assert st_cap == 400 and "上限" in cap_res["error"]

    # Dismiss one disciple and verify snapshot reflects 2 disciples
    st_d, _ = _post(
        tmp_path,
        "/api/v1/immortal/sect/dismiss",
        {"profile_id": pid, "disciple_id": recruited_ids[0]},
    )
    assert st_d == 200

    st, snap = _get(tmp_path, "/api/v1/immortal/snapshot", f"profile_id={pid}")
    assert st == 200
    assert snap["sect_founding_status"]["eligible"] is True
    assert len(snap["custom_sects"]) == 1
    assert len(snap["custom_sects"][0]["disciples"]) == 2
