import base64
import json
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from muse.video_upstream_fusion import (
    UPSTREAM_CATALOG,
    build_video_upstream_fusion_plan,
    validate_video_upstream_catalog,
    verify_anything2explainer_authorization,
)


class VideoUpstreamSecurityTests(unittest.TestCase):
    def test_all_commits_are_pinned_and_agpl_is_external_only(self):
        self.assertTrue(validate_video_upstream_catalog())
        for item in UPSTREAM_CATALOG:
            self.assertRegex(item.reviewed_commit, r"^[0-9a-f]{40}$")
            if item.license.startswith("AGPL-"):
                self.assertEqual(item.integration_mode, "external_process_only")
                self.assertFalse(item.vendoring_allowed_by_default)

    def test_missing_commit_sha_fails_closed(self):
        altered = list(UPSTREAM_CATALOG)
        altered[0] = replace(altered[0], reviewed_commit="")
        with self.assertRaisesRegex(ValueError, "missing a pinned commit SHA"):
            validate_video_upstream_catalog(tuple(altered))

    def test_noncommercial_tool_stays_blocked_without_signed_grant(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = build_video_upstream_fusion_plan(
                "animated_explainer", commercial=True, authorization_workspace=temporary,
            )
        self.assertIn("anything2explainer", result["blocked_by_license"])
        self.assertFalse(result["authorization"]["valid"])

    def test_workspace_supplied_key_cannot_self_enroll_as_trusted(self):
        try:
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        except ImportError:
            self.skipTest("cryptography is not installed in the test interpreter")
        from muse.video_upstream_fusion import _BY_ID

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            auth_dir = root / "licenses" / "authorizations"
            auth_dir.mkdir(parents=True)
            private = Ed25519PrivateKey.generate()
            public = private.public_key().public_bytes(
                encoding=serialization.Encoding.Raw,
                format=serialization.PublicFormat.Raw,
            )
            trust = {"schema_version": 1, "keys": {
                "author-key-1": {"public_key_b64": base64.b64encode(public).decode("ascii"),
                                 "upstream_id": "anything2explainer", "authorized_by": "upstream-author"},
            }}
            (root / "licenses" / "trusted_author_keys.json").write_text(json.dumps(trust), encoding="utf-8")
            upstream = _BY_ID["anything2explainer"]
            authorization = {
                "upstream_id": upstream.upstream_id, "repository_url": upstream.repository_url,
                "commit_sha": upstream.reviewed_commit, "license": upstream.license,
                "commercial_use_allowed": True, "authorized_by": "upstream-author",
                "scope": "commercial Muse video production", "issued_at": "2026-12-01T00:00:00Z",
                "expires_at": None, "evidence_url": "https://example.invalid/authorization-record",
            }
            canonical = json.dumps(authorization, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            record = {"schema_version": 1, "key_id": "author-key-1", "authorization": authorization,
                      "signature": base64.b64encode(private.sign(canonical)).decode("ascii")}
            record_path = auth_dir / "anything2explainer.json"
            record_path.write_text(json.dumps(record), encoding="utf-8")
            verified = verify_anything2explainer_authorization(
                root, now=datetime(2026, 12, 1, 12, tzinfo=timezone.utc),
            )
            self.assertFalse(verified["valid"])
            self.assertEqual(verified["status"], "blocked")
            self.assertEqual(verified["reason"], "rights_holder_trust_anchor_not_pinned")

            # Test-only in-memory anchor: this exercises signature verification,
            # but does not assert that this generated key belongs to the author.
            from muse import video_upstream_fusion
            test_anchor = {
                "author-key-1": {
                    "public_key_b64": base64.b64encode(public).decode("ascii"),
                    "upstream_id": "anything2explainer",
                    "authorized_by": "upstream-author",
                },
            }
            with patch.dict(video_upstream_fusion._PINNED_RIGHTS_HOLDER_KEYS, test_anchor):
                verified = verify_anything2explainer_authorization(
                    root, now=datetime(2026, 12, 1, 12, tzinfo=timezone.utc),
                )
                self.assertTrue(verified["valid"])
                authorization["scope"] = "tampered scope"
                record_path.write_text(json.dumps(record), encoding="utf-8")
                self.assertFalse(verify_anything2explainer_authorization(
                    root, now=datetime(2026, 12, 1, 12, tzinfo=timezone.utc),
                )["valid"])


if __name__ == "__main__":
    unittest.main()
