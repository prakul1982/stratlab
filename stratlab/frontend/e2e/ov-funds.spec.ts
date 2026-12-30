import { expect, test, type Page } from "@playwright/test";
import { openRow } from "./calm-kit";
import { giveFunds } from "./funds-kit";
import { API, open, sane, sessionAs, touchable } from "./pages-kit";

// Mutual funds and Connect by email as approved (30 Dec 2026): every part stands open on one page, each figure is the server's own or adds up to it, a scheme opens on
// eight of its own figures with four things a press further, and the statement inbox is set up, seen and turned off from the page itself.
const who = (n: number) => sessionAs(`load-${n}`, `u-load-${n}`, `load${n}@example.com`), h = (n: number) => ({ Authorization: `Bearer load-${n}` });
const rupees = (v: number) => `${v < 0 ? "−" : ""}₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.abs(v))}`;
const numberOf = (t: string) => Number(t.replace(/[^\d.−-]/g, "").replace("−", "-"));

test("every part of the page is the server's own figures", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 305 : 302;
  await giveFunds(request, `load-${n}`);
  const get = async (p: string) => (await request.get(`${API}/money/mutual-funds${p}`, { headers: h(n) })).json(), [mine, habits, costs] = [await get(""), await get("/behaviour"), await get("/costs")], t = mine.total;
  const errors = await open(page, "/money/mutual-funds", "Your mutual funds", who(n));
  await expect(page.getByTestId("mf-worth")).toContainText(rupees(t.value), { timeout: 30_000 });
  await expect(page.getByTestId("mf-put")).toContainText(rupees(t.invested));
  await expect(page.getByTestId("mf-gain-now")).toContainText(rupees(t.gain));
  await expect(page.getByTestId("mf-xirr")).toContainText(`${(t.xirr * 100).toFixed(1)}%`);
  // what you hold: the shares of each split come to the whole
  const hold = await openRow(page, "mf-hold");
  for (const name of ["By kind of fund", "Direct or regular plan"]) {
    const shares = await hold.getByRole("list", { name }).getByRole("listitem").allInnerTexts();
    expect(Math.abs(shares.reduce((a, x) => a + Number(/([\d.]+)%/.exec(x)![1]), 0) - 100), name).toBeLessThan(0.3);
  }
  // your schemes: each row's value and gain, and all of them come to the total
  const rows = page.getByTestId("mf-schemes").getByTestId("mf-scheme"), held = mine.schemes.filter((s: { units: number }) => s.units > 0);
  await expect(rows).toHaveCount(held.length);
  let sum = 0;
  for (const s of held) {
    const strip = page.getByTestId("mf-schemes").getByRole("list", { name: `Figures, ${s.name}`, exact: true });
    await expect(strip).toContainText(rupees(s.value)); await expect(strip).toContainText(rupees(s.gain));
    sum += numberOf(rupees(s.value));
  }
  expect(Math.abs(sum - t.value)).toBeLessThan(held.length);
  // one scheme opened: its units and NAV, and each of its parts one press further
  const parag = mine.schemes.find((s: { name: string }) => s.name.startsWith("Parag")), row = rows.filter({ hasText: "Parag Parikh" });
  await row.getByRole("button", { name: /^Parag/ }).click();
  await expect(row.getByTestId("mf-full-name")).toHaveText(parag.name);
  await expect(row.getByTestId("mf-category")).toHaveText(parag.category ? `Official category: ${parag.category}` : "No category in the statement");
  await expect(row.getByRole("list", { name: /^What you hold/ })).toContainText(new Intl.NumberFormat("en-IN").format(parag.units));
  await row.getByRole("button", { name: "How you invested" }).click();
  await expect(row.getByRole("region", { name: /^How you invested,/ })).toBeVisible();
  await row.getByRole("button", { name: "Change how it is taxed" }).click();
  await expect(row.getByRole("region", { name: /^How it is taxed/ }).getByRole("combobox")).toHaveValue(parag.kind);
  await expect(row.getByRole("region", { name: /^How you invested,/ }), "one part at a time").toHaveCount(0);
  // the costs and the habits
  await expect(await openRow(page, "mf-costs")).toContainText(rupees(costs.total.cost_year));
  const how = await openRow(page, "mf-habits");
  await expect(how).toContainText(rupees(habits.total.gap_rupees)); await expect(how).toContainText(`${habits.total.long_share.toFixed(0)}%`);
  const timing = await openRow(page, "mf-timing");
  await expect(timing.getByRole("row")).toHaveCount(1 + habits.schemes.filter((s: { gap_pp: number | null }) => s.gap_pp != null).length);
  // a year's gains
  const y = mine.gains.years.find((x: { fy: number }) => x.fy === 2025), gains = await openRow(page, "mf-gains");
  await gains.getByLabel("Financial year").selectOption("2025");
  await expect(gains.getByTestId("mf-year")).toContainText(rupees(y.ltcg.net));
  await expect(gains.getByTestId("mf-rate")).toHaveCount(y.buckets.length);
  await expect(await openRow(page, "mf-yours")).toContainText("11 transactions from 1 file");
  if (phone) await touchable(page);
  await sane(page, errors);
});

const panelOf = (page: Page) => page.locator("main").getByTestId("inbox-panel");
test("Connect by email: three steps on the page, an address, then one line, and off again", async ({ page, request }, info) => {
  const phone = info.project.name === "phone", n = phone ? 314 : 308;
  await request.delete(`${API}/connect/inbox`, { headers: h(n) });
  await giveFunds(request, `load-${n}`, null);
  const errors = await open(page, "/money/mutual-funds", "No funds yet", who(n)), way = page.getByTestId("inbox-open"), inbox = async () => (await (await request.get(`${API}/connect`, { headers: h(n) })).json()).inbox;
  await expect(way).toHaveText("Connect by email", { timeout: 30_000 });
  await way.click();
  const panel = panelOf(page);
  for (const step of ["Pick a password", "Ask for your statement", "Forward that email to us"]) await expect(panel.getByText(step, { exact: true })).toBeVisible();
  for (const [name, host] of [["Open CAMS", "www.camsonline.com"], ["Open KFintech", "mfs.kfintech.com"]]) expect(new URL((await panel.getByRole("link", { name }).getAttribute("href"))!).host).toBe(host);
  expect((await inbox()).address, "opening the panel makes nothing").toBeNull();
  await panel.getByRole("button", { name: "Gmail steps" }).click();
  await expect(panel.getByTestId("inbox-steps")).toContainText("Forwarding and POP/IMAP");
  if (phone) await touchable(page);
  // the password is kept without being shown, and the address is made with it
  await panel.getByRole("textbox", { name: "Statement password" }).fill("ABCDE1234F");
  await panel.getByRole("button", { name: "Save", exact: true }).click();
  await expect(panel.getByTestId("inbox-address")).toHaveText(/^u-[a-z2-7]{20}@/, { timeout: 30_000 });
  await expect(panel).not.toContainText("ABCDE1234F");
  expect(await inbox()).toMatchObject({ has_password: true });
  // the same inbox from Holdings, already on: one line with what can be done to it
  await page.goto("/holdings");
  await expect(page.getByTestId("inbox-open")).toHaveText("Email is connected", { timeout: 30_000 });
  await page.getByTestId("inbox-open").click();
  const on = panelOf(page).getByTestId("inbox-on");
  await expect(on).toBeVisible();
  for (const b of ["Copy address", "Change password", "See the steps"]) await expect(on.getByRole("button", { name: b })).toBeVisible();
  await on.getByRole("button", { name: /^Turn (it )?off/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Turn it off" }).click();
  await expect(page.getByTestId("inbox-open")).toHaveText("Connect by email");
  expect(await inbox()).toMatchObject({ address: null, has_password: false });
  await sane(page, errors);
});
