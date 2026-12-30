import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// web246, page 75: the X-ray of your holdings: the shares against the same money in the index, how much the largest few carry, and everything the tab had.
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const X = await import("../src/lib/xrayPage.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const V = X.XRAY_VIEW;

test("the address the picture reads says only what is picked", () => {
  assert.equal(X.lineQuery(V, "IN", null), "/holdings/xray/line");
  assert.equal(X.lineQuery({ ...V, xa: "files", xf: "no", xd: "no" }, "IN", { from: "2026-01-05", to: "" }), "/holdings/xray/line?acct=&funds=false&divs=false&start=2026-01-05");
  assert.equal(X.lineQuery({ ...V, xa: "ibkr", xf: "no", xd: "no" }, "US", null), "/holdings/xray/line?market=US&acct=ibkr", "funds and stored dividends are India's");
});

const row = (symbol, pnl_pct, o = {}) => ({ symbol, name: symbol, sector: "", qty: 1, avg: 1, price: 1, value: 1, invested: 1, pnl: 1, pnl_pct, day: 0, day_pct: 0, ...o });
test("accounts of one market, and the best and worst since bought", () => {
  const rows = [row("A", 5, { via: "kite" }), row("B", 9), row("U", 1, { market: "US", via: "ibkr" })];
  assert.deepEqual(X.accountsOf(rows, "IN"), [{ value: "all", label: "All" }, { value: "files", label: "Files and typed in" }, { value: "kite", label: "Zerodha" }]);
  assert.deepEqual(X.accountsOf(rows, "US").map((a) => a.value), ["all", "ibkr"]);
  assert.deepEqual(X.bestAndWorst(["a", "b", "c", "d", "e"].map((s, i) => row(s, i * 10 - 20))).map((r) => r.symbol), ["e", "d", "b", "a"]);
  assert.deepEqual(X.bestAndWorst([row("a", null), row("b", 1), row("c", 2)]).map((r) => r.symbol), ["c", "b"]);
});

const D = { days: ["2026-01-05", "2026-02-02", "2026-03-02"], value: [1000, 1200, 900], put_in: [1000, 1000, 0], index: [{ key: "nifty50", name: "NIFTY 50", values: [1000, 1100, 950.5] }] };
test("value, gain and gain in percent of the same money, for the shares and the index", () => {
  assert.deepEqual(X.drawn(D, "value", "nifty50"), { mine: [1000, 1200, 900], other: [1000, 1100, 950.5] });
  assert.deepEqual(X.drawn(D, "gain", "nifty50"), { mine: [0, 200, 900], other: [0, 100, 950.5] });
  assert.deepEqual(X.drawn(D, "pct", "nifty50").mine.map((v) => v && Math.round(v)), [0, 20, null], "no percent of nothing");
  assert.equal(X.drawn(D, "value", "sp500").other, null);
  assert.deepEqual(X.aheadOf(D, "nifty50"), [0, 100, -50.5]);
});

test("every part the tab had is under the picture, the falls stay the Pro plan's, and the figures are the server's", () => {
  // (changed on purpose, 30 Dec 2026: the parts under the picture are in their own file; sectors, size, kinds and themes are bars of "What it is made of")
  const p = read("src/pages/XrayTab.tsx"), parts = read("src/pages/XrayParts.tsx"), t = read("src/pages/XrayThemes.tsx");
  for (const id of ["x-return", "x-largest", "x-sectors", "x-size", "x-funds", "x-kinds", "x-overlap", "x-falls", "x-themes", "x-made"]) assert.ok(parts.includes(`"${id}"`), id);
  assert.doesNotMatch(parts, /xirr\(|style=\{\{/);
  for (const id of ["x-checks", "x-changes"]) assert.ok(t.includes(`"${id}"`), id);
  assert.match(p, /strip = pro \? f\.xu : f\.xu === "best" \? "ahead" : f\.xu/);
  assert.match(p, /your drawdown history are on the \{x\.plan_pro\} plan/);
  assert.doesNotMatch(p, /xirr\(|style=\{\{/);
});
