import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { try { return await n(s, c); } catch (e) { if (s.startsWith(".")) return n(s + ".ts", c); throw e; } }`));
const { sipFact, startBars } = await import("../src/lib/sipPicture.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8"), page = read("src/pages/money/SipTestPage.tsx"), parts = read("src/pages/money/SipParts.tsx");

test("a bar a start month: heights share one scale, from the line of nothing, the lowest and the highest marked", () => {
  const { zero, bars } = startBars([{ start: "2020-01", xirr: 0.1 }, { start: "2020-02", xirr: -0.1, plain_xirr: 0.05 }, { start: "2020-03", xirr: 0.3 }]);
  assert.equal(Math.round(zero), 75);
  assert.deepEqual(bars.map((b) => [Math.round(b.top), Math.round(b.height), b.tone]), [[50, 25, ""], [75, 25, "low"], [0, 75, "high"]]);
  assert.equal(Math.round(bars[1].plain), 63); assert.equal(bars[0].plain, null);
  assert.equal(startBars([{ start: "2020-01", xirr: 0.1 }, { start: "2020-02", xirr: 0.1 }]).bars[0].height, 100);
});

test("each of the server's assumptions gets a drawing of its own subject", () => {
  const py = readFileSync(new URL("../../backend/app/sip_test.py", import.meta.url), "utf8"), list = py.slice(py.indexOf("ASSUMPTIONS = ["), py.indexOf("\n]\n"));
  for (const t of ["Each instalment is invested at that day's close, in whole shares", "Charges are today's", "Value is the shares", "Deepest fall: the", "A step-up raises", "Only on dips: each", "The lump sum puts", "Closes are the daily"]) { assert.ok(list.includes(t.split(",")[0]), t); assert.notEqual(sipFact(t).icon, "book", t); }
});

test("the page keeps every table, CSV, figure, setting and note it had", () => {
  for (const w of ["Side by side", "Each stock or ETF", "XIRR by start month", "The SIP's value and the money put in, by date"]) assert.ok(parts.includes(`<DataTable label="${w}"`) || parts.includes(`<DataTable grid label="${w}"`), w);
  for (const w of ["sip-side-by-side", "sip-each-stock", "sip-every-start-month", "sip-by-date"]) assert.ok(parts.includes(`<CsvButton name="${w}"`), w);
  for (const w of ["Longest below the money put in", "Cash still waiting", "of it stamp duty", "Average cost", "Purchases", "Lowest", "In the middle", "Highest", "lost money", "The dip rule did better", "Copy the rule", "How this is worked out", "Prices from", "res.disclaimer", "dip rules with their luck check"]) assert.ok(parts.includes(w), w);
  for (const w of ['label="How often"', "Day of the month", "Day of the week", "Step-up a year", 'label="Years"', 'label="Start"', 'label="End"', "Brokerage per order", 'label="Dip rule"', "Fall from the recent high", "Recent high over", "Extra on a dip", "Amount each time", "Shares each time", "Run the test", "Change settings", "are on the Basic plan"]) assert.ok(page.includes(w), w);
});
