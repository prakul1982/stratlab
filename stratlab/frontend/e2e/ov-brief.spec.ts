import { expect, test, type Page } from "@playwright/test";
import { session } from "./pages-kit";

// Today's brief as approved (30 Dec 2026): the past briefs as a calendar of weeks, the same briefs as a list with its CSV, and a headline a box.
const row = (day: string, move: number | null, weekly = false, close = day) => ({ id: `market.IN.${day}${weekly ? "-weekly" : ""}`, kind: "market", region: "IN", day, weekly, subject: `Market Brief India, ${day}: NIFTY 50`, preview: "", move, close_day: close });
const ISSUES = [row("2026-10-23", 0.44), row("2026-10-22", -0.38), row("2026-10-21", 0.1), row("2026-10-19", -1.75), row("2026-10-17", 1.2, true, "2026-10-16"), ...["16", "15", "14", "13", "12", "09", "08", "07", "06", "05"].map((d, i) => row(`2026-10-${d}`, (i % 4) - 1.4)),
  ...["2026-09-30", "2026-09-23", "2026-09-16", "2026-09-09", "2026-09-02"].map((d) => row(d, 0.2))];
async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.route(/\/news\?kind=market&region=IN/, (r) => r.fulfill({ json: { issues: ISSUES, closed: ["2026-10-20"] } }));
  await page.route(/\/news\/market\.IN\./, (r) => { const id = decodeURIComponent(r.request().url().split("/news/")[1]), i = ISSUES.find((x) => x.id === id) ?? ISSUES[0]; return r.fulfill({ json: { ...i, summary: "NIFTY 50 +0.44% today. 3 sectors moved to another quadrant on the rotation chart.", ai_summary: "Banks led.", sections: [], tables: [], html: "", at: `${i.day}T16:19+05:30`,
    parts: [{ id: "indices", title: "Indices", cells: [{ name: "NIFTY 50", level: "25,390.65", v: 0.44, text: "+0.44%", tone: "up", low: "21,000", high: "26,277", at: 0.8, under: "3.4% under its 52-week high" }] },
      { id: "headlines", title: "Headlines", rows: [{ when: "15:01", text: "Banks lead the day", source: "A paper", href: "https://example.com/a" }] }, { id: "next", title: "Next", rows: [{ when: "Mon, 26 Oct", text: "The next session" }, { when: "Mon, 26 Oct", text: "Monthly F&O expiry", at: "15:30 IST" }, { when: "Wed, 28 Oct", text: "RBI minutes" }] }] } }); });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  await expect(page.getByTestId("brief")).toBeVisible({ timeout: 30_000 });
  return errors;
}

test("past briefs: a row a week, each empty day with its reason, six weeks in view and the rest scrolling inside", async ({ page }) => {
  const errors = await open(page, "/news?tab=IN");
  const cal = page.getByTestId("news-past");
  await expect(cal.getByRole("button")).toHaveCount(ISSUES.length);
  const week = cal.getByRole("group", { name: "The week of 19 Oct" });
  await expect(week.getByRole("button")).toHaveCount(4);
  await expect(week).toContainText("market closed");                     // only the day the exchange's calendar names
  await expect(cal.getByRole("group", { name: "The week of 28 Sep" })).toContainText("no brief");
  await expect(cal.getByRole("group", { name: "The week of 12 Oct" }).getByRole("button")).toHaveCount(6);       // five days and the week's own
  await expect(page.getByTestId("news-past-sum")).toContainText(/NIFTY 50 rose on\s*\d+ of 19 days/);
  await expect(page.getByTestId("news-past-sum")).toContainText("−1.75%");
  expect(await cal.evaluate((e) => e.scrollHeight - e.clientHeight), "the older weeks scroll in the block").toBeGreaterThan(20);
  await cal.getByRole("button", { name: /15 Oct/ }).click();
  await expect(page).toHaveURL(/issue=market\.IN\.2026-10-15/);
  await expect(cal.locator('button[aria-current="true"]')).toHaveAttribute("aria-label", /15 Oct/);
  expect(errors).toEqual([]);
});

test("the same briefs as a list with its CSV; the choice is in the address, and the old address of the list still opens it", async ({ page }) => {
  const errors = await open(page, "/news?tab=IN&open=past-briefs");
  await expect(page.getByRole("table", { name: "Past briefs" })).toBeVisible();
  await page.getByRole("radio", { name: "Calendar" }).click();
  await expect(page.getByTestId("news-past")).toBeVisible();
  await page.getByRole("radio", { name: "List" }).click();
  await expect(page.getByRole("table", { name: "Past briefs" })).toBeVisible();
  const [csv] = await Promise.all([page.waitForEvent("download"), page.getByRole("region", { name: "Past briefs" }).or(page.locator('[aria-label="Past briefs"].k-card')).first().getByRole("button", { name: /CSV/ }).click()]);
  expect(csv.suggestedFilename()).toMatch(/stratlab-briefs.*\.csv$/);
  await page.reload();
  await expect(page.getByRole("table", { name: "Past briefs" })).toBeVisible({ timeout: 30_000 });
  expect(errors).toEqual([]);
});

test("the top says each index's move once, a headline is a box with its time and source, and a day's dates stand together", async ({ page }) => {
  const errors = await open(page, "/news?tab=IN");
  const lead = page.locator(".brief-lead");
  await expect(lead).toContainText("Banks led.");
  await expect(lead).toContainText("3 sectors moved");
  expect((await lead.innerText()).match(/0\.44%/g)).toHaveLength(1);
  await expect(page.getByTestId("brief-headlines").getByRole("link", { name: "A paper" })).toHaveAttribute("href", "https://example.com/a");
  const next = page.getByTestId("brief-next");
  await expect(next.locator(".day")).toHaveCount(2);
  await expect(next.locator(".day").first().getByRole("listitem")).toHaveCount(2);
  await expect(next).toContainText("Newly in Stage 2");                  // none that day: a slim box says so
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
  expect(errors).toEqual([]);
});
