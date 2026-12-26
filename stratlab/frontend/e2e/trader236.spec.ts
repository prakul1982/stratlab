import { expect, test, type Page } from "@playwright/test";

// Release 236, from a trader who came from Streak: a stop StratLab added is said in the builder even after the first test has run, with one
// tap to remove it, and a demerger's note stands beside the verdict's headline.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const admin = { Authorization: "Bearer admin-token" };
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: 4102444800, refresh_token: "r",
  user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const RSI = { name: "RSI dip", tf: "1d", text: "Buy when RSI drops below 30, sell when it goes back above 55.",
  entry: [{ l: { t: "rsi", p: 14 }, op: "lt", r: { t: "num", v: 45 } }], exit: [{ l: { t: "rsi", p: 14 }, op: "gt", r: { t: "num", v: 55 } }],
  risk: { capital: 100000, riskPct: 1, sl: 2, tgt: 0, brokerage: 0, slippage: 0.05 } };
const NOTE = "Adjusted for a demerger: RELIANCE (20 Jul 2023).";

/** The notebook as the server gives it, with, when asked, a demerger inside the test's dates. */
async function open(page: Page, id: string, path: string, note = false) {
  await page.route("**/*", async (r) => {
    const u = new URL(r.request().url());
    if (u.hostname !== "127.0.0.1" && u.hostname !== "localhost") return r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
    if (note && u.pathname === `/notebooks/${id}` && r.request().method() === "GET" && ["fetch", "xhr"].includes(r.request().resourceType())) {
      const res = await r.fetch();
      const nb = await res.json();
      nb.experiments = nb.experiments.map((e: object) => ({ ...e, demerger_note: { tone: "info", text: NOTE } }));
      return r.fulfill({ response: res, json: nb });
    }
    return r.fallback();
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); localStorage.setItem("stratlab.onboarding.v1", "done"); }, session);
  await page.goto(path);
}

const made = async (request: import("@playwright/test").APIRequestContext, name: string) => {
  const nb = await (await request.post(`${API}/notebooks`, { headers: admin, data: { name, strategy: RSI, instrument: "IN:RELIANCE",
    gaps: { mentioned: ["entry", "exit"], usedAI: false } } })).json();
  const run = await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: admin, data: { days: 730 } });
  expect(run.ok(), await run.text()).toBeTruthy();
  return nb.id as string;
};

test("the stop StratLab added is said after a test has run, and one tap removes it", async ({ page, request }, info) => {
  const id = await made(request, `Default stop ${info.project.name}`);
  await open(page, id, `/n/${id}`);
  const said = page.getByTestId("default-stop-note").first();
  await expect(said).toContainText("StratLab added the 2% stop: your idea didn't set one.", { timeout: 30_000 });
  await said.scrollIntoViewIfNeeded();
  if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/stop-${info.project.name}.png` });
  await page.getByTestId("remove-default-stop").first().click();
  await expect(page.getByTestId("default-stop-note")).toHaveCount(0);
  await expect(page.getByText(/close at a 2% stop/)).toHaveCount(0);
});

test("a demerger's note is beside the verdict's headline", async ({ page, request }, info) => {
  const id = await made(request, `Demerger ${info.project.name}`);
  await open(page, id, `/n/${id}/e/1`, true);
  await expect(page.getByRole("region", { name: "The verdict", exact: true }).getByTestId("demerger-note")).toHaveText(NOTE, { timeout: 30_000 });
  if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/demerger-${info.project.name}.png` });
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});
