import { expect, test } from "@playwright/test";
import { API, open, sane, sessionAs, settle, touchable } from "./pages-kit";
import { giveTools } from "./tax-kit";

// ITR export as approved (30 Dec 2026). Nothing the page had is lost: the three downloads, every figure of the year, every schedule with its table and notes, what is missing, the
// sources, the assumptions and the last date are found here, open or one press away, and they are the server's (GET /money/itr). Each project has its own accounts.
const as = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`), H = (n: number) => ({ Authorization: `Bearer load-${n}` });
const TITLE = "Your return, ready for your CA", flat = (s: string) => s.replace(/[\s ]+/g, " ").trim(), sums = (s: string) => (s.match(/₹[\d,]+/g) ?? []).join(" ");

test("every figure, schedule, note, source and date of the server's is on the page, open or one press away", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 341 : 344;
  await giveTools(request, `load-${n}`);
  const errors = await open(page, "/money/itr", TITLE, as(n));
  await settle(page);
  const year = page.getByTestId("itr-year"), fy = await page.getByRole("combobox", { name: "Tax year" }).inputValue();
  const v = await (await request.get(`${API}/money/itr?fy=${fy}`, { headers: H(n) })).json();
  await expect(page.getByRole("heading", { name: new RegExp(`^Download for ${v.label}`) })).toBeVisible();
  for (const name of [/PDF pack for your CA/, /Excel workbook/, /CSV files \(ZIP\)/]) await expect(page.getByRole("button", { name })).toBeEnabled();
  await expect(page.getByRole("note", { name: "Not a filed return" })).toContainText(v.label_text);
  await expect(page.getByRole("note", { name: "Not a filed return" })).toContainText(v.check);

  // the four boxes add up from the server's lines, and the whole list is one press away
  const line = (re: RegExp) => v.summary.find((s: { label: string }) => re.test(s.label))?.value as string | undefined, tiles = year.getByRole("list", { name: "Your year at a glance" });
  const paid = v.glance.paid;
  await expect(tiles).toContainText(line(/^Tax, rounded/) ?? line(/^Total tax estimate/)!);
  await expect(tiles).toContainText(`₹${Math.round(paid.advance + paid.self + paid.tds + paid.tcs).toLocaleString("en-IN")}`);
  await expect(tiles).toContainText(line(/^Payable now/) ?? line(/^(Still to pay|Refund due)/)!);
  await expect(tiles).toContainText(/ITR-[1234]/);
  await expect(year).toContainText("Return needed");
  await year.getByRole("button", { name: "See every figure" }).click();
  const every = year.getByRole("table", { name: "The year's figures" }), figures = v.summary.filter((s: { value: string }) => /^[−-]?[₹$\d]/.test(s.value));
  expect(figures.length).toBeGreaterThan(8);
  for (const s of figures) { const row = every.getByRole("row").filter({ hasText: s.label }).first(); await expect(row).toBeAttached(); expect(sums(await row.innerText()), s.label).toContain(sums(s.value)); }

  // each schedule with lines opens on its own table, line for line, with its notes; the rest are said to be empty
  for (const t of v.tables as { key: string; title: string; count: number; rows: unknown[]; columns: string[]; notes?: string[] }[]) {
    if (!t.count) continue;
    const box = page.locator(`[data-row="itr-${t.key}"]`);
    if (await box.getAttribute("aria-expanded") !== "true") await box.click();
    const table = page.getByRole("table", { name: t.title, exact: true });
    await expect(table.locator("tbody tr"), t.title).toHaveCount(t.rows.length);
    for (const c of t.columns) await expect(table).toContainText(c);
    if (t.notes?.length) for (const x of t.notes) expect(flat(await page.getByRole("list", { name: `About ${t.title}` }).innerText())).toContain(flat(x));
  }
  const empty = v.tables.filter((t: { count: number }) => !t.count).length;
  if (empty) await expect(page.getByTestId("itr-empty").getByRole("listitem")).toHaveCount(empty);

  // before you send it: four boxes
  const know = page.getByTestId("itr-before"), press = (id: string) => know.locator(`[data-row="itr-${id}"]`).click();
  await press("missing"); for (const x of v.not_covered) expect(flat(await know.innerText())).toContain(flat(x));
  await expect(know).toContainText("StratLab doesn't file returns");
  await press("sources"); for (const x of v.sources) expect(flat(await know.innerText())).toContain(flat(x));
  for (const to of ["/tax-report", "/money/tax-tools?tab=dividends", "/money/us-tax", "/money/mutual-funds"]) await expect(know.locator(`a[href^="${to}"]`).first()).toBeVisible();
  await press("assumed"); for (const x of v.assumptions) expect(flat(await know.innerText())).toContain(flat(x));
  await expect(know.getByRole("link", { name: "Change these" })).toHaveAttribute("href", `/tax-report?fy=${fy}#tax-inputs`);
  await press("due"); await expect(know).toContainText("A late return can be filed until");
  await expect(page.getByTestId("itr-due-day").locator("time")).toHaveAttribute("datetime", v.glance.due.date);
  await expect(page.getByRole("note", { name: "Estimate only" })).toBeVisible();
  if (phone) await touchable(page);
  await sane(page, errors);

  // another year is laid out in its place
  const other = v.years.find((y: number) => String(y) !== fy);
  if (other) { await page.getByRole("combobox", { name: "Tax year" }).selectOption(String(other)); await expect(page.getByRole("heading", { name: new RegExp(`^Download for FY ${other}-`) })).toBeVisible(); }
});

test("on a plan without the export the downloads are off, the lock is said once, and what each schedule holds still shows; an error can be tried again", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 342 : 351;
  await request.post(`${API}/tax/import?mode=add&filename=t.csv`, { headers: H(n), data: Buffer.from("symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time\nINFY,INE009A01021,2025-06-02,NSE,EQ,EQ,buy,false,10.000000,1500.000000,1,1,2025-06-02T10:00:00\nINFY,INE009A01021,2025-09-02,NSE,EQ,EQ,sell,false,10.000000,1600.000000,2,2,2025-09-02T10:00:00") });
  await page.route((u) => u.href.startsWith(API) && u.pathname === "/money/itr", (r) => r.fulfill({ status: 500, contentType: "application/json", body: JSON.stringify({ detail: { message: "The schedules couldn't be read just now." } }) }), { times: 1 });
  const errors = await open(page, "/money/itr?fy=2025", TITLE, as(n));
  const again = page.getByRole("button", { name: "Try again" });
  await expect(page.locator("main p", { hasText: "The schedules couldn't be read just now." })).toBeVisible();   // in the page itself; the passing message says it too
  await again.click();
  for (const name of [/PDF pack for your CA/, /Excel workbook/, /CSV files \(ZIP\)/]) await expect(page.getByRole("button", { name })).toBeDisabled();
  await expect(page.getByText("Part of this page is on the Pro plan.", { exact: false })).toHaveCount(1);
  await page.locator('[data-row="itr-cg"]').click();
  await expect(page.getByText("The full table is on the Pro plan.")).toBeVisible();
  await sane(page, errors);

  // the downloads stand where they will stand before the schedules are in: the lock is known from the account
  await page.route((u) => u.href.startsWith(API) && u.pathname === "/money/itr", async (r) => { await new Promise((ok) => setTimeout(ok, 2500)); await r.continue(); }, { times: 1 });
  await page.reload();
  const top = () => page.locator(".itr-dl").evaluate((e) => Math.round(e.getBoundingClientRect().top + scrollY));
  await expect(page.locator(".itr-soon")).toBeAttached({ timeout: 30_000 });
  await expect(page.getByText("Part of this page is on the Pro plan.", { exact: false })).toBeVisible();
  const before = await top();
  await expect(page.locator(".itr-soon")).toHaveCount(0, { timeout: 30_000 });
  expect(Math.abs(await top() - before), "the downloads kept their place").toBeLessThanOrEqual(1);
});
