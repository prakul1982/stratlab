import { expect, test } from "@playwright/test";
import { open, sane, sessionAs, settle, touchable } from "./pages-kit";

// Invite friends, Get the app and All features as approved (29 Dec 2026, pictures 39 to 41)
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);

test("invite: the link copies, three steps say how it works, and a count with a cap has its bar", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]).catch(() => undefined);
  const errors = await open(page, "/invite", "How it works", as(phone ? 339 : 342));
  await expect(page.getByTestId("invite-steps").locator("section")).toHaveCount(3);
  for (const id of ["use", "paid", "ran"]) await expect(page.getByTestId(`earned-${id}`).getByRole("img")).toBeVisible();
  await expect(page.getByTestId("earned-joined").getByRole("img")).toHaveCount(0);
  await page.getByRole("button", { name: "Copy", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: /nvite link/ })).toBeVisible();
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
});

test("get the app: a box a device, the link for the phone on a computer, and whether notifications are on", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/app", "Put it on your home screen", as(phone ? 345 : 348));
  await expect(page.getByTestId("install-steps").locator("section")).toHaveCount(3);
  await expect(page.getByTestId("install-iphone").getByRole("listitem")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "Copy the link" })).toHaveCount(phone ? 0 : 1);
  await expect(page.getByTestId("push-state")).toHaveText("Off");
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
});

test("all features: one space open at a time, kept in the address; the search looks across all four and says how many", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/features", "All features", as(phone ? 351 : 354));
  const spaces = page.getByRole("radiogroup", { name: "Spaces" }), box = (name: string) => spaces.getByRole("radio", { name, exact: true });
  await expect(page.getByTestId("features-mine")).toBeVisible();
  await expect(page.getByTestId("features-trade")).toHaveCount(0);
  await box("Trade").click();
  await expect(page).toHaveURL(/\?space=trade$/);
  const n = await page.getByTestId("features-trade").getByTestId("feature").count();
  await expect(box("Trade")).toContainText(`${n + 1} pages`);                                    // its home counts too: the button in its card
  await expect(page.getByTestId("features-trade").getByRole("link", { name: "Open Trade" })).toHaveAttribute("href", "/trade");
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
  await page.getByLabel("Narrow the list of features").fill("tax");
  await expect(page.getByTestId("features-money")).toBeVisible();
  await expect(box("Money")).toContainText(/\d+ found/);
  await box("Invest").click();
  await expect(page.getByLabel("Narrow the list of features")).toHaveValue("");
  await expect(page.getByTestId("features-invest")).toBeVisible();
  await expect(page.getByTestId("features-money")).toHaveCount(0);
  await sane(page, errors);
});
