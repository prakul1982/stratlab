import { expect, test, type Page } from "@playwright/test";
// (changed on purpose, R211, the owner 24 Dec: the full analysis has its own view of the company page, so these open it there)

// feat207ask: "Ask this analysis" on a company's full analysis and a theme's engine page, and its Admin panel, in the fake world (the switch
// is on there, and the AI's stand-in, tests/fake_ask_deck.py, quotes the page's own lines: nothing is paid for). A question gets an answer
// whose sentences carry their section numbers, listed under it with period and source, each a link to the section's card; a buy/sell
// question gets the fixed line; Admin → Ask this analysis shows the switch, the daily numbers and the day's questions. Screenshots, light and dark, at
// 1440, 1280 and a 390 px phone, go to E2E_SHOTS when it is set.
const THEME_URL = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining");
const SHOTS = process.env.E2E_SHOTS;
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function open(page: Page, url: string, ready: string, scheme: "light" | "dark" = "light") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.emulateMedia({ colorScheme: scheme });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(url);
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  if (await welcome.waitFor({ timeout: 4000 }).then(() => true).catch(() => false)) { await welcome.getByRole("button", { name: /^All of it/ }).click(); await page.goto(url); }
  await expect(page.getByTestId(ready).first()).toBeVisible({ timeout: 90_000 });
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bnull\b/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
}

async function shot(page: Page, name: string, el?: string) {
  if (!SHOTS) return;
  if (el) await page.locator(el).first().screenshot({ path: `${SHOTS}/${name}.png` });
  else await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: false });
}

// (changed on purpose, rel219, the owner 24 Dec: "make it a button in panel only for now": the box opens from a button at the top of the page)
async function openBox(page: Page) {
  const card = page.getByTestId("ask-deck");
  // (changed on purpose, 30 Dec 2026, the company page as approved: on a phone the button is one of those under More)
  const more = page.getByTestId("company-more"), ask = page.getByTestId("ask-open");
  if (!(await card.isVisible()) && !(await ask.waitFor({ timeout: 10_000 }).then(() => true).catch(() => false))) await more.click();
  if (!(await card.isVisible())) await page.getByRole("button", { name: "Ask this analysis" }).click();
  await expect(card).toBeVisible();
  return card;
}

async function askIt(page: Page, q: string) {
  const card = await openBox(page);
  await card.getByLabel("Your question").fill(q);
  await card.getByTestId("ask-deck-send").click();
  await expect(card.getByTestId("ask-deck-answer")).toBeVisible({ timeout: 30_000 });
  return card;
}

test("a company's full analysis answers a question from its own sections, each sentence tied to one, and refuses a call", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await open(page, "/research/IN/TATASTEEL?view=analysis", "company-web");
  // its button sits above the analysis's sections, among the company's own
  await expect(page.getByTestId("te-section-findings")).toBeVisible({ timeout: 60_000 });      // (changed on purpose, 30 Dec 2026, the Full analysis as approved: the page is up before its deck's own sections)
  const [cardTop, firstSection] = await Promise.all([page.locator(".inv-actions").boundingBox(), page.locator('[data-testid^="te-section-"]').first().boundingBox()]);
  expect(cardTop!.y).toBeLessThan(firstSection!.y);
  const card = await openBox(page);
  await expect(page.getByRole("dialog", { name: "Ask this analysis" })).toBeVisible();
  await askIt(page, "What were sales in the latest year?");
  const ans = card.getByTestId("ask-deck-answer");
  await expect(ans).toHaveAttribute("data-status", "answered");
  await expect(ans.locator(".ask-text")).toContainText("In this analysis:");
  const cites = card.getByTestId("ask-deck-cites").locator("li");
  expect(await cites.count()).toBeGreaterThan(0);
  const label = (await cites.first().innerText()).trim();
  expect(label.split(" · ").length, `"${label}": section · period · source`).toBeGreaterThanOrEqual(2);
  await expect(ans.locator("a.ask-cite").first()).toHaveText("[1]");
  // the citation takes the reader to the section's card
  const href = await cites.first().locator("a").getAttribute("href");
  expect(href).toMatch(/^#te-/);
  await cites.first().locator("a").click();
  await expect(card, "the box closes on the way to the section").toHaveCount(0);
  await expect(page.locator(href!)).toBeInViewport({ timeout: 5000 });
  await openBox(page);
  await expect(card.getByTestId("ask-deck-answer"), "the last answer is still there").toBeVisible();
  await expect(card.getByText(/Not investment advice/)).toBeVisible();
  await shot(page, "company-answer-desktop-light", '[data-testid="ask-deck"]');
  // a question asking for a call: the fixed line, no answer
  await askIt(page, "Should I buy Tata Steel now?");
  await expect(card.getByTestId("ask-deck-answer")).toHaveAttribute("data-status", "refused");
  await expect(card.getByTestId("ask-deck-message")).toContainText("It doesn't say whether to buy, sell or hold");
  await shot(page, "company-refused-desktop-light", '[data-testid="ask-deck"]');
  await sane(page, errors);
});

test("a theme's page takes a starter question and answers it with its sections", async ({ page }) => {
  test.setTimeout(150_000);
  const errors = await open(page, THEME_URL, "theme-v2");
  // the theme's own actions stand on one line, and its files are cards under them, open on the page (changed on purpose, Release 231: the
  // owner, 25 Dec, "how would I know there is a theme guide unless I click on download?")
  const row = page.getByTestId("theme-actions");
  await expect(row.getByTestId("ask-open")).toBeVisible();
  const tops = await row.locator(".btn:visible").evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
  // (changed on purpose, Release 241: Save and Share stand with them; two to a row on a phone)
  expect(tops.length).toBeGreaterThanOrEqual(3);
  expect(new Set(tops.map((t) => Math.round(t / 4))).size, "the theme's buttons: one line, two rows on a phone").toBeLessThanOrEqual(page.viewportSize()!.width < 700 ? 2 : 1);
  const files = page.getByRole("group", { name: "Download this theme" });
  for (const f of ["Industry guide (PDF)", "Slides (PDF)", "Workbook (Excel)"]) await expect(files.getByRole("button", { name: f })).toBeVisible();
  const box = (await files.boundingBox())!, wide = page.viewportSize()!.width;
  expect(box.x >= 0 && box.x + box.width <= wide, "the cards fit the screen").toBe(true);
  await shot(page, `theme-files-${wide}`);
  const card = await openBox(page);
  const starters = card.getByRole("group", { name: "Questions to start from" }).getByRole("button");
  await expect(starters).toHaveCount(3);
  await starters.first().click();
  await expect(card.getByTestId("ask-deck-answer")).toBeVisible({ timeout: 30_000 });
  const status = await card.getByTestId("ask-deck-answer").getAttribute("data-status");
  expect(["answered", "unanswerable"]).toContain(status);
  if (status === "answered") expect(await card.getByTestId("ask-deck-cites").locator("li").count()).toBeGreaterThan(0);
  else await expect(card.getByTestId("ask-deck-message")).toContainText("doesn't hold what's needed");
  await sane(page, errors);
});

test("Admin → Ask this analysis shows the switch, each plan's questions a day and today's questions", async ({ page }) => {
  test.setTimeout(150_000);
  // one question first, so today has one
  let errors = await open(page, "/research/IN/TATASTEEL?view=analysis", "company-web");
  await askIt(page, "How much debt does it have?");
  errors = errors.concat(await open(page, "/admin/decks/ask", "admin-ask-deck"));
  const panel = page.getByTestId("admin-ask-deck");
  await expect(panel.getByTestId("admin-ask-deck-state")).toContainText("On");
  await expect(panel.getByTestId("admin-ask-deck-state")).toContainText(/Free \d+ · Basic \d+ · Pro \d+ a day each; the whole site \d+ a day/);
  await expect(panel.getByLabel("Pro a day")).toHaveValue(/\d+/);
  await expect(panel.getByRole("table", { name: "Today's latest questions, newest first" })).toContainText("How much debt does it have?");
  await expect(panel.getByRole("table", { name: "The last two weeks, newest first" })).toBeVisible();
  // the switch asks before it turns on; turning it off is at once (and it is put back on for the other tests)
  const sw = panel.getByRole("combobox", { name: "Ask this analysis" });
  await sw.selectOption("off");
  await expect(panel.getByTestId("admin-ask-deck-state")).toContainText("Off");
  await sw.selectOption("on");
  const dlg = page.getByRole("dialog", { name: "Turn Ask this analysis on for readers?" });
  await expect(dlg).toBeVisible();
  await dlg.getByRole("button", { name: "Turn it on" }).click();
  await expect(panel.getByTestId("admin-ask-deck-state")).toContainText("On");
  await panel.scrollIntoViewIfNeeded();
  await shot(page, "admin-desktop-light", '[data-testid="admin-ask-deck"]');
  await sane(page, errors);
});

// screenshots for the lane's report (only with E2E_SHOTS): the card answered, light and dark, at 1440, 1280 and a 390 px phone
for (const [w, h, tag] of [[1440, 1000, "1440"], [1280, 900, "1280"], [390, 844, "phone390"]] as const) {
  for (const scheme of ["light", "dark"] as const) {
    test(`screenshots of the card at ${tag} (${scheme})`, async ({ page }, info) => {
      test.skip(!SHOTS || info.project.name !== "desktop", "screenshots only when E2E_SHOTS names a folder, once (the desktop project sets each size)");
      test.setTimeout(180_000);
      await page.setViewportSize({ width: w, height: h });
      const errors = await open(page, "/research/IN/TATASTEEL?view=analysis", "company-web", scheme);
      await shot(page, `company-top-${tag}-${scheme}`);
      await openBox(page);
      await shot(page, `company-empty-${tag}-${scheme}`, '[data-testid="ask-deck"]');
      await askIt(page, "Who owns the shares?");
      await shot(page, `company-answer-${tag}-${scheme}`, '[data-testid="ask-deck"]');
      await shot(page, `company-page-${tag}-${scheme}`);
      await open(page, THEME_URL, "theme-v2", scheme);
      await shot(page, `theme-top-${tag}-${scheme}`);
      await askIt(page, "Which companies are the largest?");
      await shot(page, `theme-answer-${tag}-${scheme}`, '[data-testid="ask-deck"]');
      await open(page, "/admin/decks/ask", "admin-ask-deck", scheme);
      await page.getByTestId("admin-ask-deck").scrollIntoViewIfNeeded();
      await shot(page, `admin-${tag}-${scheme}`, '[data-testid="admin-ask-deck"]');
      await sane(page, errors);
    });
  }
}
