// guide164 (owner, 10-11 Dec: "make 2 separate decks, one of the analysis and one of how the industry works"): the theme's industry guide
// downloads beside the analysis deck's slides, from its own route, named as the server names it. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { deckFileName } from "../src/lib/deckName.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("themes: Industry guide (PDF) and (PowerPoint) beside the slides, from the guide's route", () => {
  const d = read("src/components/ThemeDive.tsx");
  assert.match(d, /themeApi\.guide\(region, theme, format\)/);
  assert.match(d, /<DeckButton what="Industry guide" format="pdf"/);
  assert.match(d, /<DeckButton what="Industry guide" format="pptx"/);
  assert.match(d, /\{!pptxOff && <DeckButton what="Industry guide" format="pptx"/);          // PowerPoint only where the plan has it
  assert.match(read("src/lib/theme.ts"), /\/research\/theme-dive\/guide\?\$\{q\(r, theme\)\}&format=\$\{format\}/);
  const btn = read("src/components/DeckButton.tsx");
  assert.match(btn, /`\$\{what\} \(\$\{format === "pdf" \? "PDF" : "PowerPoint"\}\)`/);
});

test("the guide's file name matches the server's (theme_routes.guide_file_name)", () => {
  const at = new Date("2026-12-11T06:00:00Z");
  assert.equal(deckFileName("NBFCs industry guide (India)", "pdf", at), "StratLab - NBFCs industry guide (India) - 11 Dec 2026.pdf");
});
