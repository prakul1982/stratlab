import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";
import { openAll, openRow } from "./calm-kit";

// Release 241, the options builder: every structure as a shape, the one picked drawn on the index's last kept chain, and everything the builder had below it.
test("each structure is drawn before anything is priced, and every setting is still on the page", async ({ page }, info) => {
  const live: string[] = [];
  page.on("request", (r) => { if (/\/options\/(preview|chain)/.test(r.url())) live.push(r.url()); });
  const errors = await open(page, "/options", /Options builder/);
  // (the owner, 29 Dec: the page opens on a trade whose loss is limited)
  await expect(page.getByTestId("opt-picture-title")).toContainText("Bull call spread", { timeout: 30_000 });
  const card = page.getByTestId("opt-picture"), title = page.getByTestId("opt-picture-title"), bar = page.getByTestId("filter-bar");
  await expect(page.getByTestId("opt-picture-payoff").locator("path.opt-line")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("opt-picture-source")).toContainText("recorded chain");
  const shapes = page.getByRole("radiogroup", { name: "Strategy", exact: true }).getByRole("radio");
  await expect(shapes).toHaveCount(12);
  // what they think the price will do lights the trades of limited loss that fit; the four that can lose without limit stand in a group that says so, and are never lit
  const lit = page.locator(".opt-shape[data-fits] b"), open4 = page.getByRole("group", { name: "Your loss has no limit" });
  await expect(lit).toHaveText(["Bull call spread", "Buy a call"]);
  await page.getByTestId("opt-view-fall").getByRole("button").click();
  await expect(lit).toHaveText(["Bear put spread", "Buy a put"]);
  await expect(page.getByTestId("opt-view-fall")).toContainText("Picked");
  await page.getByTestId("opt-view-stay").getByRole("button").click();
  await expect(lit).toHaveText(["Iron condor", "Iron fly"]);
  await expect(open4.getByRole("radio")).toHaveCount(4);
  await expect(open4.locator("[data-fits]")).toHaveCount(0);
  for (const [name, words] of [["Iron condor", /The most it can lose is/], ["Bull call spread", /You pay/], ["Long straddle", /below .* or above/], ["Short straddle", /with no limit/]] as const) {
    await shapes.filter({ hasText: name }).first().click();
    await expect(shapes.filter({ hasText: name }).first()).toBeChecked();
    await expect(title).toContainText(name);
    await expect(card).toContainText(words);
  }
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the figures are the shared tiles, the most it can lose beside the most it can make)
  const tile = (name: string) => card.getByTestId("opt-figures").getByRole("listitem").filter({ hasText: name });
  await expect(tile("Most you can lose")).toContainText("No limit");
  await shapes.filter({ hasText: "Bull call spread" }).click();
  await expect(tile("Most you can lose")).toContainText(/₹[\d,]+if NIFTY ends at [\d,]+ or lower/);
  await expect(tile("Most you can make")).toContainText(/₹[\d,]+if NIFTY ends at [\d,]+ or higher/);
  await expect(page.getByTestId("opt-sebi")).toContainText("87.7% of individual F&O traders lost money in 2025-26");
  expect(live, "drawing the picture asks nothing of the live quotes").toEqual([]);
  // the picture's own choices, kept in the address
  await bar.getByLabel("Levels", { exact: true }).selectOption("10");
  await expect(page).toHaveURL(/reach=10/);
  // any number of per cent, typed: the picture runs exactly that far
  await bar.getByLabel("Levels", { exact: true }).selectOption("custom");
  await bar.getByRole("textbox", { name: /^Levels/ }).fill("7");
  await bar.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/reach=c(%3A|:)7/);
  await expect(bar.getByTestId("filter-chips")).toContainText("7% either side");
  await bar.getByLabel("Line", { exact: true }).selectOption("today");
  await expect(card.locator("path.opt-today")).toBeAttached();
  // how many lots: the bar and the sizing field below are one setting
  await bar.getByLabel("How many", { exact: true }).selectOption("3");
  await expect(card).toContainText("3 lots");
  // everything below: the legs, times, stop, target, sizing, the price button and the start
  await openAll(page);
  await expect(page.getByRole("table", { name: "Legs" })).toBeVisible();
  for (const t of [/^Enter at/, /^Exit at/, /^Exit sooner at a loss of/, /^Or at a gain of/, /Enter only while India VIX/]) await expect(page.locator("#opt-when").getByText(t).first()).toBeVisible();
  await expect(page.getByRole("button", { name: /Price it now/ })).toBeVisible();
  await expect(page.getByLabel("Units", { exact: true }).or(page.locator("#opt-when input[type=number]")).first()).toBeAttached();
  for (const t of ["Entries a day", "Wait after a trade", "Daily loss cap", "Paper capital", "Brokerage per order", "Extra slippage"]) await expect(page.locator("#opt-more").getByLabel(t)).toBeVisible();
  // one button starts the paper trading and one prices it, no second pair anywhere
  await expect(page.locator("main").getByRole("button", { name: /Start paper trading|on paper/ })).toHaveCount(1);
  await expect(card.getByRole("button", { name: /Start paper trading/ })).toBeVisible();
  // the name, the file and starting over, in one box at the top
  await page.getByRole("button", { name: /^Name.*(file|import)$/ }).click();
  await expect(page.getByLabel("Name", { exact: true })).toBeVisible();
  for (const b of ["Export", "Start over"]) await expect(page.getByRole("button", { name: b, exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Import a structure" })).toHaveAttribute("href", "/import");
  await page.keyboard.press("Escape");
  await bar.getByRole("button", { name: "Clear", exact: true }).click();
  await expect(bar.getByLabel("How many", { exact: true })).toHaveValue("1");
  // an expiry by its own date, under the ones that move on by themselves
  await expect(bar.getByLabel("Ends", { exact: true }).locator("optgroup option").first()).toBeAttached();
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: legs of your own open the box they are changed in)
  await page.getByRole("button", { name: "Back to boxes" }).click();
  await openRow(page, "opt-when");
  await expect(page.locator("#opt-legs")).toHaveCount(0);
  await shapes.filter({ hasText: "Custom legs" }).click();
  await expect(page.locator("#opt-legs")).toHaveAttribute("data-open", "");
  await expect(page.getByRole("table", { name: "Legs" })).toBeVisible();
  await sane(page, errors);
  void info;
});
