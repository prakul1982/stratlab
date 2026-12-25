import { expect, test } from "@playwright/test";

// Release 235: /streak-alternative, the page for people who tested strategies on Zerodha's Streak (backend/app/streak_page.py), reached from the footer.
for (const scheme of ["light", "dark"] as const) {
  test(`the Streak page fits the screen and says what StratLab does and doesn't do (${scheme})`, async ({ page }, info) => {
    await page.emulateMedia({ colorScheme: scheme });
    await page.goto("/faq");
    await page.getByRole("navigation", { name: "Explore" }).getByRole("link", { name: "Streak alternative" }).click();
    await expect(page).toHaveURL(/\/streak-alternative$/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Streak closed. Test your strategy here.");
    await expect(page.getByRole("row", { name: /Place the order/ })).toContainText("StratLab never places a real order");
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
    await expect(page.getByRole("link", { name: "Try a test, no sign-up" })).toHaveAttribute("href", /\/\?from=streak#try$/);
    const answer = page.getByText("Not with one click");
    await expect(answer).toBeHidden();
    await page.getByText("Can I bring my Streak strategies over?").click();
    await expect(answer).toBeVisible();
    if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/${info.project.name}-${scheme}.png`, fullPage: true });
  });
}

test("the page's button opens the no-sign-in try-out", async ({ page }) => {
  await page.goto("/?from=streak#try");
  await expect(page.locator("#try .gt-card").first()).toBeVisible({ timeout: 20_000 });
});
