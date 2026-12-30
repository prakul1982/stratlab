import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

// Release 241, picture 71: one IPO drawn from the exchange's row and the facts read from its offer document.
const o = await import("../src/lib/ipoOne.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const IPO = { market: "IN", currency: "INR", stage: "upcoming", name: "Conceptia Technologies Limited", open: "2026-12-28", close: "2026-12-30", close_time: "16:00", allotment: "2026-12-31", allotment_expected: true,
  credit: "2027-01-01", listing: "2027-01-04", listing_expected: true, low: 77, high: 81, lot: 1600, min_lots: 2, min_amount: 259200, size: 21.07, fresh: 2601600, face_value: 0.1, anchor_shares: 736000 };
const page = (ipo, facts = {}, more = {}) => ({ ipo: { ...IPO, ...ipo }, facts: { state: "ready", kind: "RHP", ...facts }, documents: [], perf: null, subscription: null, summary: {}, ...more });

test("the strip has the issue's six figures, and once it lists the prices against the issue price", () => {
  // (30 Dec 2026, the approved page: the face value stands under the lot, and the last two figures are the days the bids close and it lists; the anchors' shares are in the terms)
  const f = o.ipoFigures(page(), "2026-12-26");
  assert.deepEqual(f.map((x) => [x.label, x.value]), [["Price band", "₹77 to ₹81"], ["Size of the issue", "₹21.1 cr"], ["Lot", "1,600 shares"], ["Least you can apply for", "₹2,59,200"], ["Closes", "Wed 30 Dec"], ["Lists", "Mon 4 Jan"]]);
  assert.deepEqual([f[2].note, f[4].note, f[5].note], ["face value ₹0.10", "at 4 pm", "expected"]);
  const eve = o.ipoFigures(page({ stage: "open" }), "2026-12-29")[4];
  assert.deepEqual([eve.value, eve.note, eve.due], ["Tomorrow, 4 pm", "Wed 30 Dec", true]);
  assert.equal(o.ipoFigures(page({ stage: "closed" }), "2026-12-31")[4].label, "Bidding closed");
  const listed = o.ipoFigures(page({ stage: "listed", price: 81 }, {}, { perf: { issue_price: 81, listing_price: 90, listing_change_pct: 11.1, latest: 72.9, change_pct: -10, latest_date: "2027-01-08" } }));
  assert.deepEqual(listed.slice(0, 3).map((x) => [x.label, x.tone]), [["Issue price", undefined], ["First trade", "up"], ["Close on 8 Jan", "down"]]);
  // the exchange hasn't given the issue price yet: the band is said, and no change is made up
  const bare = o.ipoFigures(page({ stage: "listed" }, {}, { perf: { issue_price: null, listing_price: 90, latest: 91, latest_date: "2027-01-04" } }));
  assert.equal(bare[0].label, "Price band"); assert.equal(bare[1].note, undefined);
});

// (30 Dec 2026, the approved page: the dates are a row each with how far off they are, no longer a line drawn to scale)
test("the dates are a row each in order, the next one marked, and the hours are said in words", () => {
  const w = o.ipoDays(page().ipo, "2026-12-29");
  assert.deepEqual(w.map((s) => [s.id, s.name, s.done, s.next]), [["open", "Opened", true, false], ["close", "Closes at 4 pm", false, true], ["allotment", "Allotment", false, false], ["credit", "Shares credited", false, false], ["listing", "Lists", false, false]]);
  assert.deepEqual(w.filter((s) => s.expected).map((s) => s.id), ["allotment", "credit", "listing"]);
  assert.equal(o.ipoDays(page().ipo, "2026-12-31")[1].name, "Closed");
  assert.deepEqual(o.ipoDays({ ...IPO, close: undefined, allotment: undefined, credit: undefined, listing: undefined }, "2026-12-26"), []);
  assert.equal(o.hoursText("10.00 a.m. to 5.00 p.m. (Bidding Timings on Issue Closure upto 4:00 P.M.)"), "Bids 10 am to 5 pm, and until 4 pm on the last day");
  assert.equal(o.hoursText("10.00 a.m. to 5.00 p.m."), "Bids 10 am to 5 pm");
  assert.equal(o.nextWords(IPO, "2026-12-26"), "Opens on Monday 28 December");
  assert.equal(o.nextWords(IPO, "2026-12-27"), "Opens tomorrow");
  assert.equal(o.nextWords({ ...IPO, stage: "withdrawn" }, "2026-12-26"), null);
});

test("the owners after the issue add up to the whole, and nothing is drawn from a count the document doesn't give", () => {
  const f = { holding: { page: 79, rows: [], split: { promoter_shares: 3836800, promoter_pct: 54.5, public_shares: 3203200, public_pct: 45.5, page: 79 } }, split: { page: 55, rows: [], before: 7040000, after: 9641600 } };
  const w = o.ownedAfter(page({}, f));
  assert.deepEqual(w.parts.map((p) => [p.key, p.value]), [["own", 3836800], ["rest", 3203200], ["new", 2601600]]);
  assert.ok(Math.abs(w.parts.reduce((n, p) => n + p.pct, 0) - 100) < 0.01);
  assert.equal(w.total, "96,41,600 shares");
  assert.equal(o.ownedAfter(page({}, {})), null);
});

test("shares the owners sell are never drawn as new ones too: an issue that is all a sale has no new part", () => {
  const N = 16191500, split = { page: 70, rows: [{ key: "total", label: "", shares: N }, { key: "ofs", label: "", shares: N }], before: 89675000, after: 89675000 };
  for (const more of [{ ofs: N }, { fresh: N }]) {        // (the second: a row read before the wording was known)
    const w = o.ownedAfter(page({ fresh: undefined, ofs: undefined, ...more }, { split }));
    assert.deepEqual(w.parts.map((p) => [p.key, p.value]), [["own", 89675000 - N], ["sold", N]]);
    assert.equal(w.total, "8,96,75,000 shares");
  }
  assert.equal(o.ownedAfter(page({ fresh: N }, { split: { ...split, after: undefined } })), null);        // the two counts say more than the whole offer: no bar
});

test("the promoters, the sellers and what each paid are one row a person", () => {
  const rows = o.ownerRows({ promoters: ["Asha Rao", "Vikram Rao"], selling: [{ name: "ASHA RAO", kind: "Promoter selling shareholder" }], cost: { page: 48, rows: [{ name: "Asha Rao", shares: 10, cost: 2.5 }, { name: "Hill Fund", role: "Selling shareholder", shares: 4, cost: 0 }] } });
  assert.deepEqual(rows.map((r) => [r.name, r.role, r.sells, r.cost]), [["Asha Rao", "Promoter", true, 2.5], ["Vikram Rao", "Promoter", false, undefined], ["Hill Fund", "Selling shareholder", false, 0]]);
});

test("the button opens the last word on the issue: the final prospectus, else the red herring, else the draft", () => {
  const d = (kind) => ({ kind, label: kind, url: `https://x/${kind}`, source: "SEBI" });
  assert.equal(o.mainDoc([d("DRHP"), d("RHP")]).kind, "RHP");
  assert.equal(o.mainDoc([d("S-1"), d("424B4")]).kind, "424B4");
  assert.equal(o.mainDoc([]), null);
});

test("the bids are drawn against the most sought group, with the line where every share has a bid, in plain names", () => {
  const b = o.bidBars({ rows: [{ sr: "1", label: "Qualified institutional buyers", offered: 3240000, bid: 2530000, times: 0.78 }, { sr: "2.1", label: "Non-institutional, bids over ₹10 lakh", offered: 1620000, bid: 16100000, times: 9.96 },
    { sr: "3", label: "Retail individual investors", offered: 5670000, bid: 10700000, times: 1.88 }, { sr: "4", label: "Employees", offered: 10, bid: 5, times: 0.5 }, { sr: "total", label: "Total", offered: 1, bid: 1, times: 2.84 }] });
  assert.deepEqual(b.rows.map((r) => [r.name, r.tone]), [["Large institutions", "orange"], ["Bids over ₹10 lakh", "up"], ["Small investors", "up"], ["Employees", "orange"]]);
  assert.ok(Math.abs(b.one - 100 / 9.96) < 1e-9); assert.equal(b.rows[1].share, 100); assert.equal(b.rows[0].note, "25.3 lakh for 32.4 lakh");
  assert.equal(o.bidderName("Non-institutional investors"), "Bids over ₹2 lakh");
  // under one time everywhere: the line is the end of the bar, not a bar's
  assert.equal(o.bidBars({ rows: [{ sr: "1", label: "Employees", offered: 10, bid: 5, times: 0.5 }] }).one, 100);
});

test("the page is the picture and the parts under it, with one filled button", () => {
  const s = read("src/pages/IpoPage.tsx"), c = read("src/components/ipo/IpoCard.tsx");
  assert.equal((s.match(/<Behind page="ipo"/g) ?? []).length, 1);
  assert.equal((s.match(/className="btn ipo-doc-btn"/g) ?? []).length, 1);
  assert.equal((s.match(/className="btn"/g) ?? []).length, 0);
  assert.doesNotMatch(c, /className="btn/);
  assert.doesNotMatch(c, /\bstyle=\{\{/);
  for (const id of ["issue", "bids", "listing", "prospectus", "split", "owners", "years", "kpis", "peer-kpis", "peers", "risks", "cases", "words"]) assert.match(s, new RegExp(`row\\("${id}", `), id);
});

test("earnings a share go under their own year, a part year stays apart, and a sale by holders is never called a fresh issue", () => {
  const f = { financials: { unit: "₹ crore", years: ["Mar 2026", "Mar 2025"], rows: [], page: 1 }, eps: { page: 2, rows: [{ period: "Fiscal 2026", basic: 8.29, diluted: 8.1 }, { period: "March 31, 2025", basic: 5, diluted: 5 }, { period: "Six months ended September 30, 2026", basic: 4.45, diluted: 4.45 }] } };
  assert.equal(o.epsOf(f, "Mar 2026").basic, 8.29); assert.equal(o.epsOf(f, "Mar 2025").basic, 5);
  assert.deepEqual(o.otherEps(f).map((x) => x.period), ["Six months ended September 30, 2026"]);
  assert.equal(o.hasSale(page({ fresh: undefined, ofs: 86418887 })), true); assert.equal(o.hasSale(page()), false);
});
