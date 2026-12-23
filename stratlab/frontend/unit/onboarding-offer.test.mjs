// Build 3: one source for what's on sale (lib/offer.ts), the way back after sign-in (lib/returnTo.ts), what an address is
// (lib/deepLinks.ts), the first-run guide's rules (lib/onboarding.ts) and the AI assistant's address (lib/mcp.ts).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const offer = await import("../src/lib/offer.ts");
const back = await import("../src/lib/returnTo.ts");
const links = await import("../src/lib/deepLinks.ts");
const { describePath } = await import("../src/lib/describePath.ts");   // (changed on purpose, rel106: describePath moved to lib/describePath.ts so the landing page does not carry lib/nav.ts)
const onb = await import("../src/lib/onboarding.ts");
const { mcpEndpoint } = await import("../src/lib/mcp.ts");
const { LIMITS } = await import("../src/lib/plans.ts");

const gates = await import("../src/lib/gates.ts");
const { FLAGS, LIMITS: L2, planOf } = await import("../src/lib/plans.ts");

const FREE_NOW = { ...LIMITS.free };
delete FREE_NOW.features;
const early = { mode: "early", payments: false, yearly: false, promo_until: null, free_now: FREE_NOW, free_trial_days: 5 };
const paid = { mode: "paid", payments: true, yearly: true, promo_until: null, free_now: FREE_NOW, free_trial_days: 5 };
const promo = { mode: "promo", payments: false, yearly: false, promo_until: "2099-10-31T00:00:00+00:00", free_now: FREE_NOW, free_trial_days: 5 };

test("payments off: Free is open, Basic and Pro open soon, and nothing says paid features are free", () => {
  const i = offer.pricingIntro(early, LIMITS.pro, "landing");
  assert.equal(i.title, "Free to start. Paid plans open soon.");
  assert.equal(i.lede, "The Free plan is open to everyone. Basic and Pro aren't on sale yet; each will include what its card lists. Ask us at support@stratlab.studio for early access.");
  assert.doesNotMatch(i.lede, /every feature is open|open to everyone until|Cancel any time/);
  assert.deepEqual(offer.landingAction(early, "pro"), { note: "Opens soon" });
  assert.deepEqual(offer.landingAction(early, "free"), { label: "Continue with Google", buy: false });      // every sign-in button says it goes to Google (R5V-011)
  assert.equal(offer.canBuy(early), false);
  assert.equal(offer.unlockHint(early), "Paid plans open soon; ask us at support@stratlab.studio for early access.");
  // beside a lock's own See plans button the words don't say it again (DP2-022); a tooltip with no button does
  assert.equal(offer.unlockHint(paid), "");
  assert.equal(offer.unlockHint(paid, undefined, null, false), "See the plans to upgrade.");
  // the small print promises nothing that can't be bought: no invoices, no renewals, no yearly
  const small = offer.finePrint(early, { currency: "INR", inRupees: false, inRupeesYear: false, year: { basic: "₹6,999", pro: "₹19,999" } }).join(" ");
  assert.equal(small, "Rupee prices include 18% GST.");
  assert.deepEqual(offer.finePrint(early, { currency: "USD", inRupees: true, inRupeesYear: true, charged: { basic: "₹699", pro: "₹1,999" } }), []);
  // the Plans page says the same words as the landing page
  assert.equal(offer.pricingIntro(early, LIMITS.pro, "app").lede, i.lede);
});

test("payments on: plans can be bought, cancelled any time, yearly in the visitor's own currency", () => {
  assert.deepEqual(offer.landingAction(paid, "basic"), { label: "Continue with Google to get Basic", buy: true });
  assert.match(offer.pricingIntro(paid, LIMITS.pro, "landing").lede, /Cancel any time\.$/);
  const usd = offer.finePrint(paid, { currency: "USD", inRupees: true, inRupeesYear: true, year: { basic: "$80", pro: "$200" }, charged: { basic: "₹699", pro: "₹1,999" } });
  assert.ok(usd.some((l) => l.startsWith("Paid in rupees for now: a card is charged ₹699 (Basic) or ₹1,999 (Pro) a month")));
  assert.ok(usd.includes("Paying yearly: Basic $80, Pro $200, charged in rupees."));
  const usdYear = offer.finePrint(paid, { currency: "USD", inRupees: true, inRupeesYear: true, year: { basic: "$80", pro: "$200" },
    charged: { basic: "₹699", pro: "₹1,999" }, chargedYear: { basic: "₹6,999", pro: "₹19,999" } });
  assert.ok(usdYear.includes("Paying yearly: Basic $80, Pro $200, charged in rupees: ₹6,999 (Basic) or ₹19,999 (Pro) a year."),
    "the year's rupee charge is named, not only the month's (R35)");
  assert.ok(!usd.join(" ").includes("about"), "no converted prices: the admin table's $8 and $20");
  const inr = offer.finePrint(paid, { currency: "INR", inRupees: false, inRupeesYear: false, year: { basic: "₹6,999", pro: "₹19,999" } });
  assert.deepEqual(inr.slice(0, 2), ["Rupee prices include 18% GST, and every payment gets a GST invoice.", "Paying yearly: Basic ₹6,999, Pro ₹19,999."]);
});

test("the launch offer names its end; an unknown offer promises nothing", () => {
  const i = offer.pricingIntro(promo, LIMITS.pro, "landing");
  assert.match(i.title, /^Every Pro feature, free until Sat 31 Oct at 5:30 am IST\.$/);
  assert.match(i.lede, /ask us at support@stratlab\.studio for early access/);
  assert.equal(offer.promoUntil(promo, Date.parse("2099-10-30")), promo.promo_until);
  assert.equal(offer.promoUntil(promo, Date.parse("2099-11-01")), null);
  assert.equal(offer.offerMode(null), "unknown");
  // the offer couldn't be read: the same cards, a real button and no promise (R5V-006: one pricing look, not a second old one)
  assert.deepEqual(offer.landingAction(null, "pro"), { label: "Continue with Google to get Pro", buy: true });   // (changed on purpose, conv101 P7: the plan the button is for)
  const unknown = offer.pricingIntro(null, LIMITS.pro, "landing");
  assert.equal(unknown.title, "Plans");
  assert.doesNotMatch(unknown.title + unknown.lede, /Free to start|Choose a plan after/);
  // (changed on purpose, price210: the owner, 23 Dec, "Keep Basic at 4,999"): 40% under twelve months
  assert.equal(offer.yearlySaving(699, 4999), 3389);
  assert.equal(offer.yearlySaving(1999, 19999), 3989);
  assert.equal(offer.yearlySaving(8, 80), 16);
  assert.equal(offer.yearlySaving(8, 96), null);
  assert.equal(offer.YEARLY_LABEL, "Yearly · save up to 40%");
  assert.ok(Math.floor(100 * offer.yearlySaving(699, 4999) / (699 * 12)) === 40, "the label's figure is Basic's own saving");
  assert.match(offer.YEARLY_LABEL_USD, /about 2 months/);
  assert.deepEqual(offer.finePrint(null, { currency: "EUR", inRupees: true, inRupeesYear: true }), []);
});

test("a paid feature's tag: locked with its plan, or open with why", () => {
  const locked = offer.featureTag("basic", early, { paid: "free", canUse: false });
  // the lock is the tag's line icon, drawn from `locked`, not an emoji in the words (DP2-022, DP1-018)
  assert.deepEqual(locked, { label: "Basic", why: "A Basic feature. Paid plans open soon; ask us at support@stratlab.studio for early access.", locked: true });
  assert.equal(offer.featureTag("pro", promo, { paid: "free", canUse: true }).why, "A Pro feature, open to everyone during the launch offer");
  assert.equal(offer.featureTag("basic", paid, { paid: "pro", canUse: true }).label, "Basic");          // paying for it: just the plan
  assert.equal(offer.featureTag("basic", early, { paid: "free", canUse: true }).label, "Basic · open now"); // granted by the owner, free Basic time
});

test("every paid feature has a page that names its lock, or a known place inside another page", () => {
  const paidFeatures = FLAGS.map(([f]) => f);
  for (const f of paidFeatures) {
    const pages = Object.entries(gates.PAGE_GATES).filter(([, g]) => g.feature === f).map(([p]) => p);
    assert.ok(pages.length || gates.ELSEWHERE[f], `${f}: no page in PAGE_GATES and no entry in ELSEWHERE`);
    assert.notEqual(planOf(f), "free", `${f} is a paid feature`);
  }
  for (const [path, g] of Object.entries(gates.PAGE_GATES)) {
    assert.ok(paidFeatures.includes(g.feature), `${path}: ${g.feature} isn't a paid feature`);
    assert.ok(links.isAppPath(path), `${path} isn't an app page`);
  }
  assert.equal(gates.gateFor("/research/scan?x=1").feature, "scans");
  assert.equal(gates.gateFor("/trade/signals/abc").feature, "signal_webhooks");
  assert.equal(gates.gateFor("/holdings"), null);
  assert.equal(gates.gatePlan(gates.gateFor("/money/us-tax")), "pro");
  assert.equal(gates.featureName("scans"), "Trend scan (Stage 2 + Supertrend), with a daily alert"); // (changed on purpose, site115 LIVE20B-008: one name per tool)
  assert.ok(L2.basic.features.includes("scans"));
});

test("the way back after sign-in: own pages only", () => {
  for (const ok of ["/research/IN/RELIANCE", "/n/abc?x=1#y", "/holdings", "/research/US/BRK.B/deep"]) assert.equal(back.safeNext(ok), ok, ok);
  for (const bad of ["//evil.com", "/\\evil.com", "https://evil.com/x", "javascript:alert(1)", "evil.com", "", null, 42, "/a\nb", "/%0a", "/" + "a".repeat(600)]) {
    const got = back.safeNext(bad);
    assert.ok(got === null || got === "/%0a", `${String(bad).slice(0, 30)} → ${got}`);
  }
  assert.equal(back.safeNext("/%0a"), "/%0a");                         // an encoded character stays a path on this site
  assert.equal(back.returnPathFor("/"), null);
  assert.equal(back.returnPathFor("/pricing"), null);
  assert.equal(back.returnPathFor("/research/IN/RELIANCE", "?tab=deals"), "/research/IN/RELIANCE?tab=deals");

  const mem = () => { const m = new Map(); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)), removeItem: (k) => m.delete(k), m }; };
  const s1 = mem(), s2 = mem();
  back.rememberNext("/holdings", 1000, [s1, s2]);
  assert.equal(back.takeNext(2000, [s1, s2]), "/holdings");
  assert.equal(back.takeNext(3000, [s1, s2]), null, "read once");
  back.rememberNext("//evil.com", 1000, [s1]);
  assert.equal(back.takeNext(2000, [s1]), null);
  back.rememberNext("/library", 0, [s1]);
  assert.equal(back.takeNext(2 * 3600 * 1000, [s1]), null, "an hour-old return is dropped");
  s1.setItem(back.NEXT_PAGE, "/tax-report");                            // the old plain form still works
  assert.equal(back.takeNext(5, [s1]), "/tax-report");
  s1.setItem(back.NEXT_PAGE, JSON.stringify({ to: "https://evil.com", at: 5 }));
  assert.equal(back.takeNext(5, [s1]), null);
});

test("every route in main.tsx is an app address, and nothing else is", () => {
  const main = fs.readFileSync(new URL("../src/main.tsx", import.meta.url), "utf8");
  const routes = [...main.matchAll(/<Route path="([^"]+)"/g)].map((m) => m[1]).filter((r) => r !== "*" && !r.startsWith("/verdict/"));
  assert.deepEqual([...new Set(routes)].sort(), [...links.APP_ROUTES].sort());
  for (const p of ["/research/IN/RELIANCE", "/n/x/e/3", "/admin/users", "/holdings/", "/tax-report?fy=2025"]) assert.ok(links.isAppPath(p), p);
  for (const p of ["/nonexistent", "/research/IN/RELIANCE/extra/more", "/holdingsx", "/n"]) assert.ok(!links.isAppPath(p), p);
  assert.equal(links.landingSection("/"), null);
  assert.equal(links.landingSection("/pricing"), "pricing");
  assert.equal(links.landingSection("/help"), "faq");
  assert.equal(links.landingSection("/holdings"), undefined);
});

test("a signed-out visitor is told what's at the address", () => {
  assert.deepEqual(describePath("/research/IN/reliance"), { what: "RELIANCE", company: { region: "IN", symbol: "RELIANCE", deep: false } });
  assert.equal(describePath("/research/US/NVDA/deep").what, "the deep dive on NVDA");
  assert.equal(describePath("/research/watchlist").company, undefined);
  assert.equal(describePath("/n/abc").what, "this notebook");
  assert.equal(describePath("/n/abc/e/2").what, "this experiment");
  assert.equal(describePath("/holdings").what, "Holdings");
  assert.equal(describePath("/library").what, "Strategy library");
  assert.equal(describePath("/tax-report").what, "Tax report");
  assert.equal(describePath("/nope"), null);
});

test("the welcome question: once per account, on a home page only; the tour only right after it", () => {
  const fresh = { prefs: { level: null, focus: null }, onboarding: { welcome: null, tour: null } };
  assert.ok(onb.askWelcome(fresh, "/"));
  assert.ok(onb.askWelcome(fresh, "/trade"));
  for (const deep of ["/holdings", "/research/IN/RELIANCE", "/tax-report", "/n/x"]) assert.ok(!onb.askWelcome(fresh, deep), deep);
  assert.ok(!onb.askWelcome({ prefs: { level: "some", focus: "trade" }, onboarding: { welcome: null, tour: null } }, "/"), "answered");
  assert.ok(!onb.askWelcome({ prefs: {}, onboarding: { welcome: "2026-10-07T00:00:00Z", tour: null } }, "/"), "closed on another device");
  assert.ok(!onb.askWelcome(null, "/"));
  assert.ok(onb.tourSeen({ onboarding: { tour: "skipped" } }, null));
  assert.ok(onb.tourSeen({ onboarding: { tour: null } }, "1"), "this browser's old flag still counts");
  assert.ok(!onb.tourSeen({ onboarding: { tour: null } }, null));
  assert.ok(onb.autoTour(true, false));
  assert.ok(!onb.autoTour(false, false), "never by itself later: Help opens it");
  assert.ok(!onb.autoTour(true, true));
});

test("the AI assistant's address comes from the server the page talks to", () => {
  assert.equal(mcpEndpoint("https://api.stratlab.studio", "https://stratlab.studio", "http://localhost:8000/mcp"), "https://api.stratlab.studio/mcp");
  assert.equal(mcpEndpoint("https://x.up.railway.app/", "https://stratlab.studio"), "https://x.up.railway.app/mcp");
  assert.equal(mcpEndpoint("/api", "https://stratlab.studio"), "https://stratlab.studio/api/mcp");
  assert.equal(mcpEndpoint("", "https://stratlab.studio"), "https://stratlab.studio/mcp");
  assert.equal(mcpEndpoint("javascript:alert(1)", "https://stratlab.studio", "https://srv/mcp"), "https://srv/mcp");
});

test("the offer's end is said in India time, from the stored instant", () => {
  assert.equal(offer.endsAt("2026-10-22T11:50:59+00:00"), "Thu 22 Oct at 5:20 pm IST");
  assert.equal(offer.endsAt("2026-11-02T18:30:00+00:00"), "Tue 3 Nov at 12:00 am IST");
});

test("the launch-offer banner is one short line on a phone, with its end date and close button", async () => {
  const { endsAtShort, endsAt } = await import("../src/lib/offer.ts");
  assert.equal(endsAtShort("2026-10-22T11:50:00Z"), "22 Oct, 5:20 pm IST");
  assert.ok(endsAtShort("2026-10-22T11:50:00Z").length < endsAt("2026-10-22T11:50:00Z").length);
  const main = fs.readFileSync(new URL("../src/main.tsx", import.meta.url), "utf8");
  assert.match(main, /className="promo-short">Pro free until \{endsAtShort\(until\)\}/);
  assert.match(main, /aria-label="Dismiss"/);
  const css = fs.readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  // the phone line also drops "See plans" (R57-008), so the banner stays one short line
  assert.match(css, /\.promo-banner \.promo-more, \.promo-banner \.promo-full, \.promo-banner \.promo-plans \{ display: none; \}/);
  assert.ok(css.indexOf(".promo-banner .promo-short { display: none; }") < css.indexOf(".promo-banner .promo-short { display: inline; }"), "the phone rule wins");
});
