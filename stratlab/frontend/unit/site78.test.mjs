// Lane site78: the LIVE15A / LIVE15B site findings (live review after Release 77, Thu 19 Nov 2026). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };
const mem = new Map();
globalThis.localStorage ??= { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };

test("LIVE15A-002: a session read over 20 minutes old is labelled with its time, never shown as the market now", async () => {
  const { moodOldAt, MOOD_OLD_OPEN } = await import("../src/lib/moodCache.ts");
  const now = Date.parse("2026-11-19T09:06:00Z");                 // 14:36 IST
  const morning = { region: "IN", is_open: true, read_at: "2026-11-19T04:04:00Z", headline: "Mixed", lines: [] };     // 09:34 IST
  assert.equal(moodOldAt(morning, now), morning.read_at);
  assert.equal(moodOldAt({ ...morning, read_at: new Date(now - (MOOD_OLD_OPEN - 60) * 1000).toISOString() }, now), null);
  assert.equal(moodOldAt({ ...morning, is_open: false }, now), null);      // a closed session's read is its own
  assert.equal(moodOldAt({ ...morning, during: true }, now), null);        // already says "during the session"
  const card = read("src/pages/PulseMood.tsx");
  assert.match(card, /data-testid="pulse-mood-old">These lines and the tables below are from the \{old\} read; the index levels above are newer\./);
  assert.match(card, /old \? `At \$\{old\}: \$\{said\}`/); assert.match(card, /said = tone \? tone\.rest : m\.headline/);      // (changed on purpose, the redesign, picture 80, 30 Dec 2026: the headline’s first word, the mood, is a tag before it)
  assert.match(card, /!closedDay && oldAt \? `At \$\{oldAt\}`/);
  assert.match(card, /oldAt \? `Move at \$\{oldAt\}`/);
  assert.match(read("src/pages/Research.tsx"), /oldAt = moodOldTime\(mood, region\)[\s\S]*<SectorsTable s=\{mood\.sectors!\} rows=\{kept \?\? undefined\} [^\n]*closedDay=\{closedDay\} oldAt=\{oldAt\} \/>/);   // (updated on purpose, Release 241: the page's sector filter picks the rows)
});

test("LIVE15A-003 / LIVE15B-001: with no sample deck on the server, the table and Free's list promise none", async () => {
  const { featuresNow, FEATURES } = await import("../src/lib/planFeatures.ts");
  assert.match(FEATURES.free.join(" "), /and the sample deck to download/);
  assert.equal(featuresNow(true), FEATURES);
  const none = featuresNow(false).free.join(" ");
  assert.doesNotMatch(none, /sample deck/);
  assert.match(none, /fresh AI reads a day; 1 share link/);
  const cmp = read("src/components/PlanCompare.tsx");
  assert.match(cmp, /sample === null \? "0" : "0 \(a sample deck to download\)"/);
  assert.match(read("src/pages/Login.tsx"), /const all = lists\?\.featuresNow\(sample !== null\);/);
  // one read of /info a page load, shared by the link, the table and the list
  const deck = read("src/components/SampleDeck.tsx");
  assert.match(deck, /asked \?\?= publicGet/);
  assert.equal((deck.match(/\/pricing\/sample-deck\/info/g) || []).length, 1);
});

test("LIVE15A-010: a row whose latest kept quarter is older than the last two says 'Not reported', never years-old growth", () => {
  const page = read("src/pages/ResultsPage.tsx");
  assert.match(page, /r\.q\?\.unreported \? <span className="k-muted" data-testid="res-q-unreported"[^>]*>Not reported<\/span> :/);
  assert.match(page, /unreported\?: boolean/);
});

test("LIVE15A-015: an issue size that changed between two reads says what it was and when", async () => {
  const { sizeWasText } = await import("../src/lib/ipoText.ts");
  assert.equal(sizeWasText({ market: "IN", currency: "INR", size_was: { amount: 9001, on: "2026-11-19" } }), "Changed on 19 Nov from ₹9,001 cr");
  assert.equal(sizeWasText({ market: "IN", currency: "INR" }), null);
  assert.match(read("src/pages/IposPage.tsx"), /data-testid="ipo-size-was">\{sizeWasText\(r\)\}/);
  assert.match(read("src/pages/IpoPage.tsx"), /        sizeWasText\(r\),\n/);
});

test("LIVE15A-024 / LIVE15B-009 (Lows): an Indian call time with no zone is IST, said as assumed; the card's close button is 24 x 24", () => {
  const src = read("src/pages/EarningsCallsPage.tsx");
  assert.match(src, /const india = \(region \?\? r\.region\) === "IN";/);
  assert.match(read("src/styles.css"), /\.consent-x \{ position: relative; width: 24px; height: 24px; margin: -3px -8px -3px 2px;/);
});
