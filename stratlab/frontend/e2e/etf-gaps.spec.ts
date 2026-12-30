import { readFileSync } from "node:fs";
import { worldDate, expect, test, type Page } from "@playwright/test";
import { holdingsList } from "./calm-kit";

// ETF price against NAV: the list (widest gap first, filters, one ETF's own view with its 30-day history) and the badge
// on an ETF in My Holdings, on desktop and phone. The fake world's ETFs and numbers are made up (tests/fake_etf.py):
// SILVERBEES trades 6.9% above its last NAV, NIFTYBEES 0.26% above. Like the exchange's real list, the fake one gives
// last NAVs and no indicative NAV, so no iNAV column or figure shows. Each project signs in as its own fake Basic user.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const HOLDINGS_FILES = new URL("../../backend/tests/fixtures/holdings/", import.meta.url).pathname;
const ADVICE = /\b(buy|sell|hold|accumulate|avoid|cheap|expensive|overpriced|underpriced|overvalued|undervalued)\b/i;
const PROVIDERS = /kite|zerodha|yahoo|screener\.in|finnhub|amfi|nseindia/i;
const SHOTS = process.env.E2E_SHOTS;
const NO_INAV = /An indicative NAV[^.]*isn't shown[^.]*\./g;

function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}

async function open(page: Page, path: string, ready: string, n: number) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, sessionFor(n));
  await page.goto(path);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  const answered = await welcome.waitFor({ timeout: 4000 }).then(async () => {
    await welcome.getByRole("button", { name: /^All of it/ }).click();
    await expect(welcome).toHaveCount(0);
    return true;
  }).catch(() => false);
  if (answered) await page.goto(path);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(400);
  return errors;
}

async function sane(page: Page, errors: string[], words = true) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  if (!words) return;                    // another page's own copy (My Holdings) is checked by its own tests
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(ADVICE);
  // the one line that says no indicative NAV is shown (DF-007); any other mention is an iNAV the source doesn't give
  expect(text.replace(NO_INAV, ""), "an iNAV the source doesn't give").not.toMatch(/iNAV|indicative/i);
  expect(text).not.toMatch(PROVIDERS);
}

async function touchable(page: Page) {
  const small = await page.evaluate(() => Array.from(document.querySelectorAll("main button, main select, main a, main [role=button], main input:not([type=range]):not([type=checkbox]):not([type=radio])"))
    .filter((el) => {
      const b = (el.matches(".kb-cover") ? el.closest(".kb-tile, .kb-row") ?? el : el).getBoundingClientRect();   // (changed on purpose, 30 Dec 2026, as in spaces.spec and pages-kit) a box is pressed anywhere on it
      if (!b.width || !b.height || el.closest("p, li, td, th, .info-btn, .chip-x, .search-box, .nb-name, [aria-hidden=true]")) return false;
      if (el.matches(".info-btn, .chip-x") || getComputedStyle(el).display === "inline") return false;
      return b.height < 32;
    }).map((el) => `${el.tagName.toLowerCase()} "${(el.textContent || (el as HTMLInputElement).placeholder || "").trim().slice(0, 30)}" ${Math.round(el.getBoundingClientRect().height)}px`));
  expect(small, "controls too small to tap").toEqual([]);
}

test("ETF vs NAV: the widest gap first, filters, and one ETF's own view", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  // (changed on purpose, Release 241: the picture leads and the list are parts under the picture; a link can open it. The kinds and the order are drop-downs)
  const errors = await open(page, "/invest/etf-gaps?open=etfs", "trade within 1% of their NAV", phone ? 265 : 262);
  const table = page.getByRole("table", { name: "ETFs by gap to NAV" });
  const rows = table.locator("tbody tr");
  await expect(rows).toHaveCount(5);
  await expect(rows.first()).toHaveAttribute("data-etf", "SILVERBEES");
  await expect(rows.first()).toContainText("6.9% above");
  const head = table.locator("thead tr").first();
  await expect(head).toContainText("Gap at the close");                                       // one day's close against that day's NAV (R5O-005) (renamed on purpose, the redesign 89, 30 Dec 2026)
  await expect(head).not.toContainText("iNAV");                                          // none published: no empty columns
  await page.getByRole("button", { name: "What the numbers are" }).click();                // the page's one-line intro keeps the rest behind its (i) (VR1-116)
  await expect(page.getByText(/An indicative NAV \(the fund house's estimate through the day\) isn't shown/)).toBeVisible();   // and said so (DF-007)
  await page.keyboard.press("Escape");                                                    // the open note would cover the filters below it on a phone
  await expect(head).toContainText("Up to 30 trading days");                             // the days used, never a promised 30 (DF-003)
  await expect(rows.last()).toHaveAttribute("data-etf", "BANKBEES");                    // no published NAV: no gap, last
  // the page sits in Invest › Market data (IA-1), in the breadcrumb at the top, and is the entry's first tab
  const crumb = page.getByRole("navigation", { name: "Breadcrumb" });
  await expect(crumb.getByRole("link", { name: "Market data" })).toHaveAttribute("href", "/invest/g/market-data");
  await expect(page.getByTestId("hub-tabs").locator("a", { hasText: "ETF vs NAV" })).toHaveAttribute("aria-current", "page");
  await expect(crumb.getByRole("button", { name: /ETF vs NAV/ })).toBeVisible();

  await page.getByRole("combobox", { name: "Kind", exact: true }).selectOption("gold");
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toHaveAttribute("data-etf", "GOLDBEES");
  await expect(rows.first()).toContainText("0.98% below");
  await page.getByRole("combobox", { name: "Kind", exact: true }).selectOption("");
  await page.getByRole("combobox", { name: "Order", exact: true }).selectOption("below");
  await expect(rows.first()).toHaveAttribute("data-etf", "GOLDBEES");
  await page.getByLabel("Find an ETF").fill("nifty 50");
  await expect(rows).toHaveCount(1);
  await page.getByLabel("Find an ETF").fill("");

  // one ETF's own view: the gap now and each close against that day's NAV
  await table.getByRole("link", { name: "SILVERBEES" }).click();
  await expect(page).toHaveURL(/etf=SILVERBEES/);
  const panel = page.locator("#etf-gap");
  await expect(panel.getByRole("heading", { name: "Price against NAV" })).toBeVisible();
  // the gap is the headline (O1): one row of figures, the gap first
  const stats = panel.getByRole("table", { name: "SILVERBEES price against NAV" }).getByRole("row");
  await expect(stats.nth(1)).toContainText("Gap to NAV");
  await expect(stats.nth(1)).toContainText("6.9% above");
  await expect(panel.getByText("Indicative NAV", { exact: true })).toHaveCount(0);        // no figure: the note only says none is shown (DF-007)
  // the NAV is dated the latest trading day (the demo's list is stamped with the last close): a weekday, never a future day
  const navDay = (await panel.getByText(/NAV of \d{1,2} \w{3}/).innerText()).match(/NAV of (\d{1,2}) (\w{3})/)!;
  const navDate = new Date(`${navDay[1]} ${navDay[2]} ${worldDate().getFullYear()} 12:00 UTC`);
  expect([0, 6], "the NAV's day is a weekday").not.toContain(navDate.getUTCDay());
  expect(navDate.getTime(), "the NAV's day is not in the future").toBeLessThanOrEqual(worldDate(14 * 3600_000).getTime());
  await expect(panel.getByRole("img", { name: /SILVERBEES's gap to NAV at each close/ })).toBeVisible();
  await expect(panel.getByTestId("etf-gap-line")).toContainText(/\d+ trading days/);
  // the explanation is folded: one plain line stays, the rest opens from "How this is worked out" (O1)
  await expect(panel.getByText(/The NAV is set once a day/)).toBeHidden();
  await panel.getByText("How this is worked out").click();
  await expect(panel.getByText(/The NAV is set once a day/)).toBeVisible();
  await panel.getByText("How this is worked out").click();

  // the app's one range control (O4): years of days behind the chart, only the chips the data reaches, and the chart follows the choice
  const range = panel.getByRole("group", { name: "Range" });
  await expect(range.getByRole("button", { name: "3Y", exact: true })).toBeVisible();
  await expect(range.getByRole("button", { name: "5Y", exact: true })).toHaveCount(0);            // about four years of days: no 5Y look-alike of All
  const chart = panel.getByRole("img", { name: /SILVERBEES's gap to NAV at each close/ });
  const firstDay = async () => ((await chart.getAttribute("aria-label")) ?? "").match(/close, (.+?) to /)![1];
  const all = await firstDay();
  await range.getByRole("button", { name: "1Y", exact: true }).click();
  await expect(range.getByRole("button", { name: "1Y", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect.poll(firstDay).not.toBe(all);
  const year = await firstDay();
  await range.getByRole("button", { name: "3M", exact: true }).click();
  await expect.poll(firstDay).not.toBe(year);
  // "+ Custom": 18 months, and a stretch longer than the data is refused in words
  await range.getByRole("button", { name: "+ Custom" }).click();
  await panel.getByLabel("How many").fill("18");
  await panel.getByRole("button", { name: "Use this" }).click();
  await expect(range.getByRole("button", { name: "18 months", exact: true })).toHaveAttribute("aria-pressed", "true");
  await range.getByRole("button", { name: "+ Custom" }).click();
  await panel.getByLabel("How many").fill("10");
  await panel.getByLabel("Unit").selectOption("years");
  await panel.getByRole("button", { name: "Use this" }).click();
  await expect(panel.getByRole("alert")).toContainText("Pick All");
  await range.getByRole("button", { name: "All", exact: true }).click();
  await expect.poll(firstDay).toBe(all);
  // the table follows the range too
  await panel.getByRole("button", { name: "Table" }).click();
  await expect(panel.getByRole("table", { name: "SILVERBEES's gap to NAV by day" })).toBeVisible();
  await panel.getByRole("button", { name: "Table" }).click();
  await expect(panel.getByRole("button", { name: "Alert on the gap" })).toBeVisible();          // a Basic user
  await panel.getByRole("button", { name: "Alert on the gap" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Alert me when")).toHaveValue("etfgap_either");
  await expect(dialog.getByText("Gap to its last NAV (%)")).toBeVisible();
  await dialog.getByRole("button", { name: "Close" }).click();
  await expect(dialog).toHaveCount(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/etf-gaps-${info.project.name}.png`, fullPage: true });
  await sane(page, errors);
  if (phone) await touchable(page);
});

test("my holdings: an ETF shows its gap to NAV, and it opens the ETF's view", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  const n = phone ? 271 : 268;
  const file = "zerodha_console_holdings.xlsx";                // has NIFTYBEES, an equity ETF
  expect((await request.post(`${API}/holdings/import`, { headers: { Authorization: `Bearer load-${n}` },
    data: { filename: file, data: readFileSync(HOLDINGS_FILES + file).toString("base64"), mode: "replace" } })).ok()).toBeTruthy();
  const errors = await open(page, "/holdings", "By sector", n);
  // (changed on purpose, Release 246, the calm rule: the picture leads, and the positions are behind Picture | List)
  await holdingsList(page);
  const table = page.getByRole("table", { name: "Positions" });
  const row = (s: string) => table.getByRole("row").filter({ has: page.getByText(s, { exact: true }) });
  const badge = row("NIFTYBEES").locator("[data-etf-gap='NIFTYBEES']");
  await expect(badge).toHaveText("0.26% above last NAV");
  await expect(row("RELIANCE").locator("[data-etf-gap]")).toHaveCount(0);           // shares get no gap
  if (SHOTS) await row("NIFTYBEES").screenshot({ path: `${SHOTS}/holdings-etf-badge-${info.project.name}.png` });
  await sane(page, errors, false);
  if (phone) await touchable(page);
  await badge.click();
  await expect(page).toHaveURL(/\/invest\/etf-gaps\?etf=NIFTYBEES/);
  await expect(page.locator("#etf-gap").getByRole("table").first().getByRole("row").nth(1)).toContainText("0.26% above");
});
