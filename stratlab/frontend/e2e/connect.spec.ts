import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { boxOpen, holdingsBox } from "./calm-kit";

// Settings -> Connected accounts: the statement inbox (address, filter steps, statement password, last received, upload by
// hand), the broker logins (Zerodha, Upstox, Dhan: closed to users until each is opened; open to the owner), US stocks through Interactive Brokers,
// and the EPF / NPS / AIS uploads. Statements here are made-up files in e2e/fixtures. Each run signs in as its own new user.
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
const SHOTS = process.env.E2E_SHOTS;
const HERE = path.dirname(fileURLToPath(import.meta.url));
const NSDL = path.join(HERE, "fixtures", "synthetic-nsdl-statement.pdf");
const EPF = path.join(HERE, "fixtures", "synthetic-epf-passbook.pdf");
const PROVIDERS = /kite|yahoo|screener\.in|finnhub|amfi|nseindia/i;      // Zerodha, CAMS and NSDL are named where the user must recognise them
const base = { token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400, refresh_token: "r" };
const who = (n: number, phone: boolean) => { const i = n + (phone ? 3 : 0); return { token: `load-${i}`, id: `u-load-${i}`, email: `load${i}@example.com` }; };
type Who = ReturnType<typeof who>;
const auth = (u: Who) => ({ Authorization: `Bearer ${u.token}` });

async function signIn(page: Page, request: APIRequestContext, u: Who, path: string) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => { errors.push(`a browser dialog opened: ${d.message()}`); void d.dismiss(); });
  await request.put(`${API}/me/prefs`, { headers: auth(u), data: { level: "some", focus: "both" } });
  await page.route("**/*", (r) => {
    const host = new URL(r.request().url()).hostname;
    return host === "127.0.0.1" || host === "localhost" ? r.fallback() : r.fulfill({ status: 200, body: "{}", contentType: "application/json" });
  });
  const session = { ...base, access_token: u.token, user: { id: u.id, aud: "authenticated", email: u.email, role: "authenticated",
    app_metadata: { provider: "google" }, user_metadata: { full_name: "Asha Rao" } } };
  await page.addInitScript((s) => { localStorage.setItem("sb-demo-auth-token", JSON.stringify(s)); localStorage.setItem("stratlab.tour.v1", "1"); }, session);
  await page.goto(path);
  return errors;
}

async function sane(page: Page, errors: string[], phone: boolean) {
  expect(errors, "uncaught errors in the page").toEqual([]);
  const { scroll, width } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, width: window.innerWidth }));
  expect(scroll, "the page scrolls sideways").toBeLessThanOrEqual(width + 1);
  const text = await page.locator("main").innerText();
  for (const bad of [/\bNaN\b/, /\bundefined\b/, /\[object Object\]/, PROVIDERS]) expect(text).not.toMatch(bad);
  if (!phone) return;
  const small = await page.evaluate(() => Array.from(document.querySelectorAll("main button, main a, main select, main input:not([type=checkbox])")).filter((el) => {
    const b = el.getBoundingClientRect();
    return b.width && b.height && !el.closest("p, li, .info-btn, .k-label-row, .k-linkcard, [aria-hidden=true]") && !el.matches(".info-btn") && getComputedStyle(el).display !== "inline" && b.height < 32;
  }).map((el) => `${el.tagName} "${(el.textContent || "").trim().slice(0, 30)}"`));
  expect(small, "controls too small to tap").toEqual([]);
}

const shot = async (page: Page, name: string, phone: boolean, dark: boolean) => {
  if (!SHOTS) return;
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${SHOTS}/${name}-${phone ? "400" : "1300"}-${dark ? "dark" : "light"}.png`, fullPage: true });
};

test("statement inbox: an address, the filter steps, a password, and a statement read from an upload", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const u = who(291, phone);
  const errors = await signIn(page, request, u, "/settings#accounts");
  const main = page.locator("main");
  const inbox = main.locator("#inbox");
  await expect(inbox.getByRole("heading", { name: /^Statements by email/ })).toBeVisible({ timeout: 30_000 });
  await expect(inbox.getByRole("button", { name: "Set up my inbox" })).toBeVisible();
  await shot(page, "connected-inbox-before", phone, !phone);

  await inbox.getByRole("button", { name: "Set up my inbox" }).click();
  const address = inbox.getByTestId("inbox-address");
  await expect(address).toHaveText(/^u-[a-z2-7]{20}@in\.example\.test$/);
  await expect(inbox.getByRole("button", { name: "Copy" })).toBeVisible();
  await expect(inbox.getByTestId("inbox-last")).toContainText("Nothing yet");

  await inbox.getByRole("button", { name: "Show the steps" }).click();
  await expect(inbox.getByTestId("inbox-steps")).toContainText("Forwarding and POP/IMAP");
  await expect(inbox.getByTestId("inbox-steps")).toContainText("Outlook");

  // a password is kept, and shown only as "saved"
  await inbox.getByLabel("Your statement password", { exact: true }).fill("ABCDE1234F");
  await inbox.getByRole("button", { name: "Set your statement password" }).click();
  await expect(inbox.getByText("Password saved", { exact: true })).toBeVisible();
  await expect(inbox).not.toContainText("ABCDE1234F");
  const raw = await (await request.get(`${API}/connect`, { headers: auth(u) })).text();
  expect(raw).not.toContain("ABCDE1234F");

  // the manual upload reads the same way as an email
  await inbox.getByLabel("Statement PDF").setInputFiles(NSDL);
  await expect(inbox.getByTestId("inbox-last")).toContainText("Read and saved", { timeout: 30_000 });
  const held = await (await request.get(`${API}/holdings`, { headers: auth(u) })).json();
  expect(held.rows.map((r: { symbol: string }) => r.symbol).sort()).toEqual(["INFY", "ITC"]);

  await sane(page, errors, phone);
  await shot(page, "connected-inbox", phone, !phone);

  // the funds page offers the same inbox beside its statement upload, with this address, and links back here (owner, 5 Nov)
  const mine = (await address.textContent())!;
  await page.goto("/money/mutual-funds");
  // (changed on purpose, 30 Dec 2026, Mutual funds as approved: "Connect by email" is a button beside the upload, and its panel opens on the page itself)
  await main.getByTestId("inbox-open").click({ timeout: 30_000 });
  // (once an address is there the panel is one line, what came last; the address itself is under "See the steps")
  await main.getByTestId("inbox-panel").getByRole("button", { name: "See the steps" }).click();
  await expect(main.getByTestId("inbox-panel").getByTestId("inbox-address")).toHaveText(mine);
  await page.goto("/settings#inbox");
  await expect(inbox.getByTestId("inbox-address")).toHaveText(mine, { timeout: 30_000 });
  await sane(page, errors, phone);

  // turning it off deletes the address and the password
  await inbox.getByRole("button", { name: "Turn off the inbox" }).click();
  await page.getByRole("button", { name: "Turn it off" }).click();
  await expect(inbox.getByRole("button", { name: "Set up my inbox" })).toBeVisible();
  const after = await (await request.get(`${API}/connect`, { headers: auth(u) })).json();
  expect(after.inbox).toMatchObject({ address: null, has_password: false });
});

test("US stocks: a bad token says why, a good one reads positions, disconnecting deletes it; Zerodha is not open yet", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const u = who(295, phone);
  const errors = await signIn(page, request, u, "/settings#accounts");
  const main = page.locator("main");
  // (changed on purpose, the overhaul of 29 Dec 2026: a box a broker, one open at a time)
  await expect(main.getByTestId("broker-boxes")).toBeVisible({ timeout: 30_000 });
  await boxOpen(page, "zerodha");
  await expect(main.locator("#zerodha")).toContainText("Not open yet");
  await expect(main.locator("#zerodha").getByRole("button", { name: "Connect Zerodha" })).toHaveCount(0);
  // Upstox and Dhan are admin-only until their flags: one short row each, no button; Angel One has no connection yet and its row says so
  // (LIVE4-015 partial: it had no row while the guide said "Not set up yet"; behaviour changed on purpose)
  await boxOpen(page, "angelone");
  await expect(main.locator("#angelone")).toContainText("Not set up yet");
  await expect(main.locator("#angelone")).toContainText("No live connection yet");
  await expect(main.locator("#angelone").getByTestId("guide-connect").getByRole("button")).toHaveCount(0);
  for (const [id, name] of [["upstox", "Upstox"], ["dhan", "Dhan"]]) {
    await boxOpen(page, id);
    await expect(main.locator(`#${id}`)).toContainText("Not open yet");
    await expect(main.locator(`#${id}`).getByRole("button", { name: `Connect ${name}` })).toHaveCount(0);
  }

  await boxOpen(page, "ibkr");
  const card = main.locator("#ibkr");
  await card.getByLabel("Flex token").fill("bad-token-0000000000");
  await card.getByLabel("Query id").fill("123456");
  await card.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("doesn't recognise that token")).toBeVisible({ timeout: 30_000 });
  await card.getByLabel("Flex token").fill("good-token-1234567890");
  await card.getByRole("button", { name: "Connect" }).click();
  await expect(card.getByTestId("ibkr-line")).toContainText(/\d+ US positions?\b/, { timeout: 30_000 });   // "1 US position", in the singular for one
  await expect(card.getByText("Connected", { exact: true })).toBeVisible();
  const view = await (await request.get(`${API}/connect`, { headers: auth(u) })).text();
  expect(view).not.toContain("good-token-1234567890");
  await sane(page, errors, phone);
  await shot(page, "connected-ibkr", phone, !phone);

  await card.getByRole("button", { name: "Disconnect" }).click();
  await page.getByRole("button", { name: "Disconnect" }).last().click();
  await expect(card.getByLabel("Flex token")).toBeVisible();
  expect((await (await request.get(`${API}/connect`, { headers: auth(u) })).json()).ibkr.connected).toBe(false);
});

test("Zerodha is open to the owner: log in, read holdings, refresh; and an EPF passbook is read, checked and saved", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  // an admin account (the server lets load293 and load296 in as admins): Zerodha is open to the owner before approval
  const OWNER = who(293, phone);
  const a = await (await request.get(`${API}/connect/kite/login`, { headers: auth(OWNER) })).json();
  const state = decodeURIComponent(a.url.split("redirect_params=")[1]).split("state=")[1];
  const back = await request.get(`${API}/connect/kite/callback`, { params: { request_token: "t", status: "success", state }, maxRedirects: 0 });
  expect(back.status()).toBe(303);
  // nothing is linked on the way back: the signed-in Settings page confirms it with the state and a one-time claim
  const where = new URL(back.headers()["location"]);
  expect(where.searchParams.get("kite")).toBe("confirm");
  expect((await (await request.get(`${API}/connect`, { headers: auth(OWNER) })).json()).kite?.connected ?? false).toBe(false);
  const errors = await signIn(page, request, OWNER, where.pathname + where.search + where.hash);
  await expect(page.getByText("Zerodha is connected and your holdings are read.")).toBeVisible({ timeout: 30_000 });
  expect(page.url(), "the state and claim leave the address once used").not.toContain("kc=");
  const main = page.locator("main");
  const z = main.locator("#zerodha");
  await expect(z.getByTestId("kite-line")).toHaveText(/^Connected · last read today \d\d:\d\d IST/, { timeout: 30_000 });
  // and when Zerodha ends that login by itself (R46-001)
  await expect(z.getByTestId("kite-line")).toContainText(/ · this login ends (at|on) (\d{1,2} \w{3}, )?06:00 IST$/);
  await z.getByRole("button", { name: "Refresh" }).click();
  // one holding is "1 holding" (19.jpg had "Read 1 holding."), and a read that found it says nothing about holdings kept from before
  await expect(page.getByText("Read 1 holding.", { exact: true })).toBeVisible();
  await expect(z).not.toContainText("returned no holdings");
  await sane(page, errors, phone);
  await shot(page, "connected-zerodha", phone, !phone);
  await z.getByRole("button", { name: "Disconnect" }).click();
  await page.getByRole("dialog", { name: "Disconnect Zerodha?" }).getByRole("button", { name: "Disconnect" }).click();   // asked first
  await expect(z.getByRole("button", { name: "Connect Zerodha" })).toBeVisible();

  // EPF: the figures found are shown to be checked, nothing is saved until then
  const docs = main.locator("#docs");
  await docs.getByLabel("EPF passbook file").setInputFiles(EPF);
  await expect(docs.getByLabel(/^Your EPF balance/)).toHaveValue("270000", { timeout: 30_000 });
  expect((await (await request.get(`${API}/money/networth`, { headers: auth(OWNER) })).json()).assets?.some?.((x: { kind: string }) => x.kind === "epf") ?? false).toBe(false);
  await shot(page, "connected-docs", phone, !phone);
  await docs.getByRole("button", { name: "Save these figures" }).click();
  await expect(docs.getByTestId("doc-epf")).toContainText("Saved as of", { timeout: 30_000 });
  await sane(page, errors, phone);
});

test("Upstox and Dhan are open to the owner: log in to each, holdings read, refresh, My Holdings, disconnect", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const OWNER = who(258, phone);                       // an admin in the e2e world (load258 / load261)
  // each broker's round trip the way the browser makes it: the login address, then the broker sending the browser back
  const back = async (key: string) => {
    const a = await (await request.get(`${API}/connect/${key}/login`, { headers: auth(OWNER) })).json();
    const st = new URL(a.url).searchParams.get("state") ?? "";
    const params: Record<string, string> = key === "upstox" ? { code: "e2e-code", state: st } : { tokenId: "e2e-token-id" };
    if (key === "dhan") expect(a.url).toContain("consentAppId=e2e-consent");
    const r = await request.get(`${API}/connect/${key}/callback`, { params, maxRedirects: 0 });
    expect(r.status()).toBe(303);
    const where = new URL(r.headers()["location"]);
    expect(where.searchParams.get("b")).toBe("confirm");
    expect(where.pathname + where.hash).toBe("/settings#accounts");         // only ever back to the app's own page
    return where.pathname + where.search + where.hash;
  };
  const errors = await signIn(page, request, OWNER, await back("upstox"));
  await expect(page.getByText("Upstox is connected and your holdings are read.")).toBeVisible({ timeout: 30_000 });
  expect(page.url(), "the reference and claim leave the address once used").not.toContain("bc=");
  const main = page.locator("main");
  await expect(main.locator("#upstox").getByTestId("upstox-line")).toHaveText(/^Connected · last read today \d\d:\d\d IST · 1 holding · this login ends (at|on) (\d{1,2} \w{3}, )?03:30 IST$/, { timeout: 30_000 });
  await page.goto(await back("dhan"));
  await expect(page.getByText("Dhan is connected and your holdings are read.")).toBeVisible({ timeout: 30_000 });
  await expect(main.locator("#dhan").getByTestId("dhan-line")).toContainText(/^Connected · last read today .* · this login ends /, { timeout: 30_000 });
  for (const id of ["dhan", "upstox"]) { await boxOpen(page, id); await expect(main.locator(`#${id}`).getByText("Connected", { exact: true })).toBeVisible(); }
  const raw = await (await request.get(`${API}/connect`, { headers: auth(OWNER) })).text();
  expect(raw, "no token reaches the page").not.toMatch(/eyJ|e2e\.jwt/);
  const held = await (await request.get(`${API}/holdings`, { headers: auth(OWNER) })).json();
  expect(held.rows.map((r: { symbol: string }) => r.symbol)).toEqual(expect.arrayContaining(["TCS", "HDFCBANK"]));
  await main.locator("#upstox").getByRole("button", { name: "Refresh" }).click();
  await expect(page.getByText("Read 1 holding.")).toBeVisible({ timeout: 30_000 });
  await sane(page, errors, phone);
  await shot(page, "connected-brokers", phone, !phone);

  // My Holdings reads each again from there
  await page.goto("/holdings");
  // (changed on purpose, Release 246, the calm rule: with holdings the import is a box under its button in the title row)
  await expect(page.getByTestId("holdings-picture")).toBeVisible({ timeout: 30_000 });
  await holdingsBox(page, "import");
  // R15 #4 (changed on purpose): each connected broker is a small chip, "● Dhan · 10 h ago ↻", whose tap reads it now
  await expect(main.getByTestId("dhan-refresh")).toContainText("Dhan", { timeout: 30_000 });
  await main.getByTestId("upstox-refresh").getByRole("button", { name: "Read from Upstox now" }).click();
  await expect(page.getByText("Read 1 holding from Upstox.")).toBeVisible({ timeout: 30_000 });
  await sane(page, errors, phone);

  // disconnecting asks first, deletes the login and keeps what was read
  await page.goto("/settings#accounts");
  const up = main.locator("#upstox");
  await expect(main.getByTestId("broker-boxes")).toBeVisible({ timeout: 30_000 });
  await boxOpen(page, "upstox");
  await up.getByRole("button", { name: "Disconnect" }).click();
  await page.getByRole("dialog", { name: "Disconnect Upstox?" }).getByRole("button", { name: "Disconnect" }).click();
  await expect(up.getByRole("button", { name: "Connect Upstox" })).toBeVisible({ timeout: 30_000 });
  for (const key of ["dhan"]) await request.delete(`${API}/connect/${key}`, { headers: auth(OWNER) });
  const after = await (await request.get(`${API}/holdings`, { headers: auth(OWNER) })).json();
  expect(after.rows.map((r: { symbol: string }) => r.symbol)).toEqual(expect.arrayContaining(["TCS", "HDFCBANK"]));
});

test("Pick your broker: each broker's ways (connect, file, email), the pick kept on the account, on Settings and My Holdings", async ({ page, request }, info) => {
  const phone = info.project.name === "phone";
  if (!phone) await page.emulateMedia({ colorScheme: "dark" });
  const u = who(264, phone);                           // not an admin: the live connections aren't open to it
  await request.put(`${API}/me/prefs`, { headers: auth(u), data: { broker: "zerodha" } });
  const errors = await signIn(page, request, u, "/settings#accounts");
  const main = page.locator("main");
  const guide = main.locator("#pick-broker");
  const chips = guide.getByRole("group", { name: "Your broker" });
  const box = (id: string) => guide.locator(`[data-row="${id}"]`);
  // (changed on purpose, 30 Dec 2026, the brokers as boxes: the box that was open slides shut first; its ways are read once it stands alone, and it must)
  const pick = async (id: string) => { await box(id).click(); await expect(box(id)).toHaveAttribute("aria-expanded", "true"); await expect(guide.getByTestId("guide-file")).toHaveCount(1); };
  await expect(box("zerodha")).toHaveAttribute("aria-expanded", "true", { timeout: 30_000 });   // the account's pick
  // (changed on purpose, the overhaul of 29 Dec 2026: the brokers are boxes that open, those with a live login first, Interactive Brokers among them)
  // (changed on purpose, 30 Dec 2026, the brokers as boxes: each box is counted by its own name, since another box's line may name a broker too)
  for (const name of ["Zerodha", "Upstox", "Dhan", "Interactive Brokers", "Groww", "Angel One", "ICICI Direct", "HDFC Sky, HDFC Securities", "Kotak Neo", "Paytm Money", "Motilal Oswal", "Any other broker"]) await expect(chips.locator("[data-row]").filter({ has: page.getByText(name, { exact: true }) })).toHaveCount(1);
  await expect(guide.getByTestId("guide-connect")).toContainText("Not open yet");
  await expect(guide.getByTestId("guide-file")).toContainText("Portfolio, then Holdings");

  // Groww: the file and the email, no live connection
  await pick("groww");
  await expect(guide.getByTestId("guide-connect")).toHaveCount(0);
  await expect(guide.getByTestId("guide-file")).toContainText("open your profile, then Reports");
  await expect(guide.getByTestId("guide-file")).toContainText("recognises Groww's file");
  await expect(guide.getByTestId("guide-email")).toContainText("NSDL or CDSL");
  await expect(guide.getByTestId("guide-file").getByRole("link", { name: "Upload in My Holdings" })).toBeVisible();
  await sane(page, errors, phone);
  await shot(page, "connected-pick-broker", phone, !phone);

  // Angel One: no live connection here (owner, 5 Nov): its row says so, with no button (LIVE4-015), then its file and the email
  await pick("angelone");
  // (changed on purpose, 30 Dec 2026, the brokers as boxes in Settings: its line now also says where to upload)
  await expect(guide.getByTestId("guide-connect")).toContainText(/No live connection yet: upload the holdings file.*or email the (monthly )?statement\./);
  await expect(guide.getByTestId("guide-connect").getByRole("button")).toHaveCount(0);
  await expect(guide.getByTestId("guide-file")).toContainText("open Portfolio");

  // Upstox: its connection in its real state (not open to this account), first
  await pick("upstox");
  await expect(guide.getByTestId("guide-connect")).toContainText("Not open yet");
  await expect(guide.getByTestId("guide-connect").getByRole("button")).toHaveCount(0);
  await expect.poll(async () => (await (await request.get(`${API}/me`, { headers: auth(u) })).json()).prefs?.broker, { timeout: 15_000 }).toBe("upstox");

  // a login Dhan itself refused (its own app, someone else's account) lands here in plain words
  await page.goto("/settings?broker=dhan&b=refused#accounts");
  await expect(page.getByText("Dhan didn't allow this login yet. Upload your holdings file or forward your statement instead.")).toBeVisible({ timeout: 30_000 });
  expect(page.url()).not.toContain("refused");

  // My Holdings: the same guide opens on the pick; "Other" says what a file of one's own needs, and opens the upload
  await page.goto("/holdings");
  const g2 = main.locator("#pick-broker");
  await expect(g2.getByRole("group", { name: "Your broker" }).getByRole("button", { name: "Upstox" })).toHaveAttribute("aria-pressed", "true", { timeout: 30_000 });
  await g2.getByRole("group", { name: "Your broker" }).getByRole("button", { name: "Other" }).click();
  await expect(g2.getByTestId("guide-file")).toContainText("Symbol (or ISIN), Quantity and Average price");
  const chooser = page.waitForEvent("filechooser");
  await g2.getByTestId("guide-file").getByRole("button", { name: "Upload holdings file" }).click();
  await chooser;
  await sane(page, errors, phone);
  await shot(page, "holdings-pick-broker", phone, !phone);
});
