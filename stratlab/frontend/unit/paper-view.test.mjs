/* The paper trading page's picture (lib/paperView): which sessions a filter leaves, what they add up to, and the lines drawn from their days. */
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (s.startsWith(".") && !/\\.[a-z]+$/.test(s)) return next(s + ".ts", c); throw e; }
}`));
const V = await import("../src/lib/paperView.ts");

const row = (id, more = {}) => ({ id, name: id, symbol: id.toUpperCase(), status: "running", kind: "single", market: "IN", currency: "INR", tf: "1d", started_at: "2026-10-01T04:00:00+00:00", stopped_at: null,
  capital: 1000, equity: 1000, pnl: 0, holding: false, trades: 0, wins: 0, charges: 0, open_value: 0, today: 0, days: [], recent: [], hold: [], ...more });
const none = { q: "", show: "", market: "", kind: "", since: "", pos: "", tf: "", ret: "" };
const ids = (rows, f) => V.pickSessions(rows, { ...none, ...f }, "2026-10-28").map((r) => r.id);

test("the running sessions are listed first; with none running the stopped ones are shown", () => {
  const all = [row("a"), row("b", { status: "stopped" }), row("c", { status: "paused" })];
  assert.deepEqual(ids(all, {}).sort(), ["a", "c"]);
  assert.deepEqual(ids(all, { show: "stopped" }), ["b"]);
  assert.equal(ids(all, { show: "all" }).length, 3);
  assert.deepEqual(ids([all[1]], {}), ["b"]);
});

test("each filter keeps its sessions, a typed return and typed dates too", () => {
  const all = [row("a", { pnl: 50, equity: 1050, holding: true }), row("b", { pnl: -100, equity: 900, market: "US", currency: "USD" }), row("c", { started_at: "2026-06-01T04:00:00+00:00", kind: "options" })];
  assert.deepEqual(ids(all, { ret: "up" }), ["a"]);
  assert.deepEqual(ids(all, { ret: "down" }), ["b"]);
  assert.deepEqual(ids(all, { ret: "c:-12..-5" }), ["b"]);
  assert.deepEqual(ids(all, { market: "US" }), ["b"]);
  assert.deepEqual(ids(all, { kind: "options" }), ["c"]);
  assert.deepEqual(ids(all, { pos: "on" }), ["a"]);
  assert.deepEqual(ids(all, { since: "c:2026-05-01..2026-07-01" }), ["c"]);
  assert.deepEqual(ids(all, { q: "B" }), ["b"]);
});

test("sessions add up, and charges are left out when one of them has none to give", () => {
  const t = V.addUp([row("a", { pnl: 50, equity: 1050, holding: true, trades: 3, wins: 2, charges: 5, today: 4 }), row("b", { pnl: -20, equity: 980, trades: 1, charges: 1, today: -9 })]);
  assert.deepEqual([t.capital, t.equity, t.pnl, t.holding, t.trades, t.wins, t.charges, t.today, t.n], [2000, 2030, 30, 1, 4, 2, 6, -5, 2]);
  assert.equal(V.addUp([row("a", { charges: 5 }), row("b", { charges: null })]).charges, null);
});

test("a session counts at the money it started with before it began and at its last value after it stopped; one share held is drawn beside", () => {
  const a = row("a", { days: [["2026-10-05", 1010], ["2026-10-06", 1020], ["2026-10-07", 1030]], hold: [["2026-10-05", 100], ["2026-10-06", 110], ["2026-10-07", 90]] });
  const b = row("b", { days: [["2026-10-06", 990]] });
  const d = V.drawing([a, b]);
  assert.deepEqual(d.at, ["2026-10-05", "2026-10-06", "2026-10-07"]);
  assert.deepEqual(d.total, [2010, 2010, 2020]);
  assert.deepEqual(d.held, [2000, 2100, 1900]);
  assert.equal(d.unheld, 1);
  assert.equal(V.drawing([row("c")]), null);          // no figures: no picture
});

test("the best day, the worst day and the deepest fall are read from the day closes", () => {
  const d = V.daysOf(["2026-10-05", "2026-10-06", "2026-10-07"], [1050, 1000, 1020], 1000);
  assert.deepEqual([d.best, d.worst], [{ date: "2026-10-05", pnl: 50 }, { date: "2026-10-06", pnl: -50 }]);
  assert.equal(d.fall.pnl, -50);
  assert.equal(d.fall.date, "2026-10-06");
  assert.deepEqual(V.daysOf(["2026-10-05"], [1000], 1000), { worst: null, best: null, fall: null });
});

test("a small box draws the session and the share from one start, in percent", () => {
  const b = V.boxOf(row("a", { days: [["2026-10-05", 1000], ["2026-10-06", 1100]], hold: [["2026-10-05", 200], ["2026-10-06", 190]] }));
  assert.deepEqual(b.own.map(Math.round), [0, 10]);
  assert.deepEqual(b.hold.map(Math.round), [0, -5]);
  assert.equal(V.boxOf(row("a")), null);
});
