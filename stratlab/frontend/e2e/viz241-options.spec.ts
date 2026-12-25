import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";

// Release 241, the options builder: every structure as a shape, the one picked drawn on the index's last kept chain, and everything the builder had below it.
test("each structure is drawn before anything is priced, and every setting is still on the page", async ({ page }, info) => {
  const live: string[] = [];
  page.on("request", (r) => { if (/\/options\/(preview|chain)/.test(r.url())) live.push(r.url()); });
  const errors = await open(page, "/options", /Options builder/);
  const card = page.getByTestId("opt-picture"), title = page.getByTestId("opt-picture-title"), bar = page.getByTestId("filter-bar");
  await expect(page.getByTestId("opt-picture-payoff").locator("path.opt-line")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("opt-picture-source")).toContainText("recorded chain");
  const shapes = page.getByRole("radiogroup", { name: "Strategy", exact: true }).getByRole("radio");
  await expect(shapes).toHaveCount(12);
  for (const [name, words] of [["Iron condor", /The most it can lose is/], ["Bull call spread", /You pay/], ["Long straddle", /below .* or above/], ["Short straddle", /with no limit/]] as const) {
    await shapes.filter({ hasText: name }).first().click();
    await expect(shapes.filter({ hasText: name }).first()).toBeChecked();
    await expect(title).toContainText(name);
    await expect(card).toContainText(words);
  }
  await expect(card.getByTestId("figure-strip")).toContainText("Most you can lose");
  expect(live, "drawing the picture asks nothing of the live quotes").toEqual([]);
  // the picture's own choices, kept in the address
  await card.getByLabel("Levels").selectOption("10");
  await expect(page).toHaveURL(/reach=10/);
  await card.getByLabel("Line").selectOption("today");
  await expect(card.locator("path.opt-today")).toBeAttached();
  // how many lots: the bar and the sizing field below are one setting
  await bar.getByLabel("How many").selectOption("3");
  await expect(card).toContainText("3 lots");
  // everything below: the legs, times, stop, target, sizing, the price button and the start
  await page.locator("details.legs-box > summary").click();
  await expect(page.getByRole("table", { name: "Legs" })).toBeVisible();
  for (const t of [/First entry|Enter at|Entry/, /Stop/, /Target/]) await expect(page.locator("main").getByText(t).first()).toBeAttached();
  await expect(page.getByRole("button", { name: /Price it now/ })).toBeVisible();
  await expect(card.getByRole("button", { name: "Trade it on paper" })).toBeVisible();
  await bar.getByRole("button", { name: "Reset" }).click();
  await expect(bar.getByLabel("How many")).toHaveValue("1");
  await sane(page, errors);
  void info;
});
