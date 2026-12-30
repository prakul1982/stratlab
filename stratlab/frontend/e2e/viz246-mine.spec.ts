import { expect, test, type Page } from "@playwright/test";
import { giveMine, stubPaper } from "./mine-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";

// web246, page 74: My space on one board: what your holdings are worth day by day, what moved them, the markets, your list, dates, alerts and paper sessions. The test world's own figures.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const card = (page: Page, id: string) => page.getByTestId(`mine-${id}`);

test("a full account: every card has its own figures, the same as the pages they come from", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 56 : 53, headers = { Authorization: `Bearer load-${n}` };
  await giveMine(request, `load-${n}`);
  await stubPaper(page);
  const h = await (await request.get(`${API}/holdings`, { headers })).json() as { totals: { value: number; day: number }; rows: { name: string; day: number }[] };
  const errors = await open(page, "/mine", "Your holdings", as(n));
  const rupees = (v: number) => `₹${Math.round(v).toLocaleString("en-IN")}`;
  await expect(card(page, "pnl")).toContainText(rupees(h.totals.value), { timeout: 30_000 });
  await expect(page.getByTestId("mine-lines").getByRole("img")).toHaveAttribute("aria-label", /Worth: ₹.*Money put in: ₹/, { timeout: 30_000 });
  await page.getByTestId("mine-period").selectOption("6m");
  await expect(page.getByTestId("mine-lines")).toBeVisible();
  const moved = h.rows.filter((r) => r.day).sort((a, b) => Math.abs(b.day) - Math.abs(a.day));
  await expect(page.getByTestId("mine-moved-bars").getByRole("listitem")).toHaveCount(Math.min(8, moved.length));
  await expect(page.getByTestId("mine-moved-bars").getByRole("listitem").first()).toContainText(moved[0].name);
  // (changed on purpose, 30 Dec 2026, the approved My space: what each has done since it was bought is always there, under the day's, each with its total)
  await expect(page.getByTestId("mine-since-bars")).toHaveCount(1);
  if (!phone) await expect(page.locator(".k-lede")).toContainText(new RegExp(`Your shares ${h.totals.day > 0 ? "rose" : "fell"} ₹[\\d,]+`));
  await expect(page.getByTestId("mine-near").locator(".kb-row").first()).toContainText(phone ? "RELIANCE" : "Reliance Industries", { timeout: 30_000 });
  await expect(page.getByTestId("mine-near").locator(".kb-row").first()).toContainText("1.0% up");
  const watch = page.getByTestId("mine-watch-list").getByRole("listitem");
  await expect(watch).toHaveCount(11);
  await expect(watch.first()).toContainText(/Over a year [+−]\d+\.\d%/, { timeout: 30_000 });
  await expect(card(page, "paper")).toContainText("₹2,08,400");
  await expect(card(page, "paper")).toContainText("+4.2%");
  await expect(card(page, "paper")).toContainText("1 of 2");
  await expect(card(page, "networth")).toContainText("₹");
  if (phone) await touchable(page);
  await settle(page);
  await sane(page, errors);
});

test("Arrange: a card on a whole row, the funds switched on, kept with the account", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 56 : 53;
  await giveMine(request, `load-${n}`);
  const errors = await open(page, "/mine", "Your holdings", as(n));
  await expect(card(page, "funds")).toHaveCount(0);
  await page.getByRole("button", { name: "Arrange", exact: true }).click();
  const box = page.locator("#mine-customise");
  await box.getByRole("checkbox", { name: "Mutual funds" }).check();
  if (!phone) await box.getByRole("button", { name: "Your holdings on a whole row" }).click();
  await box.getByRole("button", { name: "Done" }).click();
  await expect(card(page, "funds").getByRole("link", { name: "Add your funds" })).toBeVisible({ timeout: 30_000 });
  // the account has it before this browser forgets it
  await expect.poll(() => page.evaluate(() => localStorage.getItem("stratlab.mine.cards:pending"))).toBeNull();
  await page.evaluate(() => localStorage.removeItem("stratlab.mine.cards"));
  await page.reload();
  await expect(card(page, "funds")).toBeVisible({ timeout: 30_000 });
  if (!phone) {
    const [a, b] = await Promise.all(["pnl", "markets"].map((c) => page.locator(`.mine-slot[data-card="${c}"]`).boundingBox()));
    expect(Math.abs(a!.width - b!.width)).toBeLessThan(2);
  }
  await giveMine(request, `load-${n}`);
  await sane(page, errors);
});
