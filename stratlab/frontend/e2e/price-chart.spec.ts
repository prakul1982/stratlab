import { expect, test, type Locator, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// The price chart on a company page and on a backtest in a notebook: chart types, indicators, drawings, zoom and
// reset, full screen, older candles loading on scroll-back, and nothing wider than a phone's screen.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
// Desktop and phone run at the same time and both save drawings, so each signs in as its own user.
const USERS: Record<string, [string, string, string]> = { desktop: ["admin-token", "u-admin", "owner@example.com"], phone: ["pro-token", "u-pro", "pro@example.com"] };
let admin = { Authorization: "Bearer admin-token" };
let session = sessionOf(USERS.desktop);
function sessionOf([token, id, email]: [string, string, string]) {
  return { access_token: token, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
    refresh_token: "r", user: { id, aud: "authenticated", email, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}
test.beforeEach(async ({ request }, info) => {
  const u = USERS[info.project.name] ?? USERS.desktop;
  admin = { Authorization: `Bearer ${u[0]}` };
  session = sessionOf(u);
  await request.put(`${API}/me/prefs`, { headers: admin, data: { level: "some", focus: "both" } });     // no welcome questions
});

/** "IN:RELIANCE" as the path the drawings API uses: IN/RELIANCE. */
const where = (key: string) => key.replace(":", "/");

/** No drawings on this symbol yet, for this test's user. */
async function noDrawings(request: import("@playwright/test").APIRequestContext, symbol: string) {
  const r = await request.put(`${API}/me/drawings/${where(symbol)}`, { headers: admin, data: { drawings: [], layout: null } });
  expect(r.ok(), await r.text()).toBeTruthy();
}

async function open(page: Page, path: string, tab?: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => {
    localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1");
    for (const k of Object.keys(localStorage)) if (k.startsWith("stratlab.pc.")) localStorage.removeItem(k);
  }, session);
  await page.goto(path);
  await page.getByText("What brings you here?").waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  if (tab) await openRow(page, tab);
  const chart = page.getByTestId("price-chart").first();
  await expect(chart).toHaveAttribute("data-bars", /^[1-9]\d*$/, { timeout: 30_000 });
  await chart.scrollIntoViewIfNeeded();
  return { chart, errors };
}

const num = async (chart: Locator, key: string) => Number(await chart.getAttribute(`data-${key}`));

async function noOverflow(page: Page) {
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
}

/** Every control in the chart is big enough for a finger on a phone. */
async function touchable(chart: Locator) {
  const small = await chart.evaluate((root) => Array.from(root.querySelectorAll("button, select, input")).filter((el) => {
    const b = el.getBoundingClientRect();
    return b.width > 0 && b.height > 0 && b.height < 32;
  }).map((el) => `${el.tagName} "${(el.textContent || el.getAttribute("aria-label") || "").trim().slice(0, 20)}" ${Math.round(el.getBoundingClientRect().height)}px`));
  expect(small, "controls too small to tap").toEqual([]);
}

/** The top bar is at most two rows on a phone (it was three at 360-390px), and still has every control (LO1-1). */
async function twoRows(page: Page, chart: Locator) {
  for (const w of [390, 360]) {
    await page.setViewportSize({ width: w, height: 860 });
    await expect.poll(async () => chart.locator(".pc-bar").evaluate((bar) => {
      const tops = Array.from(bar.children).filter((el) => el.getBoundingClientRect().height > 0).map((el) => el.getBoundingClientRect().top).sort((a, b) => a - b);
      return tops.filter((t, i) => i === 0 || t - tops[i - 1] > 20).length;      // a new row starts more than 20px lower
    }), { message: `top bar rows at ${w}px` }).toBeLessThanOrEqual(2);
    for (const name of ["Chart type", "Timeframe"]) await expect(chart.getByRole("combobox", { name })).toBeVisible();
    for (const name of ["Indicators", "Draw"]) await expect(chart.getByRole("button", { name, exact: true })).toBeVisible();
    await touchable(chart);
  }
  await chart.getByRole("button", { name: "Draw", exact: true }).click();
  const sheet = page.getByRole("dialog", { name: "Drawing tools" });
  for (const name of ["Undo", "Redo", "Drawing tools and shortcuts"]) await expect(sheet.getByRole("button", { name, exact: true })).toBeVisible();
  await sheet.getByRole("button", { name: "Done" }).click();
  await page.setViewportSize({ width: 412, height: 839 });
}

async function addIndicator(page: Page, chart: Locator, name: RegExp) {
  await chart.getByRole("button", { name: "Indicators" }).click();
  await page.getByRole("menuitem", { name, exact: true }).click();
}

const GROUP: Record<string, string> = { "Trend line": "Lines", "Horizontal line": "Lines", "Price level": "Lines", "Ray": "Lines" };
async function pickTool(page: Page, chart: Locator, name: string, phone: boolean) {
  if (name === "Price level") name = "Horizontal line";
  if (phone) {
    await chart.getByRole("button", { name: "Draw", exact: true }).click();
    await page.getByRole("button", { name, exact: true }).click();
  } else {
    await chart.getByRole("button", { name: GROUP[name] ?? "Lines", exact: true }).click();
    await page.getByRole("menuitem", { name, exact: true }).click();
  }
}

/** The plot's box once it's on screen and has stopped moving (the page around it may still be laying out). */
async function stageBox(chart: Locator) {
  const stage = chart.locator(".pc-stage");
  await stage.scrollIntoViewIfNeeded();
  let box = (await stage.boundingBox())!;
  await expect.poll(async () => {
    const now = (await stage.boundingBox())!;
    const same = now.x === box.x && now.y === box.y && now.width === box.width && now.height === box.height;
    box = now;
    return same;
  }, { timeout: 5000, intervals: [100] }).toBe(true);
  return box;
}

/** Drag across the chart's plot, from and to fractions of its size. */
async function dragOn(page: Page, chart: Locator, from: [number, number], to: [number, number]) {
  const box = await stageBox(chart);
  await page.mouse.move(box.x + box.width * from[0], box.y + box.height * from[1]);
  await page.mouse.down();
  await page.mouse.move(box.x + box.width * (from[0] + to[0]) / 2, box.y + box.height * (from[1] + to[1]) / 2, { steps: 4 });
  await page.mouse.move(box.x + box.width * to[0], box.y + box.height * to[1], { steps: 4 });
  await page.mouse.up();
}

/** The full set of checks, on whichever page the chart is on. */
async function exercise(page: Page, chart: Locator, phone: boolean, key: string) {
  // chart types, remembered
  await chart.getByLabel("Chart type").selectOption("heikin");
  await expect(chart).toHaveAttribute("data-type", "heikin");
  await chart.getByLabel("Chart type").selectOption("bars");
  await expect(chart).toHaveAttribute("data-type", "bars");
  expect(await page.evaluate(() => localStorage.getItem("stratlab.pc.type"))).toBe('"bars"');
  await chart.getByLabel("Chart type").selectOption("candles");

  // an indicator: add, change its setting, remove
  const before = await num(chart, "studies");
  await addIndicator(page, chart, /Moving average \(SMA\)/);
  await expect(chart).toHaveAttribute("data-studies", String(before + 1));
  await expect(chart.locator(".pc-legend")).toContainText("SMA 20");
  await chart.getByRole("button", { name: "Settings for SMA 20" }).click();
  await page.getByRole("dialog", { name: /SMA 20 settings/ }).getByLabel("Length").fill("50");
  await expect(chart.locator(".pc-legend")).toContainText("SMA 50");
  await page.getByRole("button", { name: "Done" }).click();
  await addIndicator(page, chart, /^RSI/);
  await expect(chart).toHaveAttribute("data-studies", String(before + 2));
  await chart.getByRole("button", { name: "Remove SMA 50" }).click();
  await expect(chart).toHaveAttribute("data-studies", String(before + 1));
  await chart.getByRole("button", { name: /^Remove RSI/ }).click();
  await expect(chart).toHaveAttribute("data-studies", String(before));

  // draw a trend line, see it saved to the account, then delete it
  await pickTool(page, chart, "Trend line", phone);
  await expect(chart).toHaveAttribute("data-tool", "trend");
  await dragOn(page, chart, [0.3, 0.55], [0.6, 0.7]);
  await expect(chart).toHaveAttribute("data-drawings", "1");
  await expect(chart).not.toHaveAttribute("data-selected", "");
  await expect.poll(async () => (await (await page.request.get(`${API}/me/drawings/${where(key)}`, { headers: admin })).json()).drawings.length, { timeout: 5000 }).toBe(1);
  await chart.getByRole("button", { name: "Delete drawing" }).click();
  await expect(chart).toHaveAttribute("data-drawings", "0");
  await expect.poll(async () => (await (await page.request.get(`${API}/me/drawings/${where(key)}`, { headers: admin })).json()).drawings.length, { timeout: 5000 }).toBe(0);
  // a price level: one click; selected by clicking it again, deleted with the key
  await pickTool(page, chart, "Price level", phone);
  const stage = chart.locator(".pc-stage");
  const at = async (fx: number, fy: number) => { const b = await stageBox(chart); await page.mouse.click(b.x + b.width * fx, b.y + b.height * fy); };
  await at(0.4, 0.6);
  await expect(chart).toHaveAttribute("data-drawings", "1");
  await at(0.2, 0.42);                     // somewhere else: deselects
  await expect(chart).toHaveAttribute("data-selected", "");
  await at(0.5, 0.6);                      // on the line: selects
  await expect(chart).not.toHaveAttribute("data-selected", "");
  await page.keyboard.press("Delete");
  await expect(chart).toHaveAttribute("data-drawings", "0");

  // zoom in, then reset: the first view is measured after a reset, so the price axis has already settled on its labels
  await chart.getByRole("button", { name: "Reset the view" }).click();
  const spacing = await num(chart, "spacing");
  if (phone) await chart.locator(".pc-stage").press("+");
  else await chart.getByRole("button", { name: "Zoom in" }).click();
  await expect.poll(() => num(chart, "spacing")).toBeGreaterThan(spacing * 1.1);
  if (!phone) {
    const box = (await stage.boundingBox())!;
    await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
    const s2 = await num(chart, "spacing");
    await page.mouse.wheel(0, 300);                 // wheel down zooms out around the pointer
    await expect.poll(() => num(chart, "spacing")).toBeLessThan(s2);
  }
  await chart.getByRole("button", { name: "Reset the view" }).click();
  // back to the first view (the price axis may have widened a few px for longer labels meanwhile)
  await expect.poll(async () => Math.abs(await num(chart, "spacing") / spacing - 1)).toBeLessThan(0.06);

  // log and % scales
  await chart.getByRole("button", { name: "Log" }).click();
  await expect(chart).toHaveAttribute("data-mode", "log");
  await chart.getByRole("button", { name: "%" }).click();
  await expect(chart).toHaveAttribute("data-mode", "percent");
  await chart.getByRole("button", { name: "%" }).click();
  await expect(chart).toHaveAttribute("data-mode", "normal");

  // full screen and back
  await chart.getByRole("button", { name: "Full screen" }).click();
  await expect(chart).toHaveAttribute("data-full", "true");
  const vh = page.viewportSize()!.height;
  await expect.poll(async () => (await chart.locator(".pc-stage").boundingBox())!.height).toBeGreaterThan(vh * 0.5);
  await noOverflow(page);
  await chart.getByRole("button", { name: "Exit full screen" }).click();
  await expect(chart).toHaveAttribute("data-full", "false");

  // the PNG download (a laptop's: a phone's chart keeps its top bar short, R1-080)
  if (!phone) {
    const download = page.waitForEvent("download");
    await chart.getByRole("button", { name: "Download as PNG" }).click();
    expect((await download).suggestedFilename()).toMatch(/\.png$/);
  }

  // the table view
  await chart.getByRole("button", { name: "Table" }).click();
  await expect(chart.locator(".pc-table tbody tr").first()).toBeVisible();
  await chart.getByRole("button", { name: "Table" }).click();
}

test("price chart on a company page: types, indicators, drawings, zoom, full screen", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  await noDrawings(request, "IN:RELIANCE");
  const chunks: string[] = [];
  page.on("request", (r) => { if (/PriceChart-[\w-]+\.js$/.test(r.url())) chunks.push(r.url()); });
  const { chart, errors } = await open(page, "/research/IN/RELIANCE?part=chart");
  expect(chunks.length, "the chart's code loads in its own file").toBe(1);
  if (phone) await twoRows(page, chart);
  await exercise(page, chart, phone, "IN:RELIANCE");
  // timeframes: hourly candles, then scroll back until older ones load (a phone picks it from one box)
  if (phone) await chart.getByRole("combobox", { name: "Timeframe" }).selectOption("1h");
  else await chart.getByRole("group", { name: "Timeframe" }).getByRole("button", { name: "1 hour", exact: true }).click();
  await expect(chart).toHaveAttribute("data-loaded", "1h", { timeout: 20_000 });
  await expect(chart).toHaveAttribute("data-more", "true");
  const n = await num(chart, "bars");
  await expect(async () => {
    await chart.locator(".pc-stage").focus();
    for (let k = 0; k < 15; k++) await page.keyboard.press("ArrowLeft");
    expect(await num(chart, "bars")).toBeGreaterThan(n);
  }).toPass({ timeout: 30_000 });
  // ranges pick their timeframe
  await chart.getByRole("radio", { name: "5Y" }).click();
  await expect(chart).toHaveAttribute("data-tf", "1w");
  // compare with another company on a % scale
  await chart.getByRole("button", { name: "Compare", exact: true }).click();
  const box = page.getByRole("form", { name: "Compare with another symbol" });
  // the fake world prices any symbol; the real one has no candles for a symbol that isn't listed
  await page.route("**/research/chart/IN/ZZZZ*", (r) => r.fulfill({ status: 404, contentType: "application/json",
    body: JSON.stringify({ detail: { code: "not_found", message: "No such company." } }) }));
  await box.getByLabel("Symbol to compare").fill("ZZZZ");
  await box.getByRole("button", { name: "Compare", exact: true }).click();
  await expect(box.getByRole("alert")).toContainText("No prices found for ZZZZ", { timeout: 20_000 });     // said in the box (DD-042)
  await box.getByLabel("Symbol to compare").fill("TCS");
  await box.getByRole("button", { name: "Compare", exact: true }).click();
  await expect(chart).toHaveAttribute("data-mode", "percent");
  await expect(chart.locator(".pc-legend")).toContainText("TCS");
  await noOverflow(page);
  if (phone) await touchable(chart);
  expect(errors).toEqual([]);
  await expect(chart.locator(".pc-legend")).not.toContainText(/NaN|undefined|Infinity/);
});

test("price chart on a backtest: candles with the trades and the rules' indicators", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const ema = { name: "Chart check", tf: "1d", entry: [{ l: { t: "ema", p: 10 }, op: "xa", r: { t: "ema", p: 30 } }],
    exit: [{ l: { t: "ema", p: 10 }, op: "xb", r: { t: "ema", p: 30 } }], risk: { capital: 10000, riskPct: 2, sl: 4, tgt: 0, brokerage: 0, slippage: 0.05 } };
  const nb = await (await request.post(`${API}/notebooks`, { headers: admin, data: { name: `Chart ${info.project.name}`, question: "q", strategy: ema, instrument: "CRYPTO:BTC-USD" } })).json();
  const run = await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: admin, data: { days: 800 } });
  expect(run.ok(), await run.text()).toBeTruthy();
  await noDrawings(request, "CRYPTO:BTC-USD");
  const { chart, errors } = await open(page, `/n/${nb.id}/e/1`, "chart");          // (updated on purpose, web249: the price with the trades is a tab under the run's picture)
  await expect(chart).toHaveAttribute("data-studies", "2");          // EMA 10 and EMA 30, from the rules
  await expect(chart.locator(".pc-legend")).toContainText("EMA 10");
  expect(await num(chart, "markers")).toBeGreaterThan(0);
  await exercise(page, chart, phone, "CRYPTO:BTC-USD");
  await noOverflow(page);
  if (phone) await touchable(chart);
  expect(errors).toEqual([]);
});

test("pages without a price chart don't download its code", async ({ page }) => {
  const chunks: string[] = [];
  page.on("request", (r) => { if (/PriceChart-[\w-]+\.js$/.test(r.url())) chunks.push(r.url()); });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto("/plans");
  await expect(page.getByText("Plans").first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(500);
  expect(chunks).toEqual([]);
});
