"""Post-Quantum Provenance Signing (NIST FIPS 204 ML-DSA-65 + SHA3-256) and Zero-Heap
ChaCha20-Poly1305 Secret Vault powered by Muse's Fascon v1.0.0 Native Core.
"""
from __future__ import annotations

import base64
import json
import threading
from pathlib import Path
from typing import Any

from .fascon_core import FasconPqcCrypto, load_fascon_core_lib

_PROVENANCE_LOCK = threading.Lock()
_EPHEMERAL_KEYPAIR: tuple[bytes, bytes] | None = None
_DEFAULT_CONTEXT = b"muse-publish-pack-pqc-v1"


def _canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


class FasconSecretVault:
    """Authenticated local secret envelope using Fascon's constant-time ChaCha20-Poly1305."""

    @classmethod
    def seal_json(
        cls,
        payload: Any,
        *,
        passphrase: str | bytes,
        aad: str | bytes = b"muse-vault-v1",
    ) -> dict[str, Any]:
        pass_bytes = passphrase.encode("utf-8") if isinstance(passphrase, str) else bytes(passphrase)
        aad_bytes = aad.encode("utf-8") if isinstance(aad, str) else bytes(aad)
        key32 = FasconPqcCrypto.derive_key(pass_bytes)
        plaintext = _canonical_json_bytes(payload)
        nonce, ct, tag = FasconPqcCrypto.chacha20_poly1305_seal(key32, plaintext, aad=aad_bytes)
        return {
            "schema_version": 1,
            "algorithm": "ChaCha20-Poly1305",
            "aad": aad_bytes.decode("utf-8", errors="replace"),
            "nonce_hex": nonce.hex(),
            "ciphertext_b64": base64.b64encode(ct).decode("ascii"),
            "tag_hex": tag.hex(),
        }

    @classmethod
    def open_json(
        cls,
        envelope: dict[str, Any],
        *,
        passphrase: str | bytes,
        aad: str | bytes | None = None,
    ) -> Any:
        pass_bytes = passphrase.encode("utf-8") if isinstance(passphrase, str) else bytes(passphrase)
        key32 = FasconPqcCrypto.derive_key(pass_bytes)
        if aad is None:
            aad_bytes = str(envelope.get("aad", "muse-vault-v1")).encode("utf-8")
        else:
            aad_bytes = aad.encode("utf-8") if isinstance(aad, str) else bytes(aad)
        nonce = bytes.fromhex(str(envelope["nonce_hex"]))
        ct = base64.b64decode(str(envelope["ciphertext_b64"]).encode("ascii"), validate=True)
        tag = bytes.fromhex(str(envelope["tag_hex"]))
        pt = FasconPqcCrypto.chacha20_poly1305_open(key32, nonce, ct, tag, aad=aad_bytes)
        return json.loads(pt.decode("utf-8"))


class FasconProvenanceSigner:
    """Sign and verify Muse publish manifests with NIST FIPS 204 ML-DSA-65 + SHA3-256."""

    @classmethod
    def _default_keypair(cls) -> tuple[bytes, bytes]:
        global _EPHEMERAL_KEYPAIR
        with _PROVENANCE_LOCK:
            if _EPHEMERAL_KEYPAIR is None:
                _EPHEMERAL_KEYPAIR = FasconPqcCrypto.mldsa65_keygen()
            return _EPHEMERAL_KEYPAIR

    @classmethod
    def load_or_create_vaulted_keypair(
        cls,
        key_file: str | Path,
        *,
        passphrase: str | bytes,
    ) -> tuple[bytes, bytes]:
        """Load or create an ML-DSA-65 keypair stored encrypted via Fascon ChaCha20-Poly1305."""
        path = Path(key_file)
        if path.is_file():
            env = json.loads(path.read_text(encoding="utf-8"))
            data = FasconSecretVault.open_json(env, passphrase=passphrase, aad=b"muse-mldsa65-key-v1")
            pk = base64.b64decode(str(data["public_key_b64"]).encode("ascii"), validate=True)
            sk = base64.b64decode(str(data["secret_key_b64"]).encode("ascii"), validate=True)
            return pk, sk
        pk, sk = FasconPqcCrypto.mldsa65_keygen()
        env = FasconSecretVault.seal_json(
            {
                "algorithm": "ML-DSA-65",
                "public_key_b64": base64.b64encode(pk).decode("ascii"),
                "secret_key_b64": base64.b64encode(sk).decode("ascii"),
            },
            passphrase=passphrase,
            aad=b"muse-mldsa65-key-v1",
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(env, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return pk, sk

    @classmethod
    def sign_manifest_dict(
        cls,
        manifest: dict[str, Any],
        *,
        keypair: tuple[bytes, bytes] | None = None,
        context: bytes = _DEFAULT_CONTEXT,
    ) -> dict[str, Any] | None:
        """Compute a detached ML-DSA-65 + SHA3-256 provenance block over a manifest dict."""
        if load_fascon_core_lib() is None:
            return None
        pk, sk = keypair if keypair is not None else cls._default_keypair()
        unsigned = {k: v for k, v in manifest.items() if k != "pqc_provenance"}
        payload = _canonical_json_bytes(unsigned)
        digest_hex = FasconPqcCrypto.sha3_256_hex(payload)
        sig = FasconPqcCrypto.mldsa65_sign(sk, payload, context=context)
        return {
            "schema_version": 1,
            "algorithm": "ML-DSA-65+SHA3-256",
            "context": context.decode("utf-8", errors="replace"),
            "payload_bytes": len(payload),
            "sha3_256": digest_hex,
            "public_key_sha3_256": FasconPqcCrypto.sha3_256_hex(pk),
            "public_key_b64": base64.b64encode(pk).decode("ascii"),
            "signature_b64": base64.b64encode(sig).decode("ascii"),
        }

    @classmethod
    def verify_manifest_dict(
        cls,
        manifest: dict[str, Any],
        *,
        expected_public_key: bytes | None = None,
    ) -> bool:
        """Verify both SHA3-256 content integrity and ML-DSA-65 signature on a signed manifest."""
        if load_fascon_core_lib() is None:
            return False
        pqc = manifest.get("pqc_provenance")
        if not isinstance(pqc, dict):
            return False
        unsigned = {k: v for k, v in manifest.items() if k != "pqc_provenance"}
        payload = _canonical_json_bytes(unsigned)
        if FasconPqcCrypto.sha3_256_hex(payload) != pqc.get("sha3_256"):
            return False
        try:
            pk = expected_public_key or base64.b64decode(str(pqc["public_key_b64"]).encode("ascii"), validate=True)
            sig = base64.b64decode(str(pqc["signature_b64"]).encode("ascii"), validate=True)
        except Exception:
            return False
        if expected_public_key is not None and FasconPqcCrypto.sha3_256_hex(pk) != pqc.get("public_key_sha3_256"):
            return False
        ctx = str(pqc.get("context", _DEFAULT_CONTEXT.decode("ascii"))).encode("utf-8")
        return FasconPqcCrypto.mldsa65_verify(pk, payload, sig, context=ctx)


def hash_files_sha3_256_fascon(paths: list[str | Path] | tuple[str | Path, ...]) -> dict[str, str]:
    """Compute native 391 MB/s Fascon SHA3-256 digests for a batch of local files."""
    if load_fascon_core_lib() is None:
        raise RuntimeError("muse_fascon_core native library is not available")
    out: dict[str, str] = {}
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            out[p.name] = FasconPqcCrypto.sha3_256_hex(p.read_bytes())
    return out


def build_tamper_evident_chain(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Link audit/artifact records into a native SHA3-256 tamper-evident hash chain."""
    if load_fascon_core_lib() is None:
        raise RuntimeError("muse_fascon_core native library is not available")
    chain: list[dict[str, Any]] = []
    prev_hash = "0" * 64
    for seq, rec in enumerate(records):
        body = {"seq": seq, "prev_sha3_256": prev_hash, "record": rec}
        cur_hash = FasconPqcCrypto.sha3_256_hex(_canonical_json_bytes(body))
        chain.append({**body, "sha3_256": cur_hash})
        prev_hash = cur_hash
    return chain


def verify_tamper_evident_chain(chain: list[dict[str, Any]]) -> bool:
    """Verify every link and payload digest in a native SHA3-256 tamper-evident chain."""
    if load_fascon_core_lib() is None:
        return False
    expected_prev = "0" * 64
    for expected_seq, entry in enumerate(chain):
        if not isinstance(entry, dict):
            return False
        if entry.get("seq") != expected_seq or entry.get("prev_sha3_256") != expected_prev:
            return False
        body = {
            "seq": expected_seq,
            "prev_sha3_256": expected_prev,
            "record": entry.get("record"),
        }
        calc = FasconPqcCrypto.sha3_256_hex(_canonical_json_bytes(body))
        if calc != entry.get("sha3_256"):
            return False
        expected_prev = calc
    return True
