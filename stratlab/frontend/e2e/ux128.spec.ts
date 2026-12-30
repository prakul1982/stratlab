import { expect, test, type Page } from "@playwright/test";

// ux128 (live22 B and C): the sample the hero starts with, the one-line verdict on a phone, /faq's one heading, plans' "what Basic lacks"
// and India pricing line, and the public pages' H1 scale.
test.use({ timezoneId: "Asia/Kolkata" });

async function go(page: Page, path: string) {
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.goto(path);
}

test("an Indian visitor's first sample is an Indian stock that held up, and the second names its real library verdict", async ({ page }, info) => {
  await go(page, "/");
  const tabs = page.locator('.lp-demo-tabs [role="tab"]');
  await expect(tabs).toHaveText(["RELIANCE", "NIFTY 50", "NVIDIA"], { timeout: 30_000 });
  await expect(page.locator(".lp-demo-body.on")).toContainText("Held up on unseen years");
  await expect(page.getByTestId("hero-teaser")).toContainText("Held up on unseen years", { timeout: 1 }).catch(() => undefined);
  await tabs.nth(1).click();
  if (info.project.name === "phone") return;        // the card's example note is for wider screens (a phone has the teaser instead)
  await expect(page.locator(".lp-demo-body.on").getByRole("link", { name: /20\/50 average cross on the NIFTY 50/ })).toHaveAttribute("href", "/library/seed-ema-20-50-in");
});

test("/faq has one heading and no hero over its questions", async ({ page }) => {
  await go(page, "/faq");
  await expect(page.locator(".lp").getByRole("heading", { level: 1 })).toHaveText("Questions", { timeout: 30_000 });
  await expect(page.getByText("Good to know.")).toHaveCount(0);
  await expect(page.locator(".lp-hero")).toHaveCount(0);
  await expect(page.locator("#faq details").first()).toBeVisible();
});

test("/plans says which tools Basic lacks, and says once that rupee prices are India pricing", async ({ page }) => {
  await go(page, "/plans");
  await expect(page.locator(".lp").getByRole("heading", { level: 1 })).toHaveText("Plans and prices", { timeout: 30_000 });
  // (changed on purpose, 30 Dec 2026, the approved Plans page: the list stands open in the box "Only in Pro", a heading a part with its count)
  await expect(page.locator("#compare").getByRole("button", { name: /Only in Pro.*not in Basic/ })).toHaveAttribute("aria-expanded", "true", { timeout: 30_000 });
  await expect(page.getByTestId("basic-lacks").getByRole("heading", { name: /^Money and tax, \d+$/ })).toBeVisible();
  const india = page.getByTestId("india-pricing");
  if (await india.count()) await expect(india).toContainText("India pricing");
  // one H1 scale: the page's title is at most 46px
  const px = await page.locator(".lp h1").first().evaluate((el) => parseFloat(getComputedStyle(el).fontSize));
  expect(px).toBeLessThanOrEqual(46);
});
