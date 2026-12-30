import { worldDate, expect, test, type Page } from "@playwright/test";

// Net worth (Money): add entries of each sort, see the totals, the allocation and the as-of dates, work out a loan
// prepayment, download the CSV and delete it all. Each project signs in as its own empty account.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";

function sessionFor(n: number) {
  return { access_token: `load-${n}`, token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r",
    user: { id: `u-load-${n}`, aud: "authenticated", email: `load${n}@example.com`, role: "authenticated", app_metadata: {}, user_metadata: {} } };
}

async function open(page: Page, path: string, ready: string, who: ReturnType<typeof sessionFor>) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, who);
  await page.goto(path);
  // the welcome question (one step): answering it opens that space's home, so come back to the page after
  const welcome = page.getByRole("dialog", { name: "What brings you here?" });
  const answered = await welcome.waitFor({ timeout: 4000 }).then(async () => {
    await welcome.getByRole("button", { name: /^All of it/ }).click();
    await expect(welcome).toHaveCount(0);
    return true;
  }).catch(() => false);
  if (answered) await page.goto(path);
  await expect(page.getByText(ready, { exact: false }).filter({ visible: true }).first()).toBeVisible({ timeout: 30_000 });
  return errors;
}

async function sane(page: Page, errors: string[]) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, /\bInfinity\b/]) expect(text, `"${bad}" on the page`).not.toMatch(bad);
  expect(text).not.toMatch(/\b(you should|buy|sell|accumulate|avoid)\b/i);
}

async function touchable(page: Page) {
  const small = await page.evaluate(() => Array.from(document.querySelectorAll("main button, main select, main a, main [role=button], main input:not([type=range]):not([type=checkbox]):not([type=radio])"))
    .filter((el) => {
      const b = el.getBoundingClientRect();
      if (!b.width || !b.height || el.closest("p, li, td, th, .info-btn, .chip-x, .search-box, .nb-name, [aria-hidden=true]")) return false;
      if (el.matches(".info-btn, .chip-x") || getComputedStyle(el).display === "inline") return false;
      return b.height < 32;
    }).map((el) => `${el.tagName.toLowerCase()} "${(el.textContent || (el as HTMLInputElement).placeholder || "").trim().slice(0, 30)}" ${Math.round(el.getBoundingClientRect().height)}px`));
  expect(small, "controls too small to tap").toEqual([]);
}

const iso = (d: Date) => d.toISOString().slice(0, 10);

test("net worth: add assets, a loan and a policy, prepay arithmetic, CSV and delete", async ({ page, request }, info) => {
  const n = info.project.name === "phone" ? 172 : 171;
  const who = sessionFor(n);
  expect((await request.delete(`${API}/money/net-worth`, { headers: { Authorization: `Bearer load-${n}` } })).ok()).toBeTruthy();
  const errors = await open(page, "/money/net-worth?open=all", "Nothing added yet", who);          // (changed on purpose, Release 241, the owner's calm rule: the tables are parts under the picture; the address opens the ones read here)
  if (info.project.name === "desktop") await expect(page.getByRole("link", { name: "Net worth" }).first()).toBeVisible();   // in the menu

  // adding is a pop-up (R1-055): open it, pick what it is, then fill in its boxes
  const kinds = page.getByRole("radiogroup", { name: "What is it?" });
  const kind = async (name: string) => {
    await page.locator("main").getByRole("button", { name: "Add an entry" }).first().click();
    await kinds.getByRole("radio", { name }).click();
  };
  await kind("Savings and cash");
  await page.getByLabel("Amount (₹)").fill("2,50,000");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText("Savings and cash added.")).toBeVisible();
  const totals = page.getByRole("group", { name: "Totals" });
  await expect(totals.getByText("₹2,50,000").first()).toBeVisible();

  const year = worldDate();
  await kind("Fixed deposit");
  await page.getByLabel(/^Name/).fill("Bank FD");
  await page.getByLabel("Amount deposited (₹)").fill("100000");
  await page.getByLabel("Interest rate").fill("7");
  await page.getByLabel("Start date").fill(iso(new Date(year.getFullYear() - 1, year.getMonth(), 1)));
  await page.getByLabel("Maturity date").fill(iso(new Date(year.getFullYear() + 1, year.getMonth(), 1)));
  await page.getByRole("button", { name: "Add", exact: true }).click();
  // (changed on purpose, 30 Dec 2026, Net worth as approved: the assets, loans and policies are outlined rows with their buttons inside; the same words and figures are read)
  const assets = page.getByRole("group", { name: "Assets", exact: true });
  await expect(assets.getByText("Bank FD")).toBeVisible();
  await expect(assets.getByText(/Matures .*: ₹1,14,/)).toBeVisible();                   // two years at 7%, every quarter
  await expect(assets.getByText(/interest to maturity ₹14,\d{3}, ₹\d{1,2},\d{3} after tax at 31\.2%/)).toBeVisible();   // the default 30% slab with cess

  await kind("Loan or card");
  await page.getByLabel("Kind").selectOption("home");
  await page.getByLabel("Amount borrowed (₹)").fill("3000000");
  await page.getByLabel("Interest rate").fill("8.5");
  await page.getByRole("textbox", { name: /^Tenure/ }).fill("240");
  await page.getByLabel("Loan start date").fill(iso(new Date(year.getFullYear() - 2, 0, 10)));
  await page.getByRole("button", { name: "Add", exact: true }).click();
  const loans = page.getByRole("group", { name: "Loans", exact: true });
  await expect(loans.getByText("₹26,035")).toBeVisible();                              // the EMI on ₹30 lakh, 20 years at 8.5%

  await kind("Insurance policy");
  await page.getByLabel("Insurer").fill("Some Insurer");
  await page.getByLabel("Premium (₹)").fill("15000");
  const due = worldDate(); due.setDate(due.getDate() + 20);
  await page.getByLabel("Next premium due").fill(iso(due));
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByRole("group", { name: "Insurance policies", exact: true }).getByText(/due in (19|20|21) days/)).toBeVisible();
  await expect(page.getByText(/^Premiums a year:/)).toBeVisible();

  // TABLE-SWEEP (owner, 29 Oct): the mix is a table of each class, its value and share (it was a list of bars)
  // (changed on purpose, 30 Dec 2026, Net worth as approved: a box a class under one bar)
  await expect(page.getByTestId("nw-picture").getByRole("listitem").filter({ hasText: /^Deposits₹/ })).toContainText("%");
  await expect(page.getByText(/Prices as of/)).toHaveCount(0);      // nothing here is market-priced: no prices date to give (R60-008)
  if (info.project.name === "phone") await touchable(page);

  await loans.getByRole("button", { name: /^Prepay/ }).click();
  const box = page.getByRole("dialog", { name: /Prepay/ });
  await box.getByLabel("Prepay (₹)").fill("500000");
  await box.getByRole("button", { name: "Work it out" }).click();
  await expect(box.getByText("Same EMI, shorter loan")).toBeVisible();
  await expect(box.getByText("Same end date, smaller EMI")).toBeVisible();
  if (info.project.name === "phone") await touchable(page);
  await box.getByRole("button", { name: "Close" }).click();

  const download = page.waitForEvent("download");
  await page.locator("#yours").getByRole("button", { name: "Download CSV" }).click();
  expect((await download).suggestedFilename()).toMatch(/^stratlab-net-worth-.*\.csv$/);
  await sane(page, errors);

  await assets.getByRole("button", { name: "Edit Bank FD" }).click();
  const edit = page.getByRole("dialog", { name: "Edit: Fixed deposit" });
  await edit.getByLabel("Amount deposited (₹)").fill("200000");
  await edit.getByRole("button", { name: "Save" }).click();
  await expect(assets.getByText(/Matures .*: ₹2,29,/)).toBeVisible();

  await page.getByRole("button", { name: "Delete my net worth data" }).click();
  await page.getByRole("dialog", { name: "Delete my net worth data?" }).getByRole("button", { name: "Delete my net worth data" }).click();
  await expect(page.getByText("Nothing added yet")).toBeVisible();
  await expect(page.getByText("Your net worth data is deleted.")).toBeVisible();
  await sane(page, errors);
});
