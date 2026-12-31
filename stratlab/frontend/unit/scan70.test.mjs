import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// web249, page 70: the trend scan as one picture. The rules are lib/trendScan.ts; which company meets what is the server's (backend/tests/test_scan_grid.py).
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const T = await import("../src/lib/trendScan.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const RULES = ["st_s2", "high52", "golden_cross", "near_low52"], row = (symbol, matches, o = {}) => ({ symbol, name: `${symbol} Ltd`, currency: "INR", price: 100, chg: 1, as_of: "2026-10-27", sector: "Energy", chg_1y: 5, matches, ...o });
const m = (n) => [n, `2026-10-${27 - n}`, `closed ${n}`];
const rows = [row("AAA", { golden_cross: m(4) }, { chg_1y: 30 }), row("BBB", { st_s2: m(0), high52: m(2) }, { signal: "fresh", stage: 2, st_up: true }), row("CCC", {}, { sector: "Banks", stage: 2, st_up: false }), row("DDD", { near_low52: m(0) }, { sector: null, chg_1y: null })];
const view = (o) => ({ ...T.SCAN_PAGE, ...o }), names = (r) => r.map((x) => x.symbol).join(" ");

test("matches only unless every company is asked for; the rule, how long ago, the sector and the words each cut the list", () => {
  assert.equal(names(T.filterRows(rows, view({}))), "AAA BBB DDD");
  assert.equal(names(T.filterRows(rows, view({ show: "all" }))), "AAA BBB CCC DDD");
  assert.equal(names(T.filterRows(rows, view({ show: "two" }))), "BBB");
  assert.equal(names(T.filterRows(rows, view({ scan: "high52" }))), "BBB");
  assert.equal(names(T.filterRows(rows, view({ sec: "Other" }))), "DDD", "a company with no sector is found under Other");
  assert.equal(names(T.filterRows(rows, view({ q: "aaa l" }))), "AAA");
});

test("Held on: the latest close, the last few, or typed sessions, and a match older than that no longer counts", () => {
  assert.deepEqual(Object.keys(T.filterRows(rows, view({ held: "1" })).find((r) => r.symbol === "BBB").matches), ["st_s2"]);
  assert.equal(names(T.filterRows(rows, view({ held: "3" }))), "BBB DDD");
  assert.equal(names(T.filterRows(rows, view({ held: "c:4..6" }))), "AAA");
});

test("the order: by the first rule met, the picked rule first of all; or most rules, newest, the year, the name", () => {
  const on = (o) => names(T.orderRows(T.filterRows(rows, view({ show: "all", ...o })), RULES, view(o)));
  assert.equal(on({}), "BBB AAA DDD CCC");
  assert.equal(on({ ord: "new" }), "BBB DDD AAA CCC");
  assert.equal(on({ ord: "year" }), "AAA BBB CCC DDD");
  assert.equal(on({ ord: "name" }), "AAA BBB CCC DDD");
  assert.equal(on({ ord: "most" }).split(" ")[0], "BBB");
});

test("the counts beside the rules, the dots' colours and the figures under the picture", () => {
  assert.deepEqual(T.countsOf(rows, RULES), { st_s2: 1, high52: 1, golden_cross: 1, near_low52: 1 });
  assert.equal(T.kindOf("golden_cross"), "up"); assert.equal(T.kindOf("near_low52"), "down"); assert.equal(T.kindOf(T.OWN), "blue");
  assert.equal(T.dotTone(rows[1], "high52", "when"), "sand"); assert.equal(T.dotTone(rows[1], "st_s2", "when"), "blue"); assert.equal(T.dotTone(rows[3], "near_low52", "year"), "sand");
  assert.deepEqual(T.toldOf(rows), { any: 3, two: 1, fresh: 1, already: 0, both: 1, stage2: 1 });
  assert.equal(T.toldOf([row("X", { st_s2: m(0) })]).fresh, null, "an older stored run holds no Supertrend days: nothing is made up");
  assert.equal(T.shortRule("Golden cross (50/200)"), "Golden cross");
});

test("a person's own rules are one more line: beside a company's others, or a company of its own", () => {
  const own = (symbol) => ({ symbol, name: symbol, currency: "INR", price: 1, chg: null, as_of: "2026-10-27", days_ago: 0, day: "2026-10-27", detail: "d" });
  const got = T.withOwn(rows, [own("CCC"), own("ZZZ")]);
  assert.deepEqual(got.find((r) => r.symbol === "CCC").matches.custom, [0, "2026-10-27", "d"]); assert.equal(got.length, 5);
  assert.equal(T.withOwn(rows, null), rows);
});

test("the special sessions several rows' averages count are said once, the rows without a mark", () => {
  const b = " (the averages count the exchange's special sessions of 1 Feb 2026, which some price histories leave out)";
  const got = T.saidOnce([row("A", { golden_cross: [0, "x", `crossed above 12.5${b}`] }), row("B", { st_s2: [0, "x", `above 3${b}`] })]);
  assert.equal(got.rows[0].matches.golden_cross[2], "crossed above 12.5"); assert.equal(got.notes.length, 1); assert.match(got.notes[0], /^The averages count/);
});

test("the page: the picture leads, five filters, one filled button, and no advice", () => {
  const p = read("src/pages/TrendScanPage.tsx");
  assert.equal((p.match(/ filled /g) ?? []).length, 1);
  const bar = p.slice(p.indexOf("<FilterBar"), p.indexOf("</FilterBar>")); assert.equal((bar.match(/<Pick /g) ?? []).length + (bar.match(/<FindBox /g) ?? []).length, 5);
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the companies are a card of their own and the rest boxes, picture 96)
  assert.ok(p.indexOf("<RuleGrid") < p.indexOf("<TradeBoxes page")); assert.match(p, /nothing here is investment advice/);
});

test("a match of one's own rules run while the market trades is on the last price so far, beside ready-made ones read after the close", () => {
  const r = row("AAA", { [T.OWN]: m(0), high52: m(0) });
  assert.equal(T.bestMatch(r, T.OWN).id, T.OWN);
  assert.equal(T.bestMatch(row("BBB", { st_s2: m(3), high52: m(1) }), "").id, "high52", "the newest of any when no rule is picked");
  assert.equal(T.bestMatch(row("CCC", {}), ""), null);
  const on = { live: false, own: true };
  assert.equal(T.matchAgo(0, T.OWN, on), "on today's last price");
  assert.equal(T.matchAgo(0, "high52", on), "on the latest close");
  assert.equal(T.matchAgo(0, "high52", { live: true }), "on today's last price");
  assert.equal(T.matchAgo(0, "volume_surge", { live: true, whole: true }), "on the last whole session");
  assert.equal(T.matchAgo(1, T.OWN, on), "1 session before it");
  assert.match(read("src/pages/TrendScanPage.tsx"), /matchAgo\(b\.m\[0\], b\.id, \{ live: out\?\.live, own: own\?\.live/);
});
