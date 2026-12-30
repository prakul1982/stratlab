import { expect, test, type Page } from "@playwright/test";

// feat111: family portfolios. Settings → Family (a member needs the permission box ticked, their PAN shows masked, deleting asks for
// their name), and a page's member switcher: a member's holdings are their own and "Me" is untouched.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const admin = { Authorization: "Bearer admin-token" };
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  return errors;
}

async function clean(request: import("@playwright/test").APIRequestContext) {
  const fam = await (await request.get(`${API}/family`, { headers: admin })).json();
  for (const m of fam.members ?? []) await request.post(`${API}/family/members/${m.id}/delete`, { headers: admin, data: { name: m.name } });
}

test.beforeEach(async ({ request }) => { await clean(request); });
test.afterEach(async ({ request }) => { await clean(request); });

test("Settings → Family: consent first, PAN masked, delete asks for the name", async ({ page, request }) => {
  const errors = await open(page, "/settings#family");
  await expect(page.getByRole("heading", { name: "Family" }).first()).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("family-add").click();
  await page.getByLabel("Name").fill("Asha Rao");
  await page.getByLabel(/PAN/).fill("ABCDE1234F");
  const add = page.getByRole("button", { name: "Add member" });
  await expect(add).toBeDisabled();                                                     // the permission box comes first
  await page.getByTestId("family-consent").getByRole("checkbox").check();
  await add.click();
  const row = page.getByTestId("family-member");
  await expect(row).toContainText("Asha Rao", { timeout: 15_000 });       // (changed on purpose, the overhaul of 29 Dec 2026: the relation, the PAN and the day of the permission are a line each)
  await expect(row).toContainText("Spouse");
  await expect(row).toContainText("XXXXXX234F");
  await expect(row).toContainText("Permission recorded");
  expect(await page.locator("main").innerText()).not.toContain("ABCDE1234F");
  await page.getByRole("button", { name: /Delete Asha Rao/ }).click();
  const del = page.getByRole("button", { name: "Delete Asha Rao", exact: true });
  await expect(del).toBeDisabled();
  await page.getByLabel("Type their name to confirm").fill("asha rao");
  await del.click();
  await expect(page.getByTestId("family-member")).toHaveCount(0, { timeout: 15_000 });
  const left = await (await request.get(`${API}/family`, { headers: admin })).json();
  expect(left.members).toEqual([]);
  expect(errors).toEqual([]);
});

test("the member switcher shows each person's own holdings", async ({ page, request }) => {
  const m = (await (await request.post(`${API}/family/members`, { headers: admin, data: { name: "Ravi", relation: "Sibling", consent: true } })).json()).member;
  await request.put(`${API}/holdings`, { headers: { ...admin, "X-Member": m.id }, data: { changes: [{ op: "set", symbol: "TCS", qty: 3, avg: 3000 }] } });
  const errors = await open(page, "/holdings");
  const pick = page.getByLabel("Whose figures");
  await expect(pick).toBeVisible({ timeout: 30_000 });
  await pick.selectOption({ label: "Ravi (Sibling)" });
  await expect(page.locator("main")).toContainText("TCS", { timeout: 30_000 });
  await expect(page.locator("main")).toContainText("Ravi's own figures");
  await pick.selectOption("family");
  await expect(page.locator("main")).toContainText("read-only total", { timeout: 15_000 });
  await pick.selectOption("me");
  await expect(page.getByText("Ravi's own figures")).toHaveCount(0);
  expect(errors).toEqual([]);
});
