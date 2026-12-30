import { expect, test } from "@playwright/test";
import { openRow } from "./calm-kit";
import { open, sane, sessionAs, settle, touchable } from "./pages-kit";

// Help as approved (29 Dec 2026, picture 42)
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);

test("help: quick boxes, the words and explanations open in place, every page by space with the name it had", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/help", "Take a tour", as(phone ? 351 : 354));
  await expect(page.getByTestId("help-quick").getByRole("link", { name: "Data status" })).toHaveAttribute("href", "/status");
  await expect(page.getByTestId("words").getByText("Share", { exact: true })).toBeVisible();                       // the first box of words stands open
  await openRow(page, "words-chart");
  await expect(page.getByTestId("words").getByText("Golden cross", { exact: true })).toBeVisible();
  await openRow(page, "how-1");
  await expect(page.getByTestId("help-group").getByText("Walk-forward test", { exact: true })).toBeVisible();
  await openRow(page, "where-invest");
  await expect(page.getByTestId("help-places").getByText(/^was /).first()).toBeVisible();
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
  await page.getByTestId("help-quick").getByRole("button", { name: "Report or suggest" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("help: one search finds pages, by an old name too, words and explanations, and says so when nothing matches", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/help", "Take a tour", as(phone ? 351 : 354)), found = page.getByTestId("help-found");
  await page.getByLabel("Search help").fill("drawdown");
  await expect(found.getByText("Drawdown", { exact: true })).toBeVisible();
  await expect(found.getByText("Worst fall (maximum drawdown)", { exact: true })).toBeVisible();
  await page.getByLabel("Search help").fill("plans");
  await expect(found.getByRole("link", { name: "Plans", exact: true })).toHaveAttribute("href", "/plans");
  await page.getByLabel("Search help").fill("zzqx");
  await expect(found).toContainText("Nothing in Help matches that");
  await settle(page);
  await sane(page, errors);
  await page.getByLabel("Search help").fill("");
  await expect(page.getByTestId("help-words")).toBeVisible();
});

test("help: a tour stopped part way is picked up at its step from its box", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/help", "Take a tour", as(phone ? 357 : 360)), tours = page.getByTestId("help-tours");
  await tours.getByRole("button", { name: "Start: Trade" }).click();
  const note = page.getByRole("dialog", { name: "Tour: Trade" });
  await note.getByRole("button", { name: "Next", exact: true }).click({ timeout: 30_000 });
  await expect(note).toContainText("2 of");
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/\/help$/);                                                                        // it ends where it began
  await expect(tours).toContainText("stopped at 2");
  await tours.getByRole("button", { name: "Resume at step 2: Trade" }).click();
  await expect(note).toContainText("2 of", { timeout: 30_000 });
  await page.keyboard.press("Escape");
  await expect(note).toHaveCount(0);
  expect(errors).toEqual([]);
});
