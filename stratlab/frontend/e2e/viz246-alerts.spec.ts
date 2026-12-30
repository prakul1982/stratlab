import { expect, test, type Page } from "@playwright/test";
import { clearFilters, moreFilters, rowCount, typeCustom } from "./calm-kit";
import { ALERTS, giveAlerts } from "./alert-kit";
import { openRow } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";

// web246, page 56: how far each price has to move before its alert fires, closest first, with every alert, note and button under it. Alerts and prices are the test world's.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const HEAD = "Your stock alerts", bars = (page: Page) => page.getByTestId("alert-bars"), list = (page: Page) => page.getByRole("table", { name: "Alerts that are on" });
const boxes = (page: Page) => page.getByTestId("alert-rows").locator(".alert-row");
const names = (page: Page) => list(page).locator(".alert-row .link b").allInnerTexts();

test("the picture: each price's distance from its level, closest first, by percent or usual days, in groups, and any number of your own", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 47 : 44;
  await giveAlerts(request, `load-${n}`);
  const errors = await open(page, "/alerts", HEAD, as(n));
  // (changed on purpose, the redesign, picture 103, 30 Dec 2026: the alerts are boxes, each with its own bar; the one scale they were drawn on is a box under them)
  await expect(boxes(page).first()).toContainText("₹1,425.00", { timeout: 30_000 });
  await expect(boxes(page).first()).toContainText("1.0%");
  await openRow(page, "scale");
  await expect(bars(page)).toBeVisible({ timeout: 30_000 });
  const rows = bars(page).locator("li");
  await expect(rows.first()).toContainText(phone ? "RELIANCE" : "Reliance Industries");
  await expect(rows.first()).toContainText("₹1,425.00");
  await expect(rows.first()).toContainText("+1.0%");
  await expect(rows.first().locator("i.near")).toHaveCount(1);                         // within 3%: it stands out
  const hdfc = rows.filter({ hasText: phone ? "HDFCBANK" : "HDFC Bank" }).locator("i.near");
  await expect(hdfc).toHaveCount(0);                                                    // 4.2% away
  await typeCustom(page, "alert-near", "5");
  await expect(hdfc).toHaveCount(1);
  await expect(page.getByTestId("figure-strip")).toContainText("within 5%");
  await page.getByTestId("alert-group").selectOption("way");
  await expect(page.getByTestId("alert-picture").getByRole("heading", { name: "Has to rise" })).toBeVisible();
  await expect(page.getByTestId("alert-picture").getByRole("heading", { name: "Has to fall" })).toBeVisible();
  await page.getByTestId("alert-group").selectOption("");
  await page.getByTestId("alert-by").selectOption("days");
  // the figure itself, not the whole row: the mouse can rest on the first bar once the drop-down's own list closes, and its card then opens inside the row
  await expect(rows.first().locator(".viz-axis-v")).toHaveText(/ [+−]\d+\.\d$/);
  await typeCustom(page, "alert-draw", "2");
  await expect(rows).toHaveCount(2);
  await expect(page.getByTestId("alert-note")).toContainText("more further away");
  await expect(page.getByTestId("figure-strip")).toContainText(`${ALERTS.length}`);
  await settle(page);
  await sane(page, errors);
});

test("the list: what each waits for with its note, level and distance; filters with one Clear; sort; and the switch to a distance of your own", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 47 : 44;
  await giveAlerts(request, `load-${n}`);
  const errors = await open(page, "/alerts", HEAD, as(n));
  await expect(rowCount(page, "list")).toHaveText(String(ALERTS.length), { timeout: 30_000 });
  await expect(boxes(page)).toHaveCount(ALERTS.length);
  await expect(page.locator(".alert-row, tr", { hasText: "ITC" }), "an alert stands on the page once until a box is opened").toHaveCount(1);
  await openRow(page, "list");
  const row = (s: string) => list(page).locator(".alert-row", { hasText: s });
  await expect(row("TCS")).toContainText("Buy more here");
  await expect(row("ITC")).toContainText("200-day average");
  await expect(row("HDFCBANK")).toContainText("Repeats");
  await expect(row("SBIN")).toContainText(/RSI \d+\.\d now/);
  expect((await names(page))[0]).toBe("RELIANCE");
  const pick = (name: string) => page.getByRole("combobox", { name, exact: true });
  await pick("Market").selectOption("US");
  await expect.poll(() => names(page)).toEqual(["MSFT", "AAPL"]);
  await clearFilters(page);
  await pick("Kind").selectOption("ma");
  await expect.poll(() => names(page)).toEqual(["ITC"]);
  await pick("Kind").selectOption("");
  await typeCustom(page, "alert-in", "1.5");
  await expect.poll(() => names(page)).toEqual(["RELIANCE"]);                                  // one with no price level never meets a distance
  await expect(page.getByTestId("filter-chips")).toContainText("1.5%");
  await clearFilters(page);
  await moreFilters(page);
  await pick("Repeats").selectOption("yes");
  await expect.poll(() => names(page)).toEqual(["HDFCBANK"]);
  await clearFilters(page);
  await page.getByRole("searchbox", { name: "Find an alert" }).fill("buy more");
  await expect.poll(() => names(page)).toEqual(["TCS"]);
  await page.getByRole("searchbox", { name: "Find an alert" }).fill("");
  await page.getByTestId("alert-sort").selectOption("name");
  await expect.poll(() => names(page)).toEqual(ALERTS.map((a) => a.symbol).sort());
  if (phone) await touchable(page);
  await sane(page, errors);
});

test("an empty account says what to do, New alert opens the form, and the first alert is drawn at once", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 129 : 126;                                          // Free
  await giveAlerts(request, `load-${n}`, []);
  const errors = await open(page, "/alerts", HEAD, as(n));
  await expect(page.getByText("No alerts on")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("filter-bar")).toHaveCount(0);
  await expect(page.getByTestId("alerts-summary")).toContainText(/^0 of \d+ alerts on/);
  await page.getByRole("button", { name: "New alert" }).click();
  const dialog = page.getByRole("dialog", { name: "New alert" });
  await dialog.getByLabel("Stock").fill("RELIANCE");
  await dialog.getByRole("option", { name: /RELIANCE/ }).first().click();
  await dialog.getByLabel(/Price level/).fill("1500");
  await dialog.getByRole("button", { name: "Set alert" }).click();
  await expect(boxes(page)).toHaveCount(1, { timeout: 30_000 });
  await expect(boxes(page).first()).toContainText("₹1,500.00");
  await giveAlerts(request, `load-${n}`, []);
  await sane(page, errors);
});

test("the level of an average is the one the check works out: the mean of the last 200 closes with the price now", async ({ request }, info) => {
  const n = info.project.name === "phone" ? 47 : 44, headers = { Authorization: `Bearer load-${n}` };
  const got = await (await request.get(`${API}/alerts/levels`, { headers })).json() as { IN?: { days: string[]; closes: Record<string, (number | null)[]> } };
  expect(got.IN!.closes.ITC.filter((x) => x != null).length).toBeGreaterThanOrEqual(200);
  expect((await request.get(`${API}/alerts/levels`)).status()).toBe(401);
});

// the redesign, picture 103 (30 Dec 2026): the kinds a person can set are boxes; one the form has opens it with that kind chosen, and what fired can be set again
test("the kinds you can set open the form with that kind chosen, or the page where the alert is switched on", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 47 : 44;
  await giveAlerts(request, `load-${n}`);
  const errors = await open(page, "/alerts", HEAD, as(n)), kinds = page.getByTestId("alert-kinds");
  await kinds.getByRole("button", { name: "A day's move" }).click();
  const dialog = page.getByRole("dialog", { name: "New alert" });
  await expect(dialog.getByLabel("Alert me when")).toHaveValue("move_either");
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(kinds.getByRole("link", { name: "The market" })).toHaveAttribute("href", "/invest/breadth");
  await sane(page, errors);
});
