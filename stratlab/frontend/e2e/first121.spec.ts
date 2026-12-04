import { expect, test, type Page } from "@playwright/test";

// Release 107 (first121): the first visit converts. A paid ad ("Free, no sign-up") landed on /new and a signed-out visitor saw "Sign in to see the
// idea builder", the try-out far down. Now the no-sign-in try-out is the first thing on /new, in the first screen on a desktop and a phone.
const SHOTS = process.env.SHOTS_DIR; // when set, the first screen of signed-out /new is saved there (the lane's report)

async function firstScreen(page: Page) {
  const tool = page.getByTestId("gate-try").getByTestId("guest-try");
  await expect(tool).toBeVisible({ timeout: 30_000 });
  return tool;
}

test("signed-out /new: rules in plain words, a stock, Run and the heading are all in the first screen; the sign-up is the next step", async ({ page }, info) => {
  await page.goto("/new");
  const tool = await firstScreen(page);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Test a trading rule on a real stock");
  await expect(page.locator("main")).not.toContainText("Sign in to see the idea builder");
  const rules = tool.getByRole("radio");
  expect(await rules.count()).toBeGreaterThanOrEqual(3);
  expect(await rules.count()).toBeLessThanOrEqual(4);
  await expect(rules.first()).toBeInViewport();
  await expect(tool.getByLabel("Stock")).toHaveValue("IN:RELIANCE");          // an NSE stock by default
  await expect(tool.getByLabel("Stock")).toBeInViewport();
  const run = tool.getByRole("button", { name: "Run", exact: true });
  await expect(run, "Run is in the first screen").toBeInViewport({ ratio: 1 });
  // the sign-up prompt comes after the try-out, not before it
  const next = page.getByTestId("gate-next");
  expect((await tool.boundingBox())!.y).toBeLessThan((await next.boundingBox())!.y);
  await expect(next).toContainText("Next: save it, try your own rule, get alerts");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/new-signed-out-${info.project.name}.png` });
});

test("Run gives the return after costs against buy and hold, and the skill-or-luck verdict, in seconds; nothing says advice", async ({ page }, info) => {
  await page.goto("/new");
  const tool = await firstScreen(page);
  const t0 = Date.now();
  await tool.getByRole("button", { name: "Run", exact: true }).click();
  const res = page.getByTestId("guest-result");
  await expect(res).toBeVisible({ timeout: 60_000 });
  expect(Date.now() - t0, "a result in seconds").toBeLessThan(30_000);
  await expect(res).toContainText("Return after costs");
  await expect(res).toContainText("Buy and hold, same years");
  await expect(res.locator(".gt-stats .k-delta")).toHaveCount(2);
  await expect(res.getByTestId("guest-verdict")).toContainText("Skill or luck?");
  await expect(res.locator(".gt-headline")).not.toBeEmpty();
  await expect(res.getByTestId("guest-next")).toContainText("free account");
  expect(await page.locator("main").innerText()).not.toMatch(/beat the market|returns you will get|\byou should\b|\bbuy now\b/i);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/new-signed-out-result-${info.project.name}.png`, fullPage: true });
});

test("an ad address on /new (utm_source, fbclid, ?from=ad) is at the try-out block, and its Run still works", async ({ page }) => {
  for (const q of ["?utm_source=google&utm_campaign=x", "?fbclid=IwAR0", "?from=ad"]) {
    await page.goto(`/new${q}`);
    const tool = await firstScreen(page);
    await expect(tool.getByRole("button", { name: "Run", exact: true })).toBeInViewport({ ratio: 1 });
    expect(await page.evaluate(() => window.scrollY), q).toBeLessThan(200);
  }
});

test("the landing hero's main button is the try-out; it opens it; an ad address on / goes straight to it", async ({ page }) => {
  await page.goto("/");
  const hero = page.locator(".lp-hero");
  await expect(hero.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 30_000 });
  await expect(hero).toContainText("StratLab tests a trading idea on years of real prices after every charge");
  const btn = hero.getByTestId("hero-try");
  await expect(btn).toHaveText("Try it free, no sign-up");
  await expect(btn).toBeInViewport();
  await btn.click();
  await expect(page.getByTestId("guest-try")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("#try")).toBeInViewport();
  // an ad's address opens it with no click
  await page.goto("/?utm_source=google&utm_medium=cpc");
  await expect(page.getByTestId("guest-try")).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("#try")).toBeInViewport();
});

test("the ad landing's first way in is the try-out, and it keeps the ad's parameters", async ({ page }) => {
  await page.goto("/?fbclid=IwAR0test");
  const go = page.getByTestId("ad-try");
  await expect(go).toBeInViewport({ timeout: 30_000 });
  await go.click();
  await expect(page).toHaveURL(/\/new\?fbclid=IwAR0test#try/);
  await firstScreen(page);
});

// fix125 (rel108 note): the closed stock list read "RELIANCE · Re…" on a phone. The list now takes the whole row (Run under it on a phone) and its
// chosen text, measured in the list's own font, fits inside it, for every stock in the list.
test("the closed stock list shows the whole symbol and name, on a phone and a desktop", async ({ page }) => {
  await page.goto("/new");
  const tool = await firstScreen(page);
  const stock = tool.getByLabel("Stock");
  const misfits = await stock.evaluate((el: HTMLSelectElement) => {
    const cs = getComputedStyle(el), ctx = document.createElement("canvas").getContext("2d")!;
    ctx.font = `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
    const room = el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - 24;   // 24: the arrow
    return [...el.options].map((o) => ({ t: o.text, w: ctx.measureText(o.text).width })).filter((o) => o.w > room).map((o) => `${o.t} (${Math.round(o.w)} > ${Math.round(room)})`);
  });
  expect(misfits, "every option's words fit the closed list").toEqual([]);
  const run = await tool.getByRole("button", { name: "Run", exact: true }).boundingBox(), list = await stock.boundingBox();
  expect(run!.y + run!.height, "Run is still in the first screen").toBeLessThan(page.viewportSize()!.height);
  expect(list!.width).toBeGreaterThan(200);
});
