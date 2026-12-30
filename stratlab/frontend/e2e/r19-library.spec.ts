import { expect, test, type Page } from "@playwright/test";
import { open, sane, sessionAs } from "./pages-kit";

// R19 (owner, 7 Nov): a theme read is kept once for everyone and offered in the search box ("Ready to open", LIVE6-012); every stored read says
// "Last updated" with a Refresh and the refreshes left today (none left: the button is off); Settings' "Your usage" matches the server;
// Admin → Library shows what is kept. Each test signs in as its own Free user (refreshes are counted per person).
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const THEME = "India steel and mining";
const SHOTS = process.env.E2E_SHOTS;

function who(info: { project: { name: string }; repeatEachIndex: number }, slot: number) {
  const i = (info.project.name === "phone" ? 24 : 0) + info.repeatEachIndex * 4 + slot;
  return { token: `r19-${i}`, session: sessionAs(`r19-${i}`, `u-r19-${i}`, `r19${i}@example.com`) };
}

async function usageOf(page: Page, token: string) {
  const r = await page.request.get(`${API}/me/usage`, { headers: { Authorization: `Bearer ${token}` } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()) as { rows: { key: string; label: string; used: number | null; limit: number | null; left: number | null }[] };
}

test("a theme read is offered as already read, says when it was updated, and Refresh shows what's left", async ({ page }, info) => {
  const me = who(info, 0);
  const url = `/research/themes?region=IN&q=${encodeURIComponent(THEME)}`;
  // the refreshes left, as the server would say them, going down after a Refresh: 1 left, then none
  let left = 1;
  await page.route((u) => u.href.startsWith(API) && u.pathname === "/me/usage", async (r) => {
    const res = await r.fetch();
    const d = await res.json();
    // (updated on purpose, LIVE7B-002: the count beside Refresh is the fresh AI reads, the one Plans and Account state)
    d.rows = d.rows.map((x: { key: string }) => (x.key === "research_ai" ? { ...x, used: 3 - left, limit: 3, left } : x));
    // (updated on purpose, FREE-TIER: this user is on Free, which has no Refresh (refresh_off); the count beside it is a paid plan's here)
    d.refresh_off = false;
    await r.fulfill({ response: res, json: d });
  });
  // (changed on purpose, e2e198: rm199 serves the engine's page, whose ready line is "Figures from the theme's model", not v1's "The whole chain in one table")
  const errors = await open(page, url, "Figures from the theme's model", me.session);
  const head = page.getByTestId("stored-stamp").first();
  // (changed on purpose, 30 Dec 2026, the Theme page as approved: the day stands with the theme's words, beside the button)
  await expect(page.getByTestId("theme-about").getByTestId("stored-at")).toHaveText(/^Last updated \d{1,2} [A-Z][a-z]{2}/, { timeout: 90_000 });
  await expect(head.getByTestId("refresh-left")).toHaveText("1 left today");
  left = 0;
  await head.getByRole("button", { name: "Refresh" }).click();
  await expect(head.getByTestId("refresh-left")).toHaveText("None left today", { timeout: 30_000 });
  await expect(head.getByRole("button", { name: /Refresh/ })).toBeDisabled();
  await expect(head.getByRole("button", { name: /Refresh/ })).toHaveAttribute("title", "No fresh AI reads left today, back at midnight IST");
  await expect(page.getByTestId("stored-note")).toBeVisible();                        // "already fresh" (just written) or what it did
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/r19-stamp-${info.project.name}-${scheme}.png`, fullPage: false });
  }
  await expect(page.getByText(/Traceback|Internal Server Error|undefined|NaN/)).toHaveCount(0);
  // the search box offers it, read and kept for everyone
  await page.goto("/research/themes?region=IN");
  await page.getByRole("textbox", { name: "Theme" }).fill("steel");
  const already = page.getByTestId("theme-already");
  await expect(already).toBeVisible({ timeout: 30_000 });
  // LIVE6-012: the shared library, never one person's reading ("Ready to open", the date the map was updated; no "Already read")
  // (changed on purpose, the redesign of 30 Dec 2026: every ready theme is a box of its own; the chips are the short row a theme that is open keeps above it)
  await expect(already).toContainText("Ready to open");
  await expect(already).not.toContainText(/Already read|, read \d/);
  // (updated on purpose, fix13 LIVE11A-013: under the India tab a chip no longer repeats "· India")
  // (updated on purpose, owner 18 Nov: a chip says the theme's short name; its full name and the day it was updated are its title)
  // (changed on purpose, site87, owner: the updated day small inside the chip, not a hover box over the next row; the full name and day are its name)
  // (changed on purpose, site89, owner: no "updated" date in the chip's spoken name either)
  await expect(already.getByRole("button", { name: /steel/i }).first()).toHaveAccessibleName(/steel/i);
  await expect(already.getByRole("button", { name: /updated/ })).toHaveCount(0);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/r19-theme-${info.project.name}.png`, fullPage: false });
  await sane(page, errors);
});

test("Settings' Your usage lists every limit as the server counts it", async ({ page }, info) => {
  const me = who(info, 1);
  const errors = await open(page, "/settings#usage", "Your usage", me.session);
  // (changed on purpose, the overhaul of 29 Dec 2026: a row with a bar for each limit, those that start again by themselves beside those that are kept)
  const rows = page.locator("[data-testid^=\"usage-\"]");
  await expect(rows.first()).toBeVisible();
  const server = await usageOf(page, me.token);
  expect(server.rows.find((r) => r.key === "refresh")).toBeUndefined();            // (updated on purpose, LIVE7B-002: one daily count)
  // (updated on purpose, FREE-TIER: this user is on Free: 5 fresh AI reads a day and no Refresh)
  expect(server.rows.find((r) => r.key === "research_ai")?.limit).toBe(5);
  expect((server as { refresh_off?: boolean }).refresh_off).toBe(true);
  await expect(rows).toHaveCount(server.rows.length + 1);            // the paper sessions too
  for (const r of server.rows) {
    const row = page.getByTestId(`usage-${r.key}`);
    await expect(row).toContainText(r.label);
    if (r.used != null) await expect(row).toContainText(r.limit == null ? `${r.used}, no limit` : `${r.used} of ${r.limit}`);
  }
  await expect(page.getByTestId("usage-research_ai")).toContainText("starts again at midnight, India time");
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/r19-usage-${info.project.name}-${scheme}.png`, fullPage: true });
  }
  await sane(page, errors);
});

test("Admin's Library shows every shared store and the theme library", async ({ page }, info) => {
  // a theme kept first, as a reader would have read it (the fake world writes it in a few seconds)
  const me = who(info, 2);
  for (let i = 0; i < 30; i++) {
    const r = await page.request.get(`${API}/research/sector?region=IN&q=${encodeURIComponent(THEME)}`, { headers: { Authorization: `Bearer ${me.token}` } });
    if ((await r.json()).ai === null) break;
    await page.waitForTimeout(2000);
  }
  const errors = await open(page, "/admin/decks/results", "Kept for everyone");
  const stores = page.getByRole("table", { name: "Shared stores" });
  await expect(stores).toBeVisible({ timeout: 30_000 });
  await expect(stores.getByRole("row").filter({ hasText: "Theme library" })).toHaveCount(1);
  await expect(page.getByTestId("library-total")).toContainText("Served");
  await expect(page.getByRole("table", { name: "Other shared data" }).getByRole("row").filter({ hasText: "Company pages" })).toHaveCount(1);
  await page.goto("/admin/decks/kept");
  const themes = page.getByRole("table", { name: "Themes in the library" });
  await expect(themes).toBeVisible({ timeout: 30_000 });
  await expect(themes.getByRole("row").filter({ hasText: /steel/i }).first()).toBeVisible();
  await expect(themes.getByRole("button", { name: "Refresh now" }).first()).toBeVisible();
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    if (SHOTS) await page.screenshot({ path: `${SHOTS}/r19-admin-${info.project.name}-${scheme}.png`, fullPage: true });
  }
  await sane(page, errors);
});
