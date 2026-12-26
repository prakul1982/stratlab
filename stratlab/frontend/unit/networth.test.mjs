// The net-worth headline change and the loan's expected-rate note. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { expectedNote, netWorthDelta } from "../src/lib/networth.ts";

const hist = [{ d: "2026-08-01", net: 100 }, { d: "2026-09-01", net: 120 }, { d: "2026-10-01", net: 40, partial: ["EPF"] }];

test("the change is the live total less the latest complete snapshot", () => {
  assert.deepEqual(netWorthDelta(130, null, hist), { change: 10, since: "2026-09-01" });
  assert.deepEqual(netWorthDelta(130, [], hist.slice(0, 1)), { change: 30, since: "2026-08-01" });
});

test("today's own snapshot (an entry changed today) is passed over", () => {
  const withToday = [...hist, { d: "2026-10-15", net: 130 }];
  assert.deepEqual(netWorthDelta(130, null, withToday, "2026-10-15"), { change: 10, since: "2026-09-01" });
});

test("no change is shown when no snapshot left out the same as the live total", () => {
  assert.equal(netWorthDelta(130, ["BTC"], hist), null);
  assert.equal(netWorthDelta(130, null, [hist[2]]), null);
  assert.equal(netWorthDelta(130, null, []), null);
});

test("the expected-rate note says so without a spread", () => {
  assert.equal(expectedNote("5.50%", 2.5, "2026-07-01"), "repo 5.50% + 2.50");
  assert.equal(expectedNote("5.50%", null), "Not enough repo history to work this out");
  assert.equal(expectedNote("5.50%", undefined), "Not enough repo history to work this out");
});

test("before the first reset the note names the sanctioned rate, never a missing repo", () => {
  assert.equal(expectedNote("5.50%", 2.5, null), "the sanctioned rate (no reset yet)");
  assert.equal(expectedNote("–", 2.5, undefined), "the sanctioned rate (no reset yet)");
  assert.equal(expectedNote("–", null, null), "Not enough repo history to work this out");
});

test("a Sunday edit snapshots today, so the change reads against Friday's snapshot", () => {
  const h = [{ d: "2026-10-09", net: 100 }, { d: "2026-10-11", net: 130 }];
  assert.deepEqual(netWorthDelta(130, null, h, "2026-10-11"), { change: 30, since: "2026-10-09" });
});

test("B2: a partial total reads against the latest snapshot that left out exactly the same", () => {
  const left = ["no price or buy price for 1 stock"];
  const h = [{ d: "2026-09-01", net: 100 }, { d: "2026-10-01", net: 150, partial: left }, { d: "2026-10-05", net: 90, partial: ["mutual funds couldn't be read"] }];
  assert.deepEqual(netWorthDelta(170, left, h, "2026-10-10"), { change: 20, since: "2026-10-01" });
  assert.deepEqual(netWorthDelta(170, null, h, "2026-10-10"), { change: 70, since: "2026-09-01" });
});

test("net worth hides Download CSV until there is an entry; the journal says buy/sell plainly", async () => {
  const { readFileSync } = await import("node:fs");
  const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
  // (changed on purpose, Release 241, the owner's calm rule: the button is in the closed row "Your data", which is itself drawn only with an entry)
  assert.match(src("pages/money/NetWorthPage.tsx"), /!empty && \{ id: "yours"/);
  assert.match(src("pages/money/NetWorthPage.tsx"), /\{!empty && <button type="button" className="btn quiet" onClick=\{download\}>/);
  // (updated on purpose, LIVE9B-024: a side the file doesn't give is said once over the trades, not on every row)
  assert.match(src("pages/trade/JournalPage.tsx"), /Your files don't say whether these trades were long or short/);
  assert.doesNotMatch(src("pages/trade/JournalPage.tsx"), /"Long or short: not in the file"/);
  assert.doesNotMatch(src("pages/trade/JournalPage.tsx"), /Side not in the file/);
});

test("the plans cards use two columns on a tablet, on the landing page and on /plans", async () => {
  const { readFileSync } = await import("node:fs");
  const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  assert.match(css, /@media \(max-width: 1000px\) \{[^@]*\.lp-prices \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}/);
  assert.match(css, /@media \(min-width: 601px\) and \(max-width: 1000px\)[^{]*\{[\s\S]*?\.k-plans \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}/);
});
