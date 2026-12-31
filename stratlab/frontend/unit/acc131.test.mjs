// acc131 (LIVE23A-005): a lender's own "usual range" bars, no operating-margin bar for a lender, a property trust's lower ROE bar, and a scale that holds the figure
import { test } from "node:test";
import assert from "node:assert/strict";
import { bandIndustry, bandPosition } from "../src/lib/bands.ts";

test("a bank's ROA is read against a lender's range, and it has no operating margin bar", () => {
  const roa = bandPosition("ROA", 1.4, "Banks - Diversified");
  assert.ok(roa && roa.from === 0.8 && roa.to === 1.8);
  assert.equal(bandPosition("Operating margin", 41.2, "Banks - Diversified"), null);
  assert.equal(bandPosition("Operating margin", 41.2, "Housing Finance"), null);
  assert.ok(bandPosition("Operating margin", 30, "Financial Data & Stock Exchanges"));   // an exchange is not a lender
});

test("a property trust's ROE has its own lower range", () => {
  const roe = bandPosition("ROE", 3.4, "REIT - Retail");
  assert.ok(roe && roe.from === 2 && roe.to === 10);
});

test("a figure beyond the usual scale widens the bar and says so", () => {
  const roe = bandPosition("ROE", 106.7, "Semiconductors");
  assert.ok(roe && roe.beyond && roe.max >= 106.7);
  assert.ok(!bandPosition("ROE", 15, "Semiconductors").beyond);
});

test("an Indian lender keeps a lender's ranges whatever its industry is called, and any other company goes by its industry (30 Dec)", () => {
  assert.equal(bandIndustry({ industry: "Microfinance Institutions", bank: true }), "bank");
  assert.equal(bandIndustry({ industry: "Private Sector Bank", bank: true }), "Private Sector Bank");
  assert.equal(bandIndustry({ industry: "Computers - Software & Consulting", bank: false }), "Computers - Software & Consulting");
  assert.equal(bandIndustry({ industry: null, bank: true }), "bank");
  assert.equal(bandIndustry({ industry: null, bank: false }), null);
});
