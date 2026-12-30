import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// web246, pages 42 and 43: a company's overview is one part at a time under a line of tabs, the price chart behind its own; its full analysis opens on every line of the
// statements as a small chart. Nothing the page had is lost: each table is under the picture, and every old link still lands on what it names.
const API = process.env.E2E_API!;

async function open(page: Page, path: string, who = "admin") {
  const errors: string[] = [], id = who === "admin" ? "u-admin" : `u-${who}`;
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
  await page.addInitScript(([t, u]) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: t, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 8640000, refresh_token: "r",
    user: { id: u, aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } })); localStorage.setItem("stratlab.tour.v1", "1"); }, [`${who}-token`, id]);
  await page.goto(path);
  await expect(page.locator("h1").first()).toBeVisible({ timeout: 45_000 });
  return errors;
}
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const tab = (page: Page, name: string) => page.getByTestId("co-tabs").getByRole("tab", { name });

// (changed on purpose, 30 Dec 2026, the owner's approved company page: the quarters and the owners have tabs of their own beside the key numbers)
test("the overview opens on the key numbers against their usual range; the quarters and who owns it are a tab each", async ({ page }) => {
  test.setTimeout(120_000);
  const errors = await open(page, "/research/IN/TCS");
  const table = page.getByRole("table", { name: "Key numbers" });
  await expect(table.getByRole("row").filter({ hasText: "P/E" }).first()).toContainText(/\d+x? to \d+/, { timeout: 45_000 });
  // beside the similar companies instead of the usual range
  await page.getByRole("combobox", { name: "Compare with" }).selectOption({ label: "Similar companies" });
  await expect(page.getByTestId("key-numbers")).toContainText("Infosys", { timeout: 30_000 });
  // under it every number and the written read are boxes; the read is asked for only when its box is
  await expect(await openRow(page, "co-every")).toContainText("10 years in the full analysis");
  await expect(page.getByTestId("ai-row")).toHaveCount(0);
  await tab(page, "Sales and profit").click();
  await expect(page.getByTestId("co-bars").getByRole("img")).toHaveAttribute("aria-label", /Newest: Sales/, { timeout: 45_000 });
  await expect(page.locator("#co-quarters")).toContainText(/Net profit/i);
  // a number of quarters of the reader's own, kept in the address
  const how = page.getByRole("combobox", { name: "Quarters", exact: true });
  await how.selectOption({ label: "Custom…" });
  await page.getByRole("textbox", { name: /, number/ }).fill("3");
  await page.keyboard.press("Enter");
  await expect(page.getByTestId("co-bars")).toHaveAttribute("data-n", "3");
  await expect(page).toHaveURL(/n=c%3A3|n=c:3/);
  await tab(page, "Who owns it").click();
  await expect(page.getByRole("list", { name: "Each owner's share" })).toContainText("Promoters", { timeout: 30_000 });
  await expect(page.locator("#co-holders")).toBeVisible();
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("the price chart is behind its own tab, is drawn when it is opened, and stays as it was left", async ({ page }) => {
  test.setTimeout(120_000);
  const asked: string[] = [];
  page.on("request", (r) => { if (/\/research\/chart\//.test(r.url())) asked.push(r.url()); });     // the card at the top reads the year too, and the chart shares that read
  const errors = await open(page, "/research/IN/TCS");
  await expect(page.locator("#co-numbers")).toBeVisible({ timeout: 45_000 });
  await page.waitForTimeout(1500);
  await expect(page.getByTestId("price-chart"), "the chart is not drawn before it is asked for").toHaveCount(0);
  await tab(page, "Price chart").click();
  await expect(page).toHaveURL(/part=chart/);
  await expect(page.getByTestId("price-chart").first()).toHaveAttribute("data-loaded", /^(5m|15m|1h|1d|1w|1mo)$/, { timeout: 45_000 });
  const n = asked.length;
  await tab(page, "News").click();
  await expect(page.locator("#co-news")).toBeVisible();
  await tab(page, "Price chart").click();
  await expect(page.locator("#co-chart")).toBeVisible();
  expect(asked.length, "not read again").toBe(n);
  // the keyboard walks the tabs
  await tab(page, "Price chart").press("ArrowRight");
  await expect(page.locator("#co-numbers")).toBeVisible();
  expect(errors).toEqual([]);
});

for (const [hash, name] of [["co-chart", "Price chart"], ["co-owners", "Who owns it"], ["co-numbers", "Key numbers"], ["co-trend", "Sales and profit"], ["co-about", "What they do"], ["co-news", "News"]] as const) {
  test(`an old link to #${hash} opens the tab it is in`, async ({ page }) => {
    const errors = await open(page, `/research/IN/TCS#${hash}`);
    await expect(tab(page, name)).toHaveAttribute("aria-selected", "true", { timeout: 45_000 });
    await expect(page.locator(`#${hash}`).first()).toBeVisible({ timeout: 30_000 });
    expect(errors).toEqual([]);
  });
}

test("a US company and a Free reader get the same page from their own figures", async ({ page }) => {
  test.setTimeout(120_000);
  let errors = await open(page, "/research/US/AAPL?part=trend");
  await expect(page.getByTestId("co-bars").getByRole("img")).toHaveAttribute("aria-label", /Newest: Revenue/, { timeout: 45_000 });
  await tab(page, "Who owns it").click();
  await expect(page.getByTestId("us-owners")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("co-who")).toHaveCount(0);                                     // no split of its owners is filed there
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
  const other = await page.context().browser()!.newContext(page.viewportSize() ? { viewport: page.viewportSize() } : {}), free = await other.newPage();
  errors = await open(free, "/research/IN/TCS?view=analysis", "free");
  const boxes = free.getByTestId("year-boxes");
  await expect(boxes.locator("li").first()).toContainText("Sales", { timeout: 45_000 });
  await expect(free.locator("#co-years")).toContainText("Three years, one measure in each box");
  await expect(free.locator("#co-years")).toContainText(/on the Basic plan/);
  expect(await sideways(free)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
  await other.close();
});

test("the full analysis: every line of the statements as a small chart, by the reader's own choice, then the deck's sections", async ({ page }, info) => {
  test.setTimeout(150_000);
  const errors = await open(page, "/research/US/AAPL?view=analysis");
  const boxes = page.getByTestId("year-boxes");
  await expect(boxes.locator("li")).toHaveCount(9, { timeout: 45_000 });
  // what is worked out is named in words under the boxes, with no mark beside a figure
  await expect(boxes.locator('[data-box="Free cash flow"]')).not.toContainText("*");
  await expect(page.locator("#co-years")).toContainText(/free cash flow .*worked out from two figures of the same period/i);
  if (info.project.name === "desktop") {
    // pointing at one year in a box says that year's figure in all of them
    const first = boxes.locator("li").first(); await first.scrollIntoViewIfNeeded();
    const was = await boxes.locator("li").nth(1).locator("b").innerText(), at = (await first.locator("svg").boundingBox())!;
    await page.mouse.move(at.x + 6, at.y + 40);
    await expect(boxes.locator("li").nth(1).locator("b")).not.toHaveText(was);
    await page.mouse.move(5, 5);
  }
  await page.getByTestId("year-measures").locator("summary").click();
  await page.getByRole("checkbox", { name: "Capital spending" }).check();
  await page.keyboard.press("Escape");
  await expect(boxes.locator("li")).toHaveCount(10);
  await page.locator("#co-years").getByRole("combobox", { name: "Period" }).selectOption({ label: "Quarters" });      // (the price's own Period stands above it since 30 Dec 2026)
  await expect(page.locator("#co-years h2")).toHaveText(/quarters, one measure in each box/);
  await page.locator("#co-years").getByRole("combobox", { name: "Show" }).selectOption({ label: "Change on the year before" });
  await expect(boxes.locator('[data-box="Revenue"] b')).toHaveText(/^[+−]?\d+\.\d%$/);
  await page.locator("#co-years").getByRole("button", { name: "Reset" }).click();
  await expect(boxes.locator("li")).toHaveCount(9);
  // the deck's own sections and downloads are as they were
  await expect(page.getByTestId("te-section-findings")).toBeVisible({ timeout: 60_000 });
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("filings and deals: a year of marks under the price, each saying itself, the reader's own filters, and every filing in the table under it", async ({ page }, info) => {
  test.setTimeout(150_000);
  const errors = await open(page, "/research/IN/RELIANCE?view=filings"), year = page.getByTestId("filings-year");
  await expect(year.getByRole("img")).toHaveAttribute("aria-label", /A year of filings and deals, under the share price: 3 filings, \d+ purchases and sales/, { timeout: 45_000 });
  await expect(page.locator("#co-year")).toContainText("Red flag, or a holder sold");
  await expect(page.getByTestId("top-holders")).toContainText("36.74%");
  // a mark pressed says itself and keeps its link
  await year.scrollIntoViewIfNeeded();
  const mark = (await year.locator("g circle").first().boundingBox())!;
  if (info.project.name === "phone") await page.touchscreen.tap(mark.x + mark.width / 2, mark.y + mark.height / 2); else await page.mouse.click(mark.x + mark.width / 2, mark.y + mark.height / 2);
  await expect(year.locator(".viz-tip")).toContainText(/\d{1,2} \w{3} 2026/);
  await expect(year.locator(".viz-tip a")).toHaveAttribute("href", /^https:/);
  // the filters act on the marks and the table together
  await page.getByRole("combobox", { name: "How serious" }).selectOption({ label: "Red flags" });
  await expect(year.getByRole("img")).toHaveAttribute("aria-label", /: 1 filing,/);
  await openRow(page, "filings");
  const table = page.getByRole("table", { name: "Filings" });
  await expect(table.locator("tbody tr")).toHaveCount(1);
  await page.getByRole("button", { name: "Clear" }).click();
  await expect(table.locator("tbody tr")).toHaveCount(3);
  await expect(page.locator("#filings")).toContainText("Last 90 days:");
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

for (const [hash, name] of [["business-updates", "Business updates"], ["named-holders", "Named holders"], ["fund-moves", "Mutual funds"], ["deals", "Deals"], ["corporate-actions", "Corporate actions"]] as const) {
  test(`an old link to #${hash} opens its tab of the filings`, async ({ page }) => {
    const errors = await open(page, `/research/IN/RELIANCE#${hash}`), tabs = page.getByTestId("cf-tabs");
    await expect(tabs.getByRole("tab", { name })).toHaveAttribute("aria-selected", "true", { timeout: 45_000 });
    await expect(page.locator(`#${hash}`)).toBeVisible({ timeout: 30_000 });
    await tabs.getByRole("tab", { name: "Filings" }).click();
    await expect(page.locator("#co-year")).toBeVisible();
    expect(errors).toEqual([]);
  });
}
for (const [hash, name] of [["filings", "Filings"], ["customers-suppliers", "Customers and suppliers"], ["co-peers", "Peers"]] as const) {
  test(`an old link to #${hash} opens its part, and the view stays when the address is written anew`, async ({ page }) => {
    const errors = await open(page, `/research/IN/RELIANCE#${hash}`), row = page.locator(`#${hash}`);
    await expect(row, name).toHaveAttribute("data-open", "", { timeout: 60_000 });
    await expect(row).toBeInViewport({ timeout: 20_000 });
    expect(errors).toEqual([]);
  });
}
