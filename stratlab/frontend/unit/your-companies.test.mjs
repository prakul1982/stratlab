import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { coId, eachOnce, firstKind, yearTone, YOUR_MOST } from "../src/lib/yourCompanies.ts";

/* Look up a company's own boxes (the redesign, picture 57, 30 Dec 2026): opened, watched and held companies, each once. */
const co = (symbol, region = "IN") => ({ region, symbol, name: null });
test("each company once, in the order it came; the same letters in two markets are two companies", () => {
  assert.deepEqual(eachOnce([co("INFY"), co("TCS"), co("INFY"), co("INFY", "US"), co("")]).map(coId), ["IN:INFY", "IN:TCS", "US:INFY"]);
});
test("the page opens on the first list that holds a company, and waits for one still being read", () => {
  assert.equal(firstKind({ opened: [co("TCS")], watching: null, held: null }), "opened");
  assert.equal(firstKind({ opened: [], watching: null, held: null }), null);
  assert.equal(firstKind({ opened: [], watching: [co("ITC")], held: null }), "watching");
  assert.equal(firstKind({ opened: [], watching: [], held: [co("LT")] }), "held");
  assert.equal(firstKind({ opened: [], watching: [], held: [] }), "opened");
});
test("the line's colour is the year's, not the day's", () => {
  assert.deepEqual([[1, 5, 2], [3, 1], [2, 9, 2], [4], undefined].map(yearTone), ["up", "down", "neutral", "neutral", "neutral"]);
});
test("every company of the list is there: a block that scrolls and draws the next ones by itself, no Show all (the owner's rule for every list)", () => {
  const src = readFileSync(new URL("../src/components/invest/YourCompanies.tsx", import.meta.url), "utf8");
  assert.match(src, /<ScrollList label="Your companies" onEnd=\{/);
  assert.doesNotMatch(src, /Show all|Show fewer/);
});
test("one read answers every box: never more companies than the server takes at once", () => {
  const served = Number(/^MAX_IDS = (\d+)/m.exec(readFileSync(new URL("../../backend/app/watch_quotes.py", import.meta.url), "utf8"))[1]);
  assert.ok(YOUR_MOST >= 6 && YOUR_MOST <= served);
});
