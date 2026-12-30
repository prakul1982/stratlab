import { expect, test, type Page } from "@playwright/test";
import { openRow, typeCustom } from "./calm-kit";
import { API, open, sane, settle, touchable } from "./pages-kit";
import { giveXray, HELD, xrayUser } from "./xray-kit";

// web246, page 75: the X-ray of your holdings: the shares against the same money in the index since the first buy, how much the largest few carry, sizes, and every part the
// tab had under them. Each test and project has its own account.
const XRAY = "/holdings?tab=xray";
const pct = (v: number) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(1)}%`;
const strip = (page: Page) => page.getByTestId("figure-strip");
const says = (page: Page) => page.getByTestId("xray-lines").getByRole("img");

test("the shares against the same money in the index: the server's own rates, and every choice redraws it", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 5 : 2, u = xrayUser(n);
  await giveXray(request, n);
  const x = await (await request.get(`${API}/holdings/xray`, { headers: u.headers })).json(), d = await (await request.get(`${API}/holdings/xray/line`, { headers: u.headers })).json();
  expect(d.block.xirr, "with nothing picked it is the XIRR part's own rate").toBe(x.xirr.india.xirr);
  expect(d.days[0]).toBe("2024-02-12");
  const errors = await open(page, XRAY, "X-ray of your holdings", u.session);
  await expect(page.getByTestId("xray-mine")).toContainText(pct(d.block.xirr * 100), { timeout: 30_000 });
  await expect(strip(page)).toContainText(pct(d.block.index[0].xirr * 100));
  await expect(strip(page)).toContainText(pct(d.deepest.pct));
  await expect(says(page)).toHaveAttribute("aria-label", /Your shares: ₹.*Same money in the NIFTY 50: ₹.*How far under its best: /);
  await expect(page.getByTestId("xray-made")).toContainText("7 stocks from the days your tradebooks bought and sold on, 1 stock from the day saved, at cost.");
  // another index, the gain, and what stands under it
  await page.getByLabel("Compare with", { exact: true }).selectOption("nifty500");
  await expect(strip(page)).toContainText("Same money in the NIFTY 500");
  await page.getByLabel("Show", { exact: true }).selectOption("pct");
  await page.getByLabel("Below it", { exact: true }).selectOption("ahead");
  await expect(says(page)).toHaveAttribute("aria-label", /Your shares: [+−][\d.]+%.*Ahead of the NIFTY 500: [+−]?₹/);
  // two days typed: the line and the rate are that part's
  await typeCustom(page, "xray-period", "3 Mar 2025", "30 Sep 2026");
  await expect(page).toHaveURL(/xp=c%3A2025-03-03\.\.2026-09-30/);
  await expect(says(page)).toHaveAttribute("aria-label", /3 Mar 2025 to 30 Sep/, { timeout: 30_000 });
  const part = await (await request.get(`${API}/holdings/xray/line?start=2025-03-03&end=2026-09-30`, { headers: u.headers })).json();
  await expect(page.getByTestId("xray-mine")).toContainText(pct(part.block.xirr * 100));
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear", exact: true }).click();
  await expect(page.getByTestId("xray-mine")).toContainText(pct(d.block.xirr * 100), { timeout: 30_000 });
  // the largest few, one on another, and the best and the worst
  await expect(page.getByTestId("xray-run").getByRole("listitem")).toHaveCount(HELD.length);
  await expect(page.getByTestId("xray-run").getByRole("listitem").last()).toContainText("100%");
  await expect(page.getByTestId("xray-ends").getByRole("listitem")).toHaveCount(4);
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
});

test("every part the tab had is under it, and the report holds their tables", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 11 : 8, u = xrayUser(n);
  await giveXray(request, n);
  const errors = await open(page, XRAY, "X-ray of your holdings", u.session);
  // (changed on purpose, 30 Dec 2026: the approved page. The return, the largest, the mix, the falls and the funds stand open as bars; each one's table is a box)
  await openRow(page, "x-rates");
  await expect(page.getByRole("table", { name: "XIRR, India" })).toContainText("Same flows in the NIFTY 500", { timeout: 30_000 });
  await openRow(page, "x-lines");
  await expect(page.getByRole("table", { name: "Largest holdings, the full table" }).locator("tbody tr")).toHaveCount(HELD.length);
  await expect(page.getByTestId("xray-largest").getByRole("listitem")).toHaveCount(HELD.length);
  await expect(page.getByTestId("x-sectors")).toBeVisible();
  await page.getByTestId("x-size").getByRole("button", { name: "Size of your Indian stocks" }).click();
  await expect(page.getByTestId("x-size")).toContainText("Large: NIFTY 50. Mid: NIFTY Midcap 150.");
  await expect(page.getByTestId("x-kinds")).toContainText("No mutual funds in your statement.");
  await expect(await openRow(page, "x-funds")).toContainText("Overlap needs two or more equity funds");
  await expect(await openRow(page, "x-falls")).toContainText("It is not your actual past value");
  await expect(page.getByTestId("x-theme-bar")).toBeVisible();
  await expect(await openRow(page, "x-made")).toContainText("Each purchase is the same rupees put into the index that day");
  const got = page.waitForEvent("download");
  await page.getByTestId("xray-report").getByRole("button", { name: "CSV", exact: true }).click();
  expect((await got).suggestedFilename()).toMatch(/x-ray/i);
  await sane(page, errors);
});

test("Free: the line and what is held directly, with the falls named as the Pro plan's", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 3 : 0, u = xrayUser(n);
  await giveXray(request, n);
  const errors = await open(page, XRAY, "X-ray of your holdings", u.session);
  await expect(says(page)).toHaveAttribute("aria-label", /Ahead of the NIFTY 50: /, { timeout: 30_000 });
  await expect(page.getByLabel("Below it", { exact: true }).locator("option")).toHaveText(["Ahead of the index", "Nothing"]);
  await expect(strip(page)).toContainText("The five largest");
  await expect(page.locator(".plan-note").first()).toContainText(/inside your funds[^.]*on the Basic plan[^.]*drawdown history are on the Pro plan/);
  await sane(page, errors);
});

test("saved today with no trades: said, and the rest of the page is there", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 4 : 1, u = xrayUser(n);
  await giveXray(request, n, { trades: false, held: HELD.slice(0, 3) });
  const errors = await open(page, XRAY, "The line starts once there is a day to compare", u.session);
  await expect(strip(page)).toContainText("after 30 more days");
  await expect(page.getByTestId("xray-run").getByRole("listitem")).toHaveCount(3);
  await expect(page.getByTestId("xirr-india")).toContainText("isn't worked out");
  await sane(page, errors);
});
