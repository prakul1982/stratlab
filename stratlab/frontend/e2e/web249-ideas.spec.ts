import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { openRow, typeCustom } from "./calm-kit";

// The notebooks as a picture (owner's pages, web249: 65): each tested idea's last run drawn small against simply holding, with its figures and its four checks; two of them on one picture;
// and the list with every column, the pin, a copy and a folder.
// (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: an idea is a box, one not tested yet has a button that runs it, and the list and Compare are boxes that open)
const API = process.env.E2E_API ?? "http://127.0.0.1:8765", basic = { Authorization: "Bearer basic-token" };
const session = { access_token: "basic-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-basic", aud: "authenticated", email: "basic@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };
const rsi = (a: number, b: number) => ({ name: "Dips", tf: "1d", entry: [{ l: { t: "rsi", p: 14 }, op: "lt", r: { t: "num", v: a } }], exit: [{ l: { t: "rsi", p: 14 }, op: "gt", r: { t: "num", v: b } }], risk: { capital: 100000, sl: 5, tgt: 0, brokerage: 20, slippage: 0.05 } });
async function made(request: APIRequestContext, name: string, instrument: string, days: number, strategy = rsi(40, 55)) {
  const nb = await (await request.post(`${API}/notebooks`, { headers: basic, data: { name, question: `${name}: does it beat holding?`, strategy, instrument } })).json();
  if (days) { const r = await request.post(`${API}/notebooks/${nb.id}/experiments`, { headers: basic, data: { days } }); expect(r.ok(), await r.text()).toBeTruthy(); }
  return nb.id as string;
}
async function open(page: Page, path = "/notebooks") {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => (["127.0.0.1", "localhost"].includes(new URL(r.request().url()).hostname) ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" })));
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  await page.getByText("What brings you here?").waitFor({ timeout: 3000 }).then(() => page.getByRole("button", { name: /All of it/ }).first().click()).catch(() => undefined);
  await expect(page.getByTestId("ideas").locator("[data-idea]").first()).toBeVisible({ timeout: 30_000 });
  return errors;
}
async function sane(page: Page, errors: string[]) {
  expect(errors).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), "the page scrolls sideways").toBeLessThanOrEqual(1);
}
const row = (page: Page, id: string) => page.locator(`[data-notebook="${id}"]`), idea = (page: Page, id: string) => page.locator(`[data-idea="${id}"]`);

test("each tested idea is a line against holding with its figures and four checks, India and US; the filters cut the picture and the list", async ({ page, request }, info) => {
  const tag = `W65a ${info.project.name}`, india = await made(request, `${tag} India`, "IN:RELIANCE", 1095), us = await made(request, `${tag} US`, "US:AAPL", 1095), none = await made(request, `${tag} untested`, "IN:TCS", 0);
  const errors = await open(page);
  await expect(page.getByTestId("ideas-line")).toContainText(/ideas tested\..*buying and holding/);
  await openRow(page, "list");
  const nb = await (await request.get(`${API}/notebooks/${india}`, { headers: basic })).json(), st = nb.experiments[0].stats;
  for (const id of [india, us]) {
    const words = (await row(page, id).innerText()).replace(/\s+/g, " "), n = Number(words.match(/(\d) of 4/)?.[1] ?? 4);
    if (n < 4) expect(words, "never \"Passed the checks\" beside a count under four").not.toContain("Passed the checks");
    const it = idea(page, id);
    await expect(it.locator(".viz-sl-p")).toBeVisible();
    await expect(it.locator(".ib-checks li")).toHaveCount(4);
    await expect(it.locator(".ib-checks")).toContainText(/Unseen: (Passed|Failed|Not|Warning|Caution)/i);
  }
  await expect(idea(page, india).locator("dl")).toContainText(`${Math.abs(st.ret).toFixed(1)}%`);
  await expect(idea(page, india).locator("dl")).toContainText(String(st.n));
  // an idea not tested yet has a box too, with a button in place of its line
  await expect(idea(page, none)).toContainText("Not run yet");
  await expect(idea(page, none).locator(".viz-sl-p")).toHaveCount(0);
  await expect(idea(page, none).getByRole("button", { name: "Run it" })).toBeVisible();
  await expect(row(page, none)).toContainText("No experiments yet");
  await page.getByTestId("nb-market").selectOption("US");
  await expect(idea(page, india)).toHaveCount(0);
  await expect(row(page, us)).toBeVisible();
  await expect(row(page, none)).toHaveCount(0);
  await page.getByRole("button", { name: "Clear", exact: true }).or(page.getByRole("button", { name: /Clear (all|filters)/ })).first().click();
  // the period: a fixed step and two days typed; the figures stay the whole test's, and the page says so
  await page.getByTestId("nb-period").selectOption("365");
  await expect(page.getByTestId("ideas-picture")).toContainText("The figures are of each whole test");
  await typeCustom(page, "nb-period", "2025-01-01", "2025-12-31");
  await expect(idea(page, india).locator(".ib-days")).toContainText(/Jan 25/);
  await expect(idea(page, india).locator(".ib-days")).toContainText(/Dec 25/);
  await page.getByTestId("nb-draw").selectOption("gap");
  await expect(page.getByTestId("ideas-picture").locator(".viz-keys")).toContainText("The rule, against holding");
  // a find that matches nothing says so and offers the way back
  await page.getByRole("searchbox", { name: "Find a notebook" }).or(page.getByRole("textbox", { name: "Find a notebook" })).first().fill("zzz nothing");
  await expect(page.getByText('No notebooks match "zzz nothing"')).toBeVisible();
  await sane(page, errors);
});

test("two ideas on one picture with their figures side by side", async ({ page, request }, info) => {
  const tag = `W65b ${info.project.name}`, a = await made(request, `${tag} one`, "IN:RELIANCE", 1095), b = await made(request, `${tag} two`, "IN:TCS", 730, rsi(30, 60));
  const errors = await open(page);
  const box = await openRow(page, "compare");
  await expect(box).toContainText("Pick two notebooks that have been tested");
  await page.getByTestId("compare-a").selectOption(a);
  await expect(page.getByTestId("two-ideas")).toHaveCount(0);                               // drawn once both are picked
  await page.getByTestId("compare-b").selectOption(b);
  const two = page.getByTestId("two-ideas");
  await expect(two.getByTestId("two-lines")).toBeVisible();
  const table = two.getByRole("table");
  for (const k of ["Tested on", "Candles", "Period", "Return", "Buy and hold", "Against holding", "Trades", "Won", "Worst fall", "Checks passed"]) await expect(table.getByRole("rowheader", { name: k, exact: true })).toBeVisible();
  await expect(table).toContainText("RELIANCE");
  await expect(table).toContainText("TCS");
  await sane(page, errors);
  await two.getByRole("button", { name: "Clear the comparison" }).click();
  await expect(two).toHaveCount(0);
});

test("a row is pinned, copied and put in a folder; the folder is a filter", async ({ page, request }, info) => {
  const tag = `W65c ${info.project.name}`, id = await made(request, tag, "IN:RELIANCE", 365);
  const errors = await open(page);
  await openRow(page, "list");
  await row(page, id).getByRole("button", { name: `Pin ${tag} to the top` }).click();
  await expect(row(page, id).getByRole("button", { name: `Unpin ${tag}` })).toHaveAttribute("aria-pressed", "true");
  await row(page, id).getByRole("button", { name: "More" }).click();
  await page.getByRole("menuitem", { name: "Put it in a folder" }).click();
  await page.getByTestId("folder-name").fill(`Dips ${info.project.name}`);
  await page.getByRole("dialog").getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("nb-folder").locator("option", { hasText: `Dips ${info.project.name}` })).toHaveCount(1);
  await page.getByTestId("nb-folder").selectOption(`Dips ${info.project.name}`);
  await expect(page.locator("[data-notebook]")).toHaveCount(1);
  await expect(row(page, id)).toBeVisible();
  await row(page, id).getByRole("button", { name: "More" }).click();
  await page.getByRole("menuitem", { name: "Make a copy" }).click();
  await expect(page.locator("[data-notebook]")).toHaveCount(2);
  await sane(page, errors);
});

test("an idea not tested yet runs from its box, over the years its own page would pick, and its figures are the run's own", async ({ page, request }, info) => {
  const tag = `C34 ${info.project.name}`, id = await made(request, tag, "IN:RELIANCE", 0);
  const errors = await open(page);
  await idea(page, id).getByRole("button", { name: "Run it" }).click();
  await expect(idea(page, id).locator(".viz-sl-p")).toBeVisible({ timeout: 60_000 });
  const nb = await (await request.get(`${API}/notebooks/${id}`, { headers: basic })).json(), run = nb.experiments[0];
  expect(nb.experiments).toHaveLength(1);
  expect(run.days).toBe(1825);
  await expect(idea(page, id).locator("dl")).toContainText(`${Math.abs(run.stats.ret).toFixed(1)}%`);
  await expect(idea(page, id).locator(".ib-checks li")).toHaveCount(4);
  await expect(page.getByRole("button", { name: "Open the result" })).toBeVisible();
  // the pin and the rest are in the box's own menu as well
  await idea(page, id).getByRole("button", { name: "More" }).click();
  await page.getByRole("menuitem", { name: "Pin it to the top" }).click();
  await expect(page.getByTestId("ideas").locator("[data-idea]").first()).toHaveAttribute("data-idea", id);
  await sane(page, errors);
  await request.put(`${API}/notebooks/${id}`, { headers: basic, data: { pinned: false } });
});
