import { expect, test, type Page } from "@playwright/test";
import { cardOf, openRow } from "./calm-kit";

// The company page as the owner approved it (30 Dec 2026): the price with its returns beside its picture, the day on a strip, six figures, its files in rows, and the page's four views as boxes.
const API = process.env.E2E_API!;
async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
  await page.addInitScript(() => { localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 8640000, refresh_token: "r",
    user: { id: "u-admin", aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } })); localStorage.setItem("stratlab.tour.v1", "1"); });
  await page.goto(path);
  await expect(page.getByTestId("company-price")).toBeVisible({ timeout: 45_000 });
  return errors;
}
const get = (page: Page, path: string) => page.evaluate(async ([a, p]) => (await fetch(a + p, { headers: { Authorization: "Bearer admin-token" } })).json(), [API, path] as const);
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

test("pressing a return draws that period beside it, as a line or as candles, and the year's high is one figure on the whole page", async ({ page }) => {
  test.setTimeout(120_000);
  // a stray daily high over the year's, as INFY had (1,805.83 beside a 52-week high of 1,728)
  await page.route(/\/research\/chart\/IN\/TATASTEEL\?/, async (r) => { const res = await r.fetch(), j = await res.json(); if (j.candles?.length > 60) j.candles[j.candles.length - 40].h *= 1.4; await r.fulfill({ response: res, json: j }); });
  const errors = await open(page, "/research/IN/TATASTEEL"), card = page.getByTestId("company-card"), year = card.getByTestId("year-line"), svg = year.locator("svg");
  await expect(svg).toBeVisible({ timeout: 30_000 });
  const c = await get(page, "/research/company/IN/TATASTEEL?lean=1"), high = `₹${c.range52.high.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  await expect(card.getByTestId("day-facts")).toContainText(high);
  await expect(svg).toContainText(`High ${high}`);
  const returns = await get(page, "/research/returns/IN/TATASTEEL");
  expect(returns.bases ?? returns).toBeTruthy();
  for (const [row, words] of [["6 months", "The past 6 months"], ["5 years", "The past 5 years"]]) {
    await card.getByTestId("returns").getByRole("button", { name: row }).click();
    await expect(card.getByRole("heading", { name: words })).toBeVisible();
    await expect(svg).toHaveAttribute("aria-label", new RegExp(`over the past ${row}`), { timeout: 30_000 });
    expect(Number((await svg.locator(".viz-said").first().innerText().catch(() => svg.locator(".viz-said").first().textContent()))!.replace(/[^\d.]/g, "")), `${row}: no high over the year's own`).toBeLessThanOrEqual(c.range52.high + 0.01);
  }
  await card.getByRole("combobox", { name: "Draw as" }).selectOption("candles");
  await expect(year).toHaveAttribute("data-kind", "candles");
  expect(await svg.locator(".viz-candle").count()).toBeGreaterThan(20);
  await card.getByRole("combobox", { name: "Period" }).selectOption("1Y");
  await expect(card.getByTestId("returns").getByRole("button", { name: "1 year" })).toHaveAttribute("aria-pressed", "true");
  await card.getByRole("button", { name: "Full chart" }).click();
  await expect(page.locator("#co-chart")).toBeVisible({ timeout: 30_000 });
  await expect(page).toHaveURL(/part=chart/);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("the four views are boxes of one choice, by a press or by the arrow keys", async ({ page }) => {
  test.setTimeout(120_000);
  const errors = await open(page, "/research/IN/TATASTEEL"), views = page.getByRole("radiogroup", { name: "Show" });
  await expect(views.getByRole("radio")).toHaveCount(4);
  await expect(views.getByRole("radio", { name: "Overview" })).toHaveAttribute("aria-checked", "true");
  await views.getByRole("radio", { name: "Filings and deals" }).click();
  await expect(page.getByTestId("view-filings")).toBeVisible(); await expect(page).toHaveURL(/view=filings/);
  await page.keyboard.press("ArrowRight");
  await expect(views.getByRole("radio", { name: "Value it yourself" })).toBeFocused(); await expect(page).toHaveURL(/view=dcf/);
  await page.keyboard.press("ArrowRight");
  await expect(page.getByTestId("view-overview")).toBeVisible();
  expect(errors).toEqual([]);
});

test("the table under the bars has every line the server gave, for the periods drawn", async ({ page }, info) => {
  test.setTimeout(120_000);
  const errors = await open(page, "/research/IN/TATASTEEL?part=trend"), table = page.locator("#co-trend table").first();
  await expect(table).toBeVisible({ timeout: 45_000 });
  const st = await get(page, "/research/company/IN/TATASTEEL/statements"), q = st.quarters;
  await expect(table.locator("tbody tr")).toHaveCount(q.rows.length);
  await expect(table.locator("tbody th").first()).toContainText(q.rows[0].label);
  // the newest quarter's column, every line of it
  const last = await table.locator("tbody tr td:last-child").allInnerTexts();
  q.rows.forEach((r: { label: string; values: (number | null)[] }, i: number) => { const v = r.values[r.values.length - 1]; if (v == null) expect(last[i]).toMatch(/^[–-]?$/); else expect(Math.abs(Number(last[i].replace(/[^\d.]/g, "")) - Math.abs(v)), r.label).toBeLessThan(0.51); });
  if (info.project.name === "phone") await expect(page.locator("#co-trend").getByRole("button", { name: "Earlier" })).toBeEnabled();
  // by the year, the same table follows the picture
  await page.locator("#co-trend").getByRole("combobox", { name: "Show" }).selectOption("years");
  await expect(table.locator("tbody tr")).toHaveCount(st.sections.find((s: { key: string }) => s.key === "pl").rows.length);
  await openRow(page, "co-made");
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("who owns it: a column a quarter, each owner's share as the server gave it, then the named holders", async ({ page }) => {
  const errors = await open(page, "/research/IN/TATASTEEL?part=owners"), list = page.getByRole("list", { name: "Each owner's share" });
  await expect(list).toBeVisible({ timeout: 45_000 });
  const h = await get(page, "/research/company/IN/TATASTEEL/shareholding"), now = h.quarters[h.quarters.length - 1];
  for (const [k, name] of [["promoters", "Promoters"], ["fiis", "Foreign funds"], ["diis", "Indian funds"], ["public", "Public"]]) if (now[k]) await expect(list.getByRole("listitem").filter({ hasText: name })).toContainText(`${now[k].toFixed(1)}%`);
  await expect(page.getByTestId("co-owners-bands")).toHaveAttribute("data-n", String(h.quarters.length));
  // the note says which quarter the shares are of, and its age when a newer quarter should be out (28 Oct against Jun: found by the parts check of 30 Dec 2026)
  await expect(page.getByTestId("owners-as-of")).toContainText(`As of ${now.quarter} (4 months old). Changes are since ${h.quarters[0].quarter}`);
  await expect(page.locator("#co-holders")).toBeVisible();
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("its next results say the day and offer its filings by email; every figure of the card is on the first screens of a phone", async ({ page }, info) => {
  const errors = await open(page, "/research/IN/TATASTEEL"), files = page.getByTestId("company-downloads");
  await expect(files.getByText(/Results (on|filed)/)).toBeVisible({ timeout: 30_000 });
  await expect(files.getByRole("button", { name: /Excel/ })).toBeVisible();
  const mail = page.getByTestId("follow-results");
  if (await mail.count()) { await mail.click(); await expect(page.getByTestId("follow-sheet")).toBeVisible(); await page.keyboard.press("Escape"); }
  if (info.project.name === "phone") {
    const y = async (s: string) => (await page.locator(s).first().boundingBox())!.y;
    expect(await y(".viz-year")).toBeLessThan(await y('[data-testid="returns"]')); expect(await y('[data-testid="returns"]')).toBeLessThan(await y(".inv-actions"));
    expect(await page.locator(".inv-actions > *").count(), "one row: watch, alert, more").toBe(3);
    await page.getByTestId("company-more").click();
    for (const n of [/Follow/, /Test a strategy/, "Share", "Test a SIP"]) await expect(page.getByRole("group", { name: /^More for/ }).getByRole("button", { name: n })).toBeVisible();
    expect(await sideways(page)).toBeLessThanOrEqual(0);
  }
  expect(errors).toEqual([]);
});

// (30 Dec 2026: the test world's AI answers one company and gives the rest an empty reply, so the parts check of the new page couldn't see this read for three of its companies)
for (const [region, sym] of [["IN", "HDFCBANK"], ["US", "AAPL"], ["IN", "ORIONPOLY"]]) test(`the AI read of ${sym} opens with its words, their day, its table and its ideas`, async ({ page }) => {
  test.setTimeout(120_000);
  const idea = { title: "A strong stock that dips", text: "buy when RSI(2) is under 10 above the 200-day average", why: "Its trend is up." };
  await page.route(new RegExp(`/research/company/${region}/${sym}/ai`), (r) => r.fulfill({ json: { summary: `What the numbers of ${sym} say.`, facts: [{ id: "growth", label: "Growth", items: [{ label: "Revenue, 3 years", text: "11.6% a year" }] }, { id: "price", label: "Price trend", items: [{ label: "Stage (150-day average)", text: "Stage 3 (topping)" }] }],
    valuation_note: "", bull: ["Debt is under a year of profit"], bear: [], segments: [], position: "", region, price_facts: { one_year_change: "−2.4%", as_of: "2026-10-28" }, watch: ["Its next results"], ideas: [idea], generated_at: Date.parse("2026-10-27T06:00:00Z") / 1000 }, headers: { "access-control-allow-origin": "*" } }));
  const errors = await open(page, `/research/${region}/${sym}`);
  await openRow(page, "co-ai");
  const read = cardOf(page, "co-ai");
  await expect(read).toContainText(`What the numbers of ${sym} say.`, { timeout: 30_000 });
  await expect(read).toContainText("The words of this read were written 27 Oct 2026; the figures in the tables below are the page's own");
  for (const words of ["Growth", "Revenue, 3 years", "11.6% a year", "Price trend", "Price now", "1-year price change −2.4% (as of 28 Oct 2026)", "Notable figures", "Debt is under a year of profit", "What to watch", "Its next results", idea.title, idea.why]) await expect(read).toContainText(words);
  for (const name of ["Save read", "Refresh", "About Stage 3 (topping)", "Test this idea →"]) await expect(read.getByRole("button", { name })).toBeVisible();
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("between a phone and a wide screen no row of tabs pushes the page, and every tab is in view", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "its windows are set here");
  test.setTimeout(150_000);
  const errors = await open(page, "/research/IN/TATASTEEL");
  for (const [path, id] of [["/research/IN/TATASTEEL", "co-tabs"], ["/research/IN/TATASTEEL?view=filings", "cf-tabs"], ["/research/IN/TATASTEEL?view=analysis", "co-stmt-tabs"]]) {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(path);
    const row = page.getByTestId(id);
    await expect(row).toBeVisible({ timeout: 45_000 });
    for (const width of [660, 800, 950, 1024, 1100, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      await expect.poll(() => sideways(page), `${path} at ${width}`).toBeLessThanOrEqual(0);
      await expect.poll(() => row.evaluate((e) => e.scrollWidth - e.clientWidth), `${path} at ${width}: the row holds its tabs`).toBeLessThanOrEqual(1);
    }
  }
  expect(errors).toEqual([]);
});

test("on a phone the foot's links are under the boxes, a long one open or not, never between two of them", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "a phone's order");
  test.setTimeout(150_000);
  let long = 0, boxed = 0;
  for (const path of ["/research/IN/RELIANCE?view=analysis", "/research/IN/TATASTEEL?view=analysis", "/research/IN/TATASTEEL?view=filings", "/research/US/AAPL?view=analysis"]) {
    const errors = await open(page, path), behind = page.getByTestId("behind").first(), boxes = behind.locator(":scope > .behind-boxes");
    await expect(behind.locator(":scope > .behind-foot")).toBeAttached({ timeout: 45_000 });
    await page.waitForLoadState("networkidle");
    // the box with the most rows, whichever the figures give (a company whose parts are all important ones has cards alone)
    const most = (await boxes.locator("[data-row]").evaluateAll((els) => els.map((e) => ({ id: e.getAttribute("data-row")!, n: Number(/(\d[\d,]*)/.exec(e.textContent ?? "")?.[1]?.replace(/,/g, "") ?? 0) })))).sort((a, b) => b.n - a.n)[0];
    if (most) { await openRow(page, most.id); boxed++; if (most.n > 20) long++; }
    const at = await behind.evaluate((el) => { const foot = el.querySelector(":scope > .behind-foot")!; return { foot: foot.getBoundingClientRect().top, above: Math.max(...[...el.children].filter((x) => x !== foot && !x.hasAttribute("data-after")).map((x) => x.getBoundingClientRect().bottom)) }; });
    expect(at.foot, `${path} ${most?.id ?? "cards"}: the foot is under the boxes and the short parts (a long one stands after it, lib/behind)`).toBeGreaterThanOrEqual(at.above);
    await expect(page.locator("main sup"), "no raised mark beside a figure").toHaveCount(0);
    expect(errors).toEqual([]);
  }
  expect(boxed, "pages with boxes").toBeGreaterThan(1);
  expect(long, "a box with a long list was opened").toBeGreaterThan(0);
});

test("on a phone with an alert on, Watch, Set alert, the count and More still stand in one row", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "a phone's row of buttons");
  await page.route(`${API}/alerts`, async (r) => (r.request().method() === "GET" ? r.fulfill({ json: { active: [{ id: "a1", region: "IN", symbol: "TATASTEEL", kind: "price", op: "above", value: 500, period: null, repeat: false, note: null, status: "active", created_at: "2026-10-28T07:48:33Z" }], triggered: [], limit: 100, count: 1, channels: [], email: null, email_confirmed: true }, headers: { "access-control-allow-origin": "*" } }) : r.fallback()));
  const errors = await open(page, "/research/IN/TATASTEEL"), row = page.locator(".co-row");
  await expect(row.getByTestId("alerts-on")).toHaveText("1 alert on");
  for (const width of [390, 360]) {
    await page.setViewportSize({ width, height: 844 });
    const mid = await row.locator(":scope > *").evaluateAll((els) => els.map((e) => { const b = e.getBoundingClientRect(); return b.top + b.height / 2; }));
    expect(mid.length).toBe(4);
    expect(Math.max(...mid) - Math.min(...mid), `one middle line at ${width}`).toBeLessThanOrEqual(1);
    expect(await sideways(page)).toBeLessThanOrEqual(0);
  }
  expect(errors).toEqual([]);
});

for (const path of ["/research/IN/RELIANCE", "/research/US/AAPL"])
  test(`the wait has the page's own shape, so nothing moves when the company arrives: ${path}`, async ({ page }) => {
    await page.addInitScript(() => { const w = window as unknown as { __moved: number }; w.__moved = 0; new PerformanceObserver((l) => { for (const e of l.getEntries() as unknown as { value: number; hadRecentInput: boolean }[]) if (!e.hadRecentInput) w.__moved += e.value; }).observe({ type: "layout-shift", buffered: true }); });
    // the company answers late, so the wait is seen
    await page.route(/\/research\/company\/(IN|US)\/[A-Z]+(\?|$)/, async (r) => { await new Promise((ok) => setTimeout(ok, 900)); await r.fallback(); });
    for (const visit of ["first", "second"]) {
      if (visit === "first") await open(page, path); else { await page.reload(); await expect(page.getByTestId("company-price")).toBeVisible({ timeout: 45_000 }); }
      await page.waitForTimeout(2500);
      expect(await page.evaluate(() => (window as unknown as { __moved: number }).__moved), `${visit} visit`).toBeLessThan(0.02);
    }
  });
