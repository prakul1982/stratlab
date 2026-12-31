// "Custom…" on every choice with fixed steps (Release 241, the owner: "everywhere there should be a custom option … people can input whatever they want to").
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { customHolds, customLabel, filterChips, inCustom, parseCustom, readCustom, withUnit } = await import("../src/components/viz/chips.ts");
const { readInputs, resolveView, TYPED, writeInputs } = await import("../src/lib/viewState.ts");

test("a typed value is one string, read back as it was typed; a broken one is none", () => {
  assert.deepEqual(parseCustom("c:12..48"), { kind: "range", from: 12, to: 48 }); assert.deepEqual(parseCustom("c:-5.5.."), { kind: "range", from: -5.5, to: null });
  assert.deepEqual(parseCustom("c:..48"), { kind: "range", from: null, to: 48 }); assert.deepEqual(parseCustom("c:45"), { kind: "number", n: 45 });
  assert.deepEqual(parseCustom("c:2026-03-03..2026-11-19"), { kind: "dates", from: "2026-03-03", to: "2026-11-19" });
  for (const bad of ["", null, undefined, "1m", "c:", "c:..", "c:48..12", "c:abc", "c:2026-11-19..2026-03-03", "c:2026-13-40..2026-14-01", "c:12..x"]) assert.equal(parseCustom(bad), null, String(bad));
});

test("it says itself in plain words, with its unit", () => {
  const said = [["c:12..48", "%"], ["c:12..", "%"], ["c:..48", "%"], ["c:-5..5", "%"], ["c:500..20000", "₹ cr"], ["c:2000..150000", "$ M"], ["c:45", "days"], ["c:1", "days"], ["c:10..30", "days"], ["c:2.5..", "×"],
    ["c:2026-03-03..2026-11-19"], ["c:2025-12-30..2026-01-02"], ["1m"]].map(([v, u]) => customLabel(v, u));
  assert.deepEqual(said, ["12% to 48%", "12% or more", "up to 48%", "−5% to 5%", "₹500 cr to ₹20,000 cr", "$2,000 M to $150,000 M", "45 days", "1 day", "10 to 30 days", "2.5× or more", "3 Mar to 19 Nov 2026", "30 Dec 2025 to 2 Jan 2026", ""]);
  assert.equal(withUnit(5000), "5,000");
  assert.deepEqual(filterChips([{ label: "1-year change", value: "c:12..48", unit: "%", onRemove() {} }, { label: "Period", value: "c:2026-03-03..2026-11-19", fallback: "1d", onRemove() {} }]).map((c) => `${c.label} ${c.value}`),
    ["1-year change 12% to 48%", "Period 3 Mar to 19 Nov 2026"]);
});

test("what is typed is taken as people write numbers", () => {
  const r = (a, b) => readCustom({ kind: "range" }, a, b).value;
  assert.equal(r("1,000", "₹ 5,000"), "c:1000..5000"); assert.equal(r("−5%", ""), "c:-5.."); assert.equal(r("", ".5"), "c:..0.5"); assert.equal(readCustom({ kind: "days" }, "45").value, "c:45");
});

test("a value the data doesn't hold, or the wrong way round, is explained and never changed", () => {
  const why = (spec, a, b) => readCustom(spec, a, b).problem, pc = { kind: "range", unit: "%", min: -60, max: 90 };
  assert.match(why(pc, "48", "12"), /put the smaller one first/); assert.match(why(pc, "", ""), /at least one/); assert.match(why(pc, "x", ""), /"x" isn't a number/);
  assert.equal(why(pc, "", "120"), "The largest here is 90%: 120% is above it."); assert.equal(why(pc, "-70", ""), "The smallest here is −60%: −70% is below it.");
  assert.match(why({ kind: "days", min: 1, max: 365 }, "4.5"), /whole number/); assert.equal(why({ kind: "days", min: 1, max: 365 }, "400"), "The largest here is 365 days: 400 days is above it.");
  const d = { kind: "dates", min: "2025-11-01", max: "2026-12-24" };
  assert.match(why(d, "2026-03-03", ""), /both days/); assert.match(why(d, "2026-11-19", "2026-03-03"), /earlier day first/); assert.match(why(d, "2026-03-03", "2026-03-03"), /two different/);
  assert.match(why(d, "2024-01-01", "2026-03-03"), /start on 1 Nov 2025/); assert.match(why(d, "2026-03-03", "2027-01-01"), /newest day held is 24 Dec 2026/);
  assert.equal(customHolds(d), "Anything from 1 Nov 2025 to 24 Dec 2026."); assert.equal(customHolds({ kind: "range" }), "");
});

test("a typed range keeps both its ends and drops what has no figure", () => {
  const c = parseCustom("c:12..48");
  assert.deepEqual([11.9, 12, 48, 48.1, null].map((x) => inCustom(c, x)), [false, true, true, false, false]); assert.equal(inCustom(parseCustom("c:..5"), -100), true);
});

test("it survives the address and the device where a choice allows it, and nothing broken does", () => {
  const allowed = { p: ["1d", "1m", TYPED], o: ["a"] }, at = (q, kept = null) => resolveView({ p: "1d", o: "a" }, new URLSearchParams(q), kept, allowed);
  assert.equal(at("p=c:2026-03-03..2026-11-19").p, "c:2026-03-03..2026-11-19"); assert.equal(at("", { p: "c:45" }).p, "c:45");
  assert.equal(at("p=c:9..1").p, "1d"); assert.equal(at("p=c:*").p, "1d"); assert.equal(at("o=c:45").o, "a");
});

test("one of a unit is said as one: 1 company, 1 day", async () => {
  const { withUnit } = await import("../src/components/viz/chips.ts");
  assert.equal(withUnit(1, "companies"), "1 company"); assert.equal(withUnit(1, "days"), "1 day"); assert.equal(withUnit(60, "companies"), "60 companies");
});

test("the figures typed into a sum stand in the address: only the changed ones, and nothing broken comes in", () => {
  const open = { g1: 21.8123456789, rate: 12, after: "growth" }, words = { after: ["growth", "exit"] };
  assert.equal(writeInputs(open, open), "");
  const mine = { ...open, rate: 11.5, after: "exit" };
  assert.equal(writeInputs(open, mine), "rate~11.5_after~exit");
  assert.deepEqual(readInputs(open, "rate~11.5_after~exit", words), mine);
  assert.deepEqual(readInputs(open, "rate~-2.25", words), { ...open, rate: -2.25 });
  for (const bad of [null, "", "rate~x", "rate~", "after~never", "price~3", "toString~1", "rate", "~~_"]) assert.deepEqual(readInputs(open, bad, words), open, String(bad));
});
