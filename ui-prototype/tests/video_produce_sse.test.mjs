import test from "node:test";
import assert from "node:assert/strict";
import { createApiClient } from "../api.js";

class FakeEventSource {
  static instances = [];
  constructor(url, opts) {
    this.url = url;
    this.opts = opts;
    this.listeners = new Map();
    this.closed = false;
    this.onerror = null;
    FakeEventSource.instances.push(this);
  }
  addEventListener(name, fn) {
    if (!this.listeners.has(name)) this.listeners.set(name, []);
    this.listeners.get(name).push(fn);
  }
  emit(name, evt) {
    for (const fn of this.listeners.get(name) || []) fn(evt);
  }
  close() {
    this.closed = true;
  }
}

test("subscribeVideoProduceEvents receives SSE progress and done events", async () => {
  FakeEventSource.instances = [];
  const client = createApiClient({
    baseUrl: "http://127.0.0.1:8765",
    token: "a".repeat(40),
    fetchImpl: async () => {
      throw new Error("should not poll when SSE succeeds");
    },
  });

  const modes = [];
  const progress = [];
  let donePayload = null;

  const handle = client.subscribeVideoProduceEvents("vid-test-sse-01", {
    EventSourceImpl: FakeEventSource,
    onModeChange: (m) => modes.push(m),
    onProgress: (ev) => progress.push(ev),
    onDone: (ev) => { donePayload = ev; },
    onError: (err) => { throw err; },
  });

  assert.equal(FakeEventSource.instances.length, 1);
  const es = FakeEventSource.instances[0];
  assert.match(es.url, /\/api\/video-produce\/vid-test-sse-01\/events\?access_token=/);
  assert.deepEqual(modes, ["sse"]);

  es.emit("progress", {
    lastEventId: "1",
    data: JSON.stringify({ stage: "plan_script", percent: 10, message: "规划完成", elapsed_seconds: 0.4, cache_hit: false }),
  });
  es.emit("progress", {
    lastEventId: "2",
    data: JSON.stringify({ stage: "render_scenes", percent: 55, message: "镜头渲染完成", elapsed_seconds: 1.8, cache_hit: true }),
  });
  es.emit("done", {
    lastEventId: "3",
    data: JSON.stringify({ stage: "verify_and_done", percent: 100, message: "完成", elapsed_seconds: 3.1, cache_hit: true, production: { ok: true, plan_id: "vid-test-sse-01" } }),
  });

  assert.equal(progress.length, 2);
  assert.equal(progress[0].stage, "plan_script");
  assert.equal(progress[1].cache_hit, true);
  assert.equal(donePayload?.production?.plan_id, "vid-test-sse-01");
  assert.equal(es.closed, true);
  handle.close();
});

test("subscribeVideoProduceEvents falls back to polling on SSE disconnect", async () => {
  FakeEventSource.instances = [];
  let pollCalls = 0;
  const client = createApiClient({
    baseUrl: "http://127.0.0.1:8765",
    token: "b".repeat(40),
    fetchImpl: async (url) => {
      pollCalls += 1;
      assert.match(String(url), /\/api\/v1\/commander\/video-produce\/vid-fallback-02$/);
      const payload = pollCalls === 1
        ? {
            api_version: 1,
            task: {
              task_id: "vid-fallback-02",
              plan_id: "vid-fallback-02",
              status: "running",
              stage: "compose_and_mix",
              percent: 80,
              message: "混音中",
              elapsed_seconds: 2.5,
              cache_hit: false,
              events: [
                { id: 1, event: "progress", stage: "plan_script", percent: 10, message: "规划", elapsed_seconds: 0.3, cache_hit: false },
                { id: 2, event: "progress", stage: "compose_and_mix", percent: 80, message: "混音中", elapsed_seconds: 2.5, cache_hit: false },
              ],
            },
          }
        : {
            api_version: 1,
            task: {
              task_id: "vid-fallback-02",
              plan_id: "vid-fallback-02",
              status: "done",
              stage: "verify_and_done",
              percent: 100,
              message: "完成",
              elapsed_seconds: 4.0,
              cache_hit: false,
              events: [
                { id: 3, event: "done", stage: "verify_and_done", percent: 100, message: "完成", elapsed_seconds: 4.0, cache_hit: false, production: { ok: true, plan_id: "vid-fallback-02" } },
              ],
              production: { ok: true, plan_id: "vid-fallback-02" },
            },
          };
      return new Response(JSON.stringify(payload), { status: 200, headers: { "Content-Type": "application/json" } });
    },
  });

  const modes = [];
  const seenIds = [];
  const donePromise = new Promise((resolve, reject) => {
    client.subscribeVideoProduceEvents("vid-fallback-02", {
      EventSourceImpl: FakeEventSource,
      pollIntervalMs: 50,
      onModeChange: (m) => modes.push(m),
      onProgress: (ev) => seenIds.push(ev.id),
      onDone: resolve,
      onError: reject,
    });
    const es = FakeEventSource.instances[0];
    es.emit("progress", {
      lastEventId: "1",
      data: JSON.stringify({ stage: "plan_script", percent: 10, message: "规划", elapsed_seconds: 0.3, cache_hit: false }),
    });
    // Simulate SSE disconnect
    es.onerror(new Event("error"));
  });

  const done = await donePromise;
  assert.deepEqual(modes, ["sse", "polling"]);
  assert.deepEqual(seenIds, [1, 2]);
  assert.equal(done.production.plan_id, "vid-fallback-02");
  assert.ok(pollCalls >= 2);
});
