import { expect, test, type Page } from "@playwright/test";
import { API, open, sane, session, sessionAs } from "./pages-kit";

// follow211, part A: a company followed by email. The button on its page opens a sheet that says what is mailed and how often before anyone
// confirms; Settings lists it and stops it; a visitor's public page leads to the same sheet; Admin has the switch, the cap and counts only;
// the email itself reads at a phone's and a desktop's width, light and dark. Each test signs in as its own fake account per project
// (follow211-N in tests/fake_db.py). Nothing is sent: the fake world has no email service.
const SHOTS = process.env.E2E_SHOTS;
const as = (n: number, phone: boolean) => { const i = n * 2 + (phone ? 1 : 0); return sessionAs(`follow211-${i}`, `u-follow211-${i}`, `follow211${i}@example.com`); };
const PAGE = "/research/IN/TCS";

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

/** The same view in light and dark, for the report (only with E2E_SHOTS). */
async function shoot(page: Page, name: string, phone: boolean, el?: string) {
  if (!SHOTS) return;
  if (phone) await page.setViewportSize({ width: 390, height: 844 });
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(250);
    const path = `${SHOTS}/${name}-${phone ? "390" : "1440"}-${scheme}.png`;
    if (el) await page.locator(el).first().screenshot({ path }); else await page.screenshot({ path });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

test("Follow by email says what it sends before the person confirms, then Settings lists and stops it", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, PAGE, "Tata Consultancy", as(0, phone));
  if (phone) await page.getByTestId("company-more").click({ timeout: 30_000 });      // (changed on purpose, 30 Dec 2026, the company page's redesign: on a phone it is under More)
  const button = page.getByTestId("follow-company");
  await expect(button).toHaveText("Follow by email", { timeout: 30_000 });
  await button.scrollIntoViewIfNeeded();
  await shoot(page, "a-button", phone);
  const posts: string[] = [];
  page.on("request", (r) => { if (r.method() !== "GET" && /\/me\/follows/.test(r.url())) posts.push(r.method()); });
  await button.click();
  const sheet = page.getByRole("dialog", { name: /^Follow Tata Consultancy.* by email\?$/ });
  await expect(sheet.getByTestId("follow-kinds").locator("li")).toHaveCount(5);
  await expect(sheet).toContainText("One email a morning at most, with every company you follow in it. A morning with nothing new sends nothing.");
  await expect(sheet).toContainText("Every email stops it in one click.");
  await expect(sheet).toContainText("Free follows 3 companies, Basic 25, Pro 100. You follow 0 of 3.");
  await expect(sheet).toContainText("@example.com");
  await shoot(page, "a-sheet", phone);
  await sheet.getByRole("button", { name: "Not now" }).click();
  expect(posts, "nothing is followed until Follow is pressed on the sheet").toEqual([]);
  await expect(button).toHaveText("Follow by email");
  await button.click();
  await sheet.getByTestId("follow-confirm").click();
  await expect(button).toHaveText("Following");
  expect(posts).toEqual(["POST"]);
  await button.click();
  await expect(page.getByRole("dialog", { name: /^You follow Tata Consultancy/ })).toContainText("Followed since");
  await shoot(page, "a-following", phone);
  await page.getByRole("dialog").getByRole("link", { name: "Everything you follow" }).click();
  const card = page.getByTestId("follows-card");
  await expect(card.getByRole("group", { name: "Companies you follow" }).first()).toContainText("TCS", { timeout: 20_000 });
  await expect(card).toContainText("1 of 3 on your plan");
  await card.scrollIntoViewIfNeeded();
  if (SHOTS) await page.waitForTimeout(6000);            // the "You follow" message has gone from over the card
  await shoot(page, "a-settings", phone, '[data-testid="follows-card"]');
  // (changed on purpose, the overhaul of 29 Dec 2026: a switch, as Settings' others are) it is the size of theirs, and on a phone Stop sits in the card's corner, beside the name, with no label of its own
  const tick = (name: string) => page.getByRole("switch", { name }).first().locator(".sw").boundingBox();
  const [mine, tips] = [await tick("Email me what they file"), await tick("Tips and reminders")];
  expect([mine!.width, mine!.height]).toEqual([tips!.width, tips!.height]);
  if (phone) {
    const [stop, name] = [await card.getByRole("button", { name: /^Stop following/ }).boundingBox(), await card.getByRole("link", { name: /Tata Consultancy/ }).boundingBox()];
    expect(Math.abs(stop!.y - name!.y), "Stop is on the company's own line").toBeLessThan(30);
    expect(stop!.x).toBeGreaterThan(name!.x + name!.width);
  }
  await card.getByRole("switch", { name: "Email me what they file" }).click();
  await expect(page.getByText("Follow emails are paused. Your list is kept.")).toBeVisible();
  await card.getByRole("button", { name: /^Stop following/ }).click();
  await expect(card).toContainText(/None yet\.?\s*Open a company and press Follow by email/);
  await sane(page, errors);
});

test("at the plan's number the sheet says so and offers no Follow; a stopped company makes room", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const me = as(1, phone);
  for (const s of ["INFY", "RELIANCE", "HDFCBANK"]) {
    const r = await page.request.post(`${API}/me/follows`, { headers: { Authorization: `Bearer ${me.access_token}` }, data: { region: "IN", symbol: s } });
    expect(r.status(), s).toBe(200);
  }
  const over = await page.request.post(`${API}/me/follows`, { headers: { Authorization: `Bearer ${me.access_token}` }, data: { region: "IN", symbol: "TCS" } });
  expect(over.status()).toBe(402);
  const errors = await open(page, PAGE, "Tata Consultancy", me);
  if (phone) await page.getByTestId("company-more").click({ timeout: 30_000 });
  await page.getByTestId("follow-company").click({ timeout: 30_000 });
  const sheet = page.getByTestId("follow-sheet");
  await expect(sheet).toContainText("You already follow 3 companies, the most your plan mails about");
  await expect(sheet).toContainText("Basic follows up to 25");
  await expect(sheet.getByTestId("follow-confirm")).toHaveCount(0);
  await shoot(page, "a-limit", phone);
  await sane(page, errors);
});

test("a visitor's public page leads to sign-in, and back to the sheet", async ({ page, browser }, info) => {
  const phone = info.project.name === "phone";
  const html = await (await page.request.get(`${API}/stocks/in/TCS`)).text();
  const href = /data-follow><a href="([^"]+)"/.exec(html)?.[1].replace(/&amp;/g, "&") ?? "";
  expect(href).toMatch(/\/research\/IN\/TCS\?follow=1/);
  const path = new URL(href).pathname + new URL(href).search;
  // signed out: the page that asks to sign in stands at that address, so the sign-in comes back to it
  const out = await browser.newContext();
  const guest = await out.newPage();
  await guest.goto(path);
  await expect(guest.getByRole("heading", { name: /Sign in to see/ })).toBeVisible({ timeout: 30_000 });
  expect(new URL(guest.url()).search).toContain("follow=1");
  await out.close();
  const errors = await open(page, path, "Tata Consultancy", as(2, phone));
  await expect(page.getByTestId("follow-sheet")).toBeVisible({ timeout: 30_000 });
  expect(new URL(page.url()).search, "the address is the company's own again").not.toContain("follow");
  await sane(page, errors);
});

test("Admin has the switch, the cap and counts, and nobody's list", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, "/admin/posts/follows", "Follow emails", session);
  const panel = page.getByTestId("admin-follows");
  await expect(panel.getByText("People following")).toBeVisible({ timeout: 30_000 });
  await expect(panel.getByLabel("Emails a day, whole site")).toHaveValue("150");
  await expect(panel).not.toContainText("@example.com");
  await panel.scrollIntoViewIfNeeded();
  await shoot(page, "a-admin", phone, '[data-testid="admin-follows"]');
  await sane(page, errors);
});

test("the email reads at a phone's and a desktop's width, light and dark", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "one project sets both widths");
  const r = await page.request.get(`${API}/admin/email-previews/lifecycle_company_follow`, { headers: { Authorization: `Bearer ${session.access_token}` } });
  const mail = await r.json() as { html: string; subject: string };
  expect(mail.subject).toBe("New filings from 2 companies you follow");
  for (const [w, tag] of [[390, "390"], [648, "600"]] as const) {
    await page.setViewportSize({ width: w, height: 900 });
    for (const scheme of ["light", "dark"] as const) {
      await page.emulateMedia({ colorScheme: scheme });
      await page.setContent(mail.html);
      await expect(page.getByRole("link", { name: "Stop emails about TCS" })).toBeVisible();
      await expect(page.getByRole("link", { name: "Stop all follow emails" })).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth), `${tag} scrolls sideways`).toBeLessThanOrEqual(w);
      if (SHOTS) await page.screenshot({ path: `${SHOTS}/a-mail-${tag}-${scheme}.png`, fullPage: true });
    }
  }
});
