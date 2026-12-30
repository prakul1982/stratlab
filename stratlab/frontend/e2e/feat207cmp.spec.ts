import { expect, test, type Page } from "@playwright/test";
import { open, sane, sessionAs, screenList } from "./pages-kit";
import { openAll } from "./calm-kit";

// feat207cmp: two to four companies of one market side by side (/research/compare/deck), each from its own company-engine model in the
// fake world: a bank trio, an energy-and-consumer pair and four IT companies (the fake world stores no SEC filings, so a US pair is said
// plainly not stored there; the backend tests compare a US pair from the golden Microsoft). The page is the deck's own sections drawn
// with the company page's web charts (none falls back to a picture), in light and dark, on a desktop and a phone, with no sideways scroll
// and no "NaN" or blank; the deck downloads as a PDF and a PowerPoint; a company with nothing stored is named, never left out silently; the
// company page, the two-company page and the screener open it; a plan without company decks is told where they are.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.E2E_SHOTS;
const SETS = [
  { tag: "banks", q: "symbols=HDFCBANK,ICICIBANK,SBIN", names: ["HDFC Bank", "ICICI Bank", "State Bank of India"] },
  { tag: "reliance-itc", q: "symbols=RELIANCE,ITC", names: ["Reliance Industries", "ITC"] },
  { tag: "it-four", q: "symbols=TCS,INFY,WIPRO,HCLTECH", names: ["Tata Consultancy Services", "Infosys", "Wipro", "HCL Technologies"] },
] as const;

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function compared(page: Page, q: string) {
  const errors = await open(page, `/research/compare/deck?${q}`, "Compare companies");
  await expect(page.getByTestId("compare-web")).toBeVisible({ timeout: 150_000 });
  // (changed on purpose, Release 241, the calm rule: each of the comparison's pages is under the picture; one press opens them all)
  await openAll(page);
  return errors;
}

for (const set of SETS) {
  test(`${set.tag}: compared page by page, every chart a web chart, light and dark`, async ({ page }, info) => {
    test.setTimeout(300_000);
    const errors = await compared(page, set.q);
    const web = page.getByTestId("compare-web");
    for (const title of ["At a glance", "Size and growth", "Margins", "Returns", "Valuation now and against its own history", "Method and sources"]) {
      await expect(web.getByRole("heading", { name: new RegExp(`^${title}`) }).first()).toBeVisible();        // its part, shown
    }
    const figs = await page.locator("[data-testid=compare-web] figure.te-visual").evaluateAll((els) => els.map((el) => ({
      id: (el as HTMLElement).dataset.scene ?? "", native: (el as HTMLElement).dataset.native ?? "", fallback: (el as HTMLElement).dataset.fallback != null })));
    expect(figs.length, "the page has charts").toBeGreaterThan(6);
    for (const f of figs) expect(f.fallback, `${f.id} is drawn as a web chart`).toBe(false);
    const kinds = new Set(figs.map((f) => f.native));
    for (const k of ["scorecard", "time_line", "share_bars"]) expect(kinds.has(k), `a ${k}`).toBe(true);
    // a line a company: each company named in the size chart's legend
    const sales = page.locator("figure[data-scene=sales_years]");
    for (const co of set.names) await expect(sales).toContainText(co);
    // no empty cell in the scorecard: a figure, or a reason in words
    const cells = await page.locator("[data-testid=compare-web] figure[data-scene=glance] td").allInnerTexts();
    for (const t of cells) expect(t.trim(), "a scorecard cell says something").not.toBe("");
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.waitForTimeout(300);
      if (scheme === "dark") {
        const bg = await page.locator("[data-testid=compare-web] .wc").first().evaluate((el) => getComputedStyle(el).backgroundColor);
        expect(bg).not.toMatch(/rgb\(255, 255, 255\)/);
      }
      if (SHOTS) {
        const tag = `${set.tag}-${info.project.name}-${scheme}`;
        await page.screenshot({ path: `${SHOTS}/feat207cmp-${tag}-top.png` });
        for (const sid of ["cover", "glance", "size", "margins", "industry", "valuation", "ownership", "flags"]) {
          const card = page.locator(`#te-${sid}`);
          if (await card.count()) { await card.scrollIntoViewIfNeeded(); await card.screenshot({ path: `${SHOTS}/feat207cmp-${tag}-${sid}.png` }); }
        }
      }
    }
    await sane(page, errors);
  });
}

test("a company with nothing stored is named, and the deck downloads as a PDF and a PowerPoint", async ({ page }) => {
  test.setTimeout(300_000);
  const errors = await open(page, "/research/compare/deck?symbols=SIEMENS,ABB", "Compare companies");
  await expect(page.getByText(/figures aren't stored yet, so it can't be compared yet/)).toBeVisible({ timeout: 150_000 });
  await expect(page.getByTestId("compare-web")).toHaveCount(0);
  await page.goto("/research/compare/deck?region=US&symbols=AAPL,MSFT");
  await expect(page.getByText(/figures aren't stored yet, so it can't be compared yet/)).toBeVisible({ timeout: 150_000 });
  const headers = { Authorization: "Bearer admin-token" };
  for (const [format, magic] of [["pdf", "%PDF"], ["pptx", "PK"]] as const) {
    let body: Buffer | null = null;
    for (let i = 0; i < 60 && !body; i++) {
      const r = await page.request.get(`${API}/research/compare/deck?symbols=TCS,INFY,WIPRO,HCLTECH&format=${format}`, { headers });
      if (r.status() === 200) body = await r.body(); else await page.waitForTimeout(2000);
    }
    expect(body, `the ${format} came back`).not.toBeNull();
    expect(body!.subarray(0, magic.length).toString("latin1")).toBe(magic);
  }
  await page.goto("/research/compare/deck?symbols=TCS,INFY,WIPRO,HCLTECH");
  await expect(page.getByTestId("compare-web")).toBeVisible({ timeout: 150_000 });
  await expect(page.getByLabel("Add a company")).toHaveCount(0);                       // four at most
  const [dl] = await Promise.all([page.waitForEvent("download", { timeout: 150_000 }), page.getByTestId("compare-download").click().then(() => page.getByTestId("compare-pdf").click())]);
  expect(dl.suggestedFilename()).toMatch(/^StratLab - TCS vs INFY vs WIPRO vs HCLTECH comparison - .+\.pdf$/);
  await page.getByRole("button", { name: /^Remove / }).last().click();
  await expect(page).toHaveURL(/symbols=TCS,INFY,WIPRO$/);
  await sane(page, errors);
});

test("the company page, the two-company page and the screener open the comparison", async ({ page }) => {
  test.setTimeout(240_000);
  const errors = await open(page, "/research/screens", "Screener");
  await screenList(page);                                        // (Release 241: the ticks are in the list)
  const ticks = page.getByRole("checkbox", { name: /^Compare / });
  await expect(ticks.first()).toBeVisible({ timeout: 90_000 });
  await ticks.nth(0).check();
  await expect(page.getByTestId("screens-compare-more")).toBeVisible();
  await ticks.nth(1).check();
  await page.getByTestId("screens-compare").click();
  await expect(page).toHaveURL(/\/research\/compare\/deck\?symbols=[A-Z]+,[A-Z]+$/);
  // rel219 (the owner, 24 Dec: "write somewhere that you can compare and make a deck"): said and offered before anything is picked
  await page.goto("/research/compare?region=IN");
  await expect(page.getByTestId("cmp-to-deck")).toContainText("Compare 2 to 4 companies as a deck");      // (changed on purpose, the redesign, picture 98, 30 Dec 2026: a row of its own)
  await expect(page.getByTestId("cmp-to-deck").getByRole("link", { name: "Compare 2 to 4 companies" })).toHaveAttribute("href", /\/research\/compare\/deck/);
  await page.goto("/research/compare?region=IN&a=TCS&b=INFY");
  await page.getByTestId("cmp-to-deck").getByRole("link").click();
  await expect(page).toHaveURL(/\/research\/compare\/deck\?symbols=TCS,INFY$/);
  await page.goto("/research/IN/TATASTEEL");
  // (changed on purpose, 30 Dec 2026, the company page's redesign: on a phone it is under More)
  if (test.info().project.name === "phone") await page.getByTestId("company-more").click({ timeout: 90_000 });
  await page.locator("main").getByRole("link", { name: "Compare", exact: true }).first().click({ timeout: 90_000 });
  await expect(page).toHaveURL(/\/research\/compare\/deck\?symbols=TATASTEEL$/);
  await expect(page.getByText("Add one more company")).toBeVisible();
  await page.getByTestId("compare-to-two").getByRole("link").click();
  await expect(page).toHaveURL(/\/research\/compare\?region=IN&a=TATASTEEL$/);
  await sane(page, errors);
});

test("a plan without company decks is told where they are, and nothing is drawn", async ({ page }) => {
  const errors = await open(page, "/research/compare/deck?symbols=RELIANCE,ITC", "Compare companies", sessionAs("free-token", "u-free", "free@example.com"));
  await expect(page.getByText(/A company's slide deck is on Basic/).first()).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("compare-web")).toHaveCount(0);
  await sane(page, errors);
});
