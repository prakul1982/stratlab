import { expect, test, type Page } from "@playwright/test";
import { open, sane, session, sessionAs } from "./pages-kit";

// feat207cmp: two to four companies of one market side by side (/research/compare/deck), from each company's own model in the fake world:
// a bank trio and a non-bank pair, and four companies of different industries (a warning, never a refusal). The page is the deck's own
// sections drawn with the company page's web charts (none falls back to a picture), in light and dark, on a desktop and a phone, with no
// sideways scroll; the deck downloads as a PDF and a PowerPoint; the company page, the two-company page and the screener's ticks open it;
// a plan without company decks is told where they are.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.E2E_SHOTS;
const BANKS = "HDFCBANK,ICICIBANK,SBIN";
const PAIR = "TATASTEEL,JSWSTEEL";
const FOUR = "TCS,HDFCBANK,TATASTEEL,ITC";

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function compared(page: Page, symbols: string) {
  const errors = await open(page, `/research/compare/deck?symbols=${symbols}`, "Compare companies, page by page");
  await expect(page.getByTestId("compare-v2")).toBeVisible({ timeout: 120_000 });
  return errors;
}

async function natives(page: Page) {
  return page.locator("[data-testid=compare-v2] figure.te-visual").evaluateAll((els) => els.map((el) => ({
    id: (el as HTMLElement).dataset.scene ?? "", native: (el as HTMLElement).dataset.native ?? "", fallback: (el as HTMLElement).dataset.fallback != null })));
}

for (const [name, symbols] of [["bank trio", BANKS], ["non-bank pair", PAIR]] as const) {
  test(`the ${name} is compared page by page, every chart a web chart, light and dark`, async ({ page }, info) => {
    test.setTimeout(240_000);
    const errors = await compared(page, symbols);
    const web = page.getByTestId("compare-v2");
    for (const title of ["At a glance", "Size and growth", "Margins", "Returns", "Balance sheet strength", "Valuation now and against its own history",
      "Ownership and its changes", "Flags in the filings", "Method and sources"]) {
      await expect(web.getByRole("heading", { name: title, exact: true }).first()).toBeVisible();
    }
    const figs = await natives(page);
    expect(figs.length, "the page has charts").toBeGreaterThan(8);
    for (const f of figs) expect(f.fallback, `${f.id} is drawn as a web chart`).toBe(false);
    const kinds = new Set(figs.map((f) => f.native));
    for (const k of ["scorecard", "time_line", "share_bars", "ownership_bars"]) expect(kinds.has(k), `a ${k}`).toBe(true);
    // a line a company: each company named in the size chart's legend
    const sales = page.locator("figure[data-scene=sales_years]");
    for (const co of symbols === BANKS ? ["HDFC Bank", "ICICI Bank", "State Bank of India"] : ["Tata Steel", "JSW Steel"]) await expect(sales).toContainText(co);
    if (symbols === BANKS) {
      // a lender's cash flow is not compared, and it says so; the banks' own measures are
      await expect(web.getByRole("heading", { name: "Cash flow", exact: true })).toHaveCount(0);
      await expect(page.getByTestId("compare-v2-omitted")).toContainText("Cash flow");
    } else {
      await expect(web.getByRole("heading", { name: "Cash flow", exact: true })).toBeVisible();
    }
    await expect(page.getByText("These companies are in different industries")).toHaveCount(0);
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.waitForTimeout(300);
      // no chart sits on a white panel in dark mode
      if (scheme === "dark") {
        const bg = await page.locator("[data-testid=compare-v2] .wc").first().evaluate((el) => getComputedStyle(el).backgroundColor);
        expect(bg).not.toMatch(/rgb\(255, 255, 255\)/);
      }
      if (SHOTS) {
        const tag = `${symbols === BANKS ? "banks" : "pair"}-${info.project.name}-${scheme}`;
        await page.screenshot({ path: `${SHOTS}/feat207cmp-${tag}-top.png` });
        for (const sid of ["cover", "size", "industry", "valuation", "ownership"]) {
          const card = page.locator(`#te-${sid}`);
          if (await card.count()) { await card.scrollIntoViewIfNeeded(); await card.screenshot({ path: `${SHOTS}/feat207cmp-${tag}-${sid}.png` }); }
        }
      }
    }
    await sane(page, errors);
  });
}

test("four companies of different industries are compared with a warning, and the deck downloads as a PDF and a PowerPoint", async ({ page }, info) => {
  test.setTimeout(240_000);
  const errors = await compared(page, FOUR);
  await expect(page.getByRole("note", { name: "Different industries" })).toContainText("These companies are in different industries");
  await expect(page.getByTestId("compare-picks").locator(".cmpd-pick")).toHaveCount(4);
  await expect(page.getByLabel("Add a company")).toHaveCount(0);                       // four at most
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/feat207cmp-four-${info.project.name}-top.png` });
  const headers = { Authorization: "Bearer admin-token" };
  for (const [format, magic] of [["pdf", "%PDF"], ["pptx", "PK"]] as const) {
    let body: Buffer | null = null;
    for (let i = 0; i < 40 && !body; i++) {
      const r = await page.request.get(`${API}/research/compare/deck?symbols=${FOUR}&format=${format}`, { headers });
      if (r.status() === 200) body = await r.body(); else await page.waitForTimeout(2000);
    }
    expect(body, `the ${format} came back`).not.toBeNull();
    expect(body!.subarray(0, magic.length).toString("latin1")).toBe(magic);
  }
  // the download button gives the file to the reader
  const [dl] = await Promise.all([page.waitForEvent("download", { timeout: 120_000 }), page.getByTestId("compare-pdf").click()]);
  expect(dl.suggestedFilename()).toMatch(/^StratLab - TCS vs HDFCBANK vs TATASTEEL vs ITC comparison - .+\.pdf$/);
  // a company taken off: the page is the other three's
  await page.getByRole("button", { name: /^Remove / }).last().click();
  await expect(page).toHaveURL(/symbols=TCS,HDFCBANK,TATASTEEL$/);
  await expect(page.getByTestId("compare-v2")).toBeVisible({ timeout: 120_000 });
  await sane(page, errors);
});

test("the company page, the two-company page and the screener open the comparison", async ({ page }) => {
  test.setTimeout(180_000);
  const errors = await open(page, "/research/IN/TATASTEEL", "Tata Steel");
  await page.getByRole("button", { name: "More", exact: true }).first().click();
  await page.getByRole("menuitem", { name: "Compare page by page" }).click();
  await expect(page).toHaveURL(/\/research\/compare\/deck\?symbols=TATASTEEL$/);
  await expect(page.getByText("Add one more company")).toBeVisible();
  await page.goto("/research/compare?region=IN&a=TCS&b=INFY");
  await page.getByTestId("cmp-to-deck").getByRole("link").click();
  await expect(page).toHaveURL(/\/research\/compare\/deck\?symbols=TCS,INFY$/);
  await page.goto("/research/screens");
  const ticks = page.getByRole("checkbox", { name: /^Compare / });
  await expect(ticks.first()).toBeVisible({ timeout: 60_000 });
  await ticks.nth(0).check();
  await expect(page.getByTestId("screens-compare-more")).toBeVisible();
  await ticks.nth(1).check();
  await page.getByTestId("screens-compare").click();
  await expect(page).toHaveURL(/\/research\/compare\/deck\?symbols=[A-Z]+,[A-Z]+$/);
  await sane(page, errors);
});

test("a plan without company decks is told where they are, and nothing is drawn", async ({ page }) => {
  const errors = await open(page, `/research/compare/deck?symbols=${PAIR}`, "Compare companies, page by page", sessionAs("free-token", "u-free", "free@example.com"));
  await expect(page.getByText(/A company's slide deck is on Basic/).first()).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("compare-v2")).toHaveCount(0);
  await sane(page, errors);
  void session;
});
