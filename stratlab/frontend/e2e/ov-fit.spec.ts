import { expect, test } from "@playwright/test";
import { openRow } from "./calm-kit";
import { open, sane } from "./pages-kit";

// What a page's own row holds stands on its line (31 Dec 2026): the filters of Holdings at 1280, the heads of Results' list, the two choices over a chart of Positioning. A phone has its own shapes.
const WIDTHS = [1280, 1440, 1024, 920];

test("Holdings: every filter and its last button on one line at 1280, a filter that leaves nothing out by its name alone", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a phone has two rows of its own");
  await page.setViewportSize({ width: 1280, height: 900 });
  const errors = await open(page, "/holdings", "My Holdings"), bar = page.getByRole("group", { name: "Which holdings" }), row = bar.locator(".viz-filters").first();
  const lines = () => row.evaluate((r) => new Set([...r.children].map((c) => Math.round((c.getBoundingClientRect().top + c.getBoundingClientRect().bottom) / 2 / 6))).size);
  await expect.poll(lines).toBe(1);
  await expect(bar.getByRole("button", { name: /^More filters/ })).toBeVisible();
  const market = row.locator(".viz-pick", { hasText: "Market" });
  await expect(market.locator(".viz-pick-v")).toBeHidden();
  // what is picked is always said
  await market.locator("select").selectOption({ index: 1 });
  await expect(market.locator(".viz-pick-v")).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 900 });
  await expect(row.locator(".viz-pick", { hasText: "Sector" }).locator(".viz-pick-v")).toBeVisible();      // room for the words: they are there
  await sane(page, errors);
});

test("Holdings: on a computer whose letters are a little wider, More filters does not stay on a second line beside Picture and List", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a phone has two rows of its own");
  await page.setViewportSize({ width: 1300, height: 900 });
  const errors = await open(page, "/holdings", "My Holdings"), row = page.getByRole("group", { name: "Which holdings" }).locator(".viz-filters").first();
  const lines = () => row.evaluate((r) => new Set([...r.children].map((c) => Math.round((c.getBoundingClientRect().top + c.getBoundingClientRect().bottom) / 2 / 6))).size);
  await page.addStyleTag({ content: ".viz-bar .viz-pick, .viz-bar .viz-pick-box { letter-spacing: .02em; }" });
  await page.setViewportSize({ width: 1280, height: 900 });      // the row is looked at again
  await expect.poll(lines).toBe(1);
  await sane(page, errors);
});

test("Results: the list's heads on one line, and every company's name has room", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  for (const region of ["IN", "US"]) {
    const errors = await open(page, `/research/results?region=${region}&scope=all`, "Results this week and next"), list = page.getByTestId("results-by-date");
    for (const w of phone ? [390] : WIDTHS) {
      await page.setViewportSize({ width: w, height: 900 });
      await expect(list.locator(".rd-co").first()).toBeVisible({ timeout: 30_000 });
      const got = await list.evaluate((el) => ({ heads: [...el.querySelectorAll<HTMLElement>(".rd-head > *")].map((h) => [h.scrollWidth - h.clientWidth, h.offsetHeight]), names: Math.min(...[...el.querySelectorAll<HTMLElement>(".rd-co")].map((n) => n.offsetWidth)) }));
      for (const [over, high] of got.heads) { expect(over, `${region} ${w}`).toBeLessThanOrEqual(1); expect(high, `${region} ${w}`).toBeLessThan(26); }
      expect(got.names, `${region} ${w}`).toBeGreaterThan(110);
    }
    if (!phone) await page.setViewportSize({ width: 1280, height: 900 });
    if (!phone) await expect(list.getByRole("columnheader", { name: "Sales, latest quarter" })).toHaveCount(1);
    await sane(page, errors);
  }
});

test("Positioning: the two choices of the long share stand side by side at every width", async ({ page }, info) => {
  const errors = await open(page, "/trade/positioning", "Positioning");
  await openRow(page, "pos-history");
  const pick = page.getByRole("radiogroup", { name: "Long share of" });
  for (const w of info.project.name === "phone" ? [390, 360] : WIDTHS) {
    await page.setViewportSize({ width: w, height: 900 });
    await expect(pick).toBeVisible({ timeout: 30_000 });
    await expect.poll(() => pick.evaluate((el) => new Set([...el.children].map((b) => Math.round(b.getBoundingClientRect().top))).size), { message: `${w}` }).toBe(1);
  }
  await sane(page, errors);
});
