import { expect, test, type Page } from "@playwright/test";

// Release 241 (the owner's picks, 26 Dec 2026): the first card of a company's page and of a theme's page. The picture is drawn from the page's own figures, the reader's
// choices of what it shows are kept in the address and on the device, and nothing the pages had is lost.
const PRO = { access_token: "pro-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
  user: { id: "u-pro", aud: "authenticated", email: "pro@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, PRO);
  await page.goto(path);
  return errors;
}
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);

test("a company's first card: its price, returns, year, figures and files, and a day's price under the pointer", async ({ page }, info) => {
  const errors = await open(page, "/research/IN/RELIANCE");
  const card = page.getByTestId("company-card");
  await expect(card.getByTestId("company-price")).toBeVisible({ timeout: 30_000 });
  await expect(card.getByTestId("returns").getByRole("button", { name: "1 year" })).toHaveAttribute("aria-pressed", "true");      // (changed on purpose, 30 Dec 2026, the owner's approved company page: a row is pressed to draw its period)
  const year = card.getByTestId("year-line").locator("svg");
  await expect(year).toBeVisible({ timeout: 30_000 });
  await expect(card.getByTestId("day-facts")).toContainText("52 weeks, low to high");
  await expect(page.getByText("Market value").first()).toBeVisible();
  if (info.project.name !== "phone") {
    await year.scrollIntoViewIfNeeded();
    const b = (await year.boundingBox())!;
    await page.mouse.move(b.x + b.width * 0.4, b.y + b.height / 2);
    await expect(card.locator(".viz-tip")).toBeVisible();
  }
  // every button the header had
  // (changed on purpose, 30 Dec 2026, the owner's approved company page: on a phone one row of three, the rest inside More; the full analysis is one of the four boxes of the page's views)
  for (const name of [/Watch/, /alert/i, /More/]) await expect(page.locator(".inv-actions").getByRole("button", { name }).first()).toBeVisible();
  if (info.project.name === "phone") await page.getByTestId("company-more").click();
  for (const name of [/Test a strategy/, /Follow/]) await expect(page.locator(".inv-actions").getByRole("button", { name }).first()).toBeVisible();
  await expect(page.locator(".inv-actions").getByRole("link", { name: "Compare", exact: true })).toBeVisible();
  if (info.project.name === "phone") { await expect(page.locator(".inv-actions").getByRole("button", { name: "Test a SIP" })).toBeVisible(); await page.keyboard.press("Escape"); }
  await expect(page.getByRole("radiogroup", { name: "Show" }).getByRole("radio", { name: "Full analysis" })).toBeVisible();
  expect(await sideways(page)).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});

test("a theme's first card: every company a circle, placed, sized and coloured as the reader chooses, and the choice is kept", async ({ page }, info) => {
  test.setTimeout(150_000);
  const errors = await open(page, "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining"));
  const card = page.getByTestId("theme-card");
  await expect(card.getByTestId("swarm")).toBeVisible({ timeout: 120_000 });
  const circles = card.locator(".viz-bub");
  expect(await circles.count()).toBeGreaterThan(2);
  // (changed on purpose, 30 Dec 2026, the Theme page as approved: what it is made of and its files are boxes of their own under the card)
  await expect(page.getByTestId("theme-made-of").getByLabel("Share of its market value")).toBeVisible();
  await expect(page.getByRole("group", { name: "Download this theme" })).toBeVisible();
  for (const label of ["Place by", "Size by", "Colour by", "Part"]) await expect(card.getByRole("combobox", { name: label })).toBeVisible();
  // placed by a business figure: the title and the line say so, and it is in the address
  await card.getByRole("combobox", { name: "Place by" }).selectOption({ label: "EBITDA margin" });
  await expect(card.getByRole("heading", { name: "Every company, by EBITDA margin" })).toBeVisible();
  await expect(card.getByTestId("swarm")).toContainText(/Middle/);
  await expect(page).toHaveURL(/place=margin/);
  await page.reload();
  await expect(card.getByRole("combobox", { name: "Place by" })).toHaveValue("margin", { timeout: 120_000 });
  // one part alone has fewer circles; Reset puts everything back
  const all = await circles.count(), part = card.getByRole("combobox", { name: "Part" });
  await part.selectOption({ index: 1 });
  await expect.poll(() => circles.count()).toBeLessThan(all);
  await card.getByRole("button", { name: "Reset" }).click();
  await expect(card.getByRole("combobox", { name: "Place by" })).toHaveValue("1Y");
  await expect(part).toHaveValue("all");
  await expect(card.getByRole("button", { name: "Reset" })).toHaveCount(0);
  // a mouse sees a circle's figures by pointing and opens it with a press; a finger sees them at the first press and opens it at the second
  const one = circles.last(), tip = card.locator(".viz-tip");
  if (info.project.name === "phone") await one.tap(); else await one.hover();
  await expect(tip).toBeVisible();
  await expect(page).toHaveURL(/research\/themes/);
  expect(await sideways(page)).toBeLessThanOrEqual(1);
  if (info.project.name === "phone") await one.tap(); else await one.click();
  await expect(page).toHaveURL(/research\/IN\/[A-Z]/);
  expect(errors).toEqual([]);
});
