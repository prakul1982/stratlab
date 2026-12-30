// The six market pages' words (Release 241, the coordinator's check of 26 Dec): a sentence and the figures under it are of one day; a figure whose word says the
// way ("net sold", "fell") has no minus; no name in a picture is cut; a sentence that isn't there takes no room. India and the US.
import { expect, test, type Page } from "@playwright/test";
import { open } from "./pages-kit";

const PAGES = (m: string) => [`/invest?region=${m}`, `/invest/movers?region=${m}`, `/invest/breadth?region=${m}`, `/research/rotation?region=${m}`, `/research/pulse?region=${m}`, ...(m === "IN" ? ["/invest/flows"] : [])];
const settle = async (page: Page) => { await expect(page.getByTestId("behind")).toBeVisible({ timeout: 30_000 }); await page.waitForLoadState("networkidle").catch(() => undefined); await page.waitForTimeout(400); };

for (const m of ["IN", "US"]) {
  test(`${m}: no minus beside a word that says it, no name cut, no room for a sentence that isn't there`, async ({ page }) => {
    test.setTimeout(150_000);
    // (changed on purpose, 30 Dec 2026, the Invest pages as approved: the figures are tiles, .kb-tile and its .kb-v; the older strip's names are still read for the pages that have it)
    await open(page, `/invest?region=${m}`, "Invest home");
    for (const width of (page.viewportSize()?.width ?? 0) > 900 ? [1440, 1366, 1280] : [390]) {
      await page.setViewportSize({ width, height: 900 });
      for (const path of PAGES(m)) {
        await page.goto(path); await settle(page);
        const bad = await page.evaluate(() => {
          const out: string[] = [], text = (document.querySelector("main") as HTMLElement).innerText.replace(/\u00a0/g, " ");
          for (const x of text.matchAll(/\b(?:net sold|sold|fell|lost|dropped|below)(?: by)? ?[\u2212-][₹$]?\d[\d,.]*|[\u2212-][₹$]?\d[\d,.]*(?: cr|%)?,? (?:net sold|sold|fell|lost|below)/gi)) out.push(x[0]);
          for (const f of document.querySelectorAll<HTMLElement>("main .viz-figures .k-stat, main .kb-tile")) { const t = f.innerText.replace(/\s+/g, " "); if (/\u2212/.test(f.querySelector(".k-stat-v, .kb-v")!.textContent!) && /\b(sold|selling|fell|lost)\b/i.test(t)) out.push(t); }
          for (const n of document.querySelectorAll<HTMLElement>("main .viz-axis-n, main .viz-bar-name, main .viz-figures .k-stat-v, main .kb-tile .kb-v")) if (n.scrollWidth > n.clientWidth + 1 || getComputedStyle(n).textOverflow === "ellipsis" && n.scrollWidth > n.clientWidth) out.push(`cut: ${n.textContent}`);
          for (const l of document.querySelectorAll<HTMLElement>("main .viz-lead")) if (!l.innerText.trim()) out.push(`an empty sentence, ${l.offsetHeight}px`);
          return out;
        });
        expect(bad, `${path} at ${width}`).toEqual([]);
      }
    }
  });

  test(`${m}: the home's sentence counts the companies of its own day, as the box under it does; without a count of that day it says none`, async ({ page }) => {
    const lead = page.getByTestId("home-lead"), box = page.getByTestId("home-picture").getByTestId("figure-strip");
    let day: "same" | "older" = "same";
    await page.route(/\/research\/pulse\/mood\?/, async (r) => {
      const res = await r.fetch(), d = await res.json();
      if (d.breadth && d.session) d.breadth = { ...d.breadth, adv: 147, dec: 35, stocks: 196, day: day === "same" ? d.session : "2026-10-20" };
      await r.fulfill({ response: res, json: d });
    });
    await open(page, `/invest?region=${m}`, "Invest home"); await settle(page);
    await expect(lead).toContainText(/147 of the .+ companies rose and 35 fell\./);
    await expect(box).toContainText(/147.up,.35.down/);
    day = "older";
    await page.evaluate(() => { for (const s of [localStorage, sessionStorage]) for (const k of Object.keys(s)) if (/mood/i.test(k)) s.removeItem(k); });
    await page.reload(); await settle(page);
    await expect(box).toContainText(/on 20 Oct/);
    await expect(lead).toContainText(/usual|gained|lost|didn't move/);
    await expect(lead).not.toContainText(/companies (rose|fell)/);
  });
}
