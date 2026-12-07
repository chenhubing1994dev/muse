import test from "node:test";
import assert from "node:assert/strict";
import { createApiClient } from "./api.js";

const token = "commander-test-token-that-is-long-enough";
function client(calls) {
  return createApiClient({
    baseUrl: "http://127.0.0.1:8765", token,
    fetchImpl: async (url, options) => {
      calls.push({ url: String(url), options });
      return { ok: true, json: async () => ({ api_version: 1, status: {}, approvals: [], adapters: [], result: {}, task: {} }) };
    },
  });
}

test("Commander client hits only authenticated commander routes with explicit confirmations", async () => {
  const calls = [];
  const c = client(calls);
  const id = "a".repeat(32);
  const expId = "exp-0123456789ab";
  await c.commanderStatus();
  await c.commanderApprovals();
  await c.commanderAdapters();
  await c.commanderRustSkills();
  await c.commanderAutoresearch();
  await c.commanderApprove(id, "user:owner");
  await c.commanderCancel(id, "human:owner", "no");
  await c.commanderKill("user:owner", "stop");
  await c.submitAutoresearch({
    title: "SQLite batching",
    hypothesis: "Reduces p95 latency",
    objective_metric: "latency_ms",
    baseline_script: "print('{}')",
    candidate_script: "print('{}')",
  });
  await c.approveAutoresearch(expId, "user:owner");
  await c.runAutoresearch(expId, "auto");
  assert.deepEqual(calls.map((x) => x.url.replace("http://127.0.0.1:8765", "")), [
    "/api/v1/commander/status", "/api/v1/commander/approvals", "/api/v1/commander/adapters",
    "/api/v1/commander/rust-skills", "/api/v1/commander/autoresearch",
    "/api/v1/commander/approve", "/api/v1/commander/cancel", "/api/v1/commander/kill",
    "/api/v1/commander/autoresearch/submit", "/api/v1/commander/autoresearch/approve",
    "/api/v1/commander/autoresearch/run",
  ]);
  assert.equal(calls[5].options.method, "POST");
  assert.deepEqual(JSON.parse(calls[5].options.body), { task_id: id, approved_by: "user:owner", confirmation: "APPROVE" });
  assert.equal(JSON.parse(calls[7].options.body).confirmation, "KILL");
  assert.equal(JSON.parse(calls[8].options.body).confirmation, "SUBMIT-AUTORESEARCH");
  assert.equal(JSON.parse(calls[9].options.body).confirmation, "APPROVE-AUTORESEARCH");
  assert.equal(JSON.parse(calls[10].options.body).confirmation, "RUN-APPROVED-AUTORESEARCH");
  assert.equal(calls[0].options.headers.Authorization, "Bearer " + token);
});

test("Commander client refuses non-human identities and malformed ticket ids before any request", () => {
  const calls = [];
  const c = client(calls);
  assert.throws(() => c.commanderApprove("a".repeat(32), "agent:self"));
  assert.throws(() => c.commanderApprove("not-an-id", "user:owner"));
  assert.throws(() => c.commanderKill("worker", "x"));
  assert.throws(() => c.commanderCancel("a".repeat(32), "agent:x"));
  assert.throws(() => c.approveAutoresearch("exp-0123456789ab", "agent:self"));
  assert.throws(() => c.approveAutoresearch("bad-id", "user:owner"));
  assert.throws(() => c.runAutoresearch("exp-0123456789ab", "unsafe_mode"));
  assert.throws(() => c.commanderVideoRework({ plan_id: "vid-1234", scene_id: "scene_core", revision_reason: "fix", approved_by: "agent:bot" }));
  assert.throws(() => c.commanderVideoRework({ plan_id: "../escape", scene_id: "scene_core", revision_reason: "fix", approved_by: "user:owner" }));
  assert.equal(calls.length, 0);
});

test("Commander video telemetry and single-shot rework hit authenticated endpoints with explicit confirmation", async () => {
  const calls = [];
  const c = client(calls);
  await c.commanderVideoTelemetry();
  await c.commanderSuperAgentOverview();
  await c.commanderSuperAgentDispatch({
    task_kind: "research_gap_scan",
    objective: "Scan ResearchWiki knowledge gaps",
    requested_by: "user:owner",
    idempotency_key: "sa-test-001",
  });
  await c.commanderVideoRework({
    plan_id: "vid-d82fff51d5b3",
    scene_id: "scene_core",
    revision_reason: "Improve lighting",
    revision_prompt: "cinematic emerald lighting",
    shot_source: "comfyui",
    wan21_num_frames: 9,
    approved_by: "user:owner",
  });
  assert.deepEqual(calls.map((x) => x.url.replace("http://127.0.0.1:8765", "")), [
    "/api/v1/commander/video-telemetry",
    "/api/v1/commander/super-agent-overview",
    "/api/v1/commander/super-agent-dispatch",
    "/api/v1/commander/video-rework",
  ]);
  const dispatchBody = JSON.parse(calls[2].options.body);
  assert.equal(dispatchBody.confirmation, "DISPATCH-SUPER-AGENT-TASK");
  assert.equal(dispatchBody.task_kind, "research_gap_scan");
  const body = JSON.parse(calls[3].options.body);
  assert.equal(body.confirmation, "REWORK-VIDEO-SHOT");
  assert.equal(body.wan21_num_frames, 9);
  assert.equal(body.approved_by, "user:owner");
});

test("SuperAgent planner and lifecycle API helpers send expected payloads", async () => {
  const calls = [];
  const c = client(calls);
  await c.commanderSuperAgentRiskTiers();
  await c.commanderSuperAgentPlan({ goal: "audit video factory", requested_by: "user:owner" });
  await c.commanderSuperAgentLifecycle({ action: "pause", task_id: "tsk-123", actor: "user:owner", reason: "maintenance" });
  assert.deepEqual(calls.map((x) => x.url.replace("http://127.0.0.1:8765", "")), [
    "/api/v1/commander/super-agent-risk-tiers",
    "/api/v1/commander/super-agent-plan",
    "/api/v1/commander/super-agent-lifecycle",
  ]);
  const lcBody = JSON.parse(calls[2].options.body);
  assert.equal(lcBody.confirmation, "SUPER-AGENT-LIFECYCLE");
  assert.equal(lcBody.action, "pause");
});
