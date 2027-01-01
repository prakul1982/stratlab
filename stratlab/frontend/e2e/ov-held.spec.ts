import { expect, test, type Page, type Route } from "@playwright/test";
import { API, open, sane } from "./pages-kit";

// ov252 ("one door"): what a reader sees while the engine's checks hold something back. The page of a theme or a company says it is being checked and what comes
// next, its own companies and figures stay, and a press on a file gives those words, no file and no raw error. The answers are the server's own (tests/test_ov_one_door.py).
const THEME = "India steel and mining", PAGE = `/research/themes?region=IN&q=${encodeURIComponent(THEME)}`;
const SHOTS = process.env.E2E_SHOTS;
const held = (what: string) => ({ status: 503, contentType: "application/json", headers: { "access-control-allow-origin": "*" },
  body: JSON.stringify({ detail: { code: "being_checked", message: `${what} is being checked. We have been told. No download was used up; try again in a few minutes.` } }) });

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

async function shot(page: Page, name: string, project: string) { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}-${project}.png` }); }

/** Every press on a file is answered as held; counts the files that reached the reader. */
async function filesHeld(page: Page, path: RegExp, what: string) {
  let asked = 0, saved = 0;
  page.on("download", () => { saved += 1; });
  await page.route(path, (r: Route) => { asked += 1; return r.fulfill(held(what)); });
  return () => ({ asked, saved });
}

test("a theme whose newest build is held back says so, keeps its companies, and its files say the same", async ({ page }, info) => {
  test.setTimeout(150_000);
  await page.route(`${API}/research/theme-dive?**`, async (r) => {
    const res = await r.fetch(), dive = await res.json();
    if (!dive.docspec_web) return r.fulfill({ response: res, json: dive });
    const { docspec_web: _w, scenes: _s, known_issues: _k, ...rest } = dive;
    return r.fulfill({ response: res, json: { ...rest, engine_fallback: "not_ready", engine_served: "none" } });
  });
  const count = await filesHeld(page, /\/research\/theme-dive\/(deck|guide|workbook)/, `The ${THEME} deck`);
  const errors = await open(page, PAGE, THEME);
  await expect(page.getByTestId("theme-held")).toContainText("This theme's full analysis is being checked: its newest build did not pass our checks.", { timeout: 60_000 });
  await expect(page.getByTestId("theme-card")).toBeVisible();
  await expect(page.getByTestId("theme-companies")).toContainText(/\d companies, figures for the year to/);          // what is stored is still here
  await expect(page.locator('[id="te-cover"]')).toHaveCount(0);
  const box = page.getByTestId("theme-downloads");
  await box.getByRole("button", { name: "Slides (PDF)" }).click();
  await expect(page.getByText(/is being checked\. We have been told\. No download was used up/).first()).toBeVisible();
  await expect(box.getByRole("button", { name: "Slides (PDF)" })).toBeEnabled();          // it can be asked for again
  expect(count()).toEqual({ asked: 1, saved: 0 });
  await box.scrollIntoViewIfNeeded();
  await shot(page, "held-theme", info.project.name);
  await sane(page, errors);
});

test("a company whose deck is held back says so under its files, and its full analysis says why it is not there", async ({ page }, info) => {
  test.setTimeout(150_000);
  await page.route(`${API}/research/deep/TATASTEEL/web**`, (r) => r.fulfill({ json: { engine_mode: "v2", engine_web_fallback: "gates", web_grade: "F" } }));
  const count = await filesHeld(page, /\/research\/deep\/TATASTEEL\/(deck|workbook)/, "Tata Steel company deck");
  const errors = await open(page, "/research/IN/TATASTEEL?view=analysis", "Company slides");
  await expect(page.getByTestId("company-web-none")).toContainText("is held back: its newest build did not pass our checks", { timeout: 60_000 });
  const files = page.getByTestId("company-downloads");
  // (changed on purpose, 30 Dec 2026: the line stood once a button pressed; the same words are said once, unit/ov-say-once.test.mjs)
  for (const id of ["company-deck", "company-deck-pptx"]) {
    await page.getByTestId(id).click({ timeout: 30_000 });
    await expect(files.getByRole("status").filter({ hasText: /is being checked\. We have been told\. No download was used up/ })).toHaveCount(1);
    await expect(page.getByTestId(id)).toBeEnabled();
  }
  expect(count()).toEqual({ asked: 2, saved: 0 });
  await files.scrollIntoViewIfNeeded();
  await shot(page, "held-company", info.project.name);
  await sane(page, errors);
});

// Release 265 (Hornbeck Offshore, 1 Jan 2027: a page with two figures and no word why, and buttons for a deck and a model that can't be made)
test("a company whose figures are another business's says why it shows none, and offers no file made of them", async ({ page }, info) => {
  test.setTimeout(150_000);
  const why = "Since its report of 9 Nov 2026 its statements are those of the business it combined with, and no annual report gives that business's years yet; the years filed before are another company's.";
  await page.route(new RegExp(`${API}/research/company/US/AAPL(\\?.*)?$`), async (r) => {
    const res = await r.fetch(), c = await res.json();
    return r.fulfill({ response: res, json: { ...c, market_cap: null, trend: null, earnings: [], no_figures: why } });
  });
  const errors = await open(page, "/research/US/AAPL", "Slides and Excel model");
  await expect(page.getByTestId("co-no-figures")).toHaveText(`Reported figures aren't shown. ${why}`, { timeout: 60_000 });
  const files = page.getByTestId("company-downloads");
  await expect(files.getByTestId("co-no-files")).toContainText("not made yet");
  await expect(files.getByTestId("company-deck")).toHaveCount(0);
  await files.scrollIntoViewIfNeeded();
  await shot(page, "no-figures", info.project.name);
  await sane(page, errors);
});
