import { expect, test, type Page } from "@playwright/test";
import { API, open, sane, session, sessionAs } from "./pages-kit";

// follow211, part B: one company's deck for ₹99. The offer stands beside the plans where a company deck is locked or used up, says what it
// buys, and opens that company once it is paid, whether the page, the webhook or the next visit is first to say so. The fake world has payments off, so the offer is switched on for these
// pages only, and Razorpay is a stand-in behind two addresses of the test server (tests/visual_server.py deck_pass_desk): the check before
// the order (the real engine draws the four files), the order, Checkout's answer and the grant are the app's own code. Nothing is paid.
const SHOTS = process.env.E2E_SHOTS;
const DEEP = "/research/IN/TATASTEEL?view=analysis";      // (changed on purpose, rel219: the deep dive is the company page\'s Full analysis)
const acct = (n: number) => sessionAs(`follow211-${n}`, `u-follow211-${n}`, `follow211${n}@example.com`);

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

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

/** Payments on for this page: the offer in /pricing, the order sent to the stand-in, and Checkout answered as paid (or shut) by the test. */
async function selling(page: Page, how: "page" | "webhook" | "closed tab" | "shut" = "page") {
  await page.route(`${API}/pricing`, async (r) => {
    const res = await r.fetch();
    await r.fulfill({ response: res, json: { ...(await res.json()), deck_pass: { price: 99, currency: "INR", days: 30 }, invoice: { gst: true } } });
  });
  await page.route(`${API}/billing/deck-pass/order`, (r) => r.continue({ url: `${API}/__e2e/deck-pass/order` }));
  await page.addInitScript(({ api, how }) => {
    (window as unknown as { Razorpay: unknown }).Razorpay = class {
      constructor(private o: { order_id: string; amount: number; handler: (r: unknown) => void; modal: { ondismiss: () => void } }) {}
      on() { /* payment.failed isn't fired here */ }
      open() {
        (window as unknown as { __asked: number }).__asked = this.o.amount;
        if (how === "shut") { setTimeout(() => this.o.modal.ondismiss(), 50); return; }
        // "page": no webhook ever comes, Checkout's answer opens it; "webhook": it was first; "closed tab": paid, and neither reached the server
        void fetch(`${api}/__e2e/deck-pass/pay/${this.o.order_id}${how === "webhook" ? "?webhook=1" : ""}`, { method: "POST" }).then((r) => r.json()).then((answer) => {
          (window as unknown as { __paid: boolean }).__paid = true;
          if (how !== "closed tab") this.o.handler(answer);
        });
      }
    };
  }, { api: API, how });
}

/** The company's files are on its page, with nothing to press first (changed on purpose, Release 231). */
const files = (page: Page) => expect(page.getByTestId("company-downloads")).toBeVisible({ timeout: 30_000 });

test("a locked deck offers this one company beside the plans, and it opens with no webhook at all (on the phone, with the webhook first)", async ({ page }, info) => {
  test.setTimeout(240_000);
  const phone = info.project.name === "phone";
  await selling(page, phone ? "webhook" : "page");
  const errors = await open(page, DEEP, "The whole analysis, chart by chart", acct(phone ? 9 : 8));
  await expect(page.getByTestId("company-web-locked")).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("deck-pass-open").click();
  const box = page.getByRole("dialog", { name: /slide deck$/ });
  await expect(box.getByRole("link", { name: "See plans" })).toBeVisible();
  await expect(box.getByTestId("deck-pass-price")).toHaveText(/^₹99 once \(about \$\d+\), GST included$/);
  await expect(box).toContainText("for 30 days");
  await expect(box).toContainText("Once you download a file it isn't refunded; before that, in full if you ask within 7 days");
  // the plans stand first, this one company after them, and nothing hurries anyone
  const [plans, buy] = await Promise.all([box.getByRole("link", { name: "See plans" }).boundingBox(), box.getByTestId("deck-pass-buy").boundingBox()]);
  expect(plans!.y).toBeLessThan(buy!.y);
  expect(await box.innerText()).not.toMatch(/hurry|limited time|only today|last chance|offer ends/i);
  await shoot(page, "b-lock", phone);
  await box.getByTestId("deck-pass-buy").click();
  await expect(page.getByTestId("deck-pass-held")).toContainText("Bought: yours until", { timeout: 200_000 });
  expect(await page.evaluate(() => (window as unknown as { __asked: number }).__asked), "the amount is the server's").toBe(9900);
  await expect(box).toHaveCount(0);
  await files(page);
  for (const b of ["Slides (PowerPoint)", "Slides (PDF)", "Excel model"]) await expect(page.getByRole("button", { name: b })).toBeVisible();
  await expect(page.getByTestId("deck-pass-open")).toHaveCount(0);
  if (SHOTS) await page.waitForTimeout(6000);
  await shoot(page, "b-bought", phone);
  const [file] = await Promise.all([page.waitForEvent("download", { timeout: 60_000 }), page.getByRole("button", { name: "Slides (PDF)" }).click()]);
  expect(file.suggestedFilename()).toMatch(/\.pdf$/);
  // the company's own page now holds the full analysis; another company's stays locked
  await page.goto("/research/IN/TATASTEEL?view=analysis");      // (changed on purpose, R211: the full analysis has its own view)
  await expect(page.getByTestId("company-web")).toBeVisible({ timeout: 60_000 });
  if (SHOTS) { await page.waitForTimeout(1500); await page.getByTestId("company-web").evaluate((el) => el.scrollIntoView({ block: "start" })); }
  await shoot(page, "b-bought-page", phone);
  await page.goto("/research/IN/TCS/deep");
  await expect(page.getByTestId("company-web-locked").or(page.getByTestId("deck-pass-card")).first()).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
});

test("a tab closed right after paying: the deck opens on the next visit, asked for once", async ({ page }, info) => {
  test.setTimeout(240_000);
  const phone = info.project.name === "phone";
  await selling(page, "closed tab");
  const errors = await open(page, DEEP, "The whole analysis, chart by chart", acct(phone ? 15 : 14));
  await page.getByTestId("deck-pass-open").click({ timeout: 30_000 });
  await page.getByTestId("deck-pass-buy").click();
  await page.waitForFunction(() => (window as unknown as { __paid?: boolean }).__paid, null, { timeout: 200_000 });
  await page.goto("/research/IN/TATASTEEL?view=analysis");      // (changed on purpose, R211: the full analysis has its own view)
  await expect(page.getByText(/deck is yours until/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("company-web")).toBeVisible({ timeout: 60_000 });
  await sane(page, errors);
});

test("shutting Checkout buys nothing; a company with no deck to make is said to be not on sale, before any order", async ({ page }, info) => {
  test.setTimeout(150_000);
  const phone = info.project.name === "phone";
  await selling(page, "shut");
  const errors = await open(page, "/research/IN/TATASTEEL", "Tata Steel", acct(phone ? 11 : 10));
  await files(page);
  await page.getByTestId("company-deck").click({ timeout: 30_000 });
  const box = page.getByTestId("deck-pass-dialog");
  await box.getByTestId("deck-pass-buy").click();
  await expect(box.getByTestId("deck-pass-buy")).toHaveText("Buy this deck for ₹99", { timeout: 120_000 });
  await expect(page.getByTestId("deck-pass-held")).toHaveCount(0);
  await page.unroute(`${API}/billing/deck-pass/order`);
  await page.route(`${API}/billing/deck-pass/order`, (r) => r.fulfill({ status: 409, contentType: "application/json", headers: { "Access-Control-Allow-Origin": "*" },
    json: { detail: { code: "deck_not_for_sale", message: "Tata Steel's deck isn't on sale: its figures aren't stored yet. Nothing was charged." } } }));
  await box.getByTestId("deck-pass-buy").click();
  await expect(box.getByTestId("deck-pass-note")).toContainText("isn't on sale: its figures aren't stored yet. Nothing was charged.");
  await shoot(page, "b-not-for-sale", phone);
  await sane(page, errors);
});

test("Basic with decks left never sees it; with the month's decks used up it stands beside the plans", async ({ page }, info) => {
  test.setTimeout(150_000);
  const phone = info.project.name === "phone";
  await selling(page);
  const errors = await open(page, DEEP, "Investor checklist", acct(phone ? 17 : 16));
  await files(page);
  await expect(page.getByRole("button", { name: "Slides (PDF)" })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("₹99")).toHaveCount(0);
  await page.route(/\/research\/deep\/TATASTEEL\/deck/, (r) => r.fulfill({ status: 402, contentType: "application/json", headers: { "Access-Control-Allow-Origin": "*" },
    json: { detail: { code: "deck_limit", message: "You've made 5 slide decks this month, all that Basic makes. Pro has no limit. The count starts again on 1 Nov.", payments: true, plan: "pro" } } }));
  await page.getByRole("button", { name: "Slides (PDF)" }).click();
  const box = page.getByTestId("deck-pass-dialog");
  await expect(box).toContainText("You've made 5 slide decks this month");
  await expect(box.getByRole("link", { name: "See plans" })).toBeVisible();
  await expect(box.getByTestId("deck-pass-buy")).toBeVisible();
  await shoot(page, "b-limit", phone);
  await sane(page, errors);
});

test("while payments are off nothing is offered: the lock reads as before", async ({ page }, info) => {
  const errors = await open(page, "/research/IN/TATASTEEL", "Tata Steel", acct(info.project.name === "phone" ? 13 : 12));
  await files(page);
  await page.getByTestId("company-deck").click({ timeout: 30_000 });
  await expect(page.getByText(/A company's slide deck is on Basic: 5 a month/)).toBeVisible();
  await expect(page.getByTestId("deck-pass-dialog")).toHaveCount(0);
  await expect(page.getByText("₹99")).toHaveCount(0);
  await sane(page, errors);
});

test("Admin → Money lists the decks sold and how one is refunded", async ({ page }, info) => {
  const errors = await open(page, "/admin/money", "Company decks sold", session);
  const panel = page.getByTestId("admin-deck-passes");
  await expect(panel).toContainText("₹99 each, 30 days", { timeout: 30_000 });
  await panel.scrollIntoViewIfNeeded();
  await shoot(page, "b-admin", info.project.name === "phone", '[data-testid="admin-deck-passes"]');
  await sane(page, errors);
});
