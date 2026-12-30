import { expect, test, type Page } from "@playwright/test";
import { sessionAs } from "./pages-kit";

// Lane auto105 (owner, 2 Dec: "customers now", "i dont have time to do it manually") on the fake world: a visitor's guest test says what a free
// account gives and carries the pick through the sign-in; the new account's /new saves it as a notebook; a shared verdict previews as a card
// the server draws, its link opens the free try and says it came from a share; the share sheet offers WhatsApp and X; the Invite page states
// the invite bonus; Admin shows the growth loops with both switches off. Each test signs in as its own Free account (tests/fake_db.py auto105-*).
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const EMA = { name: "auto105 EMA", tf: "1d", entry: [{ l: { t: "ema", p: 20 }, op: "xa", r: { t: "ema", p: 50 } }],
  exit: [{ l: { t: "ema", p: 20 }, op: "xb", r: { t: "ema", p: 50 } }], risk: { capital: 10000, sl: 0, tgt: 0, brokerage: 0, slippage: 0.05 } };

function who(info: { project: { name: string }; repeatEachIndex: number }, slot: number) {
  const i = (info.project.name === "phone" ? 12 : 0) + slot;
  return { token: `auto105-${i}`, id: `u-auto105-${i}`, session: sessionAs(`auto105-${i}`, `u-auto105-${i}`, `auto105${i}@example.com`) };
}

async function signedIn(page: Page, s: ReturnType<typeof sessionAs>) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((x) => {
    localStorage.setItem("sb-demo-auth-token", JSON.stringify(x));
    localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab.onboarding.v1", "done");
  }, s);
  return errors;
}

test("loop 1: the guest's next step names what a free account gives, and the pick goes along through the sign-in", async ({ page }) => {
  await page.route((u) => !["127.0.0.1", "localhost"].includes(u.hostname), (r) => r.fulfill({ status: 200, body: "<p>sign-in</p>", contentType: "text/html" }));
  await page.goto("/new?from=share");
  const tool = page.getByTestId("gate-try").getByTestId("guest-try");
  await expect(tool).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, Release 107: /new's try-out is the compact one: the rule in plain words, the stock in a list, one Run button)
  await tool.getByRole("radio", { name: "Fast average crosses the slow one" }).click();
  await tool.getByLabel("Stock").selectOption("CRYPTO:BTC-USD");
  await tool.getByRole("button", { name: "Run", exact: true }).click();
  const next = page.getByTestId("guest-next");
  await expect(next).toBeVisible({ timeout: 60_000 });
  await expect(next).toContainText("Save this test and try your own rule: free account, 5 backtests a month");
  await expect(next).toContainText("This test is saved to your account once you sign in. No card.");
  await next.getByRole("button", { name: "Sign up free with Google" }).click();
  await page.waitForURL((u) => !["127.0.0.1", "localhost"].includes(u.hostname), { timeout: 15_000 }).catch(() => undefined);
  await page.goto("/privacy");
  const kept = await page.evaluate(() => JSON.parse(localStorage.getItem("stratlab.next") || "{}").to);
  expect(kept).toBe("/new?guest=ema&inst=CRYPTO%3ABTC-USD");
  // the visit came from a shared link first: that stays its source, not overwritten by the guest test
  expect(await page.evaluate(() => JSON.parse(localStorage.getItem("stratlab.from") || "{}").v)).toBe("share");
});

test("loop 1: after sign-in, /new saves the guest's test as a notebook with its result and opens it, once", async ({ page, request }, info) => {
  const me = who(info, 0);
  const errors = await signedIn(page, me.session);
  await page.goto("/new?guest=ema&inst=CRYPTO%3ABTC-USD");
  await page.waitForURL(/\/n\/[^/]+$/, { timeout: 60_000 });
  await expect(page.getByText(/Saved your test as "20\/50 EMA cross · BTC\/USD/)).toBeVisible({ timeout: 15_000 });
  const list = await (await request.get(`${API}/notebooks`, { headers: { Authorization: `Bearer ${me.token}` } })).json();
  const rows = Array.isArray(list) ? list : list.notebooks ?? [];
  expect(rows.filter((n: { name: string }) => n.name.startsWith("20/50 EMA cross · BTC/USD")).length).toBe(1);
  // a second time (a reload of the kept address): said, nothing saved twice
  await page.goto("/new?guest=ema&inst=CRYPTO%3ABTC-USD");
  await expect(page.getByText("already saved in your notebooks")).toBeVisible({ timeout: 30_000 });
  await expect(page).toHaveURL(/\/new$/);
  expect(errors).toEqual([]);
});

test("loop 2: a shared verdict previews as a card the server draws, and its way in is the free try, said to come from a share", async ({ page, request }, info) => {
  const me = who(info, 1);
  const auth = { Authorization: `Bearer ${me.token}` };
  const nb = await (await request.post(`${API}/notebooks`, { headers: auth, data: { name: `auto105 share ${info.project.name}`, strategy: EMA, instrument: "CRYPTO:BTC-USD" } })).json();
  expect((await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: auth, data: { days: 730 } })).ok()).toBeTruthy();
  const token = (await (await request.post(`${API}/notebooks/${nb.id}/experiments/1/share`, { headers: auth, data: {} })).json()).token as string;
  const preview = await (await request.get(`${API}/v/${token}?from=share`, { headers: { "user-agent": "facebookexternalhit/1.1" } })).text();
  expect(preview).toContain(`/v/${token}.png"`);
  expect(preview).toContain(`/verdict/${token}?from=share`);
  const img = await request.get(`${API}/v/${token}.png`);
  expect(img.status()).toBe(200);
  expect(img.headers()["content-type"]).toBe("image/png");
  await page.goto(`/verdict/${token}?from=share`);
  const cta = page.getByRole("link", { name: "Test your own idea free" }).last();
  await expect(cta).toHaveAttribute("href", "/new?from=share", { timeout: 30_000 });
  expect(await page.evaluate(() => JSON.parse(localStorage.getItem("stratlab.from") || "{}").v)).toBe("share");
  await cta.click();
  await expect(page.getByTestId("gate-try")).toBeVisible({ timeout: 30_000 });
});

test("loop 2: the verdict's public link shares to WhatsApp and X, the link carrying ?from=share", async ({ page, request }, info) => {
  const me = who(info, 2);
  const auth = { Authorization: `Bearer ${me.token}` };
  const nb = await (await request.post(`${API}/notebooks`, { headers: auth, data: { name: `auto105 sheet ${info.project.name}`, strategy: EMA, instrument: "CRYPTO:BTC-USD" } })).json();
  expect((await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: auth, data: { days: 730 } })).ok()).toBeTruthy();
  const token = (await (await request.post(`${API}/notebooks/${nb.id}/experiments/1/share`, { headers: auth, data: {} })).json()).token as string;
  const errors = await signedIn(page, me.session);
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]).catch(() => undefined);
  await page.goto(`/n/${nb.id}/e/1`);
  await page.getByTestId("public-link-share").click({ timeout: 30_000 });
  const sheet = page.getByTestId("share-sheet");
  await expect(sheet).toBeVisible();
  await expect(page.getByTestId("share-url")).toHaveValue(new RegExp(`/v/${token}\\?from=share$`));
  const wa = decodeURIComponent((await page.getByTestId("share-whatsapp").getAttribute("href")) ?? "");
  expect(wa).toMatch(new RegExp(`^https://wa\\.me/\\?text=.+/v/${token}\\?from=share$`));
  const x = new URL((await page.getByTestId("share-x").getAttribute("href")) ?? "");
  expect(x.hostname).toBe("x.com");
  expect(x.searchParams.get("url")).toMatch(new RegExp(`/v/${token}\\?from=share$`));
  expect(errors).toEqual([]);
});

test("loop 3: the Invite page states the invite bonus and this month's count", async ({ page }, info) => {
  const me = who(info, 3);
  await signedIn(page, me.session);
  await page.goto("/invite");
  await expect(page.getByTestId("invite-bonus-line")).toContainText("You both get 5 more backtests that month, for up to 5 friends a month.", { timeout: 30_000 });
  // (changed on purpose, 30 Dec 2026, Invite friends as approved: the counts are boxes)
  await expect(page.getByTestId("earned-bonus")).toContainText("Extra backtests, this month");
  await expect(page.getByTestId("earned-ran")).toContainText("0 of 5");
});

test("4 and 5: Admin → Growth and sign-up emails shows the growth loops with both switches off until the owner turns them on", async ({ page }) => {
  await signedIn(page, sessionAs("admin-token", "u-admin", "owner@example.com"));
  await page.goto("/admin/posts/signup");
  const panel = page.getByTestId("admin-growth");
  await expect(panel).toBeVisible({ timeout: 30_000 });
  await expect(panel.getByTestId("growth-flag-emails")).toContainText("Off");
  await expect(panel.getByTestId("growth-flag-weekly_index")).toContainText("Off");
  await expect(panel).toContainText("Visits from shared links, last 30 days (people)");
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll).toBeLessThanOrEqual(width + 1);
});

test("Plans: what the same coverage costs from separate tools, each price with its source and date", async ({ page }, info) => {
  const me = who(info, 4);
  const errors = await signedIn(page, me.session);
  await page.goto("/plans");
  const card = page.getByTestId("separate-tools");
  await expect(card).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("separate-total")).toHaveText("₹23,088 to ₹26,316 a year");
  await expect(card.getByRole("link", { name: /screener\.in\/premium/ })).toHaveAttribute("href", "https://www.screener.in/premium/");
  await expect(card).toContainText("as of 25 Oct 2026");
  await expect(card).toContainText("StratLab doesn't do everything each one does");
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll).toBeLessThanOrEqual(width + 1);
  expect(errors).toEqual([]);
});

test("the Pro trial: days left in Account and the sidebar chip, with an honest prompt", async ({ page }, info) => {
  const me = who(info, 5);
  await signedIn(page, me.session);
  const until = new Date(Date.now() + 5 * 86_400_000 - 3_600_000).toISOString();
  // the fake world's accounts are older than the trial: this one's /me answer is given a running trial, as the server sends it
  await page.route((u) => u.pathname === "/me", async (r) => {
    const res = await r.fetch();
    const body = await res.json();
    await r.fulfill({ response: res, json: { ...body, plan: "pro", pro_trial: { until, days_left: 5, days: 7 } } });
  });
  await page.goto("/account");
  await expect(page.getByTestId("trial-prompt")).toContainText("Your Pro trial ends on", { timeout: 30_000 });
  await expect(page.getByTestId("trial-prompt")).toContainText("everything you made stays");
  await expect(page.locator("#plan")).toContainText("Pro trial: 5 days left");
  if (info.project.name !== "phone") await expect(page.getByTestId("plan-chip").first()).toHaveText("Pro trial · 5d");
});

test("LIVE20B-010: who makes StratLab is hidden until Admin has a name, then shows on the landing page and About", async ({ page, request }) => {
  const admin = { Authorization: "Bearer admin-token" };
  await page.goto("/about");
  await expect(page.getByRole("heading", { level: 1, name: "About" })).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(1500);
  await expect(page.getByTestId("maker")).toHaveCount(0);
  try {
    expect((await request.put(`${API}/admin/maker`, { headers: admin, data: { name: "Test Maker", background: "Builds StratLab." } })).ok()).toBeTruthy();
    await page.goto("/about");
    const block = page.getByTestId("maker");
    await expect(block).toBeVisible({ timeout: 30_000 });
    await expect(block.getByRole("heading", { name: "Who makes StratLab" })).toBeVisible();
    await expect(page.getByTestId("maker-name")).toHaveText("Test Maker");
    await expect(block.getByRole("link", { name: "support@stratlab.studio" })).toHaveAttribute("href", "mailto:support@stratlab.studio");
    await page.goto("/");
    await page.getByTestId("maker-slot").scrollIntoViewIfNeeded();   // (changed on purpose, rel105: the block loads as a visitor nears it, for the landing's budget)
    await expect(page.getByTestId("maker")).toBeVisible({ timeout: 30_000 });
  } finally {
    await request.put(`${API}/admin/maker`, { headers: admin, data: { name: "" } });          // hidden again for every other spec
  }
});

test("LIVE20B-001/003: a strategy page leads with its verdict; Plans opens on Yearly with the founding badge while the offer runs", async ({ page }, info) => {
  await page.goto("/library");
  await expect(page.getByTestId("lib-frame")).toHaveText("Most rules don't beat buy and hold. StratLab shows you which, before you risk money.", { timeout: 30_000 });
  await page.getByRole("link", { name: /^Open the verdict/ }).first().click();
  await expect(page.getByTestId("lib-headline")).toHaveText(/^(Held up: all 4 checks passed|\d of 4 checks run, (all|\d) passed|\d of \d checks passed)( · [+−]?[\d,.]+% after costs \(buy and hold [+−]?[\d,.]+%\))?$/, { timeout: 30_000 });
  // Plans with the founding offer running (the fake world has no Razorpay plans, so the offer is given in the answer, as the server sends it)
  const me = who(info, 6);
  await signedIn(page, me.session);
  const F = { open: true, until: "2026-12-31T18:29:00+00:00", seats: 100, left: 97, prices: { basic: 4999, pro: 14999 }, was: { basic: 4999, pro: 19999 },
    deadline: "31 Dec 2026, 11:59 pm IST", line: "Founding-member prices for the first 100 members.", note: { basic: "n", pro: "n" }, year: { basic: "y", pro: "y" },
    short: "31 Dec", card: { basic: "", pro: "Founding price until 31 Dec, kept on renewal" },
    places: "97 of 100 places left", badge: "Pro: save 37% · founding price ends 31 Dec", regular: "Pro is ₹19,999 a year after 31 Dec 2026. Basic is ₹4,999 a year, before and after.",
    inr_only: "The founding-member prices are in rupees only; US dollar prices don't change." };
  for (const path of ["/me", "/pricing"]) {
    await page.route((u) => u.pathname === path, async (r) => {
      const res = await r.fetch();
      const body = await res.json();
      await r.fulfill({ response: res, json: { ...body, billing_enabled: true, yearly_enabled: true, offer: { ...(body.offer ?? {}), mode: "paid", payments: true, yearly: true, founding: F } } });
    });
  }
  await page.goto("/plans");
  await expect(page.getByTestId("founding-badge")).toHaveText("Pro: save 37% · founding price ends 31 Dec", { timeout: 30_000 });
  await expect(page.getByRole("radio", { name: /Yearly/ }).first()).toHaveAttribute("aria-checked", "true");
  await expect(page.getByText("Founding-member prices for the first 100 members. 97 of 100 places left.")).toBeVisible();
  await expect(page.getByTestId("founding-pro")).toHaveText("Founding price until 31 Dec, kept on renewal");
  await expect(page.getByTestId("regular-yearly")).toHaveText("Pro is ₹19,999 a year after 31 Dec 2026. Basic is ₹4,999 a year, before and after.");
  // a /me or /pricing refetch still in flight when the test ends must not fail it as the page closes
  await page.unrouteAll({ behavior: "ignoreErrors" });
});
