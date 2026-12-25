import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { open, sessionAs } from "./pages-kit";

// f4: a theme's Excel workbook beside the deck downloads. Pro (export-16/17 in tests/fake_db.py) downloads it; for Free (export-20/21) the
// button says it is on Basic without asking the server. (changed on purpose, R211, the owner 24 Dec: the page's "What changed" card is gone
// for everyone, so both tests check it is not there)

const THEME = "/research/themes?region=IN&q=" + encodeURIComponent("India steel and mining");
const pro = (phone: boolean) => { const i = 16 + (phone ? 1 : 0); return sessionAs(`export-${i}`, `u-export-${i}`, `export${i}@example.com`); };
const free = (phone: boolean) => { const i = 20 + (phone ? 1 : 0); return sessionAs(`export-${i}`, `u-export-${i}`, `export${i}@example.com`); };

test.afterEach(async ({ page }) => { await page.unrouteAll({ behavior: "ignoreErrors" }); });

test("theme: Pro has no 'What changed' card and saves the theme as an Excel workbook", async ({ page }, info) => {
  test.setTimeout(240_000);
  const phone = info.project.name === "phone";
  // (changed on purpose, e2e198: rm199 serves the engine's page, whose ready line is "Figures from the theme's model", not v1's "The whole chain in one table")
  const errors = await open(page, THEME, "Figures from the theme's model", pro(phone));
  await expect(page.getByRole("heading", { name: "What changed" })).toHaveCount(0);
  const box = page.getByTestId("theme-downloads");
  await box.getByRole("button", { name: "Download" }).click();       // (changed on purpose, rel219: the theme's files are in one menu)
  const [file] = await Promise.all([page.waitForEvent("download"), box.getByRole("button", { name: "Workbook (Excel)" }).click()]);
  expect(file.suggestedFilename()).toMatch(/^StratLab - India steel and mining theme \(India\) - \d{1,2} [A-Z][a-z]{2} \d{4}\.xlsx$/i);
  const bytes = await readFile((await file.path())!);
  expect(bytes.subarray(0, 2).toString()).toBe("PK");
  const text = bytes.toString("latin1");
  // (changed on purpose, R211, the owner 24 Dec: the workbook is made from the deck's model, a sheet only where the model holds something for
  // it; the cover, the summary, the companies and the method are always there, with the summary's charts)
  for (const part of ["xl/worksheets/sheet4.xml", "xl/styles.xml", "xl/charts/chart1.xml"]) expect(text).toContain(part);
  expect(errors).toEqual([]);
});

test("theme: Free has no 'What changed' card, and the workbook's lock", async ({ page }, info) => {
  test.setTimeout(240_000);
  const phone = info.project.name === "phone";
  let asked = 0;
  await page.route("**/research/theme-dive/workbook?*", (r) => { asked++; return r.fallback(); });
  // (changed on purpose, e2e198: rm199 serves the engine's page, whose ready line is "Figures from the theme's model", not v1's "The whole chain in one table")
  const errors = await open(page, THEME, "Figures from the theme's model", free(phone));
  await expect(page.getByRole("heading", { name: "What changed" })).toHaveCount(0);
  await page.getByTestId("theme-downloads").getByRole("button", { name: "Download" }).click();       // (changed on purpose, rel219)
  await page.getByTestId("theme-downloads").getByRole("button", { name: "Workbook (Excel)" }).click();
  await expect(page.getByTestId("theme-workbook-lock")).toContainText("A theme's workbook (Excel) is on the Basic plan");
  expect(asked).toBe(0);
  expect(errors).toEqual([]);
});
