import { expect, test, type Page } from "@playwright/test";
import { API, open, sane, sessionAs } from "./pages-kit";
import { giveWatch } from "./watch-kit";

// Two changes in a row where every save carries a whole list or a whole settings object (31 Dec 2026): the first save is held back here, so sent at once it would land last and
// undo the second. The screen shows both at once, the saves go out one after the other, and the server ends with both. (The watchlist's own: viz246-watchlist.spec.ts.)
const who = (phone: boolean, computer: number, mobile: number) => { const n = phone ? mobile : computer; return { token: `own-${n}`, as: sessionAs(`own-${n}`, `u-own-${n}`, `own${n}@example.com`), auth: { Authorization: `Bearer own-${n}` } }; };

/** Holds the first save to `path` back; returns what each save carried, as they reached the server, and how many were ever on their way together. */
async function slowFirst<T>(page: Page, path: RegExp, method = "PUT") {
  const sent: T[] = [], seen = { most: 0, sent }; let first = true, now = 0;
  await page.route(path, async (r) => {
    if (r.request().method() !== method) return r.fallback();
    const slow = first; first = false; now++; seen.most = Math.max(seen.most, now);
    if (slow) await new Promise((ok) => setTimeout(ok, 2000));
    sent.push(r.request().postDataJSON() as T);
    const res = await r.fetch(); now--;
    await r.fulfill({ response: res });
  });
  return seen;
}

test("a list of your own on the watchlist page: a company added, another removed right after", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", me = who(phone, 62, 65);
  await giveWatch(request, me.token, ["INFY"], [], true);
  const lists = async () => (await (await request.get(`${API}/watch/lists`, { headers: me.auth })).json()).lists as { id: string; name: string; items: { id: string; market: string; symbol: string }[] }[];
  const metals = (await lists()).find((l) => l.name === "Metals")!, mine = metals.items.filter((i) => i.market === "IN").map((i) => i.symbol);
  const errors = await open(page, `/research/watchlist?region=IN&list=${metals.id}`, "watching", me.as), saves = await slowFirst<{ items: { id: string }[] }>(page, /\/watch\/lists\/[^/]+\/items/);
  const table = page.getByRole("table", { name: "Your watchlist" }), names = () => table.getByTestId("watch-symbol").allInnerTexts();
  await expect.poll(names, { timeout: 30_000 }).toEqual(mine);
  await page.getByTestId("watch-add").getByRole("combobox").fill("TCS");
  await page.getByRole("option").filter({ hasText: "TCS" }).first().click();
  await expect.poll(names, { timeout: 1500, message: "shown before it is saved" }).toEqual([...mine, "TCS"]);
  const row = table.locator("tbody tr").filter({ hasText: mine[0] }).first();
  if (phone) await row.getByRole("button", { name: /^Every figure of / }).click();
  await page.getByRole("button", { name: new RegExp(`^Remove ${mine[0]} from`) }).click();
  await expect.poll(names).toEqual([...mine.slice(1), "TCS"]);
  await expect.poll(() => saves.sent.length, { timeout: 15_000 }).toBe(2);
  expect(saves.most, "saves on their way together").toBe(1);
  const left = [...metals.items.map((i) => i.id).filter((i) => i !== `IN:${mine[0]}`), "IN:TCS"];
  await expect.poll(async () => (await lists()).find((l) => l.id === metals.id)!.items.map((i) => i.id)).toEqual(left);
  await expect.poll(names).toEqual([...mine.slice(1), "TCS"]);
  // Undo puts back that one company where it was, and leaves the other change alone
  await page.locator(".toast").getByRole("button", { name: "Undo" }).click();
  await expect.poll(names).toEqual([...mine, "TCS"]);
  await sane(page, errors);
});

test("Market Watch: two symbols taken off a list one after the other", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", me = who(phone, 68, 71);
  await giveWatch(request, me.token, ["RELIANCE", "TCS", "INFY"], [], true);
  const errors = await open(page, "/research/watchlist?region=IN", "watching", me.as), saves = await slowFirst<{ items: { id: string }[] }>(page, /\/watch\/lists\/[^/]+\/items/);
  await page.getByRole("button", { name: "Open Metals in the Markets panel" }).click();
  const dots = page.getByRole("button", { name: /^Actions for (?!the list)/ });
  await expect(dots.nth(2)).toBeVisible({ timeout: 30_000 });
  const was = await dots.count();
  for (const i of [1, 2]) {
    await dots.first().click();
    await page.getByRole("menuitem", { name: /^Remove/ }).click();
    await expect(dots, "gone at once").toHaveCount(was - i, { timeout: 1500 });
  }
  await expect.poll(() => saves.sent.length, { timeout: 15_000 }).toBe(2);
  expect(saves.most).toBe(1);
  expect(saves.sent.map((s) => s.items.length)).toEqual([was - 1, was - 2]);
  await page.waitForTimeout(800);
  await expect(dots).toHaveCount(was - 2);
  await sane(page, errors);
});

test("Market events: two kinds of event picked in a row are both kept", async ({ page, request }, info) => {
  const me = who(info.project.name === "phone", 74, 77), prefs = async () => (await (await request.get(`${API}/trade/events`, { headers: me.auth })).json()).prefs as { kinds: string[] };
  const was = (await prefs()).kinds, errors = await open(page, "/trade/events", "Reminders and your calendar", me.as), saves = await slowFirst<{ kinds: string[] }>(page, /\/trade\/events\/prefs/);
  const chips = page.getByRole("group", { name: "Kinds of event" }).getByRole("button"), on = () => chips.evaluateAll((bs) => bs.map((b) => b.getAttribute("aria-pressed")));
  await expect(chips.nth(1)).toBeVisible({ timeout: 30_000 });
  const before = await on(), flip = (v: string | null) => (v === "true" ? "false" : "true");
  await chips.nth(0).click(); await chips.nth(1).click();
  const want = before.map((v, i) => (i < 2 ? flip(v) : v));
  expect(await on(), "both shown at once").toEqual(want);
  await expect.poll(() => saves.sent.length, { timeout: 15_000 }).toBe(2);
  expect(saves.most).toBe(1);
  await expect.poll(async () => (await prefs()).kinds.length).toBe(was.length + (before[0] === "true" ? -1 : 1) + (before[1] === "true" ? -1 : 1));
  expect(await on()).toEqual(want);
  await sane(page, errors);
});

test("IPO alerts: two events picked in a row are both kept", async ({ page, request }, info) => {
  const me = who(info.project.name === "phone", 80, 83);
  await request.put(`${API}/invest/ipos/alerts`, { headers: me.auth, data: { on: true, events: ["open", "close", "allotment", "listing"], markets: ["IN"], sme: false } });
  const errors = await open(page, "/invest/ipos", "IPO", me.as), saves = await slowFirst<{ events: string[] }>(page, /\/invest\/ipos\/alerts/);
  await page.getByTestId("ipo-alert-link").click();
  const chip = (name: string) => page.getByTestId("ipo-alerts").getByRole("group", { name: "Which events" }).getByRole("button", { name });
  await chip("Allotment").click(); await chip("Listing").click();
  for (const n of ["Allotment", "Listing"]) await expect(chip(n)).toHaveAttribute("aria-pressed", "false", { timeout: 1500 });
  await expect.poll(() => saves.sent.length, { timeout: 15_000 }).toBe(2);
  expect(saves.most).toBe(1);
  await expect.poll(async () => (await (await request.get(`${API}/invest/ipos/alerts`, { headers: me.auth })).json()).events).toEqual(["open", "close"]);
  for (const n of ["Allotment", "Listing"]) await expect(chip(n)).toHaveAttribute("aria-pressed", "false");
  await sane(page, errors);
});

test("Settings: the daily report and the paper trades' messages switched in a row are both kept", async ({ page, request }, info) => {
  const me = who(info.project.name === "phone", 86, 89), kept = async () => (await (await request.get(`${API}/me`, { headers: me.auth })).json()).alerts as { daily_report: boolean; enabled: boolean };
  await request.put(`${API}/me/prefs`, { headers: me.auth, data: { focus: "both", level: "some" } });
  const was = await kept(), errors = await open(page, "/settings", "Where messages go", me.as), saves = await slowFirst<{ daily_report: boolean }>(page, /\/me\/alerts$/);
  const sw = (name: string) => page.getByRole("switch", { name }), says = (on: boolean) => String(on);
  await sw("Daily report").click(); await sw("Every paper trade").click();
  await expect(sw("Daily report")).toHaveAttribute("aria-checked", says(!was.daily_report), { timeout: 1500 });
  await expect(sw("Every paper trade")).toHaveAttribute("aria-checked", says(!was.enabled), { timeout: 1500 });
  await expect.poll(() => saves.sent.length, { timeout: 15_000 }).toBe(2);
  expect(saves.most).toBe(1);
  await expect.poll(kept).toMatchObject({ daily_report: !was.daily_report, enabled: !was.enabled });
  await page.waitForTimeout(800);
  await expect(sw("Daily report")).toHaveAttribute("aria-checked", says(!was.daily_report));
  await sane(page, errors);
});

test("Settings: two companies no longer followed, one after the other, both stay off the list", async ({ page, request }, info) => {
  const me = who(info.project.name === "phone", 98, 101);
  await request.put(`${API}/me/prefs`, { headers: me.auth, data: { focus: "both", level: "some" } });
  for (const symbol of ["INFY", "TCS", "RELIANCE"]) expect((await request.post(`${API}/me/follows`, { headers: me.auth, data: { region: "IN", symbol } })).ok()).toBeTruthy();
  const errors = await open(page, "/settings#notifications", "Companies you follow", me.as), saves = await slowFirst<null>(page, /\/me\/follows\//, "DELETE");
  const rows = page.getByTestId("follow-row"), stop = page.getByRole("button", { name: /^Stop following / });
  await expect(rows).toHaveCount(3, { timeout: 30_000 });
  const last = await rows.nth(2).innerText();
  await stop.nth(0).click(); await stop.nth(1).click();
  await expect(rows).toHaveCount(1, { timeout: 15_000 });
  expect(saves.sent.length).toBe(2); expect(saves.most).toBe(1);
  await page.waitForTimeout(800);
  await expect(rows).toHaveCount(1);
  expect(await rows.first().innerText()).toBe(last);
  await sane(page, errors);
});

test("a chart: a second drawing made while the first is still being saved is kept", async ({ page, request }, info) => {
  const me = who(info.project.name === "phone", 104, 107), at = `${API}/me/drawings/IN/INFY`;
  test.skip(info.project.name === "phone", "the tools are the same; a phone places them by its sheet (drawings.spec.ts)");
  await request.delete(at, { headers: me.auth });
  const errors = await open(page, "/chart/IN/INFY", "INFY", me.as), saves = await slowFirst<{ drawings: unknown[] }>(page, /\/me\/drawings\/IN\/INFY/);
  const chart = page.getByTestId("price-chart").first();
  await expect(chart).toHaveAttribute("data-bars", /^[1-9]\d*$/, { timeout: 30_000 });
  const b = (await chart.locator(".pc-stage").boundingBox())!;
  for (const [n, fy] of [[1, 0.3], [2, 0.5]]) {
    await chart.getByRole("button", { name: "Lines", exact: true }).click();
    await page.getByRole("menuitem", { name: "Horizontal line", exact: true }).click();
    await page.mouse.move(b.x + b.width * 0.4, b.y + b.height * fy); await page.mouse.click(b.x + b.width * 0.4, b.y + b.height * fy);
    await expect(chart).toHaveAttribute("data-drawings", String(n));
    await page.waitForTimeout(900);            // past the pause before a save: the first is on its way
  }
  await expect.poll(() => saves.sent.at(-1)?.drawings.length, { timeout: 15_000 }).toBe(2);
  expect(saves.most).toBe(1);
  await expect.poll(async () => (await (await request.get(at, { headers: me.auth })).json()).drawings.length).toBe(2);
  await sane(page, errors);
});

test("a refused save goes back to what the server has, and says why", async ({ page, request }, info) => {
  const me = who(info.project.name === "phone", 92, 95);
  await request.put(`${API}/invest/ipos/alerts`, { headers: me.auth, data: { on: true, events: ["open", "close"], markets: ["IN"], sme: false } });
  const errors = await open(page, "/invest/ipos", "IPO", me.as);
  await page.route(/\/invest\/ipos\/alerts/, (r) => (r.request().method() === "PUT" ? r.fulfill({ status: 400, json: { error: { code: "x", message: "That could not be saved." } } }) : r.fallback()));
  await page.getByTestId("ipo-alert-link").click();
  const chip = page.getByTestId("ipo-alerts").getByRole("group", { name: "Which events" }).getByRole("button", { name: "Listing" });
  await expect(chip).toHaveAttribute("aria-pressed", "false");
  await chip.click();
  await expect(page.locator(".toast")).toBeVisible();
  await expect(chip).toHaveAttribute("aria-pressed", "false");
  await sane(page, errors);
});
