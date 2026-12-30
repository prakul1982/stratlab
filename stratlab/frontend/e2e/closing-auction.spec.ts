import { expect, test, type Page } from "@playwright/test";
import { openAll, openRow, typeCustom } from "./calm-kit";
import { open, sane, sessionAs, settle, touchable } from "./pages-kit";

// The closing auction (Release 249, page 69): every F&O share by how far its price landed from its reference, then the figures, the indices, the shares, the timetable and the
// past auctions. The fake exchange's auction has just ended (RELIANCE 0.50% above its reference, TCS 1.20% below, INFY at it, the demo world's other companies made up).
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const shares = (page: Page) => page.getByTestId("cas-shares").locator("tr[data-cas-stock]");

test("Closing auction: the picture, the filters, the shares, the indices and the timetable", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/trade/closing-auction", "Final price against the reference", as(phone ? 280 : 277));
  await expect(page.getByRole("heading", { name: "Closing auction", level: 1 })).toBeVisible();
  await expect(page.getByTestId("cas-next")).toContainText(/The next one is .+, 15:\d\d to 15:\d\d IST/);          // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: a sentence under the title)
  await expect(page.getByTestId("cas-swarm").getByRole("img")).toHaveAttribute("aria-label", /^26 shares by how far the final price is from the reference/);
  await expect(page.getByTestId("cas-up")).toContainText(/\d+/);
  await expect(page.getByTestId("cas-index-NIFTY-50")).toContainText(/25,000\.00/);
  // every share, the widest gap first; the list and the picture take the same filters
  await expect(shares(page)).toHaveCount(26);
  await expect(shares(page).first()).toHaveAttribute("data-cas-stock", "TCS");
  await expect(shares(page).first()).toContainText("−1.20%");
  const reliance = page.locator("tr[data-cas-stock=RELIANCE]");
  await expect(reliance).toContainText("+0.50%");
  await expect(reliance).toContainText("50% buy");
  await expect(page.getByTestId("cas-shares").locator("th", { hasText: "Final price" })).toBeAttached();
  await expect(reliance).not.toContainText("final");           // LIVE19B: the column's head says it
  await page.getByLabel("Find a stock").fill("inf");
  await expect(shares(page)).toHaveCount(1);
  await expect(shares(page).first()).toContainText("0.00%");
  await page.getByLabel("Find a stock").fill("");
  await typeCustom(page, "cas-gap", "0.4", "0.6");
  await expect(page).toHaveURL(/gap=c%3A0\.4\.\.0\.6/);
  await expect(reliance).toBeVisible();
  await expect(page.locator("tr[data-cas-stock=TCS]")).toHaveCount(0);
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear", exact: true }).click();
  await page.getByLabel("Buyers or sellers", { exact: true }).selectOption("sell");
  await expect.poll(() => shares(page).count()).toBeLessThan(20);
  await page.getByTestId("filter-chips").getByRole("button", { name: "Clear", exact: true }).click();
  // drawn another way
  await page.getByLabel("Group by", { exact: true }).selectOption("sector");
  await expect(page.getByTestId("cas-swarm")).toContainText(/Financial\s*Services/);
  await page.getByLabel("Place by", { exact: true }).selectOption("buy");
  await expect(page.getByRole("heading", { name: "How much of what was wanted was to buy" })).toBeVisible();
  await page.goto("/trade/closing-auction?grp=&at=gap");
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the timetable, the past auctions and the coming rules are boxes that open)
  await expect(await openRow(page, "cas-times")).toContainText("futures and options to");
  await expect(page.getByTestId("cas-phase")).not.toBeEmpty();
  const rules = await openRow(page, "cas-rules");           // proposals only, with the source
  await expect(rules).toContainText("consultation paper");
  await expect(rules.getByRole("link", { name: /consultation paper/ })).toHaveAttribute("href", /^https:/);
  await openAll(page);
  await expect(page.getByTestId("behind")).toContainText("a square-off after that fills at the auction's closing price");
  if (phone) await touchable(page);
  await settle(page);
  await sane(page, errors);
});

test("Basic: a past auction's own day opens in the picture, by the filter or from the list", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/trade/closing-auction", "Final price against the reference", as(phone ? 280 : 277));
  await openRow(page, "cas-past");
  const days = page.getByTestId("cas-past").locator("tr[data-cas-day]");
  await expect(days).toHaveCount(8);                        // every kept day in one list (Release 249: no "Earlier auctions" to open)
  const day = await days.nth(2).getAttribute("data-cas-day");
  await days.nth(2).getByRole("button").click();
  await expect(page).toHaveURL(new RegExp(`day=${day}`));
  await expect(page.locator("tr[data-cas-stock=TCS]")).toContainText("−0.30%");       // the third day back stands 0.3% off
  await expect(page.locator("tr[data-cas-stock=TCS]")).toContainText("80,000");
  await page.getByTestId("cas-day").selectOption({ index: 0 });
  await expect(page.locator("tr[data-cas-stock=TCS]")).toContainText("−1.20%");
  await sane(page, errors);
});

test("Free: today's auction whole, and the past ones named as the Basic plan's", async ({ page }, info) => {
  const errors = await open(page, "/trade/closing-auction", "Final price against the reference", as(info.project.name === "phone" ? 129 : 126));
  await expect(shares(page)).toHaveCount(26);
  await expect(await openRow(page, "cas-past")).toContainText(/on the Basic plan/);
  await expect(page.getByTestId("cas-day")).toBeDisabled();
  await sane(page, errors);
});

test("through the auction the prices are said to be indicative, and before any there is a word for it", async ({ page }, info) => {
  let empty = false;
  await page.route((u) => u.pathname === "/trade/closing-auction", async (r) => {
    if (r.request().resourceType() === "document") return r.fallback();
    const got = await (await r.fetch()).json();
    const stocks = got.stocks.map((s: { price: number; final_qty: number }) => ({ ...s, final: null, final_out: false, iep: empty ? null : s.price, price: empty ? null : s.price, gap: empty ? null : (s as { gap?: number }).gap, ieq: empty ? 0 : s.final_qty, imbalance: 900 }));
    return r.fulfill({ json: { ...got, phase: empty ? "transition" : "entry", fresh: true, day: got.today, from_stored: false, as_of: `${got.today}T15:26:10+05:30`, stocks, indices: got.indices.map((i: { value: number }) => ({ ...i, indicative: i.value * 1.001, gap: 0.1 })) } });
  });
  const errors = await open(page, "/trade/closing-auction", "Indicative price against the reference", as(info.project.name === "phone" ? 280 : 277));
  await expect(page.locator(".k-lede")).toContainText("as of 15:26:10 IST");
  await expect(page.locator(".cas-now")).toContainText("Auction session");
  await expect(page.getByTestId("cas-index-NIFTY-50")).toContainText("indicative close");
  await expect(page.getByTestId("cas-shares").locator("th", { hasText: "Unmatched" })).toBeAttached();
  await openRow(page, "cas-times");
  await expect(page.getByTestId("cas-times").locator("[aria-current=step]")).toHaveCount(1);
  empty = true;
  await page.reload();
  await expect(page.getByText("No price yet")).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
});
