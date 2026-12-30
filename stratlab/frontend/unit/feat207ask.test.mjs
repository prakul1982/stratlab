// feat207ask: "Ask this analysis", the question box beside a company's full analysis and a theme's page (lib/askDeck.ts, components/AskDeck.tsx,
// pages/admin/AskDeckPanel.tsx). Shown only while the owner has it on; each sentence of an answer carries its section numbers, listed under it
// with the period and the source; the reader's questions left today are said; Admin shows the switch, the daily numbers and the use in
// dollars with rupees. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { askBody, askShown, canAsk, capsLine, citeLabel, costLine, leftLine, sectionAnchor, starters, usageLine, MAX_QUESTION } from "../src/lib/askDeck.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const st = (o = {}) => ({ on: true, limit: 15, used: 3, left: 12, plan: "basic", ...o });

test("the card shows only while the owner has it on, and asks only with questions left", () => {
  assert.equal(askShown(null), false);
  assert.equal(askShown(st({ on: false })), false);
  assert.equal(askShown(st()), true);
  assert.equal(canAsk(st()), true);
  assert.equal(canAsk(st({ left: 0, used: 15 })), false);
  assert.equal(canAsk(st({ limit: 0, left: 0 })), false);              // a plan given none
  assert.equal(canAsk(st({ limit: null, left: null })), true);         // an admin: no cap of their own
  assert.equal(canAsk(st({ on: false })), false);
});

test("the questions left today are said in words, and the end of the day's count too", () => {
  assert.equal(usageLine(st()), "12 of 15 questions left today.");
  assert.equal(usageLine(st({ limit: 1, used: 0, left: 1 })), "1 of 1 question left today.");
  assert.equal(usageLine(st({ left: 0, used: 15 })), "You've asked today's 15 questions. The count starts again at midnight India time.");
  assert.equal(usageLine(st({ limit: null, left: null })), "");
  assert.equal(usageLine(st({ limit: 0, left: 0 })), "");
});

test("the request names the page and keeps the question to its length", () => {
  assert.deepEqual(askBody("company", "IN", "TATASTEEL", "  How much debt?  "), { kind: "company", region: "IN", subject: "TATASTEEL", question: "How much debt?" });
  assert.equal(askBody("theme", "XX", "Cement", "q").region, "IN");
  assert.equal(askBody("theme", "US", "Semis", "x".repeat(400)).question.length, MAX_QUESTION);
});

test("a citation says the section, its period and its source, and links to the section's card", () => {
  const c = { n: 1, section_id: "lenders_quality", section: "Asset quality", sec: 2, period: "Sep 2026", source: "the company's disclosures", line: "" };
  assert.equal(citeLabel(c), "Asset quality · Sep 2026 · the company's disclosures");
  assert.equal(citeLabel({ ...c, period: "" }), "Asset quality · the company's disclosures");
  assert.equal(sectionAnchor("lenders_quality"), "te-lenders_quality");
  // DocSpecView gives each section's card that id
  assert.match(read("src/components/theme/DocSpecView.tsx"), /id=\{`te-\$\{s\.id\}`\}/);
});

test("the starter questions ask about figures and sections, never for a call", () => {
  for (const k of ["company", "theme"]) {
    const s = starters(k);
    assert.equal(s.length, 3);
    for (const q of s) assert.ok(!/\b(buy|sell|hold|target|should|worth|undervalued|cheap)\b/i.test(q), q);
  }
});

test("Admin shows costs in dollars with their rupees, the daily numbers and what was left out", () => {
  assert.equal(costLine(0, 84), "$0 (₹0.00)");
  assert.equal(costLine(1234, 84), "$0.0012 (₹0.10)");
  assert.equal(costLine(2_500_000, 84), "$2.50 (₹210)");
  assert.equal(costLine(2_500_000, null), "$2.50");
  assert.equal(costLine(null, 84), "–");
  const a = { settings: { on: true, caps: { free: 2, basic: 15, pro: 40 }, global: 500 } };
  assert.equal(capsLine(a), "Free 2 · Basic 15 · Pro 40 a day each; the whole site 500 a day");
  assert.equal(leftLine({ day: "x" }), "None");
  assert.equal(leftLine({ day: "x", left_figures: 2, left_advice: 1 }), "2 with a figure not in the analysis; 1 reading as advice or opinion");
});

test("the box sits on the company's full analysis and on a theme's engine page, and Admin → Decks and engines has the panel", () => {
  // (changed on purpose, rel219, the owner 24 Dec: "make it a button in panel only for now": a button among the page's own at the top, once the
  // full analysis is open to the reader; on a theme it stands in the line with Download and Heatmap)
  // (changed on purpose, 30 Dec 2026, the owner's approved company page: the page's buttons are a file of their own, which gives a company that no longer trades only More)
  assert.match(read("src/components/company/CompanyButtons.tsx"), /if \(c\.delisted\) return <div className="k-row inv-actions"><MoreMenu/);
  assert.match(read("src/pages/Research.tsx"), /ask=\{<AskDeck kind="company"[^>]*subject=\{c\.symbol\}[^>]*ready=\{web === "page" \? true : /);
  // (changed on purpose, 30 Dec 2026, the owner's approved page: where the analysis stands is the reader's own hook, which the page asks)
  assert.match(read("src/components/company/CompanyWebPage.tsx"), /state: stands, web, after, wait, top, said/); assert.match(read("src/pages/Research.tsx"), /web = analysis\.state;/);
  const th = read("src/pages/ThemesPage.tsx");
  // (changed on purpose, 30 Dec 2026, the owner's approved theme page: the last of the theme's own buttons beside its name)
  assert.match(th, /data-testid="theme-actions">[\s\S]{0,900}\{v2Dive && <AskDeck kind="theme" region=\{region\} subject=\{q\} name=\{q\} \/>\}/);
  // (changed on purpose, Release 245: a page of its own beside the decks it answers from)
  assert.match(read("src/pages/AdminPage.tsx"), /"decks\/ask": load\(\(\) => import\("\.\/admin\/AskDeckPanel"\), "AskDeckPanel"\)/);
  const card = read("src/components/AskDeck.tsx");
  assert.match(card, /<Dialog title="Ask this analysis"/);
  assert.match(card, /if \(!askShown\(status\)\) return null;/);
  assert.match(card, /aria-live="polite"/);
  assert.ok(!card.includes("ResizeObserver("));
  const panel = read("src/pages/admin/AskDeckPanel.tsx");
  assert.match(panel, /"\/admin\/ask-deck"/);
  assert.match(panel, /ConfirmDialog title="Turn Ask this analysis on for readers\?"/);
});
