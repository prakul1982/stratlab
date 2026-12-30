import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// web246, page 56: how far each price has to move before its alert fires. The rules are lib/alertPage.ts, the way the check itself works them out (backend stock_alerts.evaluate);
// the stored closes and ranges are the server's (backend/tests/test_alert_levels.py).
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const A = await import("../src/lib/alertPage.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const days = Array.from({ length: 60 }, (_, i) => new Date(Date.UTC(2026, 7, 1) + i * 86_400_000).toISOString().slice(0, 10));      // to 29 Sep 2026
const LV = { IN: { days, closes: { AAA: days.map((_, i) => (i % 2 ? 102 : 100)) }, facts: { AAA: { name: "Aaa Ltd", stage: 2, high52: 130, low52: 80 } } } };
let n = 0;
const al = (o) => ({ id: `x${++n}`, region: "IN", symbol: "AAA", kind: "price", op: "above", value: 110, period: null, repeat: false, note: null, status: "active", created_at: `2026-10-0${n % 9 + 1}T04:00:00+00:00`, triggered_at: null, fired: 0, last_text: null, text: "Price crosses above ₹110", ...o });
const q = { price: 100, change_pct: 0, at: "2026-09-30T05:00:00+00:00" }, line = (o, quote = q) => A.lineOf(al(o), LV, quote);
const r1 = (x) => Math.round(x * 100) / 100;

test("a price level: the distance from the price now, and one already past it says so", () => {
  const x = line({});
  assert.deepEqual([x.name, x.price, x.level, r1(x.go), x.past], ["Aaa Ltd", 100, 110, 10, false]);
  assert.equal(line({ op: "above", value: 90 }).past, true, "it has to come back under and cross again");
  assert.equal(line({ op: "below", value: 90 }).past, false);
  assert.equal(A.lineOf(al({}), null, null).go, null, "nothing read yet: no distance, never a zero");
});

test("an average is worked out as the check does: the stored closes with the price now as today's", () => {
  assert.deepEqual(A.seriesWith(["2026-09-28", "2026-09-29"], [100, 102], { price: 104, at: "2026-09-29T06:00:00+00:00" }, "Asia/Kolkata"), [100, 104], "in place of today's close when it is held");
  assert.deepEqual(A.seriesWith(["2026-09-28", "2026-09-29"], [100, null], { price: 104, at: "2026-09-29T06:00:00+00:00" }, "Asia/Kolkata"), [100, 104]);
  assert.deepEqual(A.seriesWith(["2026-09-28", "2026-09-29"], [100, 102], { price: 99, at: "2026-09-25" }, "Asia/Kolkata"), [100, 102], "a price older than the closes changes nothing");
  const x = line({ kind: "ma", op: "above", value: null, period: 20 });
  assert.equal(r1(x.level), r1((9 * 100 + 10 * 102 + 100) / 20));
  assert.equal(x.what, "20-day average");
  assert.equal(line({ kind: "ma", op: "above", value: null, period: 200 }).level, null, "too few closes: no level");
});

test("a day's move is measured from the previous close, either way takes the nearer side; the 52-week levels are the company page's", () => {
  const up = { price: 102, change_pct: 2, at: q.at };
  assert.deepEqual([r1(line({ kind: "move", op: "up", value: 5 }, up).level), r1(line({ kind: "move", op: "down", value: 5 }, up).level), r1(line({ kind: "move", op: "either", value: 5 }, up).level)], [105, 95, 105]);
  assert.equal(line({ kind: "move", op: "up", value: 2 }, up).past, true);
  assert.deepEqual([line({ kind: "high52", op: null, value: null }).level, line({ kind: "low52", op: null, value: null }).level], [130, 80]);
});

test("what has no price level has no distance: RSI and the stage say where they stand, a filing says nothing", () => {
  const x = line({ kind: "rsi", op: "below", value: 30 });
  assert.equal(x.go, null);
  assert.match(x.now, /^RSI \d+\.\d now, \d+\.\d to go$/);
  assert.equal(line({ kind: "stage", op: null, value: 0 }).now, "Stage 2 now");
  assert.deepEqual([line({ kind: "deal", op: null, value: null }).now, line({ kind: "deal", op: null, value: null }).go], [null, null]);
});

test("in usual days: the distance over the stock's own average day", () => {
  assert.equal(A.usualDay([100, 101]), null);
  const x = line({});
  assert.ok(x.days > 4.9 && x.days < 5.2, String(x.days));                             // 10% away, about 2% a day
  assert.equal(A.daysText({ ...x, days: 0.4 }), "Under a usual day");
});

const rows = [line({ value: 101 }), line({ op: "below", value: 95, symbol: "BBB", text: "Price crosses below ₹95", note: "buy" }), line({ value: 99 }), line({ kind: "deal", op: null, value: null }), line({ value: 400, repeat: true })];
test("closest first: the ones still on their way, then those past their level, then the ones with none", () => {
  assert.deepEqual(A.sortAlerts(rows, "near").map((r) => r.a.value), [101, 400, 99, null].toSpliced(1, 0, 95).filter((x, i, a) => a.indexOf(x) === i));
  assert.deepEqual(A.sortAlerts(rows, "go").map((r) => r.a.value).at(-1), null);
  assert.deepEqual(A.sortAlerts(rows, "-go").map((r) => r.a.value).at(-1), null, "blanks last either way");
  assert.deepEqual(["go", A.nextAlertSort("go", "go"), A.nextAlertSort("-go", "go")], ["go", "-go", "near"]);
  assert.deepEqual(A.closestOf(rows), { symbol: "AAA", go: "1.0%" });      // (changed on purpose, the redesign, picture 103, 30 Dec 2026: a figure of its own, not a sentence)
  assert.deepEqual([0, -3, 7.5, 40].map((go) => A.nearShare({ go, past: false })), [1, 0.8, 0.5, 0.02], "a bar is full at the level and all but empty 15% away");
  assert.deepEqual([A.nearShare({ go: 1, past: true }), A.nearShare({ go: null, past: false })], [null, null]);
});

test("the filters: a distance never lets in an alert with no level, any number or two days of your own", () => {
  const left = (v) => A.filterAlerts(rows, { ...A.ALERT_VIEW, ...v }, "2026-10-08").map((r) => r.a.value);
  assert.deepEqual(left({ in: "1" }), [101, 99]);
  assert.deepEqual([left({ kind: "deal" }), left({ stock: "BBB" }), left({ rep: "yes" }), left({ q: "buy" }), left({ mkt: "US" })], [[null], [95], [400], [95], []]);
  assert.deepEqual([left({ in: "c:6" }), left({ in: "c:4" })], [[101, 95, 99], [101, 99]]);
  assert.equal(left({ set: "c:2026-10-01..2026-10-09" }).length, 5);
  assert.equal(left({ set: "c:2025-01-01..2025-01-09" }).length, 0);
});

test("the picture: the closest so many in groups, one far away cut at the edge, not the scale of them all", () => {
  const d = A.drawnAlerts(rows, { ...A.ALERT_VIEW, group: "way", draw: "c:3" });
  assert.deepEqual([d.of, d.none, d.groups.map((g) => [g.name, g.rows.length])], [4, 1, [["Has to rise", 2], ["Has to fall", 1]]]);
  assert.equal(A.edgeOf([1, -5, 300]), 15);
  assert.equal(A.edgeOf([1, -2]), undefined);
  assert.deepEqual([A.isNear(rows[0], "3"), A.isNear(rows[2], "3"), A.isNear(rows[3], "3")], [true, false, false], "one past its level isn't about to fire");
});

test("nothing on the page today is lost, and every filter of a number or a date takes one of your own", () => {
  const p = read("src/pages/AlertsPage.tsx"), pic = read("src/components/AlertPicture.tsx");
  for (const x of [/Where alerts go and what to send/, /Clear the list/, /<Box title="Fired today"/, /<Box title="Fired earlier"/, /No alerts on/, /At most a few messages an hour/, /ruleLine\(l\)/, /Repeats<\/Badge>/, /Open notebook/, /Saving turns it back on\./]) assert.match(p, x);
  assert.match(p, /label="To go"[^\n]*custom=\{\{ kind: "number"/);
  assert.match(p, /label="Set" value[^\n]*custom=\{\{ kind: "dates"/);
  for (const l of ["Colour by", "Draw"]) assert.match(pic, new RegExp(`label="${l}"[^\\n]*custom=\\{\\{`));
  assert.doesNotMatch(p + pic, /style=\{\{|confirm\(/);
});
