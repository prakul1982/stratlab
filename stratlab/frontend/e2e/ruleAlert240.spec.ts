import { expect, test, type Page } from "@playwright/test";

// Release 240: "Alert me" on a notebook: a message when its own rules are met at a day's close, listed with the other alerts.
// With E2E_SHOTS=<folder> it also saves pictures.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.E2E_SHOTS;

async function open(page: Page, who: string, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((t) => {
    localStorage.setItem("sb-demo-auth-token", JSON.stringify({ access_token: t, token_type: "bearer", expires_in: 86400, expires_at: 4102444800, refresh_token: "r",
      user: { id: `u-${t}`, aud: "authenticated", email: `${t}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } }));
    localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab.onboarding.v1", "done");
  }, who);
  await page.goto(path);
  return errors;
}
const snap = async (page: Page, info: { project: { name: string } }, name: string) => { if (SHOTS) { await page.waitForTimeout(400); await page.screenshot({ path: `${SHOTS}/${info.project.name}-${name}.png` }); } };

test("an alert on a notebook's own rules: set, seen on the Alerts page, said when the rules change, turned off", async ({ page, request }, info) => {
  test.setTimeout(120_000);
  const who = `export-${info.project.name === "phone" ? 1 : 2}`, h = { Authorization: `Bearer ${who}` };
  const hits = await (await request.get(`${API}/instruments/search?q=RELIANCE&market=IN`, { headers: h })).json();
  const iid = hits.find((x: { symbol: string; fno?: boolean }) => x.symbol === "RELIANCE" && !x.fno).id;
  const rules = { name: "Above its 50-day average", tf: "1d", side: "long", entry: [{ l: { t: "price" }, op: "xa", r: { t: "sma", p: 50 } }],
    exit: [{ l: { t: "price" }, op: "xb", r: { t: "sma", p: 50 } }], risk: { capital: 100000, sl: 0, tgt: 0, brokerage: 20, slippage: 0.05 } };
  const nb = await (await request.post(`${API}/notebooks`, { headers: h, data: { name: "Above its 50-day average", strategy: rules, instrument: iid } })).json();
  const errors = await open(page, who, `/n/${nb.id}`);
  const button = page.getByTestId("rule-alert");
  await expect(button).toHaveText("Alert me", { timeout: 30_000 });
  await button.click();
  const box = page.getByTestId("rule-alert-box");
  await expect(box).toContainText("on RELIANCE");
  await expect(box.getByLabel("What to watch")).toHaveValue("either");
  await snap(page, info, "alert-new");
  await box.getByRole("button", { name: "Set alert" }).click();
  await expect(page.getByText(/Alert set\. Next check: after the close on/)).toBeVisible({ timeout: 20_000 });
  await expect(button).toHaveText("Alert on");

  // on the Alerts page: counted, each rule as it reads, and its button opens the notebook
  await page.goto("/alerts");
  const row = page.locator(".alert-row").filter({ hasText: "RELIANCE" });
  await expect(row).toContainText('The buy or sell rule of "Above its 50-day average"', { timeout: 20_000 });
  await expect(row).toContainText("Buy when Price crosses above SMA 50");
  await expect(row.getByRole("button", { name: /Edit/ })).toHaveCount(0);
  await snap(page, info, "alerts-page");
  await row.getByRole("link", { name: "Open the notebook of the alert on RELIANCE" }).click();
  await expect(page).toHaveURL(new RegExp(`/n/${nb.id}$`));

  // the rules change: the box says it still watches the earlier ones until it is told to use these
  await request.put(`${API}/notebooks/${nb.id}`, { headers: h, data: { strategy: { ...rules, exit: [] } } });
  await page.reload();
  await expect(button).toHaveText("Alert on", { timeout: 30_000 });
  await button.click();
  await expect(box).toContainText("The rules here have changed since you set this alert");
  await snap(page, info, "alert-changed");
  await box.getByRole("button", { name: "Use these rules" }).click();
  await expect(box).toHaveCount(0);
  await button.click();
  await expect(box).not.toContainText("have changed");
  await box.getByRole("button", { name: "Turn off" }).click();
  await expect(button).toHaveText("Alert me");
  expect((await (await request.get(`${API}/alerts`, { headers: h })).json()).count).toBe(0);
  expect(errors).toEqual([]);
});
