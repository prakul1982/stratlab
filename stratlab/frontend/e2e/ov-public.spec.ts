import { expect, test, type Page } from "@playwright/test";
import { settle, touchable } from "./pages-kit";

// The public pages as approved (29 Dec 2026, pictures 61, 111, 112, 114 and 115): what a visitor sees in the shared boxes
async function visit(page: Page, path: string, h1: string | RegExp) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" || host === "demo.supabase.co" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(h1, { timeout: 30_000 });
  return errors;
}
async function fits(page: Page, phone: boolean, errors: string[]) {
  await settle(page);
  if (phone) await touchable(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), "nothing sideways").toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
}
/** An icon, the words beside it and the mark at the end of a box's head share a middle line. */
const level = (page: Page, sel: string) => page.locator(sel).evaluateAll((all) => all.map((el) => {
  const mid = (x: Element) => { const b = x.getBoundingClientRect(); return b.top + b.height / 2; }, at = [...el.children].filter((c) => c.getBoundingClientRect().height > 0).map(mid);
  return Math.max(...at) - Math.min(...at);
}));

test("the landing: what each space holds opens one box at a time, and an address that names one opens it", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await visit(page, "/", "Is your trading idea skill or luck?");
  const inside = page.getByRole("group", { name: "Everything inside StratLab" }), boxes = inside.locator("details");
  await expect(boxes.first()).toBeVisible({ timeout: 30_000 });
  const n = await boxes.count();
  expect(n).toBeGreaterThanOrEqual(3);
  await boxes.nth(0).locator("summary").click();
  await expect(boxes.nth(0)).toHaveAttribute("open", "");
  await boxes.nth(1).locator("summary").click();
  await expect(boxes.nth(1)).toHaveAttribute("open", "");
  await expect(inside.locator("details[open]")).toHaveCount(1);
  expect(Math.max(...await level(page, '[aria-label="Everything inside StratLab"] summary'))).toBeLessThanOrEqual(1.5);
  await page.evaluate(() => { location.hash = "#money"; });
  await expect(inside.locator("details[open] summary")).toHaveAttribute("id", "money");
  await fits(page, phone, errors);
});

test("sign in and sign up: two addresses of one page, the plan that was picked is kept, and what signing in gives stands beside the card", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await visit(page, "/login?plan=basic", /Sign in/);
  const pair = page.getByRole("navigation", { name: "Sign in or sign up" });
  await expect(pair.getByRole("link", { name: "Sign in" })).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".lp-in-why")).toContainText("Your money data stays yours");
  const [card, why] = await Promise.all([page.locator(".lp-in-card").boundingBox(), page.locator(".lp-in-why").boundingBox()]);
  if (phone) expect(why!.y, "under the card on a phone").toBeGreaterThanOrEqual(card!.y + card!.height - 1);
  else expect(why!.x, "beside the card").toBeLessThan(card!.x);
  await pair.getByRole("link", { name: "Sign up" }).click();
  await expect(page).toHaveURL(/\/signup\?plan=basic$/);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Sign up/);
  await fits(page, phone, errors);
});

test("the library: every rule is a card, the order can be changed, and the same rules stand in one table", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await visit(page, "/library", /.+/);
  // the search box is one line high: the workspace's stylesheet, loaded after this page's own, once stretched it to 260px (30 Dec 2026)
  expect((await page.locator(".lib-find").boundingBox())!.height).toBeLessThanOrEqual(56);
  const cards = page.getByTestId("rule-cards").locator("> li");
  await expect(cards.nth(5)).toBeVisible({ timeout: 30_000 });
  const n = await cards.count();
  expect(n).toBeGreaterThan(5);
  await expect(cards.first().getByText("After costs")).toBeVisible();
  await expect(cards.first().getByText("Holding", { exact: true })).toBeVisible();
  await page.getByText("Every figure in one table").first().click();
  await expect(page.locator(".lib-table tbody tr")).toHaveCount(n);
  await page.getByLabel("Search the library").fill("supertrend");
  await expect(cards.first()).toContainText(/supertrend/i);
  expect(await cards.count()).toBeLessThan(n);
  await fits(page, phone, errors);
});

test("the policies: each part is a card of rows, the four pages are one press apart", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await visit(page, "/terms", /Terms/);
  const pages = page.getByRole("navigation", { name: "Policy pages" });
  await expect(pages.locator('[aria-current="page"]')).toHaveCount(1);
  await pages.getByRole("link", { name: /Privacy/ }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/Privacy/);
  await fits(page, phone, errors);
});

test("the tax page: a visitor's own dates take the sample's place, and the questions are boxes", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await visit(page, "/tax/advance-tax", /Advance tax/);
  await expect(page.getByTestId("tax-sample-ladder").getByText("Sample · made-up numbers")).toBeVisible();
  await page.getByTestId("tax-quick").fill("200000");
  await page.getByTestId("tax-first-cta").click();
  await expect(page.getByTestId("tax-result")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("tax-result").getByText("Sample · made-up numbers")).toHaveCount(0);
  await expect(page.getByTestId("tax-instalments").locator("tbody tr")).toHaveCount(4);
  if (phone) expect((await page.getByTestId("tax-other-add").boundingBox())!.height, "a finger's height").toBeGreaterThanOrEqual(32);
  await page.getByTestId("tax-q").locator("summary").first().click();
  await expect(page.getByRole("group", { name: "Advance tax on share sales, in short" }).locator("details[open]")).toHaveCount(1);
  await fits(page, false, errors);      // (the file field itself is out of sight, 1px, and its button is what is pressed)
});

test("an address that isn't there says so and offers the places people look for, each a box to press", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await visit(page, "/nothing-here", "Page not found");
  await expect(page.getByRole("link", { name: "Go to the StratLab home page" })).toBeVisible();
  for (const [name, to] of [["Plans", "/pricing"], ["Strategy library", "/library"], ["Contact us", "/contact"]]) await expect(page.locator(`main a[href="${to}"]`, { hasText: name }).first()).toBeVisible();
  await fits(page, phone, errors);
});

test("no empty strip on a phone or a computer: a page ends one card's distance above the box of links, and the plans' words take their own height", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  for (const path of ["/library", "/plans", "/terms", "/about", "/tax/advance-tax", "/stocks/in/RELIANCE", "/stocks", "/blog", "/ipo/in"]) {
    await visit(page, path, /./);
    await settle(page);
    // from the last thing drawn above the links' box to the box
    const gap = await page.evaluate(() => {
      const top = document.querySelector("footer .foot-box, footer .fbox")!.getBoundingClientRect().top;
      const inScroll = (e: Element) => { for (let p = e.parentElement; p && p.tagName !== "MAIN"; p = p.parentElement) if (getComputedStyle(p).overflowY !== "visible") return true; return false; };
      const seen = Array.from(document.querySelectorAll("main *")).filter((e) => !inScroll(e) && !e.closest("details:not([open]) > :not(summary)") && getComputedStyle(e).position !== "absolute" && getComputedStyle(e).position !== "fixed").map((e) => e.getBoundingClientRect()).filter((r) => r.height > 1 && r.width > 1 && r.bottom <= top + 1);
      return Math.round(top - Math.max(...seen.map((r) => r.bottom)));
    });
    expect(gap, path).toBeGreaterThanOrEqual(12);
    expect(gap, path).toBeLessThanOrEqual(48);
    await page.unrouteAll({ behavior: "ignoreErrors" });
  }
  if (!phone) return;
  await visit(page, "/plans", /./);
  await settle(page);
  for (const n of await page.locator(".lp-plan-note").all()) expect((await n.boundingBox())!.height, "one line of words").toBeLessThan(30);
});

test("on paper nothing can be pressed: what a shut box holds is printed, on a page the server draws and on one the app draws", async ({ page }) => {
  for (const path of ["/stocks/in/RELIANCE", "/library", "/tax/advance-tax"]) {
    await visit(page, path, /./);
    await settle(page);
    const shut = page.locator("main details.kbx:not([open])");
    expect(await shut.count(), `${path}: there is a shut box`).toBeGreaterThan(0);
    await page.emulateMedia({ media: "print" });
    // everything under the box's own head has a height on the paper
    const heights = await shut.evaluateAll((all) => all.map((d) => { const kids = [...d.children].filter((c) => c.tagName !== "SUMMARY"); return Math.round(Math.max(0, ...kids.map((c) => c.getBoundingClientRect().height))); }));
    expect(Math.min(...heights), `${path}: ${heights.join(", ")}`).toBeGreaterThan(8);
    await page.emulateMedia({ media: "screen" });
    await page.unrouteAll({ behavior: "ignoreErrors" });
  }
});
