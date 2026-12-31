import { expect, test, type Page } from "@playwright/test";
import { openAll, openRow } from "./calm-kit";

// A theme's page as the owner approved it (30 Dec 2026): how its companies did against the index with every company as a circle, six figures, what it is, its files, the parts it is made of as boxes, its
// companies part by part, and a box for everything else.
const API = process.env.E2E_API!, THEME = "India steel and mining", URL_ = `/research/themes?region=IN&q=${encodeURIComponent(THEME)}`;
async function open(page: Page, path = URL_, who = "admin") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.route("**/*", (r) => { const h = new URL(r.request().url()).hostname; return h === "127.0.0.1" || h === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" }); });
  await page.route(`${API}/me`, async (r) => { const res = await r.fetch(); await r.fulfill({ response: res, json: { ...(await res.json()), established: true } }); });
  await page.addInitScript((w) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: `${w}-token`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 8640000, refresh_token: "r",
    user: { id: `u-${w}`, aud: "authenticated", email: "reader@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } })); localStorage.setItem("stratlab.tour.v1", "1"); }, who);
  await page.goto(path);
  await expect(page.getByTestId("theme-about")).toBeVisible({ timeout: 60_000 });
  return errors;
}
const get = (page: Page, path: string) => page.evaluate(async ([a, p]) => (await fetch(a + p, { headers: { Authorization: "Bearer admin-token" } })).json(), [API, path] as const);
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const pct = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`;
type Co = { symbol: string; name: string; cap: number | null; calc?: { in: boolean } };
const theirs = async (page: Page) => {
  const dive = await get(page, `/research/theme-dive?region=IN&q=${encodeURIComponent(THEME)}`), read = () => get(page, `/research/theme-dive/prices?region=IN&q=${encodeURIComponent(THEME)}`);
  await expect.poll(async () => (await read()).pending, { message: "every company's candles are read", timeout: 45_000 }).toBe(0);
  const prices = await read();
  return { dive, prices, counted: (dive.layers as { companies: Co[] }[]).flatMap((l) => l.companies).filter((c) => c.calc?.in !== false) };
};

test("the top says what the server gave: the middle company, how many beat the index, both ends; a return pressed places the circles by it", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await open(page), card = page.getByTestId("theme-card"), { prices, counted } = await theirs(page);
  await expect(card.getByTestId("theme-beat")).toBeVisible({ timeout: 45_000 });
  const year = prices.companies.filter((c: { symbol: string }) => counted.some((x) => x.symbol === c.symbol)).map((c: { ret: Record<string, number | null> }) => c.ret["1Y"]).filter((v: number | null) => v != null).sort((a: number, b: number) => a - b);
  const mid = year.length % 2 ? year[(year.length - 1) / 2] : (year[year.length / 2 - 1] + year[year.length / 2]) / 2, bench = prices.returns["1Y"].bench;
  const table = card.getByTestId("returns-beside");
  await expect(table).toContainText(pct(mid), { timeout: 30_000 }); await expect(table).toContainText(pct(bench));
  await expect(card.getByTestId("theme-beat")).toHaveText(`${year.filter((v: number) => v > bench).length} of ${year.length} beat the NIFTY 500`);
  await expect(card.getByTestId("theme-ends")).toContainText(pct(year[year.length - 1])); await expect(card.getByTestId("theme-ends")).toContainText(pct(year[0]));
  await expect(card.locator(".viz-bub")).toHaveCount(year.length);
  for (const [name, key] of [["6 months", "6M"], ["3 months", "3M"]] as const) {
    await card.getByRole("button", { name: new RegExp(`^${name}`) }).click();
    await expect(card.getByRole("button", { name: new RegExp(`^${name}`) })).toHaveAttribute("aria-pressed", "true");
    await expect(card.getByRole("combobox", { name: "Place by" })).toHaveValue(key);
    await expect(card.getByRole("heading", { name: `Every company, by its past ${name}` })).toBeVisible();
  }
  await card.getByRole("combobox", { name: "Colour by" }).selectOption("part");
  await expect(card.locator(".viz-bub[data-tint]").first()).toBeVisible();
  await card.getByRole("button", { name: /^Reset/ }).click();
  await expect(card.getByRole("combobox", { name: "Place by" })).toHaveValue("1Y");
  await expect(page.getByTestId("theme-figures").locator(".kb-tile")).toHaveCount(6);
  await expect(page.getByTestId("theme-title").getByRole("heading", { level: 1 })).toHaveText(THEME);
  await expect(page.getByTestId("theme-title")).toContainText(`${counted.length} listed companies in 3 parts`);
  await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toContainText(THEME);
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("each part is a box that opens on its own section, one at a time, and their shares make the whole", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await open(page), made = page.getByTestId("theme-made-of"), { dive } = await theirs(page);
  const boxes = made.locator("[data-row], button[aria-expanded]").filter({ hasText: /compan(y|ies)/ });
  await expect(boxes).toHaveCount(dive.layers.length);
  let sum = 0;
  for (let i = 0; i < dive.layers.length; i++) {
    const words = await boxes.nth(i).innerText(), share = /([\d.]+)% of the value/.exec(words);
    expect(words).toContain(dive.layers[i].layer); if (share) sum += Number(share[1]);
    await boxes.nth(i).click();
    await expect(boxes.nth(i)).toHaveAttribute("aria-expanded", "true");
    await expect(made.locator('[aria-expanded="true"]').filter({ hasText: /compan(y|ies)/ })).toHaveCount(1);
    const first = [...dive.layers[i].companies].sort((a: Co, b: Co) => (b.cap ?? 0) - (a.cap ?? 0))[0];
    await expect(made.getByTestId("theme-part")).toContainText(first.name.replace(/ (Ltd|Limited)\.?$/, ""), { timeout: 30_000 });
    // (one company alone is listed with its figures: never "nobody is placed here" beside a count)
    await expect(made).not.toContainText("No companies are placed here");
  }
  expect(Math.abs(sum - 100)).toBeLessThan(0.35);
  expect(errors).toEqual([]);
});

test("every section of the deck is on the page once, and every box holds something", async ({ page }) => {
  test.setTimeout(240_000);
  const errors = await open(page), { dive } = await theirs(page), ids: string[] = dive.docspec_web.sections.map((s: { id: string }) => s.id);
  expect(ids.length).toBeGreaterThan(12);
  const names = await page.getByTestId("behind").locator("[data-row]").evaluateAll((els) => els.map((e) => e.getAttribute("data-row")!));
  expect(names.length).toBeGreaterThanOrEqual(10);
  for (const id of names) {
    const part = await openRow(page, id);
    await expect.poll(async () => (await part.innerText()).replace(/\s+/g, " ").length, { message: id, timeout: 45_000 }).toBeGreaterThan(40);
    await expect(part).not.toContainText(/undefined|NaN|\[object/);
  }
  await openAll(page);
  for (const id of ids) await expect(page.locator(`[id="te-${id}"]`), id).toHaveCount(1, { timeout: 45_000 });
  expect(await sideways(page)).toBeLessThanOrEqual(0);
  expect(errors).toEqual([]);
});

test("printed, a theme is whole: every section of the deck and every box, the closed ones too", async ({ page }) => {
  test.setTimeout(240_000);
  const errors = await open(page), { dive } = await theirs(page), ids: string[] = dive.docspec_web.sections.map((s: { id: string }) => s.id);
  const names = await page.getByTestId("behind").locator(".kb-box[data-row]").count();
  expect(names).toBeGreaterThanOrEqual(10);
  await expect(page.locator(".kb-printed")).toHaveCount(0);
  // the box that stands open is printed where it stands, every closed one after it
  const already = await page.getByTestId("behind").locator('.kb-box[aria-expanded="true"]').count(), partOpen = await page.getByTestId("theme-made-of").locator('.kb-box[aria-expanded="true"]').count();
  expect(already).toBeLessThanOrEqual(1);
  await page.emulateMedia({ media: "print", reducedMotion: "reduce" });
  await page.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
  const onPaper = page.getByTestId("behind").locator(".kb-printed");
  await expect(onPaper).toHaveCount(names - already);
  for (const part of await onPaper.all()) {
    await expect(part).toBeVisible();
    await expect.poll(async () => (await part.innerText()).replace(/\s+/g, " ").length, { timeout: 45_000 }).toBeGreaterThan(40);
  }
  for (const id of ids) await expect(page.locator(`[id="te-${id}"]`), id).not.toHaveCount(0, { timeout: 45_000 });
  await expect(page.getByTestId("theme-made-of").locator(".kb-printed")).toHaveCount(dive.layers.length - partOpen);        // the parts, each with its companies
  // and how the figures are made, a link under the boxes on the screen, with its name
  const made = page.locator(".behind-foot").getByRole("region", { name: "How these figures are made" });
  await expect(made).toBeVisible();
  await expect(made.getByRole("heading", { name: "How these figures are made" })).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("afterprint")));
  await expect(page.locator(".kb-printed")).toHaveCount(0);
  await expect(made).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a link to a section opens the box it stands in and goes there", async ({ page }) => {
  test.setTimeout(150_000);
  await open(page, `${URL_}#te-claims`);
  await expect(page.locator('[data-row="theme-risks"]')).toHaveAttribute("aria-expanded", "true", { timeout: 45_000 });
  await expect(page.locator('[id="te-claims"]')).toBeInViewport({ timeout: 30_000 });
  await page.goto("about:blank");
  await open(page, `${URL_}#layer-1`);
  await expect(page.getByTestId("theme-part")).toContainText("Tata Steel", { timeout: 45_000 });
});

test("the companies: every one with its part, its columns to choose, and the filters answered by the picture and the table together", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await open(page), { counted } = await theirs(page), part = await openRow(page, "theme-companies"), table = part.getByRole("table");
  await expect(part.locator("[data-item], .viz-spread-dot, circle").first()).toBeVisible({ timeout: 45_000 });
  for (const c of counted) await expect(table).toContainText(c.name.replace(/ (Ltd|Limited)\.?$/, ""));
  await part.getByRole("textbox", { name: /Find a company/ }).or(part.getByPlaceholder("Find a company")).first().fill("tata");
  await expect(table).toContainText("Tata Steel"); await expect(table).not.toContainText("Coal India");
  expect(errors).toEqual([]);
});

test("a theme with no company of its own says so, and still offers its words, the news and the other themes", async ({ page }) => {
  test.setTimeout(120_000);
  const errors = await open(page, "/research/themes?region=US&q=Semiconductors");
  await expect(page.getByText("No company in this theme has stored figures yet")).toBeVisible({ timeout: 45_000 });
  await expect(page.getByTestId("theme-figures")).toHaveCount(0);
  await expect(page.locator('[data-row="theme-latest"]')).not.toContainText("0 headlines");
  await expect(await openRow(page, "theme-more")).toContainText("Ready to open");
  expect(errors).toEqual([]);
});

test("the files stand in rows with the picture, the words and the buttons on one middle line", async ({ page }) => {
  await open(page);
  const rows = page.getByTestId("theme-downloads").locator(".kb-row");
  await expect(rows).toHaveCount(4);
  if (test.info().project.name === "phone") return;                    // (a phone puts a file's buttons under its words)
  for (const r of await rows.all()) {
    const mids = await r.evaluate((e) => [...e.children].map((c) => { const b = c.getBoundingClientRect(); return b.top + b.height / 2; }));
    expect(Math.max(...mids) - Math.min(...mids), await r.innerText()).toBeLessThanOrEqual(2);
  }
});
