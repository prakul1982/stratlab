import { expect, test } from "@playwright/test";
import { boxOpen } from "./calm-kit";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";

// Plans as approved (29 Dec 2026, picture 38): the reader's own plan is lit, the comparison is a table with its paid features as bars, and what a plan lacks opens in boxes
const as = (n: number) => sessionAs(`own-${n}`, `u-own-${n}`, `own${n}@example.com`);

test("plans: your own plan is marked on its card and in the table, and its button goes to your account", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/plans", "Compare the plans", as(phone ? 40 : 43));          // on Basic
  const mine = page.getByTestId("plan-card-basic");
  await expect(mine).toContainText("Your plan");
  await expect(mine.getByRole("link", { name: "Manage in Account" })).toHaveAttribute("href", "/account");
  for (const other of ["free", "pro"]) await expect(page.getByTestId(`plan-card-${other}`)).not.toContainText("Your plan");
  // its column has a colour of its own, the others none
  const colours = await page.locator('#compare [data-plans-group="glance"] tbody tr').first().locator("td").evaluateAll((all) => all.map((td) => getComputedStyle(td).backgroundColor));
  expect(colours[2]).not.toBe(colours[1]);
  expect(colours[1]).toBe(colours[3]);
  await settle(page);
  if (phone) await touchable(page);
  await sane(page, errors);
});

test("plans: the bars, the open list and the full comparison give the same count of what Basic lacks", async ({ page }, info) => {
  const errors = await open(page, "/plans", "Compare the plans", as(info.project.name === "phone" ? 42 : 45));
  let lacks = 0;
  for (const part of ["trade", "research", "money"]) {
    const [, basic, all] = /Basic\s*(\d+) of (\d+)/.exec(await page.getByTestId(`paid-${part}`).innerText())!;
    lacks += Number(all) - Number(basic);
  }
  await expect(page.getByTestId("basic-lacks").getByRole("listitem")).toHaveCount(lacks);          // it stands open from the start
  await expect(page.locator('[data-row="only-pro"]')).toContainText(`${lacks} features, not in Basic`);
  await boxOpen(page, "row-by-row");
  await expect(page.getByTestId("basic-lacks")).toHaveCount(0);                                     // one box open at a time
  const full = page.locator('[data-plans-group^="paid-"] tbody tr');
  expect(await full.evaluateAll((rows) => rows.filter((r) => r.querySelectorAll("td")[2].textContent!.trim() === "–").length)).toBe(lacks);
  await sane(page, errors);
});

test("plans: what separate tools cost stands in boxes with each price's source, and the year of both as bars", async ({ page }, info) => {
  const errors = await open(page, "/plans", "The same coverage from separate tools", as(info.project.name === "phone" ? 46 : 49));
  const card = page.getByTestId("separate-tools");
  const boxes = card.locator("section");
  await expect(boxes).toHaveCount(4);
  for (const b of await boxes.all()) { await expect(b.getByRole("link")).toHaveAttribute("href", /^https:/); await expect(b).toContainText(/as of \d+ \w+ 20\d\d/); await expect(b).toContainText("StratLab Pro:"); }
  await expect(card).toContainText(/Bought apart\s*₹[\d,]+ to ₹[\d,]+ a year/);
  await expect(page.getByTestId("pro-who")).toContainText(/^For /);
  await expect(page.getByTestId("sample-deck-line")).toContainText("Free makes one theme deck a month as a PDF");
  await sane(page, errors);
});

// the pause of 29 Dec 2026 while the founding price runs: the offer's line is the server's (backend offers.founding_words with `paused`)
for (const paused of [true, false]) test(`plans: the founding price stands, payments ${paused ? "paused: the notice is on top and nothing can be bought" : "on: it can be bought"}`, async ({ page }, info) => {
  const cant = "It can't be bought while payments are paused.", line = `Founding-member price for the first 100 members, until 31 Dec 2026, 11:59 pm IST: Pro ₹14,999 a year (was ₹19,999).${paused ? ` ${cant}` : ""}`;
  const founding = { open: true, until: "2099-12-31T18:29:00+00:00", seats: 100, prices: { basic: 4999, pro: 14999 }, was: { basic: 4999, pro: 19999 }, deadline: "31 Dec 2026, 11:59 pm IST", line, note: { basic: "", pro: "" }, year: { basic: "₹4,999 a year", pro: "₹14,999 a year" } };
  for (const path of ["/me", "/pricing"]) await page.route(`${API}${path}`, async (r) => {
    const res = await r.fetch(), j = await res.json();
    await r.fulfill({ response: res, json: { ...j, ...(path === "/me" ? { billing_enabled: true, yearly_enabled: true } : {}), offer: { ...(j.offer ?? {}), mode: "paid", payments: true, yearly: true, founding, paused } } });
  });
  const n = 8 + (info.project.name === "phone" ? 0 : 1) + (paused ? 0 : 2);                            // on Free; pay-pause.spec.ts has the first six
  const errors = await open(page, "/plans", "Compare the plans", sessionAs(`paypause-${n}`, `u-paypause-${n}`, `paypause${n}@example.com`));
  const pro = page.getByTestId("plan-card-pro"), banner = page.getByTestId("founding-banner"), notice = page.getByTestId("payments-paused");
  await expect(pro.locator(".k-plan-price")).toContainText("₹14,999");
  await expect(pro.getByTestId("was-pro")).toHaveText("₹19,999");
  if (paused) {
    await expect(banner).toContainText(cant);
    await expect(pro.getByRole("button", { name: "Payments paused" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Upgrade to/ })).toHaveCount(0);
    await expect(page.locator('[data-testid^="cancel-note-"]')).toHaveCount(0);                     // the terms of a buy, where nothing can be bought
    const y = async (l: typeof pro) => (await l.boundingBox())!.y;
    expect(await y(notice)).toBeLessThan(await y(banner));
    expect(await y(banner)).toBeLessThan(await y(page.getByTestId("plan-card-free")));
  } else {
    await expect(notice).toHaveCount(0);
    await expect(banner).not.toContainText(cant);
    await expect(pro.getByRole("button", { name: "Upgrade to Pro" })).toBeEnabled();
    await expect(page.getByTestId("cancel-note-pro")).toBeVisible();
    // side by side, the three cards' buttons stand on one line
    const tops = await page.locator(".k-plans .k-plan-btn").evaluateAll((all) => all.map((b) => Math.round(b.getBoundingClientRect().top)));
    if (info.project.name !== "phone") expect(Math.max(...tops) - Math.min(...tops), tops.join()).toBeLessThanOrEqual(1);
  }
  await settle(page);
  await sane(page, errors);
  await page.unrouteAll({ behavior: "ignoreErrors" });
});
