import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { open } from "./pages-kit";

// Release 241: the drawn cards and pages keep their headings in order for a person who listens to the page (the company and the theme card had their
// picture's title one level too deep). India and the US, phone and computer; the page is read once its picture is there.
const PAGES = ["/research/IN/RELIANCE", "/research/US/AAPL", "/research/themes?region=IN&q=India%20steel%20and%20mining", ...["IN", "US"].flatMap((m) => [`/invest?region=${m}`,
  `/invest/movers?region=${m}`, `/invest/breadth?region=${m}`, `/research/rotation?region=${m}`, `/research/pulse?region=${m}`]), "/invest/flows"];

test("the headings of every drawn page go down one level at a time", async ({ page }) => {
  test.setTimeout(200_000);
  await open(page, "/invest?region=IN", "Invest home");
  // (30 Dec 2026: Flows in a world that has recorded one day has no line to draw yet, so its figures are the latest day's two boxes, a side each: the split bars count as a page's own figures too)
  for (const path of PAGES) {
    await page.goto(path);
    await expect(page.locator("main .viz-headline, main .viz-figures, main .kb-tiles, main .kb-split").first(), path).toBeVisible({ timeout: 30_000 });
    await page.waitForLoadState("networkidle").catch(() => undefined);
    const r = await new AxeBuilder({ page }).withRules(["heading-order", "empty-heading"]).analyze();
    expect(r.violations.flatMap((v) => v.nodes.map((n) => `${path}: ${v.id} ${n.html.slice(0, 120)}`))).toEqual([]);
  }
});
