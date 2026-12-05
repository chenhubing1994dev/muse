"""Security tests for the isolated production Reviewer signing service."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from muse.video_reviewer_attestation import load_video_reviewer_public_keys_from_environment
from muse.video_reviewer_signer import ReviewerSignerError, VideoReviewerSigner


class VideoReviewerSignerTests(unittest.TestCase):
    def _key_environment(self, root: Path):
        private = Ed25519PrivateKey.generate()
        raw = private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        key_path = root / "reviewer-private.pem"
        key_path.write_bytes(raw)
        public = private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw,
        )
        return private, {
            "MUSE_VIDEO_REVIEWER_PRIVATE_KEY_FILE": str(key_path.resolve()),
            "MUSE_VIDEO_REVIEWER_PRIVATE_KEY_SHA256": hashlib.sha256(raw).hexdigest(),
            "MUSE_VIDEO_REVIEWER_PUBLIC_KEY_SHA256": hashlib.sha256(public).hexdigest(),
            "MUSE_VIDEO_REVIEWER_KEY_ID": "reviewer-prod-key-01",
            "MUSE_VIDEO_REVIEWER_ID": "independent-reviewer",
            "MUSE_VIDEO_REVIEWER_TRUST_STORE_OUTPUT": str((root / "trust" / "reviewer-trust.json").resolve()),
        }

    def test_signer_refuses_to_start_without_separate_service_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _private, env = self._key_environment(root)
            with self.assertRaisesRegex(ReviewerSignerError, "distinct Reviewer and Worker"):
                VideoReviewerSigner(root, environ=env)

    def test_public_key_registration_is_fingerprinted_and_runtime_pinned(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _private, env = self._key_environment(root)
            signer = VideoReviewerSigner(root, environ=env, identity_check=lambda _path, _env: None)
            registration = signer.register_public_key()
            self.assertEqual(registration["key_id"], "reviewer-prod-key-01")
            self.assertEqual(registration["reviewer_id"], "independent-reviewer")
            self.assertEqual(registration["public_key_fingerprint_sha256"], env["MUSE_VIDEO_REVIEWER_PUBLIC_KEY_SHA256"])
            self.assertEqual(
                hashlib.sha256(Path(registration["trust_store_path"]).read_bytes()).hexdigest(),
                registration["trust_store_sha256"],
            )
            runtime_env = {
                "MUSE_VIDEO_REVIEWER_TRUST_STORE": registration["trust_store_path"],
                "MUSE_VIDEO_REVIEWER_TRUST_STORE_SHA256": registration["trust_store_sha256"],
            }
            with patch.dict(os.environ, runtime_env, clear=True):
                trusted = load_video_reviewer_public_keys_from_environment()
            self.assertEqual(trusted["reviewer-prod-key-01"]["reviewer_id"], "independent-reviewer")
            self.assertEqual(trusted["reviewer-prod-key-01"]["fingerprint_sha256"], registration["public_key_fingerprint_sha256"])

    def test_private_key_fingerprint_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _private, env = self._key_environment(root)
            env["MUSE_VIDEO_REVIEWER_PUBLIC_KEY_SHA256"] = "0" * 64
            with self.assertRaisesRegex(ReviewerSignerError, "pinned public-key fingerprint"):
                VideoReviewerSigner(root, environ=env, identity_check=lambda _path, _env: None)

    def test_registration_never_overwrites_an_existing_trust_store(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _private, env = self._key_environment(root)
            signer = VideoReviewerSigner(root, environ=env, identity_check=lambda _path, _env: None)
            first = signer.register_public_key()
            with self.assertRaisesRegex(ReviewerSignerError, "new non-symlink path"):
                signer.register_public_key(first["trust_store_path"])

    def test_windows_service_identity_decodes_gbk_whoami_bytes_and_fails_closed_on_timeout(self):
        from subprocess import CompletedProcess, TimeoutExpired

        key_path = Path("C:/keys/reviewer.pem")
        env = {
            "MUSE_VIDEO_REVIEWER_SIGNER_SERVICE_SID": "S-1-5-80-9999",
            "MUSE_VIDEO_REVIEWER_WORKER_SID_UNUSED": "",
            "MUSE_VIDEO_WORKER_SERVICE_SID": "S-1-5-80-8888",
        }
        whoami_gbk = '"WINHOST\\视频审查服务","S-1-5-80-9999"\r\n'.encode("cp936")
        acl_utf8 = b'[{"sid":"S-1-5-80-9999","inherited":false,"access":"Allow"}]'
        calls = []

        def fake_run(argv, **kwargs):
            calls.append((argv, kwargs))
            if argv[0] == "whoami.exe":
                return CompletedProcess(argv, 0, whoami_gbk, b"")
            return CompletedProcess(argv, 0, acl_utf8, b"")

        with (
            patch("muse.video_reviewer_signer.os.name", "nt"),
            patch("muse.process_utils.get_windows_oem_encoding", return_value="cp936"),
            patch("muse.video_reviewer_signer.subprocess.run", side_effect=fake_run),
        ):
            VideoReviewerSigner._assert_dedicated_service_identity(key_path, env)
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(call_kw.get("text") is False for _, call_kw in calls))

        with (
            patch("muse.video_reviewer_signer.os.name", "nt"),
            patch(
                "muse.video_reviewer_signer.subprocess.run",
                side_effect=TimeoutExpired(cmd=["whoami.exe"], timeout=10),
            ),
        ):
            with self.assertRaisesRegex(ReviewerSignerError, "Reviewer service SID|verify"):
                VideoReviewerSigner._assert_dedicated_service_identity(key_path, env)


if __name__ == "__main__":
    unittest.main()
