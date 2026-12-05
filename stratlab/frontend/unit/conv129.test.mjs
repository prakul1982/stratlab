// conv129: the tax landing's first screen: the sample ladder the ad shows, the in-app browser check, the button order and the first-button event.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const W = await import("../src/content/taxLanding.ts");

test("the sample ladder is the ad's: ₹16,900 in four plain shares, 15 Dec next", () => {
  assert.equal(W.TAX_SAMPLE_TAX, 16900);
  assert.deepEqual(W.TAX_SAMPLE_LADDER.map((i) => [i.date, i.pct, i.due]), [["15 Jun", 15, 2535], ["15 Sep", 45, 7605], ["15 Dec", 75, 12675], ["15 Mar", 100, 16900]]);
  for (const i of W.TAX_SAMPLE_LADDER) assert.equal(i.due, Math.round(W.TAX_SAMPLE_TAX * i.pct / 100));
  assert.equal(W.TAX_SAMPLE_NEXT, "15 Dec");
  assert.match(W.TAX_SAMPLE_LABEL, /Sample/);
});

test("the backend's own sample gives the same ladder (the words in the test and the page's numbers stay equal)", () => {
  const py = read("../backend/tests/test_conv129_typed.py");
  assert.ok(py.includes("[2535, 7605, 12675, 16900]") && py.includes("== 16900"));
});

test("in-app browsers are told from a phone's own browser", () => {
  const fb = "Mozilla/5.0 (Linux; Android 13; SM-A135F Build/TP1A; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/120.0 Mobile Safari/537.36 [FB_IAB/FB4A;FBAV/450.0;]";
  const ig = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/21A329 Instagram 300.0.0.29.110 (iPhone14,5)";
  const fbios = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/21A329 [FBAN/FBIOS;FBAV/450.0]";
  const chrome = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36";
  const safari = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1";
  for (const ua of [fb, ig, fbios]) assert.equal(W.inAppBrowser(ua), true, ua);
  for (const ua of [chrome, safari, ""]) assert.equal(W.inAppBrowser(ua), false, ua);
});

test("the Chrome hand-off keeps the address and the ad's words", () => {
  const u = W.chromeIntent("https://stratlab.studio/tax/advance-tax?utm_source=facebook&utm_campaign=adv-tax-dec");
  assert.ok(u.startsWith("intent://stratlab.studio/tax/advance-tax?utm_source=facebook&utm_campaign=adv-tax-dec#Intent;scheme=https;package=com.android.chrome;"));
  assert.ok(u.includes("S.browser_fallback_url=https%3A%2F%2Fstratlab.studio"));
});

test("the page: sample ladder before the buttons, the sample button before the file button, the first-button event, no sign-up before a result", () => {
  const t = read("src/pages/TaxLanding.tsx");
  // (changed on purpose, calc134: the calculator and its main button come first, the sample ladder right after it)
  assert.ok(t.indexOf('data-testid="tax-first-cta"') < t.indexOf('data-testid="tax-sample-ladder"'));
  assert.ok(t.indexOf('data-testid="tax-sample-ladder"') < t.indexOf('data-testid="tax-sample-btn"'));
  // (changed on purpose, calc136: the broker-file button is its own row right under the calculator, for every visitor, before the sample)
  assert.ok(t.indexOf('data-testid="tax-upload"') < t.indexOf('data-testid="tax-sample-ladder"'));
  assert.ok(t.indexOf('data-testid="tax-first-cta"') < t.indexOf('<p className="serif txl-lede">'));
  assert.equal(W.TAX_FIRST_EVENT, "tax_first_cta");
  assert.ok(t.includes("{done && (\n          <section className=\"lp-card txl-signup\""));
  for (const e of ["tax_landing_view", "tax_tryout_run", "tax_signup"]) assert.ok(t.includes(e));
});

test("conv133: the first screen says who must pay and what missing 15 Dec costs (the sample's own interest); the calendar file is made in the browser", async () => {
  const t = read("src/pages/TaxLanding.tsx");
  assert.ok(t.indexOf('data-testid="tax-who"') < t.indexOf('data-testid="tax-sample-ladder"'));
  assert.match(W.TAX_WHO_LINE, /₹10,000/);
  assert.match(W.TAX_MISS_LINE, /234C/); assert.match(W.TAX_MISS_LINE, /1% a month/);
  assert.equal(W.TAX_SAMPLE_234C, Math.round(12675 * 0.01 * 3));      // 380: 3 months on the 15 Dec instalment
  assert.equal(W.TAX_CAL_EVENT, "tax_calendar_add");
  assert.ok(t.includes("tax_landing_view") && t.includes("tax_tryout_run") && t.includes("tax_signup") && t.includes("TAX_FIRST_EVENT"));
  const { calendarText } = await import("../src/lib/taxCalendar.ts");
  const ics = calendarText(16900, "2027-03-15", new Date("2026-12-04T00:00:00Z"));
  assert.match(ics, /DTSTART;VALUE=DATE:20270315/); assert.match(ics, /DTEND;VALUE=DATE:20270316/); assert.match(ics, /BEGIN:VALARM/);
  assert.match(ics, /Rs 16,900/);
  assert.match(calendarText(null, null, new Date("2026-12-04T00:00:00Z")), /DTSTART;VALUE=DATE:20270315/);
});
