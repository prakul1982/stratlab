import { expect, test, type Page } from "@playwright/test";
import { giveMine, stubPaper } from "./mine-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";

// The approved My space (30 Dec 2026): a card each, the Markets card's own Edit, dates a day at a time, and a slim box where a card has nothing yet.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const card = (page: Page, id: string) => page.getByTestId(`mine-${id}`);

test("Markets: Edit takes a tile off, adds another, changes the period and the money, and the account keeps it", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 273 : 272, headers = { Authorization: `Bearer load-${n}` };
  await request.put(`${API}/me/prefs`, { headers, data: { focus: "both", level: "some", space: "all", mine: { order: [], hidden: [] } } });
  const kept = async () => (await (await request.get(`${API}/me/prefs`, { headers })).json()).mine?.tiles;
  const errors = await open(page, "/mine", "Markets", as(n));
  const tiles = card(page, "markets").locator(".mine-mkt");
  await expect(tiles).toHaveCount(12, { timeout: 30_000 });
  await expect(card(page, "markets").locator(".k-skel")).toHaveCount(0, { timeout: 30_000 });
  await page.getByTestId("mine-tiles-edit").click();
  const box = page.locator("#mine-tiles");
  await expect(box).toContainText("Showing now, 12 of 12");
  // full: another can't be ticked until one goes
  await box.getByRole("searchbox").fill("bitcoin");
  await expect(box.getByRole("checkbox")).toHaveCount(1);
  await expect(box.getByRole("checkbox", { name: "Bitcoin" })).toBeDisabled();
  await box.getByRole("button", { name: "Take SENSEX off" }).click();
  await expect(tiles).toHaveCount(11);
  await box.getByRole("checkbox", { name: "Bitcoin" }).check();
  await expect(tiles).toHaveCount(12);
  await expect(page.locator('.mine-mkt[data-market="sensex"]')).toHaveCount(0);
  await box.getByRole("button", { name: "Move NIFTY BANK up" }).click();
  await expect(tiles.first()).toHaveAttribute("data-market", "banknifty");
  await box.getByRole("radio", { name: "Week" }).click();
  await expect(tiles.first()).toContainText("over a week");
  await box.getByRole("radio", { name: "Dollars" }).click();
  await expect(page.locator('.mine-mkt[data-market="gold"]')).toContainText(/\$[\d,]+|Not available/, { timeout: 30_000 });
  await expect.poll(kept).toMatchObject({ over: "week", money: "USD" });
  if (phone) await touchable(page);
  await box.getByRole("button", { name: "Done" }).click();
  await expect(box).toHaveCount(0);
  await expect(page.getByTestId("mine-tiles-edit")).toBeFocused();
  // another browser: nothing kept in this one
  await page.evaluate(() => ["stratlab.mine.cards", "stratlab.mine.cards:pending"].forEach((k) => localStorage.removeItem(k)));
  await page.reload();
  await expect(tiles.first()).toHaveAttribute("data-market", "banknifty", { timeout: 30_000 });
  // the layout's own Reset leaves the markets; the card's Reset puts the twelve back
  await page.getByRole("button", { name: "Arrange", exact: true }).click();
  await page.locator("#mine-customise").getByRole("button", { name: "Move Markets up" }).click();
  await page.locator("#mine-customise").getByRole("button", { name: "Reset" }).click();
  await page.locator("#mine-customise").getByRole("button", { name: "Done" }).click();
  await expect(tiles.first()).toHaveAttribute("data-market", "banknifty");
  await page.getByTestId("mine-tiles-edit").click();
  await page.locator("#mine-tiles").getByRole("button", { name: "Reset" }).click();
  await expect(tiles.first()).toHaveAttribute("data-market", "nifty");
  await expect.poll(async () => (await kept())?.money).toBe("INR");
  await sane(page, errors);
});

test("a full account: the dates stand a day at a time, and side by side cards end level", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 56 : 53;
  await giveMine(request, `load-${n}`);
  await stubPaper(page);
  const errors = await open(page, "/mine", "Your holdings", as(n));
  const rows = page.getByTestId("mine-coming-row");
  await expect(rows.first()).toBeVisible({ timeout: 30_000 });
  const days = await card(page, "coming").locator(".day").evaluateAll((els) => els.map((e) => e.getAttribute("aria-label")));
  expect(new Set(days).size, "each day once").toBe(days.length);
  await expect(page.getByTestId("mine-paper-rows").locator(".kb-row")).toHaveCount(2);
  await expect(page.getByTestId("mine-paper-rows")).toContainText("Holding shares");
  await expect(page.getByTestId("mine-paper-rows")).toContainText("Waiting for a signal");
  await settle(page);
  if (!phone) for (const [a, b] of [["pnl", "moved"], ["coming", "watch"], ["alerts", "paper"]]) {
    const [x, y] = await Promise.all([a, b].map((c) => card(page, c).boundingBox()));
    expect(Math.abs(x!.y - y!.y), `${a} beside ${b}`).toBeLessThan(2);
    expect(Math.abs(x!.height - y!.height), `${a} ${x!.height}, ${b} ${y!.height}`).toBeLessThan(2);
  }
  await sane(page, errors);
});

test("a new account: each card with nothing yet is one slim box with its next step, never beside a full card", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 251 : 250;
  await request.put(`${API}/me/prefs`, { headers: { Authorization: `Bearer load-${n}` }, data: { focus: "both", level: "some", space: "all", mine: { order: [], hidden: [] } } });
  await request.put(`${API}/research/watchlist`, { headers: { Authorization: `Bearer load-${n}` }, data: { items: [] } });
  const errors = await open(page, "/mine", "Markets", as(n));
  for (const [id, go] of [["pnl", "Add your holdings"], ["watch", "Find a company"], ["alerts", "Set an alert"], ["paper", "Start paper trading"], ["networth", "Add what you own"]] as const) {
    const box = card(page, id);
    await expect(box.getByRole("link", { name: go })).toBeVisible({ timeout: 30_000 });
    if (!phone) expect((await box.boundingBox())!.height, id).toBeLessThan(150);
  }
  if (!phone) {
    const boxes = await page.locator(".mine-slot").evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return { y: Math.round(r.top), h: Math.round(r.height), id: e.getAttribute("data-card") }; }));
    for (const a of boxes) for (const b of boxes) if (a.y === b.y) expect(Math.abs(a.h - b.h), `${a.id} beside ${b.id}`).toBeLessThan(3);
  }
  await sane(page, errors);
});
