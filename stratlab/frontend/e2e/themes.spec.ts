import { expect, test, type Page } from "@playwright/test";

// The theme deep dive on the fake world (tests/fake_theme.py: a made-up "India steel and mining" map; the companies are the demo world's, with
// their own stored pages). Desktop and phone, each as its own fake Basic user. Checks what is drawn: every block of figures is a table, a company
// shows only where its own description puts it, a stale claim is gone, nothing sideways, no advice wording, no data provider named.
const ADVICE = /\b(strong buy|buy (the|this|it)|sell (the|this|it)|accumulate|avoid (the|this)|undervalued|overvalued|target price|we recommend)\b/i;      // advice, not the word "sell" in "generators sell electricity"
const PROVIDERS = /kite|zerodha|yahoo|screener\.in|finnhub|trendlyne|nseindia/i;
const SHOTS = process.env.E2E_SHOTS;
const THEME_URL = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining") + "&open=all";      // (changed on purpose, 30 Dec 2026, the Theme page as approved: its sections stand in boxes: every one is opened to be read here)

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
  // (changed on purpose, F5/F6, Release 225: the page is drawn in pieces; these measure the whole of it)
  await expect(page.getByTestId("pieces-left")).toHaveCount(0, { timeout: 60_000 });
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
  await expect(section("India steel and mining").getByTestId("te-headline")).toHaveText(/^India steel and mining: 6 companies counted whole, .*3 parts make it up$/);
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
  await expect(chain.locator("tbody tr").filter({ hasText: "Power generation" })).toHaveText(/^Power generation\s*1\s*₹[\d.,]+ lakh cr\s*₹[\d.,]+ lakh cr\s*few$/);   // (changed on purpose, Release 236: a part of one company has its totals, so "the largest part" reads every part; still no median; Release 257: "few" where the company has the figure and no median is worked out, "–" only where none has it)
  await expect(section("The value chain")).toContainText("A part of fewer than three companies has its totals and no median.");
  await expect(main).toContainText(/Source: company filings \(years to \d{1,2} [A-Z][a-z]{2} \d{4}\)/);
  // a part: its companies in a table, the wrong placement (ONGC under steel) isn't there; nothing folded away on a phone (site87)
  const steel = section("Steel making");
  const steelCos = steel.getByRole("table", { name: "Its companies" });
  await expect(steelCos.locator("tbody tr")).toHaveCount(3);                  // Tata Steel, JSW Steel, SAIL
  for (const n of ["Tata Steel", "JSW Steel", "Steel Authority of India"]) await expect(steelCos).toContainText(n);
  await expect(steel.getByTestId("phone-fold")).toHaveCount(0);
  // LIVE6-017: the parts come before the companies (changed on purpose, 30 Dec 2026, the Theme page as approved: each part is a box in place of a section link)
  const [partsY, listY] = await Promise.all(["theme-made-of", "theme-companies"].map((id) => page.getByTestId(id).evaluate((e) => e.getBoundingClientRect().top + window.scrollY)));
  expect(partsY, "the parts above the companies").toBeLessThan(listY);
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
  // no stat tiles in the page's sections: figures are in tables (changed on purpose, Release 241: the first card the owner picked has one strip of figures)
  expect(await page.locator(".k-stat:not(.viz-figures > .k-stat)").count()).toBe(0);
  // (changed on purpose, 30 Dec 2026, the Theme page as approved: the strip is six tiles of the shared kind)
  await expect(page.locator(".viz-figures")).toHaveCount(0); await expect(page.getByTestId("theme-figures").locator(".kb-tile")).toHaveCount(6);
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

test("a theme whose AI read is slow shows one bar and nothing else, then the whole page at once", async ({ page }, info) => {
  // LIVE3-001: live, every theme failed at 30 s with "Can't reach the StratLab server" while the AI took longer. The fake AI maps a theme
  // with "slowly" in it after 35 s (tests/fake_theme.py); each project asks its own theme, so neither finds the other's map already written
  test.setTimeout(150_000);
  const phone = info.project.name === "phone";
  const errors = await open(page, phone ? 280 : 277, "light", "/research/themes?region=IN&q=" + encodeURIComponent(`India steel and mining slowly ${info.project.name}`) + "&open=all");
  // (changed on purpose, R211, the owner 24 Dec: "remove everything and just put the bar and load everything together once": the exchange's
  // list no longer stands in while the map is written; the bar says a first map takes a minute or two)
  const wait = page.getByTestId("theme-loading");
  await expect(wait).toContainText("Mapping this theme for the first time", { timeout: 15_000 });
  await expect(wait.locator(".k-working-bar")).toBeVisible();
  await expect(page.locator(".k-working-bar")).toHaveCount(1);                    // one bar, none further down
  await expect(page.getByText("The theme couldn't be mapped")).toHaveCount(0);
  await page.waitForTimeout(5000);                                             // the base's figures are read (the map comes at 35 s)
  await expect(wait).toBeVisible();
  for (const id of ["#theme-members", "#theme-claims", "#theme-news"]) await expect(page.locator(id)).toHaveCount(0);
  await expect(page.getByTestId("theme-v2")).toHaveCount(0);
  await page.evaluate(() => {
    const w = window as unknown as { __blanked: number };
    w.__blanked = 0;
    let seen = false;                    // R15: once shown, the page stays while its figures are read again
    setInterval(() => { const on = !!document.querySelector('[data-testid="theme-v2"]'); if (on) seen = true; else if (seen) w.__blanked++; }, 50);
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

test("a US theme is made from US companies: its own title, parts and dollars, and no Indian company", async ({ page }, info) => {
  await open(page, info.project.name === "phone" ? 280 : 277, "light", "/research/themes?region=US&q=Smartphones&open=all");
  const v2 = page.getByTestId("theme-v2"), main = page.locator("main").first();
  await expect(page.getByTestId("theme-v2-asof")).toBeVisible({ timeout: 90_000 });
  await expect(main).toContainText("Smartphones");
  await expect(v2).toContainText("Apple");
  await expect(main).toContainText("$416.2 bn");
  await expect(main).not.toContainText(/₹|Tata Steel|JSW|iron ore/i);
});
