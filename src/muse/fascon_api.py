"""Loopback HTTP API handlers for Muse's unified Fascon v1.0.0 Native Core (`/api/v1/fascon/*`).

Exposes read-only telemetry/status GET endpoints and authenticated POST endpoints
for:
- True-SoA Timeline Frame Telemetry (`@frames[65536]`)
- Compile-Time Verified 7-Stage `seq` Pipeline Scheduler & `bump_arena` DAG Validator (`@jobs[4096]`)
- Constant-Time & Post-Quantum Cryptography (`SHA3-256`, `ChaCha20-Poly1305` Vault, `ML-DSA-65` Provenance)
"""
from __future__ import annotations

import base64
import json
from typing import Any

from .fascon_core import (
    FasconFrameTelemetry,
    FasconPipelineScheduler,
    FasconPqcCrypto,
    audio_loudness_stats_fascon,
    fascon_core_info,
    frame_diff_diagnostics_fascon,
    frame_luma_diagnostics_fascon,
    kg_bfs_distances_fascon,
    laplacian_sharpness_var_fascon,
    rrf_hybrid_rerank_fascon,
    search_vectors_cosine_topk_fascon,
    sidechain_duck_mix_fascon,
    simhash64_text,
    simhash_find_near_dups_fascon,
)
from .fascon_queue_bridge import bridge_stats

MAX_FASCON_API_BODY_BYTES = 2 * 1024 * 1024  # 2 MiB cap for telemetry / crypto payloads


def _decode_json_body(raw_body: bytes) -> tuple[dict[str, Any] | None, tuple[int, dict[str, Any]] | None]:
    if not raw_body:
        return {}, None
    try:
        obj = json.loads(raw_body.decode("utf-8"))
    except Exception:
        return None, (400, {"error": "invalid JSON request body"})
    if not isinstance(obj, dict):
        return None, (400, {"error": "JSON request body must be an object"})
    return obj, None


def _decode_bytes_field(payload: dict[str, Any], *, text_key: str, b64_key: str, default: bytes = b"") -> bytes:
    if b64_key in payload and payload[b64_key] is not None:
        return base64.b64decode(str(payload[b64_key]).encode("ascii"), validate=True)
    if text_key in payload and payload[text_key] is not None:
        return str(payload[text_key]).encode("utf-8")
    return default


def handle_fascon_get(path: str) -> tuple[int, dict[str, Any]]:
    clean = path.rstrip("/")
    info = fascon_core_info()
    if clean == "/api/v1/fascon/status":
        resp: dict[str, Any] = {"api_version": 1, **info}
        if info["available"]:
            resp["scheduler"] = FasconPipelineScheduler.summary()
            resp["telemetry"] = FasconFrameTelemetry.summary()
            resp["queue_bridge"] = bridge_stats()
        return 200, resp
    if not info["available"]:
        return 503, {"error": "muse_fascon_core native engine is not available"}
    if clean == "/api/v1/fascon/scheduler/summary":
        return 200, {"api_version": 1, "scheduler": FasconPipelineScheduler.summary()}
    if clean == "/api/v1/fascon/telemetry/summary":
        return 200, {"api_version": 1, "telemetry": FasconFrameTelemetry.summary()}
    return 404, {"error": "unknown fascon endpoint"}


def handle_fascon_post(path: str, raw_body: bytes) -> tuple[int, dict[str, Any]]:
    clean = path.rstrip("/")
    info = fascon_core_info()
    if not info["available"]:
        return 503, {"error": "muse_fascon_core native engine is not available"}

    body, err = _decode_json_body(raw_body)
    if err is not None:
        return err
    assert body is not None

    try:
        # ── Scheduler & `seq` Pipeline State Machine + `bump_arena` DAG ──
        if clean == "/api/v1/fascon/scheduler/submit":
            ext_id = int(body.get("ext_id", 1))
            priority = int(body.get("priority", 3))
            vr = body.get("initial_vruntime")
            handle = FasconPipelineScheduler.submit(
                ext_id,
                priority=priority,
                initial_vruntime=int(vr) if vr is not None else None,
            )
            return 200, {
                "api_version": 1,
                "handle": handle,
                "job": FasconPipelineScheduler.inspect(handle),
                "scheduler": FasconPipelineScheduler.summary(),
            }

        if clean == "/api/v1/fascon/scheduler/advance":
            if "handle" not in body:
                return 400, {"error": "missing required field: handle"}
            handle = int(body["handle"])
            signal = body.get("signal", "advance")
            result = FasconPipelineScheduler.advance(handle, signal=signal)
            status_code = 200 if result["ok"] else 409
            return status_code, {"api_version": 1, **result}

        if clean == "/api/v1/fascon/scheduler/pick":
            mode = str(body.get("mode", "queued")).strip().lower()
            handle = (
                FasconPipelineScheduler.pick_next_running()
                if mode == "running"
                else FasconPipelineScheduler.pick_next_queued()
            )
            return 200, {
                "api_version": 1,
                "mode": mode,
                "handle": handle,
                "job": FasconPipelineScheduler.inspect(handle) if handle is not None else None,
            }

        if clean == "/api/v1/fascon/scheduler/free":
            if "handle" not in body:
                return 400, {"error": "missing required field: handle"}
            freed = FasconPipelineScheduler.free(int(body["handle"]))
            return (200 if freed else 409), {
                "api_version": 1,
                "freed": freed,
                "stale_id": not freed,
                "scheduler": FasconPipelineScheduler.summary(),
            }

        if clean == "/api/v1/fascon/scheduler/dag-validate":
            node_count = int(body.get("node_count", 0))
            raw_edges = body.get("edges", [])
            edges = [(int(pair[0]), int(pair[1])) for pair in raw_edges]
            dag = FasconPipelineScheduler.validate_dag(node_count, edges)
            return 200, {"api_version": 1, "dag": dag}

        # ── True-SoA Timeline Frame Telemetry ──
        if clean == "/api/v1/fascon/telemetry/analyze":
            rms = body.get("rms_energy", [])
            motion = body.get("motion_score", [])
            pitch = body.get("pitch_hz") or [0.0] * len(rms)
            flags = body.get("flags") or [0] * len(rms)
            loaded = FasconFrameTelemetry.load(rms, motion, pitch, flags)
            if "boost_speech_energy" in body and body["boost_speech_energy"] is not None:
                FasconFrameTelemetry.boost_speech_energy(float(body["boost_speech_energy"]))
            if "reset_cut_motion" in body and body["reset_cut_motion"] is not None:
                FasconFrameTelemetry.reset_cut_motion(float(body["reset_cut_motion"]))
            return 200, {
                "api_version": 1,
                "loaded": loaded,
                "telemetry": FasconFrameTelemetry.summary(),
            }

        # ── Constant-Time & Post-Quantum Cryptography ──
        if clean == "/api/v1/fascon/crypto/sha3":
            data = _decode_bytes_field(body, text_key="text", b64_key="data_b64")
            return 200, {
                "api_version": 1,
                "algorithm": "SHA3-256",
                "bytes": len(data),
                "digest_hex": FasconPqcCrypto.sha3_256_hex(data),
            }

        if clean == "/api/v1/fascon/crypto/vault/seal":
            plaintext = _decode_bytes_field(body, text_key="plaintext", b64_key="plaintext_b64")
            aad = _decode_bytes_field(body, text_key="aad", b64_key="aad_b64")
            if "key_hex" in body and body["key_hex"]:
                key32 = bytes.fromhex(str(body["key_hex"]))
            elif "passphrase" in body and body["passphrase"] is not None:
                key32 = FasconPqcCrypto.derive_key(str(body["passphrase"]).encode("utf-8"))
            else:
                return 400, {"error": "provide either key_hex (64 hex chars) or passphrase"}
            nonce_in = bytes.fromhex(str(body["nonce_hex"])) if body.get("nonce_hex") else None
            nonce, ct, tag = FasconPqcCrypto.chacha20_poly1305_seal(key32, plaintext, aad=aad, nonce12=nonce_in)
            return 200, {
                "api_version": 1,
                "algorithm": "ChaCha20-Poly1305",
                "nonce_hex": nonce.hex(),
                "ciphertext_b64": base64.b64encode(ct).decode("ascii"),
                "tag_hex": tag.hex(),
            }

        if clean == "/api/v1/fascon/crypto/vault/open":
            if "key_hex" in body and body["key_hex"]:
                key32 = bytes.fromhex(str(body["key_hex"]))
            elif "passphrase" in body and body["passphrase"] is not None:
                key32 = FasconPqcCrypto.derive_key(str(body["passphrase"]).encode("utf-8"))
            else:
                return 400, {"error": "provide either key_hex or passphrase"}
            nonce = bytes.fromhex(str(body.get("nonce_hex", "")))
            ct = base64.b64decode(str(body.get("ciphertext_b64", "")).encode("ascii"), validate=True)
            tag = bytes.fromhex(str(body.get("tag_hex", "")))
            aad = _decode_bytes_field(body, text_key="aad", b64_key="aad_b64")
            pt = FasconPqcCrypto.chacha20_poly1305_open(key32, nonce, ct, tag, aad=aad)
            return 200, {
                "api_version": 1,
                "algorithm": "ChaCha20-Poly1305",
                "plaintext_b64": base64.b64encode(pt).decode("ascii"),
                "plaintext_utf8": pt.decode("utf-8", errors="replace"),
            }

        if clean == "/api/v1/fascon/crypto/mldsa/keygen":
            pk, sk = FasconPqcCrypto.mldsa65_keygen()
            return 200, {
                "api_version": 1,
                "algorithm": "ML-DSA-65",
                "public_key_bytes": len(pk),
                "secret_key_bytes": len(sk),
                "public_key_b64": base64.b64encode(pk).decode("ascii"),
                "secret_key_b64": base64.b64encode(sk).decode("ascii"),
            }

        if clean == "/api/v1/fascon/crypto/mldsa/sign":
            sk = base64.b64decode(str(body.get("secret_key_b64", "")).encode("ascii"), validate=True)
            payload = _decode_bytes_field(body, text_key="message", b64_key="message_b64")
            ctx = str(body.get("context", "muse-provenance-v1")).encode("utf-8")
            sig = FasconPqcCrypto.mldsa65_sign(sk, payload, context=ctx)
            return 200, {
                "api_version": 1,
                "algorithm": "ML-DSA-65",
                "signature_bytes": len(sig),
                "signature_b64": base64.b64encode(sig).decode("ascii"),
                "sha3_256": FasconPqcCrypto.sha3_256_hex(payload),
            }

        if clean == "/api/v1/fascon/crypto/mldsa/verify":
            pk = base64.b64decode(str(body.get("public_key_b64", "")).encode("ascii"), validate=True)
            payload = _decode_bytes_field(body, text_key="message", b64_key="message_b64")
            sig = base64.b64decode(str(body.get("signature_b64", "")).encode("ascii"), validate=True)
            ctx = str(body.get("context", "muse-provenance-v1")).encode("utf-8")
            valid = FasconPqcCrypto.mldsa65_verify(pk, payload, sig, context=ctx)
            return 200, {
                "api_version": 1,
                "algorithm": "ML-DSA-65",
                "valid": valid,
            }

        # ── Phase 2 Deepening Endpoints (ABI v10003) ──
        if clean == "/api/v1/fascon/vector/topk":
            query = body.get("query", [])
            matrix = body.get("matrix", [])
            top_k = int(body.get("top_k", 5))
            hits = search_vectors_cosine_topk_fascon(query, matrix, top_k=top_k)
            if hits is None:
                return 503, {"error": "fascon vector topk kernel unavailable"}
            return 200, {
                "api_version": 1,
                "top_k": top_k,
                "hits": [{"index": idx, "score": round(score, 6)} for idx, score in hits],
            }

        if clean == "/api/v1/fascon/kg/bfs":
            node_count = int(body.get("node_count", 0))
            source_idx = int(body.get("source_idx", 0))
            raw_edges = body.get("edges", [])
            edges = [(int(pair[0]), int(pair[1])) for pair in raw_edges]
            bfs = kg_bfs_distances_fascon(node_count, source_idx, edges)
            if bfs is None:
                return 400, {"error": "invalid KG BFS parameters or kernel unavailable"}
            return 200, {"api_version": 1, "bfs": bfs}

        if clean == "/api/v1/fascon/audio/duck-mix":
            voice = body.get("voice", [])
            bgm = body.get("bgm", [])
            mixed = sidechain_duck_mix_fascon(
                voice,
                bgm,
                sample_rate=int(body.get("sample_rate", 24000)),
                voice_gain=float(body.get("voice_gain", 1.0)),
                base_gain=float(body.get("base_gain", 0.24)),
                duck_gain=float(body.get("duck_gain", 0.08)),
                threshold=float(body.get("threshold", 0.06)),
            )
            if mixed is None:
                return 503, {"error": "fascon sidechain duck-mix kernel unavailable"}
            peak = float(abs(mixed).max()) if len(mixed) > 0 else 0.0
            return 200, {
                "api_version": 1,
                "samples": int(len(mixed)),
                "peak_abs": round(peak, 6),
                "preview": [round(float(x), 5) for x in mixed[:16]],
            }

        if clean == "/api/v1/fascon/visual/luma-stats":
            pixels = body.get("pixels", [])
            stats = frame_luma_diagnostics_fascon(pixels)
            if stats is None:
                return 400, {"error": "invalid uint8 pixel array or kernel unavailable"}
            return 200, {"api_version": 1, "luma": stats}

        # ── Phase 3 Full Optimization Endpoints (ABI v10004) ──
        if clean == "/api/v1/fascon/audio/loudness":
            samples = body.get("samples", [])
            stats = audio_loudness_stats_fascon(
                samples,
                target_rms_dbfs=float(body.get("target_rms_dbfs", -16.0)),
                ceiling=float(body.get("ceiling", 0.92)),
            )
            if stats is None:
                return 400, {"error": "invalid audio sample array or kernel unavailable"}
            return 200, {"api_version": 1, "loudness": stats}

        if clean == "/api/v1/fascon/visual/sharpness-diff":
            frame_a = body.get("frame_a", [])
            frame_b = body.get("frame_b")
            sharp = laplacian_sharpness_var_fascon(frame_a)
            if sharp is None:
                return 400, {"error": "frame_a must be a >=3x3 2D uint8 array"}
            diff = None
            if frame_b is not None:
                diff = frame_diff_diagnostics_fascon(
                    frame_a,
                    frame_b,
                    change_thresh=int(body.get("change_thresh", 24)),
                )
            return 200, {
                "api_version": 1,
                "sharpness_laplacian_variance": round(sharp, 6),
                "diff": diff,
            }

        if clean == "/api/v1/fascon/memory/hybrid-rerank":
            hits = rrf_hybrid_rerank_fascon(
                body.get("vec_scores", []),
                body.get("lex_scores", []),
                body.get("recency_scores", []),
                body.get("ranks"),
                alpha=float(body.get("alpha", 0.55)),
                beta=float(body.get("beta", 0.30)),
                gamma=float(body.get("gamma", 0.15)),
                rrf_weight=float(body.get("rrf_weight", 1.0)),
                rrf_k=float(body.get("rrf_k", 60.0)),
                top_k=int(body.get("top_k", 5)),
            )
            if hits is None:
                return 503, {"error": "fascon hybrid rerank kernel unavailable"}
            return 200, {
                "api_version": 1,
                "hits": [{"index": idx, "score": round(score, 6)} for idx, score in hits],
            }

        if clean == "/api/v1/fascon/memory/simhash-dedup":
            texts = body.get("texts")
            if isinstance(texts, list):
                from .fascon_phase5 import simhash64_batch_fast

                fps = simhash64_batch_fast([str(t) for t in texts])
            else:
                fps = [int(x) & 0xFFFFFFFFFFFFFFFF for x in body.get("fingerprints", [])]
            max_hamming = int(body.get("max_hamming", 8))
            pairs = simhash_find_near_dups_fascon(fps, max_hamming=max_hamming)
            if pairs is None:
                return 503, {"error": "fascon simhash dedup kernel unavailable"}
            return 200, {
                "api_version": 1,
                "count": len(fps),
                "max_hamming": max_hamming,
                "pairs": [{"left": l, "right": r, "hamming": d} for l, r, d in pairs],
            }

        # ── Phase 5 Hyper-Scale Endpoints (ABI v10006) ──
        if clean == "/api/v1/fascon/vector/ivf-topk":
            from .fascon_phase5 import FasconQuantizedVectorIndex

            query = body.get("query", [])
            matrix = body.get("matrix", [])
            top_k = int(body.get("top_k", 5))
            n_probes = body.get("n_probes", 6)
            idx_engine = FasconQuantizedVectorIndex(matrix)
            hits = idx_engine.search(
                query,
                top_k=top_k,
                n_probes=int(n_probes) if n_probes is not None else None,
                rerank_m=int(body.get("rerank_m", 64)),
            )
            return 200, {
                "api_version": 1,
                "top_k": top_k,
                "n_buckets": idx_engine.n_buckets,
                "native_quantized": idx_engine.native_quantized,
                "native_ivf_clustered": idx_engine.native_ivf_clustered,
                "hits": [{"index": idx, "score": round(score, 6)} for idx, score in hits],
            }

        if clean == "/api/v1/fascon/memory/bm25-topk":
            from .fascon_phase5 import FasconUtf8Bm25Index

            texts = [str(x) for x in body.get("texts", [])]
            query = str(body.get("query", ""))
            top_k = int(body.get("top_k", 10))
            bm25 = FasconUtf8Bm25Index(texts)
            hits = bm25.search(
                query,
                top_k=top_k,
                k1=float(body.get("k1", 1.5)),
                b=float(body.get("b", 0.75)),
            )
            return 200, {
                "api_version": 1,
                "count": len(texts),
                "top_k": top_k,
                "hits": [{"index": idx, "score": round(score, 6)} for idx, score in hits],
            }

        if clean == "/api/v1/fascon/memory/bm25-csr-bench":
            from .fascon_phase5 import benchmark_bm25_csr_build_fascon

            texts = [str(x) for x in body.get("texts", [])]
            query = str(body.get("query", "Fascon BM25"))
            bench = benchmark_bm25_csr_build_fascon(
                texts,
                query=query,
                warmup=int(body.get("warmup", 1)),
                repeats=int(body.get("repeats", 3)),
                top_k=int(body.get("top_k", 10)),
            )
            return 200, {"api_version": 1, "benchmark": bench}

        return 404, {"error": "unknown fascon endpoint"}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except Exception as exc:
        return 500, {"error": f"fascon core error: {exc}"}
