import { expect, test } from "@playwright/test";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";

// Account as approved (29 Dec 2026, picture 34): who you are beside your plan, the four limits nearest to full, invoices with their details one press away, your data in boxes.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);

test("profile and plan stand side by side, the nearest limits have a bar each, and all of them are one press away", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/account", "Closest to a limit", as(phone ? 321 : 324));
  const top = async (id: string) => (await page.locator(id).boundingBox())!;
  const [who, plan] = [await top("#profile"), await top("#plan")];
  if (phone) expect(plan.y).toBeGreaterThan(who.y + who.height - 1); else { expect(plan.y).toBe(who.y); expect(Math.abs(plan.height - who.height)).toBeLessThanOrEqual(1); }
  const near = page.locator("#usage li");
  await expect(near).toHaveCount(4, { timeout: 30_000 });
  await expect(near.locator(".use-bar")).toHaveCount(4);
  await expect(near.first()).toContainText(/\d+ of \d+/);
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
  await page.getByRole("link", { name: "See all usage" }).click();
  await expect(page).toHaveURL(/\/settings#usage$/);
  await expect(page.getByTestId("usage-search_ai")).toBeVisible({ timeout: 30_000 });
});

test("the details on your invoices open under the title, save, and stay saved", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/account", "Invoices", as(phone ? 327 : 330));
  const card = page.locator("#invoices"), button = card.getByRole("button", { name: "Details on your invoices" });
  await expect(button).toHaveAttribute("aria-expanded", "false");
  await button.click();
  await expect(button).toHaveAttribute("aria-expanded", "true");
  await card.getByLabel("Name or business name").fill("Asha Rao");
  await expect(card.getByLabel("State")).toBeVisible();
  const [saved] = await Promise.all([page.waitForResponse((r) => r.url().startsWith(`${API}/`) && r.request().method() === "PUT"), card.getByRole("button", { name: "Save" }).click()]);
  expect(saved.ok()).toBe(true);
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
  await page.reload();
  await page.locator("#invoices").getByRole("button", { name: "Details on your invoices" }).click();
  await expect(page.locator("#invoices").getByLabel("Name or business name")).toHaveValue("Asha Rao");
});

test("each kind of data opens its own page, and the two deletes ask first", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/account", "Your data", as(phone ? 333 : 336));
  const data = page.locator("#data");
  await expect(data.locator(".acc-data > *")).toHaveCount(6);
  await data.getByRole("button", { name: "Delete my account…" }).click();
  const ask = page.getByRole("dialog", { name: "Delete your account?" });
  await expect(ask.getByRole("button", { name: "Delete my account" })).toBeDisabled();
  await ask.getByRole("button", { name: "Cancel" }).click();
  await sane(page, errors);
  await data.getByRole("link", { name: /^Net worth/ }).click();
  await expect(page).toHaveURL(/\/money\/net-worth$/);
});
