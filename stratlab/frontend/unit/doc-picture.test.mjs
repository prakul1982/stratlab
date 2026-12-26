// Where a search's words stand (web246, the owner's pick 51): the periods, their colours, who says them and in which sectors, and the dates of the search.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
const P = await import("../src/lib/docPicture.ts");

const KINDS = [{ id: "t", label: "Call transcripts" }, { id: "p", label: "Investor presentations" }];
const pic = { companies: [["AAA", "Aaa Ltd"], ["BBB", "Bbb Ltd"]], sectors: ["Banks", "Energy"], places: 9,
  docs: [["2025-11-20", "t", 0, 0, 2], ["2026-05-01", "p", 1, 1, 1], ["2026-05-09", "t", 1, 1, 4], ["2026-10-02", "t", -1, 0, 2]] };

test("a column a quarter from the first document to the last, the empty ones too, stacked by kind", () => {
  const t = P.timeline(pic, { show: "quarter", tint: "kind", count: "places" }, KINDS);
  assert.deepEqual(t.cols.map((c) => [c.name, c.n]), [["Oct ’25", 2], ["Jan ’26", 0], ["Apr ’26", 5], ["Jul ’26", 0], ["Oct ’26", 2]]);
  assert.equal(t.cols[2].full, "Apr to Jun 2026");
  assert.deepEqual(t.parts.map((p) => [p.name, p.n, p.tone]), [["Call transcripts", 8, "blue"], ["Investor presentations", 1, "ink"]]);
  assert.deepEqual(P.timeline(pic, { show: "year", tint: "kind", count: "documents" }, KINDS).cols.map((c) => [c.name, c.n]), [["2025", 1], ["2026", 3]]);
  assert.equal(P.timeline(pic, { show: "month", tint: "kind", count: "places" }, KINDS).cols.length, 12);
  assert.deepEqual(P.timeline({ ...pic, docs: [] }, P.DOC_VIEW, KINDS).cols, []);
});

test("more months than can be read apart are drawn by quarter", () => {
  const long = { ...pic, docs: [["2020-01-05", "t", 0, 0, 1], ...pic.docs] };
  assert.equal(P.timeline(long, { show: "month", tint: "kind", count: "places" }, KINDS).show, "quarter");
});

test("the largest sectors have a colour each and the rest are one part, so the parts always add up to the column", () => {
  const sectors = ["A", "B", "C", "D", "E", "F"], many = { companies: [["AAA", "Aaa"]], sectors, places: 21, docs: sectors.map((_, i) => ["2026-05-01", "t", i, 0, i + 1]) };
  const t = P.timeline(many, { show: "quarter", tint: "sector", count: "places" }, KINDS);
  assert.deepEqual(t.parts.map((p) => p.name), ["F", "E", "D", "3 other sectors"]);
  assert.equal(t.cols[0].parts.reduce((a, p) => a + p.n, 0), t.cols[0].n);
  assert.equal(t.cols[0].n, 21);
  assert.ok(P.timeline(pic, { show: "quarter", tint: "sector", count: "places" }, KINDS).parts.some((p) => p.name === "Sector not known"));
});

test("who says it most, by places or by documents, and the sectors", () => {
  assert.deepEqual(P.whoSays(pic, "places").map((r) => [r.symbol, r.places, r.documents, r.newest]), [["BBB", 5, 2, "2026-05-09"], ["AAA", 4, 2, "2026-10-02"]]);
  assert.deepEqual(P.bySector(pic, "documents"), [{ name: "Energy", n: 2 }, { name: "Banks", n: 1 }]);
});

test("the days a search is between are its Filed choice, a stretch by name or its own days", () => {
  const today = "2026-10-28";
  assert.equal(P.filedValue("", "", today, "2024-10-01"), "");
  assert.deepEqual(P.filedDays("90", today), { from: "2026-07-30", to: "" });
  assert.equal(P.filedValue("2026-07-30", "", today, ""), "90");
  assert.equal(P.filedValue("2026-01-01", "2026-06-30", today, ""), "c:2026-01-01..2026-06-30");
  assert.equal(P.filedValue("2026-01-01", "", today, ""), "c:2026-01-01..2026-10-28");
  assert.equal(P.filedValue("", "2026-06-30", today, "2024-10-01"), "c:2024-10-01..2026-06-30");
});
