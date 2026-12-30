import { expect, test, type Page } from "@playwright/test";
import { clearFilters, typeCustom } from "./calm-kit";

// F&O contract changes (Trade space): the dated list from the exchange's contract file and circulars (the fake world's,
// made up around today's month: EXIDEIND and NUVAMA leave, NIFTY's lot goes 75 → 65, RELIANCE's 500 → 250), its
// filters, the "only mine" switch, the alert setting, and the badge on a watchlist stock. Each project signs in as its
// own Basic account.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.FO_SHOTS ?? "/tmp/claude-0/-home-user-stratlab/336f6e68-98b8-5cb9-ae6f-089a8eabd8fc/scratchpad/feat-fo-changes";

function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}

async function open(page: Page, where: string, ready: string, who: ReturnType<typeof sessionFor>) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, who);
  await page.goto(where);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  const answered = await welcome.waitFor({ timeout: 4000 }).then(async () => {
    await welcome.getByRole("button", { name: /^All of it/ }).click();
    await expect(welcome).toHaveCount(0);
    return true;
  }).catch(() => false);
  if (answered) await page.goto(where);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: document.documentElement.clientWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/, /nseindia|yahoo|finnhub|screener\.in|kite connect/i]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
  expect(text).not.toMatch(/\b(you should|buy|sell|accumulate|avoid)\b/i);
}

async function touchable(page: Page) {
  const small = await page.evaluate(() => Array.from(document.querySelectorAll("main button, main select, main a, main [role=button], main input:not([type=range]):not([type=checkbox]):not([type=radio])"))
    .filter((el) => {
      const b = (el.matches(".kb-cover") ? el.closest(".kb-tile, .kb-row") ?? el : el).getBoundingClientRect();   // a box is pressed anywhere on it, as in spaces.spec (30 Dec)
      if (!b.width || !b.height || el.closest("p, li, td, th, .info-btn, .chip-x, .search-box, .nb-name, [aria-hidden=true]")) return false;
      if (el.matches(".info-btn, .chip-x") || getComputedStyle(el).display === "inline") return false;
      return b.height < 32;
    }).map((el) => `${el.tagName.toLowerCase()} "${(el.textContent || (el as HTMLInputElement).placeholder || "").trim().slice(0, 30)}" ${Math.round(el.getBoundingClientRect().height)}px`));
  expect(small, "controls too small to tap").toEqual([]);
}

test("F&O contract changes: the dated list, filters, only mine, the alert and a watchlist badge", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const n = phone ? 274 : 271;                   // Basic accounts in the fake world
  const who = sessionFor(n);
  const auth = { Authorization: `Bearer load-${n}` };
  expect((await request.put(`${API}/research/watchlist`, { headers: auth, data: { items: [{ region: "IN", symbol: "RELIANCE" }, { region: "IN", symbol: "EXIDEIND" }] } })).ok()).toBeTruthy();
  expect((await request.put(`${API}/trade/fo-changes/alerts`, { headers: auth, data: { on: false } })).ok()).toBeTruthy();

  const errors = await open(page, "/trade/fo-changes", "Every change", who);
  await expect(page.getByRole("heading", { name: "F&O changes", level: 1 })).toBeVisible();
  await page.getByRole("button", { name: "Where this comes from" }).click();
  await expect(page.getByTestId("fo-asof")).toContainText(/Contract file as of .*Circulars as of/);
  await page.keyboard.press("Escape");
  // (updated on purpose, web249: a picture of the dates first, then the same changes as one table; the kinds, the reader's own stocks and the search are the page's drop-downs)
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the kinds are boxes with how many there are, and the changes stand by date, each day's in a sentence once it is opened; the picture and the list are the other two views)
  const kinds = page.getByRole("group", { name: "Kind" }), kind = (name: string) => kinds.getByRole("button", { name: new RegExp(`^${name}`) }), as = (name: string) => page.getByRole("radiogroup", { name: "How the changes are shown" }).getByRole("radio", { name }).click();
  const v = await (await request.get(`${API}/trade/fo-changes`, { headers: auth })).json() as { today: string; events: { id: string; kind: string; date: string; text: string; symbol: string | null }[] }, ahead = v.events.filter((e) => e.date >= v.today);
  await expect(page.getByTestId("pick-all")).toContainText(String(ahead.length));
  for (const k of ["entry", "exit", "lot", "expiry", "circular"]) await expect(page.getByTestId(`pick-${k}`).locator(".kb-val")).toHaveText(String(ahead.filter((e) => e.kind === k).length));
  const days = page.getByTestId("fo-day");
  await expect(days).toHaveCount(new Set(ahead.map((e) => e.date)).size);
  await expect(page.getByRole("list", { name: /^Every change on / })).toHaveCount(0);
  const out = days.filter({ hasText: "EXIDEIND" });
  await expect(out.getByRole("link", { name: "EXIDEIND" })).toHaveAttribute("href", "/research/IN/EXIDEIND");
  await out.getByRole("button").click();
  await expect(out.getByRole("list", { name: /^Every change on / })).toContainText(/EXIDEIND leaves F&O\. The .* series, expiring .*, is the last one the contract file lists\./);
  await expect(out.getByRole("link", { name: /Circular FAOP\/71001/ })).toHaveAttribute("href", /FAOP71001\.pdf/);
  await expect(days.filter({ hasText: "RELIANCE" })).toContainText(/RELIANCE\s*500\s*to\s*250/);
  await page.getByRole("button", { name: "Show them" }).click();          // the days gone by
  await expect(days).toHaveCount(new Set(v.events.filter((e) => e.date < v.today).map((e) => e.date)).size);
  await clearFilters(page);
  await as("List");
  await expect(page.getByTestId("pick-all")).toContainText(String(v.events.length));
  const all = page.getByRole("region", { name: "Every change" }), rows = all.locator("tbody tr[data-kind]");
  await expect(all.getByText(/EXIDEIND leaves F&O\. The .* series, expiring .*, is the last one the contract file lists\./)).toBeVisible();
  await expect(all.getByText(/NIFTY's lot size goes from 75 to 65/)).toBeVisible();
  await expect(page.getByTestId("fo-line")).toContainText(/changes are still ahead/);
  if (phone) await touchable(page);

  const lanes = page.getByTestId("fo-lanes");
  await as("Picture");
  await expect(lanes.locator("[data-lane=exit]")).toContainText("EXIDEIND");
  await expect(lanes.locator("text.now")).toHaveText("Today");
  await kind("Leaving").click();
  await expect(lanes.locator("[data-lane]")).toHaveCount(1);
  await as("List");
  await expect(rows.first()).toHaveAttribute("data-kind", "exit");
  await expect(all.locator("tbody tr[data-kind]:not([data-kind=exit])")).toHaveCount(0);
  // the exclusion circular is the source of each leaving line, as a link
  await expect(all.locator("tr[data-symbol=EXIDEIND] .fo-sources").getByRole("link", { name: /Circular FAOP\/71001: Exclusion of EXIDEIND and NUVAMA from F&O segment/ })).toHaveAttribute("href", /FAOP71001\.pdf/);
  await clearFilters(page);

  const find = page.getByLabel("Find a stock or a notice");
  await find.fill("nifty");
  await expect(all.locator("tr[data-symbol=NIFTY][data-kind=lot]")).toContainText("NIFTY's lot size goes from 75 to 65");
  await expect(all.locator("tr[data-symbol=RELIANCE]")).toHaveCount(0);
  await clearFilters(page);

  // a mark pressed says its changes and shows them in the list
  await as("Picture");
  await lanes.locator("[data-lane=exit] .m", { hasText: "EXIDEIND" }).locator("circle:not(.hit)").click();
  await lanes.getByRole("button", { name: "Show it in the list" }).click();
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toHaveAttribute("data-symbol", "EXIDEIND");
  await clearFilters(page);
  await typeCustom(page, "fo-when", "2026-11-24", "2026-11-25");
  await expect(all.locator("tbody tr[data-kind]:not([data-kind=lot])")).toHaveCount(0);
  await clearFilters(page);

  await page.getByTestId("fo-stock").selectOption("mine");
  const rel = all.locator("tr[data-symbol=RELIANCE]");
  await expect(rel).toContainText("RELIANCE's lot size goes from 500 to 250");
  await expect(rel.getByText("Your watchlist or sessions")).toBeVisible();
  await expect(all.locator("tr[data-symbol=NIFTY]")).toHaveCount(0);
  await sane(page, errors);
  await page.screenshot({ path: `${SHOTS}/fo-changes-${info.project.name}.png`, fullPage: true });

  await page.getByTestId("fo-alert").click();
  const alert = page.getByRole("checkbox", { name: /Tell me when a change touches/ });
  await expect(alert).not.toBeChecked();
  const saved = page.waitForResponse((r) => r.url().endsWith("/trade/fo-changes/alerts") && r.request().method() === "PUT");
  await alert.click();                            // saved first, then shown checked
  expect((await saved).ok()).toBeTruthy();
  await expect(alert).toBeChecked();
  const back = await (await request.get(`${API}/trade/fo-changes`, { headers: auth })).json();
  expect(back.alerts.on).toBe(true);
  expect(back.mine).toEqual(["EXIDEIND", "RELIANCE"]);

  await page.goto("/research/watchlist");
  const badge = page.locator("[data-fo-changes=RELIANCE] .surv-badge");
  await expect(badge).toHaveText(/^Lot 500→250 from \d{1,2} [A-Z][a-z]{2}$/, { timeout: 20_000 });
  await expect(page.locator("[data-fo-changes=EXIDEIND] .surv-badge")).toHaveText(/^Leaves F&O after \d{1,2} [A-Z][a-z]{2}$/);
  await sane(page, errors);
  await page.screenshot({ path: `${SHOTS}/fo-badges-watchlist-${info.project.name}.png`, fullPage: false });
});
