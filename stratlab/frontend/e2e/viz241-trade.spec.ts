import { expect, test } from "@playwright/test";
import { API, open, sane } from "./pages-kit";
import { openRow } from "./calm-kit";

// Release 241, the Trade home: an idea to write first, today's market, the rules already tested as dots, and everything the page had.
test("an idea is written on the Trade home and carried to a new notebook", async ({ page }) => {
  const errors = await open(page, "/trade", "Have an idea? See if it ever worked");
  const box = page.getByLabel("Describe your idea"), go = page.getByRole("button", { name: "Test it" });
  await expect(go).toBeDisabled();
  await page.getByRole("group", { name: "Ideas to start from" }).getByRole("button", { name: "RELIANCE falls too fast" }).click();
  await expect(box).toHaveValue(/RSI drops below 30/);
  await go.click();
  await expect(page).toHaveURL(/\/new$/);
  await expect(page.locator("main textarea").first()).toHaveValue(/RSI drops below 30/);
  expect(errors).toEqual([]);
});

test("the rules already tested are dots, and the tools, dates and notebooks are all still on the page", async ({ page }) => {
  const errors = await open(page, "/trade", "Have an idea? See if it ever worked");
  const dots = page.getByTestId("rule-dots"), hero = page.getByTestId("trade-rules");
  await expect(dots.locator("circle").first()).toBeVisible({ timeout: 30_000 });
  const n = Number(await dots.getAttribute("data-n"));
  expect(n).toBeGreaterThanOrEqual(8);
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the finding is the box's title, and what went wrong with the rules stands beside their dots)
  // (changed on purpose, 31 Dec 2026: the title counts every rule of the library, 43 and not 36: those that never traded have no dot and are the last count beside them)
  const never = async () => { const row = hero.getByRole("group", { name: "What went wrong" }).locator("dl > div", { hasText: "Never traded" }); return (await row.count()) ? Number(await row.locator("dd").innerText()) : 0; };
  const whole = (await (await page.request.get(`${API}/public/library`)).json());
  expect(n + await never()).toBe((whole.entries ?? whole.rows ?? whole).length);
  await expect(hero).toContainText(new RegExp(`${n + await never()} well-known rules: (\\d+|none) beat holding`));
  const adds = async () => (await hero.getByRole("group", { name: "What went wrong" }).locator("dd").allInnerTexts()).reduce((a, t) => a + Number(t), 0);
  expect(await adds(), "every rule is counted once").toBe(n + await never());
  await dots.locator("circle").first().dispatchEvent("pointerover");
  await hero.getByLabel("Market", { exact: true }).selectOption("US");
  await expect.poll(async () => Number(await dots.getAttribute("data-n"))).toBeLessThan(n);
  await expect(page).toHaveURL(/rules=US/);
  expect(await adds(), "and still, for one market").toBe(Number(await dots.getAttribute("data-n")) + await never());
  await hero.getByLabel("Placed by", { exact: true }).selectOption("ret");
  await expect(page).toHaveURL(/place=ret/);
  // what the page had: the four market figures, the four tools, the dates ahead, the way to Positioning
  await expect(page.getByTestId("trade-market").getByRole("link")).toHaveCount(4);
  await expect(page.getByRole("navigation", { name: "Trade tools" }).getByRole("link")).toHaveCount(4);
  // (the same change: the dates ahead stand open, a tile each)
  const dates = page.getByTestId("trade-coming").locator(".kb-row");
  await expect(dates.first()).toBeVisible();
  expect(await dates.count()).toBeLessThanOrEqual(5);
  // every dot's figures as a table, and one button to test an idea
  await openRow(page, "rules");
  await expect(page.getByRole("table", { name: "The rules StratLab tested" }).locator("tbody tr").first()).toBeVisible();
  await expect(page.locator("#rules").getByRole("button", { name: /CSV/ })).toBeVisible();
  await expect(page.locator("main").getByRole("link", { name: "Test a new idea" })).toHaveCount(0);
  await expect(page.getByTestId("positioning-link")).toBeVisible();
  await sane(page, errors);
});
