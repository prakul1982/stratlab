// Lane auto105 (owner, 2 Dec: "customers now", "i dont have time to do it manually"): the browser's side of the growth loops. The guest's
// next step and its carried pick, the share sheet's links with ?from=share, the invite bonus in words, the founding price in the upgrade prompt,
// and the Admin growth panel's switches. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const intents = await import("../src/lib/shareIntents.ts");
const nudge = await import("../src/lib/upgradeNudge.ts");
const invite = await import("../src/lib/invite.ts");

test("loop 2: a shared link carries ?from=share once, before its #hash; WhatsApp and X get the words and the link", () => {
  assert.equal(intents.withShareFrom("https://stratlab.studio/r/abc"), "https://stratlab.studio/r/abc?from=share");
  assert.equal(intents.withShareFrom("https://stratlab.studio/v/abc?x=1#top"), "https://stratlab.studio/v/abc?x=1&from=share#top");
  assert.equal(intents.withShareFrom("https://stratlab.studio/v/abc?from=share"), "https://stratlab.studio/v/abc?from=share");
  const url = "https://stratlab.studio/r/abc?from=share";
  assert.equal(intents.whatsappUrl(url, "Defence: a snapshot"), `https://wa.me/?text=${encodeURIComponent(`Defence: a snapshot ${url}`)}`);
  const x = new URL(intents.xUrl(url, "Defence & more"));
  assert.equal(x.origin + x.pathname, "https://x.com/intent/post");
  assert.equal(x.searchParams.get("text"), "Defence & more");
  assert.equal(x.searchParams.get("url"), url);
});

test("loop 2: the share button copies and offers WhatsApp and X; a shared verdict's way in is the free try", () => {
  const sheet = read("src/components/ShareSheet.tsx");
  assert.match(sheet, /navigator\.clipboard\.writeText\(url\)/);
  assert.match(sheet, /whatsappUrl\(url, text\)/);
  assert.match(sheet, /xUrl\(url, text\)/);
  assert.match(read("src/components/ShareResearch.tsx"), /<ShareSheet url=\{withShareFrom\(made\.url\)\}/);
  const exp = read("src/pages/ExperimentPage.tsx");
  assert.match(exp, /writeText\(withShareFrom\(link\)\)/);
  assert.match(exp, /label: "Share the link on WhatsApp or X"/);
  const pv = read("src/pages/PublicVerdict.tsx");
  assert.match(pv, /const TRY = "\/new\?from=share";/);
  assert.doesNotMatch(pv, /href="\/">Test your own idea free/);
});

test("loop 1: the guest's next step says what an account gives, and the pick goes through the sign-in to /new", () => {
  const g = read("src/components/GuestTry.tsx");
  assert.match(g, /Save this test and try your own rule: free account, \{LIMITS\.free\.backtests_per_month\} backtests a month/);
  assert.match(g, /export const guestSavePath = \(idea: string, inst: string\): string => `\/new\?guest=\$\{encodeURIComponent\(idea\)\}&inst=\$\{encodeURIComponent\(inst\)\}`/);
  assert.match(g, /void signIn\(guestSavePath\(r\.idea\.id, r\.instrument\.id\)\)/);
  assert.match(g, /<EmailWay next=\{guestSavePath\(r\.idea\.id, r\.instrument\.id\)\} \/>/);
  // the sign-up says it came from a guest test, unless the visit came from somewhere already (a share, a stock page)
  assert.match(g, /if \(!signupFrom\(\)\) rememberFrom\(wantsTryOut\(location\.search\) \? "\?from=ad" : "\?from=guest-try"\)/);
  // (changed on purpose, Release 107: the save button is shared by the compact try-out; an ad visit keeps "ad" as its source; the events carry the channel)
  // measured with the events there already: "guest try signup", then the server's "signed up" with its source
  assert.match(g, /track\("guest try signup", \{ source: where, kind: "save", channel: tryChannel\(location\.search\) \}\)/);
  const home = read("src/pages/Home.tsx");
  assert.match(home, /api<\{ id: string; name: string \}>\("\/guest\/save", \{ method: "POST", body: \{ idea, instrument: inst \} \}\)/);
  assert.match(home, /nav\(`\/n\/\$\{nb\.id\}`, \{ replace: true \}\)/);
});

test("loop 3: the invite bonus in words, with this month's count", () => {
  // (changed on purpose, 30 Dec 2026, Invite friends as approved: step 2 says it, and the month's count is a box with a bar)
  assert.equal(invite.bonusLine({ bonus: 5, bonus_cap: 5 }), "You both get 5 more backtests that month, for up to 5 friends a month.");
  assert.deepEqual(invite.earned({ code: "x", link: "y", joined: 1, bonus: 5, bonus_cap: 5, bonus_used: 2 }, "free").at(-1), { id: "ran", name: "Friends who ran a backtest, this month", value: "2", note: "5 more backtests each", used: 2, cap: 5 });
  const rows = invite.inviteRows({ code: "x", link: "y", joined: 1, bonus_this_month: 5 }, "free");
  assert.deepEqual(rows.find(([k]) => k === "This month: extra backtests from invites"), ["This month: extra backtests from invites", "5"]);
  assert.equal(invite.inviteRows({ code: "x", link: "y", joined: 0 }, "free").some(([k]) => k.includes("extra backtests")), false);
});

test("6: the upgrade prompt names the founding price while the offer runs, and nothing else changes", () => {
  const base = { plan: "free", usage: { backtests_used: 3, backtests_limit: 5 }, basic: { backtests: 100, ai: 100 }, seen: () => false };
  const year = "₹4,999 a year (founding-member price until 31 Dec 2026, 11:59 pm IST, for the first 100 members; was ₹6,999)";
  assert.equal(nudge.nudgeFor({ ...base, founding: year }).text,
    `You've used 3 of your 5 free backtests this month (2 left). Basic gives 100 a month, at ${year}.`);
  assert.equal(nudge.nudgeFor({ ...base, founding: null }).text, "You've used 3 of your 5 free backtests this month (2 left). Basic gives 100 a month.");
  assert.match(read("src/lib/app.tsx"), /founding: foundingOf\(me\.offer\)\?\.year\.basic \?\? null/);
});

test("4 and 5: Admin's two switches say what each does, and both start off", () => {
  const p = read("src/pages/admin/GrowthPanel.tsx");
  assert.match(p, /emails: \{ name: "New lifecycle emails"/);
  assert.match(p, /weekly_index: \{ name: "Weekly articles in search"/);
  assert.match(p, /api<Growth>\("\/admin\/growth\/flags", \{ method: "PUT", body: \{ name: ask, on: !g\.flags\[ask\] \} \}\)/);
  assert.match(read("src/pages/AdminPage.tsx"), /"posts\/signup": load\(\(\) => import\("\.\/admin\/GrowthPanel"\), "GrowthPanel"\)/);
});

test("the Pro trial in words: Account, the sidebar chip and an honest prompt with the founding prices", async () => {
  const acct = await import("../src/lib/account.ts");
  assert.equal(acct.trialLeft({ days_left: 5 }), "Pro trial: 5 days left");
  assert.equal(acct.trialLeft({ days_left: 1 }), "Pro trial: 1 day left");
  assert.equal(acct.trialChip({ days_left: 5 }), "Pro trial · 5d");
  const me = { plan: "pro", paid_plan: "free", plan_info: { name: "Pro" }, pro_trial: { until: "2026-12-09T10:00:00+00:00", days_left: 7, days: 7 } };
  assert.equal(acct.planLabel(me), "Pro trial");
  assert.equal(acct.planLabel({ ...me, promo: { until: "2026-12-20T00:00:00Z" } }), "Free", "the launch offer's Pro is not the trial");
  const line = "Founding-member prices for the first 100 members, until 31 Dec 2026, 11:59 pm IST: Basic ₹4,999 a year (was ₹6,999), Pro ₹14,999 a year (was ₹19,999).";
  const words = acct.trialPrompt(me.pro_trial, line);
  assert.match(words, /^Your Pro trial ends on 9 Dec 2026\. Then your account moves to Free: everything you made stays, and Pro's extras lock unless you choose a plan\. Founding-member prices/);
  assert.doesNotMatch(acct.trialPrompt(me.pro_trial, null), /Founding/);
  assert.match(read("src/components/SideMenus.tsx"), /me\?\.pro_trial && !me\.promo \? trialChip\(me\.pro_trial\)/);
  assert.match(read("src/pages/AccountPage.tsx"), /trialPrompt\(me\.pro_trial, foundingOf\(me\.offer\)\?\.line\)/);
});

test("what the same coverage costs from separate tools: public list prices with a source and a date each, totalled", async () => {
  const t = await import("../src/content/separateTools.ts");
  for (const r of t.SEPARATE_TOOLS) {
    assert.match(r.source, /^https:\/\//, r.tool);
    assert.match(r.asOf, /^\d{1,2} [A-Z][a-z]{2} 20\d\d$/, r.tool);
    assert.ok(r.low > 0 && r.high >= r.low, r.tool);
  }
  assert.deepEqual(t.separateTotal(), { low: 4999 + 2990 + 9600 + 5499, high: 4999 + 2990 + 11328 + 6999 });
  assert.equal(t.rangeText(23088, 26316), "₹23,088 to ₹26,316 a year");
  assert.equal(t.rangeText(4999, 4999), "₹4,999 a year");
  // neutral words, never a knock at another tool
  const all = JSON.stringify(t.SEPARATE_TOOLS) + read("src/components/SeparateTools.tsx");
  assert.doesNotMatch(all, /\b(worse|better than|overpriced|expensive|cheaper|inferior|beats?)\b/i);
  // only on the signed-in Plans page, not in the landing page's code
  assert.match(read("src/pages/PlansPage.tsx"), /<SeparateTools proYear=/);
  assert.doesNotMatch(read("src/pages/Login.tsx"), /SeparateTools|separateTools/);
});

test("LIVE20B-001: a strategy's page leads with the verdict, then buy and hold; the hero picks one that matched buy and hold when there is one", async () => {
  const lib = await import("../src/lib/libraryList.ts");
  const ex = await import("../src/lib/landingExamples.ts");
  // (changed on purpose, ux132 LIVE23B-006: "Held up" is for all four checks run; `total` is how many ran, so these are four)
  const held = { verdict: { verdict: "edge", passed: 4, total: 4 }, stats: { ret: 34.94, buy_hold: 129.6, trades: 40 } };
  assert.equal(lib.verdictLead(held), "Held up: all 4 checks passed, but behind buy and hold · +34.9% after costs (buy and hold +129.6%)");
  assert.equal(lib.verdictLead({ ...held, stats: { ...held.stats, buy_hold: 20 } }), "Held up: all 4 checks passed · +34.9% after costs (buy and hold +20.0%)");
  // ux132 LIVE23B-006: one check not run: the headline says 3 of 4 ran, never "Held up"
  assert.equal(lib.verdictLead({ ...held, verdict: { verdict: "edge", passed: 3, total: 3 } }), "3 of 4 checks run, all passed, but behind buy and hold · +34.9% after costs (buy and hold +129.6%)");
  assert.equal(lib.verdictLead({ ...held, verdict: { verdict: "luck", passed: 2, total: 3 }, stats: { ...held.stats, buy_hold: 20 } }), "3 of 4 checks run, 2 passed · +34.9% after costs (buy and hold +20.0%)");
  assert.equal(lib.verdictLead({ ...held, verdict: { verdict: "luck", passed: 1, total: 4 } }), "1 of 4 checks passed · +34.9% after costs (buy and hold +129.6%)");
  assert.equal(lib.verdictLead({ ...held, ran: false }), null);
  assert.equal(lib.LIBRARY_FRAME, "Most rules don't beat buy and hold. StratLab shows you which, before you risk money.");
  const e = (id, market, gap, unseen) => ({ id, name: id, market, instrument: { symbol: id }, group: null, verdict: { verdict: "edge", passed: 3, total: 3 },
    stats: { ret: 10, unseen }, vs_hold: { gap } });
  assert.equal(ex.heroExample([e("in-behind", "IN", -90, 20), e("us-ahead", "US", 4, 2)]).id, "us-ahead", "matched or beat buy and hold comes first");
  assert.equal(ex.heroExample([e("in-behind", "IN", -90, 20), e("us-behind", "US", -5, 30)]).id, "us-behind", "else the one that trailed least (ux124)");
  assert.equal(ex.heroExample([e("in-a", "IN", -5, 20), e("us-b", "US", -5, 30)]).id, "in-a", "equal gaps: the rule as before");
  assert.equal(ex.pickExamples([e("in-behind", "IN", -90, 20), e("us-ahead", "US", 0, 2)], 1)[0].id, "us-ahead");
  assert.match(read("src/pages/PublicLibrary.tsx"), /verdictLead\(e\) \?\? e\.verdict\.fact_headline/);
});

test("LIVE20B-003/004/005: Yearly first while the founding prices run, the regular yearly prices said as such, the student line signed out", async () => {
  const core = await import("../src/lib/offerCore.ts");
  const o = { mode: "paid", payments: true, yearly: true, founding: { regular: "Regular yearly prices after 31 Dec 2026: Basic ₹6,999, Pro ₹19,999.",
    inr_only: "The founding-member prices are in rupees only; US dollar prices don't change." } };
  const lines = core.finePrint(o, { currency: "INR", inRupees: false, inRupeesYear: false, year: { basic: "₹6,999", pro: "₹19,999" } });
  assert.ok(lines.includes("Regular yearly prices after 31 Dec 2026: Basic ₹6,999, Pro ₹19,999."));
  assert.ok(!lines.some((l) => l.startsWith("Paying yearly")));
  const usd = core.finePrint(o, { currency: "USD", inRupees: false, inRupeesYear: false, year: { basic: "$80", pro: "$200" } });
  assert.ok(usd.some((l) => l.endsWith("rupees only; US dollar prices don't change.")));
  const after = core.finePrint({ ...o, founding: null }, { currency: "INR", inRupees: false, inRupeesYear: false, year: { basic: "₹6,999", pro: "₹19,999" } });
  assert.ok(after.some((l) => l.startsWith("Paying yearly: Basic ₹6,999")), "after the offer, as before");
  const login = read("src/pages/Login.tsx");
  assert.match(login, /const period = chosen \?\? \(founding && offer\?\.yearly \? "year" : "month"\)/);
  assert.match(login, /startSignIn\("\/plans\?student=1"\)/);
  const plans = read("src/pages/PlansPage.tsx");
  assert.match(plans, /const yearly = yearPick \?\? !!foundingOf\(offer\)/);
  assert.match(plans, /founding\?\.badge && <span data-testid="founding-badge">/);
  const st = read("src/components/StudentApply.tsx");
  assert.match(st, /get\("student"\) === "1"/);
  assert.match(st, /One of these two is needed: your college email, or a note about your student ID\./);
});

test("LIVE20B-010: who makes StratLab is drawn only with a name, loads on its own, and the contact is the server's", () => {
  const m = read("src/components/MakerBlock.tsx");
  assert.match(m, /if \(!m\?\.name\) return null;/);
  assert.match(m, /href=\{`mailto:\$\{m\.contact\}`\}/);
  assert.doesNotMatch(m, /stratlab\.studio/, "the address comes from the server, never written here");
  assert.match(read("src/pages/Login.tsx"), /const MakerBlock = lazy\(\(\) => import\("\.\.\/components\/MakerBlock"\)\)/);
  assert.match(read("src/pages/LegalPage.tsx"), /page\.path === "\/about" && <Suspense fallback=\{null\}><MakerBlock \/>/);
});
