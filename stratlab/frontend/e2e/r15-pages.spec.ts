import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { HOLDINGS_FILES, MF, open, sane, sessionAs } from "./pages-kit";
import { holdingsBox, openRow, rowCount } from "./calm-kit";

const API = process.env.E2E_API ?? "http://127.0.0.1:8765";

// R15 (owner's screenshots of 7 Nov): page fixes. Each test names its item.

test("R15 #1: More in Money starts open, and still folds", async ({ page }) => {
  // (updated on purpose, LIVE7B-014: "More in Money" listed the side menu's Money entries again; Money home is its two summaries, the
  // menu reaches every Money page)
  const errors = await open(page, "/money", "Your money");
  await expect(page.getByTestId("more-tools")).toHaveCount(0);
  if (page.viewportSize()!.width > 900) await expect(page.locator(".sidebar").getByRole("link", { name: /Portfolio|Tax|Plan/ }).first()).toBeVisible();
  await sane(page, errors);
});

// (changed on purpose, site87, owner: no "Show more" on any list: every sale is in the table, a block sized to the screen)
test("R15 #7: US stocks tax's Each sale in rupees shows every sale, with no Show more", async ({ page }) => {
  // 13 sales in the year (the fake world has none): the page's own reply with rows put in
  await page.route((u) => u.href.startsWith(API) && u.pathname === "/money/us-tax", async (r) => {
    const res = await r.fetch();
    const d = await res.json();
    const rate = { rate: 88.35, on: "2025-09-30", fallback: false };
    d.trades = [{ id: "t1", d: "2025-09-10", side: "B", sym: "SYM1", qty: 2, price: 500 }];
    if (Array.isArray(d.years) && d.years[0]) {
      d.fy = d.years[0].fy;
      d.years[0].rows = Array.from({ length: 13 }, (_, i) => ({ symbol: `SYM${i + 1}`, bought: "2025-09-10", sold: "2025-10-13", qty: 2, cost_usd: 1000, sale_usd: 1010,
        rate_buy: rate, rate_sell: rate, cost: 88350, indexed_cost: null, sale: 89234, gain: 884, term: "ST", rate: null, bucket: "slab" }));
      d.years[0].count = 13;
    }
    d.locked = false;
    await r.fulfill({ response: res, json: d });
  });
  const errors = await open(page, "/money/us-tax", "Each sale, in rupees");
  // (changed on purpose, 30 Dec 2026, US stocks tax as approved: a row a sale in place of the table's)
  await expect(page.getByRole("group", { name: "US sales in rupees" }).getByTestId("us-sale").filter({ hasText: /SYM\d+/ })).toHaveCount(13);
  await expect(page.getByText("Showing 10 of 13.")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Show \d+ more$/ })).toHaveCount(0);
  await sane(page, errors);
});

test("R15 #3: Where you stand is one sum, net worth = what you own less what you owe; the history opens every snapshot", async ({ page }, info) => {
  // (changed on purpose, 30 Dec 2026, Net worth as approved: the headline and its small table are one sum of three boxes, which is the first card)
  const errors = await open(page, "/money/net-worth?open=stand", "Where you stand");
  const card = page.getByRole("group", { name: "Totals" }), sum = card.getByRole("list", { name: "Where you stand" });
  const box = (id: string) => sum.getByTestId(id), rupees = async (id: string) => Number((await box(id).locator("b").first().innerText()).replace(/[^\d]/g, ""));
  for (const id of ["nw-net", "nw-own", "nw-owe"]) await expect(box(id)).toHaveCount(1);
  expect(await rupees("nw-net")).toBe((await rupees("nw-own")) - (await rupees("nw-owe")));
  if (info.project.name === "desktop") {
    // balanced edge to edge: the net worth on the left, what you owe ends at the card's right edge
    const [c, f, t] = [await card.boundingBox(), await box("nw-net").boundingBox(), await box("nw-owe").boundingBox()];
    expect(f!.x).toBeLessThan(c!.x + c!.width / 3);
    expect(t!.x + t!.width).toBeGreaterThan(c!.x + c!.width - 60);
  }
  // the history has a tab of its own, with how many snapshots there are
  const history = page.locator("#history");
  await expect(rowCount(page, "history")).toHaveText(/^\d+$/);
  await openRow(page, "history");
  const every = history.getByRole("button", { name: "See every date" });
  if (await every.count()) await every.click();                       // folded only where a line is drawn (three snapshots or more)
  await expect(history.getByTestId("nw-snapshots").getByRole("table", { name: "The history's snapshots" })).toBeVisible();
  await sane(page, errors);
});

test("R15 #12: the breadth table is in the kit's colours on the Invest home and the Breadth page", async ({ page }) => {
  let errors = await open(page, "/invest?open=breadth", "Market breadth");          // (changed on purpose, Release 241, owner: the address picks the part read here)
  const card = page.getByTestId("breadth-card");
  const rose = card.getByRole("row").filter({ hasText: "Rose / fell" }).first();
  await expect(rose.locator(".k-up").first()).toBeVisible({ timeout: 30_000 });
  await expect(rose.locator(".k-down").first()).toBeVisible();
  const hl = card.getByRole("row").filter({ hasText: "52-week highs / lows" }).first();
  await expect(hl.locator(".k-up, .k-down").first()).toBeVisible();
  const p50 = card.getByRole("row").filter({ hasText: "Above 50-day average" }).first();
  const share = p50.locator("td .k-up, td .k-down").first();
  await expect(share).toBeVisible();
  const v = parseFloat((await share.innerText()).replace(/[^\d.]/g, ""));
  await expect(share).toHaveClass(v > 50 ? /k-up/ : /k-down/);
  await sane(page, errors);
  errors = await open(page, "/invest/breadth?open=today", "Above 50-day average");
  const row = page.getByRole("row").filter({ hasText: "Above 50-day average" }).first();
  // (updated on purpose (R61, owner: "share above the 50-day average coloured on both pages"): the share itself is green above half and red
  // below on the Breadth page too, by the home card's rule; fix9 had drawn it plain)
  const pageShare = row.locator("td .k-up, td .k-down").first();
  await expect(pageShare).toBeVisible({ timeout: 30_000 });
  const pv = parseFloat((await pageShare.innerText()).replace(/[^\d.]/g, ""));
  await expect(pageShare).toHaveClass(pv > 50 ? /k-up/ : /k-down/);
  // the 20- and 200-day shares stay plain levels (fix9, LIVE9A-016)
  await expect(page.getByRole("row").filter({ hasText: "Above 200-day average" }).first().locator("td > span > span.k-up, td > span > span.k-down")).toHaveCount(0);
  await expect(page.getByRole("row").filter({ hasText: "Rose / fell" }).first().locator(".k-up").first()).toBeVisible();
  await sane(page, errors);
});

test("R15 #15: the deep dive has no Holders and deals card", async ({ page }) => {
  // (changed on purpose, 30 Dec 2026, the Full analysis as approved: its parts are boxes, the checklist is the one called Quality checks; ?open=all shows every part)
  const errors = await open(page, "/research/IN/RELIANCE/deep?open=all", "Quality checks");
  await expect(page.getByRole("heading", { name: "Quality checks" }).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("heading", { name: "Holders and deals" })).toHaveCount(0);
  await sane(page, errors);
});

test("R15 #16, #17: Market today's mood: the headlines read sits under the mood; FII/DII and Volatility are coloured text, one height", async ({ page }, info) => {
  // five days of flows (the fake world has one), so the two tables pair up side by side as on the live site
  await page.route((u) => u.href.startsWith(API) && u.pathname === "/research/pulse/mood", async (r) => {
    const res = await r.fetch();
    const d = await res.json();
    if (d.flows?.rows?.length) {
      const one = d.flows.rows[0];
      d.flows.rows = ["2026-10-22", "2026-10-23", "2026-10-26", "2026-10-27", one.day].map((day, i) => ({ ...one, day, fii: one.fii + i * 311, dii: one.dii - i * 207 }));
    }
    await r.fulfill({ response: res, json: d });
  });
  const errors = await open(page, "/research/pulse?open=all", "FII and DII, cash market");          // (changed on purpose, Release 241, owner: the address picks the part read here)
  // #17: "What the headlines say" right after the mood card, before the tables
  const order = await page.locator("main h2").allInnerTexts();
  const said = order.findIndex((t) => t.startsWith("What the headlines say"));
  const flows = order.findIndex((t) => t.startsWith("FII and DII"));
  // (changed on purpose, Release 246, owner: the important parts are always open and the rest are tabs; the day in words is the first part, the headlines read a tab)
  expect(said, order.join(" | ")).toBeGreaterThan(-1);
  expect(order.findIndex((t) => t.startsWith("The mood")), order.join(" | ")).toBeLessThan(said);
  expect(said).toBeLessThan(flows);
  expect(said).toBeLessThan(order.findIndex((t) => t.startsWith("Volatility")));
  // #16: no pills, coloured figures, a bold total, and the two cards one height side by side
  for (const id of ["pulse-flows", "pulse-risk"]) {
    await expect(page.getByTestId(id).locator(".k-delta")).toHaveCount(0);
    await expect(page.getByTestId(id).locator("td .k-up, td .k-down").first()).toBeVisible();
  }
  const total = page.getByTestId("pulse-flows").locator("tfoot td").first();
  expect(Number(await total.evaluate((el) => getComputedStyle(el).fontWeight))).toBeGreaterThanOrEqual(600);
  // (changed on purpose, Release 241, owner: every table is a row of one card and opens in place, one under the other, so the two no longer stand side by side at one height;
  // each has the card's whole width instead)
  if (info.project.name === "desktop") {
    const [a, b] = [await page.getByTestId("pulse-flows").boundingBox(), await page.getByTestId("pulse-risk").boundingBox()];
    expect(Math.abs(a!.x - b!.x)).toBeLessThan(2);
    expect(Math.abs(a!.width - b!.width)).toBeLessThan(2);
    expect(b!.y).toBeGreaterThanOrEqual(a!.y + a!.height);
  }
  await sane(page, errors);
  // the mood is read again behind the page (stale-while-revalidate): a read still in flight when the test ends is let go, not failed on
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("R15 #11: Results' Implied column only on days with an F&O stock; a non-F&O row says Not F&O; F&O rows fill in", async ({ page }, info) => {
  // (changed on purpose, the redesign of 30 Dec 2026: the tables a day are the page's List, over both weeks here)
  const errors = await open(page, "/research/results?region=IN&scope=all&look=list&when=both", "Results this week and next");
  await expect(page.getByTestId("results-count")).toHaveText("20 companies", { timeout: 30_000 });
  await expect(page.getByText("Reading the option prices")).toHaveCount(0, { timeout: 20_000 });
  const tables = page.getByRole("table", { name: /^Results on/ });
  const n = await tables.count();
  let withFo = 0, without = 0;
  for (let i = 0; i < n; i++) {
    const t = tables.nth(i);
    const fo = await t.getByText("F&O", { exact: true }).count();
    const implied = info.project.name === "desktop" ? t.getByRole("columnheader").filter({ hasText: "Implied" }) : t.getByText(/^(Implied|Not F&O)/);
    if (fo > 0) {
      withFo++;
      if (info.project.name === "desktop") await expect(implied).toHaveCount(1);
      await expect(t.getByText(/^±\d+\.\d%$/).first()).toBeVisible();
      const plain = await t.getByRole("row").count() - 1 - fo;
      if (plain > 0 && info.project.name === "desktop") await expect(t.getByText("Not F&O").first()).toBeVisible();
    } else {
      without++;
      await expect(implied, "no Implied column on a day with no F&O stock").toHaveCount(0);
    }
  }
  expect(withFo, "the world has a day with F&O stocks").toBeGreaterThan(0);
  expect(without, "...and a day without").toBeGreaterThan(0);
  await sane(page, errors);
});

test("R15 #13: Find a company's search spans its card, the chips under it", async ({ page }, info) => {
  test.skip(info.project.name === "phone", "a phone's box is the card's width anyway");
  // (changed on purpose, 30 Dec 2026, picture 57: the box needs no title of its own, and India or the US stands before the search in one row)
  const errors = await open(page, "/research", "Look up a company");
  const card = page.getByTestId("lookup-find");
  const [c, box] = [await card.boundingBox(), await card.getByRole("combobox").or(card.locator("input")).first().boundingBox()];
  expect(box!.width).toBeGreaterThan(c!.width * 0.7);
  expect(c!.x + c!.width - (box!.x + box!.width), "the search ends where its card does").toBeLessThan(40);
  await sane(page, errors);
});

test("R15 #4: Holdings' import is one row, the upload and a chip a connected broker; a chip reads it now with the loading bar; Add or Start again once a file is picked", async ({ page }, info) => {
  // two brokers connected (the fake world's owner has none): the page's own reply with them put in
  await page.route((u) => u.href.startsWith(API) && u.pathname === "/holdings", async (r) => {
    if (r.request().method() !== "GET") return r.fallback();
    const res = await r.fetch();
    const d = await res.json();
    d.zerodha = { live: true, count: 13, read_at: "2026-10-27T22:00:00+05:30" };
    d.brokers = [{ key: "upstox", name: "Upstox", live: true, count: 3, read_at: "2026-10-28T10:55:00+05:30" }, { key: "dhan", name: "Dhan", live: false, count: 2, read_at: "2026-10-28T01:00:00+05:30" }];
    await r.fulfill({ response: res, json: d });
  });
  let release: () => void = () => undefined;
  const held = new Promise<void>((ok) => { release = ok; });
  await page.route((u) => u.href.startsWith(API) && u.pathname === "/connect/upstox/refresh", async (r) => { await held; await r.fulfill({ json: { count: 3 } }); });
  const errors = await open(page, "/holdings", "What you own");
  // (changed on purpose, Release 246, the calm rule: with holdings the import is a box under its button in the title row)
  const card = await holdingsBox(page, "import");
  const upload = card.locator("label.k-upload");
  const up = card.getByTestId("upstox-refresh");
  await expect(up).toContainText("Upstox");
  await expect(card.getByTestId("zerodha-refresh")).toContainText("Zerodha");
  await expect(card.getByTestId("dhan-refresh")).toContainText("Dhan");
  if (info.project.name === "desktop") {
    // (the box is narrower than the page: the first chip is beside the button, the others may wrap under it)
    const [a, b] = [await upload.boundingBox(), await card.getByTestId("zerodha-refresh").boundingBox()];
    expect(Math.abs((a!.y + a!.height / 2) - (b!.y + b!.height / 2)), "the chips sit on the upload button's row").toBeLessThan(6);
  }
  // no Add / Start again before a file is picked
  await expect(card.getByRole("radio", { name: "Add to my holdings" })).toHaveCount(0);
  // a tap on a chip reads that broker, its loading bar in the chip meanwhile
  await up.getByRole("button", { name: "Read from Upstox now" }).click();
  await expect(up.getByTestId("cell-working")).toBeVisible();
  release();
  await expect(page.getByText("Read 3 holdings from Upstox.")).toBeVisible({ timeout: 15_000 });
  await expect(up.getByTestId("cell-working")).toHaveCount(0);
  // a file picked: its name with Add (chosen) or Start again, Read and Cancel
  await card.getByLabel("Holdings file", { exact: true }).setInputFiles(HOLDINGS_FILES + "upstox_holdings.csv");
  const pending = card.getByTestId("holdings-pending");
  await expect(pending).toContainText("upstox_holdings.csv");
  await expect(pending.getByRole("radio", { name: "Add to my holdings" })).toBeChecked();
  await pending.getByRole("button", { name: "Cancel" }).click();
  await expect(card.getByRole("radio", { name: "Add to my holdings" })).toHaveCount(0);
  await sane(page, errors);
  // the page reads its holdings again on its own; a read still in the route when the test ends is not a result of the test
  await page.unrouteAll({ behavior: "ignoreErrors" });
});

test("R15 #6: Mutual funds' upload is one row (pick, read, the files so far); the file's choices come once it is picked", async ({ page }, info) => {
  const errors = await open(page, "/money/mutual-funds", "Upload your statement");
  const form = page.getByRole("form", { name: "Upload your statement" });
  const pick = form.locator("label.k-upload");
  const read = form.getByRole("button", { name: "Read my funds" });
  await expect(read).toBeDisabled();
  if (info.project.name === "desktop") {
    const [a, b] = [await pick.boundingBox(), await read.boundingBox()];
    expect(Math.abs(a!.y - b!.y), "pick and read on one row").toBeLessThan(6);
  }
  await expect(page.getByRole("radio", { name: "Add to my funds" })).toHaveCount(0);
  await expect(page.getByText("Pick your statement first.")).toHaveCount(0);       // the hint is the button's title now
  await form.getByLabel("CAS PDF or CSV file").setInputFiles(MF + "synthetic_cas.pdf");
  await expect(form.getByTestId("mf-picked")).toContainText("synthetic_cas.pdf");
  await expect(form.getByLabel("PDF password")).toBeVisible();
  await expect(read).toBeEnabled();
  await sane(page, errors);
});

test("R15 #7 (item 5): Your schemes: one-line names, one muted note each, Download CSV on the card's head row", async ({ page, request }, info) => {
  const n = (info.repeatEachIndex % 6) * 2 + (info.project.name === "phone" ? 1 : 0);
  const who = { token: `r15-${n}`, id: `u-r15-${n}`, email: `r15${n}@example.com` };
  const auth = { Authorization: `Bearer ${who.token}` };
  expect((await request.delete(`${API}/money/mutual-funds`, { headers: auth })).ok()).toBeTruthy();
  const data = `data:application/pdf;base64,${readFileSync(MF + "synthetic_cas.pdf").toString("base64")}`;
  const added = await request.post(`${API}/money/mutual-funds/import`, { headers: auth, data: { filename: "synthetic_cas.pdf", data, password: "ABCDE1234F", mode: "replace" } });
  expect(added.ok(), await added.text()).toBeTruthy();
  const errors = await open(page, "/money/mutual-funds", "Your schemes", sessionAs(who.token, who.id, who.email));
  const card = page.getByTestId("mf-schemes");
  // (changed on purpose, web246: the list is a card that is always open, its name and its CSV on one line)
  const fold = card.getByRole("heading", { name: "Your schemes" });
  const csv = card.getByRole("button", { name: /^Download CSV/ });
  await expect(csv).toBeVisible();
  if (info.project.name === "desktop") {
    const [a, b] = [await fold.boundingBox(), await csv.boundingBox()];
    expect(Math.abs((a!.y + a!.height / 2) - (b!.y + b!.height / 2)), "the CSV button is on the head row").toBeLessThan(8);
  }
  // (changed on purpose, 30 Dec 2026, Mutual funds as approved: a row of the shared blocks; the whole name, with its plan and option, is the first line of the opened scheme)
  const flexi = card.getByTestId("mf-scheme").filter({ hasText: "Example Flexi Cap Fund" });
  const name = flexi.getByRole("button", { name: /^Example Flexi Cap Fund/ });
  // (changed on purpose, Release 249: the name is read whole on a computer too, on a second line when it needs one, and never more than two)
  expect(await name.evaluate((el) => ({ cut: el.scrollWidth > el.clientWidth + 1 || getComputedStyle(el).textOverflow === "ellipsis", lines: Math.round(el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight)) <= 2 }))).toEqual({ cut: false, lines: true });
  // the category and anything to look at: one muted line, not a stack of lines
  await expect(flexi.locator("em").filter({ hasText: "Flexi Cap Fund, folio" })).toHaveCount(1);
  await name.click();
  await expect(flexi.getByTestId("mf-full-name")).toHaveText("Example Flexi Cap Fund - Direct Plan - Growth");
  await expect((await openRow(page, "mf-made")).getByRole("list", { name: "What each tax kind means" })).toBeVisible();
  await sane(page, errors);
  await request.delete(`${API}/money/mutual-funds`, { headers: auth });
});

const r15 = (info: { repeatEachIndex: number; project: { name: string } }, base: number) => {
  const n = base + (info.repeatEachIndex % 3) * 2 + (info.project.name === "phone" ? 1 : 0);
  return { token: `r15-${n}`, id: `u-r15-${n}`, email: `r15${n}@example.com` };
};

test("R15 #19: Forward test: the form, the address and the alert's steps are three rows of one box; Start session is a solid button", async ({ page }, info) => {
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: two cards side by side became three numbered steps, one open at a time)
  const who = r15(info, 0);
  const errors = await open(page, "/trade/signals", "Set it up", sessionAs(who.token, who.id, who.email));
  const form = page.getByRole("form", { name: "New signal session" }), start = form.getByRole("button", { name: "Start session" });
  await expect(start).toBeDisabled();
  expect(await start.evaluate((el) => getComputedStyle(el).borderTopStyle)).toBe("solid");
  await page.getByRole("button", { name: "Copy your address" }).click();
  await expect(form).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Your webhook address" })).toContainText("a minute");
  await page.getByRole("button", { name: "Paste it in your alert" }).click();
  await expect(page.getByRole("region", { name: "Connect a TradingView alert" })).toContainText("tick Webhook URL");
  await page.getByRole("radio", { name: "Chartink" }).or(page.getByRole("button", { name: "Chartink", exact: true })).first().click();
  await expect(page.getByRole("region", { name: "Connect a Chartink alert" })).toBeVisible();
  await sane(page, errors);
});

// (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: what to replay, from when and both buttons stand on one row on a computer, the candle size under it)
test("R15 #20: Chart replay's form is compact, its fields and buttons on one row", async ({ page }, info) => {
  const who = r15(info, 0);
  const errors = await open(page, "/trade/replay", "Start a replay", sessionAs(who.token, who.id, who.email));
  const card = page.getByRole("region", { name: "Start a replay" });
  const random = card.getByRole("button", { name: "Surprise me" });
  const chips = card.getByRole("group", { name: "Candle size" }).first();
  const pick = card.getByRole("form", { name: "Pick a stock and a date" });
  const start = pick.getByRole("button", { name: "Start replay" });
  const date = pick.getByLabel("From").first();
  await expect(random).toBeVisible();
  if (info.project.name === "desktop") {
    const mid = async (l: typeof random) => { const b = (await l.boundingBox())!; return b.y + b.height / 2; };
    expect(Math.abs(await mid(random) - await mid(start)), "Surprise me beside Start replay").toBeLessThan(6);
    expect((await chips.boundingBox())!.y, "the candle sizes under the row").toBeGreaterThan(await mid(start));
    expect(Math.abs(await mid(start) - await mid(date)), "the start date and Start replay on one row").toBeLessThan(12);
    const market = pick.getByLabel("Market");
    if (await market.count()) {
      const search = pick.getByRole("combobox").or(pick.locator(".k-picker input")).last();
      expect(Math.abs(await mid(market) - await mid(search)), "market and instrument on one row").toBeLessThan(12);
      expect((await search.boundingBox())!.width).toBeGreaterThan((await market.boundingBox())!.width);
    }
    // no big empty band: the card is short
    expect((await card.boundingBox())!.height, "no big empty areas (it was about 670px)").toBeLessThan(470);
  }
  expect(await start.evaluate((el) => getComputedStyle(el).borderTopStyle)).toBe("solid");
  await sane(page, errors);
});

test("R15 #21: Settings' statement inbox: address and Copy on a row, the password row, one line for the last, the upload folded, a quiet turn-off link", async ({ page, request }, info) => {
  const who = r15(info, 6);
  const auth = { Authorization: `Bearer ${who.token}` };
  await request.delete(`${API}/connect/inbox`, { headers: auth });
  expect((await request.post(`${API}/connect/inbox`, { headers: auth })).ok()).toBeTruthy();
  const errors = await open(page, "/settings#inbox", "Statements by email", sessionAs(who.token, who.id, who.email));
  const inbox = page.locator("#inbox");
  const address = inbox.getByTestId("inbox-address");
  const copy = inbox.getByRole("button", { name: "Copy" });
  await expect(address).toBeVisible({ timeout: 30_000 });
  const mid = async (l: typeof copy) => { const b = (await l.boundingBox())!; return b.y + b.height / 2; };
  expect(Math.abs(await mid(copy) - await mid(address)), "Copy beside the address").toBeLessThan(6);
  const pw = inbox.getByRole("form", { name: "Statement password" });
  const set = pw.getByRole("button", { name: "Set your statement password" });
  if (info.project.name === "desktop") expect(Math.abs((await set.boundingBox())!.y + (await set.boundingBox())!.height - ((await pw.getByLabel("Your statement password", { exact: true }).boundingBox())!.y + (await pw.getByLabel("Your statement password", { exact: true }).boundingBox())!.height))).toBeLessThan(6);
  await expect(inbox.getByTestId("inbox-last")).toContainText("Last received · Nothing yet");
  const upload = inbox.getByTestId("inbox-upload");
  // (changed on purpose, the overhaul of 29 Dec 2026: a box beside the others, no longer a fold)
  await expect(upload.getByText("Upload a statement", { exact: true })).toBeVisible();          // (a file button is a label over its input)
  await expect(upload.getByLabel("Statement PDF")).toBeAttached();
  const off = inbox.getByRole("button", { name: "Turn off the inbox" });
  await expect(off).not.toHaveClass(/\bbtn\b/);
  await sane(page, errors);
  await request.delete(`${API}/connect/inbox`, { headers: auth });
});
