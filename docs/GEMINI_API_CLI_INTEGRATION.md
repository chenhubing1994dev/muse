# Google Gemini API CLI integration

Updated: 2026-12-03
Upstream: https://github.com/google-gemini/gemini-api-cli  
License: Apache-2.0  
Recommended pinned upstream release: v0.5.0 (verify the release asset and checksums before installing)

## Integration boundary

Muse reuses the official `gemini-api` executable; it does not vendor or fork Google's implementation. The integration is a Python adapter registered as `provider.gemini_api_cli` in Muse's existing `CapabilityRegistry`. Muse Commander remains the only scheduler.

The adapter is intentionally opt-in:

- Discovery only resolves `gemini-api` on PATH; it does not launch it, install it, access the network, or read credentials.
- A missing executable is registered as `missing`; a discovered executable is `needs_approval`, never silently `ready`. Discovery does not prove the binary is Google's official build; its trust is recorded as path-discovered/unverified.
- `preview()` validates input and builds literal argv only. It does not make a network request.
- Live execution requires all of: a trusted per-task approval decision, `MUSE_GEMINI_API_ENABLED=1`, `MUSE_GEMINI_API_ALLOW_PAID=1`, `MUSE_GEMINI_API_CLI_BINARY_VERIFIED=1` after verifying the installed official release SHA-256, and an explicit credential source (`GEMINI_API_KEY`, `GEMINI_ACCESS_TOKEN`, or `MUSE_GEMINI_API_CLI_USE_STORED_AUTH=1`).
- Paid use is deliberately opt-in because the CLI does not provide Muse with independently verifiable live free-quota evidence. If quota is unknown or exhausted, Muse must not silently fall back to paid usage.
- API credentials are inherited only by the child process, are never written to Muse config/SQLite, and are redacted from captured output.
- Commands use argument arrays with `shell=False`; arbitrary CLI flags, configure/auth mutations, raw request bodies and arbitrary executable paths are not accepted through the adapter.
- Output paths must not already exist. Media completion is not reported until a non-empty output artifact is observed.
## Supported adapter commands

| Command | Muse capability | Notes |
|---|---|---|
| `generate` | Text/multimodal generation | Prompt, optional model/system/input files |
| `analyze` | Multimodal file analysis | Prompt and optional local input files |
| `image` | Image generation/editing | Requires a new output path |
| `tts` | Speech synthesis | Requires a new output path; optional voice/style |
| `music` | Music generation | Requires a new output path |
| `video` | Video generation/editing | Requires a new output path |
| `transcribe` | Audio/video transcription | Requires at least one input; optional output and md/text/json/srt format |
| `models` | Offline model catalog | Does not perform live model discovery |

The adapter does not yet expose managed-agent lifecycle, Files API upload/delete, custom voices, environments, webhooks, triggers, or credentials. Those require separate approval, retention, cancellation and data-boundary designs; they must not be exposed as arbitrary passthrough commands.

## Installation policy

Muse does not auto-install the executable. Do not run the upstream PowerShell installer via `iwr | iex`. Prefer the official GitHub Releases archive for Windows, verify its SHA-256 against the release `checksums.txt`, then place the executable on PATH. Pin the version in deployment records; do not use an unpinned `@latest` install.

Upstream release page: https://github.com/google-gemini/gemini-api-cli/releases

## Discovery and use

Run Muse's existing capability inspection after the executable is installed:

```powershell
muse-capabilities --domain ai
```

The output includes `gemini_api_cli_sync` and the persisted `provider.gemini_api_cli` record. Without the binary, the record remains `missing`. With the binary, it is `needs_approval` but its identity remains unverified until the operator verifies the official release checksum. Only then may the operator set `MUSE_GEMINI_API_CLI_BINARY_VERIFIED=1` for the intended runtime.

## Sidecar API and Dashboard approval

The production entry is the existing loopback Status API plus the existing Muse Super Agent OS Dashboard. There is no second scheduler and no direct Sidecar-to-Adapter call.

### Task domain (external local client)

Set MUSE_GEMINI_TASK_TOKEN in the Sidecar process environment to a random secret of at least 32 characters. It must be different from the existing Dashboard session bearer. The task token is never returned by the API and is not embedded in the Dashboard.

- POST /v1/gemini/tasks — task-token only. Body: request_id, request, timeout_seconds, max_cost_usd. Creates an idempotent high-risk Commander Ticket and returns only ticket_id, an offline preview, and status: pending_approval. It never dispatches.
- GET /v1/gemini/tasks/{ticket_id} — task-token only. Returns status, TaskQueue event timeline, artifact paths and verification evidence.
- Task detail verification is derived from the Commander dispatch-completed event (exit code 0 and exact artifact-list match) plus a fresh size/SHA-256 check of the PhilosophyStore artifact manifest. The Dashboard shows exit code, artifact count, integrity result and experience state; `verified_artifact` is withheld if any required evidence is missing or mismatched.
- A task token presented to /api/v1/approvals/* is explicitly rejected with HTTP 403.

### Approval domain (Dashboard session only)

- GET /api/v1/approvals/pending — existing Dashboard bearer plus exact local Origin/Host. Returns the full outbound preview: model, prompt/system/voice/style context, input paths and SHA-256 content hashes, output path/directory, timeout, declared cost ceiling and expiry.
- GET /api/v1/approvals/csrf — same Dashboard session; returns a per-process CSRF token.
- POST /api/v1/approvals/{ticket_id}/decision — Dashboard bearer, exact loopback Host and Origin, X-Muse-CSRF, and JSON {decision, payload_hash, confirmation}. The confirmation phrase is APPROVE-GEMINI or REJECT-GEMINI.

The Status API binds to 127.0.0.1. Approval Host and Origin must exactly match the local Status API endpoint. The existing local Dashboard proxy validates the browser's same-origin session, then forwards the CSRF header and an internal loopback Origin to the Status API.

### Approval binding and execution flow

payload_hash is SHA-256 over canonical JSON containing the prompt, command, model, system/voice/style/format context, every input file's resolved path and current SHA-256, output directory/file, timeout, declared max_cost_usd, and the cost-enforcement limitation marker. The server recalculates it at approval time and again inside the Commander handler immediately before dispatch. Any change to request fields, input bytes, or paths blocks execution.

Approval lifetime is 10 minutes. Approval creates a short-lived (180-second), single-use TaskQueue HMAC credential and a human.decision event containing the approved payload_hash. Rejection and expiry cancel the Ticket; the same request_id cannot revive it. Commander consumes the credential once, then issues its AdapterHub grant bound to the exact adapter and Ticket. Neither credential nor grant is returned to HTTP or written to Dashboard output. The event chain is verified before the approval record is trusted.

Text flow:
task-token client -> POST /v1/gemini/tasks -> Commander planner / TaskQueue (waiting_approval) -> Dashboard pending queue + complete outbound preview -> human confirms hash prefix + approval phrase -> Sidecar recomputes payload_hash and checks Origin, Host, CSRF, expiry -> TaskQueue human.decision + one-time HMAC credential -> MuseCommander.run_next() -> AdapterHub task-scoped grant -> Gemini handler verifies event chain + payload hash -> Gemini adapter consumes TaskQueue credential -> CLI subprocess / process-tree timeout control -> exit-code + output artifact verification -> Commander result receipt + TaskQueue event timeline.

After the Commander reviewer approves the real execution result, MuseCommander invokes the handler's internal post-success hook. Only then does the hook write an idempotent success experience to the existing data/philosophy/muse.sqlite3 PhilosophyStore, with epistemic_status=experience, artifact SHA-256 manifest, input manifest and execution_provenance. A gemini.experience_captured TaskQueue event links the ticket to the experience ID. Review rejection, non-zero exit, missing/empty output or failed artifact verification never creates a success experience.

Every Commander task requires a durable output path. Media/transcription commands use the CLI output path; generate/analyze stdout is persisted locally as a UTF-8 text artifact (maximum 1 MB) with secrets redacted and exclusive creation. The offline models command is deliberately excluded from the Commander task endpoint.

### Threat model

- Task creator: possession of MUSE_GEMINI_TASK_TOKEN permits only enqueue and task read. It cannot read approval queue, mint approvals, or dispatch.
- Approver: possession of the paired local Dashboard session permits viewing and deciding. The decision additionally requires exact loopback Origin/Host, a per-process CSRF token, the exact payload_hash, and an explicit confirmation phrase.
- HMAC generation/use: TaskQueue signs the single-use approval credential with its local approval signing key; Muse Commander/AdapterHub separately issues the adapter/task-scoped dispatch grant. Both are process-internal. HTTP responses, logs and UI contain neither signing keys nor raw credentials.
- Execution: Sidecar only plans/approves/requests Commander execution. The only process-launch path is MuseCommander.run_next() -> registered Gemini handler -> AdapterHub -> Gemini adapter.
- Files/processes: input and output paths reject symlinks/junctions/reparse points; output is staged and published using exclusive creation (O_EXCL) so a file created by another process is not overwritten. Windows cancellation uses taskkill /T /F; POSIX uses a dedicated process group and group termination.

### Cost ceiling limitation

max_cost_usd is included in the human approval hash and displayed as the task's declared spend ceiling. The current Gemini CLI does not expose a Muse-verifiable per-request hard billing cap or authoritative actual-cost receipt. Therefore this value is an approval ceiling, not a provider-enforced spending limit. Keep MUSE_GEMINI_API_ALLOW_PAID off unless a separate Google Cloud / AI Studio budget and quota control is configured. Muse does not claim to enforce a provider billing cap.

### Assumptions and decisions

- Reuse the existing Status API, local Dashboard proxy, Commander, TaskQueue, human-decision event and AdapterHub. No new queue, scheduler, frontend framework or approval store.
- The task token is provisioned out-of-band by the local operator; it is not generated or disclosed by a GET endpoint. The Dashboard session token remains independent.
- The API returns pending_approval for preview-only tasks. A preview is never represented as completed.
- A real Commander task must declare a new output file inside the Muse workspace. Text generation/analysis stdout is saved as a local artifact; an empty result cannot be marked successful. The offline models listing is not enqueued.
- Experience capture uses the existing PhilosophyStore only after the independent Commander reviewer approves; it is stored as an experience, never promoted to fact/evidence.
- max_cost_usd is a required human-declared ceiling; because the CLI cannot enforce it provider-side, the limitation is shown in the preview and must be paired with provider budget controls.
- A Dashboard session is treated as the local human approval boundary. It is not a strong identity proof or an Ed25519 user signature.

### Not verified in this environment

- Google Gemini CLI is not installed; no release binary was downloaded or verified.
- No real Gemini API request, cloud upload, paid request, or billing operation was made.
- The full HTTP and Commander path was tested with the real Muse Gemini adapter launching a local fake CLI Python script through an injected process launcher; this proves routing, approval, credential consumption and artifact lifecycle, not Google's live CLI contract.
- The browser UI was source-checked and wired to the existing Dashboard proxy; a live Chrome browser session was used to click through it.
- A provider-side hard cost cap is not available through the current CLI integration and remains an explicit external prerequisite.

### Recovery after a Commander gate blocks dispatch

If a human-approved Gemini ticket is moved to `queued` but `MuseCommander.run_next()` returns `blocked` or `idle` before dispatch starts, the Sidecar records `gemini.dispatch_blocked` and exposes the ticket as `execution_blocked` in the Dashboard approval queue. The operator must explicitly confirm the same payload hash again to resume it.

Recovery is fail-closed: the TaskQueue event hash chain, original human decision, exact payload hash and approval expiry are rechecked; any `gemini.adapter_dispatch_started` or `approval.credential_consumed` event makes the queued ticket ineligible for this recovery path. Re-issuing a credential expires older unconsumed credentials for that ticket. A changed payload, expired approval, consumed credential or invalid event chain cannot be resumed through this path.

### Crash recovery and interrupted dispatch

A lease recovered after `gemini.adapter_dispatch_started` is not a normal approval retry. The Sidecar classifies it as `execution_interrupted`, keeps it visible for inspection, and rejects another approval decision. The Dashboard renders the interruption label but deliberately offers neither Approve nor Reject. This fail-closed quarantine prevents a possibly completed external request from being silently sent a second time; an operator must reconcile the provider-side outcome before any separate retry is considered.

If a lease expires before the dispatch-start event, the normal manual re-approval path remains available. A pre-dispatch Commander gate block remains separately recoverable as `execution_blocked`, provided the original approval, payload hash, event chain and expiry remain valid.

If Commander has already committed the outcome into the TaskQueue payload but its separate `results/{ticket_id}.json` file is missing, task detail reconstructs the result from the durable `_result` record. It then runs the same dispatch-event and PhilosophyStore artifact-integrity checks; it does not re-run the handler.

### Dashboard HTTP verification (2026-12-03)

The current regression run executes 33 Gemini Commander/Sidecar tests (33 passed, 0 failed, 0 errors, 0 skipped). The HTTP integration test uses the real local Status API handler on an ephemeral loopback port and the real Muse `GeminiApiCliAdapter` with an injected launcher that starts a local fake Python CLI subprocess; it verifies duplicate submission idempotency, same-Ticket gate-block recovery, single-use credential replacement, final artifact verification and experience capture. Additional tests cover expired approval after a gate block, dispatch interruption quarantine, result-file reconstruction and the Dashboard button-state source contract.

This is HTTP/integration and real-Chrome browser verification using a local fake CLI, not a live Google Gemini test. The only observed listener on port 8080 was the separate WebCodex server, and the test instead launched the installed Chrome directly with Playwright. Existing local Node v24.20.0 ran the Vite CLI from `ui-prototype/node_modules`; Playwright was installed only into an external isolated target directory, with no browser downloads or Node dependency changes. No Google API, Gemini cloud request or paid operation was made.

### Verified artifact view/download and refresh persistence

The Dashboard task detail exposes `查看产物` and `下载产物` only when the task detail status is `verified_artifact`. Both links use the Dashboard-session endpoint `GET /api/v1/gemini/tasks/{ticket_id}/artifacts/{index}`; the default response is inline, and `?download=1` requests an attachment. The Status API checks the paired local Dashboard Origin/Host, verified task status, workspace containment, reparse-point safety, and the PhilosophyStore artifact manifest's SHA-256 and size before streaming bytes. The local Dashboard proxy streams this binary route rather than converting it to JSON. The selected Ticket is retained in the `gemini_ticket` URL query parameter so a page refresh restores its detail without re-running the task.

The browser run also verified that `execution_interrupted` is displayed as manual-reconciliation-required with no Approve, Reject or Resume action, and that expired approvals remain expired with no decision actions after refresh.

## Known limitations

- The official CLI remains Beta; pin releases and re-run contract tests when upgrading.
- No automatic install or version probe is performed. Registry discovery records the executable path but does not claim a verified binary version.
- Strong human identity/signature is not implemented; the local Dashboard session and TaskQueue HMAC are authorization controls, not non-repudiable identity proof.
- Legacy approved=True / _approved=True paths remain elsewhere in Muse's older adapters and TaskQueue approval methods. The new Gemini Sidecar path does not call them; migrating all other providers is separate work.
