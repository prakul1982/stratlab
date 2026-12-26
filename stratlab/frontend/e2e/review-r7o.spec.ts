import { expect, test, type Page } from "@playwright/test";

// Round 7, the owner's review of the live site (9 Oct 2026): tap targets of 32 px on the pages it measured, the
// Breadth "+ Custom" chip inside its card, one h1 on every page, the paper chart's dates across days, Red flags and the
// breadth card on the reader's own market, a net-worth snapshot that can be removed alone, and the admin's words.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const base = { token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r" };
const owner = { token: "admin-token", id: "u-admin", email: "owner@example.com" };

async function open(page: Page, path: string, user = owner) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  const session = { ...base, access_token: user.token, user: { id: user.id, aud: "authenticated", email: user.email, role: "authenticated", app_metadata: { provider: "google" }, user_metadata: {} } };
  await page.addInitScript((s) => {
    localStorage.setItem("sb-demo-auth-token", JSON.stringify(s));
    localStorage.setItem("stratlab.tour.v1", "1");
    localStorage.setItem("stratlab.onboarding.v1", "done");
  }, session);
  await page.goto(path);
  return errors;
}

/** Buttons, links and fields smaller than 32 px either way, as the reviewer measured them (skip links are 1 px by design). */
async function smallTargets(page: Page) {
  return page.evaluate(() => [...document.querySelectorAll<HTMLElement>("button,a,input,select")]
    .filter((b) => {
      const r = b.getBoundingClientRect();
      if (!(r.width > 0 && r.height > 0) || getComputedStyle(b).visibility === "hidden") return false;
      if (b.closest(".skip-links, .skip") || b.classList.contains("skip-link") || (r.width <= 1 && r.height <= 1)) return false;
      // a stacked table's header row is read by screen readers only (1px, clipped) when its rows are cards: its sort buttons can't be tapped, so they are no target (MOOD-1)
      if (b.closest(".k-tbl-wrap.stack thead")) return false;
      return r.height < 32 || r.width < 32;
    })
    .map((b) => `${b.tagName.toLowerCase()}.${String(b.className).split(" ").slice(0, 3).join(".")} "${(b.innerText || b.getAttribute("aria-label") || "").trim().slice(0, 30)}" ${Math.round(b.getBoundingClientRect().width)}x${Math.round(b.getBoundingClientRect().height)}`));
}

for (const [path, ready] of [["/features", "h1"], ["/trade/events", "h1"], ["/invest/holders", "h1"], ["/research/rotation", "h1"], ["/admin", "h1"], ["/admin/checks/market", "h1"], ["/admin/checks/rules", "h1"], ["/admin/data/jobs?open=all-jobs", "h1"], ["/admin/money/payments", "h1"], ["/admin/people/users", "h1"]] as const) {
  test(`phone: every tap target on ${path} is at least 32 px (R7O-010)`, async ({ page }, info) => {
    test.skip(info.project.name !== "phone", "the phone's widths");
    await page.setViewportSize({ width: 400, height: 860 });
    await open(page, path);
    await expect(page.locator(ready).first()).toBeVisible({ timeout: 30_000 });
    await page.waitForTimeout(2500);
    expect(await smallTargets(page)).toEqual([]);
  });
}

test("Red flags open on India for an India reader, whatever market was looked up last (R7O-003)", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("stratlab.research.region", "US"));
  const errors = await open(page, "/research/filings?view=all&open=made");          // (web246: what the page reads is said in its row "How these flags are made")
  await expect(page.getByRole("heading", { level: 1, name: "Filings and red flags" })).toBeVisible({ timeout: 30_000 });
  await expect(page.locator("main")).toContainText("What companies told the exchange");
  await expect(page.locator("main")).not.toContainText("What S&P 500 companies told the SEC");
  expect(errors).toEqual([]);
});

test("The Invest home breadth card follows India even with an old S&P 500 pick remembered (R6O-007 residue)", async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem("stratlab.breadth", JSON.stringify({ group: "sp500", range: "1y" }));
    localStorage.setItem("stratlab.research.region", "US");
  });
  const errors = await open(page, "/invest?open=breadth");          // (changed on purpose, Release 241, owner: a page's tables start closed; the address opens the ones read here)
  const card = page.getByTestId("breadth-card").or(page.getByText(/The first counts for/)).first();
  await expect(card).toBeVisible({ timeout: 30_000 });
  await expect(card).not.toContainText("S&P 500");
  expect(errors).toEqual([]);
});

test("Pages keep one h1 on a desktop: My space, Options, Plans (R7O-010)", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "the reviewer's desktop pages");
  await open(page, "/mine");
  for (const path of ["/mine", "/options", "/plans"]) {
    if (path !== "/mine") await page.goto(path);
    await expect(page.locator("main h1:not(.sr-only)").first()).toBeVisible({ timeout: 30_000 });
    expect(await page.locator("main h1:not(.sr-only)").count(), `${path}: one visible h1`).toBe(1);
  }
});

// (changed on purpose, Release 241, owner: the range is a drop-down ending with "Custom…", as every length of time; what R7O-010 asks holds for its box)
test("The Breadth time range keeps its Custom box inside the screen on a phone (R7O-010)", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "a phone's width");
  await page.setViewportSize({ width: 400, height: 860 });
  await open(page, "/invest/breadth");
  await expect(page.getByTestId("bx-range")).toBeEnabled({ timeout: 30_000 });
  await page.getByTestId("bx-range").selectOption({ label: "Custom…" });
  const cut = await page.locator(".viz-custom").evaluate((box) => [box, ...box.querySelectorAll("input, button")].filter((el) => { const r = el.getBoundingClientRect(); return r.left < 0 || r.right > window.innerWidth; }).length);
  expect(cut, "Custom is cut off at the screen's edge").toBe(0);
});

test("Net worth: one snapshot is removed from the history after a confirm; the entries stay (R7O-013)", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 251 : 248;                  // Pro accounts in the fake world: the history is shown
  const auth = { Authorization: `Bearer load-${n}` };
  expect((await request.delete(`${API}/money/net-worth`, { headers: auth })).ok()).toBeTruthy();
  const added = await request.post(`${API}/money/net-worth/items`, { headers: auth, data: { kind: "cash", name: "Savings account", value: 100000 } });
  expect(added.ok(), await added.text()).toBeTruthy();
  const user = { token: `load-${n}`, id: `u-load-${n}`, email: `load${n}@example.com` };
  const errors = await open(page, "/money/net-worth", user);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  if (await welcome.waitFor({ timeout: 4000 }).then(() => true).catch(() => false)) {
    await welcome.getByRole("button", { name: /^All of it/ }).click();
    await page.goto("/money/net-worth");
  }
  // (changed on purpose, Release 241, the owner's calm rule: the snapshots open from the History row, which says how many there are)
  const history = page.locator("#history .behind-open");
  await expect(history).toHaveText(/^History\s*1\D/, { timeout: 30_000 });
  await history.click();
  const snaps = page.getByTestId("nw-snapshots");
  await expect(snaps).toBeVisible();
  await snaps.getByRole("button", { name: /^Remove the snapshot of/ }).first().click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Only that day's net worth leaves the history chart");
  await dialog.getByRole("button", { name: "Remove this snapshot" }).click();
  await expect(page.getByText("Snapshot removed.")).toBeVisible();
  await expect(page.getByTestId("nw-snapshots")).toHaveCount(0);
  await page.locator("#assets .behind-open").click();
  await expect(page.locator("main")).toContainText("Savings account");
  expect(errors).toEqual([]);
  await request.delete(`${API}/money/net-worth`, { headers: auth });
});

// the same on a month's first day with the market shut (E2E_NOW_CLOSED, Sun 1 Nov): the entry's change is dated today, 1 Nov, and the
// visit takes the month's snapshot dated by the last close, Fri 30 Oct, in October (the documented pair: "the 1st on a weekend is the
// last close's"). This test failed when the real date was a 1st while it expected one snapshot (Instinct, 2 Nov); now it says so.
test.describe("on a month's first day, the market shut", () => {
  test.use({ moment: "closed" });

  test("Net worth: the entry's change and the month's close are two snapshots; one removed leaves the other and the entries (R7O-013)", async ({ page, request, api }, info) => {
    const n = info.project.name === "phone" ? 251 : 248;
    const auth = { Authorization: `Bearer load-${n}` };
    expect((await request.delete(`${api}/money/net-worth`, { headers: auth })).ok()).toBeTruthy();
    const added = await request.post(`${api}/money/net-worth/items`, { headers: auth, data: { kind: "cash", name: "Savings account", value: 100000 } });
    expect(added.ok(), await added.text()).toBeTruthy();
    const errors = await open(page, "/money/net-worth", { token: `load-${n}`, id: `u-load-${n}`, email: `load${n}@example.com` });
    const welcome = page.getByRole("dialog", { name: "What brings you here?" });
    if (await welcome.waitFor({ timeout: 4000 }).then(() => true).catch(() => false)) {
      await welcome.getByRole("button", { name: /^All of it/ }).click();
      await page.goto("/money/net-worth");
    }
    // (changed on purpose, Release 241, the owner's calm rule: opened from the History row, which says how many there are)
    const history = page.locator("#history .behind-open");
    await expect(history).toHaveText(/^History\s*2\D/, { timeout: 30_000 });
    await history.click();
    const snaps = page.getByTestId("nw-snapshots");
    await expect(snaps.getByRole("row", { name: /1 Nov 2026/ })).toContainText("taken when an entry changed");
    await expect(snaps.getByRole("row", { name: /30 Oct 2026/ })).toContainText("monthly");
    await snaps.getByRole("button", { name: "Remove the snapshot of 30 Oct 2026" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Remove this snapshot" }).click();
    await expect(page.getByText("Snapshot removed.")).toBeVisible();
    await expect(history).toHaveText(/^History\s*1\D/);
    await expect(page.getByTestId("nw-snapshots").getByRole("row", { name: /1 Nov 2026/ })).toBeVisible();
    await page.locator("#assets .behind-open").click();
    await expect(page.locator("main")).toContainText("Savings account");
    expect(errors).toEqual([]);
    await request.delete(`${api}/money/net-worth`, { headers: auth });
  });
});

// (changed on purpose, Release 241: the scrolling row of chips, whose fade could cover the chosen one, is a drop-down now: the chosen range is always readable, and its arrow clears its word)
test("A phone's breadth range says the chosen one whole, and its arrow clears its word (R92-003)", async ({ page }, info) => {
  test.skip(info.project.name !== "phone", "a phone's width");
  await page.setViewportSize({ width: 400, height: 860 });
  await open(page, "/invest/breadth");
  const range = page.getByTestId("bx-range");
  await expect(range).toBeEnabled({ timeout: 30_000 });
  // the drop-down draws its own words and arrow (the browser's select lies over them, unseen)
  const at = await range.evaluate((el) => {
    const box = el.closest(".viz-pick")!, word = box.querySelector("b, .viz-pick-v")!, arrow = box.querySelector("svg")!, w = word.getBoundingClientRect(), r = box.getBoundingClientRect();
    return { said: word.textContent!.trim(), cut: word.scrollWidth - word.clientWidth, gap: arrow.getBoundingClientRect().left - w.right, inside: r.left >= 0 && r.right <= window.innerWidth };
  });
  expect(at.said).not.toBe("");
  expect(at.cut, "the chosen range is cut").toBeLessThanOrEqual(1);
  expect(at.gap, "the arrow sits on the word").toBeGreaterThanOrEqual(2);
  expect(at.inside).toBe(true);
});
