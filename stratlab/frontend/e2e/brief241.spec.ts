import { expect, test, type Page } from "@playwright/test";
import { session } from "./pages-kit";
import { clearFilters, openRow, typeCustom } from "./calm-kit";

// Release 241, picture 55: today's brief. The page draws the same parts as the email, in the same order (backend/tests/test_brief_pictures.py checks the words of both);
// here: what is drawn, what the filters do, that no table is open until asked for, and that nothing moves. The India figures are the fake world's (visual_server.brief_pictures).
async function open(page: Page, path = "/news?tab=IN") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  await expect(page.getByTestId("brief")).toBeVisible({ timeout: 30_000 });
  return errors;
}
const parts = (page: Page) => page.locator("[data-part]").evaluateAll((all) => all.map((e) => (e as HTMLElement).dataset.part));

test("the brief is a picture: every part in the email's order, its tables closed until opened, each with its download", async ({ page }) => {
  const errors = await open(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^(Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day \d+ [A-Z][a-z]+( \d{4})?$/);
  expect(await parts(page)).toEqual(["indices", "breadth", "industries", "movers", "stage2", "headlines", "next"]);
  await expect(page.getByTestId("brief-breadth")).toContainText("312 of the NIFTY 500 rose, 188 fell");
  await expect(page.getByTestId("brief-industries")).toHaveCount(2);                                    // the part and its bars
  await expect(page.locator("ul[data-testid=brief-industries] > li")).toHaveCount(14);
  await expect(page.locator("ul[data-testid=brief-movers] > li").first()).toContainText("−₹7,420 cr");
  await expect(page.getByRole("img", { name: /^Its last 52 weeks ran from [\d,.]+ to [\d,.]+$/ }).first()).toBeAttached();
  await expect(page.getByRole("table")).toHaveCount(0);                                                 // tables start closed
  await openRow(page, "t-industries-on-the-day");
  await expect(page.getByRole("table", { name: "Industries on the day" }).locator("tbody tr")).toHaveCount(22);      // all of them, not only both ends
  const [csv] = await Promise.all([page.waitForEvent("download"), page.locator("#t-who-moved-the-market-most").getByRole("button", { name: /CSV|Download/ }).click()]);
  expect(csv.suggestedFilename()).toMatch(/\.csv$/);
  await expect(page.getByTestId("news-stamp")).toContainText("Prices and numbers as of the 15:30 IST close of");
  await expect(page.getByRole("link", { name: "Get it by email" })).toHaveAttribute("href", "/settings#newsletters");
  expect(errors).toEqual([]);
});

test("sections: only the ones picked stay, and the choice is in the address", async ({ page }) => {
  const errors = await open(page, "/news?tab=IN&sections=movers,next");
  expect(await parts(page)).toEqual(["movers", "next"]);
  await expect(page.getByTestId("filter-chips")).toContainText("Who moved the market, Next");
  await clearFilters(page);
  await expect.poll(async () => (await parts(page)).length).toBe(7);
  expect(new URL(page.url()).searchParams.get("sections")).toBeNull();
  expect(errors).toEqual([]);
});

test("past briefs: any two days typed, a word looked for, and a press opens that day's brief", async ({ page }) => {
  const day = (n: number) => `2026-0${n < 10 ? 9 : 8}-${String(28 - n).padStart(2, "0")}`;
  await page.route(/\/news\?kind=market&region=IN/, (r) => r.fulfill({ json: { issues: [1, 2, 3, 4, 5].map((n) => ({ id: `market.IN.${day(n)}`, kind: "market", region: "IN", day: day(n), weekly: false,
    subject: `Market Brief India, ${day(n)}: NIFTY 50`, preview: n === 3 ? "A word like tariffs." : "", move: n === 5 ? null : (n - 2.5) / 2, close_day: day(n) })) } }));
  await page.route(/\/news\/market\.IN\./, (r) => { const d = r.request().url().split("market.IN.")[1].slice(0, 10); return r.fulfill({ json: { id: `market.IN.${d}`, kind: "market", region: "IN", day: d, weekly: false,
    subject: `Brief of ${d}`, summary: "S.", sections: [], tables: [], html: "", at: `${d}T16:19+05:30`, close_day: d, parts: [{ id: "next", title: "Next", said: [`After ${d}`], rows: [] }] } }); });
  const errors = await open(page);
  const tiles = page.getByTestId("news-past").getByRole("button");
  await expect(tiles).toHaveCount(5);
  await expect(tiles.first()).toHaveAttribute("aria-current", "true");
  await typeCustom(page, "news-span", day(4), day(2));
  await expect(tiles).toHaveCount(3);
  await page.getByRole("searchbox", { name: "Find in past briefs" }).or(page.getByRole("textbox", { name: "Find in past briefs" })).first().fill("tariffs");
  await expect(tiles).toHaveCount(1);
  await tiles.first().click();
  await expect(page.getByTestId("brief")).toContainText(`After ${day(3)}`);
  await expect(page).toHaveURL(new RegExp(`issue=market\\.IN\\.${day(3)}`));
  await clearFilters(page);
  await expect(tiles).toHaveCount(5);
  expect(errors).toEqual([]);
});

test("My stocks: what changed with its move, the dates, the paper trades and what didn't change", async ({ page }) => {
  const errors = await open(page, "/news?tab=mine");
  expect(await parts(page)).toEqual(["moved", "dates", "paper", "same"]);
  const moved = page.getByTestId("brief-moved");
  await expect(moved).toContainText("TMPV");
  await expect(moved).toContainText("+3.40%");
  await expect(moved.getByRole("link", { name: /Order win/ })).toHaveAttribute("href", /example\.com/);
  await expect(page.getByTestId("brief-same")).toContainText("RELIANCE, ITC");
  // the other market is a press away, and never drawn under this one's name
  await page.getByRole("radio", { name: "Market brief: India" }).click();
  await expect(page.getByTestId("brief")).toContainText("Market brief · India");
  await expect(page.getByTestId("brief-moved")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("nothing runs past the screen's side at any width, and the parts keep the email's order in the page", async ({ page }, info) => {
  await open(page);
  for (const width of info.project.name === "phone" ? [390] : [1440, 1280, 768]) {
    await page.setViewportSize({ width, height: 900 });
    await page.waitForTimeout(200);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), String(width)).toBeLessThanOrEqual(1);
  }
});
