import { readFileSync } from "node:fs";
/** The US stocks tax page's source (30 Dec 2026): what it reads and asks for, its parts, and its words and sums. */
export const usTax = () => ["pages/money/UsTaxPage.tsx", "pages/money/UsTaxParts.tsx", "lib/usTax.ts"].map((f) => readFileSync(new URL(`../../src/${f}`, import.meta.url), "utf8")).join("\n");
