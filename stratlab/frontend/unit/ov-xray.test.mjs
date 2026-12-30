import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// The X-ray as approved (29 Dec 2026): any index to compare with, one PDF of the whole page, and one name for one figure.
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const X = await import("../src/lib/xrayPage.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8"), V = X.XRAY_VIEW;

test("the list of indices is the server's own: the same keys, names and groups, in the same order", () => {
  const py = read("../backend/app/xray.py"), block = py.slice(py.indexOf("CHOICES"));
  for (const o of [...X.XRAY_VS.IN, ...X.XRAY_VS.US]) { assert.ok(block.includes(`"${o.value}"`), o.value); assert.ok(block.includes(`"${o.group}"`), o.group); }
  assert.deepEqual([X.XRAY_VS.IN.length, X.XRAY_VS.US.length], [14, 3]);
  assert.deepEqual(X.XRAY_ALLOWED.xv, [...X.XRAY_VS.IN, ...X.XRAY_VS.US].map((o) => o.value));
});

test("ticking: the usual ones when nothing is picked, never none, and the one compared with stays in the list", () => {
  assert.deepEqual(X.pickedOf(V, "IN"), ["nifty50", "nifty500"]);
  assert.deepEqual(X.pickedOf(V, "US"), ["sp500"]);
  const gold = X.toggledVs(V, "gold");
  assert.equal(gold.xi, "nifty50.nifty500.gold.sp500");
  assert.equal(X.toggledVs({ ...V, ...gold }, "gold").xi, "", "back to the usual ones, back to a clean address");
  assert.deepEqual(X.toggledVs(V, "sp500"), {}, "the last one of a market stays");
  const off = X.toggledVs(V, "nifty50"); assert.equal(off.xv, "nifty500"); assert.deepEqual(X.pickedOf({ ...V, ...off }, "IN"), ["nifty500"]);
  assert.ok(X.pickedOf({ ...V, xv: "metal" }, "IN").includes("metal"));
});

test("the addresses carry what is picked, and nothing when it is the usual", () => {
  assert.equal(X.xrayQuery(V), "/holdings/xray");
  const v = { ...V, xi: "nifty50.fd.sp500", xr: "6.5" };
  assert.equal(decodeURIComponent(X.xrayQuery(v)), "/holdings/xray?vs=nifty50,fd,sp500&fd=6.5");
  assert.equal(decodeURIComponent(X.lineQuery(v, "IN", null)), "/holdings/xray/line?vs=nifty50,fd&fd=6.5");
  const pdf = new URLSearchParams(X.pdfQuery({ ...v, xf: "no" }, "IN", { from: "2026-01-05", to: "" }, "fd").split("?")[1]);
  assert.deepEqual([pdf.get("vs"), pdf.get("fd"), pdf.get("main"), pdf.get("funds"), pdf.get("start")], ["nifty50,fd,sp500", "6.5", "fd", "false", "2026-01-05"]);
});

test("words: gold and a deposit are not \"the\" something; a rate that is none falls back", () => {
  assert.deepEqual(["nifty50", "gold", "fd"].map((k) => X.sameMoney(k, "6.5")), ["Same money in the NIFTY 50", "Same money in gold", "Same money in a fixed deposit at 6.5%"]);
  assert.deepEqual(["7", "0", "21", "x", "6.456"].map(X.fdRate), [7, 7, 7, 7, 6.46]);
});

test("a bar holds five parts and the others, adding up to the whole", () => {
  const rows = [30, 20, 15, 10, 9, 8, 5, 3].map((pct, i) => ({ name: `S${i}`, pct })), got = X.barOf(rows);
  assert.equal(got.length, 6); assert.equal(got[5].name, "3 others"); assert.equal(got.reduce((a, r) => a + r.pct, 0), 100);
  assert.equal(X.barOf(rows.slice(0, 6)).length, 6, "one more is named, not \"1 other\"");
});

test("two circles share as much of their area as the funds do", () => {
  const lens = (d) => (2 * Math.acos(d / 2) - (d / 2) * Math.sqrt(4 - d * d)) / Math.PI;
  for (const p of [0, 12.4, 31, 75, 100]) assert.ok(Math.abs(lens(X.apartFor(p)) * 100 - p) < 0.01, String(p));
});

test("one name for one figure: each fall says what it covers; the report has one place", () => {
  const tab = read("src/pages/XrayTab.tsx"), parts = read("src/pages/XrayParts.tsx"), page = read("src/pages/HoldingsPage.tsx");
  assert.equal((tab.match(/label: "Deepest fall as held"/g) ?? []).length, 1); assert.match(readFileSync(new URL("../../backend/app/xray_pdf.py", import.meta.url), "utf8"), /\("Deepest fall as held",/);          // and its PDF
  assert.doesNotMatch(parts.replace(/\/\*[\s\S]*?\*\//g, ""), /Deepest fall/);
  assert.match(parts, /label: "Largest fall at today's shares"/);
  assert.match(tab, /Download PDF/); assert.doesNotMatch(page, /<Download size=\{16\} \/>Report/);
});
