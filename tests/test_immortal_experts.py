"""Unit and integration tests for Muse Immortal domain experts & Fascon-backed lore retrieval."""
from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from muse import immortal_experts as experts
from muse.immortal_api import handle_immortal
from muse.immortal_mentor import MENTOR_PERSONAS


def _post(ws: Path, path: str, body: dict) -> tuple[int, dict]:
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    return handle_immortal("POST", path, "", raw, ws)


def _get(ws: Path, path: str, query_string: str = "") -> tuple[int, dict]:
    return handle_immortal("GET", path, query_string, b"", ws)


def test_five_expert_personas_registered_and_distinguished() -> None:
    expected = {"guji", "shenhua", "pianfang", "shushu", "yiwen"}
    assert set(experts.EXPERT_PERSONAS.keys()) == expected
    for key in expected:
        assert experts.is_expert(key) is True
        assert key in MENTOR_PERSONAS
        card = experts.EXPERT_PERSONAS[key]
        for field in ("key", "name", "title", "style", "greeting", "domain", "method", "fallback_prefix", "fallback_suffix"):
            assert card.get(field), f"missing {field} on expert {key}"

    assert experts.is_expert("xiaoyao") is False
    assert experts.is_expert("taixu") is False
    assert len(experts.all_expert_cards()) == 5


def test_builtin_kb_retrieve_prefers_domain_and_attaches_credibility_tiers() -> None:
    hits = experts.retrieve("guji", "请考据《鲁班经》厌胜镇物的来历", limit=3)
    assert hits
    assert "鲁班经" in hits[0]["topic"]
    assert hits[0]["credibility"] in {"T1", "T2", "T3", "T4", "T5"}
    assert hits[0]["source"]

    remedy_hits = experts.retrieve("pianfang", "《串雅》里的走方铃医偏方与附子毒性", limit=4)
    assert remedy_hits
    topics = " ".join(h["topic"] for h in remedy_hits)
    assert "串雅" in topics or "有毒" in topics

    # Unrelated query should not return noise
    assert experts.retrieve("guji", "zzzz_unrelated_99999", limit=4) == []


def test_safety_and_honesty_invariants_in_prompts_and_offline_answers() -> None:
    pianfang_prompt = experts.build_prompt_addendum("pianfang")
    assert "严禁开具体剂量" in pianfang_prompt
    assert "就医" in pianfang_prompt

    shushu_prompt = experts.build_prompt_addendum("shushu")
    assert "象征" in shushu_prompt
    assert "绝不断生死" in shushu_prompt

    assert experts.build_prompt_addendum("xiaoyao") == ""

    empty_ans = experts.build_offline_answer("guji", "不存在的伪造古籍名", [])
    assert "不敢凭空杜撰出处" in empty_ans
    assert "典藏考据师" in empty_ans

    hits = experts.retrieve("shenhua", "山海经 西王母 原型", limit=2)
    rich_ans = experts.build_offline_answer("shenhua", "西王母原型是什么", hits)
    assert "山海说书人" in rich_ans
    assert "出处：" in rich_ans
    assert "T2" in rich_ans


def test_save_lore_note_and_fascon_bm25_corpus_retrieval_and_cache_invalidation(tmp_path: Path) -> None:
    # Isolate candidate dirs to tmp_path only so host repo files never interfere
    isolated_dir = tmp_path / "data" / "immortal_lore"
    with mock.patch.object(experts, "_candidate_lore_dirs", return_value=[isolated_dir]):
        assert experts.retrieve_user_corpus(tmp_path, "青囊秘录", limit=3) == []

        saved_fp = experts.save_lore_note(
            tmp_path,
            domain="classics",
            title="青囊残卷笔记",
            text="清代江南抄本《青囊残卷》记载了古代星象与节气农事对照法，属于地方藏书楼私抄孤本。",
            source="姑苏旧书肆抄本影印",
            tier="T3",
        )
        p = Path(saved_fp)
        assert p.is_file()
        assert "# 可信度: T3" in p.read_text(encoding="utf-8")

        stats = experts.get_lore_index_stats(tmp_path)
        assert stats["file_count"] == 1
        assert stats["chunk_count"] == 1
        assert stats["backend"] in {"fascon_csr", "fascon_utf8", "python_bm25", "bigram_fallback"}

        hits = experts.retrieve_user_corpus(tmp_path, "青囊残卷 星象 节气", limit=3)
        assert len(hits) == 1
        assert hits[0]["credibility"] == "T3"
        assert hits[0]["source"] == "姑苏旧书肆抄本影印"

        # Unrelated query must not leak the single note due to common single-char collisions
        assert experts.retrieve_user_corpus(tmp_path, "完全无关的火星探测器发射轨道", limit=3) == []

        # Adding a second note invalidates the directory-signature cache automatically
        experts.save_lore_note(
            tmp_path,
            domain="legends",
            title="茶馆春典",
            text="民国老茶馆行帮春典里把识破机关叫做亮底，多见于津门市井口述史。",
            source="津门民俗口述录",
            tier="INVALID_TIER",  # should safely default to T4
        )
        hits2 = experts.retrieve_user_corpus(tmp_path, "茶馆 春典 津门", limit=3)
        assert len(hits2) == 1
        assert hits2[0]["credibility"] == "T4"
        assert hits2[0]["source"] == "津门民俗口述录"

        # Validation: too-short note is rejected
        with pytest.raises(ValueError):
            experts.save_lore_note(tmp_path, domain="misc", title="short", text="太短了")


def test_user_corpus_retrieval_pure_python_fallback_when_fascon_unavailable(tmp_path: Path) -> None:
    isolated_dir = tmp_path / "data" / "immortal_lore"
    with (
        mock.patch.object(experts, "_candidate_lore_dirs", return_value=[isolated_dir]),
        mock.patch.object(experts, "_load_fascon_bm25_cls", return_value=None),
    ):
        experts.save_lore_note(
            tmp_path,
            domain="folk_remedy",
            title="本草拾遗摘录",
            text="赵学敏在《本草纲目拾遗》里收录了不少江南草泽冷门植物与民间外敷考据。",
            source="《本草纲目拾遗》笔记",
            tier="T2",
        )
        stats = experts.get_lore_index_stats(tmp_path)
        assert stats["backend"] == "bigram_fallback"
        hits = experts.retrieve_user_corpus(tmp_path, "赵学敏 本草纲目拾遗", limit=2)
        assert len(hits) == 1
        assert hits[0]["credibility"] == "T2"


def test_immortal_api_save_lore_note_and_expert_ask_under_commander(tmp_path: Path) -> None:
    status, created = _post(
        tmp_path,
        "/api/v1/immortal/profile",
        {
            "nickname": "考据道友",
            "mentor_persona": "guji",
            "dao_heart": {"vision": "整理冷门古籍与民俗史料", "interests": ["古籍", "神话"]},
        },
    )
    assert status == 200
    pid = created["result"]["profile"]["profile_id"]

    # Save a lore note through Commander-governed HTTP endpoint
    st_lore, res_lore = _post(
        tmp_path,
        "/api/v1/immortal/mentor/lore",
        {
            "profile_id": pid,
            "domain": "classics",
            "title": "道藏辑佚摘记",
            "text": "《云笈七签》保留了大量唐以前道教存思与洞天福地古籍佚文，可供版本互校。",
            "source": "个人读书笔记",
            "tier": "T2",
        },
    )
    assert st_lore == 200
    assert res_lore["ok"] is True
    assert res_lore["ticket_id"]

    # Ask an expert mentor offline (no live LLM) and verify structured answer & safety
    with mock.patch(
        "muse.immortal_mentor.discover_local_mentor_models",
        return_value={"endpoints": [], "default_model": ""},
    ):
        st_ask, res_ask = _post(
            tmp_path,
            "/api/v1/immortal/mentor/ask",
            {
                "profile_id": pid,
                "persona": "guji",
                "question": "《云笈七签》为什么被称为小道藏？",
            },
        )
    assert st_ask == 200
    assert res_ask["ok"] is True
    answer = res_ask["result"]["answer"]
    assert "典藏考据师" in answer
    assert "云笈七签" in answer
    assert "T1" in answer or "T2" in answer

    # Verify GET /api/v1/immortal/mentor/lore lists saved notes and searches via Fascon BM25
    from urllib.parse import urlencode

    st_list, res_list = _get(tmp_path, "/api/v1/immortal/mentor/lore")
    assert st_list == 200
    assert res_list["ok"] is True
    assert res_list["stats"]["file_count"] >= 1
    assert any("道藏辑佚摘记" in n["title"] for n in res_list["notes"])

    qs = urlencode({"q": "云笈七签 洞天福地", "persona": "guji"})
    st_search, res_search = _get(tmp_path, "/api/v1/immortal/mentor/lore", qs)
    assert st_search == 200
    assert res_search["ok"] is True
    assert any("云笈七签" in h["content"] for h in res_search["user_hits"])
    assert len(res_search["builtin_hits"]) >= 1

    # Verify /api/v1/immortal/snapshot exposes live lore_stats
    st_snap, res_snap = _get(tmp_path, "/api/v1/immortal/snapshot", urlencode({"profile_id": pid}))
    assert st_snap == 200
    assert res_snap["lore_stats"]["file_count"] >= 1
    assert res_snap["lore_stats"]["backend"] in {"fascon_csr", "fascon_utf8", "python_bm25", "bigram_fallback"}


def test_lore_pack_export_import_dedup_and_checksum_tamper_rejection(tmp_path: Path) -> None:
    ws_src = tmp_path / "ws_src"
    ws_dst = tmp_path / "ws_dst"
    src_dir = ws_src / "data" / "immortal_lore"
    dst_dir = ws_dst / "data" / "immortal_lore"

    with mock.patch.object(experts, "_candidate_lore_dirs", return_value=[src_dir]):
        experts.save_lore_note(
            ws_src,
            domain="classics",
            title="洞天福地考",
            text="杜光庭《洞天福地岳渎名山记》系统整理了十大洞天、三十六小洞天与七十二福地。",
            source="《道藏》洞玄部",
            tier="T1",
        )
        pack = experts.export_lore_pack(ws_src, pack_title="道藏名山包", author="清风道友")
        assert pack["schema_version"] == experts.LORE_PACK_SCHEMA_VERSION
        assert pack["entry_count"] == 1
        assert len(pack["sha3_256"]) == 64
        assert pack["digest_backend"] == "fascon_sha3_256"
        assert pack["pqc_provenance"] is not None
        assert pack["pqc_provenance"]["manifest"]["algorithm"] == "ML-DSA-65+SHA3-256"

    # Tampered pack must fail closed on Fascon SHA3-256 verification
    tampered = json.loads(json.dumps(pack))
    tampered["entries"][0]["text"] += "（被篡改内容）"
    # Forged ML-DSA-65 signature (with valid digest) must also fail closed
    forged_sig = json.loads(json.dumps(pack))
    orig_sig = forged_sig["pqc_provenance"]["manifest"]["signature_b64"]
    forged_sig["pqc_provenance"]["manifest"]["signature_b64"] = ("A" if orig_sig[0] != "A" else "B") + orig_sig[1:]

    with mock.patch.object(experts, "_candidate_lore_dirs", return_value=[dst_dir]):
        with pytest.raises(ValueError, match="checksum mismatch"):
            experts.import_lore_pack(ws_dst, tampered)
        with pytest.raises(ValueError, match="ML-DSA-65"):
            experts.import_lore_pack(ws_dst, forged_sig)

        # Valid import succeeds with Fascon ML-DSA-65+SHA3-256 verified, second identical import deduplicates
        res1 = experts.import_lore_pack(ws_dst, pack)
        assert res1["imported_count"] == 1
        assert res1["skipped_duplicates"] == 0
        assert res1["pqc_verified"] is True
        assert res1["crypto_backend"] == "fascon_mldsa65+sha3_256"
        res2 = experts.import_lore_pack(ws_dst, pack)
        assert res2["imported_count"] == 0
        assert res2["skipped_duplicates"] == 1


def test_immortal_api_lore_pack_export_and_import_under_commander(tmp_path: Path) -> None:
    ws_a = tmp_path / "ws_a"
    ws_b = tmp_path / "ws_b"
    st1, _ = _post(
        ws_a,
        "/api/v1/immortal/mentor/lore",
        {
            "domain": "anecdotes",
            "title": "酉阳杂俎笔记",
            "text": "段成式《酉阳杂俎》记载了大量唐代长安坊间异闻、动植物考与西域传说。",
            "source": "唐代笔记整理",
            "tier": "T2",
        },
    )
    assert st1 == 200

    st_exp, res_exp = _post(
        ws_a,
        "/api/v1/immortal/mentor/lore/export",
        {"pack_title": "唐代异闻包", "author": "青云"},
    )
    assert st_exp == 200
    assert res_exp["ok"] is True
    assert res_exp["ticket_id"]
    pack = res_exp["result"]["pack"]
    assert pack["entry_count"] >= 1

    st_imp, res_imp = _post(
        ws_b,
        "/api/v1/immortal/mentor/lore/import",
        {"pack_json": json.dumps(pack, ensure_ascii=False)},
    )
    assert st_imp == 200
    assert res_imp["ok"] is True
    assert res_imp["ticket_id"]
    assert res_imp["result"]["imported_count"] >= 1


def test_fascon_rrf_hybrid_rerank_and_sect_method_pack_pqc(tmp_path: Path) -> None:
    # 1. Verify Fascon native RRF hybrid reranker fuses user CSR BM25 + built-in KB
    isolated_dir = tmp_path / "data" / "immortal_lore"
    with mock.patch.object(experts, "_candidate_lore_dirs", return_value=[isolated_dir]):
        experts.save_lore_note(
            tmp_path,
            domain="classics",
            title="山海经西王母考",
            text="《山海经·西山经》载西王母其状如人，豹尾虎齿而善啸，司天之厉及五残。",
            source="先秦古籍笔记",
            tier="T1",
        )
        res = experts.search_lore(tmp_path, "山海经 西王母", persona="shenhua", limit=5)
        assert res["rerank_backend"] == "fascon_rrf"
        assert len(res["hybrid_hits"]) >= 2
        assert any(h.get("origin") == "user_lore" for h in res["hybrid_hits"])
        assert any(h.get("origin") == "builtin_kb" for h in res["hybrid_hits"])

    # 2. Verify Sect Method Pack export/import uses Fascon SHA3-256 + ML-DSA-65 fail-closed
    from muse.immortal_sect import audit_and_import_method_pack, export_method_pack
    from muse.immortal_store import ImmortalStore

    sect_ws = tmp_path / "sect_ws"
    st_p, created_p = _post(
        sect_ws,
        "/api/v1/immortal/profile",
        {"nickname": "宗门道友", "mentor_persona": "guji", "selected_paths": ["zhihui_dao"]},
    )
    assert st_p == 200
    pid = created_p["result"]["profile"]["profile_id"]
    store = ImmortalStore(sect_ws)
    store.create_goal(
        pid,
        title="七日古籍精读",
        description="每日精读一卷《云笈七签》并记录版本异同",
        dao_path="zhihui_dao",
        dimension="lingli",
        target_days=7,
    )
    exported = export_method_pack(store, pid, pack_title="古籍精读功法包")
    assert exported["digest_backend"] == "fascon_sha3_256"
    assert exported["pqc_signed"] is True
    pack = exported["pack"]
    assert pack["pqc_provenance"]["manifest"]["algorithm"] == "ML-DSA-65+SHA3-256"

    # Valid dry-run import passes with ML-DSA-65 verified
    ok_audit = audit_and_import_method_pack(store, pid, pack=pack, dry_run=True)
    assert ok_audit["audit_passed"] is True
    assert ok_audit["pqc_verified"] is True
    assert ok_audit["crypto_backend"] == "fascon_mldsa65+sha3_256"

    # Tampered goal fails closed
    tampered = json.loads(json.dumps(pack))
    tampered["goals"][0]["title"] = "被篡改目标"
    bad_audit = audit_and_import_method_pack(store, pid, pack=tampered, dry_run=True)
    assert bad_audit["audit_passed"] is False
    assert any("SHA3-256" in f or "ML-DSA-65" in f for f in bad_audit["findings"])

    # Forged ML-DSA-65 signature fails closed
    forged = json.loads(json.dumps(pack))
    orig_sig = forged["pqc_provenance"]["manifest"]["signature_b64"]
    forged["pqc_provenance"]["manifest"]["signature_b64"] = ("A" if orig_sig[0] != "A" else "B") + orig_sig[1:]
    forged_audit = audit_and_import_method_pack(store, pid, pack=forged, dry_run=True)
    assert forged_audit["audit_passed"] is False
    assert any("ML-DSA-65" in f for f in forged_audit["findings"])


def test_lore_note_read_delete_hybrid_api_and_cache(tmp_path: Path) -> None:
    isolated_dir = tmp_path / "data" / "immortal_lore"
    with mock.patch.object(experts, "_candidate_lore_dirs", return_value=[isolated_dir]):
        # Save two notes in different domains
        p1 = Path(
            experts.save_lore_note(
                tmp_path,
                domain="classics",
                title="山海经西王母考",
                text="《山海经·西山经》原载西王母豹尾虎齿而善啸，后世演变为瑶池圣母。",
                source="先秦古籍笔记",
                tier="T1",
            )
        )
        p2 = Path(
            experts.save_lore_note(
                tmp_path,
                domain="remedies",
                title="铃医外治摘录",
                text="清代赵学敏《串雅内外编》记录走方郎中单味外敷偏方，强调不可轻试猛药。",
                source="《串雅内外编》",
                tier="T2",
            )
        )

        # GET /api/v1/immortal/mentor/lore exposes hybrid_hits, rerank_backend, and domain filter
        st_all, res_all = _get(
            tmp_path, "/api/v1/immortal/mentor/lore", "q=西王母&persona=shenhua"
        )
        assert st_all == 200
        assert res_all["ok"] is True
        assert res_all["rerank_backend"] == "fascon_rrf"
        assert len(res_all["hybrid_hits"]) >= 2
        assert len(res_all["notes"]) == 2

        st_dom, res_dom = _get(
            tmp_path, "/api/v1/immortal/mentor/lore", "domain=remedies"
        )
        assert st_dom == 200
        assert len(res_dom["notes"]) == 1
        assert res_dom["notes"][0]["domain"] == "remedies"

        # Cache hit on repeated list_lore_notes avoids re-reading disk
        with mock.patch.object(Path, "read_text", side_effect=AssertionError("should use cache")):
            cached_notes = experts.list_lore_notes(tmp_path, limit=20)
        assert len(cached_notes) == 2

        # GET /api/v1/immortal/mentor/lore/note reads full note body
        st_note, res_note = _get(
            tmp_path, "/api/v1/immortal/mentor/lore/note", f"domain=classics&filename={p1.name}"
        )
        assert st_note == 200
        assert res_note["ok"] is True
        assert "豹尾虎齿" in res_note["note"]["body"]
        assert res_note["note"]["credibility"] == "T1"

        # Path traversal rejected with HTTP 400
        st_bad, res_bad = _get(
            tmp_path, "/api/v1/immortal/mentor/lore/note", "domain=..&filename=secret.md"
        )
        assert st_bad == 400
        assert res_bad["ok"] is False

        st_bad2, _ = _get(
            tmp_path, "/api/v1/immortal/mentor/lore/note", "domain=classics&filename=../evil.md"
        )
        assert st_bad2 == 400

        # Commander-governed POST /api/v1/immortal/mentor/lore/delete deletes safely and invalidates cache
        st_del, res_del = _post(
            tmp_path,
            "/api/v1/immortal/mentor/lore/delete",
            {"domain": "remedies", "filename": p2.name},
        )
        assert st_del == 200
        assert res_del["ok"] is True
        assert res_del["ticket_id"]
        assert res_del["result"]["deleted"] is True
        assert not p2.exists()

        remaining = experts.list_lore_notes(tmp_path, limit=20)
        assert len(remaining) == 1
        assert remaining[0]["filename"] == p1.name


def test_snapshot_deduplicates_queries_and_preserves_inventory_counts(tmp_path: Path) -> None:
    from muse.immortal_store import ImmortalStore

    st_p, created = _post(
        tmp_path,
        "/api/v1/immortal/profile",
        {"nickname": "效率测试道友", "mentor_persona": "guji", "selected_paths": ["zhihui_dao"]},
    )
    assert st_p == 200
    pid = created["result"]["profile"]["profile_id"]

    # Seed goals, actions, and verified events
    st_g, _ = _post(
        tmp_path,
        "/api/v1/immortal/goals",
        {"profile_id": pid, "title": "精读古籍", "dao_path": "zhihui_dao", "dimension": "lingli", "target_days": 7},
    )
    assert st_g == 200
    st_ev, _ = _post(
        tmp_path,
        "/api/v1/immortal/events/record",
        {"profile_id": pid, "event_type": "user_completed", "dimension": "lingli", "reason": "完成第一卷批注"},
    )
    assert st_ev == 200

    # Verify /snapshot calls recompute_growth, list_goals, and _list_profile_memories only once
    orig_recompute = ImmortalStore.recompute_growth
    orig_list_goals = ImmortalStore.list_goals
    orig_list_mem = ImmortalStore._list_profile_memories
    counts = {"recompute": 0, "goals": 0, "mem": 0}

    def _wrap_recompute(self, *a, **kw):
        counts["recompute"] += 1
        return orig_recompute(self, *a, **kw)

    def _wrap_goals(self, *a, **kw):
        counts["goals"] += 1
        return orig_list_goals(self, *a, **kw)

    def _wrap_mem(self, *a, **kw):
        counts["mem"] += 1
        return orig_list_mem(self, *a, **kw)

    with (
        mock.patch.object(ImmortalStore, "recompute_growth", _wrap_recompute),
        mock.patch.object(ImmortalStore, "list_goals", _wrap_goals),
        mock.patch.object(ImmortalStore, "_list_profile_memories", _wrap_mem),
    ):
        st_snap, snap = _get(tmp_path, "/api/v1/immortal/snapshot", f"profile_id={pid}")

    assert st_snap == 200
    assert snap["ok"] is True
    assert counts["recompute"] == 1
    assert counts["goals"] == 1
    assert counts["mem"] == 1
    primary_store = snap["data_inventory"]["stores"][0]
    assert primary_store["counts"]["goals"] == 1
    assert primary_store["counts"]["growth_events"] >= 1
    assert snap["weekly_summary"]["active_goals_count"] == 1
    assert snap["sect_founding_status"]["current_score"] == snap["growth_summary"]["total_score"]
    # Read-only /snapshot must NOT side-effect create data/commerce/money_engine.sqlite3
    assert not (tmp_path / "data" / "commerce" / "money_engine.sqlite3").exists()


def test_lore_note_update_api_and_ecosystem_stat_cache(tmp_path: Path) -> None:
    from muse import immortal_ecosystem as eco

    isolated_dir = tmp_path / "data" / "immortal_lore"
    with mock.patch.object(experts, "_candidate_lore_dirs", return_value=[isolated_dir]):
        p = Path(
            experts.save_lore_note(
                tmp_path,
                domain="classics",
                title="青囊初稿",
                text="《青囊经》传为郭璞所作，历代风水堪舆家奉为峦头理气渊源。",
                source="旧钞本",
                tier="T4",
            )
        )
        # Commander-governed POST /api/v1/immortal/mentor/lore/update updates header + body & busts cache
        st_upd, res_upd = _post(
            tmp_path,
            "/api/v1/immortal/mentor/lore/update",
            {
                "domain": "classics",
                "filename": p.name,
                "title": "青囊经校勘定本",
                "source": "四库全书子部术数类",
                "tier": "T2",
                "text": "《青囊经》上中下三卷言阴阳交媾与雌雄动静，今本多经宋元注家增益，宜作文化符号沙盘考辨。",
            },
        )
        assert st_upd == 200
        assert res_upd["ok"] is True
        assert res_upd["ticket_id"]
        note = res_upd["result"]["note"]
        assert note["title"] == "青囊经校勘定本"
        assert note["source"] == "四库全书子部术数类"
        assert note["credibility"] == "T2"
        assert "阴阳交媾" in note["body"]

        # Cache immediately reflects updated title and tier
        listed = experts.list_lore_notes(tmp_path, limit=10)
        assert len(listed) == 1
        assert listed[0]["title"] == "青囊经校勘定本"
        assert listed[0]["credibility"] == "T2"

        # Path traversal and missing note rejected cleanly
        st_bad, _ = _post(
            tmp_path,
            "/api/v1/immortal/mentor/lore/update",
            {"domain": "..", "filename": p.name, "text": "恶意路径穿越测试内容"},
        )
        assert st_bad == 400

        st_missing, _ = _post(
            tmp_path,
            "/api/v1/immortal/mentor/lore/update",
            {"domain": "classics", "filename": "nonexistent_999.md", "text": "不存在的笔记正文内容测试"},
        )
        assert st_missing == 404

    # Ecosystem read-only snapshot skips MoneyEngine creation when commerce DB does not exist
    mb = eco.inspect_money_bridge(tmp_path)
    assert mb["available"] is True
    assert mb["real_orders_count"] == 0
    assert not (tmp_path / "data" / "commerce" / "money_engine.sqlite3").exists()


def test_import_lore_folder_api_dedup_and_safety(tmp_path: Path) -> None:
    isolated_dir = tmp_path / "data" / "immortal_lore"
    notes_dir = tmp_path / "my_notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    (notes_dir / "note_a.md").write_text(
        "# 道德经第一章札记\n道可道，非常道；名可名，非常名。玄之又玄，众妙之门。\n",
        encoding="utf-8",
    )
    (notes_dir / "note_b.txt").write_text(
        "山海经载昆仑之丘实惟帝之下都，神陆吾司之，九首人面虎身。\n",
        encoding="utf-8",
    )
    (notes_dir / "too_short.md").write_text("短", encoding="utf-8")
    (notes_dir / ".env.txt").write_text("SECRET_KEY=should_never_be_imported_123456", encoding="utf-8")

    with mock.patch.object(experts, "_candidate_lore_dirs", return_value=[isolated_dir]):
        # Dry-run scans without writing
        st_dry, res_dry = _post(
            tmp_path,
            "/api/v1/immortal/mentor/lore/import_folder",
            {"source_dir": str(notes_dir), "domain": "classics", "tier": "T2", "dry_run": True},
        )
        assert st_dry == 200
        assert res_dry["ok"] is True
        r_dry = res_dry["result"]
        assert r_dry["dry_run"] is True
        assert r_dry["imported_count"] == 2
        assert r_dry["rejected_count"] == 1
        assert "道德经第一章札记" in r_dry["preview_titles"]
        assert len(experts.list_lore_notes(tmp_path, limit=10)) == 0

        # Real import writes 2 notes, skips .env.txt and too_short.md
        st_imp, res_imp = _post(
            tmp_path,
            "/api/v1/immortal/mentor/lore/import_folder",
            {"source_dir": str(notes_dir), "domain": "classics", "tier": "T2", "dry_run": False},
        )
        assert st_imp == 200
        r_imp = res_imp["result"]
        assert r_imp["imported_count"] == 2
        assert r_imp["skipped_duplicates"] == 0
        listed = experts.list_lore_notes(tmp_path, limit=10)
        assert len(listed) == 2

        # Re-importing the exact same folder deduplicates 100%
        st_dup, res_dup = _post(
            tmp_path,
            "/api/v1/immortal/mentor/lore/import_folder",
            {"source_dir": str(notes_dir), "domain": "classics", "tier": "T2", "dry_run": False},
        )
        assert st_dup == 200
        assert res_dup["result"]["imported_count"] == 0
        assert res_dup["result"]["skipped_duplicates"] == 2

        # Missing folder returns 400
        st_missing, _ = _post(
            tmp_path,
            "/api/v1/immortal/mentor/lore/import_folder",
            {"source_dir": str(tmp_path / "does_not_exist_dir")},
        )
        assert st_missing == 400


def test_commander_tickets_endpoint_read_only_and_filter(tmp_path: Path) -> None:
    # Read-only GET /tickets on empty workspace returns empty list without creating tasks.sqlite3
    st0, res0 = _get(tmp_path, "/api/v1/immortal/tickets")
    assert st0 == 200
    assert res0["ok"] is True
    assert res0["tickets"] == []
    assert res0["counts"]["total"] == 0
    assert not (tmp_path / "data" / "tasks.sqlite3").exists()

    # Trigger a Commander-governed action to materialize a succeeded ticket
    st_p, created = _post(
        tmp_path,
        "/api/v1/immortal/profile",
        {"nickname": "治理工单测试道友", "mentor_persona": "guji", "selected_paths": ["zhihui_dao"]},
    )
    assert st_p == 200
    assert created["ticket_id"]

    st1, res1 = _get(tmp_path, "/api/v1/immortal/tickets", "limit=10")
    assert st1 == 200
    assert res1["counts"]["total"] >= 1
    assert res1["counts"]["succeeded"] >= 1
    assert any(t["task_id"] == created["ticket_id"] for t in res1["tickets"])

    # Status filter works accurately
    st_wait, res_wait = _get(tmp_path, "/api/v1/immortal/tickets", "status=waiting_approval")
    assert st_wait == 200
    assert res_wait["tickets"] == []

    st_ok, res_ok = _get(tmp_path, "/api/v1/immortal/tickets", "status=succeeded")
    assert st_ok == 200
    assert len(res_ok["tickets"]) >= 1
    assert all(t["status"] == "succeeded" for t in res_ok["tickets"])
