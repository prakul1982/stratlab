import { expect, test, type Page } from "@playwright/test";
import { open, sane, sessionAs, settle } from "./pages-kit";

// The account menu, the tours' list and note, and Help & feedback as approved (29 Dec 2026, picture 43)
const as = (n: number) => sessionAs(`own-${n}`, `u-own-${n}`, `own${n}@example.com`);
async function account(page: Page, phone: boolean) {
  if (phone) await page.getByRole("button", { name: /open menu/i }).click();
  await page.locator("aside.sidebar").getByRole("button", { name: /account menu$/ }).click();
  return page.getByRole("menu", { name: "Account" });
}

test("the account menu: three tiles in one row under who is signed in, every line in reach", async ({ page }, info) => {
  const phone = info.project.name === "phone", n = phone ? 24 : 27, errors = await open(page, "/help", "Take a tour", as(n)), menu = await account(page, phone);
  await expect(menu).toContainText(`own${n}@example.com`);
  await expect(menu.getByTestId("plan-item-tag")).toBeVisible();
  const tiles = await Promise.all(["Account", "Settings", /^Plan/].map(async (name) => (await menu.getByRole("menuitem", { name, exact: typeof name === "string" }).boundingBox())!));
  expect(new Set(tiles.map((b) => Math.round(b.y))).size, "one row").toBe(1);
  const box = (await menu.boundingBox())!;
  for (const b of tiles) expect(b.x >= box.x && b.x + b.width <= box.x + box.width + 1).toBe(true);
  await expect(menu.getByRole("menuitem", { name: "Sign out" })).toBeInViewport({ ratio: 1 });
  expect(await menu.evaluate((el) => el.scrollWidth - el.clientWidth), "nothing wider than the menu").toBeLessThanOrEqual(0);
  await page.keyboard.press("Escape");
  await sane(page, errors);
});

test("the list of tours marks the one to pick up again, and a note says its step", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/help", "Take a tour", as(phone ? 30 : 33)), list = page.getByRole("dialog", { name: "Take a tour" });
  await (await account(page, phone)).getByRole("menuitem", { name: "Take the tour" }).click();
  await list.getByRole("button", { name: /^Trade/ }).click();
  const note = page.getByRole("dialog", { name: "Tour: Trade" });
  await expect(note).toContainText("Trade, step 1 of", { timeout: 30_000 });
  await note.getByRole("button", { name: "Next", exact: true }).click();
  await expect(note).toContainText("Trade, step 2 of", { timeout: 30_000 });
  await expect(note.getByRole("tab", { selected: true })).toHaveAttribute("aria-label", /^Step 2/);
  await page.keyboard.press("Escape");
  await (await account(page, phone)).getByRole("menuitem", { name: "Take the tour" }).click();
  const trade = list.getByRole("button", { name: /^Trade/ });
  await expect(trade).toContainText("Resume at step 2 of");
  const edge = (l: typeof trade) => l.evaluate((el) => getComputedStyle(el).borderTopColor);
  expect(await edge(trade)).not.toBe(await edge(list.getByRole("button", { name: /^Money/ })));
  await list.getByRole("button", { name: "Close" }).click();
  await expect(list).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("help and feedback: three kinds, the arrow keys move between them, and a switch asks for a reply", async ({ page }, info) => {
  const phone = info.project.name === "phone", errors = await open(page, "/help", "Take a tour", as(phone ? 36 : 39));
  await page.getByTestId("help-quick").getByRole("button", { name: "Report or suggest" }).click();
  const dlg = page.getByRole("dialog", { name: "Help & feedback" }), kinds = dlg.getByRole("radiogroup", { name: "What is it?" }).getByRole("radio");
  await expect(kinds).toHaveCount(3);
  await expect(kinds.first()).toHaveAttribute("aria-checked", "true");
  const at = await kinds.evaluateAll((all) => all.map((k) => { const b = k.getBoundingClientRect(); return [Math.round(b.y), Math.round(b.width)]; }));
  expect(new Set(at.map(String)).size, "the three kinds stand in one row, alike").toBe(1);
  expect(await dlg.getByRole("textbox").evaluate((el) => parseFloat(getComputedStyle(el).borderRadius)), "the site's own text box, not the browser's").toBeGreaterThan(4);
  await kinds.first().focus();
  await page.keyboard.press("ArrowLeft");                                      // round to the last one
  await expect(dlg.getByRole("radio", { name: "Idea" })).toHaveAttribute("aria-checked", "true");
  await expect(dlg.getByRole("textbox")).toHaveAttribute("placeholder", "What would you like StratLab to do?");
  const reply = dlg.getByRole("switch", { name: /^Reply to me/ });
  await expect(reply).toHaveAttribute("aria-checked", "false");
  await dlg.getByText("Reply to me (at your account's email)").click();         // the words are part of the switch
  await expect(reply).toHaveAttribute("aria-checked", "true");
  await settle(page);
  expect(await dlg.evaluate((el) => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
  await page.keyboard.press("Escape");
  await expect(dlg).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("a visitor's feedback asks for an email only once a reply is wanted", async ({ page }) => {
  await page.goto("/terms#feedback");
  const dlg = page.getByRole("dialog", { name: "Help & feedback" });
  await expect(dlg).toBeVisible({ timeout: 30_000 });
  await expect(dlg.getByLabel("Your email")).toHaveCount(0);
  await dlg.getByRole("switch", { name: "Reply to me" }).click();
  await expect(dlg.getByLabel("Your email")).toBeVisible();
});
