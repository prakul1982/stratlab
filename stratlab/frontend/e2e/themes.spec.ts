import { expect, test, type Page } from "@playwright/test";

// The theme deep dive on the fake world (tests/fake_theme.py: a made-up "India steel and mining" map; the companies are the demo world's, with
// their own stored pages). Desktop and phone, each as its own fake Basic user. Checks what is drawn: every block of figures is a table, a company
// shows only where its own description puts it, a stale claim is gone, nothing sideways, no advice wording, no data provider named.
const ADVICE = /\b(strong buy|buy (the|this|it)|sell (the|this|it)|accumulate|avoid (the|this)|undervalued|overvalued|target price|we recommend)\b/i;      // advice, not the word "sell" in "generators sell electricity"
const PROVIDERS = /kite|zerodha|yahoo|screener\.in|finnhub|trendlyne|nseindia/i;
const SHOTS = process.env.E2E_SHOTS;
const THEME_URL = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining");

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}

async function open(page: Page, n: number, scheme: "light" | "dark" = "light", url = THEME_URL) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ colorScheme: scheme });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, sessionFor(n));
  await page.goto(url);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  const answered = await welcome.waitFor({ timeout: 4000 }).then(async () => { await welcome.getByRole("button", { name: /^All of it/ }).click(); return true; }).catch(() => false);
  if (answered) await page.goto(url);
  // (changed on purpose, e2e198: rm199 serves the engine's page: its ready line "Figures from the theme's model" (theme-v2-asof), not v1's "The whole chain in one table" heading)
  if (url === THEME_URL) await expect(page.getByTestId("theme-v2-asof")).toBeVisible({ timeout: 90_000 });
  return errors;
}

test("the theme page is a deep dive made of tables, with each company only where it belongs", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, phone ? 280 : 277);
  const main = page.locator("main").first();
  // (changed on purpose, e2e198: rm199 serves the engine's page (DocSpecView, data-testid theme-v2) for every theme; v1's cards (#theme-members,
  // #theme-chain, #layer-n, #theme-subs, #theme-claims, #numbers-*) are gone. The same facts are asserted on the engine's page: who is in the
  // theme and in which part, the chain in one table, a part's companies, the tailwinds and risks, the theme's numbers as tables, a sortable
  // table of every company. v1-only wording (evidence states, sub-themes, "In its own words" rows) has no engine equivalent on this page.)
  const v2 = page.getByTestId("theme-v2");
  const section = (name: string) => v2.getByRole("region", { name, exact: true });
  // THEMES: every company of the theme's official industries (Iron & Steel, the mining industries) is in it, by part, whatever the AI said;
  // NTPC, from another industry, is kept in its own words; ONGC is left out by its own; Vedanta, which the map doesn't name, is in the
  // mining part
  await expect(section("India steel and mining").getByTestId("te-headline")).toHaveText(/^India steel and mining: 6 companies counted, .*3 parts make it up$/);
  const every = section("Appendix").getByRole("table", { name: "Every company counted, with its figures" });
  const names = (await every.locator("tbody tr").allInnerTexts()).map((t) => t.split(/\t|\n|₹|–/)[0].trim());
  const at = (n: string) => names.indexOf(n);
  for (const n of ["Coal and metal mining", "Vedanta", "Coal India", "Steel making", "Tata Steel", "JSW Steel", "Steel Authority of India", "Power generation", "NTPC"])
    expect(at(n), `${n} in the every-company table: ${names.join(" | ")}`).toBeGreaterThanOrEqual(0);
  // R21: Vedanta is placed in the map's own layer that fits it (mining), never in an exchange-industry layer beside the map's
  expect(at("Vedanta")).toBeGreaterThan(at("Coal and metal mining"));
  expect(at("Vedanta")).toBeLessThan(at("Steel making"));
  // r60: a layer the map named whose one company's own words say what it is stays, so NTPC keeps "Power generation", one company
  expect(at("NTPC")).toBeGreaterThan(at("Power generation"));
  await expect(main).not.toContainText("Oil and Natural Gas");
  // the whole chain in one table, with the basis said
  const chain = section("The value chain").getByRole("table", { name: "Each part's size" });
  await expect(chain.locator("thead th")).toHaveText([/^Part$/, /^Companies counted$/, /^Revenue$/, /^Market value$/, /^Median EBITDA margin$/]);
  // r60: the map's two parts of more than one company (R21: Vedanta placed in one of them) and NTPC's one-company "Power generation", kept
  // on its own words, shown with no median
  await expect(chain.locator("tbody tr")).toHaveCount(3);
  await expect(chain.locator("tbody tr").filter({ hasText: "Power generation" })).toHaveText(/^Power generation\s*1\s*–\s*–\s*–$/);
  await expect(section("The value chain")).toContainText("A part below its floor of companies is a list: it has no median and no total.");
  await expect(main).toContainText(/Source: company filings \(years to \d{1,2} [A-Z][a-z]{2} \d{4}\)/);
  // a part: its companies in a table, the wrong placement (ONGC under steel) isn't there; nothing folded away on a phone (site87)
  const steel = section("Steel making");
  const steelCos = steel.getByRole("table", { name: "Its companies" });
  await expect(steelCos.locator("tbody tr")).toHaveCount(3);                  // Tata Steel, JSW Steel, SAIL
  for (const n of ["Tata Steel", "JSW Steel", "Steel Authority of India"]) await expect(steelCos).toContainText(n);
  await expect(steel.getByTestId("phone-fold")).toHaveCount(0);
  // LIVE6-017: the section links come before the companies
  const navY = await page.getByRole("navigation", { name: "On this page" }).first().evaluate((e) => e.getBoundingClientRect().top + window.scrollY);
  const pageY = await v2.evaluate((e) => e.getBoundingClientRect().top + window.scrollY);
  expect(navY, "section links above the companies").toBeLessThan(pageY);
  // claims: the one an old scheme rests on is gone, the rest is marked general background, the missing dated source said once
  const claims = section("Tailwinds and risks");
  await expect(claims).toContainText("General background");
  await expect(claims).not.toContainText("old steel scheme");
  await expect(claims.getByTestId("te-headline")).toHaveText("1 tailwind and 1 risk, none with a dated source");
  // the theme in numbers: sections that are tables
  for (const name of ["Size and valuation", "Balance sheets", "The latest quarters", "Events", "Prices"]) {
    await expect(section(name)).toBeVisible();
    // (changed on purpose, deep206web: the quarters' table repeated the line's own figures, so it folds into the line, whose Table switch
    // shows the same figures as a table)
    if (name === "The latest quarters") {
      expect(await section(name).locator("table").count(), "the quarters' figures are drawn once, as the line").toBe(0);
      await section(name).getByRole("button", { name: "Show the figures as a table" }).click();
    }
    expect(await section(name).locator("table").count(), `${name} has a table`).toBeGreaterThan(0);
  }
  const val = section("Size and valuation").getByRole("table", { name: "Size and valuation, part by part" });
  await expect(val.locator("thead th")).toContainText(["Part", "Market value", "Three largest, share", "P/E", "P/B"]);
  // LIVE6-017: a measure no company has a figure for is no row: every row shown has a figure
  for (const row of await val.locator("tbody tr").all()) {
    const cells = (await row.locator("td").allInnerTexts()).map((t) => t.trim());
    expect(cells.some((t) => t !== "–" && t !== ""), `a valuation row with figures: ${cells.join(" | ")}`).toBe(true);
  }
  await expect(page.locator("#numbers-listings")).toBeVisible();
  // every company, sortable by market value
  if (phone) await section("Appendix").locator(".te-block").filter({ has: page.getByRole("table", { name: "Every company counted, with its figures" }) }).getByLabel("Sort the table by").selectOption({ label: "Market value, high to low" });  // a phone's cards have no header row
  else await every.getByRole("button", { name: "Sort Market value" }).click();
  if (!phone) await expect(every.locator("th[aria-sort]").filter({ hasText: "Market value" })).toHaveAttribute("aria-sort", /ascending|descending/);
  // (changed on purpose, e2e198: a phone's cards carry no aria-sort; on both, the companies now read in market-value order)
  const byCap = ["NTPC", "JSW Steel", "Coal India", "Tata Steel", "Vedanta", "Steel Authority of India"];
  await expect(async () => {
    const order = (await every.locator("tbody tr").allInnerTexts()).map((t) => t.split(/\t|\n|₹|–/)[0].trim()).filter((n) => byCap.includes(n));
    expect([byCap.join(" | "), [...byCap].reverse().join(" | ")]).toContain(order.join(" | "));
  }).toPass({ timeout: 10_000 });
  // no stat tiles: figures are in tables
  expect(await page.locator(".k-stat").count()).toBe(0);
  // sane
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await main.innerText();
  expect(text).not.toMatch(ADVICE);
  expect(text).not.toMatch(PROVIDERS);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/themes-${info.project.name}.png`, fullPage: true });
});

test("the theme page in the dark theme", async ({ page }, info) => {
  const errors = await open(page, info.project.name === "phone" ? 280 : 277, "dark");
  expect(errors).toEqual([]);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/themes-dark-${info.project.name}.png`, fullPage: true });
});

test("a theme whose AI read is slow shows its official companies within seconds, and the AI's map fills in after", async ({ page }, info) => {
  // LIVE3-001: live, every theme failed at 30 s with "Can't reach the StratLab server" while the AI took longer. The fake AI maps a theme
  // with "slowly" in it after 35 s (tests/fake_theme.py); each project asks its own theme, so neither finds the other's map already written
  test.setTimeout(150_000);
  const phone = info.project.name === "phone";
  const errors = await open(page, phone ? 280 : 277, "light", "/research/themes?region=IN&q=" + encodeURIComponent(`India steel and mining slowly ${info.project.name}`));
  const started = Date.now();
  const members = page.locator("#theme-members");
  await expect(members).toContainText("Tata Steel", { timeout: 10_000 });          // the exchange's own classification, no AI needed
  await expect(members).toContainText("Vedanta");
  expect(Date.now() - started, "the base list waited on the AI").toBeLessThan(15_000);
  // a moving bar with one line while the map is written (owner, 5 Nov), not a warning box
  const working = page.getByRole("status").filter({ hasText: "Mapping the theme: sorting its companies into layers" });
  await expect(working).toBeVisible();
  await expect(working.locator(".k-working-bar")).toBeVisible();
  await expect(page.getByText("The theme couldn't be mapped")).toHaveCount(0);
  // R15 (owner, 7 Nov: "it was vanishing all the data for a sec and then bringing it all back"): what is shown stays on the page while the
  // map arrives and the figures are read again; watched every 50 ms in the page
  // (changed on purpose, e2e198: rm199 serves the engine's page, which has figures only once the map is in: until then the exchange's
  // companies list (#theme-members) is what is shown, and the engine's page (theme-v2) takes its place; neither may blank on the way. v1's
  // "The whole chain in one table" (#theme-chain) of the base figures is gone; the engine's page must not stand in for the list with
  // "0 companies counted" while the map is written)
  await page.waitForTimeout(5000);                                             // the base's figures are read (the map comes at 35 s)
  await expect(members).toContainText("Tata Steel");
  await expect(page.getByTestId("theme-v2")).toHaveCount(0);
  await expect(page.getByText(/\b0 companies counted\b/)).toHaveCount(0);
  await page.evaluate(() => {
    const w = window as unknown as { __blanked: number };
    w.__blanked = 0;
    setInterval(() => { if (!document.getElementById("theme-members") && !document.querySelector('[data-testid="theme-v2"]')) w.__blanked++; }, 50);
  });
  // the AI's map arrives behind the page, with no reload and no error on the way
  await expect(page.getByText("Steel makers depend on ore and coal from miners")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText("The theme couldn't be mapped")).toHaveCount(0);
  await expect(page.getByTestId("theme-v2-asof")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("table", { name: "Every company counted, with its figures" })).toContainText("Tata Steel");
  await page.waitForTimeout(3000);                                             // the figures' second read is in
  expect(await page.evaluate(() => (window as unknown as { __blanked: number }).__blanked), "the companies or figures vanished while read again").toBe(0);
  // and when the reads are done, no loading bar is left on the page (R15: "after finishing it's still loading")
  await expect(page.locator(".k-working-bar")).toHaveCount(0, { timeout: 60_000 });
  expect(errors).toEqual([]);
});
