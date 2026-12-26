import { expect, test, type Page } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { inflateRawSync } from "node:zlib";
import { API, open, sane, session, sessionAs } from "./pages-kit";

// feat207xls (owner, 23 Dec: "lets build all these"): a company's model as an Excel workbook, "Excel model" beside the deck downloads on
// the deep dive. It saves one .xlsx named like the decks, with the model's sheets; while the deck's model is being built the server
// answers 202 and the kit's bar says so; a plan without company decks has no Excel model either. Each test signs in as its own fake
// account per project (feat207xls-N in tests/fake_db.py: 0 to 7 Pro, 8 to 15 Free), desktop and phone, light and dark.

const as = (n: number, phone: boolean) => { const i = n * 2 + (phone ? 1 : 0); return sessionAs(`feat207xls-${i}`, `u-feat207xls-${i}`, `feat207xls${i}@example.com`); };
const COMPANY = "/research/IN/TCS";
const SHOTS = process.env.E2E_SHOTS;
// (changed on purpose, rel217, the owner 24 Dec: "make a option of basic dcf and complex dcf") every reader's copy has two DCF sheets, filled in; a
// sheet the company has nothing stored for is left out
// (changed on purpose, val248, the owner 26 Dec: "there should be more models like DCF") the other valuation models stand after Valuation, around the DCF sheets
const SHEETS = ["Cover", "Annual P&L", "Balance sheet", "Cash flow", "Quarters", "Ratios", "Industry measures", "Valuation", "Football field", "Model inputs", "Peers", "Own multiples",
  "DCF (basic)", "DCF (full)", "Cash to shareholders", "Dividend discount", "Residual income", "Assets and no growth", "Sum of the parts", "Buyout", "Scenarios", "Health checks", "Workings", "Sources"];
const DCF = ["DCF (basic)", "DCF (full)"];

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

/** A zip's files by name (the workbook is a zip of XML files), read with no library: each local header, its data inflated. */
function unzip(buf: Buffer): Record<string, string> {
  const out: Record<string, string> = {};
  let i = 0;
  while (i + 30 <= buf.length && buf.readUInt32LE(i) === 0x04034b50) {
    const method = buf.readUInt16LE(i + 8), size = buf.readUInt32LE(i + 18), nameLen = buf.readUInt16LE(i + 26), extra = buf.readUInt16LE(i + 28);
    const name = buf.subarray(i + 30, i + 30 + nameLen).toString("utf8");
    const data = buf.subarray(i + 30 + nameLen + extra, i + 30 + nameLen + extra + size);
    out[name] = (method === 8 ? inflateRawSync(data) : data).toString("utf8");
    i += 30 + nameLen + extra + size;
  }
  return out;
}

const sheetNames = (files: Record<string, string>) =>
  [...(files["xl/workbook.xml"] ?? "").matchAll(/<sheet name="([^"]+)"/g)].map((m) => m[1].replace(/&amp;/g, "&"));
const sheet = (files: Record<string, string>, name: string) => files[`xl/worksheets/sheet${sheetNames(files).indexOf(name) + 1}.xml`] ?? "";
/** The sheets are in their order, and both DCF sheets are there and filled in (the fake world stores no price, so a share's figure waits for one). */
function whole(files: Record<string, string>) {
  const names = sheetNames(files);
  expect(names).toEqual(SHEETS.filter((n) => names.includes(n)));
  for (const n of ["Cover", "Annual P&L", "Ratios", "Valuation", ...DCF, "Workings"]) expect(names).toContain(n);
  for (const n of DCF) expect((sheet(files, n).match(/<\/f><v>-?[\d.]/g) ?? []).length).toBeGreaterThan(50);
}

async function shoot(page: Page, name: string, phone: boolean) {
  if (!SHOTS) return;
  const row = page.locator(".inv-actions");
  for (const scheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme: scheme });
    await page.waitForTimeout(250);
    await row.screenshot({ path: `${SHOTS}/${name}-${phone ? "phone" : "desktop"}-${scheme}.png` });
    await page.screenshot({ path: `${SHOTS}/${name}-page-${phone ? "phone" : "desktop"}-${scheme}.png` });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

test("Excel model on the company's page saves the company's workbook, beside the slides", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const answers: number[] = [];
  page.on("response", (r) => { if (/\/research\/deep\/TCS\/workbook/.test(r.url())) answers.push(r.status()); });
  const errors = await open(page, COMPANY, "Key numbers", as(0, phone));
  const button = page.getByRole("button", { name: "Excel model" });
  await expect(button).toBeVisible({ timeout: 30_000 });
  // after the deck downloads, in the same strip (changed on purpose, Release 231: the files are named on the page, not in a menu)
  const row = page.getByTestId("company-downloads");
  await expect(row.getByRole("button", { name: "Slides (PDF)" })).toBeVisible();
  await expect(row.getByRole("button", { name: "Excel model" })).toBeVisible();
  await expect(button).toHaveAttribute("title", /every ratio as a live formula/);
  await shoot(page, "feat207xls-row", phone);
  const [file] = await Promise.all([page.waitForEvent("download", { timeout: 120_000 }), button.click()]);
  expect(file.suggestedFilename()).toMatch(/^StratLab - .*(TCS|Tata Consultancy).* model - \d{1,2} [A-Z][a-z]{2} \d{4}\.xlsx$/);
  const buf = await readFile((await file.path())!);
  expect(buf.subarray(0, 2).toString()).toBe("PK");
  const files = unzip(buf);
  whole(files);
  // a ratio is a live formula over the statement cells, with its result stored beside it
  const ratios = sheet(files, "Ratios");
  expect(ratios).toMatch(/<f>[^<]*'Annual P&amp;L'![A-Z]+\d+[^<]*<\/f><v>/);
  // a Pro reader's copy: the market today on the Valuation sheet; what the price assumes is for the deck's page-13 audience (admin here)
  const valuation = sheet(files, "Valuation");
  expect(valuation).toContain("The market today");
  expect(valuation).not.toContain("What today's price assumes");
  await expect(button).toBeEnabled();
  // one file: asked again only while the model was being built (202), never once it was saved
  expect(answers.filter((s) => s === 200)).toEqual([200]);
  expect(answers.filter((s) => s !== 200 && s !== 202)).toEqual([]);
  await sane(page, errors);
});

test("while the model is being built the kit's bar says so, then the file saves", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  let first = true;
  await page.route(`${API}/research/deep/TCS/workbook*`, async (route) => {
    if (first) {
      first = false;
      await route.fulfill({ status: 202, contentType: "application/json", headers: { "Retry-After": "3" },
        json: { preparing: true, retry_after: 3, message: "Preparing Tata Consultancy Services Ltd's Excel model: building its figures." } });
      return;
    }
    await route.fallback();
  });
  const errors = await open(page, COMPANY, "Key numbers", as(1, phone));
  const button = page.getByRole("button", { name: "Excel model" });
  await expect(button).toBeVisible({ timeout: 30_000 });
  const saved = page.waitForEvent("download", { timeout: 120_000 });
  await button.click();
  await expect(page.getByText(/Preparing .*'s Excel model: building its figures/)).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole("button", { name: "Making the model…" })).toBeVisible();
  await shoot(page, "feat207xls-preparing", phone);
  const file = await saved;
  expect(file.suggestedFilename()).toMatch(/\.xlsx$/);
  await expect(page.getByText(/Preparing .*'s Excel model/)).toHaveCount(0);
  await sane(page, errors);
});

test("the deck's page-13 audience gets what the price assumes in its Excel model", async ({ page }) => {
  // the fake world's admin (COMPANY_ASSUMES_AUDIENCE's default is admin): the server's file, read as the page would save it
  const headers = { Authorization: `Bearer ${session.access_token}` };
  let r = await page.request.get(`${API}/research/deep/TCS/workbook`, { headers });
  for (let i = 0; i < 30 && r.status() === 202; i++) { await page.waitForTimeout(2000); r = await page.request.get(`${API}/research/deep/TCS/workbook`, { headers }); }
  expect(r.status()).toBe(200);
  expect(r.headers()["content-type"]).toContain("spreadsheetml");
  const files = unzip(Buffer.from(await r.body()));
  whole(files);
  const valuation = sheet(files, "Valuation");
  expect(valuation).toContain("What today's price assumes");
  const dcf = DCF.map((n) => sheet(files, n));
  for (const x of dcf) expect(x).toContain("StratLab puts no value on any share");
  for (const x of [valuation, ...dcf]) expect(x).not.toMatch(/Value a share at your inputs|fair value/i);
});

test("a plan without company decks: the menu's Excel model says where it is, and the server refuses it", async ({ page }, info) => {
  const phone = info.project.name === "phone";
  const errors = await open(page, COMPANY, "Key numbers", as(4, phone));
  await page.getByRole("button", { name: "Excel model" }).click();
  await expect(page.getByText(/A company's Excel model is on Basic/)).toBeVisible();
  const r = await page.request.get(`${API}/research/deep/TCS/workbook`, { headers: { Authorization: `Bearer feat207xls-${8 + (phone ? 1 : 0)}` } });
  expect(r.status()).toBe(402);
  expect(await r.text()).toContain("Excel model is on Basic");
  await sane(page, errors);
});
