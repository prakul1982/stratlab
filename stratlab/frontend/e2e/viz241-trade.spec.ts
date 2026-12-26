import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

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
  const dots = page.getByTestId("rule-dots"), hero = page.getByTestId("trade-hero");
  await expect(dots.locator("circle").first()).toBeVisible({ timeout: 30_000 });
  const n = Number(await dots.getAttribute("data-n"));
  expect(n).toBeGreaterThanOrEqual(8);
  await expect(hero).toContainText(new RegExp(`We tested ${n} well-known rules\\. (\\d+|None) beat simply holding`));
  await dots.locator("circle").first().dispatchEvent("pointerover");
  await hero.getByLabel("Market", { exact: true }).selectOption("US");
  await expect.poll(async () => Number(await dots.getAttribute("data-n"))).toBeLessThan(n);
  await expect(page).toHaveURL(/rules=US/);
  await hero.getByLabel("Placed by", { exact: true }).selectOption("ret");
  await expect(page).toHaveURL(/place=ret/);
  // what the page had: the four market figures, the four tools, the dates ahead, the way to Positioning
  await expect(page.getByTestId("trade-market").getByRole("link")).toHaveCount(4);
  await expect(page.getByRole("navigation", { name: "Trade tools" }).getByRole("link")).toHaveCount(4);
  await expect(page.locator("#dates .behind-what")).toContainText("next:");
  await page.locator("#dates .behind-open").click();
  await expect(page.getByTestId("trade-coming").getByRole("table").locator("tbody tr").first()).toBeVisible();
  // every dot's figures as a table, and one button to test an idea
  await page.locator("#rules .behind-open").click();
  await expect(page.getByRole("table", { name: "The rules StratLab tested" }).locator("tbody tr").first()).toBeVisible();
  await expect(page.locator("#rules").getByRole("button", { name: /CSV/ })).toBeVisible();
  await expect(page.locator("main").getByRole("link", { name: "Test a new idea" })).toHaveCount(0);
  await expect(page.getByTestId("positioning-link")).toBeVisible();
  await sane(page, errors);
});
