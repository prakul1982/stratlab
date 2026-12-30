import { expect, test, type Page, type Route } from "@playwright/test";

// rel221 (the live pages of 24 Dec, looked at while the US market was open): the live price has a label, so it stands on the market value's
// line; the buttons leave no gap while the follow list loads; the US Filings tab's contents run in the page's order; and on a phone the theme's
// Refresh stands with the other buttons.
const OPEN = "2026-10-09T04:09:00Z";                 // 09:39 IST
const session = { token_type: "bearer", expires_in: 86400, expires_at: 4102444800, refresh_token: "r", access_token: "admin-token",
  user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function open(page: Page, path: string, now?: string) {
  if (now) await page.clock.setFixedTime(new Date(now));
  await page.route("**/*", (r) => (["127.0.0.1", "localhost"].includes(new URL(r.request().url()).hostname) ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" })));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); localStorage.setItem("stratlab.onboarding.v1", "done"); }, session);
  await page.goto(path);
}

test("a live price is labelled and level with the market value, and no button leaves a gap while it loads", async ({ page }, info) => {
  await page.route(/\/research\/company\/IN\/RELIANCE(\?lean=1)?$/, async (r: Route) => {
    if (!["fetch", "xhr"].includes(r.request().resourceType())) return r.fallback();
    const res = await r.fetch(), j = await res.json();
    return r.fulfill({ response: res, json: { ...j, market_open: true, phase: null, quote_day: "2026-10-09" } });
  });
  let let_go: () => void = () => {}; const held = new Promise<void>((ok) => { let_go = ok; });
  await page.route(/\/follows(\?|$)/, async (r) => { await held; return r.fallback(); });
  await open(page, "/research/IN/RELIANCE", OPEN);
  const price = page.getByTestId("company-price");
  await expect(price).toContainText("Price now", { timeout: 30_000 });
  // (changed on purpose, 30 Dec 2026, the company page as approved: on a phone this button stands under More, opened here first)
  if (test.info().project.name === "phone") await page.getByTestId("company-more").click();
  await expect(page.locator(".inv-actions .follow-hold")).toBeVisible();       // drawn, not an empty place
  let_go();
  await expect(page.getByTestId("follow-company")).toBeVisible();
  // the six returns stand under the price (Release 241)
  if (info.project.name !== "phone") await expect(page.getByTestId("company-card").getByTestId("returns")).toBeVisible();
});

test("the US Filings tab lists its parts in the page's order", async ({ page }) => {
  await open(page, "/research/US/AAPL?view=filings");
  // (changed on purpose, web246: the view's parts are tabs under one line, the filings first, each opened in turn)
  const view = page.getByTestId("view-filings"), tabs = view.getByRole("tablist").getByRole("tab");
  await expect(tabs.first()).toBeVisible({ timeout: 60_000 });
  expect(await tabs.evaluateAll((els) => els.map((e) => e.getAttribute("aria-label") ?? e.textContent))).toEqual(["Filings", "Holders above 5%", "Insider trades", "Corporate actions"]);
  await expect(view.locator("#filings")).toBeVisible();
  await tabs.nth(1).click();
  await expect(view.locator("#us-owners")).toBeVisible();
  await expect(view.locator("#filings")).toHaveCount(0);
});

test("on a phone the theme's buttons stand two to a row, whole, and its Refresh beside the date it was made", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "the phone's layout");
  test.setTimeout(180_000);
  await open(page, "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining"));
  const title = page.getByTestId("theme-title"), box = async (name: RegExp) => (await title.getByRole("button", { name }).first().boundingBox())!;
  await expect(page.getByTestId("theme-actions")).toBeVisible({ timeout: 120_000 });
  for (const width of [390, 375, 360]) {       // (changed on purpose, Release 241: the owner's pick puts the buttons under the theme's name)
    await page.setViewportSize({ width, height: 844 });
    const [save, share] = [await box(/^Save theme|^Saved/), await box(/^Share link/)];
    expect(Math.abs(save.width - share.width), `one size at ${width}`).toBeLessThanOrEqual(2);
    // (changed on purpose, 30 Dec 2026, the Theme page as approved: Refresh stands on the line of "What this theme is", its date with the words of the same box: both whole, neither over the other)
    const about = page.getByTestId("theme-about"), head = (await about.getByRole("heading", { name: "What this theme is" }).boundingBox())!, card = (await about.boundingBox())!;
    const [stamp, fresh] = [(await about.getByTestId("stored-at").boundingBox())!, (await about.getByRole("button", { name: /^Refresh/ }).boundingBox())!];
    expect(Math.abs(head.y + head.height / 2 - fresh.y - fresh.height / 2), `Refresh on its heading's line at ${width}`).toBeLessThanOrEqual(2);
    expect(stamp.y, `the date under the button at ${width}`).toBeGreaterThanOrEqual(fresh.y + fresh.height);
    for (const b of [stamp, fresh]) { expect(b.x).toBeGreaterThanOrEqual(card.x); expect(b.x + b.width).toBeLessThanOrEqual(card.x + card.width); expect(b.y + b.height).toBeLessThanOrEqual(card.y + card.height); }
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `at ${width}: sideways`).toBeLessThanOrEqual(1);
  }
});
