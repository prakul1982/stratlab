import { expect, test, type Page } from "@playwright/test";
import { cardOf, clearFilters, moreFilters, openRow } from "./calm-kit";

// Release 241, picture 53: one fund's page. Everything the fund house's monthly file gives is drawn and is in a table, every filter moves the picture and the tables
// together, every table the page had is under the picture, and the return line takes any two days. The files are made up (backend/tests/fake_book241.py).
const session = (n: number) => ({ access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
  user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } });
async function open(page: Page, n: number, path = "/invest/funds/parag-parikh-flexi-cap-fund") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session(n));
  await page.goto(path);
  await expect(page.getByTestId("behind")).toBeVisible({ timeout: 30_000 });
  return errors;
}
const sideways = (page: Page) => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
const PRO = 209, FREE = 207, PHONE = 3;
const pick = (page: Page, name: string) => page.getByRole("combobox", { name, exact: true });

test("the picture holds the whole fund, and one row of filters moves it and the tables", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, PRO + (phone ? PHONE : 0));
  const tiles = page.locator(".hold-tile"), title = page.locator("#fund-map h2");
  // (changed on purpose, the redesign 88, 30 Dec 2026: the count stands beside the title, and shares, bonds and cash are one table, "Everything it holds")
  const lines = page.getByTestId("fund-lines");
  await expect(title).toHaveText("What it held at the end of Nov 2026");
  await expect(page.getByTestId("figure-strip").first()).toContainText("Size");
  for (const id of ["INE040A01034", "bond:INE514E08GE8"]) await expect(page.locator(`.hold-tile[data-id="${id}"]`)).toHaveCount(1);      // a share, and a bond
  const all = await tiles.count();
  expect(all).toBeGreaterThan(20);
  await expect(page.getByTestId("made-of")).toContainText("Government securities");
  await expect(page.locator("#fund-map")).toContainText("Below nothing, so not drawn: futures and options");
  // no more than five drop-downs beside the button that opens the rest
  expect(await page.locator("#fund-map .viz-filters select").count()).toBeLessThanOrEqual(5);
  await openRow(page, "fund-holdings");
  const held = page.getByRole("table", { name: "Holdings" }), rows = held.locator("tbody tr"), n = await rows.count();
  await expect(lines).toHaveText(`${n} lines`);
  await expect(held).toContainText("HDFC Bank Limited"); await expect(held).toContainText("Bonds and debentures");
  await pick(page, "Show").selectOption({ label: "Bonds and debentures" });
  await expect(tiles).toHaveCount(2); await expect(lines).toHaveText(`2 of ${n} lines`); await expect(rows).toHaveCount(2);
  await expect(held).toContainText("8.23%");                       // the yield the file prints
  await expect(page).toHaveURL(/show=bond/);
  await clearFilters(page);
  await expect(tiles).toHaveCount(all);
  await pick(page, "In the month").selectOption({ label: "Added to" });
  const added = await tiles.count();
  expect(added).toBeGreaterThan(0); expect(added).toBeLessThan(all);
  await clearFilters(page);
  // any share of the fund, as typed, not the nearest step
  await moreFilters(page);
  await pick(page, "Share of the fund").selectOption({ label: "Custom…" });
  const box = page.locator(".viz-custom");
  await box.locator("input").nth(0).fill("5.4"); await box.locator("input").nth(1).fill("6");
  await box.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByTestId("filter-chips")).toContainText("5.4% to 6%");
  await expect(page).toHaveURL(/share=c%3A5\.4\.\.6|share=c:5\.4\.\.6/);
  for (const t of await tiles.all()) { const v = Number((await t.getAttribute("aria-label"))!.match(/([\d.]+)%$/)![1]); expect(v).toBeGreaterThanOrEqual(5.4); expect(v).toBeLessThanOrEqual(6); }
  await page.reload();                                                                                                       // kept
  await expect(page.getByTestId("filter-chips")).toContainText("5.4% to 6%", { timeout: 30_000 });
  await clearFilters(page);
  for (const [label, option] of [["Colour", "Kind of holding"], ["Colour", "Share, up or down"], ["Group by", "Kind of holding"], ["Group by", "Industry or rating"]]) {
    await pick(page, label).selectOption({ label: option });
    await expect(tiles).toHaveCount(all);
  }
  if (!phone) { await tiles.first().hover(); await expect(page.locator(".hold-tip")).toContainText("of the fund"); }
  expect(await sideways(page)).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});

test("every table the page had is shown, with the file's own facts and each monthly file", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  await open(page, PRO + (phone ? PHONE : 0));
  const has = async (id: string, ...words: (string | RegExp)[]) => { const row = await openRow(page, id); for (const w of words) await expect(row).toContainText(w); return row; };
  await has("fund-facts", "Portfolio turnover", "19.94", "Average maturity", "2.4 years", "net short");
  await has("fund-navs", "Direct Plan - Growth", "₹97.79");
  await has("fund-positions", "Maruti Suzuki India Limited", "Short");
  await has("fund-returns", "Since launch", "to it");
  await has("fund-plans", "122639", "Launched");
  await has("fund-how", "AMFI", "own totals");
  const files = await has("fund-files", "30 Nov 2026", "31 Oct 2026");
  await expect(files.getByRole("link", { name: "Open the file" }).first()).toHaveAttribute("href", /amc\.ppfas\.com.*November_30_2026\.xlsx/);
  await expect(page.getByRole("link", { name: "PPFAS's own file" })).toHaveAttribute("href", /November_30_2026\.xlsx/);
  // an earlier month, drawn from its own file
  await files.getByRole("link", { name: "See it drawn" }).nth(1).click();
  await expect(page.locator("#fund-map h2")).toContainText("Oct 2026");
  await expect(page.getByRole("link", { name: "PPFAS's own file" })).toHaveAttribute("href", /October_31_2026\.xlsx/);
  if (!phone) {
    // (changed on purpose, 30 Dec 2026: one file holds the shares and everything else)
    await openRow(page, "fund-holdings");
    const [file] = await Promise.all([page.waitForEvent("download"), cardOf(page, "fund-holdings").getByRole("button", { name: /CSV|Download/ }).click()]);
    expect(file.suggestedFilename()).toMatch(/holdings/i);
  }
  expect(await sideways(page)).toBeLessThanOrEqual(1);
});

test("the return line is drawn between the very days typed", async ({ page }, info) => {
  const errors = await open(page, PRO + (info.project.name === "phone" ? PHONE : 0));
  await expect(page.getByRole("list", { name: /Return a year/ })).toContainText("+2.1%");
  await page.locator("label.viz-pick", { hasText: "Period" }).locator("select").selectOption({ label: "Custom…" });
  const box = page.locator(".viz-custom");
  await box.locator("input").nth(0).fill("3 Mar 2024"); await box.locator("input").nth(1).fill("19 Nov 2026");
  await box.getByRole("button", { name: "Apply" }).click();
  const line = page.getByTestId("nav-line");
  await expect(line).toContainText("from 1 Mar 2024 to 19 Nov 2026", { timeout: 15_000 });                                  // 3 March 2024 was a Sunday
  await expect(line).toContainText("a year"); await expect(line.locator("svg .viz-l")).toHaveCount(1);
  await expect(line).toContainText(/Highest ₹[\d.]+ on/);
  // days it doesn't have are answered in words, and nothing is changed
  await page.locator("label.viz-pick", { hasText: "Period" }).locator("select").selectOption({ label: "Custom…" });
  await box.locator("input").nth(0).fill("1 Jan 2001"); await box.locator("input").nth(1).fill("19 Nov 2026");
  await box.getByRole("button", { name: "Apply" }).click();
  await expect(box).toContainText(/from 13 May 2013|The days held start on/);
  await box.locator("input").nth(0).press("Escape");
  await expect(line).toContainText("from 1 Mar 2024");
  expect(await sideways(page)).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});

test("on Free the whole fund is still drawn: five shares by name, the rest and each other kind as one tile", async ({ page }, info) => {
  const errors = await open(page, FREE + (info.project.name === "phone" ? PHONE : 0));
  await expect(page.locator('.hold-tile[data-id="rest-equity"]')).toHaveAttribute("aria-label", /more companies/);
  await expect(page.locator("#fund-map")).toContainText("Basic plan");
  await expect(page.locator("main").getByText("Basic plan")).toHaveCount(1);
  await expect(page.getByTestId("made-of")).toContainText("Bonds and debentures");
  expect(await sideways(page)).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});

test("a fund with no direct plan (an ETF) shows its one plan's returns, never a blank plan's", async ({ page }, info) => {
  await page.route((u) => u.pathname === "/invest/funds/parag-parikh-flexi-cap-fund", async (r) => {
    if (r.request().resourceType() === "document") return r.continue();
    const res = await r.fetch(), d = await res.json();
    await r.fulfill({ response: res, json: { ...d, one_plan: true, plans: d.plans.filter((p: { plan: string }) => p.plan === "regular"),
      returns: d.returns.map((x: object) => ({ ...x, direct: null, vs_bench_direct: null, vs_cat_direct: null })) } });
  });
  const errors = await open(page, PRO + 40 + (info.project.name === "phone" ? PHONE : 0));
  const drawn = page.locator("#fund-returns-picture");
  await expect(drawn).toBeVisible();
  await expect(drawn).not.toContainText("No figure");
  await expect(drawn.getByText("Direct plan")).toHaveCount(0);
  await expect(page.getByTestId("figure-strip").first()).toContainText("Yearly cost");
  await expect(page.getByTestId("figure-strip").first()).not.toContainText(/direct plan;|One unit, /);
  expect(errors).toEqual([]);
});
