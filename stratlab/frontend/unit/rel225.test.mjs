// Release 225: the customer review round of 24 Dec 2026.
import assert from "node:assert/strict";
import test from "node:test";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const store = new Map();
globalThis.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) };

test("the companies opened lately: newest first, one row each, eight at most, by account", async () => {
  const { addRecent, readRecent, withRecent, RECENT_MAX } = await import("../src/lib/recent.ts");
  for (const s of ["TCS", "INFY", "ITC", "TCS"]) addRecent("u1", { region: "IN", symbol: s, name: s });
  assert.deepEqual(readRecent("u1").map((x) => x.symbol), ["TCS", "ITC", "INFY"]);
  assert.deepEqual(readRecent("u2"), []);
  let list = [];
  for (let i = 0; i < 20; i++) list = withRecent(list, { region: "US", symbol: `S${i}`, name: "x" });
  assert.equal(list.length, RECENT_MAX);
  store.set("stratlab.recent.co.u3", "{broken");
  assert.deepEqual(readRecent("u3"), []);
});

test("the market picked in Settings comes before the clock's; a zone asked for by name is answered as it is", async () => {
  const { homeRegion, pickedMarket, rememberMarket } = await import("../src/lib/homeMarket.ts");
  assert.equal(homeRegion("America/Chicago"), "US");
  rememberMarket("US");
  assert.equal(pickedMarket(), "US");
  assert.equal(homeRegion(), "US");
  assert.equal(homeRegion("Asia/Kolkata"), "IN");
  rememberMarket(null);
  assert.equal(pickedMarket(), null);
});

test("a search address without a market opens on the reader's own, and one shared by a US reader names its market", async () => {
  const D = await import("../src/lib/docSearch.ts");
  assert.equal(D.readQuery(new URLSearchParams("q=capex"), "US").region, "US");
  assert.equal(D.writeQuery({ ...D.EMPTY, q: "capex" }, "US").toString(), "q=capex&region=IN");
  assert.equal(D.companySearch("IN", "ITC"), "/research/search?region=IN&symbols=ITC");
});

test("the smallest SME bid names its lots; a scrolling list says how many rows it holds; the fold says who sold out", async () => {
  const { minText } = await import("../src/lib/ipoText.ts");
  assert.equal(minText({ min_amount: 266400, min_lots: 2, currency: "INR" }), "₹2,66,400 (2 lots)");
  assert.equal(minText({ min_amount: 14742, min_lots: 1, currency: "INR" }), "₹14,742");
  const { scrollNote } = await import("../src/lib/scrollRows.ts");
  assert.equal(scrollNote(1, 47), "1 of 47 in view. Scroll inside the list for the rest.");
  const { ruleSummary } = await import("../src/lib/funds.ts");
  assert.equal(ruleSummary(50, 48), "Index and arbitrage funds (48 hold it, 2 sold all of it)");
  assert.equal(ruleSummary(14, 14), "Index and arbitrage funds (14)");
});

test("a deal whose two sides are one holder says so, and never the same name twice", async () => {
  const { fromLine } = await import("../src/lib/dealRows.ts");
  assert.equal(fromLine("The Master Trust Bank of Japan, Ltd.", "THE MASTER TRUST BANK OF JAPAN LTD"), "between accounts of the same holder");
  assert.equal(fromLine("Goldman Sachs Fund", "Asha Rao"), "from Asha Rao");
});
