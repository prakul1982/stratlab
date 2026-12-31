import { expect, test, type Page } from "@playwright/test";
import { boxOpen } from "./calm-kit";

// The public landing page, signed out: the three spaces (Trade first), alerts, plans that say exactly what the server's plans.py
// enforces, the FAQ, and nothing a public page must never say (data sources, advice words).
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";

test.use({ timezoneId: "Asia/Kolkata" });     // an Indian visitor: prices in rupees

async function open(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto("/");
  // the landing page's own heading, inside .lp (R8V-008: the start-up block's h1 now has the same words as the page's)
  // (updated on purpose, NAV3, CX-1: one promise in the hero)
  await expect(page.locator(".lp").getByRole("heading", { name: /Is your trading idea skill or luck/ })).toBeVisible({ timeout: 30_000 });
  return errors;
}

test("landing: the three spaces with Trade first, alerts, plans, FAQ and markets", async ({ page }) => {
  const errors = await open(page);
  // (changed on purpose, 30 Dec 2026, the approved landing page, picture 61: Trade, Options, the markets, Invest, Money and Alerts are the six boxes of "Everything inside", in that order, each keeping its address, its heading and
  // every tool it named; one is open at a time, so each is opened before it is read)
  const order = ["try", "checks", "pricing", "faq"], inside = page.getByRole("group", { name: "Everything inside StratLab" }).locator("details");
  await expect(inside).toHaveCount(6, { timeout: 30_000 });
  expect(await inside.locator("> summary").evaluateAll((els) => els.map((e) => e.id))).toEqual(["trade", "options", "markets", "invest", "money", "alerts"]);
  const box = async (id: string) => { const b = inside.filter({ has: page.locator(`summary#${id}`) }); if ((await b.getAttribute("open")) == null) await b.locator("> summary").click(); await expect(b.locator(".kb-pane")).toBeVisible(); return b; };
  for (const [id, heading] of [["trade", /From a sentence/], ["invest", /Start with any company/], ["money", /What you own/], ["alerts", /Hear about it/]] as const)
    await expect((await box(id)).getByRole("heading", { level: 2, name: heading }), id).toBeVisible();
  for (const [id, heading] of [["pricing", /^Free (to start|during early access|until)|^Every Pro feature/], ["faq", /Good to know/]] as const) {
    const sec = page.locator(`section#${id}`);
    await expect(sec, id).toHaveCount(1);
    await expect(sec.getByRole("heading", { level: 2, name: heading })).toBeVisible();
  }
  // the sections, and the menu, go Trade, Invest, Money: the strategy lab is where StratLab began
  expect(await page.locator("main section[id]").evaluateAll((els) => els.map((e) => e.id).filter((id) => id !== "top"))).toEqual(order);
  // (updated on purpose, NAV3/LIVE9A-019: the header is the public menu, the same on every public page; the sections stay in this order)
  // (changed on purpose, 30 Dec 2026, the approved menu: Tax is in it; About and Contact are at the foot of every page)
  await expect(page.locator('nav[aria-label="Site"] a')).toHaveText(["Companies", "Themes", "Library", "Tax", "Plans", "Blog", "Help"]);
  await expect(page.locator(".lp-space")).toHaveText([/Trade/, /Invest/, /Money/]);
  await expect(page.locator(".lp-space .lp-space-list li"), "each space lists three things it does").toHaveCount(9);
  await expect(await box("options")).toContainText("Paper trade option structures");
  // what search engines and link previews show says the same
  await expect(page).toHaveTitle("Backtest trading ideas on Indian and US stocks · StratLab");      // (changed on purpose, conv101 P9: what StratLab is, in the owner's "Page · StratLab" pattern)
  for (const sel of ['meta[name="description"]', 'meta[property="og:description"]']) await expect(page.locator(sel)).toHaveAttribute("content", /trad/i);
  // what ships today, one line each
  // everything is still there, each list whole in its box
  // (updated on purpose, NAV3, CX-1: the folds name what is in them, "Every Trade tool", with no "16 more tools" count anywhere on the page)
  for (const t of await page.locator("summary").allInnerTexts()) expect(t, "a teaser count").not.toMatch(/\d+ more\b/i);
  const research = await box("invest");
  for (const t of ["Companies", "Full analysis", "Results calendar", "Corporate actions", "Deals and insider trades", "Surveillance lists", // (changed on purpose, ux128 B-010: one name, "Companies", on the landing page, /stocks, the menu and the blog)
    "Filings and red flags", "Screens", "Stage 2 scan", "Sector rotation", "Market breadth", "Price charts", "ETF price vs NAV",
    "IPOs", "Business updates", "Named holders", "Stock lending fees", "Themes", "Company decks", "Market mood", "Research posts"]) await expect(research.getByText(t, { exact: true })).toBeVisible();
  const portfolio = await box("money");
  for (const t of ["My Holdings", "Tax report", "Mutual funds", "Fund costs", "Net worth", "Tax tools", "US stocks in Indian tax", "ITR-ready export", "Money calendar",
    "Test a SIP", "Rates after tax", "Share cards and invites"]) await expect(portfolio.getByText(t, { exact: true })).toBeVisible();
  await expect(portfolio).toContainText("Zerodha");
  await expect(portfolio).toContainText("Groww");
  await expect(portfolio).toContainText("ZIP");
  await expect(portfolio).toContainText("Not a filed return");
  const trade = await box("trade");
  for (const t of ["Walk-forward test", "Options, live", "Paper trading", "Strategy library", "Positioning", "Trade journal", "Greeks and what-if", "F&O changes",
    "Stock futures", "Closing auction", "Market events", "Chart replay", "Forward test", "Compare experiments"]) await expect(trade.getByText(t, { exact: true })).toBeVisible();
  await expect((await box("markets")).locator(".lp-market")).toHaveCount(11);
  const alerts = await box("alerts");
  for (const t of ["Stock alerts", "Results and corporate actions", "Market breadth", "Advance tax", "Money calendar", "Newsletters", "F&O changes", "ETF price vs NAV", "IPOs", "Market events", "Stock futures and margin funding"]) await expect(alerts.getByText(t, { exact: true })).toBeVisible();
  // each box says how many it holds, and holds that many
  for (const b of [trade, research, portfolio, alerts]) await expect(b.locator(".lp-tiles > li")).toHaveCount(Number(await b.locator(".behind-n").textContent()));
  await expect(page.locator("#faq details:not(.lp-phone-fold)")).not.toHaveCount(0);
  // the questions themselves (on a phone those past the fifth sit in one fold of their own: LIVE5 partial)
  expect(await page.locator("#faq details:not(.lp-phone-fold)").count(), "the FAQ stays short").toBeLessThanOrEqual(10);
  // the option chains StratLab records, as the server records them
  // (R5V-019, R80-001: one listed contract backtests on its own prices (Pro); strike-picking strategies are paper traded only)
  const options = page.locator("#faq details:not(.lp-phone-fold)", { hasText: "Can I backtest options?" });
  await options.locator("summary").click();
  // (changed on purpose, feat109: options structures backtest on the exchanges' end-of-day files)
  await expect(options).toContainText("end-of-day prices");
  await expect(options).toContainText("Options can be paper traded too");
  await expect(options).toContainText("a single listed futures or options contract");
  // the invite rule, in the backend's own numbers (R5V-019: the owner's longer wording was one sentence nobody could follow;
  // unit/seo.test.mjs checks each number against app/invite_rewards.py)
  const invites = page.locator("#faq details:not(.lp-phone-fold)", { hasText: "How do invite rewards work?" });
  await invites.locator("summary").click();
  await expect(invites).toContainText("You and a friend can each get a free month of Basic.");
  await expect(invites).toContainText("uses StratLab on 3 different days in their first 14 days");
  await expect(invites).toContainText("for your first 2 paying friends in 12 months");
  await expect(invites).toContainText("each further paying friend gives you 8 days free, up to 8 times in 12 months");
  await expect(portfolio).not.toContainText("12 free months");
  // Options, live now says the after-charges figures itself (the "After charges" tool joined it)
  await expect(trade).toContainText("most it can make or lose after every charge");
  expect(errors).toEqual([]);
});

test("landing: the plans match the server's plans exactly", async ({ page, request }) => {
  const plans = await (await request.get(`${API}/plans`)).json();
  await open(page);
  for (const id of ["free", "basic", "pro"]) {
    const card = page.locator(`.lp-price[data-plan="${id}"]`);
    await expect(card).toBeVisible();
    await expect(card.locator(".lp-amount")).toContainText(`₹${plans[id].price.toLocaleString("en-IN")}`);
    const p = plans[id];
    if (p.backtests_per_month != null) await expect(card).toContainText(`${p.backtests_per_month} backtests`);
    else await expect(card).toContainText("Unlimited backtests");
  }
  // LIVE4-020: the cards show the Plans page's five lines; every feature, with each limit, is in the fold under them
  // (updated on purpose, FREE-TIER: Free keeps 1 saved screen, said in the singular)
  await expect(page.locator('.lp-price[data-plan="free"]')).toContainText(`${plans.free.stock_alerts} stock alerts, ${plans.free.screens} saved screen, ${plans.free.holdings} holdings`);
  // (changed on purpose, price102: the owner's GTM P2, Free's card line names its one theme deck a month as a PDF)
  await expect(page.locator('.lp-price[data-plan="free"]')).toContainText(`${plans.free.deepdives_per_month} company analysis and ${plans.free.decks_per_month} theme deck (PDF) a month, ${plans.free.ai_reads_per_day} AI reads a day`);
  await expect(page.locator('.lp-price[data-plan="pro"]')).toContainText(`Paper trade ${plans.pro.live_limit} strategies`);
  const all = page.getByTestId("all-features");
  await all.locator("summary").click();
  for (const id of ["free", "basic", "pro"]) await expect(all.locator(`[data-plan="${id}"]`)).toContainText(`${plans[id].stock_alerts} stock alerts`, { timeout: 15_000 });
  await expect(all.locator('[data-plan="free"]')).toContainText(`up to ${plans.free.holdings} holdings`);
  await expect(all.locator('[data-plan="basic"]')).toContainText(`${plans.basic.screens} saved screens, ${plans.basic.holdings} holdings`);
  // what's on sale is the server's one answer (plans.offer_state via /pricing): the fake world has no payments, so the
  // page says paid plans open soon, sells nothing and promises no invoices, renewals or yearly prices; and never that
  // paid features are open to everyone (they are locked by plan, payments on or not: the owner, 7 Oct)
  const offer = (await (await request.get(`${API}/pricing`)).json()).offer;
  expect(offer.mode).toBe("early");
  const pricing = page.locator("#pricing");
  // 31 Dec 2026: the notes under the cards are in a box with its own heading, "About the plans"; the section's own heading is the first
  await expect(pricing.getByRole("heading", { level: 2 }).first()).toHaveText("Free to start. Paid plans open soon.");
  await expect(pricing).toContainText("Basic and Pro aren't on sale yet");
  await expect(pricing).toContainText(/ask us at support@stratlab\.studio for early access/i);
  await expect(pricing).not.toContainText(/every feature is open|open to everyone until/);
  expect(offer.free_now.backtests_per_month).toBe(plans.free.backtests_per_month);       // Free's own limits apply
  for (const id of ["basic", "pro"]) {
    await expect(page.locator(`.lp-price[data-plan="${id}"]`)).toContainText("Opens soon");
    await expect(page.locator(`.lp-price[data-plan="${id}"]`).getByRole("button")).toHaveCount(0);
  }
  await expect(pricing).not.toContainText(/Start with (Basic|Pro)|Cancel any time|GST invoice|Paying yearly/);
  await expect(pricing).toContainText("Rupee prices include 18% GST.");
  // the full lists (in the fold opened above, LIVE4-020) carry every limit and each space's paid tools on the plan that adds them
  await expect(all.locator('[data-plan="free"]')).toContainText(`${plans.free.mf_schemes} mutual funds and ${plans.free.networth_items} net worth entries`);
  await expect(all.locator('[data-plan="free"]')).toContainText(`your last ${plans.free.journal_trades} trades`);
  await expect(all.locator('[data-plan="basic"]')).toContainText("full trade journal");
  await expect(page.locator('.lp-price[data-plan="basic"]')).toContainText("Full trade journal");
  await expect(page.locator('.lp-price[data-plan="pro"]')).toContainText("ITR export");   // LIVE7B-026: the Pro card names advance tax, long-term exemption and ITR export (updated on purpose)
  for (const card of await page.locator(".lp-price").all()) expect(await card.locator("li").count()).toBe(5);            // the Plans page's five lines
});

test("landing: facts only, no data sources, fits the screen", async ({ page }) => {
  await open(page);
  const text = await page.locator("body").innerText();
  // the user's own broker (Zerodha, Groww…) is fine to name; where the data comes from never is
  for (const bad of [/\bKite\b/, /Yahoo/i, /Screener\.in/i, /Finnhub/i, /Coinbase/i, /Wikipedia/i, /Google News/i, /\bEDGAR\b/]) expect(text, `${bad} on the landing page`).not.toMatch(bad);
  for (const bad of [/\bstrong buy\b/i, /\btarget price\b/i, /\bundervalued\b/i, /\bovervalued\b/i, /\bbest stocks\b/i, /\bmultibagger\b/i, /\baccumulate\b/i,
    /\bNaN\b/, /\bundefined\b/, /\[object Object\]/]) expect(text, `${bad} on the landing page`).not.toMatch(bad);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  // on a phone every button and stand-alone link is big enough for a finger
  if (width < 700) {
    const small = await page.evaluate(() => Array.from(document.querySelectorAll("button, a, summary, [role=button]")).filter((el) => {
      const b = el.getBoundingClientRect();
      if (!b.width || !b.height || el.closest("p, li") || getComputedStyle(el).display === "inline" || el.classList.contains("skip-link")) return false;   // (the skip link is only there for the keyboard)
      return b.height < 40;                // a finger needs 40px (R5V-016; it was 32)
    }).map((el) => `${el.tagName.toLowerCase()} "${(el.textContent || "").trim().slice(0, 30)}" ${Math.round(el.getBoundingClientRect().height)}px`));
    expect(small, "controls too small to tap").toEqual([]);
  }
});

test("landing: no fake buttons, no card that looks picked, the bitcoin sign, and a menu on a phone", async ({ page }, info) => {
  const errors = await open(page);
  // (changed on purpose, 30 Dec 2026, the approved landing page: the sample is in the "Company research" box)
  const inside = page.getByRole("group", { name: "Everything inside StratLab" }).locator("details"), box = (id: string) => inside.filter({ has: page.locator(`summary#${id}`) });
  await box("invest").locator("> summary").click();
  // the research sample's button is a real button that says it goes to Google, then opens the idea builder (the sample is
  // a made-up company, so the button names none) (R5V-002, R5V-011)
  const idea = page.locator(".lp-rmock").getByRole("button", { name: /Continue with Google to test it/ });
  await expect(idea).toBeVisible();
  expect(await page.locator(".lp-fake-btn").count()).toBe(0);
  // tags under the Money cards and the options card read as labels, not links: not blue, not bold
  await box("money").locator("> summary").click();
  const tag = box("money").locator(".kb-tag").first();
  await expect(tag).toBeVisible();
  const [weight, color, blue] = await tag.evaluate((el) => [getComputedStyle(el).fontWeight, getComputedStyle(el).color,
    getComputedStyle(document.querySelector(".lp-space-go")!).color]);
  // (changed on purpose, 30 Dec 2026: the site's one tag is a small filled label in 600; what sets it apart from a link is its own ground, and that it is neither blue nor underlined)
  expect(Number(weight)).toBeLessThanOrEqual(600);
  expect(await tag.evaluate((el) => [getComputedStyle(el).backgroundColor !== "rgba(0, 0, 0, 0)", getComputedStyle(el).textDecorationLine, el.closest("a") === null])).toEqual([true, "none", true]);
  expect(color).not.toBe(blue);
  // the three space cards have the same border: none looks selected
  const borders = await page.locator(".lp-space").evaluateAll((els) => els.map((e) => getComputedStyle(e).borderTopColor));
  expect(new Set(borders).size).toBe(1);
  // crypto's sign is drawn (the fonts' fallback drew the baht's ฿)
  await box("markets").locator("> summary").click();
  const crypto = box("markets").locator(".lp-market", { hasText: "Crypto" });
  await expect(crypto.locator("svg.lp-btc")).toHaveCount(1);
  await expect(box("markets")).not.toContainText("฿");
  if (info.project.name === "phone") {
    await expect(page.locator('nav[aria-label="Site"]')).toBeHidden();
    // its name is its visible word, and it is at least 40px to tap (R5V-016)
    const summary = page.locator(".lp-menu > summary");
    await expect(summary).toHaveText("Menu");
    expect((await summary.boundingBox())!.height).toBeGreaterThanOrEqual(40);
    await summary.click();
    // (updated on purpose, NAV3/LIVE9A-019: the public menu, as on every public page)
    const menu = page.getByRole("navigation", { name: "Site (menu)" });
    // (changed on purpose, 30 Dec 2026, the approved menu: Tax is in it; About and Contact are at the foot of every page)
    await expect(menu.getByRole("link")).toHaveText(["Companies", "Themes", "Library", "Tax", "Plans", "Blog", "Help"]);
    await page.keyboard.press("Escape");                                          // Esc closes it, and focus goes back to the button
    await expect(menu).toBeHidden();
    await expect(summary).toBeFocused();
    await summary.click();
    await expect(menu).toBeVisible();
    await page.locator("h1").click({ position: { x: 5, y: 5 } });                 // so does a tap outside
    await expect(menu).toBeHidden();
    await summary.click();
    await menu.getByRole("link", { name: "Plans" }).click();
    await expect(menu).toBeHidden();
    await expect(page.locator("#pricing")).toBeInViewport();
  } else await expect(page.locator(".lp-menu")).toBeHidden();
  expect(errors).toEqual([]);
});

test("landing: the sample cards are labelled illustrations of made-up companies, never a real company with invented numbers", async ({ page }) => {
  const errors = await open(page);
  const cards = page.locator(".lp-rmock");          // the three space cards' pictures went with the intro (LAND-2)
  await expect(cards).toHaveCount(1);
  await expect(page.locator(".lp-space .lp-illus"), "the intro's columns hold words, not invented figures").toHaveCount(0);
  for (const card of await cards.all()) {
    // the label is in the card, readable: body-sized ink, not 12px grey
    const label = card.locator(".lp-illus");
    await expect(label).toHaveText(/^Illustration: (a )?made-up/);
    const [size, color, muted] = await label.evaluate((el) => [parseFloat(getComputedStyle(el).fontSize), getComputedStyle(el).color,
      getComputedStyle(document.querySelector(".muted")!).color]);
    expect(size, "the illustration label's size").toBeGreaterThanOrEqual(13);
    expect(color, "the illustration label isn't the grey of fine print").not.toBe(muted);
    // no real company, ticker or exchange beside the made-up figures, and no "today" on a made-up price
    const text = await card.innerText();
    for (const bad of [/RELIANCE/i, /NVIDIA/i, /\bNVDA\b/, /\bNASDAQ\b/, /\bNSE\b/, /BTC/, /\btoday\b/i, /\b\d{1,2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b/])
      expect(text, `${bad} in a sample card`).not.toMatch(bad);
  }
  expect(errors).toEqual([]);
});

test("landing: the intro under the hero shows the three spaces and three steps, with no 'What StratLab is' sentence (LAND-2, LIVE3-023)", async ({ page }, info) => {
  const errors = await open(page);
  const intro = page.locator("section.lp-spaces-sec");
  // LIVE3-023 / LIVE2-011 (owner, 4 Nov): the "What StratLab is" heading and its sentence are cut (they restated the hero); the
  // space names and "How it works" are the section's headings, straight under the page's one h1
  await expect(intro).toBeVisible();
  await expect(page.getByRole("heading", { name: "What StratLab is" })).toHaveCount(0);
  await expect(page.locator("main")).not.toContainText("a lab for testing trading ideas and understanding your own money");
  // (changed on purpose, 30 Dec 2026, the approved landing page: each space's name has its few words beside it; the four checks and "Everything inside" follow the three steps, and the rules' picture arrives between them)
  await expect(intro.locator(".lp-space h2")).toHaveText([/^Trade\b/, /^Invest\b/, /^Money\b/]);
  await expect(intro.getByRole("heading", { level: 2, name: "How it works" })).toBeVisible();
  await expect(intro.locator(".lp-space").getByRole("heading", { level: 3 })).toHaveCount(0);
  await expect(page.locator("h1")).toHaveCount(1);
  await expect(intro.locator(".lp-steps li")).toHaveCount(3);
  await expect(intro.locator(".lp-steps li").first()).toContainText("plain words");
  await expect(intro).toContainText("upload your files, then see your value, gains and tax worked out");
  // LIVE2-011: no "what makes it different" trio any more: the Trade and Money sections say those things once
  await expect(intro.locator(".lp-tool")).toHaveCount(0);
  // right under the hero: the section starts within a screen and a half, and comes before every other section
  const top = (await intro.boundingBox())!.y;
  expect(top, "the intro is close under the hero").toBeLessThan(info.project.name === "phone" ? 1700 : 1330);          // (changed on purpose, rel108 merging lane-first121 and lane-ux124: the hero's new first line and the sample card's example note make the hero 10px taller: 1300 to 1330)
  expect(top).toBeLessThan((await page.locator("#trade").boundingBox())!.y);
  // three columns side by side on a desktop, stacked on a phone, and never a sideways scroll
  const xs = await page.locator(".lp-space").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().left)));
  if (info.project.name === "phone") expect(new Set(xs).size, "the columns stack").toBe(1);
  else expect(new Set(xs).size, "three columns").toBe(3);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  // the "See Trade" link goes to Trade
  await intro.getByRole("link", { name: /See Money/ }).click();
  await expect(page.locator("#money")).toBeInViewport();
  expect(errors).toEqual([]);
});

test("landing: dark mode draws on a dark background", async ({ page }) => {
  await page.emulateMedia({ colorScheme: "dark" });
  await page.addInitScript(() => { try { localStorage.setItem("stratlab-theme", "dark"); } catch { /* storage off */ } });
  await open(page);
  const bg = await page.evaluate(() => getComputedStyle(document.querySelector(".lp")!).backgroundColor);
  const [r, g, b] = (bg.match(/\d+/g) ?? ["255", "255", "255"]).map(Number);
  expect((r + g + b) / 3, `background ${bg}`).toBeLessThan(80);
  await expect(page.locator("#pricing .lp-price")).toHaveCount(3);
});

// ---- the public-site audit (DK-003 to DK-015) ----

test("/plans: one heading and one line, the cards in view, the public header, indexed with its own address, aligned tables (DK-004, DK-005, DK-006)", async ({ page }, info) => {
  const errors = await open(page).then(async (e) => { await page.goto("/plans"); return e; });
  await expect(page.locator(".lp").getByRole("heading", { level: 1 })).toHaveText("Plans and prices", { timeout: 30_000 });
  await expect(page.locator(".lp").getByRole("heading", { level: 2, name: /Free to start|Plans/ })).toHaveCount(0);      // no second heading above the cards
  await expect(page.locator(".lp-sec-first .eyebrow")).toHaveCount(0);
  const free = page.locator('.lp-price[data-plan="free"]');
  await expect(free).toBeVisible();
  const top = (await free.boundingBox())!.y;
  if (info.project.name !== "phone") expect(top, "the cards start above the fold").toBeLessThan(420);
  // the same header as the other public pages
  // (updated on purpose, R44/AS1: one menu on every public page, components/PublicFrame.tsx PUBLIC_MENU)
  // (updated on purpose, NAV3/LIVE9A-019: the same list everywhere, the landing page's header and index.html's too; the logo is the way home)
  // (changed on purpose, 30 Dec 2026, the approved menu: Tax is in it; About and Contact are at the foot of every page)
  if (info.project.name !== "phone") await expect(page.locator('nav[aria-label="Site"] a')).toHaveText(["Companies", "Themes", "Library", "Tax", "Plans", "Blog", "Help"]);
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", "index, follow");
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute("href", "https://stratlab.studio/plans");
  // Free, Basic and Pro stand at the same x in each table (wide screens: a phone's tables scroll or wrap)
  if (info.project.name !== "phone") {
    // (updated on purpose, NAV3: the tables in view: the 12-row glance and, once opened, the full comparison's)
    await boxOpen(page, "row-by-row");          // (changed on purpose, 30 Dec 2026, the approved Plans page: the fold is a box)
    // (30 Dec 2026: the full comparison opens in a box of its own, a little narrower than the glance above it: its tables stand at one x, the glance's names over its own figures)
    const xs = await page.locator('#compare [data-plans-group="full"] table').evaluateAll((ts) => ts.filter((t) => (t as HTMLElement).offsetParent !== null).map((t) => [...t.querySelectorAll("thead th")].slice(1).map((th) => Math.round(th.getBoundingClientRect().x))));
    // one table per group of features since DP1-022 (Trading, Research and alerts, Money and tax) and the limits: every one
    // with its plan columns at the same place
    expect(xs.length).toBeGreaterThanOrEqual(3);
    for (const x of xs.slice(1)) expect(x).toEqual(xs[0]);
  }
  if (info.project.name === "phone") await boxOpen(page, "row-by-row");          // (changed on purpose, 30 Dec 2026, the approved Plans page: the fold is a box)
  await expect(page.getByRole("row", { name: /Paper trading sessions at a time/ })).toContainText("1 (5-market-day trial)");
  await expect(page.getByRole("row", { name: /Paper trading sessions at once/ })).toContainText("1 (5-market-day trial)");          // the glance's row says it too
  expect(errors).toEqual([]);
});

test("landing: Library and Companies are in the header, the menu and the footer; Invest links real company pages; Help has its own heading (DK-008, DK-009, DK-011)", async ({ page }) => {
  const errors = await open(page);
  await expect(page.locator(".lp-foot").getByRole("link", { name: "Strategy library" })).toHaveAttribute("href", "/library");
  await expect(page.locator(".lp-foot").getByRole("link", { name: "Companies" })).toHaveAttribute("href", "/stocks");
  await page.locator("summary#invest").click();          // (changed on purpose, 30 Dec 2026, the approved landing page: in the "Company research" box)
  const real = page.getByTestId("real-companies");
  await expect(real.getByRole("link", { name: "Reliance Industries" })).toHaveAttribute("href", "/stocks/in/RELIANCE");
  await expect(real.getByRole("link", { name: "Apple" })).toHaveAttribute("href", "/stocks/us/AAPL");
  await expect(page.locator("#faq").getByRole("link", { name: "the Contact page" })).toHaveAttribute("href", "/contact");
  // the pause button sits in the row of tabs, above the card, not floating under it
  const bar = (await page.locator(".lp-demo-bar").boundingBox())!, card = (await page.locator(".lp-demo-stack").boundingBox())!;
  const pause = (await page.getByRole("button", { name: /the examples/ }).boundingBox())!;
  expect(pause.y).toBeLessThan(card.y);
  expect(Math.abs(pause.y - bar.y)).toBeLessThan(bar.height);
  await page.goto("/help");
  await expect(page.locator("#faq").getByRole("heading", { level: 1 })).toHaveText("Help", { timeout: 30_000 });
  await expect(page.locator("#faq").getByRole("link", { name: "Contact us" })).toHaveAttribute("href", "/contact");
  await expect(page.locator("#faq details").first()).toBeVisible();
  expect(errors).toEqual([]);
});

test("/library: a result line, the checks and the figures on each card; one summary; no filter option without a strategy (DK-014, DK-015)", async ({ page, request }) => {
  const list = (await (await request.get(`${API}/public/library`)).json()).entries as { market: string; verdict: { verdict: string; checks?: { status: string }[] }; vs_hold?: { gap: number } | null }[];
  await page.goto("/library");
  await expect(page.getByTestId("lib-summary")).toBeVisible({ timeout: 30_000 });
  const behind = list.filter((e) => e.vs_hold && e.vs_hold.gap <= -0.05).length;
  const failed = list.filter((e) => (e.verdict.checks ?? []).some((c) => c.status === "fail")).length;
  await expect(page.getByTestId("lib-summary")).toHaveText(`${behind} of ${list.length} finished behind buy and hold · ${failed} failed a check`);
  // the explanation is on the page once, not on every card
  await expect(page.getByTestId("lib-checks-not-hold")).toHaveCount(1);
  // (changed on purpose, 30 Dec 2026, the approved picture 114: a card a rule, and every figure of every rule in one table, the box under them)
  await expect(page.getByTestId("rule-cards").locator("> li")).toHaveCount(list.length);
  await page.getByTestId("lib-every").locator("summary").click();
  const cards = page.locator(".lib-table tbody tr:not(.k-detail-row)");
  await expect(cards).toHaveCount(list.length);
  await expect(page.locator("main")).not.toContainText(/Passed: .*Not run:|Behind buy and hold by/);
  // a market filter that offers only markets that have a strategy, each with how many (MO-5b)
  const byMarket = new Map<string, number>();
  for (const e of list) byMarket.set(e.market, (byMarket.get(e.market) ?? 0) + 1);
  // (changed on purpose, rel106 merging lane-site115 LIVE20B-009: on a phone the verdict and market choices are in the Filters sheet; opened here to read them)
  const sheetBtn = page.getByTestId("filters-button");
  if (await sheetBtn.count()) await sheetBtn.click();
  // (changed on purpose, 30 Dec 2026: the market is a menu beside the others; the same choices with the same counts)
  const chips = (await page.getByLabel("Market").locator("option").allInnerTexts()).filter((t) => t !== "All markets");
  expect(chips.length, chips.join(" | ")).toBe(byMarket.size);
  for (const n of byMarket.values()) expect(chips.some((t) => t.endsWith(` · ${n}`)), chips.join(" | ")).toBe(true);
  await expect(cards.first().getByTestId("lib-gap")).toHaveText(/^[+−]?[\d,]+\.\d$/);          // the gap to buy and hold, in points, its own column
  await expect(cards.first().locator(".badge").first()).toContainText(/checks run|Lost money|Too few|Mixed|Failed/);
  await expect(cards.first().locator("td.k-num")).toHaveCount(5);          // its five figures, each in its column
  // each verdict option is one some strategy has
  const have = new Set(list.map((e) => e.verdict.verdict));
  const options = await page.getByLabel("Verdict").locator("option").evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value));
  for (const v of options.filter(Boolean)) expect(have.has(v), `${v} is offered with no strategy`).toBe(true);
  for (const v of have) expect(options, v).toContain(v);
});

test("landing: 'ten markets', 'facts, not tips' and 'never real orders' are never said twice, nor in the hero, under the button or in a list (VR5-owner-2)", async ({ page }) => {
  const errors = await open(page);
  const main = (await page.locator("main").innerText()).toLowerCase();
  const count = (t: string) => main.split(t).length - 1;
  // LIVE3-023 (owner, 4 Nov): the intro's sentence that said all three was cut as a restatement of the hero, so each is now said at most once
  expect(count("ten markets"), "ten markets").toBeLessThanOrEqual(1);
  expect(count("facts, not tips"), "facts, not tips").toBeLessThanOrEqual(1);
  expect(count("never real orders"), "never real orders").toBeLessThanOrEqual(1);
  const hero = (await page.locator(".lp-hero").innerText()).toLowerCase();
  expect(hero).not.toMatch(/ten markets|never tips|facts|real orders|paper trading only/);
  // (updated on purpose, NAV3, CX-1: the hero's line is the one promise, not "one place for trading ideas, company research and your own money")
  // (changed on purpose, Release 107: one plain line saying what StratLab is, then the try-out button)
  expect(hero).toContain("stratlab tests a trading idea on years of real prices after every charge");
  expect(errors).toEqual([]);
});
