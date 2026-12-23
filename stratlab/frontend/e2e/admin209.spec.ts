import { expect, test, type Page } from "@playwright/test";

// Lane admin209 (owner, 23 Dec: "check the whole admin too and update everything to latest and remove old bs"): Admin's menu in groups,
// Overview's key numbers first, Decks and engines as its own section (moved out of Library), and the retired parts gone: the comparison
// with v1 and the automatic promotion switches. Signed in as the fake world's site owner, on a desktop and a phone.
const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

async function open(page: Page, path: string, ready: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => { if (!/allow-same-origin/.test(e.message)) errors.push(e.message); });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  const ask = page.getByText("What brings you here?");
  await ask.waitFor({ timeout: 4000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(300);
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
}

test("admin209: Overview opens on eight key numbers, two rows of four on a desktop and two across on a phone", async ({ page }, info) => {
  const errors = await open(page, "/admin", "Key numbers");
  const key = page.getByRole("list", { name: "Key numbers" });
  const tiles = key.getByRole("listitem");
  await expect(tiles).toHaveCount(8);
  // the key numbers come before Needs your attention
  const [keyTop, needTop] = await Promise.all([page.getByRole("region", { name: "Key numbers" }), page.getByRole("region", { name: "Needs your attention" })]
    .map((l) => l.evaluate((el) => el.getBoundingClientRect().top)));
  expect(keyTop).toBeLessThan(needTop);
  await expect(page.getByTestId("key-weeks").getByRole("img", { name: /^Sign-ups by week, oldest first: (\d+, ){7}\d+$/ })).toBeVisible();
  await expect(page.getByTestId("key-failing")).toContainText(/^Jobs failing\s*\d+/, { timeout: 30_000 });
  // the tiles sit in rows of equal count: four across on a desktop, two on a phone
  const tops = await tiles.evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
  const rows = new Map<number, number>();
  for (const t of tops) rows.set(t, (rows.get(t) ?? 0) + 1);
  expect([...rows.values()]).toEqual(info.project.name === "phone" ? [2, 2, 2, 2] : [4, 4]);
  await sane(page, errors);
});

test("admin209: the menu names its groups on a desktop; a phone's pills go without them", async ({ page }, info) => {
  const errors = await open(page, "/admin", "Key numbers");
  const menu = page.getByRole("navigation", { name: "Admin sections" });
  const groups = menu.locator(".adm-group");
  if (info.project.name === "phone") await expect(groups.first()).toBeHidden();
  else await expect(groups).toHaveText(["Customers", "Outreach", "Data and decks", "Site"]);
  await expect(menu.getByRole("link", { name: /^Decks/ })).toHaveAttribute("href", "/admin/engines");
  await sane(page, errors);
});

test("admin209: Decks and engines holds the themes' and companies' switches; Library keeps what is stored", async ({ page }) => {
  const errors = await open(page, "/admin/engines", "Themes: how each is served");
  await expect(page.getByRole("heading", { level: 1, name: "Decks and engines" })).toBeVisible();
  await expect(page.getByTestId("engine-switch-global")).toContainText(/^Every theme/, { timeout: 30_000 });
  await expect(page.getByTestId("company-decks-global")).toContainText(/^Every company: (v2|Last good)/, { timeout: 30_000 });
  // the retired parts are gone: the automatic promotion menu and switch, the comparison with v1
  const main = page.locator("main");
  for (const gone of [/Automatic promotion/i, /automatic switch/i, /Engine comparison/, /\bv1\b/]) await expect(main).not.toContainText(gone);
  await expect(page.getByLabel("Automatic promotion")).toHaveCount(0);
  await sane(page, errors);
  const lib = await open(page, "/admin/library", "Kept for everyone");
  for (const moved of ["Themes: how each is served", "Company decks", "Engine comparison", "Engine switch-over"])
    await expect(page.getByRole("region", { name: moved })).toHaveCount(0);
  await sane(page, lib);
});
