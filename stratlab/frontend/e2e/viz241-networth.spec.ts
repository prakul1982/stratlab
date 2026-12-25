import { expect, test } from "@playwright/test";
import { open, sane, sessionAs } from "./pages-kit";

const API = process.env.E2E_API ?? "http://127.0.0.1:8765";

// Release 241, Net worth: what is owned over what is owed, to one scale; its filters also cut the table of assets. Each project has its own fake account.
test("own and owe are drawn to one scale, the filters move the picture and the table, and the rest of the page is below", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 176 : 175, auth = { Authorization: `Bearer load-${n}` };
  await request.put(`${API}/me/prefs`, { headers: auth, data: { focus: "both", level: "some", space: "all" } });
  expect((await request.delete(`${API}/money/net-worth`, { headers: auth })).ok()).toBeTruthy();
  for (const data of [{ kind: "cash", name: "Savings account", value: 400000 }, { kind: "epf", name: "EPF", balance: 900000, as_of: "2026-10-01" },
    { kind: "fd", name: "Bank FD", principal: 300000, rate: 7, compounding: "quarterly", start: "2026-01-01", maturity: "2027-12-01" },
    { kind: "loan", name: "Home loan", loan_type: "home", principal: 800000, rate: 8.5, tenure_months: 120, start: "2025-01-10" }]) {
    const r = await request.post(`${API}/money/net-worth/items`, { headers: auth, data });
    expect(r.ok(), await r.text()).toBeTruthy();
  }
  const errors = await open(page, "/money/net-worth", "Net worth", sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`));
  const pic = page.getByTestId("nw-picture"), bar = page.getByTestId("filter-bar"), rows = page.getByRole("table", { name: "Assets", exact: true }).locator("tbody tr");
  await expect(page.getByTestId("nw-title")).toContainText(/^You are worth ₹/);
  const own = pic.getByRole("list", { name: "What you own" }), owe = pic.getByRole("list", { name: "What you owe" });
  await expect(own.getByRole("button")).toHaveCount(3);
  await expect(owe.getByRole("button")).toHaveCount(1);
  const wide = async (l: typeof own) => (await l.getByRole("button").first().boundingBox())!.width;
  expect(await wide(own), "₹9 lakh is drawn wider than a loan of under ₹8 lakh").toBeGreaterThan(await wide(owe));
  await expect(rows).toHaveCount(3);
  await bar.getByLabel("Show", { exact: true }).selectOption("locked");
  await expect(rows).toHaveCount(1);
  await expect(page.getByTestId("nw-picked")).toContainText(/picked ₹9(\.\d+)? lakh/);
  await expect(own.locator("button.faint")).toHaveCount(2);
  await expect(page).toHaveURL(/show=locked/);
  await bar.getByRole("button", { name: "Reset" }).click();
  await expect(rows).toHaveCount(3);
  await own.getByRole("button", { name: /^Deposits/ }).click();
  await expect(page.locator("tr[data-nw]").filter({ hasText: "Bank FD" })).toBeInViewport();
  // what the page had
  await expect(page.getByLabel("Totals")).toBeVisible();
  await expect(page.getByRole("table", { name: "Assets by class" })).toBeVisible();
  await expect(page.getByRole("table", { name: "Loans" }).getByRole("button", { name: /^Prepay/ })).toBeAttached();
  for (const b of ["Add an entry", "Download CSV", "Delete my net worth data"]) await expect(page.getByRole("button", { name: b }).first()).toBeVisible();
  await sane(page, errors);
});
