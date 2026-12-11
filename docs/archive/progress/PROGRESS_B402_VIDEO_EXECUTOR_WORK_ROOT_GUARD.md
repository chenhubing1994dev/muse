# B402 — Isolated video executor work-root containment

Date: 2026-12-04

Scope:
- `src/muse/video_isolated_executor.py`
- `tests/test_video_isolated_executor.py`
- This report

## Finding

`IsolatedVideoCapabilityAdapter.__init__()` created `work_root` with `mkdir(parents=True)` before checking that the resolved directory remained inside `workspace_root`. A caller could supply either an absolute path outside the workspace or a path beneath a directory symlink/junction that points outside. The constructor then raised `ValueError`, but only after creating directories outside the workspace.

Two regression tests reproduced the side effect before the fix:
- Direct outside-workspace path: the external parent directory was created before rejection.
- Symlink ancestor to an outside directory: the external child directory was created before rejection.

## Fix

1. Resolve the candidate work-root path without creating it.
2. Reject a candidate whose resolved destination is outside the workspace.
3. Check existing path components for symlinks/junctions before creation.
4. Create the directory only after the preflight succeeds.
5. Repeat the reparse-point and containment checks after creation, then store the resolved canonical path.
6. Make the shared component walk compare resolved ancestors to the canonical workspace root. This preserves correct Windows path handling where path spelling/case aliases differ, while still rejecting reparse components before crossing them.

No process-launch policy, approval checks, license policy, output allowlists, resource limits, or artifact validation was weakened.

## Verification

- Both new regression cases were first run against the vulnerable implementation and failed because the external directory had already been created.
- After the fix, the full `tests.test_video_isolated_executor` module passed: **28 tests, 0 failures, 0 errors, 0 skips**.
- Python 3.11 `py_compile` passed for the production module and its test module.
- The final test run executed through a new independent PSMUX session, `muse-video-isolated-audit-20261204`; it did not use the protected historical `muse-dev` Job.

## Backups

Created before editing:
- `.qw-backups/20261204/video_isolated_executor.py.orig` — SHA-256 `503acfc1ed799ea219c776b5d8759a4d14824348a4a9a4ace1bf02e65994bd6f`
- `.qw-backups/20261204/test_video_isolated_executor.py.orig` — SHA-256 `b7af58ca309dfd41ee433369ae4d7d53aa20696a5db81fa816016ace6efa32cc`

The final source and test files were compared against these backups; the diff contains only the constructor/path-component guard and the two regression tests.

## Protected resources and boundaries

- Historical PSMUX Job `ad6b56705b434633a2d3d213799d6b31` remained the active Job reported for session `muse-dev`. It was not started, stopped, cancelled, retried, recovered, modified, or cleaned.
- Its status was surfaced only by the PSMUX read-only `list` operation, which reported `read_only=true` and `lock_probe=not_performed_read_only`.
- No dependencies were installed; no network access or real upstream service was started; the 8080 service was not touched.
- Existing workspace changes were preserved. No reset, clean, stash, stage, commit, or branch switch was performed.

This report proves the specific work-root creation-order defect is fixed. It does not claim that all Muse components or the complete video production pipeline have passed end-to-end acceptance.
