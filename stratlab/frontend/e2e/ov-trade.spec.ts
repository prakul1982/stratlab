import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";
import { openRow } from "./calm-kit";

// The Trade pages as the owner approved them on 29 Dec 2026 (one test a page: what is new on it, on a phone and a computer).
test("New notebook: two numbered steps, the examples as rows, the classic ideas drawn, the import and the other tools", async ({ page }) => {
  const errors = await open(page, "/new", "What trading idea do you want to test?");
  await page.getByRole("button", { name: /I've done a bit/ }).click({ timeout: 1500 }).catch(() => undefined);
  const main = page.locator("main"), where = page.getByRole("region", { name: "Where to test" }), say = page.getByRole("region", { name: "Describe your idea" });
  await expect(where.locator(".step-no")).toHaveText("1");
  await expect(say.locator(".step-no")).toHaveText("2");
  // what is picked in the first step is what the examples of the second name
  await where.getByRole("button", { name: "NIFTY BANK", exact: true }).click();
  await expect(say.locator(".idea-ex > button")).toHaveCount(5);
  await expect(say.locator(".idea-ex > button").first()).toContainText(/BANK/i);
  await where.getByRole("button", { name: "Pick another" }).click();
  await expect(say.getByRole("link", { name: "Read a company first" })).toHaveAttribute("href", "/research");
  const classic = page.locator("#classic-ideas");
  await expect(classic.locator("svg.nn-sketch")).toHaveCount(3);
  for (const level of ["Easiest", "Easy", "Moderate"]) await expect(classic.getByText(level, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Import a strategy" }).click();
  await expect(page.getByRole("region", { name: "Import a strategy" })).toBeVisible();
  const n = Number((await page.locator('[data-row="explore"]').innerText()).match(/(\d+) other tools/)![1]);
  await openRow(page, "explore");
  await expect(main.locator(".k-more-link")).toHaveCount(n);
  await sane(page, errors);
});
