// rel217 (the owner, 24 Dec: "make a option of basic dcf and complex dcf"): the page's calculator gives the Excel model's answers. The figures are
// the workbook's own, written by backend/tests/company_engine/test_rel217_dcf_sheets.py from the golden companies (four Indian, one US).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const SHARED = JSON.parse(readFileSync(new URL("./fixtures/rel217-dcf.json", import.meta.url), "utf8"));
const near = (a, b, what, rel = 1e-6) => assert.ok(a != null && Math.abs(a - b) <= Math.abs(b) * rel + 1e-9, `${what}: ${a} is not ${b}`);

for (const [slug, w] of Object.entries(SHARED)) {
  test(`${slug}: basic and full open where the workbook opens, on today's price`, async () => {
    const D = await import("../src/lib/dcf.ts"), F = await import("../src/lib/dcf.ts");
    const o = D.opening(w.facts);
    near(o.inputs.margin / 100, w.basic.margin, "margin"); near(D.dcf(o.inputs).share, w.basic.share, "basic share");
    assert.equal(o.priced, w.basic.growth != null);
    if (o.priced) near(o.inputs.g1 / 100, w.basic.growth, "basic growth");
    const u = F.fullOpening(w.facts), s = w.full.start;
    for (const k of ["margin", "dep", "tax", "capex", "capexEnd", "wc", "kd"]) near(u.inputs[k] / 100, s[k], k);
    near(F.rates(u.inputs).rate / 100, w.full.rate, "rate"); near(F.full(u.inputs).share, w.full.share, "full share");
    assert.equal(u.priced, w.full.growth != null);
    if (u.priced) { near(u.inputs.g1 / 100, w.full.growth, "full growth"); near(F.full(u.inputs).share, w.facts.price, "price"); }
  });
  test(`${slug}: the reader's own inputs give the workbook's answer, by either ending`, async () => {
    const F = await import("../src/lib/dcf.ts");
    const own = { ...F.fullOpening(w.facts).inputs, g1: 12, g2: 7 };
    const a = F.full(own);
    near(a.share, w.full.own.share, "share"); near(a.ten, w.full.own.ten, "ten years"); near(a.tail, w.full.own.tail, "after");
    near(F.fullAround(own).cells[0][0], w.full.corner, "the table's corner"); near(F.fullAround(own).cells[2][1], a.share, "the table's middle");
    const b = F.full({ ...own, after: "exit", multiple: 14, timing: "mid" });
    near(b.share, w.full.exit.share, "exit share"); near(b.tail, w.full.exit.tail, "exit");
  });
}

test("a line that isn't stored has a round stand-in, said so, and years with a gap don't follow each other", async () => {
  const D = await import("../src/lib/dcf.ts"), F = await import("../src/lib/dcf.ts");
  const f = SHARED.maruti.facts, bare = { ...f, years: f.years.map((y) => ({ year: y.year, sales: y.sales, fcf: null })), debt: null, cash: null };
  const u = F.fullOpening(bare);
  assert.deepEqual([u.inputs.margin, u.inputs.dep, u.inputs.tax, u.inputs.capex, u.inputs.wc, u.inputs.kd], [13, 3, 25, 3.6, 5, 9]);
  assert.match(u.from.margin, /isn't stored/);
  assert.equal(D.opening(bare).inputs.margin, 5); assert.match(D.opening(bare).marginFrom, /isn't stored/);
  const loss = F.fullOpening({ ...f, years: f.years.map((y) => ({ ...y, op: -Math.abs(y.op) })) });
  assert.match(loss.from.margin, /below nil/); assert.ok(Number.isFinite(F.full(loss.inputs).share));
  assert.deepEqual(F.runOfYears([{ year: "Dec 2011" }, { year: "Dec 2012" }, { year: "Dec 2024" }, { year: "Dec 2025" }]).map((y) => y.year), ["Dec 2024", "Dec 2025"]);
  assert.equal(F.full({ ...u.inputs, forever: 20 }), null);                      // the rate must be above the growth for good
  assert.ok(F.full({ ...u.inputs, forever: 20, after: "exit" }).share > 0);      // unless a multiple ends the sum
});

test("the page and the Excel model start from the same round numbers", async () => {
  const F = await import("../src/lib/dcf.ts"), wb = read("../backend/app/company_engine/docs/workbook_dcf.py");
  assert.match(wb, /"IN": \{"rf": 0\.065, "beta": 1\.0, "erp": 0\.055, "debt": 0\.09, "tax": 0\.25, "debt_in": \(0\.04, 0\.14\)\}/);
  assert.match(wb, /"US": \{"rf": 0\.045, "beta": 1\.0, "erp": 0\.05, "debt": 0\.055, "tax": 0\.21, "debt_in": \(0\.02, 0\.10\)\}/);
  assert.deepEqual([F.RATES.IN.rf, F.RATES.IN.erp, F.RATES.US.rf, F.RATES.US.erp, F.SETTLED], [6.5, 5.5, 4.5, 5, 1.2]);
  const card = read("src/components/company/DcfCard.tsx");
  assert.match(card, /<Pick label="Sum"/);      // (web246: a pick in the row of filters)
  assert.doesNotMatch(card, /undervalued|overvalued|cheap|expensive|fair value/i);
});
