import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };
const { briefDay, briefTitle, briefColumns, pastBriefs, SECTIONS } = await import("../src/lib/news.ts");

/* Release 241, picture 55: the brief's day, its past briefs and its parts. */
const NOW = new Date(2026, 11, 26);
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");

test("a brief's title is its day; a weekly one's runs to its last close; another year is said", () => {
  assert.equal(briefTitle({ day: "2026-12-24", weekly: false }, NOW), "Thursday 24 December");
  assert.equal(briefTitle({ day: "2026-12-26", weekly: true, close_day: "2026-12-24" }, NOW), "The week to Thursday 24 December");
  assert.equal(briefTitle({ day: "2025-12-24", weekly: false }, NOW), "Wednesday 24 December 2025");
  assert.equal(briefDay({ day: "2026-12-26", weekly: true, close_day: "2026-12-24" }, NOW).replace(",", ""), "Week to Thu 24 Dec");      // a browser puts a comma after the weekday
  assert.match(briefDay({ day: "2025-12-24", weekly: false }, NOW), /2025$/);
});

test("the past briefs by kind, by days back from the newest, by two typed days, and by words", () => {
  const row = (day, weekly = false, subject = "NIFTY 50 +0.2%", preview = "") => ({ id: `market.IN.${day}`, kind: "market", region: "IN", day, weekly, subject, preview });
  const rows = [row("2026-12-26", true), row("2026-12-24"), row("2026-12-18", false, "NIFTY 50 −1.1%", "3 sectors moved"), row("2026-11-20")];
  const days = (f) => pastBriefs(rows, { kind: "all", span: "all", find: "", ...f }).map((r) => r.day);
  assert.equal(days({}).length, 4);
  assert.deepEqual(days({ kind: "weekly" }), ["2026-12-26"]);
  assert.deepEqual(days({ kind: "daily", span: "7" }), ["2026-12-24"]);                 // the newest day less seven is 19 December
  assert.deepEqual(days({ span: "30" }), ["2026-12-26", "2026-12-24", "2026-12-18"]);
  assert.deepEqual(days({ span: "c:2026-11-01..2026-12-18" }), ["2026-12-18", "2026-11-20"]);
  assert.deepEqual(days({ span: "c:2026-01-01..2026-02-01" }), []);                     // nothing kept then: none, never the nearest
  assert.deepEqual(days({ find: "  SECTORS " }), ["2026-12-18"]);
});

test("the page has a drawing and a section choice for every part the server makes, and works no figure out itself", () => {
  const server = readFileSync(new URL("../../backend/app/newsletter/pictures.py", import.meta.url), "utf8");
  const made = new Set([...server.matchAll(/\{"id": "([a-z0-9]+)"/g)].map((m) => m[1]));
  assert.deepEqual([...made].sort(), [...SECTIONS.market, ...SECTIONS.my_stocks].map((s) => s.value).sort());
  const page = read("src/components/brief/BriefParts.tsx");
  for (const id of made) assert.match(page, new RegExp(`case "${id}":`), id);
  assert.doesNotMatch(page, /toFixed\(1\)|numberFormat|\bpct\(/);
});

test("parts stand side by side only where the two columns are about as long, and their order never changes", () => {
  const bars = (id, n) => ({ id, title: id, rows: Array.from({ length: n }, () => ({})) });
  const heads = (n) => ({ id: "headlines", title: "", rows: Array.from({ length: n }, () => ({ text: "x".repeat(80), source: "Y" })) });
  const next = (n) => ({ id: "next", title: "", said: [], rows: Array.from({ length: n }, (_, i) => ({ when: `${i}`, text: "Monthly expiry" })) });
  const stage = (n) => ({ id: "stage2", title: "", rows: Array.from({ length: n }, () => ({})) });
  // (changed on purpose, 30 Dec 2026, GitHub's layout check: a card beside two stood as one tall box, and its height was guessed for the old rows; now two columns, each read down)
  const cols = (parts) => briefColumns(parts).map((c) => [c.left.map((p) => p.id).join(" "), c.right.map((p) => p.id).join(" ")]);
  assert.deepEqual(cols([bars("industries", 14), bars("movers", 12)]), [["industries", "movers"]]);
  assert.deepEqual(cols([bars("industries", 14), bars("movers", 3)]), [["industries", ""], ["movers", ""]]);          // three bars beside fourteen would leave half a card empty
  assert.deepEqual(cols([stage(2), heads(1), next(4)]), [["stage2 headlines", "next"]]);
  assert.deepEqual(cols([heads(6)]), [["headlines", ""]]);
  for (const day of [[stage(1), heads(6), next(5)], [stage(3), heads(1), next(6)], [bars("industries", 9), bars("movers", 9), stage(2), heads(4), next(3)]])
    assert.deepEqual(briefColumns(day).flatMap((c) => [...c.left, ...c.right]).map((p) => p.id), day.map((p) => p.id), "never another order");
});
