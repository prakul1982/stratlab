import { expect, test, type Page, type Route } from "@playwright/test";

// Round 9 review of the broker, reliability and the US session (9 Oct 2026): what the app draws, on the reviewer's examples.
// Every answer a test depends on is fixed here (the fake world's background jobs can't change it), and the clock is a fixed
// instant: 09:33 in New York on Friday 9 Oct 2026, three minutes after the US open.
const base = { token_type: "bearer", expires_in: 86400, expires_at: 4102444800, refresh_token: "r" };
const US_OPEN = "2026-10-09T13:33:00Z";
type Mock = [RegExp, unknown | ((r: Route) => Promise<void>)];

async function open(page: Page, path: string, mocks: Mock[] = [], who = { token: "admin-token", id: "u-admin", email: "owner@example.com" }, now: string | null = US_OPEN) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  if (now) await page.clock.setFixedTime(new Date(now));
  await page.route("**/*", async (r) => {
    const u = new URL(r.request().url());
    const call = ["fetch", "xhr"].includes(r.request().resourceType());
    for (const [re, body] of call ? mocks : []) {
      if (re.test(u.pathname + u.search)) {
        if (typeof body === "function") return (body as (r: Route) => Promise<void>)(r);
        return r.fulfill({ status: 200, body: JSON.stringify(body), contentType: "application/json" });
      }
    }
    return u.hostname === "127.0.0.1" || u.hostname === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  const session = { ...base, access_token: who.token, user: { id: who.id, aud: "authenticated", email: who.email, role: "authenticated", app_metadata: { provider: "google" }, user_metadata: {} } };
  await page.addInitScript((s) => {
    localStorage.setItem("sb-demo-auth-token", JSON.stringify(s));
    localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab.onboarding.v1", "done");
  }, session);
  await page.goto(path);
  return errors;
}

const fresh = (n: number) => ({ token: `load-${n}`, id: `u-load-${n}`, email: `load${n}@example.com` });

/** The S&P 500's stored breadth, as of the 8 Oct close, with the 9 Oct count still to come (the US has no live view). */
function sp500(): Record<string, unknown> {
  const figure = (value: number) => ({ value, prev: value, change: 0 });
  const heads = ["adv", "dec", "unch", "ad_ratio", "pct20", "pct50", "pct200", "highs", "lows", "up4", "down4", "stage2", "mcclellan", "summation", "thrust", "trin", "stocks"];
  const today = Object.fromEntries(heads.map((k) => [k, figure(k === "adv" ? 281 : k === "dec" ? 218 : k === "stocks" ? 503 : 52.4)]));
  const group = { id: "sp500", name: "S&P 500", region: "US", index_name: "SPY (an S&P 500 fund)" };
  return {
    group, groups: [group], today: { day: "2026-10-08", prev_day: "2026-10-07", ...today }, as_of: "2026-10-08", since: "2024-10-01", range: "all",
    help: {}, status: null, locked: true, plan_needed: "Basic", history: null, sectors: null, thrusts: null, live: null,
    pending: { day: "2026-10-09", due: "5:45 PM ET", during: true },
  };
}

test("R9R-007: US breadth during the US session is the latest close, with when today's count comes", async ({ page }) => {
  const errors = await open(page, "/invest/breadth?open=today", [[/\/invest\/breadth\?/, sp500()]]);
  const card = page.getByTestId("breadth-today");
  await expect(card).toBeVisible({ timeout: 30_000 });
  await expect(card).toContainText("Latest close 8 Oct · today's count comes after 5:45 PM ET");
  await expect(card).not.toContainText("Today's numbers");
  expect(errors).toEqual([]);
});

test("R9R-008: the Invest home's United States tab shows the S&P 500 and US cards, and says what has no US version", async ({ page }) => {
  const asked: string[] = [];
  page.on("request", (r) => asked.push(new URL(r.url()).pathname + new URL(r.url()).search));
  const errors = await open(page, "/invest?open=all", [[/\/invest\/breadth\?/, sp500()]]);
  await expect(page.getByText("Red flags in your holdings and watchlist")).toBeVisible({ timeout: 30_000 });   // India first
  await page.getByRole("radio", { name: "US", exact: true }).click();   // (changed on purpose, 30 Dec 2026: the market switch reads India and US on every Invest page, as in the owner's pictures)
  const card = page.getByTestId("breadth-card");
  await expect(card).toContainText("S&P 500", { timeout: 30_000 });
  await expect(page.getByTestId("breadth-card-when")).toHaveText("Latest close 8 Oct · today's count comes after 5:45 PM ET");
  await expect(page.getByText("US results today")).toBeVisible();
  // US red flags are the SEC Form 8-K items on the filings page's US tab (review 5c: not "on a US company's own page")
  await expect(page.getByTestId("invest-us-redflags")).toContainText("Form 8-K items S&P 500 companies file with the SEC");
  await expect(page.getByTestId("invest-us-redflags")).not.toContainText("own page");
  await expect(page.getByTestId("invest-us-redflags").getByRole("link")).toHaveAttribute("href", "/research/filings?region=US");
  await expect(page.getByText("Red flags in your holdings and watchlist")).toHaveCount(0);
  // the breadth card asked for a US group, and the results for the US only
  // polled: the page's request events reach the test a moment after the card shows (failed once on a busy runner)
  await expect.poll(() => asked.some((p) => /\/invest\/breadth\?group=sp500/.test(p))).toBe(true);
  expect(asked.filter((p) => /\/research\/results\?region=US/.test(p)).length).toBeGreaterThan(0);
  // and back: India's cards come back
  await page.getByRole("radio", { name: "India", exact: true }).click();
  await expect(page.getByText("Red flags in your holdings and watchlist")).toBeVisible();
  await expect(page.getByTestId("invest-us-redflags")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("R9R-010: My space reads the calendars after its first screen's figures, not all at once", async ({ page }) => {
  const seen: { path: string; at: number }[] = [];
  page.on("request", (r) => { const u = new URL(r.url()); if (["fetch", "xhr"].includes(r.resourceType())) seen.push({ path: u.pathname, at: Date.now() }); });
  const back: { path: string; at: number }[] = [];
  page.on("response", (r) => { const u = new URL(r.url()); if (["fetch", "xhr"].includes(r.request().resourceType())) back.push({ path: u.pathname, at: Date.now() }); });
  const errors = await open(page, "/mine");
  await expect(page.getByTestId("mine-home")).toBeVisible({ timeout: 30_000 });
  // the calendar's request is looked for in everything recorded from the start: it can go out before the page's first card shows
  // (waiting for a new request from here missed one already sent, now that the later cards start as soon as the top is back)
  await expect.poll(() => seen.some((s) => /\/money\/calendar$/.test(s.path)), { timeout: 15_000 }).toBe(true);
  const first = (re: RegExp) => seen.find((s) => re.test(s.path))?.at ?? Infinity;
  const worth = first(/\/money\/net-worth$/), holdings = first(/\/holdings$/), calendar = first(/\/money\/calendar$/), results = first(/\/research\/results$/);
  expect(worth).toBeLessThan(Infinity);
  expect(holdings).toBeLessThan(Infinity);
  // (changed on purpose, LIVE1B-085: the later cards no longer wait a fixed 1.2 s, they start once the top's figures are back; so
  // "waits" is measured against those answers, not as 500 ms after the first request)
  const answered = (re: RegExp) => back.find((s) => re.test(s.path))?.at ?? Infinity;
  const top = Math.max(answered(/\/money\/net-worth$/), answered(/\/holdings$/));
  expect(top).toBeLessThan(Infinity);
  expect(calendar, "the calendar waits for the figures at the top").toBeGreaterThanOrEqual(top);
  expect(results, "the results wait too").toBeGreaterThanOrEqual(top);
  expect(calendar - worth, "and not all at once with them").toBeGreaterThan(0);
  // and they do arrive: the card fills in
  await expect(page.getByTestId("mine-coming")).toBeVisible();
  expect(errors).toEqual([]);
});

test("R9R-003: an empty funds page claims no NAV date", async ({ page }) => {
  const errors = await open(page, "/money/mutual-funds", [], fresh(272));
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/mutual funds/i, { timeout: 30_000 });
  await expect(page.getByText("Upload your statement")).toBeVisible();
  await expect(page.locator("main")).not.toContainText("NAVs up to");
  expect(errors).toEqual([]);
});

test("R9R-011: net worth says one thing about stocks in its lede and in its empty state", async ({ page }) => {
  const errors = await open(page, "/money/net-worth", [], fresh(278));
  await expect(page.getByRole("heading", { level: 1, name: "Net worth" })).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, Release 241, the owner's calm rule: the words under the title are behind its (i))
  await page.locator("main .k-page-head").getByRole("button", { name: "How this is worked out" }).click();
  await expect(page.getByText("What you own minus what you owe:").first()).toContainText("your stocks from My Holdings and mutual funds from your statement (both added on their own)");
  await expect(page.getByText("Nothing added yet")).toBeVisible();
  await expect(page.locator("main")).toContainText("are added to the total on their own once you have some there");
  await expect(page.locator("main")).not.toContainText("are counted on their own");
  expect(errors).toEqual([]);
});
