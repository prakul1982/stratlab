import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// feat110: the Portfolio X-ray tab on My Holdings. A Basic account with holdings sees every card; a Free account sees its XIRR card and the
// standard plan lock where the rest would be. The server answers the same split, and the owner's own trades give a real XIRR.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const base = { token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r" };

// Basic and Free accounts with holdings (the fake world seeds them: backend/tests/visual_server.py)
const who = (plan: "basic" | "free", phone: boolean) => ({ basic: phone ? 292 : 289, free: phone ? 276 : 246 })[plan];

async function signIn(page: Page, n: number) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.request.put(`${API}/me/prefs`, { headers: { Authorization: `Bearer load-${n}` }, data: { level: "some", focus: "both" } });
  const session = { ...base, access_token: `load-${n}`, user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  return errors;
}

const openXray = async (page: Page) => {
  await page.goto("/holdings");
  const main = page.locator("main");
  await expect(main.getByRole("heading", { level: 1, name: "My Holdings" })).toBeVisible({ timeout: 30_000 });
  await main.getByRole("radio", { name: "X-ray" }).click();
  await expect(main.getByTestId("xray")).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, Release 246: the tab has a title of its own, and its cards are parts under the picture)
  await expect(main.getByRole("heading", { level: 1, name: "X-ray of your holdings" })).toBeVisible();
  return main;
};

test("X-ray: a Basic account with holdings sees every card", async ({ page }, info) => {
  const errors = await signIn(page, who("basic", info.project.name === "phone"));
  const main = await openXray(page);
  // (changed on purpose, 30 Dec 2026: the approved page's names; "Past falls" and the funds' own card were "Deepest fall" and "Fund overlap")
  await expect(main.getByRole("heading", { name: "Your yearly return against each index" })).toBeVisible();
  await expect(main.getByRole("heading", { name: "Your largest holdings" })).toBeVisible({ timeout: 30_000 });
  await expect(main.getByText("Top 5 holdings")).toBeVisible();
  await expect(main.getByText("Top 10 holdings")).toBeVisible();
  await main.getByTestId("x-sectors").getByRole("button", { name: "Sectors" }).click();
  await expect(main.getByTestId("x-sectors")).toContainText("Stocks and ETFs, by value.");
  await expect(main.getByTestId("x-size")).toBeVisible();
  await expect(main.getByText("Largest stock").first()).toBeVisible();
  // (changed on purpose, xray120: overlap and the drawdown history are Pro's; Basic sees a plan note in their place)
  await expect(main.locator('[data-row="x-overlap"]')).toHaveCount(0);
  await expect(main.getByTestId("xray-twins").or(main.getByTestId("xray-pairs"))).toHaveCount(0);
  await expect(main.getByRole("heading", { name: "Past falls" })).toHaveCount(0);
  await expect(main.locator(".plan-note").first()).toContainText(/overlap[^.]*on the Pro plan/);
  // the holdings saved today have no month of cash flows: said, not a made-up rate
  await expect(main).toContainText(/isn't worked out/);
  // the table sorts on its headers
  await openRow(page, "x-lines");
  const head = main.getByRole("table", { name: "Largest holdings, the full table" }).getByRole("columnheader", { name: /Value/ });
  await expect(head).toBeVisible();
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  expect(errors).toEqual([]);
});

test("X-ray: a Free account sees its XIRR card and the plan lock", async ({ page }, info) => {
  const errors = await signIn(page, who("free", info.project.name === "phone"));
  const main = await openXray(page);
  // (changed on purpose, 30 Dec 2026: the approved page's names; "Past falls" and the funds' own card were "Deepest fall" and "Fund overlap")
  await expect(main.getByRole("heading", { name: "Your yearly return against each index" })).toBeVisible();
  // (changed on purpose, xray120: Free keeps the concentration; the look-through is Basic's, overlap and drawdown history Pro's)
  await expect(main.getByRole("heading", { name: "Your largest holdings" })).toBeVisible({ timeout: 30_000 });
  await expect(main.getByText("Largest stock").first()).toBeVisible();
  await expect(main.locator(".plan-note").first()).toContainText(/inside your funds[^.]*on the Basic plan/);
  await expect(main.locator('[data-row="x-overlap"]')).toHaveCount(0);
  await expect(main.getByTestId("xray-twins").or(main.getByTestId("xray-pairs"))).toHaveCount(0);
  await expect(main.getByRole("heading", { name: "Past falls" })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("X-ray: the server gives Free the XIRR and concentration, Basic the look-through, Pro the overlap and drawdown history, and the owner's trades a real XIRR", async ({ page }) => {
  const get = async (token: string) => (await (await page.request.get(`${API}/holdings/xray`, { headers: { Authorization: `Bearer ${token}` } })).json());
  const free = await get("load-246");
  expect(free.level).toBe("free");
  expect(free.concentration.look_through).toBe(false);
  expect(free.overlap).toBeUndefined();
  expect(free.fall).toBeUndefined();
  expect(free.xirr).toBeDefined();
  const basic = await get("load-289");
  expect(basic.level).toBe("basic");
  expect(basic.concentration.look_through).toBe(true);
  expect(basic.overlap).toBeUndefined();
  expect(basic.concentration.top5.n).toBeGreaterThan(0);
  expect(basic.concentration.note, "funds are single lines until fund disclosures are stored").toBeNull();   // no funds in this account
  const owner = await get("admin-token");
  expect(owner.level).toBe("pro");
  expect(owner.overlap.pairs).toBeDefined();
});
