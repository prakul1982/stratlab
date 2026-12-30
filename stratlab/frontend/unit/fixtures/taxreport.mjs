import { readFileSync } from "node:fs";
/** The tax report's source as one text: the page, and since 30 Dec 2026 the files its cards, its list of sales, its boxes and its sums are in. */
export const taxReport = () => ["pages/TaxReportPage.tsx", "pages/money/TaxYear.tsx", "pages/money/TaxSales.tsx", "pages/money/TaxParts.tsx", "lib/taxReport.ts"].map((f) => readFileSync(new URL(`../../src/${f}`, import.meta.url), "utf8")).join("\n");
