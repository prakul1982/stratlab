import { expect, test, type Page } from "@playwright/test";
import { openRow, typeCustom } from "./calm-kit";
import { API, open, sane, sessionAs, touchable } from "./pages-kit";

// Release 246, Money home: what is held against the money put in, the year's tax and what it comes from, the dates ahead on one line and the rest as four figures;
// what the page had as tables is under them. The owner account has holdings and sales; each project has its own empty account.
const ADMIN = { Authorization: "Bearer admin-token" };
const rupees = (v: number) => `₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(v)}`;
const row = (page: Page, id: string) => openRow(page, id);

test("what is owned, the tax and the dates are drawn from the pages' own figures, and nothing the page had is lost", async ({ page, request }, info) => {
  const get = async (p: string) => (await request.get(`${API}${p}`, { headers: ADMIN })).json();
  const [held, tax] = [await get("/holdings"), await get("/tax")];
  const errors = await open(page, "/money", "Your money");
  const pic = page.getByTestId("money-picture"), line = page.getByTestId("money-days").getByRole("img");
  await expect(page.getByTestId("money-value")).toHaveText(rupees(held.totals.value), { timeout: 30_000 });
  await expect(line).toHaveAttribute("aria-label", /Worth: ₹.*Money put in: ₹/, { timeout: 30_000 });
  await pic.getByLabel("Show", { exact: true }).selectOption("pct");
  await expect(line).toHaveAttribute("aria-label", /Gain: [+−]?[\d.]+%/);
  await typeCustom(page, "money-period", "2 Mar 2026", "30 Sep 2026");
  await expect(line).toHaveAttribute("aria-label", /2 Mar 2026 to 30 Sep/);
  // the tax: the report's own total for the year it opens on, never one worked out here
  const year = tax.years.find((y: { count: number }) => y.count > 0);
  await expect(page.getByTestId("money-tax-total")).toHaveText(rupees(year.total.available ? year.total.total : year.tax_with_cess));
  await expect(page.getByRole("heading", { name: `Tax, ${year.label}` })).toBeVisible();
  // (changed on purpose, 29 Dec 2026, the approved Money home: the bar is what was made and where it goes, and the four figures and more are lines of figures)
  await expect(page.getByTestId("money-tax-bars")).toContainText("Of that, tax-free");
  await expect(page.getByTestId("money-tax-bars")).toContainText(rupees(year.ltcg.net));
  if (year.other_regime?.total != null) { await page.getByTestId("money-regime").selectOption(year.other_regime.regime); await expect(page.getByTestId("money-tax-total")).toHaveText(rupees(year.other_regime.total)); await expect(pic).toContainText(`under the ${year.other_regime.regime} regime`); }
  // the dates: six months to begin with, any number of days typed
  const coming = page.getByTestId("money-coming");
  await expect(page.getByTestId("money-line").getByRole("img")).toHaveAttribute("aria-label", /21 Nov, ITR due date/);
  await expect(coming.getByRole("listitem")).toHaveCount(4);
  await typeCustom(page, "money-ahead", "30");
  await expect(coming.getByRole("listitem")).toHaveCount(1);
  await expect(page).toHaveURL(/ahead=c(%3A|:)30/);
  // four figures, each a link to its page
  const more = page.getByTestId("money-more").getByRole("link");
  await expect(more).toHaveCount(4);
  // (changed on purpose, 30 Dec 2026: the figure stands in the tile, whose name is the link)
  await expect(page.getByTestId("money-more").locator(".kb-tile").nth(3)).toContainText(`${year.count} lots`);
  await expect(more.nth(3)).toHaveAttribute("href", `/tax-report?fy=${year.fy}`);
  // the tables the page had, and their files
  const h = await row(page, "holdings");
  await expect(h.getByTestId("holdings-summary")).toContainText(/Value, \d+ stocks/);
  const [file] = await Promise.all([page.waitForEvent("download"), h.getByRole("button", { name: /CSV/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/money-holdings/);
  await expect((await row(page, "tax")).getByTestId("tax-summary")).toContainText("An estimate to check with your CA.");
  await expect((await row(page, "dates")).getByText("ITR due date for FY 2025-26 (audit cases)").first()).toBeVisible();
  await expect(await row(page, "made")).toContainText(/as the tax report works it out|assumes only the sales in the tradebooks/);
  if (info.project.name === "phone") await touchable(page);
  await sane(page, errors);
});

test("cards are hidden and moved, kept on the device, and put back", async ({ page }, info) => {
  const errors = await open(page, "/money", "Your money");
  const heads = page.getByTestId("money-picture").getByRole("heading", { level: 2 }), box = page.getByRole("group", { name: "Arrange the cards" });
  await expect(heads).toHaveCount(3);
  await page.getByTestId("money-arrange").click();
  await box.getByRole("button", { name: "Move Coming up up" }).click(); await box.getByRole("button", { name: "Move Coming up up" }).click();
  await expect(heads.first()).toHaveText("Coming up");
  await expect(box.getByRole("button", { name: "Move Coming up up" })).toBeDisabled();
  await box.getByLabel("Tax", { exact: true }).uncheck();
  await expect(heads).toHaveText(["Coming up", "My Holdings"]);
  await page.reload();
  await expect(heads).toHaveText(["Coming up", "My Holdings"], { timeout: 30_000 });
  await page.getByTestId("money-arrange").click();
  for (const name of ["My Holdings", "Coming up", "The rest of your money"]) await box.getByLabel(name, { exact: true }).uncheck();
  await expect(page.getByText("Every card is hidden")).toBeVisible();
  await page.keyboard.press("Escape");          // on a phone the open box stands over the card
  await page.getByRole("button", { name: "Show them again" }).click();
  await expect(heads).toHaveCount(3);
  if (info.project.name === "phone") await touchable(page);
  await sane(page, errors);
});

test("an empty account: each part says what to add, no figure is made up, and Add what you own leads there", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 86 : 80, auth = { Authorization: `Bearer load-${n}` };
  await request.put(`${API}/me/prefs`, { headers: auth, data: { focus: "both", level: "some", space: "all" } });
  const errors = await open(page, "/money", "Your money", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  const pic = page.getByTestId("money-picture");
  await expect(pic.getByText("No holdings yet. Bring the holdings file your broker gives you, or add stocks by hand.")).toBeVisible({ timeout: 30_000 });
  await expect(pic.getByRole("link", { name: "Add your tradebooks" })).toBeVisible();
  await expect(page.getByTestId("money-more")).toContainText("Add your accounts");
  await expect(page.getByTestId("money-more")).toContainText("Nothing sold yet");
  await expect(pic.getByLabel("Period", { exact: true })).toBeDisabled();
  await expect(pic).not.toContainText("₹");
  // no box about nothing: with no holdings and no sales only the dates stand under the picture
  await expect(page.getByTestId("behind").getByRole("heading", { level: 2 })).toHaveText(["Dates ahead"]);
  await sane(page, errors);
  await page.getByTestId("money-add").click();
  await expect(page.getByRole("group", { name: "Add what you own" }).getByRole("link")).toHaveCount(6);
  await page.getByRole("link", { name: /^A stock by hand/ }).click();
  await expect(page).toHaveURL(/\/holdings/);
  await expect(page.getByRole("heading", { name: "Add a stock by hand" }).first()).toBeVisible({ timeout: 30_000 });
});
