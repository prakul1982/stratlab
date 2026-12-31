import { expect, test } from "@playwright/test";
import { API, open, ownUser } from "./pages-kit";

// Lane T, the second round (31 Dec 2026): the small faults left on the list of the first, one test a rule, on a phone and a computer.
const small = (w: number) => w <= 640;

test("Escape closes the suggestions, also when their answer is still on its way", async ({ page }) => {
  await open(page, "/trade/replay", "Chart replay");
  let hold: (() => void) | null = null;
  await page.route(`${API}/instruments/search**`, async (r) => { if (hold !== null) await new Promise<void>((ok) => { hold = ok; }); await r.fallback(); });
  const box = page.locator("main").locator("input[role=combobox]").first(), list = page.getByRole("listbox", { name: "Suggestions" });
  await box.fill("HDFC");
  await expect(list.first()).toBeVisible();
  await box.press("Escape");
  await expect(list.locator("visible=true")).toHaveCount(0);
  hold = () => undefined;
  const asked = page.waitForRequest(`${API}/instruments/search**`);
  await box.fill("INFY");
  await asked;
  await box.press("Escape");
  hold();
  await page.waitForTimeout(400);
  await expect(list.locator("visible=true"), "an answer that lands after Escape").toHaveCount(0);
});

test("a change of market asks for no group of the other market", async ({ page }) => {
  const bad: string[] = [];
  page.on("response", (r) => { if (r.url().startsWith(API) && r.status() === 404) bad.push(r.url()); });
  for (const [path, u, name] of [["/invest/movers", "nifty50", "Movers"], ["/invest/heatmap", "midcap150", ""]]) {
    if (name) await open(page, `${path}?region=IN&u=${u}`, name); else await page.goto(`${path}?region=IN&u=${u}`);
    await expect(page.locator("main h1")).toBeVisible();
    await page.waitForLoadState("networkidle");
    const us = page.waitForResponse((r) => r.url().startsWith(`${API}/invest/`) && r.url().includes("market=US"));
    await page.locator("main").getByRole("radio", { name: "US", exact: true }).first().click();
    expect((await us).status(), path).toBe(200);
  }
  expect(bad).toEqual([]);
});

test("a company that files no statements says so once, and offers no Try again", async ({ page }) => {
  await page.route(/\/research\/company\/US\/AAPL\/statements/, (r) => r.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: { code: "not_found", message: "AAPL files no annual reports." } }) }));
  await open(page, "/research/US/AAPL?view=analysis", "Apple Inc");
  const main = page.locator("main");
  await expect(main.getByText("No statements are stored for this company")).toBeVisible();
  await expect(main.getByText("AAPL files no annual reports.")).toHaveCount(1);
  await expect(page.locator("#co-years").getByRole("button", { name: "Try again" })).toHaveCount(0);
  await expect(page.locator("#co-statements")).toHaveCount(0);
});

test("a title of two lines has its (i) after its last word", async ({ page, viewport }) => {
  if (small(viewport!.width)) await page.setViewportSize({ width: 360, height: 780 });
  await open(page, "/research/earnings-calls", "Earnings calls and meets");
  await expect(page.locator(".calm-head .info")).toBeVisible();
  if (!small(viewport!.width)) return;
  await expect.poll(() => page.evaluate(() => {
    const words = document.createRange(); words.selectNodeContents(document.querySelector(".calm-head .k-h1")!);
    const lines = [...words.getClientRects()], last = lines[lines.length - 1], i = document.querySelector(".calm-head .info")!.getBoundingClientRect();
    return lines.length > 1 && i.left - last.right >= 0 && i.left - last.right < 24 && i.top >= last.top - 6 && i.bottom <= last.bottom + 6;
  })).toBe(true);
});

test("on a phone a box's download stands on its title's line", async ({ page, viewport }) => {
  test.skip(!small(viewport!.width), "a phone's layout");
  for (const [path, name] of [["/library", "Well-known rules"], ["/trade/fo-changes", ""]]) {
    if (name) await open(page, path, name); else await page.goto(path);
    const file = page.locator("main .kb-head .csv-ic").first();
    await expect(file).toBeVisible();
    const [a, b] = await file.evaluate((e) => [e.getBoundingClientRect(), e.closest(".kb-head")!.querySelector("h2")!.getBoundingClientRect()].map((r) => [r.top, r.bottom]));
    expect(a[0] < b[1] && a[1] > b[0], path).toBe(true);
    // and nothing in the title's row lies on anything else there
    const over = await file.evaluate((e) => { const all = [...e.closest(".kb-head")!.querySelectorAll("h2, button, label")].filter((x) => (x as HTMLElement).offsetWidth), box = all.map((x) => x.getBoundingClientRect());
      return all.flatMap((x, i) => all.slice(i + 1).filter((y, j) => { const p = box[i], q = box[i + 1 + j]; return !x.contains(y) && !y.contains(x) && p.left < q.right - 1 && q.left < p.right - 1 && p.top < q.bottom - 8 && q.top < p.bottom - 8; }).map((y) => `${x.textContent} / ${y.textContent || y.getAttribute("aria-label")}`)); });
    expect(over, path).toEqual([]);
  }
});

test("Trade home and the library say one number of rules", async ({ page }) => {
  await open(page, "/trade", "Have an idea?");
  const title = await page.getByTestId("trade-rules").getByRole("heading").first().innerText(), n = Number(title.match(/^(\d+) well-known rules/)?.[1]);
  await page.goto("/library");
  await expect(page.locator(".calm-head")).toContainText(new RegExp(`(of|None of the) ${n} beat simply holding`));
  await expect(page.locator("main")).toContainText(`${n} rules`);
});

test("the simple converter lists all it read and names what it left out", async ({ page }) => {
  await open(page, "/new", "What trading idea");
  await page.getByRole("textbox", { name: "Describe your trading idea" }).fill("Short NIFTY 50 on 1-hour candles when the price crosses below the 20-day average, cover when it crosses back above, exit after 10 candles, only on Mondays");
  await page.getByRole("button", { name: "Build my notebook" }).click();
  const read = page.getByTestId("converter-read");
  for (const line of ["Buy back when", "Out after 10 candles", "On 1-hour candles", "\"only on mondays\""]) await expect(read).toContainText(line);
});

test("a Free account reads what a library rule needs beside its Copy button", async ({ page }, info) => {
  await open(page, "/library", "Well-known rules", ownUser(info, 321, 324));
  const row = page.locator(".lib-row > button", { hasText: "Supertrend flip" }).first();
  await row.click();
  const acts = page.locator(".lib-open-acts").first();
  await expect(acts.getByText("Copy and change it")).toBeVisible();
  await expect(acts.getByTestId("lib-needs")).toContainText("Runs on Basic");
});

test("the watchlist's (i) says what Stage 2 and the Supertrend are", async ({ page }) => {
  await open(page, "/research/watchlist", "atchlist");
  await page.locator(".calm-head .info-btn").first().click();
  await expect(page.locator(".info-pop").filter({ visible: true })).toContainText("the price is above a rising average");
  await expect(page.locator(".info-pop").filter({ visible: true })).toContainText("Supertrend.");
});

test("a shared company link shows its price as it was set, and the next company opens on its year", async ({ page }) => {
  await open(page, "/research/IN/TCS", "Tata Consultancy");
  const pick = (name: string) => page.getByTestId("company-card").locator("label.viz-pick", { hasText: name }).locator("select");
  await pick("Period").selectOption({ index: 1 }); await pick("Draw as").selectOption("candles");
  await expect(page).toHaveURL(/draw=candles/); await expect(page).toHaveURL(/over=/);
  const over = await pick("Period").inputValue(), at = page.url();
  await page.evaluate(() => localStorage.removeItem("stratlab.view.company-price"));
  await page.goto(at);
  await expect(pick("Period")).toHaveValue(over); await expect(pick("Draw as")).toHaveValue("candles");
  await page.goto("/research/IN/INFY");
  await expect(pick("Period")).toHaveValue("1Y");
});

test("the index's own line steps over the row of strikes it stands among", async ({ page }) => {
  await open(page, "/trade/positioning", "Where the NIFTY options are");
  const cut = await page.getByTestId("strikes-picture").evaluate((e) => {
    const [a, b] = (e.querySelector("path.viz-mark")!.getAttribute("d")!.match(/V([\d.]+)M[\d.]+,([\d.]+)/) ?? []).slice(1).map(Number);
    return [...e.querySelectorAll("g > text")].every((t) => { const y = Number(t.getAttribute("y")); return y - 11 >= a && y <= b; });
  });
  expect(cut).toBe(true);
});

test("on a phone Columns and Sort share a line where both fit", async ({ page, viewport }) => {
  test.skip(!small(viewport!.width), "a phone's layout");
  await open(page, "/research/corporate-actions", "Coming up");
  const bar = page.locator(".behind-bar", { hasText: "Coming up" }), a = await bar.locator(".viz-many").first().boundingBox(), b = await bar.locator(".k-sort-by").first().boundingBox();
  expect(Math.abs(a!.y - b!.y)).toBeLessThan(6);
});

test("the (i) of a page's title tells the short names that page shows, India and US", async ({ page }) => {
  for (const [path, ready, words] of [["/research/IN/RELIANCE", "The past year", ["P/E:", "Debt to equity:"]], ["/research/US/AAPL", "The past year", ["P/E:"]], ["/trade/positioning", "Where the NIFTY options are", ["Max pain:", "Strike:"]]] as const) {
    await open(page, path, ready);
    await page.locator("main .k-page-head .info-btn").first().click();
    for (const w of words) await expect(page.locator(".info-pop .info-words")).toContainText(w);
    await page.keyboard.press("Escape");
    await expect(page.locator(".info-pop")).toHaveCount(0);
  }
});

test("a word a beginner looks up is told in the search, and is on Help", async ({ page }) => {
  await open(page, "/help", "Take a tour");
  await page.getByRole("button", { name: /Futures and options/ }).first().click();
  await expect(page.getByTestId("help-words")).toContainText("Max pain");
  await page.getByRole("button", { name: "Search all of StratLab" }).click();
  const box = page.locator(".palette");
  await expect(box).toBeVisible();
  await page.keyboard.type("what is TDS");
  await expect(box).toContainText("Tax taken out before the money reaches you.");
  await page.keyboard.press("Enter");
  await expect(box).toContainText("Tax taken out before the money reaches you.");
});

test("back from a company, a list stands in the order and at the place it was left", async ({ page, isMobile }) => {
  test.skip(isMobile, "a phone sorts by its own select");
  await open(page, "/invest/movers", "Movers");
  const table = page.locator("main table").last(), first = () => table.locator("tbody tr").first().innerText();
  await table.scrollIntoViewIfNeeded();
  const was = await first();
  await table.getByRole("button", { name: "Sector" }).click();
  await expect.poll(first).not.toBe(was);
  const sorted = await first(), y = await page.evaluate(() => window.scrollY);
  await table.locator("tbody a").first().click();
  await page.waitForURL(/\/research\/IN\//);
  await page.goBack();
  await expect.poll(first).toBe(sorted);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(y - 60);
});

test("on a phone's one line of filters, one that leaves nothing out shows its name, not \"Everything\"", async ({ page, isMobile }) => {
  test.skip(!isMobile, "the one line is a phone's");
  await page.addInitScript(() => localStorage.setItem("stratlab.filters", ""));
  await open(page, "/money/rates", "Rates");
  const picks = page.locator("main .viz-filters").first().locator(".viz-pick[data-keep], [data-keep] .viz-pick");
  await expect(picks).toHaveCount(2);
  await expect(picks.nth(1).locator(".viz-pick-k")).not.toHaveClass(/sr-only/);
  await expect(picks.nth(1).locator(".viz-pick-v")).toHaveClass(/sr-only/);
});
