// Mutual funds and Connect by email as approved (30 Dec 2026): what the parts are worked out from, and that the statement inbox is one part on three pages.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { gapWords, heldFor, kinds, kindTints, partsBy, sipMonths, sumHolds } = await import("../src/lib/myFunds.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const fund = (name, sub, broad, value, more = {}) => ({ key: name, name, sub, broad, value, units: 1, invested: value, gain: 0, ...more });
const rows = [fund("A", "Flexi Cap Fund", "Equity", 100), fund("B", "Small Cap Fund", "Equity", 300), fund("C", "Flexi Cap Fund", "Equity", 50), fund("D", "Short Duration Fund", "Debt", 80), fund("E", "Liquid Fund", "Debt", 0, { units: 0 })];

test("a kind of fund has one colour on the page, whatever is picked, and debt is never drawn as shares", () => {
  const all = kindTints(rows), names = kinds(rows).map((k) => k.name);
  assert.deepEqual(names, ["Small Cap Fund", "Flexi Cap Fund", "Short Duration Fund"]);          // the largest first; one no longer held isn't a part
  assert.equal(new Set(names.map(all)).size, 3);
  for (const n of names) assert.equal(kindTints([...rows].reverse())(n), all(n), n);
});
test("the parts add up to the whole", () => {
  for (const by of [(s) => s.sub, (s) => s.broad]) assert.equal(partsBy(rows, by).reduce((a, p) => a + p.value, 0), 530);
});
test("ahead or behind is said in words, and a gap that rounds to nothing is level", () => {
  assert.match(gapWords(2.55).text, /^ahead by 2\.[56] points$/); assert.equal(gapWords(2.55).tint, "green"); assert.match(gapWords(-3.7).text, /^behind by 3\.7 points$/); assert.equal(gapWords(-3.7).tint, "red"); assert.equal(gapWords(-0.04).text, "level");
});
test("the = and + stand only when what was put in and the gain do add up to what the funds are worth", () => {
  const t = { value: 100, invested: 80, gain: 20 };
  assert.equal(sumHolds(t, 0, 0), true); assert.equal(sumHolds(t, 1, 0), false); assert.equal(sumHolds(t, 0, 1), false);
});
test("a SIP's twelve months: paid, missed, or before it began and after it stopped", () => {
  assert.deepEqual(sipMonths([], "2026-10-05"), []);
  const m = sipMonths([{ first: "2026-02-05", last: "2026-09-05", missed: ["2026-05"] }], "2026-10-05");
  assert.deepEqual(m.map((x) => (x.missed ? "m" : x.paid ? "p" : "-")).join(""), "---pppmpppp-".slice(0, 12)); assert.equal(m[0].month, "2025-11"); assert.equal(m.at(-1).month, "2026-10");
  assert.match(heldFor(3213), /^8 years 9 months$/); assert.match(heldFor(40), /month/);
});
test("the statement inbox is one part: Mutual funds, Holdings and Settings share it, and no address is made by opening it", () => {
  const panel = read("src/components/InboxPanel.tsx"), funds = read("src/pages/money/MutualFundsPage.tsx"), hold = read("src/pages/HoldingsPage.tsx"), set = read("src/components/ConnectedAccounts.tsx");
  for (const [src, what] of [[funds, "funds"], [hold, "holdings"]]) { assert.match(src, /<InboxButton box=\{box\} open=\{mail\} onOpen=\{setMail\} \/>/); assert.match(src, new RegExp(`<InboxPanel box=\\{box\\} set=\\{setBox\\} what="${what}" />`)); }
  assert.match(set, /useInboxDo<Conn>\(/);
  for (const src of [funds, hold, set]) assert.doesNotMatch(src, /"\/connect\/inbox/, "the inbox is changed from one place");
  assert.doesNotMatch(panel.match(/export function useInbox\([\s\S]*?\n\}/)[0], /method: "POST"/);
});
