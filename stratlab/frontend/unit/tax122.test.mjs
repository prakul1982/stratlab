// tax122: the advance-tax landing for a paid ad (/tax/advance-tax, also /tax): its words, its prerendered page and structured data, its own lazy
// chunk, its events, and the sign-up step's honesty about what a free account has. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const W = await import("../src/content/taxLanding.ts");

test("the page's words: the headline and the opening line are the brief's; only brokers the importers read are listed", () => {
  // (changed on purpose, tax195: the next due date follows the calendar): on a day up to 15 December (the test clock's 28 Oct 2026, and 15 Dec itself) the headline is the brief's
  const dec = W.nextAdvanceTaxDue(new Date("2026-12-15T23:59:00+05:30"));
  assert.equal(W.taxHeadline(W.nextAdvanceTaxDue()), "Advance tax due 15 December: see what your share sales owe");
  assert.equal(W.taxHeadline(dec), "Advance tax due 15 December: see what your share sales owe");
  assert.equal(W.taxHeadline(W.nextAdvanceTaxDue(new Date("2026-12-18T10:00:00+05:30"))), "Advance tax due 15 March: see what your share sales owe");
  assert.equal(W.TAX_LEDE, "Upload your broker's tax P&L or tradebook (Zerodha, Groww, Upstox, Angel One…) and get short-term and long-term gains, F&O and intraday business income, the ₹1.25 lakh exemption and the instalment due. Free.");
  const py = read("../backend/app/holdings_file.py");
  const brand = [...py.match(/BRAND = \[([\s\S]*?)\]\n/)[1].matchAll(/\("[a-z]+", "([^"]+)"\)/g)].map((m) => m[1]);
  assert.deepEqual([...W.TAX_BROKERS].sort(), [...brand].sort());
  for (const b of ["Zerodha", "Groww", "Upstox", "Angel One"]) assert.ok(W.TAX_LEDE.includes(b));
  assert.deepEqual(W.TAX_TRUST, ["Your file is read in memory and not kept unless you sign in and save it.", "Estimates from the rules in the Income-tax Act, 2025, which applies from FY 2026-27; check with your CA."]);          // (changed on purpose, Release 225: the Income-tax Act, 2025's numbers from FY 2026-27, the old one beside)
});

test("facts and arithmetic only: no investment words, no tips, no company names, in the page, its words or the ad kit's rules", () => {
  const dues = ["2026-05-01", "2026-08-01", "2026-11-01", "2027-02-01"].map((d) => W.nextAdvanceTaxDue(new Date(`${d}T12:00:00+05:30`)));   // (changed on purpose, tax195: the next due date follows the calendar)
  const all = [...dues.flatMap((d) => [W.taxHeadline(d), W.taxTitle(d), W.taxDescription(d), W.taxMissLine(d), W.taxCalcTitle(d), W.taxBtnCalc(d), W.taxRemindMeLine(d)]), W.TAX_LEDE, W.TAX_FILES_LINE, ...W.TAX_TRUST, W.TAX_ASSUME, W.TAX_SIGNUP_TITLE, ...W.TAX_SIGNUP_LINES, W.TAX_REMIND_LABEL,
    ...W.TAX_FAQ.flatMap((f) => [f.q, f.a]), read("src/pages/TaxLanding.tsx")].join("\n");
  assert.doesNotMatch(all, /\b(invest\w*|returns|profits?|stocks? to buy|tips?|you should|buy now|recommend\w*|accumulate|multibagger|guaranteed)\b/i);
  assert.doesNotMatch(all, /\b(RELIANCE|TCS|INFY|HDFCBANK|NIFTY|SENSEX|ADANI)\b/);
});

test("five honest questions about advance tax; the structured data carries the same words as the page", async () => {
  assert.equal(W.TAX_FAQ.length, 5);
  const { pageFiles, taxJsonLd, taxBody } = await import("../scripts/seoPages.mjs");
  const files = Object.fromEntries(pageFiles(read("index.html")));
  const html = files["tax/advance-tax/index.html"];
  const ld = JSON.parse(html.match(/<script type="application\/ld\+json">(.*?)<\/script>/s)[1]);
  assert.equal(ld[0]["@type"], "FAQPage");
  assert.deepEqual(ld[0].mainEntity.map((q) => q.name), W.TAX_FAQ.map((f) => f.q));
  assert.deepEqual(ld[0].mainEntity.map((q) => q.acceptedAnswer.text), W.TAX_FAQ.map((f) => f.a));
  assert.ok(!taxJsonLd().slice(40, -9).includes("<"));
  // every question and answer is in the page's own HTML, as the structured data needs
  for (const f of W.TAX_FAQ) assert.ok(taxBody().includes(f.q.replace(/&/g, "&amp;")) && taxBody().includes(f.a.replace(/&/g, "&amp;")));
  // the rates the answers state are the ones the tax code works with
  const costs = read("../backend/app/engine/costs.py");
  assert.match(costs, /IN_STCG, IN_LTCG, IN_LTCG_EXEMPT = 0\.20, 0\.125, 125000/);
  assert.match(W.TAX_FAQ[2].a, /20%.*12\.5%.*₹1\.25 lakh/);
  assert.match(read("../backend/app/money_advance_tax.py"), /INSTALMENTS = \(\(6, 15, 0\.15\), \(9, 15, 0\.45\), \(12, 15, 0\.75\), \(3, 15, 1\.0\)\)/);
  assert.match(read("../backend/app/money_advance_tax.py"), /THRESHOLD = 10000\.0/);
});

test("prerender: both addresses, one canonical (/tax/advance-tax), indexable, in the sitemap once, the page's words in the HTML", async () => {
  const { pageFiles } = await import("../scripts/seoPages.mjs");
  const files = Object.fromEntries(pageFiles(read("index.html")));
  for (const f of ["tax/advance-tax/index.html", "tax/index.html"]) {
    const html = files[f];
    assert.match(html, /<link rel="canonical" href="https:\/\/stratlab\.studio\/tax\/advance-tax">/, f);
    assert.match(html, /content="index, follow"/, f);
    assert.ok(html.includes("Advance tax due 15 December: see what your share sales owe"), f);
    assert.ok(html.includes("Your file is read in memory and not kept unless you sign in and save it."), f);
    assert.ok(html.includes("check with your CA."), f);
  }
  assert.equal((files["tax/index.html"].match(/application\/ld\+json/g) ?? []).length, 0, "the alias repeats no structured data");
  const { sitemapPages } = await import("../src/content/seo.ts");
  assert.equal(sitemapPages().filter((p) => p.path === "/tax/advance-tax").length, 1);
  assert.ok(!sitemapPages().some((p) => p.path === "/tax"));
  assert.match(read("../backend/app/site_pages.py"), /\("\/tax\/advance-tax", "2026-12-03"\)/);
  // (changed on purpose, tax195: the next due date follows the calendar): every due date's title and description keep the lengths
  for (const d of ["2026-05-01", "2026-08-01", "2026-11-01", "2027-02-01"].map((x) => W.nextAdvanceTaxDue(new Date(`${x}T12:00:00+05:30`))))
    assert.ok(W.taxTitle(d).length <= 64 && W.taxDescription(d).length >= 120 && W.taxDescription(d).length <= 260, `title and description lengths, ${d.long}`);
});

test("its own lazy chunk and stylesheet: nothing in the landing page's start-up imports it; the visitor view and entry load it by address", async () => {
  const { visitorView, APP_ROUTES } = await import("../src/lib/deepLinks.ts");
  assert.deepEqual(visitorView("/tax"), { kind: "tax" });
  assert.deepEqual(visitorView("/tax/advance-tax/", "?utm_source=facebook&fbclid=x"), { kind: "tax" });
  assert.equal(visitorView("/tax/other").kind, "notfound");
  assert.ok(APP_ROUTES.includes("/tax") && APP_ROUTES.includes("/tax/advance-tax"));
  assert.match(read("src/main.tsx"), /<Route path="\/tax\/advance-tax" element=\{<Redirect to="\/tax-report" \/>\} \/>/);
  assert.match(read("src/visitor/VisitorApp.tsx"), /export const loadTax = \(\) => import\("\.\.\/pages\/TaxLanding"\);/);
  assert.match(read("src/entry.tsx"), /import\("\.\/pages\/TaxLanding"\)/);
  assert.match(read("src/pages/TaxLanding.tsx"), /import "\.\/taxlanding\.css";/);
  for (const f of ["src/entry.tsx", "src/visitor/visitorMain.tsx", "src/visitor/VisitorApp.tsx", "src/pages/Login.tsx", "src/content/seo.ts"])
    assert.doesNotMatch(read(f), /from "[./]+(pages\/|content\/)?(TaxLanding|taxLanding)"/, f);
  assert.doesNotMatch(read("src/content/seo.ts"), /Advance tax due 15 |TAX_HEADLINE|taxHeadline|nextAdvanceTaxDue/, "its words stay out of the landing page's download");      // (changed on purpose, tax195: the next due date follows the calendar)
});

test("events: tax_landing_view, tax_tryout_run and tax_signup, with utm words kept and Meta's click id as the source", async () => {
  const page = read("src/pages/TaxLanding.tsx");
  assert.match(page, /track\("tax_landing_view", \{ kind, \.\.\.src \}\)/);
  assert.match(page, /track\("tax_tryout_run", \{ kind: what, \.\.\.src \}\)/);
  assert.match(page, /sendNow\("tax_signup", props\)/);
  assert.match(page, /track\("tax_signup", props\)/);
  assert.equal(W.taxSource("?utm_source=Facebook&utm_medium=paid_social&utm_campaign=adv-tax-dec&fbclid=IwAR1").source, "facebook");
  assert.deepEqual(W.taxSource("?utm_source=Facebook&utm_medium=paid_social&utm_campaign=adv-tax-dec"), { source: "facebook", medium: "paid_social", campaign: "adv-tax-dec" });
  assert.equal(W.taxSource("?fbclid=IwAR1").source, "fbclid");
  assert.equal(W.taxSource("").source, "direct");
  assert.equal(W.taxSource("?utm_source=a@b.com").source, "direct", "nothing that looks like an address goes to analytics");
  const { cleanProps } = await import("../src/lib/analytics.ts");
  assert.deepEqual(cleanProps({ kind: "file", source: "facebook", medium: "paid_social", campaign: "adv-tax-dec", method: "google", remind: true, email: "a@b.c" }),
    { kind: "file", source: "facebook", medium: "paid_social", campaign: "adv-tax-dec", method: "google", remind: true });
});

test("the sign-up step: reminders opt-in (unchecked), and it says only what a free account has", () => {
  const page = read("src/pages/TaxLanding.tsx");
  assert.match(page, /useState\(false\);\n.*\n|const \[remind, setRemind\] = useState\(false\)/);
  assert.match(page, /\/money\/tax-tools\?tab=advance&remind=1/);
  const text = [W.TAX_SIGNUP_TITLE, ...W.TAX_SIGNUP_LINES, W.TAX_REMIND_LABEL].join(" ");
  // (changed on purpose, remind135, owner 5 Dec: the advance-tax reminders are free on every plan; itr_export stays on Pro, so the ITR schedules are never called free)
  assert.match(text, /free on every plan/); assert.match(text, /Pro/);
  assert.doesNotMatch(text, /free account[^.]*schedules/i);
  assert.match(read("../backend/app/money_routes.py"), /can_remind = True/);
  assert.match(read("src/pages/money/TaxToolsPage.tsx"), /search\.get\("remind"\) !== "1"/);
});

test("the try-out calls the server's no-sign-in routes with the file as the body, and holds the size cap the server holds", () => {
  const lib = read("src/lib/taxTryout.ts");
  assert.match(lib, /\/public\/tax-tryout\/sample/);
  assert.match(lib, /\/public\/tax-tryout\?filename=/);
  assert.match(lib, /"Content-Type": "application\/octet-stream"/);
  assert.match(lib, /MAX_BYTES = 5 \* 1024 \* 1024/);
  assert.match(read("../backend/app/tax_tryout.py"), /TRY_MAX_BYTES = 5 \* 1024 \* 1024/);
});
