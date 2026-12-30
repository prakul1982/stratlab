import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { try { return await n(s, c); } catch (e) { if (s.startsWith(".")) { for (const x of [".ts", ".tsx"]) { try { return await n(s + x, c); } catch {} } } throw e; } }`));
const F = await import("../src/lib/foView.ts");
const T = "2026-12-26", v = (over = {}) => ({ ...F.FO_VIEW, ...over }), none = new Set();
const e = (kind, symbol, date, over = {}) => ({ id: `${kind}:${symbol}:${date}`, kind, symbol, symbols: null, segment: kind === "circular" ? null : "stock", date, text: `${symbol} ${kind}`, upcoming: date >= T, sources: [{ no: "NSE/FAOP/1", subject: "S", url: "https://x.y/z" }], ...over });
const all = [e("entry", "AAA", "2026-12-30"), e("entry", "BBB", "2026-12-30"), e("exit", "CCC", "2027-02-23"), e("lot", "DDD", "2026-10-28", { was: 500, now: 300, sources: [{ no: "", subject: "file", url: "" }] }), e("circular", null, "2026-12-01", { symbols: [], subject: "Trading holidays" }), e("circular", "NIFTY", "2026-12-02")];

test("what is ahead comes first, soonest first, then what has passed, newest first", () => {
  assert.deepEqual(F.inOrder(all, T).map((x) => x.date), ["2026-12-30", "2026-12-30", "2027-02-23", "2026-12-02", "2026-12-01", "2026-10-28"]);
  assert.equal(F.foLine(all, T, (d) => d.slice(5)), "3 changes are still ahead: two shares join on 12-30 and one leaves on 02-23.");
  assert.equal(F.foLine(all.slice(3), T, (d) => d.slice(5)), "No change is still ahead. The last one was on 10-28.");
  assert.deepEqual([F.awayWords(T, T), F.awayWords("2026-12-27", T), F.awayWords("2026-12-30", T), F.awayWords("2026-12-01", T)], ["today", "tomorrow", "in 4 days", ""]);
});
test("each filter keeps what it says, a day pressed in the picture one day only", () => {
  const n = (o, mine = none) => F.keptFo(all, v(o), T, mine).length;
  assert.deepEqual([n({}), n({ kind: "entry" }), n({ when: "ahead" }), n({ when: "past" }), n({ when: "30" }), n({ when: "c:2026-12-30..2026-12-30" }), n({ stock: "CCC" }), n({ stock: "mine" }, new Set(["AAA"]))], [6, 2, 3, 3, 2, 2, 1, 1]);
  assert.deepEqual([n({ seg: "index" }), n({ seg: "none" }), n({ seg: "stock" }), n({ src: "file" }), n({ src: "circular" }), n({ q: "holidays" }), n({ q: "faop/1" })], [1, 1, 4, 1, 5, 1, 5]);
});
test("a row for each kind that has any, a mark a day; by stock the busiest have rows and the rest share one", () => {
  const s = F.spanOfFo(all, T, ""); assert.deepEqual(s, { from: "2026-10-24", to: "2027-03-07" });
  const l = F.dateLanes(all, s, "", ""); assert.deepEqual(l.map((x) => [x.name, x.n, x.marks.length]), [["Joining", 2, 1], ["Leaving", 1, 1], ["Lot size", 1, 1], ["Exchange notice", 2, 2]]);
  assert.deepEqual([l[0].marks[0].names, l[0].marks[0].size, l[0].marks[0].tone], [["AAA", "BBB"], 2, "up"]);
  assert.equal(Math.round(F.dateLanes(all, s, "", "lot")[2].marks[0].size), 40);
  assert.equal(F.dateLanes(all, F.spanOfFo(all, T, "1"), "", "").reduce((n, x) => n + x.n, 0), 2);      // a month has half of it either side of today
  assert.deepEqual(F.dateLanes(all, s, "stock", "").at(-1).name, "No stock named"); assert.deepEqual(F.spanOfFo(all, T, "c:2026-01-01..2026-02-01"), { from: "2026-01-01", to: "2026-02-01" });
});
test("names stand to the right where the next mark leaves room, else to the left, else the circle says how many", () => {
  const m = (day, names) => ({ id: day, day, events: names, names, tone: "up", size: names.length }), X = (d) => Number(d), o = { quiet: false, most: 50 };
  const p = F.placeMarks([m("100", ["AAAA"]), m("300", ["BBBB", "CCCC"]), m("320", ["DDDD"])], X, 500, o);
  assert.deepEqual(p.map((x) => [x.side, x.names.length]), [["right", 1], ["left", 2], ["right", 1]]);
  const q = F.placeMarks([m("100", ["AAAAAAAAAA", "B"]), m("110", ["CCCCCCCCCC", "D"]), m("120", ["E"])], X, 125, { ...o, left: 80 });
  assert.deepEqual(q.map((x) => [x.names.length, x.count]), [[0, 2], [0, 2], [0, 0]]);
  assert.equal(F.placeMarks([m("100", Array.from({ length: 50 }, (_, i) => `S${i}`))], X, 500, o)[0].count, 50);
  assert.deepEqual(F.placeMarks([m("100", ["AAAA"])], X, 500, { ...o, quiet: true })[0].names, []);
});

test("by date: what is still ahead unless days are chosen, a line for each kind and a chip for each name, a lot with its two sizes", () => {
  const e = (id, kind, date, over = {}) => ({ id, kind, date, symbol: null, text: id, upcoming: date >= T, ...over });
  const rows = [e("a", "entry", "2026-12-30", { symbol: "WOCKPHARMA" }), e("b", "entry", "2026-12-30", { symbol: "GROWW" }), e("c", "lot", "2026-12-30", { symbol: "ICICILIFE", was: 925, now: 1100 }), e("d", "exit", "2027-01-25", { symbols: ["POLYCAB", "INOXWIND"] }), e("n", "circular", "2027-01-25"), e("old", "exit", "2026-12-01", { symbol: "GONE" })];
  const days = F.foDays(rows, T, "");
  assert.deepEqual(days.map((d) => [d.date, d.lines.map((l) => [l.kind, l.chips.map((c) => c.name)])]), [["2026-12-30", [["entry", ["WOCKPHARMA", "GROWW"]], ["lot", ["ICICILIFE"]]]], ["2027-01-25", [["exit", ["POLYCAB", "INOXWIND"]], ["circular", []]]]]);
  assert.deepEqual([days[0].lines[1].chips[0].was, days[0].lines[1].chips[0].now], ["925", "1,100"]);
  assert.equal(days.flatMap((d) => d.events).length, 5, "nothing of those days is left out");
  assert.equal(F.foDays(rows, T, "past").flatMap((d) => d.events).length, rows.length, "days chosen by the reader: all that the filter kept");
  assert.deepEqual([F.didWhat("entry", 7), F.didWhat("exit", 1), F.didWhat("lot", 2), F.didWhat("circular", 1)], ["7 shares join F&O", "1 share leaves F&O", "2 lot sizes change", "1 notice"]);
});
