import { expect, test } from "@playwright/test";
import { API, open, sane, sessionAs, touchable } from "./pages-kit";

// Net worth as approved (30 Dec 2026): one sum on top, one bar and a box a part, how soon it can be used, the lists as rows with their sorting, and one box with every kind to add.
const digits = (s: string) => Number(s.replace(/[^\d]/g, ""));
test("the sum, the parts and the rows are the server's figures and add up; the lists sort, the box has every kind", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 266 : 260, auth = { Authorization: `Bearer load-${n}` };
  await request.put(`${API}/me/prefs`, { headers: auth, data: { focus: "both", level: "some", space: "all" } });
  expect((await request.delete(`${API}/money/net-worth`, { headers: auth })).ok()).toBeTruthy();
  for (const data of [{ kind: "cash", name: "Savings account", value: 400000 }, { kind: "epf", name: "EPF", balance: 900000, as_of: "2026-10-01" }, { kind: "property", name: "Flat", value: 2500000, as_of: "2026-04-01" },
    { kind: "fd", name: "Bank FD", principal: 300000, rate: 7, compounding: "quarterly", start: "2026-01-01", maturity: "2027-12-01" },
    { kind: "loan", name: "Home loan", loan_type: "home", principal: 800000, rate: 8.5, tenure_months: 120, start: "2025-01-10" },
    { kind: "policy", policy_type: "term", insurer: "Example Life", sum_assured: 10000000, premium: 14000, frequency: "yearly", due: "2026-11-12" }]) {
    const r = await request.post(`${API}/money/net-worth/items`, { headers: auth, data });
    expect(r.ok(), await r.text()).toBeTruthy();
  }
  const errors = await open(page, "/money/net-worth", "Where you stand", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  const server = await (await request.get(`${API}/money/net-worth`, { headers: auth })).json(), t = server.totals;
  const fig = async (id: string) => digits(await page.getByTestId(id).locator("b").first().innerText());
  expect([await fig("nw-net"), await fig("nw-own"), await fig("nw-owe")]).toEqual([t.net, t.assets, t.liabilities]);
  // how soon: every rupee in one row
  const soon = page.getByTestId("nw-soon"), rupees = (await soon.innerText()).match(/₹[\d,]+/g) ?? [];
  expect(rupees.reduce((a, x) => a + digits(x), 0)).toBe(t.assets);
  await expect(soon).toContainText("Has to be sold first");
  // each asset, loan and policy: the server's value in its row
  const assets = page.getByRole("group", { name: "Assets", exact: true }).locator(".kb-row");
  await expect(assets).toHaveCount(server.assets.length);
  for (const a of server.assets) await expect(assets.filter({ hasText: a.name })).toContainText(`₹${Math.round(a.value).toLocaleString("en-IN")}`);
  const loan = page.getByRole("group", { name: "Loans", exact: true }), f = server.liabilities[0].facts;
  for (const w of [server.liabilities[0].value, f.emi, f.interest_fy]) await expect(loan).toContainText(`₹${Math.round(w).toLocaleString("en-IN")}`);
  await expect(page.getByRole("group", { name: "Insurance policies", exact: true })).toContainText("due in 15 days");
  // the sorting the table had
  await page.getByTestId("nw-sort-assets").selectOption("value");
  await expect(assets.first()).toContainText("Flat");
  await expect(page).toHaveURL(/assets=value/);
  await page.getByTestId("nw-sort-assets").selectOption("small");
  await expect(assets.last()).toContainText("Flat");
  if (phone) {
    await touchable(page);
    // nothing of a row's words is squeezed beside its value: they take the row's width
    const [w, r] = [(await assets.first().locator(".kb-words").boundingBox())!, (await assets.first().boundingBox())!];
    expect(w.width).toBeGreaterThan(r.width * 0.6);
  }
  await sane(page, errors);
  // one button, every kind in its box, in five groups
  await expect(page.getByRole("button", { name: "Quick add" })).toHaveCount(0);
  await page.locator("main").getByRole("button", { name: "Add an entry" }).first().click();
  const box = page.getByRole("dialog", { name: "Add an entry" });
  await expect(box.getByRole("radio")).toHaveCount(13);
  for (const g of ["Cash and deposits", "Retirement", "Gold, property and other", "What you owe", "Insurance"]) await expect(box.getByText(g, { exact: true })).toBeVisible();
  await expect(box).toContainText("Shares and mutual funds come in on their own");
  await box.getByRole("radio", { name: /^Recurring deposit/ }).click();
  await expect(page.getByRole("dialog", { name: /^Add: Recurring deposit/ })).toBeVisible();
  await request.delete(`${API}/money/net-worth`, { headers: auth });
});
