import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

// Settings and the AI assistant page as approved on 29 Dec 2026 (pictures 27 to 33): the words of a limit, which limits are close, and the connection check's summing line
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { closest, isClose, usageLines } = await import("../src/lib/usageRows.ts");
const { checkSum } = await import("../src/lib/connection.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const now = new Date("2026-12-29T08:00:00Z");
const me = (more = {}) => ({ plan: "basic", paid_plan: "basic", plan_info: { name: "Basic" }, view_as: null, trial: null, live_running: 2, live_limit: 3, is_admin: false, usage: {}, ...more });
const row = (key, used, limit, resets = null) => ({ key, label: key, used, limit, left: limit == null || used == null ? null : Math.max(0, limit - used), resets });
const one = (r, m = me()) => usageLines({ plan: "basic", rows: [r] }, m, now)[0];

test("a limit says what is left and when it starts again, and the paper sessions stand among the rest", () => {
  const lines = usageLines({ plan: "basic", rows: [row("research_ai", 6, 40, "day"), row("backtests", 95, 100, "month"), row("screens", 3, 10)] }, me(), now);
  assert.deepEqual(lines.map((l) => l.key), ["research_ai", "backtests", "screens", "sessions"]);
  assert.equal(lines[0].text, "6 of 40");
  assert.equal(lines[0].line, "34 left, starts again at midnight, India time");
  assert.match(lines[1].line, /^5 left, starts again on 1 Jan/);
  assert.deepEqual(lines.map((l) => l.again), [true, true, false, false]);
  assert.equal(lines[3].text, "2 of 3");
});

test("what lifts a limit is said, never an empty limit", () => {
  assert.equal(one(row("deepdive", 4, null, "month"), me({ usage: { deepdive_plan_limit: 10, lifted_by: "early access" } })).line, "no limit during early access; Basic has 10 a month");
  assert.equal(one(row("research_ai", 9, null, "day"), me({ usage: { ai_reads_cap_for: "admin", ai_reads_plan_limit: 40 } })).line, "40 a day, not enforced for you as an admin");
  assert.equal(one(row("research_ai", 9, null, "day")).line, "no daily cap on Pro");
  assert.equal(one(row("screens", 9, null)).text, "9, no limit");
});

test("close to a limit is from four fifths of it on, the fullest first, and a row with no limit is never among them", () => {
  const lines = usageLines({ plan: "basic", rows: [row("a", 8, 10), row("b", 79, 100), row("c", 5, null), row("d", 10, 10)] }, me({ live_running: 0 }), now);
  assert.deepEqual(closest(lines).map((l) => l.key), ["d", "a", "b", "sessions"]);
  assert.deepEqual(closest(lines).filter(isClose).map((l) => l.key), ["d", "a"]);
});

test("the connection check's line counts what works and names what doesn't", () => {
  const ok = { t: "StratLab server", s: "pass", d: "Fine." }, ai = { t: "AI", s: "warn", d: "One provider is slow." };
  assert.deepEqual(checkSum([ok, ok]), { name: "Everything is working", line: "2 checks, all fine.", ok: true, bad: false });
  assert.deepEqual(checkSum([ok, ok, ai]), { name: "Two of three are working", line: "AI: One provider is slow.", ok: false, bad: false });
  assert.equal(checkSum([{ ...ok, s: "fail" }]).bad, true);
});

test("a card's name, and the names built from it, leave its quiet words out", () => {
  assert.match(read("src/components/kit/Card.tsx"), /node\.type === TitleNote \? "" : textOf/);
});

test("a switch saves the two addresses as they are kept, never what is half typed", () => {
  const s = read("src/components/AlertSettings.tsx"), turn = s.slice(s.indexOf("const change = useKept"), s.indexOf("if (!me) return null")); // (changed on purpose, 31 Dec: whole saves take turns, lib/saves.ts; how they do is checked in unit/saves.test.mjs and e2e/ov-saves.spec.ts)
  assert.match(turn, /telegram_chat_id: kept\.tg \|\| null, alert_email: kept\.email \|\| null/);
  assert.match(s, /\}, \[kept\.tg, kept\.email\]\);/);
});
