import { readFileSync } from "node:fs";
/** Tax tools' source as one text: the page, and since 30 Dec 2026 the files its cards and boxes are in, and what the server sends. */
export const taxTools = () => ["pages/money/TaxToolsPage.tsx", "pages/money/TaxToolsParts.tsx", "lib/taxTools.ts"].map((f) => readFileSync(new URL(`../../src/${f}`, import.meta.url), "utf8")).join("\n");
