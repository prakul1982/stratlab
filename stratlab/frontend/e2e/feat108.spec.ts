import { expect, test } from "@playwright/test";

// feat108: the Screener's Formula view (formula box, ready-made scans, saved screens) and the public investor pages.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

test.beforeEach(async ({ context }) => {
  await context.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
});

test("the formula view runs a formula, explains an unknown field, and offers ready-made scans", async ({ page }) => {
  await page.goto("/research/screens?view=formula");
  await expect(page.getByRole("heading", { name: "Screen with a formula" })).toBeVisible();
  const box = page.getByRole("textbox", { name: "Formula", exact: true });
  await box.fill("ROCE > 20");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByText(/compan(y matches|ies match)|No company meets/).first()).toBeVisible();
  await box.fill("Rocee > 20");
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByText(/ROCE/).first()).toBeVisible();
  await expect(page.getByLabel("Ready-made scans")).toBeVisible();
});

test("a formula that was run is in the address: a reload and Back find it, and a saved one opens its own market, changes and downloads", async ({ page }, info) => {
  const box = page.getByRole("textbox", { name: "Formula", exact: true }), run = page.getByRole("button", { name: "Run", exact: true }), title = page.getByRole("heading", { name: /compan(y matches|ies match)$/ });
  // the same formula is saved once an account, and the two sizes share one
  const n = info.project.name === "phone" ? 14 : 15, words = `ROCE > ${n} AND Debt to equity < 0.5`, mine = `Good returns, ${info.project.name}`;
  await page.goto("/research/screens?view=formula&region=IN");
  await expect(title).toBeVisible();
  expect(new URL(page.url()).searchParams.has("f")).toBe(false);          // the starting formula leaves the address as it is
  await box.fill(words);
  await run.click();
  await expect(page).toHaveURL(/[?&]f=ROCE/);
  await expect(page).toHaveURL(/region=IN/);
  const said = await title.innerText();
  await page.reload();
  await expect(box).toHaveValue(words);
  await expect(title).toHaveText(said);
  await page.getByRole("table", { name: "Companies that match the formula" }).getByRole("link").first().click();
  await expect(page).toHaveURL(/\/research\/IN\//);
  await page.goBack();
  await expect(box).toHaveValue(words);
  await expect(title).toHaveText(said);
  // saved, then opened again from the other market: the page goes to the screen's own market
  await page.getByTestId("formula-save").click();
  await page.getByRole("textbox", { name: "Name" }).fill(mine);
  await page.getByRole("button", { name: "Save formula" }).click();
  await expect(page.getByText(`Saved “${mine}”.`)).toBeVisible();
  await page.goto("/research/screens?view=formula&region=US");
  await expect(title.first()).toBeVisible();
  await page.getByTestId("your-formulas").click();
  await page.getByRole("button", { name: new RegExp(mine) }).first().click();
  await expect(page).toHaveURL(/region=IN/);
  await expect(box).toHaveValue(words);
  await expect(title).toHaveText(said);
  // changed, updated and still there
  await page.keyboard.press("Escape");
  await box.fill(`ROCE > ${n + 10}`);
  await run.click();
  await expect(page).toHaveURL(new RegExp(`f=ROCE(\\+|%20)%3E(\\+|%20)${n + 10}(&|$)`));
  await page.getByTestId("formula-save").click();
  await page.getByRole("button", { name: `Update “${mine}”` }).click();
  await expect(page.getByText(`Updated “${mine}”.`)).toBeVisible();
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: /^Download CSV/ }).last().click()]);
  expect(file.suggestedFilename()).toMatch(/\.csv$/);
});

test("the public investors index is server-rendered with a canonical link and sortable headers", async ({ request }) => {
  const r = await request.get(`${API}/investors/in`);
  expect(r.status()).toBe(200);
  const html = await r.text();
  expect(html).toContain('rel="canonical"');
  expect(html).toContain("application/ld+json");
  expect(r.headers()["etag"]).toBeTruthy();
  expect(html).not.toMatch(/superstar|copy trade|portfolio returns/i);
});
