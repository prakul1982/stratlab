import { expect, test } from "@playwright/test";
import { open, sane, sessionAs } from "./pages-kit";

const WHO = sessionAs("load-2", "u-load-2", "load2@example.com");
// The Calendar's two pages as approved (30 Dec 2026, pictures 48 and 49): eight boxes whose counts are what they open, a day read under the two weeks, and the reader's own dates
// with their switches.
test("each box's count is what its page lists, and the money dates' page counts its own", async ({ page }, info) => {
  test.setTimeout(150_000);
  const phone = info.project.name === "phone";
  const errors = await open(page, "/calendar?show=all", "press a day to read it below", WHO);
  const total = async () => Number((await page.getByTestId("cal-count").innerText()).match(/^[\d,]+/)![0].replace(/,/g, ""));
  if (phone) {
    // on a phone the choice is a drop-down, and a week is a line of small days
    await expect(page.getByRole("combobox", { name: "Which dates" })).toBeVisible();
    const [a, b] = await page.locator(".cal-grid .cal-day").evaluateAll((els) => els.slice(0, 2).map((e) => e.getBoundingClientRect().top));
    expect(a).toBe(b);
  } else {
    const box = (name: string) => page.getByRole("group", { name: "Which dates" }).getByRole("button", { name, exact: true });
    const count = async (name: string) => Number((await box(name).locator(":scope > span").last().innerText()).replace(/,/g, ""));
    expect(await count("Every date")).toBe(await total());
    const parts = await Promise.all(["Market events, expiries", "Results", "Dividends and splits", "IPOs", "Company calls", "My money dates"].map(count));
    expect(parts.reduce((x, y) => x + y, 0)).toBe(await total());
    for (const name of ["IPOs", "Dividends and splits"]) {
      const said = await count(name);
      await box(name).click();
      await expect(box(name)).toHaveAttribute("aria-pressed", "true");
      await expect(page.getByTestId("cal-count")).toContainText(/^\d/, { timeout: 30_000 });
      expect(await total(), name).toBe(said);
      await expect.poll(() => box("Every date").locator(":scope > span").count(), { timeout: 30_000 }).toBe(2);       // the other boxes keep their counts
    }
  }
  await sane(page, errors);
});

test("a day pressed is read whole under the boxes, its kinds named, and the keyboard reaches it", async ({ page }) => {
  const errors = await open(page, "/calendar?show=all", "press a day to read it below", WHO);
  const days = page.locator(".cal-day:not([data-none])"), last = days.last(), day = await last.getAttribute("data-day");
  await last.focus();
  await page.keyboard.press("Enter");
  await expect(last).toHaveAttribute("aria-pressed", "true");
  await expect(page).toHaveURL(new RegExp(`day=${day}`));
  await expect(page.getByTestId("cal-day")).toHaveAttribute("aria-label", new RegExp(`${Number(day!.slice(8))} `));
  await expect(page.getByTestId("cal-day")).toBeInViewport();
  // the file of the day, and of every date once all are shown
  await expect(page.getByTestId("cal-under").getByRole("button", { name: /^Download CSV: Dates of / })).toBeVisible();
  await page.getByRole("radiogroup", { name: "Dates shown" }).getByRole("radio", { name: /^All / }).click();
  await expect(page.getByTestId("cal-under").getByRole("button", { name: "Download CSV: Every date, the next two weeks" })).toBeVisible();
  await sane(page, errors);
});

test("my money dates: a kind switched off leaves the list, and reminders switched on are saved as they are pressed", async ({ page }, info) => {
  const n = info.project.name === "phone" ? 2 : 5;                    // Pro: reminders are on a paid plan (accounts of this lane's own: money.spec.ts uses 158 and 161)
  const errors = await open(page, "/money/calendar", "The next 90 days", sessionAs(`own-${n}`, `u-own-${n}`, `own${n}@example.com`));
  const show = page.getByRole("group", { name: "Show" }), list = page.getByRole("group", { name: "Money dates" });
  await expect(list.getByText(/Advance tax, .* instalment/).first()).toBeVisible();
  await expect(list).not.toContainText("by today");                      // "paid by 15 March"
  await show.getByRole("switch", { name: "Tax" }).click();
  await expect(show.getByRole("switch", { name: "Tax" })).toHaveAttribute("aria-checked", "false");
  await expect(list.getByText(/Advance tax, .* instalment/)).toHaveCount(0);
  await show.getByRole("switch", { name: "Tax" }).click();
  await expect(list.getByText(/Advance tax, .* instalment/).first()).toBeVisible();
  const remind = page.getByRole("switch", { name: "Remind me before my dates" }), was = await remind.getAttribute("aria-checked");
  const saved = page.waitForRequest((r) => r.method() === "PUT" && r.url().endsWith("/money/calendar/reminders"));
  await remind.click();
  expect((await saved).postDataJSON().on).toBe(was !== "true");
  await expect(page.getByRole("button", { name: "Delete my money calendar" })).toBeVisible();
  await sane(page, errors);
});
