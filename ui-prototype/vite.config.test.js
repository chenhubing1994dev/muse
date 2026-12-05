import test from "node:test";
import assert from "node:assert/strict";
import config from "./vite.config.js";

import { readFileSync } from "node:fs";

const packageJson = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8"));

test("Vite dev uses the runner config loader instead of esbuild native config bundling", () => {
  assert.match(packageJson.scripts.dev, /--configLoader\s+runner/);
});
test("Vite keeps Svelte dependency scanning out of protected node_modules", () => {
  assert.equal(config.cacheDir, ".cache/vite");
  assert.equal(config.optimizeDeps?.noDiscovery, true);
  assert.deepEqual(config.optimizeDeps?.include, []);
  assert.deepEqual(new Set(config.optimizeDeps?.exclude ?? []), new Set(["svelte", "clsx"]));
});
