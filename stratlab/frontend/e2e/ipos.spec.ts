import { expect, test, type Page } from "@playwright/test";
import { cardOf, openAll, openRow } from "./calm-kit";

// IPOs (Invest → IPOs): India's and the US's issues in the fake world (tests/fake_ipo.py seed: the real exchange pages' terms and bids
// and two real offer documents' facts, dated around today). The lists and their tabs per market, an open issue's bids, an issue's
// page with the facts read from its offer document and its summary, the alert setting, and what a Free account sees locked.
// Each project signs in as its own Basic (and its own Free) account.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.IPO_SHOTS ?? "/tmp/claude-0/-home-user-stratlab/336f6e68-98b8-5cb9-ae6f-089a8eabd8fc/scratchpad/feat-ipos";

function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}

async function open(page: Page, where: string, ready: string, who: ReturnType<typeof sessionFor>) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, who);
  await page.goto(where);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  const answered = await welcome.waitFor({ timeout: 4000 }).then(async () => {
    await welcome.getByRole("button", { name: /^All of it/ }).click();
    await expect(welcome).toHaveCount(0);
    return true;
  }).catch(() => false);
  if (answered) await page.goto(where);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: document.documentElement.clientWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/, /nseindia|yahoo|finnhub|screener\.in|kite connect|nasdaq\.com|edgar/i]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
  // (Release 241: the document's own sentences are quoted on the picture too, "our ability to sell our products"; the check is on StratLab's words)
  const ours = await page.evaluate(() => { const m = document.querySelector("main")!.cloneNode(true) as HTMLElement; m.querySelectorAll(".ipo-risks, .ipo-says, .ipo-words, [data-testid=ipo-risks], [data-testid=ipo-words]").forEach((x) => x.remove()); return m.textContent ?? ""; });
  expect(ours).not.toMatch(/\b(you should|buy|sell|accumulate|avoid|grey market|gmp)\b/i);
}

async function touchable(page: Page) {
  const small = await page.evaluate(() => Array.from(document.querySelectorAll("main button, main select, main a, main [role=button], main input:not([type=range]):not([type=checkbox]):not([type=radio])"))
    .filter((el) => {
      const b = el.getBoundingClientRect();
      if (!b.width || !b.height || el.closest("p, li, td, th, dd, .info-btn, .chip-x, .search-box, .nb-name, [aria-hidden=true], .k-sub-line")) return false;
      if (el.matches(".info-btn, .chip-x") || getComputedStyle(el).display === "inline") return false;
      return b.height < 32;
    }).map((el) => `${el.tagName.toLowerCase()} "${(el.textContent || (el as HTMLInputElement).placeholder || "").trim().slice(0, 30)}" ${Math.round(el.getBoundingClientRect().height)}px`));
  expect(small, "controls too small to tap").toEqual([]);
}

const basic = (phone: boolean) => (phone ? 106 : 103);        // Basic accounts in the fake world
const free = (phone: boolean) => (phone ? 123 : 105);         // Free accounts

test("IPO lists: every stage in India, the US without an Open tab, the open issue's bids, and the alert setting", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const n = basic(phone);
  const auth = { Authorization: `Bearer load-${n}` };
  expect((await request.put(`${API}/invest/ipos/alerts`, { headers: auth, data: { on: false, events: ["open", "close", "allotment", "listing"], markets: ["IN"], sme: false } })).ok()).toBeTruthy();

  // (changed on purpose, Release 241, the owner's calm rule: the title says what is open or next, the stages are parts of one picture, and each stage's table is
  // a part under it, the open issues' always shown; every figure these tables held is still asserted)
  const errors = await open(page, "/invest/ipos", "Open now 1", sessionFor(n));
  await expect(page.getByRole("heading", { level: 1 })).toContainText("1 IPO open for bidding");
  const table = (id: string) => page.getByTestId("behind").locator(`#${id}`);
  const show = async (id: string) => { await openRow(page, id); };
  const stage = phone ? page.getByRole("combobox", { name: "Stage" }).locator("option") : page.getByRole("radiogroup", { name: "Stage" }).getByRole("radio");
  await expect(stage).toHaveCount(5);                                                                     // all, upcoming, open, closed, listed
  await show("open");
  await expect(table("open").getByTestId("ipo-tab-line")).toContainText("closing time on its last day is the one its exchange page gives");
  const open1 = table("open").locator("[data-ipo=in-bonfig]").filter({ visible: true }).first();
  await expect(open1).toContainText("Bonfiglioli Transmissions Limited");
  await expect(open1).toContainText("5 PM IST");          // the time the issue's own page gives (RC2A-004)
  await expect(open1).toContainText("₹558 to ₹586");
  await expect(open1).toContainText("25 shares");
  await expect(open1).toContainText("₹14,650");                                             // the lot at the top of the band
  await expect(open1).toContainText("46.06 times");                                         // the bids so far, both exchanges together
  await expect(page.locator(".k-badge.live").filter({ hasText: "Live" }).first()).toBeVisible();
  if (phone) await touchable(page);

  await show("upcoming");
  const mk = page.locator("[data-ipo=in-mksons]").filter({ visible: true }).first();
  await expect(mk).toContainText("₹153 to ₹162");
  await expect(mk).toContainText("91 shares");
  await expect(mk).toContainText("(expected)");                                              // listing by SEBI's timetable, said so
  await expect(page.locator("[data-ipo=in-bse-4907]").filter({ visible: true }).first()).toContainText("SME platform");
  await show("filed");
  await expect(page.getByTestId("ipo-filed").getByText("Hunger Pangs Limited").first()).toBeVisible();
  await expect(page.getByTestId("ipo-filed")).toContainText("DRHP");

  // a Social Stock Exchange fund raise is not an IPO: apart from the stages with the exchange's note off its name, never in the Closed tab
  await show("aside");
  await expect(page.getByTestId("ipo-social").getByText("Rays of Belief Limited").first()).toBeVisible();
  await expect(page.getByTestId("ipo-social")).not.toContainText("FPSE");
  await expect(page.getByTestId("ipo-withdrawn").locator("[data-ipo=in-zenith]").filter({ visible: true }).first()).toContainText("Withdrawn");
  await expect(page.getByTestId("ipo-withdrawn").locator("[data-ipo=in-orbit]").filter({ visible: true }).first()).toContainText("Postponed");

  await show("closed");
  const core = page.locator("[data-ipo=in-bse-4902]").filter({ visible: true }).first();
  await expect(core).toContainText("Core4 Engineers Limited");
  await expect(core).toContainText("SME platform");

  await show("listed");
  const tonbo = page.locator("[data-ipo=in-tonbo]").filter({ visible: true }).first();
  await expect(tonbo).toContainText("₹700");                                                 // the issue price
  await expect(tonbo).toContainText("₹1,160");                                               // the listing price
  await expect(tonbo).toContainText(/\+65\.7%/);
  await expect(tonbo).toContainText(/\+62\.1%/);
  await expect(page.locator("[data-ipo=in-zetwerk]").filter({ visible: true }).first()).toContainText(/(−|-)8\.4%/);
  await sane(page, errors);
  await page.screenshot({ path: `${SHOTS}/ipos-india-${info.project.name}.png`, fullPage: true });

  // the US: no Open tab, what is expected, priced and listed
  await page.getByRole("radiogroup", { name: "Market" }).getByRole("radio", { name: "US" }).click();
  await expect(stage).toHaveCount(4);
  await expect(stage.filter({ hasText: /^Open/ })).toHaveCount(0);
  await openAll(page);
  await expect(page.getByTestId("ipo-us-note")).toContainText("no public bidding window");
  await expect(page.locator("[data-ipo=us-1100000-1]").filter({ visible: true }).first()).toContainText("$14.00 to $16.00");      
  await expect(page.locator("[data-ipo=us-1273626-119431]").filter({ visible: true }).first()).toContainText("$19.50");
  await expect(page.locator("[data-ipo=us-1403574-119467]").filter({ visible: true }).first()).toContainText("City Therapeutics");
  await sane(page, errors);
  await page.screenshot({ path: `${SHOTS}/ipos-us-${info.project.name}.png`, fullPage: true });

  // alerts: Basic can turn them on; the choice is kept
  await page.getByRole("radiogroup", { name: "Market" }).getByRole("radio", { name: "India" }).click();
  await page.getByTestId("ipo-alert-link").click();             // its settings open under the button
  const alerts = page.getByTestId("ipo-alerts");
  const on = alerts.getByRole("checkbox", { name: /Message me when an IPO/ });
  await expect(on).not.toBeChecked();
  const saved = page.waitForResponse((r) => r.url().endsWith("/invest/ipos/alerts") && r.request().method() === "PUT");
  await on.click();
  expect((await saved).ok()).toBeTruthy();
  await expect(on).toBeChecked();
  const chip = alerts.getByRole("group", { name: "Which events" }).getByRole("button", { name: "Allotment" });
  await expect(chip).toHaveAttribute("aria-pressed", "true");
  const saved2 = page.waitForResponse((r) => r.url().endsWith("/invest/ipos/alerts") && r.request().method() === "PUT");
  await chip.click();
  expect((await saved2).ok()).toBeTruthy();
  await expect(chip).toHaveAttribute("aria-pressed", "false");
  const back = await (await request.get(`${API}/invest/ipos/alerts`, { headers: auth })).json();
  expect(back).toMatchObject({ on: true, events: ["open", "close", "listing"], markets: ["IN"], allowed: true });
  await sane(page, errors);
});

/** The issue page's rows of "The figures behind it", opened (changed on purpose, Release 241, picture 71: the page is a picture and its tables are the parts under it). */
async function rows(page: Page, ...ids: string[]) { await openAll(page); for (const id of ids) await openRow(page, id); }

test("An IPO's page: terms, bids, the offer document's facts and its summary (Basic), documents", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/invest/ipos/in-bonfig", "Bids received", sessionFor(basic(phone)));
  await expect(page.getByRole("heading", { name: "Bonfiglioli Transmissions", level: 1, exact: true })).toBeVisible();
  await expect(page.getByText("Open for bidding").first()).toBeVisible();
  await expect(page.getByTestId("ipo-bid-bars")).toContainText("46.06 times");                     // the bids are drawn, a bar a category
  await rows(page, "issue", "bids", "owners", "objects", "years", "holding", "summary", "docs");
  const terms = page.getByTestId("ipo-terms");
  await expect(terms).toContainText("₹558 to ₹586");
  await expect(terms).toContainText("25 shares");
  await expect(terms).toContainText("Minimum bid ₹14,650");
  await expect(terms).toContainText("4,32,39,042 shares");                                        // the offer for sale, in Indian grouping
  await expect(terms).toContainText("Industrial Products");
  await expect(page.getByTestId("ipo-dates")).toContainText("5 PM IST");
  await expect(page.getByTestId("ipo-hours")).toContainText("10.00 a.m. to 5.00 p.m.");
  const bids = page.getByTestId("ipo-bids");
  await expect(bids).toContainText("Qualified institutional buyers");
  await expect(bids).toContainText("Non-institutional, bids over ₹10 lakh");
  await expect(bids).toContainText("Retail individual investors");
  await expect(bids).toContainText("46.06 times");
  await expect(cardOf(page, "bids").locator(".k-badge.live")).toBeVisible();

  // the document's facts are tables (O7): the promoters with who sells, the objects, revenue and profit with the change on the year before
  await expect(page.getByTestId("ipo-promoters").getByRole("row", { name: /Bonfiglioli S\.p\.A.*Promoter.*Yes/ })).toBeVisible();
  await expect(page.getByTestId("ipo-objects")).toContainText("The objects of the Offer are to");
  await expect(page.getByTestId("ipo-financials")).toContainText("Dec 2025");
  await expect(page.getByTestId("ipo-financials")).toContainText("Revenue from operations");
  await expect(page.getByTestId("ipo-financials")).toContainText("₹2,014 cr");                                                // 2,013.53 crore
  await expect(page.getByTestId("ipo-financials")).toContainText("Latest year's change");
  await expect(page.getByTestId("ipo-financials")).toContainText("Page 72 of the PDF");
  // its holder table isn't in the pages read: the page says so plainly, not an empty space (LO1-2)
  await expect(page.getByTestId("ipo-holding-unread")).toContainText("couldn't be read by StratLab's fixed rules");

  // the summary is the business and its segments, and one fold holds the words behind them
  const sum = page.getByTestId("ipo-summary");
  await expect(sum.getByTestId("ipo-sum-business")).toContainText("The company's promoters are Italian and Indian");
  await expect(sum.getByTestId("ipo-sum-segments")).toContainText("The promoters are Sonia Bonfiglioli");
  await expect(sum.getByText("Show the document's words")).toHaveCount(1);
  await sum.getByTestId("ipo-sum-words").locator("summary").click();
  await expect(sum.getByTestId("ipo-sum-words")).toContainText("OUR PROMOTERS: SONIA BONFIGLIOLI");      // the words of the document behind each statement

  const docs = page.getByTestId("ipo-docs");
  const sebi = docs.getByRole("link", { name: /Red herring prospectus \(RHP\)/ }).first();
  await expect(sebi).toHaveAttribute("href", /^https:\/\/(www\.sebi\.gov\.in|nsearchives\.nseindia\.com)\//);
  await expect(docs).toContainText("SEBI");
  await sane(page, errors);
  if (phone) await touchable(page);
  await page.screenshot({ path: `${SHOTS}/ipo-detail-india-${info.project.name}.png`, fullPage: true });

  // a listed Indian issue whose price no list gave (Release 241): the price from its first trading day's file, the band beside it, and where it came from
  await page.goto("/invest/ipos/in-basedprice");
  await expect(page.getByRole("heading", { name: "Basedprice Engineering", level: 1, exact: true })).toBeVisible();
  await rows(page, "issue", "listing");
  await expect(page.locator("main")).toContainText("Band ₹104 to ₹110.");
  await expect(page.getByTestId("ipo-listing")).toContainText("₹110.00");
  await expect(page.getByTestId("ipo-listing")).toContainText("+1.9%");
  await page.getByRole("button", { name: "About these prices" }).click();
  await expect(page.getByText(/base price in the exchange's own file of its first trading day/).first()).toBeVisible();

  // a US listing: the facts from the prospectus and how it has traded since
  await page.goto("/invest/ipos/us-1273626-119431");
  await expect(page.getByRole("heading", { name: "Iambic Therapeutics", level: 1, exact: true })).toBeVisible();
  await rows(page, "listing", "prospectus", "summary", "docs");
  const since = page.getByTestId("ipo-listing");
  await expect(since).toContainText("$16.00");
  await expect(since).toContainText("$19.50");
  await expect(since).toContainText(/\+21\.9%/);
  await expect(since.getByRole("link", { name: /company page/ })).toHaveAttribute("href", "/research/US/IAM");
  await expect(page.getByTestId("ipo-proceeds")).toContainText("We estimate that the net proceeds");
  await expect(page.getByTestId("ipo-facts")).toContainText("9,375,000");
  await expect(page.getByTestId("ipo-docs").getByRole("link", { name: /Final prospectus \(424B4\)/ })).toHaveAttribute("href", /^https:\/\/www\.sec\.gov\//);
  await expect(page.getByTestId("ipo-summary")).toContainText("isn't written yet");                    // written by the job, or on request
  await sane(page, errors);
  await page.screenshot({ path: `${SHOTS}/ipo-detail-us-${info.project.name}.png`, fullPage: true });
});

test("A Free account sees the lists and the facts, and the summary and the alerts locked on the Basic plan", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const who = sessionFor(free(phone));
  const errors = await open(page, "/invest/ipos", "Open now 1", who);
  await openRow(page, "open");
  await page.getByTestId("ipo-alert-link").click();
  const alerts = page.getByTestId("ipo-alerts");
  await expect(alerts.locator(".plan-note")).toContainText("IPO alerts are on the Basic plan");
  await expect(page.locator(".plan-note")).toHaveCount(1);                                                                    // one lock note on the page: the card's own
  await expect(page.locator(".page-lock")).toHaveCount(0);
  await expect(alerts.getByRole("checkbox", { name: /Message me/ })).toHaveCount(0);
  await expect(page.locator("[data-ipo=in-bonfig]").filter({ visible: true }).first()).toContainText("46.06 times");        // the bids are free
  await sane(page, errors);
  await page.screenshot({ path: `${SHOTS}/ipos-free-${info.project.name}.png`, fullPage: true });

  expect((await request.put(`${API}/invest/ipos/alerts`, { headers: { Authorization: `Bearer load-${free(phone)}` }, data: { on: true, events: ["open"], markets: ["IN"], sme: false } })).status()).toBe(402);

  await page.goto("/invest/ipos/in-bonfig");
  await rows(page, "bids", "owners", "objects", "summary");
  await expect(page.getByTestId("ipo-promoters")).toContainText("Sonia Bonfiglioli");               // the tables and bids stay free
  await expect(page.getByTestId("ipo-objects")).toContainText("The objects of the Offer are to");
  await expect(page.getByTestId("ipo-objects")).toContainText("Page 111 of the PDF");
  await expect(page.getByTestId("ipo-bids")).toContainText("46.06 times");
  const sum = page.getByTestId("ipo-summary");
  await expect(sum).toContainText("The summary of the offer document is on the Basic plan");
  await expect(page.getByTestId("locked-preview")).toContainText("How its revenue splits by business segment");
  await expect(sum.getByTestId("ipo-sum-segments")).toHaveCount(0);
  await expect(page.locator(".page-lock")).toHaveCount(0);                                                                    // one lock note on the page, not two
  await sane(page, errors);
  await page.screenshot({ path: `${SHOTS}/ipo-detail-free-${info.project.name}.png`, fullPage: true });
});


test("An IPO's page is a table for every block: a full red herring prospectus read into the objects, risks, indicators, holders and peers", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/invest/ipos/in-sfctech", "Bids received", sessionFor(free(phone)));
  await expect(page.getByRole("heading", { name: "SFC Environmental Technologies", level: 1, exact: true })).toBeVisible();
  await rows(page, "issue", "bids", "objects", "owners", "holding", "years", "kpis", "peer-kpis", "peers", "risks", "docs");
  const terms = page.getByTestId("ipo-terms");
  await expect(terms).toContainText("Fresh issue");
  await expect(terms).toContainText("₹668 cr");                                                   // 400 + 268 crore
  // the objects with their amounts and share of the fresh issue
  const objects = page.getByTestId("ipo-objects");
  await expect(objects.getByRole("row", { name: /Prepayment of all or a portion.*42\.23.*10\.6%/ })).toBeVisible();
  await expect(objects.getByRole("row", { name: /Funding our working capital.*74\.92.*18\.7%/ })).toBeVisible();
  await expect(objects.getByRole("row", { name: /General corporate purposes.*Not given/ })).toBeVisible();
  // the risks: every one in the table, each with its page
  const risks = page.getByTestId("ipo-risks");
  await expect(risks).toContainText("top 10 customers");
  await expect(risks.getByRole("row", { name: /We derive a significant part of our revenue.*31$/ })).toBeVisible();
  await expect(risks.locator("tbody tr")).toHaveCount(12);
  // (30 Dec 2026, one IPO as approved: the risks are one box, with every one of them in it; the short list of five over it is gone)
  // the key indicators beside the peers, and the price to earnings against them
  await expect(page.getByTestId("ipo-kpis")).toContainText("Order book");
  await expect(page.getByTestId("ipo-peer-kpis")).toContainText("Thermax");
  const peers = page.getByTestId("ipo-peers");
  await expect(peers.getByRole("row", { name: /Thermax Limited.*52\.0×/ })).toBeVisible();
  await expect(peers.getByRole("row", { name: /SFC Environmental Technologies Limited.*17\.9×/ })).toBeVisible();      // ₹296 over ₹16.52 a share
  // who holds the shares before the offer, with the document's own sub-totals
  const holding = page.getByTestId("ipo-holding");
  await expect(holding.getByRole("row", { name: /Sub-total \(A\).*4,00,19,595.*42\.84%/ })).toBeVisible();
  await expect(holding.getByRole("row", { name: /Promoters and promoter group.*48\.18%/ })).toBeVisible();      // the split: (A) + (B) (LO1-2)
  await expect(holding.getByRole("row", { name: /Public and other holders.*51\.81%/ })).toBeVisible();
  await expect(page.getByTestId("ipo-financials")).toContainText("Earnings per share, basic");
  // no list of facts and no empty tile: every card has a table
  for (const id of ["ipo-terms", "ipo-bids", "ipo-objects", "ipo-promoters", "ipo-holding", "ipo-financials", "ipo-kpis", "ipo-peers", "ipo-risks", "ipo-docs"])
    await expect(page.getByTestId(id).locator("table").first()).toBeVisible();
  await sane(page, errors);
  if (phone) await touchable(page);
  await page.screenshot({ path: `${SHOTS}/ipo-detail-sfc-${info.project.name}.png`, fullPage: true });

  // an issue that has not opened has the whole timetable as a table, with SEBI's rule beside each day it gives (the refund and credit day too)
  await page.goto("/invest/ipos/in-mksons");
  await rows(page, "issue");
  const dates = page.getByTestId("ipo-dates");
  // (changed on purpose, 30 Dec 2026: on a phone the rule stands under the name of its day, before the date, not in a third column four words wide)
  await expect(dates.getByRole("row", { name: phone ? /Money unblocked or refunded, shares credited.*two working days after bidding closes.*\(expected\)/ : /Money unblocked or refunded, shares credited.*\(expected\).*two working days after bidding closes/ })).toBeVisible();
  await expect(dates.getByRole("row", { name: phone ? /Listing.*three working days.*\(expected\)/ : /Listing.*\(expected\).*three working days/ })).toBeVisible();
  await expect(dates.getByRole("columnheader", { name: "Rule" })).toHaveCount(phone ? 0 : 1);

  // an issue whose exchange bid table leaves out the anchor portion says so beside the whole issue
  await page.goto("/invest/ipos/in-blspoly");
  await rows(page, "issue");
  await expect(page.getByTestId("ipo-terms")).toContainText("₹255 cr");
  await expect(page.getByTestId("ipo-terms")).toContainText("bid table covers ₹179 cr");
  await expect(page.getByTestId("ipo-terms")).toContainText("51,00,000 shares");
});

// one of every kind of issue the lists hold (O7): main board open, upcoming, closed, listed, an SME issue, one the exchange withdrew or postponed,
// a Social Stock Exchange raise, a draft filing with no dates, and the US kinds: each opens with its terms as a table and nothing broken
const KINDS: [string, string][] = [
  ["in-bonfig", "Bonfiglioli Transmissions Limited"], ["in-mksons", "M. K. Sons Fine Jewels Limited"], ["in-sfctech", "SFC Environmental Technologies Limited"],
  ["in-blspoly", "BLS Polymers Limited"], ["in-bse-4907", "Wiscon Industries Limited"], ["in-bse-4902", "Core4 Engineers Limited"],
  ["in-zetwerk", "Zetwerk Manufacturing Businesses Limited"], ["in-tonbo", "Tonbo Imaging Limited"], ["in-zenith", "Zenith Foods Limited"],
  ["in-orbit", "Orbit Textiles Limited"], ["in-momsbelief", "Rays of Belief Limited"], ["in-f-105347", "Hunger Pangs Limited"],
  ["us-1100000-1", "Northfield Biologics, Inc."], ["us-1273626-119431", "Iambic Therapeutics, Inc."], ["us-1403574-119467", "City Therapeutics, Inc."],
  ["us-1407089-119692", "Nodthera Inc."],
];
test("every kind of issue opens as tables with nothing broken, on a desktop and a phone", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, `/invest/ipos/${KINDS[0][0]}`, KINDS[0][1], sessionFor(basic(phone)));
  for (const [id, name] of KINDS) {
    await page.goto(`/invest/ipos/${id}`);
    // (Release 241: the title is the company's name without "Limited", as the picture has it; its full name is the first row of the issue's table)
    await expect(page.getByRole("heading", { name: name.replace(/,? (Limited|Inc\.)$/, ""), level: 1, exact: true })).toBeVisible({ timeout: 30_000 });
    await rows(page, "issue");
    await expect(page.getByTestId("ipo-terms").locator("tbody tr").first()).toContainText(name);
    await expect(page.getByTestId("ipo-terms").locator("table").first(), `${id}: the terms are a table`).toBeVisible();
    await expect(page.getByTestId("behind"), `${id}: one card of closed tables`).toHaveCount(1);      // (was: no tiles or lists; the picture's strip of figures is the owner's own, Release 241)
    const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: document.documentElement.clientWidth }));
    expect(scroll, `${id}: scrolls sideways`).toBeLessThanOrEqual(width + 1);
    const text = await page.locator("main").innerText();
    for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/]) expect(text, `${id}: "${bad}"`).not.toMatch(bad);
    if (!phone) await page.screenshot({ path: `${SHOTS}/kind-${id}.png`, fullPage: true });
  }
  expect(errors).toEqual([]);
});

// Release 241, picture 71: the picture itself, the reminder for one issue, and the small company's document read in full (Conceptia Technologies' real pages stand behind Wiscon)
test("one IPO's picture: the dates, who owns it, who the shares are for, what the owners paid, the cases, and a reminder for this issue alone", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", auth = { Authorization: `Bearer load-${basic(phone)}` };
  expect((await request.put(`${API}/invest/ipos/alerts`, { headers: auth, data: { on: false, events: ["open", "close", "allotment", "listing"], markets: ["IN"], sme: false, issues: [] } })).ok()).toBeTruthy();
  const errors = await open(page, "/invest/ipos/in-bse-4907", "Who the shares are kept for", sessionFor(basic(phone)));
  const pic = page.getByTestId("ipo-picture");
  await expect(pic.getByTestId("ipo-kept")).toContainText(/Anchor investors\s*7,36,000/);
  await expect(pic.getByTestId("ipo-kept")).toContainText("Prospectus, page 55.");
  // (30 Dec 2026, one IPO as approved: what the owners paid, the cases and the document's words are in their boxes)
  await openRow(page, "owners");                         // (a press on its box, as a reader does: with every part shown, a box has nothing to press and the address says so)
  await expect(page.getByTestId("ipo-paid")).toContainText("₹12.50");
  await expect(page.locator("main .btn:not(.quiet):visible"), "one filled button").toHaveCount(1);
  await expect(page.getByRole("link", { name: "Prospectus", exact: true })).toHaveAttribute("href", /^https:\/\/www\.sebi\.gov\.in\//);
  // the issue's own terms are always shown; a press on the risks' box opens it and the address keeps it
  await expect(page.locator("#issue")).toHaveAttribute("data-open", "");
  await openRow(page, "risks");
  await expect(page.getByTestId("ipo-risks")).toBeVisible();
  await expect(page).toHaveURL(/open=risks/);
  await openRow(page, "cases");
  await expect(page.getByTestId("ipo-cases-table").getByRole("row", { name: /Company.*tax.*7/i }).first()).toBeVisible();
  await expect(page.getByTestId("ipo-cases-table")).toContainText("10.77");
  await openRow(page, "words");
  await expect(page.getByTestId("ipo-words")).toContainText("Our top 10 suppliers accounted for");
  await rows(page, "split", "years", "cases", "words");
  await expect(page.getByTestId("ipo-split").getByRole("row", { name: /market maker.*1,31,200/i })).toBeVisible();
  await expect(page.getByTestId("ipo-cases-table").getByRole("row", { name: /Possible dues, in all.*10\.79/ })).toBeVisible();

  await page.getByTestId("ipo-remind").click();
  const kept = page.waitForResponse((r) => r.url().endsWith("/invest/ipos/alerts") && r.request().method() === "PUT");
  await page.getByTestId("ipo-remind-box").getByRole("checkbox", { name: /Message me when this issue opens/ }).click();
  await kept;
  await expect(page.getByTestId("ipo-remind")).toContainText("Reminder on");
  const back = await (await request.get(`${API}/invest/ipos/alerts`, { headers: auth })).json();
  expect([back.on, back.issues]).toEqual([false, ["in-bse-4907"]]);                              // the general alert stays as it was
  await page.keyboard.press("Escape");
  await sane(page, errors);
  if (phone) await touchable(page);
});
