import { expect, test } from "@playwright/test";
import { boxOpen } from "./calm-kit";
import { open, sane, sessionAs, settle, touchable } from "./pages-kit";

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
