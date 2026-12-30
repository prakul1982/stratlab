import { expect, test } from "@playwright/test";
import { open, sane } from "./pages-kit";
import { cardOf, openAll, openRow } from "./calm-kit";

// Release 241, Positioning: who is bought and who is sold over every stored day, and the nearest options, over everything the page had. One bar of filters drives the picture and the tables.
test("the picture draws the days and the strikes, and the filters drive it and the tables below", async ({ page }) => {
  const errors = await open(page, "/trade/positioning", "Positioning");
  const pic = page.getByTestId("pos-picture"), bar = page.getByTestId("filter-bar"), lines = page.getByTestId("pos-lines"), strikes = page.getByTestId("strikes-picture");
  await expect(lines.locator("path").first()).toBeVisible({ timeout: 30_000 });
  await expect(strikes.locator("rect").first()).toBeVisible({ timeout: 30_000 });
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: three cards, the first named by the day in a sentence; the two strips of figures are four same boxes, two cash tiles and five tiles of the chain)
  await expect(pic.getByTestId("pos-lines-card").getByRole("heading", { level: 2 })).toContainText(/^Foreign funds have (sold|bought)/);
  await expect(pic.getByTestId("pos-day").locator("[data-testid^=pos-who-]")).toHaveCount(4);
  await expect(pic.getByTestId("pos-cash-tiles").getByRole("listitem")).toHaveCount(2);
  await expect(pic.getByTestId("pos-chain-tiles").getByRole("listitem")).toHaveCount(5);
  await expect(pic).toContainText("Max pain");
  // the contracts the page is about: the participant table under the picture follows the same filter, and the other way round
  await openRow(page, "pos-part");          // the page's tables are under the picture; the filters drive them all the same
  await bar.getByLabel("Contracts", { exact: true }).selectOption("stk fut");
  await expect(pic).toContainText(/stock futures/);                 // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the words stand in the card's note now, in small letters)
  await expect(page.getByRole("radiogroup", { name: "Index or stock contracts" }).getByRole("radio", { name: "Stock" })).toBeChecked();
  await expect(page).toHaveURL(/seg=stk/);
  await page.getByRole("radiogroup", { name: "Index or stock contracts" }).getByRole("radio", { name: "Index" }).click()          /* the switch stands on the card now, one for the boxes and the table */;
  await expect(bar.getByLabel("Contracts", { exact: true })).toHaveValue("idx fut");
  await bar.getByRole("button", { name: /^More filters/ }).click();
  await bar.getByLabel("Count").selectOption("vol");
  await expect(page.getByRole("radiogroup", { name: "Open interest or volume" }).getByRole("radio", { name: "Traded" })).toBeChecked();
  // the option chain and what is drawn at each strike: the picture and the chain's own card together
  await bar.getByLabel("Option chain", { exact: true }).selectOption("BANKNIFTY");
  await expect(strikes).toHaveAttribute("data-name", "BANKNIFTY", { timeout: 30_000 });
  await openRow(page, "pos-chain");
  await expect(page.getByTestId("chain-facts")).toContainText(/spot 5[45],\d{3}/, { timeout: 30_000 });
  await bar.getByLabel("At each strike").selectOption("vol");
  await expect(page.getByTestId("chain-facts").getByRole("radio", { name: "Volume" })).toBeChecked();
  await expect(page.getByTestId("chain-facts").getByRole("columnheader", { name: "Call OI" })).toBeVisible();      // every strike's figures, nothing to press for them
  await expect(page.getByTestId("filter-chips").getByRole("listitem")).toHaveCount(4);                       // the chain, the count, the strikes, and Clear
  await bar.getByRole("button", { name: "Clear" }).click();
  await expect(bar.getByLabel("Option chain", { exact: true })).toHaveValue("NIFTY");
  // the picture's own choices, and the days as a file
  const n = Number(await lines.getAttribute("data-n"));
  await bar.getByLabel("Show", { exact: true }).selectOption("net");
  await expect(pic).toContainText(/contracts bought less sold/);
  // any two days held ("Custom…"): the lines, the days' own table and its file are those days
  await bar.getByLabel("Period", { exact: true }).selectOption("custom");
  const ends = (await page.getByText(/^Anything from .* to \d/).innerText()).replace(/^Anything from |\.$/g, "").split(" to ").map((d) => Date.parse(`${d} UTC`));
  const day = (t: number) => { const d = new Date(t); return `${d.getUTCDate()} ${d.toLocaleString("en-GB", { month: "short", timeZone: "UTC" }).slice(0, 3)} ${d.getUTCFullYear()}`; }, third = (ends[1] - ends[0]) / 3;
  await page.getByRole("textbox", { name: "Period, from" }).fill(day(ends[0] + third));
  await page.getByRole("textbox", { name: "Period, to" }).fill(day(ends[1] - third));
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByTestId("filter-chips")).toContainText(/Period .* to /);
  await expect.poll(async () => Number(await lines.getAttribute("data-n"))).toBeLessThan(n);
  const kept = Number(await lines.getAttribute("data-n"));
  await openRow(page, "pos-days");
  await expect(page.getByRole("table", { name: "The days drawn" }).locator("tbody tr")).toHaveCount(kept);
  const [file] = await Promise.all([page.waitForEvent("download"), cardOf(page, "pos-days").getByRole("button", { name: /CSV|Download/ }).click()]);
  expect(file.suggestedFilename()).toMatch(/^stratlab-.*\.csv$/);
  // every card the page had, a part each
  await openAll(page);
  for (const t of ["India VIX", "FII and DII cash market", "Put-call ratio by index", "History", "How to read this"]) await expect(page.getByTestId("behind").getByRole("heading", { level: 2, name: t, exact: true })).toBeVisible();
  await expect(page.getByTestId("vix-figs")).toBeVisible();
  await expect(page.getByTestId("cash-status")).toBeVisible();
  for (const id of ["part-table", "pcr-table", "chain-facts", "history-source", "chain-history-source"]) await expect(page.getByTestId(id).first()).toBeVisible({ timeout: 30_000 });
  await sane(page, errors);
});

// The overhaul (30 Dec): one same box for each kind of trader, and its figures are the exchange's own; calls blue and puts gold; every part a box.
test("the four boxes say what the server gave, bought and sold make the whole, and every table is a box that opens", async ({ page }) => {
  type Row = Record<string, number | string>;
  const read = page.waitForResponse((r) => /\/trade\/positioning\?/.test(r.url()) && r.request().resourceType() !== "document");
  const errors = await open(page, "/trade/positioning", "Who holds what");
  const s = await (await read).json() as { participants: { oi: Row[]; vol: Row[] } }, num = (t: string) => Number(t.replace(/[^\d]/g, ""));
  const say = async (rows: Row[], k: string) => {
    for (const id of ["fii", "client", "dii", "pro"]) {
      const row = rows.find((r) => r.id === id)!, box = page.getByTestId(`pos-who-${id}`), [long, short] = [Number(row[`${k}_long`]), Number(row[`${k}_short`])];
      const [b, sold] = [await box.getByText(/^[\d,]+ bought$/).innerText(), await box.getByText(/^[\d,]+ sold$/).innerText()];
      expect([num(b), num(sold)], id).toEqual([long, short]);
      const net = box.locator("dl > div").first();
      expect(num(await net.locator("dd").innerText()), `${id}, bought less sold`).toBe(Math.abs(long - short));
      if (long !== short) await expect(net.locator("dd")).toContainText(long > short ? "+" : "−");
      if (long + short) await expect(box).toContainText(`${((long / (long + short)) * 100).toFixed(1)}% bought`);
    }
  };
  await say(s.participants.oi, "fut_idx");
  await page.getByRole("radiogroup", { name: "Index or stock contracts" }).getByRole("radio", { name: "Stock" }).click();
  await say(s.participants.oi, "fut_stk");
  await page.getByRole("radiogroup", { name: "Open interest or volume" }).getByRole("radio", { name: "Traded" }).click();
  await expect(page.getByTestId("pos-holds")).toContainText(/stock futures traded/);
  await say(s.participants.vol, "fut_stk");
  // calls and puts in two colours that mean neither good nor bad
  const strikes = page.getByTestId("strikes-picture"), fill = (c: string) => strikes.locator(c).first().evaluate((e) => getComputedStyle(e).fill);
  await expect(strikes.locator(".pos-c").first()).toBeVisible({ timeout: 30_000 });
  const [call, put, up, down] = [await fill(".pos-c"), await fill(".pos-p"), ...await page.evaluate(() => ["--up", "--down"].map((v) => { const i = document.createElement("i"); i.style.color = `var(${v})`; document.body.append(i); const c = getComputedStyle(i).color; i.remove(); return c; }))];
  expect(new Set([call, put, up, down]).size).toBe(4);
  // eight boxes, all shut; each opens under its row
  const ids = ["pos-part", "pos-days", "pos-chain", "pos-cash", "pos-pcr", "india-vix", "pos-history", "pos-read"];
  for (const id of ids) await expect(page.locator(`[data-row="${id}"]`)).toHaveAttribute("aria-expanded", "false");
  for (const id of ids) await openRow(page, id);
  await expect(page.locator('[id="pos-read"]')).toContainText("mutual funds, insurers and banks");
  await sane(page, errors);
});
