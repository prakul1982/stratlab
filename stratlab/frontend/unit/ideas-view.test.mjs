import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { try { return await n(s, c); } catch (e) { if (s.startsWith(".")) { for (const x of [".ts", ".tsx"]) { try { return await n(s + x, c); } catch {} } } throw e; } }`));
const { aheadOf, drawnRun, ideaOf, ideasLine, IDEAS_VIEW, passedOf, pickIdeas, together } = await import("../src/lib/ideasView.ts");

const T = ["2025-10-01", "2026-01-01", "2026-04-01", "2026-07-01", "2026-10-01"];
const run = (over = {}) => ({ v: 1, t: T, own: [0, 10, 5, 20, 15], hold: [0, -10, 0, 10, 30], split: 3, ret: 15, buy_hold_ret: 30, n: 3, win: 66.7, mdd: 4.5, buy_hold_mdd: 10, checks: [{ id: "unseen", status: "pass" }, { id: "sample", status: "fail" }], ...over });
const item = (id, over = {}) => ({ id, name: `Idea ${id}`, question: "", pinned: false, tf: "1d", updated_at: "2026-10-28T00:00:00Z", instrument: { market: "IN", symbol: "TCS" }, summary: { experiments: 1, last_verdict: "mixed" }, ...over });
const f = (over = {}) => ({ ...IDEAS_VIEW, ...over });
const RUNS = { a: run(), b: run({ ret: 60, buy_hold_ret: 20, mdd: 12 }), c: run({ ret: -5, buy_hold_ret: -20, mdd: 2 }) };
const all = [item("a"), item("b", { folder: "Dips", instrument: { market: "US", symbol: "AAPL" }, summary: { experiments: 2, last_verdict: "edge" } }), item("c", { pinned: true, question: "Idea c" }), item("d", { summary: { experiments: 0 }, tf: "15m" })].map((n) => ideaOf(n, RUNS));
const ids = (over) => pickIdeas(all, f(over)).map((x) => x.id).join("");

test("the pinned come first in every order, and each filter keeps what it says", () => {
  assert.equal(ids({}), "cabd"); assert.equal(ids({ sort: "ret" }), "cbad"); assert.equal(ids({ sort: "verdict" }), "cbad"); assert.equal(ids({ sort: "fall" }), "cabd");
  assert.equal(ids({ verdict: "ahead" }), "cb"); assert.equal(ids({ verdict: "behind" }), "a"); assert.equal(ids({ verdict: "none" }), "d"); assert.equal(ids({ verdict: "edge" }), "b");
  assert.equal(ids({ market: "US" }), "b"); assert.equal(ids({ tf: "15m" }), "d"); assert.equal(ids({ folder: "Dips" }), "b"); assert.equal(ids({ folder: "-" }), "cad"); assert.equal(ids({ q: "aapl" }), "b");
});

test("an idea's words and sums: a question that only repeats the name is left out, an untested or older run has no figures", () => {
  assert.equal(all[2].question, ""); assert.equal(aheadOf(all[0]), -15); assert.equal(passedOf(all[0]), 1); assert.equal(aheadOf(all[3]), null); assert.equal(passedOf(all[3]), null);
  assert.equal(ideaOf(item("a", { summary: { experiments: 1, last_legacy: true } }), RUNS).run, null);
});

test("a cut period starts both lines with the same money again, and the tint stays where the unseen part begins", () => {
  assert.deepEqual(drawnRun(run(), f()), { t: T, own: run().own.map((v) => ((1 + v / 100) / 1 - 1) * 100), hold: run().hold.map((v) => ((1 + v / 100) / 1 - 1) * 100), shade: 3 });
  const cut = drawnRun(run(), f({ period: "c:2026-01-01..2026-07-31" }));
  assert.deepEqual([cut.t, cut.own.map(Math.round), cut.hold.map(Math.round), cut.shade], [T.slice(1, 4), [0, -5, 9], [0, 11, 22], null]);
  assert.deepEqual(drawnRun(run(), f({ start: "unseen" })).t, T.slice(3)); assert.equal(drawnRun(run(), f({ start: "unseen" })).shade, null);
  assert.deepEqual(drawnRun(run(), f({ draw: "gap" })).own.map(Math.round), [0, 20, 5, 10, -15]); assert.equal(drawnRun(run(), f({ draw: "gap" })).hold, null);
  assert.deepEqual(drawnRun(run(), f({ draw: "fall" })).own.map(Math.round), [0, 0, -5, 0, -4]);
  assert.equal(drawnRun(run(), f({ period: "c:2020-01-01..2020-06-01" })), null);
});

test("two ideas are drawn over the days both were tested on, each from the same money; none when they share no days", () => {
  const b = run({ t: ["2026-01-01", "2026-07-01", "2026-12-01"], own: [0, 50, 80], hold: [0, 0, 0] }), d = together(run(), b);
  assert.deepEqual([d.t, d.a.map(Math.round), d.b.map(Math.round)], [T.slice(1), [0, -5, 9, 5], [0, 0, 50, 50]]);
  assert.equal(together(run(), run({ t: ["2020-01-01", "2020-02-01"], own: [0, 1], hold: [0, 1] })), null);
});

test("the line under the title counts what was tested and what beat holding, in words", () => {
  assert.equal(ideasLine(all, true), "Three ideas tested. Two of them beat buying and holding.");
  assert.equal(ideasLine(all, false), "Three ideas tested. Reading how each did against buying and holding.");
  assert.equal(ideasLine([all[0]], true), "One idea tested. It has not beaten buying and holding yet."); assert.equal(ideasLine([all[3]], true), "One idea written down, none tested yet.");
  assert.equal(ideasLine([all[1], all[2]], true), "Two ideas tested. Both beat buying and holding.");
});

test("what one press can do for an idea not tested yet: run it on its instrument or group, pick one first, or open it for an uploaded file", () => {
  const on = (instrument) => ideaOf(item("x", { instrument, summary: { experiments: 0 } }), {}).on;
  assert.equal(on({ market: "IN", symbol: "TCS" }), "list"); assert.equal(on(null), ""); assert.equal(on({ id: "GROUP:nifty50", symbol: "Nifty 50 (50)", market: "IN" }), "list"); assert.equal(on({ market: "CSV", symbol: "mine" }), "upload");
});

test("the first test's length is the same from the list and on the notebook's page: five years of daily candles, or all there is", async () => {
  const { firstPeriod } = await import("../src/lib/testPeriods.ts");
  assert.equal(firstPeriod("1d", 3650), 1825); assert.equal(firstPeriod("1d", 730), 730); assert.equal(firstPeriod("1h", 730), 90); assert.equal(firstPeriod("5m", 15), 15);
});
