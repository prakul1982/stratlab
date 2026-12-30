import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { moreFilters, openRow, typeCustom } from "./calm-kit";
import { API, HOLDINGS_FILES, open, sane, sessionAs, touchable } from "./pages-kit";

// Release 246, My Holdings: the value against the money put in, what it is made of and the sectors lead; the list is one press away and the other tables are
// closed rows under them. Each project has its own fake account.
const FILE = `${HOLDINGS_FILES}zerodha_kite_holdings.csv`;
const who = (n: number) => ({ auth: { Authorization: `Bearer load-${n}` }, s: sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`) });

test("what is held is drawn: its days, its blocks and its sectors, and every filter acts on the picture and the list", async ({ page, request }, info) => {
  const { auth, s } = who(info.project.name === "phone" ? 98 : 95);
  await request.put(`${API}/me/prefs`, { headers: auth, data: { focus: "both", level: "some", space: "all" } });
  const r = await request.post(`${API}/holdings/import`, { headers: auth, data: { filename: "holdings.csv", data: `data:text/csv;base64,${readFileSync(FILE).toString("base64")}`, mode: "replace" } });
  expect(r.ok(), await r.text()).toBeTruthy();
  const view = await (await request.get(`${API}/holdings`, { headers: auth })).json(), n = view.rows.length as number;
  const errors = await open(page, "/holdings", "What you own", s);
  const pic = page.getByTestId("holdings-picture"), map = page.getByTestId("holdings-map"), bar = page.getByTestId("filter-bar"), value = page.getByTestId("holdings-value");
  // the totals are the server's own, to the rupee
  const rupees = (v: number) => `₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(v)}`;
  await expect(value).toHaveText(rupees(view.totals.value));
  await expect(pic.getByRole("table", { name: "What you hold, in figures" })).toContainText(rupees(view.totals.invested));
  await expect(page.getByTestId("holdings-lines").getByRole("img")).toHaveAttribute("aria-label", /Worth: ₹.*Money put in: ₹/);
  await expect(page.getByTestId("holdings-made")).toContainText("a holdings file has no buy dates");
  await expect(map.locator("[data-block]")).toHaveCount(n);
  // (changed on purpose, 30 Dec 2026: every sector is said once, in "By sector" below; the picture draws them only while filters leave some holdings)
  await expect(page.getByTestId("holdings-sectors")).toHaveCount(0);
  await expect(page.getByTestId("h-sector-rows").locator(".kb-row")).toHaveCount(view.allocation.length);
  // the lines: the gain, the same money in the index, and any two days typed
  await pic.getByLabel("Show", { exact: true }).selectOption("pct");
  await pic.getByLabel("Compare", { exact: true }).selectOption("nifty50");
  await expect(page.getByTestId("holdings-lines").getByRole("img")).toHaveAttribute("aria-label", /The same money in the NIFTY 50: [+−]?[\d.]+%/);
  await typeCustom(page, "holdings-period", "2 Mar 2026", "30 Sep 2026");
  await expect(page).toHaveURL(/p=c%3A2026-03-02\.\.2026-09-30/);
  await expect(page.getByTestId("holdings-lines").getByRole("img")).toHaveAttribute("aria-label", /2 Mar 2026 to 30 Sep/);
  // a sector's block leaves that sector, here and in the list
  await pic.getByLabel("Group by", { exact: true }).selectOption("sector");
  await expect(map.locator("[data-block]")).toHaveCount(view.allocation.length);
  const top = view.allocation[0] as { sector: string; count: number };
  await map.locator(`[data-block="${top.sector}"]`).click();
  await expect(map.locator("[data-block]")).toHaveCount(top.count);
  await expect(pic).toContainText(top.count === 1 ? "Value of this one" : `Value of these ${top.count}`);
  await page.getByRole("radiogroup", { name: "Show my holdings as" }).getByRole("radio", { name: "List" }).click();
  const list = page.getByRole("table", { name: "Positions" }).locator("tbody tr");
  await expect(list).toHaveCount(top.count);
  await bar.getByRole("button", { name: "Clear" }).click();
  await expect(list).toHaveCount(n);
  // a gain typed by hand (changed on purpose, 30 Dec 2026: on a phone every filter is behind More filters)
  if (info.project.name === "phone") await moreFilters(page);
  await bar.getByLabel("Gain or loss", { exact: true }).selectOption("custom");
  await bar.getByRole("textbox", { name: /^Gain or loss/ }).nth(1).fill("0");
  await bar.getByRole("button", { name: "Apply" }).click();
  const down = view.rows.filter((x: { pnl_pct: number | null }) => x.pnl_pct != null && x.pnl_pct <= 0).length;
  if (down) await expect(list).toHaveCount(down);
  await bar.getByRole("button", { name: /^Remove Gain/ }).click();
  await expect(page.getByRole("button", { name: "Download CSV" }).first()).toBeVisible();
  if (info.project.name === "phone") await touchable(page);
  await sane(page, errors);
});

test("everything the page had is a press away, and an answer to a file is said on the page", async ({ page, request }, info) => {
  const { auth, s } = who(info.project.name === "phone" ? 107 : 101);
  await request.put(`${API}/me/prefs`, { headers: auth, data: { focus: "both", level: "some", space: "all" } });
  await request.delete(`${API}/holdings`, { headers: auth });
  // nothing held: the forms are on the page itself, nothing is drawn, and nothing made up stands in its place
  const errors = await open(page, "/holdings", "No holdings yet", s);
  await expect(page.getByTestId("holdings-picture")).toHaveCount(0);
  await expect(page.getByText("Pick your broker", { exact: true }).first()).toBeVisible();
  await expect(page.getByRole("radio", { name: "X-ray" })).toBeDisabled();
  await page.getByRole("button", { name: "Add a stock" }).click();
  await expect(page.locator("#h-add input").first()).toBeFocused();
  await page.getByLabel("Holdings file", { exact: true }).setInputFiles(FILE);
  await expect(page.getByTestId("holdings-result")).toContainText(/stocks? saved/, { timeout: 20_000 });
  await expect(page.getByTestId("holdings-picture")).toBeVisible({ timeout: 20_000 });
  // the title row's boxes: the import with its broker guide, and a stock by hand
  await page.getByTestId("holdings-import").click();
  const box = page.getByRole("group", { name: "Import from your broker" });
  await expect(box.getByLabel("Holdings file", { exact: true })).toBeAttached();
  await expect(box.getByText("Pick your broker", { exact: true })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(box).toHaveCount(0);
  await page.getByTestId("holdings-add").click();
  await expect(page.getByRole("group", { name: "Add a stock by hand" }).getByLabel("Quantity")).toBeVisible();
  await page.keyboard.press("Escape");
  // (changed on purpose, 30 Dec 2026, Holdings as approved: a bar for each stock's gain, a box for each sector, and the file with its two buttons)
  for (const id of ["h-summary", "h-sectors", "h-file", "h-made"]) await openRow(page, id);
  await expect(page.getByTestId("h-gains")).toBeVisible();
  await expect(page.getByRole("group", { name: "Holdings by sector" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Import again" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Delete my holdings" })).toBeVisible();
  await sane(page, errors);
});
