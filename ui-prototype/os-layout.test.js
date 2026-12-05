import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("./muse-cosmos.css", import.meta.url), "utf8");

test("Super Agent OS explicitly places the main workspace and status rail", () => {
  assert.match(css, /\.os-main\s*\{[^}]*grid-column:\s*2;[^}]*grid-row:\s*2;/s);
  assert.match(css, /\.os-side\s*\{[^}]*grid-column:\s*3;[^}]*grid-row:\s*2;/s);
});

test("Super Agent OS tablet layout keeps the workspace and status rail in column two", () => {
  const start = css.indexOf("@media (max-width: 1280px)");
  const end = css.indexOf("@media (max-width: 860px)", start);
  const tablet = css.slice(start, end);
  assert.ok(start >= 0 && end > start, "tablet media query is present");
  assert.ok(tablet.includes(".os { grid-template-columns: 200px minmax(0, 1fr); }"));
  assert.ok(tablet.includes(".os-side { grid-column: 2; grid-row: auto; }"));
});

test("Super Agent OS mobile layout resets every grid item to one column", () => {
  const start = css.indexOf("@media (max-width: 860px)");
  const end = css.indexOf("@media (max-width: 860px)", start + 1);
  const mobile = css.slice(start, end < 0 ? css.length : end);
  assert.ok(start >= 0, "mobile media query is present");
  assert.ok(mobile.includes(".os { grid-template-columns: minmax(0, 1fr); }"));
  assert.ok(mobile.includes(".os-main, .os-side { grid-column: 1; grid-row: auto; min-width: 0; }"));
});
