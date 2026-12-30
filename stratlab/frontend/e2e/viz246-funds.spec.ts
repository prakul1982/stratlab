import { expect, test } from "@playwright/test";
import { clearFilters, moreFilters, openRow, typeCustom } from "./calm-kit";
import { giveFunds } from "./funds-kit";
import { API, open, sane, sessionAs, touchable } from "./pages-kit";

// Release 246, My mutual funds: each scheme's published yearly return beside the index it is measured against, what kinds of fund the money is in, and under them what
// the page had. Each project has its own account (Pro), given made-up amounts in the fund pages' own test funds, and its own empty one.
const who = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`);
const rupees = (v: number) => `₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(v)}`;

test("each scheme is beside its own index, from the published table, and nothing the page had is lost", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 122 : 119, token = `load-${n}`, h = { Authorization: `Bearer ${token}` };
  await giveFunds(request, token);
  const [mine, bench] = [await (await request.get(`${API}/money/mutual-funds`, { headers: h })).json(), await (await request.get(`${API}/money/mutual-funds/benchmarks`, { headers: h })).json()];
  const errors = await open(page, "/money/mutual-funds", "Your mutual funds", who(n));
  // (changed on purpose, 30 Dec 2026, Mutual funds as approved: the figures are the first card's, each fund and its index a card of bars, the order and the periods the same)
  const strip = page.getByTestId("mf-stand"), chart = page.getByTestId("funds-beside"), rows = chart.getByTestId("mf-pair");
  await expect(strip).toContainText(rupees(mine.total.value), { timeout: 30_000 });
  await expect(strip).toContainText(rupees(mine.total.invested));
  await expect(rows).toHaveCount(7);
  const parag = mine.schemes.find((s: { name: string }) => s.name.startsWith("Parag")), r3 = bench.schemes[parag.key].returns["3y"];
  await expect(rows.filter({ hasText: "Parag Parikh Flexi Cap Fund" }).getByRole("list")).toHaveAccessibleName(new RegExp(`${r3.scheme.toFixed(1)}% a year over 3 years against ${r3.index.toFixed(1)}% for Nifty 500 TRI`));
  await expect(rows.filter({ hasText: "Sample Short Duration Fund" })).toContainText("Not in the published table");
  await expect(strip.getByTestId("mf-ahead")).toContainText("4 of 6");
  // the period, what it is held against, the order
  await page.getByLabel("Period", { exact: true }).selectOption("5");
  await expect(rows.first().getByRole("list")).toHaveAccessibleName(/over 5 years/);
  await page.getByLabel("Compare with").selectOption("kind");
  await expect(rows.first()).toContainText("The average of Flexi Cap Fund");
  await page.getByLabel("Compare with").selectOption("index");
  await page.getByLabel("Period", { exact: true }).selectOption("3");
  await page.getByLabel("Sort", { exact: true }).selectOption("behind");
  await expect(rows.first()).toContainText("Tata Small Cap Fund");
  await expect(page.getByTestId("made-of")).toContainText("Small Cap Fund");
  // the filters act on the picture, its figures and the list together
  const list = page.getByTestId("mf-schemes");
  await page.getByLabel("Kind", { exact: true }).selectOption("Small Cap Fund");
  await expect(rows).toHaveCount(3);
  await expect(list.locator(".behind-n")).toHaveText("3");
  // a scheme's name is read whole, never cut with "…"
  expect(await list.getByTestId("mf-scheme").locator("b").evaluateAll((els) => els.filter((e) => e.scrollWidth > e.clientWidth + 1 || getComputedStyle(e).textOverflow === "ellipsis").map((e) => e.textContent))).toEqual([]);
  await expect(strip).not.toContainText(rupees(mine.total.value));
  await clearFilters(page);
  await moreFilters(page);
  const worth = page.getByTestId("more-filters").getByLabel("Worth");
  await worth.selectOption("200000");
  await expect(rows).toHaveCount(3);
  await clearFilters(page);
  await page.getByLabel("Find a scheme").fill("no such fund");
  await expect(list).toContainText("No scheme matches these filters");
  await expect(strip).toHaveCount(0);
  await clearFilters(page);
  // what is no longer held is one press away, with its sale
  await list.getByTestId("mf-past").click();             // (changed on purpose, 30 Dec 2026: the mark is on the button itself)
  const old = list.getByTestId("mf-scheme").filter({ hasText: "DSP Flexi Cap Fund" });
  await old.getByRole("button", { name: /^DSP Flexi/ }).click();
  await old.getByRole("button", { name: "See redemptions" }).click();
  await expect(old.getByRole("table", { name: /^Redemptions matched/ })).toContainText("₹9,500");
  await clearFilters(page);
  const [file] = await Promise.all([page.waitForEvent("download"), list.getByRole("button", { name: /CSV/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/mutual-fund-schemes/);
  const gains = await openRow(page, "mf-gains");
  await gains.getByRole("combobox", { name: "Financial year" }).selectOption("2025");
  await expect(gains.getByRole("group", { name: "Gains by rate" })).toContainText("₹14,400");
  await expect((await openRow(page, "mf-hold")).getByRole("img", { name: /^By class/ })).toBeVisible();
  await expect((await openRow(page, "mf-costs"))).toContainText(/TER|expense/);
  const made = await openRow(page, "mf-made");
  await expect(made).toContainText("Not investment or tax advice");
  await expect((await openRow(page, "mf-yours")).getByRole("button", { name: "Delete my fund data" })).toBeVisible();
  if (phone) await touchable(page);
  await sane(page, errors);
});

test("the statement is read in a box under its button, and a link's year opens its gains", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 125 : 152, token = `load-${n}`;
  await giveFunds(request, token);
  const errors = await open(page, "/money/mutual-funds?fy=2024", "Your mutual funds", who(n));
  await expect(page.getByTestId("behind").getByRole("combobox", { name: "Financial year" })).toHaveValue("2024", { timeout: 30_000 });
  await page.getByRole("button", { name: "Upload a statement" }).click();
  const form = page.getByRole("form", { name: "Upload your statement" });
  await expect(form.getByTestId("mf-files")).toContainText("11 transactions from 1 file");
  await form.getByLabel("CAS PDF or CSV file").setInputFiles({ name: "more.csv", mimeType: "text/csv", buffer: Buffer.from("Date,Scheme,ISIN,Folio,Units,Amount,Type\n2026-01-05,Tata Flexi Cap Fund - Direct Plan - Growth,INF277K015K0,A-101,100,2500,Purchase\nbad,line,,,,,") });
  await form.getByRole("button", { name: "Read my funds" }).click();
  await expect(page.getByTestId("mf-read")).toContainText("1 transaction added", { timeout: 30_000 });
  await expect(page.getByTestId("mf-read").getByRole("table", { name: "Lines left out" })).toContainText("No date could be read.");
  await expect(form).toHaveCount(0);
  await expect(page.getByTestId("mf-pair").filter({ hasText: "Tata Flexi Cap Fund" })).toContainText("Nifty 500 TRI");
  await typeCustom(page, "mf-gain", "0", "20");
  await expect(page).toHaveURL(/gain=c(%3A|:)0\.\.20/);
  await sane(page, errors);
});

test("an account with no funds has the upload on the page itself, and no figures", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 137 : 149;
  await giveFunds(request, `load-${n}`, null);
  const errors = await open(page, "/money/mutual-funds", "No funds yet", who(n));
  await expect(page.getByRole("form", { name: "Upload your statement" })).toBeVisible();
  await expect(page.getByTestId("mf-stand")).toHaveCount(0);
  await expect(page.getByTestId("behind")).toHaveCount(0);
  const [chooser] = await Promise.all([page.waitForEvent("filechooser"), page.getByRole("button", { name: "Upload a statement" }).click()]);
  expect(await chooser.element().getAttribute("aria-label")).toBe("CAS PDF or CSV file");
  await sane(page, errors);
});
