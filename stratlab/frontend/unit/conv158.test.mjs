// conv158 (owner, 8 Dec: "1 and 5"): the 7-day Pro trial every new account already has is said where people sign up, and the tax page
// offers the ITR-ready schedules on it, then the ₹499 tax pass. The words must match what the server gives. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const W = await import("../src/content/taxLanding.ts");

test("the trial's length and the pass's price are the server's", () => {
  assert.match(read("../backend/app/pro_trial.py"), /^TRIAL_DAYS = 7$/m);
  assert.match(read("../backend/app/tax_pass.py"), /TAX_PASS_INR = 499\b/);
  for (const t of [W.TAX_SIGNUP_TITLE, W.TAX_TRIAL_LINE, W.TAX_SIGNUP_NOTE]) assert.match(t, /7 days/);
  assert.match(W.TAX_TRIAL_LINE, /₹499 once/); assert.match(W.TAX_SIGNUP_LINES.join(" "), /₹499 once/);
  assert.match(W.TAX_TRIAL_LINE + W.TAX_SIGNUP_NOTE, /No card/);
});

test("the tax page says the trial before the result and under the sign-up buttons", () => {
  const page = read("src/pages/TaxLanding.tsx");
  assert.match(page, /data-testid="tax-trial">\{paused \? TAX_TRIAL_PAUSED : TAX_TRIAL_LINE\}/);   // (changed on purpose, 30 Dec 2026, the overhaul: while payments are paused the line offers no price)
  assert.match(page, /data-testid="tax-signup-note">\{TAX_SIGNUP_NOTE\}/);
  assert.ok(page.indexOf("tax-trial") < page.indexOf("{done && <Result"), "the trial line is in the first screen, before the result");
});

test("the other sign-up points name the trial", () => {
  assert.match(read("src/pages/Login.tsx"), /new account has Pro free for 7 days/);
  assert.match(read("src/pages/Login.tsx"), /7 days of Pro free · No card/);
  assert.match(read("src/pages/AdLanding.tsx"), /7 days of Pro included/);
  assert.match(read("src/pages/Gate.tsx"), /Pro free for 7 days/);
});
