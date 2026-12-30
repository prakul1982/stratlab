import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";

// MO-4: the notebook is one centred column with floating Lab notes, and Positioning leaves no dead space beside a short card.
// Signed in as the site owner, tour seen.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const admin = { Authorization: "Bearer admin-token" };
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const EMA = { name: "Trend follower", tf: "1d", entry: [{ l: { t: "ema", p: 10 }, op: "xa", r: { t: "ema", p: 30 } }],
  exit: [{ l: { t: "ema", p: 10 }, op: "xb", r: { t: "ema", p: 30 } }], risk: { capital: 10000, riskPct: 2, sl: 4, tgt: 0, brokerage: 0, slippage: 0.05 } };

async function open(page: Page, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 3000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  return errors;
}

// (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the notes are a box of the page's one column; they floated at the window's edge)
test("MO-4a: the notebook is centred like every page, and the Lab notes open, save, shut and remember", async ({ page, request }, info) => {
  const nb = await (await request.post(`${API}/notebooks`, { headers: admin, data: { name: `Notes ${info.project.name}`, question: "Does the cross work?", strategy: EMA, instrument: "CRYPTO:BTC-USD" } })).json();
  const errors = await open(page, `/n/${nb.id}`);
  await expect(page.getByRole("heading", { name: `Notes ${info.project.name}` })).toBeVisible({ timeout: 30_000 });
  // one column: the notebook's boxes run the page's full width, the same as another page's; nothing sits beside them
  const main = await page.locator(".page").boundingBox(), card = await page.locator('[data-section="rules-h"]').boundingBox();
  expect(Math.abs(card!.x - main!.x), "the notebook starts at the page's left edge").toBeLessThan(2);
  expect(Math.abs((card!.x + card!.width) - (main!.x + main!.width)), "and runs to its right edge: no column beside it").toBeLessThan(2);

  const way = page.locator('[data-row="lab-notes"]'), box = page.getByPlaceholder("What did you notice? What do you want to try next?");
  await expect(way).toContainText("Write what you learn");
  await expect(box).toHaveCount(0);
  const part = await openRow(page, "lab-notes");
  await expect(box).toBeVisible();
  await expect(part.getByRole("button", { name: "About lab notes" })).toBeVisible();
  // it autosaves, and the shut box says what is in it
  await box.fill("Volume looks too strict; try 120%.");
  await expect.poll(async () => (await (await request.get(`${API}/notebooks/${nb.id}`, { headers: admin })).json()).notes, { timeout: 10_000 }).toBe("Volume looks too strict; try 120%.");
  await way.click();
  await expect(box).toHaveCount(0);
  await expect(way).toContainText("Volume looks too strict");
  // open or shut is remembered on this device, and coming back takes no focus
  await openRow(page, "lab-notes");
  await page.goto("/notebooks");
  await page.goto(`/n/${nb.id}`);
  await expect(box).toHaveValue("Volume looks too strict; try 120%.", { timeout: 30_000 });
  await expect(box, "reopened from storage without grabbing the focus").not.toBeFocused();
  expect(errors, "uncaught errors in the page").toEqual([]);
});

test("MO-4b: Positioning's cash and put-call cards are one under the other, with no empty half-row", async ({ page }) => {
  // (Release 241, the calm rule: the page's tables are under its picture; the address opens them)
  const errors = await open(page, "/trade/positioning?open=all");
  const cash = page.locator("#pos-cash > .behind-body");
  const pcr = page.locator("#pos-pcr > .behind-body");
  await expect(cash).toBeVisible({ timeout: 30_000 });
  await expect(pcr).toBeVisible();
  const a = (await cash.boundingBox())!, c = (await pcr.boundingBox())!;
  expect(c.y, "the PCR card sits under the cash card").toBeGreaterThan(a.y + a.height - 1);
  expect(Math.abs(a.x - c.x), "in the same column").toBeLessThan(2);
  expect(Math.abs(a.width - c.width), "as wide").toBeLessThan(2);
  // (Release 241: each is a row of the page's closed tables; between the two open ones there is the second's own name and nothing else)
  const rows = await page.evaluate(() => ["pos-cash", "pos-pcr"].map((id) => { const r = document.getElementById(id)!.getBoundingClientRect(); return { top: r.top, bottom: r.bottom }; }));
  expect(rows[1].top - rows[0].bottom, "one card right under the other, the page's own gap between").toBeLessThan(24);
  const head = (await page.locator("#pos-pcr .behind-bar").boundingBox())!;
  expect(c.y - (a.y + a.height) - head.height, "one gap between them, no dead space").toBeLessThan(48);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  expect(errors).toEqual([]);
});

test("MO-4b: two cards in a row end level (Market events: the week and the reminders)", async ({ page }) => {
  await open(page, "/trade/events");
  // (updated on purpose (fix9b, LIVE9B-032): the week is a table now, whose scroll region is "The next seven days, scrolls sideways": the card
  // is matched by its exact name)
  const week = page.getByRole("region", { name: "The next seven days", exact: true });
  await expect(week).toBeVisible({ timeout: 30_000 });
  const rem = page.getByRole("region", { name: /Reminders/ });
  const a = (await week.boundingBox())!, c = (await rem.boundingBox())!;
  // each keeps its own height (VR1-082: stretched, the week card ended 130px of nothing short of its list); side by side they start level
  if (Math.abs(a.y - c.y) < 4) expect(Math.abs(a.y - c.y), "side by side: level at the top").toBeLessThan(2);
  else expect(c.y).toBeGreaterThan(a.y + a.height - 1);     // stacked on a phone
});
